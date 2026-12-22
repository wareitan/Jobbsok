"""Preferanser åpne i to faner: Ingen av dem skal overskrive den andre uten å si fra."""

import tomllib
from pathlib import Path

import pytest
from playwright.sync_api import Page, Route, expect

FIL = Path("preferanser.toml")  # i den midlertidige mappen fra egne_filer
API = "**/preferanser"
LANG_PAUSE = 10_000  # millisekunder på den falske klokken, godt over pausen i preferanser.js
KONFLIKT = "Ikke lagret. Preferansene er endret et annet sted."
START = """\
# Mine valg
kilder = ["tihlde"]
steder = [
  "Trondheim", # hjemme
]
min_poeng = 1

[poeng]
sommerjobb = 5 # viktigst
"""


class Fane:
    """«Preferanser» i én fane."""

    def __init__(self, page: Page):
        self.page = page
        self.grense = page.get_by_label("Laveste poengsum")
        self.nytt_sted = page.get_by_label("Steder")
        self.steder = page.locator("#steder li")
        self.ord = page.get_by_label("Ord", exact=True)
        self.poeng = page.get_by_label("Poeng", exact=True)
        self.beskjed = page.locator("#beskjed")
        self.hent_nye = page.get_by_role("button", name="Forkast mine og hent de nye")
        self.sendt = []  # innholdet i hver PUT
        page.on("request", lambda r: r.method == "PUT" and self.sendt.append(r.post_data_json))
        page.goto("/preferanser.html")
        expect(self.grense).to_have_value("1")
        expect(page.get_by_role("heading", name="1 jobb passer")).to_be_visible()

    def legg_til_sted(self, sted: str):
        self.nytt_sted.fill(sted)
        self.nytt_sted.press("Enter")
        self.page.clock.run_for(LANG_PAUSE)

    def sett_grense(self, tekst: str):
        self.grense.fill(tekst)
        self.page.clock.run_for(LANG_PAUSE)

    def bli_aktiv(self):
        """Playwright holder alle faner synlige, så byttet av fane må etterlignes."""
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")

    def sjekk_lagret(self):
        expect(self.beskjed).to_contain_text("Lagret")

    def sjekk_konflikt(self):
        expect(self.beskjed).to_contain_text(KONFLIKT)


@pytest.fixture(autouse=True)
def preferanser(egne_filer):
    FIL.write_text(START, encoding="utf-8")


@pytest.fixture
def fane(page) -> Fane:
    return Fane(page)


@pytest.fixture
def annen(fane) -> Fane:
    return Fane(fane.page.context.new_page())


def lagret() -> dict:
    return tomllib.loads(FIL.read_text(encoding="utf-8"))


# --- Konflikt ved lagring ---


def test_gammel_fane_overskriver_ikke_en_nyere_endring(fane, annen):
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()

    fane.sett_grense("3")
    fane.sjekk_konflikt()
    assert lagret()["steder"] == ["Trondheim", "Bergen"]
    assert lagret()["min_poeng"] == 1


def test_det_du_har_skrevet_star_etter_en_konflikt(fane, annen):
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()
    fane.sett_grense("3")
    fane.sjekk_konflikt()

    fane.ord.fill("utvikler")  # skriver videre
    fane.legg_til_sted("Molde")
    fane.bli_aktiv()
    fane.sjekk_konflikt()
    expect(fane.grense).to_have_value("3")
    expect(fane.ord).to_have_value("utvikler")
    expect(fane.steder).to_have_text(["Trondheim×", "Molde×"])
    assert len(fane.sendt) == 1  # ingen nye forsøk av seg selv
    assert lagret()["steder"] == ["Trondheim", "Bergen"]

    with fane.page.expect_event("dialog") as dialog:
        fane.page.close(run_before_unload=True)
    assert dialog.value.type == "beforeunload"
    dialog.value.accept()


def test_hent_de_nye_og_lagre_pa_nytt(fane, annen):
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()
    fane.sett_grense("3")
    fane.sjekk_konflikt()

    fane.hent_nye.click()
    expect(fane.steder).to_have_text(["Trondheim×", "Bergen×"])
    expect(fane.grense).to_have_value("1")
    fane.sett_grense("3")
    fane.sjekk_lagret()
    assert lagret()["steder"] == ["Trondheim", "Bergen"]
    assert lagret()["min_poeng"] == 3


def test_teksten_star_nar_de_nye_ikke_kan_hentes(fane, annen):
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()
    fane.sett_grense("3")
    fane.sjekk_konflikt()

    fane.page.route(API, lambda route: route.abort())
    with fane.page.expect_event("requestfailed"):
        fane.hent_nye.click()
    expect(fane.beskjed).to_contain_text("Fikk ikke hentet dem. Sjekk at API-et kjører.")
    expect(fane.grense).to_have_value("3")

    fane.page.unroute(API)
    fane.hent_nye.click()
    expect(fane.grense).to_have_value("1")
    expect(fane.steder).to_have_text(["Trondheim×", "Bergen×"])


def test_endring_i_en_teksteditor_overskrives_ikke(fane):
    FIL.write_text(START.replace("min_poeng = 1", "min_poeng = 2"), encoding="utf-8")
    fane.legg_til_sted("Bergen")
    fane.sjekk_konflikt()
    assert lagret()["min_poeng"] == 2
    assert lagret()["steder"] == ["Trondheim"]


def test_flere_lagringer_i_samme_fane_beholder_kommentarene(fane):
    fane.legg_til_sted("Bergen")
    fane.sjekk_lagret()
    fane.sett_grense("3")
    expect(fane.beskjed).to_have_text("Lagret. 1 jobb passer.")
    assert (lagret()["steder"], lagret()["min_poeng"]) == (["Trondheim", "Bergen"], 3)
    tekst = FIL.read_text(encoding="utf-8")
    for kommentar in ("# Mine valg", "# hjemme", "# viktigst"):
        assert kommentar in tekst


def test_prov_igjen_nar_bare_svaret_ble_borte(fane):
    def mist_svaret(route: Route):
        route.fetch()  # lagringen går gjennom, men siden får ikke vite det
        route.abort()

    fane.page.route(API, mist_svaret)
    fane.sett_grense("3")
    expect(fane.beskjed).to_contain_text("Ikke lagret. Sjekk at API-et kjører.")
    assert lagret()["min_poeng"] == 3

    fane.page.unroute(API)
    fane.page.get_by_role("button", name="Prøv igjen").click()
    fane.sjekk_lagret()
    fane.sett_grense("4")
    fane.sjekk_lagret()
    assert lagret()["min_poeng"] == 4


# --- Unntak ---


def test_null_poeng_er_et_unntak(fane):
    fane.sett_grense("-100")
    fane.ord.fill("jobb")  # treffer inne i «Sommerjobb»
    fane.poeng.fill("-6")
    fane.page.clock.run_for(LANG_PAUSE)
    expect(fane.page.locator("#liste .poeng")).to_contain_text("-6")

    fane.page.get_by_role("button", name="Legg til ord", exact=True).click()
    fane.ord.nth(1).fill("sommerjobb")
    fane.poeng.nth(1).fill("0")
    fane.page.clock.run_for(LANG_PAUSE)
    expect(fane.page.locator("#liste .poeng")).to_have_text("0poeng")
    expect(fane.page.locator("#liste .treff")).to_have_count(0)  # ingen «+0»
    assert lagret()["poeng"] == {"jobb": -6, "sommerjobb": 0}


# --- Når fanen blir aktiv ---


def test_fanen_henter_endringer_nar_den_blir_aktiv(fane, annen):
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()

    fane.bli_aktiv()
    expect(fane.steder).to_have_text(["Trondheim×", "Bergen×"])
    fane.sett_grense("3")
    fane.sjekk_lagret()
    assert (lagret()["steder"], lagret()["min_poeng"]) == (["Trondheim", "Bergen"], 3)


def test_uferdig_tekst_star_nar_fanen_blir_aktiv(fane, annen):
    fane.poeng.fill("")  # ordet mangler poeng, så lagringen venter
    fane.page.clock.run_for(LANG_PAUSE)
    expect(fane.beskjed).to_contain_text("Ikke lagret ennå.")
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()

    fane.bli_aktiv()
    fane.sjekk_konflikt()
    expect(fane.poeng).to_have_value("")
    fane.hent_nye.click()
    expect(fane.poeng).to_have_value("5")
    expect(fane.poeng).not_to_have_attribute("aria-invalid", "true")


def test_feltet_du_star_i_beholder_fokus_nar_nye_verdier_hentes(fane, annen):
    fane.poeng.focus()
    fane.nytt_sted.evaluate("felt => felt.value = 'Mol'")  # skrevet, men ikke lagt til
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()

    fane.bli_aktiv()
    expect(fane.steder).to_have_text(["Trondheim×", "Bergen×"])
    expect(fane.poeng).to_be_focused()
    expect(fane.nytt_sted).to_have_value("Mol")


def test_ny_tom_rad_star_nar_nye_verdier_hentes(fane, annen):
    fane.page.get_by_role("button", name="Legg til ord", exact=True).click()
    annen.legg_til_sted("Bergen")
    annen.sjekk_lagret()

    fane.bli_aktiv()
    expect(fane.steder).to_have_text(["Trondheim×", "Bergen×"])
    expect(fane.ord).to_have_count(2)
    expect(fane.ord.nth(1)).to_be_focused()


def test_tregt_svar_setter_ikke_tilbake_det_du_nettopp_lagret(fane):
    ventende: list[Route] = []

    def hold_igjen(route: Route):
        if route.request.method == "GET":
            ventende.append(route)
        else:
            route.continue_()

    fane.page.route(API, hold_igjen)
    with fane.page.expect_request(API):
        fane.bli_aktiv()
    expect(fane.grense).to_have_value("1")
    gammelt = ventende[0].fetch()
    fane.sett_grense("3")
    fane.sjekk_lagret()
    with fane.page.expect_event("requestfinished"):
        ventende[0].fulfill(response=gammelt)
    expect(fane.grense).to_have_value("3")
    fane.legg_til_sted("Bergen")
    fane.sjekk_lagret()
    assert (lagret()["steder"], lagret()["min_poeng"]) == (["Trondheim", "Bergen"], 3)
