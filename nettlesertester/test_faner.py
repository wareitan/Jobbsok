"""«Mine søknader» åpen i to faner: Ingen av dem skal overskrive den andre uten å si fra."""

import re

import pytest
from playwright.sync_api import Page, Route, expect

from jobbsok import soknader
from jobbsok.modell import Jobb

LANG_PAUSE = 10_000  # millisekunder på den falske klokken, godt over pausen i soknader.js
API = re.compile(r"/soknader$")
KONFLIKT = "Ikke lagret. Søknaden er endret et annet sted."


def lagre_jobb(id_: str = "1", tittel: str = "Sommerjobb", frist: str | None = "2028-03-10"):
    url = f"https://example.com/{id_}"
    soknader.lagre(Jobb("tihlde", id_, tittel, "Eksempel AS", "", url, frist))


class Fane:
    """«Mine søknader» i én fane."""

    def __init__(self, page: Page):
        self.page = page
        self.notat = page.get_by_label("Notat", exact=True)
        self.status = page.locator(".soknad select")
        self.frist = page.get_by_label("Frist", exact=True)
        self.beskjed = page.get_by_role("status")
        self.hent_nye = page.get_by_role("button", name="Forkast mine og hent de nye")
        self.titler = page.locator("#liste h2")
        page.goto("/soknader.html")
        expect(self.titler).to_have_count(len(soknader.hent_alle()))

    def skriv(self, tekst: str):
        self.notat.fill(tekst)
        self.page.clock.run_for(LANG_PAUSE)

    def velg_status(self, status: str):
        self.status.select_option(status)
        self.page.clock.run_for(LANG_PAUSE)

    def bli_aktiv(self):
        """Playwright holder alle faner synlige, så byttet av fane må etterlignes."""
        with self.page.expect_response(API):
            self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")


@pytest.fixture
def fane(page) -> Fane:
    lagre_jobb()
    return Fane(page)


@pytest.fixture
def annen(fane) -> Fane:
    return Fane(fane.page.context.new_page())


def lagret(id_: str = "1") -> soknader.Soknad:
    return soknader.hent("tihlde", id_)


# --- Konflikt ---


def test_gammel_fane_overskriver_ikke_et_nyere_notat(fane, annen):
    annen.skriv("Intervju mandag")
    expect(annen.beskjed).to_have_text("Notat lagret.")

    fane.skriv("Ring Kari")
    expect(fane.beskjed).to_contain_text(KONFLIKT)
    expect(fane.notat).to_have_value("Ring Kari")
    assert lagret().notat == "Intervju mandag"


def test_det_du_skriver_etter_en_konflikt_star_til_du_forkaster_det(fane, annen):
    annen.skriv("Intervju mandag")
    expect(annen.beskjed).to_have_text("Notat lagret.")
    fane.velg_status("søkt")
    expect(fane.beskjed).to_contain_text(KONFLIKT)

    fane.skriv("Ring Kari")
    fane.bli_aktiv()
    expect(fane.beskjed).to_contain_text(KONFLIKT)
    expect(fane.notat).to_have_value("Ring Kari")
    with fane.page.expect_event("dialog") as dialog:
        fane.page.close(run_before_unload=True)
    dialog.value.dismiss()

    fane.hent_nye.click()
    expect(fane.notat).to_have_value("Intervju mandag")
    expect(fane.notat).to_be_focused()
    expect(fane.status).to_have_value("lagret")
    # Etterpå lagres det som vanlig
    fane.skriv("Intervju mandag. Ring Kari")
    expect(fane.beskjed).to_have_text("Notat lagret.")
    assert lagret().notat == "Intervju mandag. Ring Kari"


def test_teksten_star_nar_den_nye_ikke_kan_hentes(fane, annen):
    annen.skriv("Intervju mandag")
    expect(annen.beskjed).to_have_text("Notat lagret.")
    fane.skriv("Ring Kari")
    expect(fane.beskjed).to_contain_text(KONFLIKT)

    fane.page.route(API, lambda route: route.abort())
    fane.hent_nye.click()
    expect(fane.beskjed).to_contain_text("Fikk ikke hentet den. Sjekk at API-et kjører.")
    expect(fane.notat).to_have_value("Ring Kari")
    fane.page.unroute(API)
    fane.hent_nye.click()
    expect(fane.notat).to_have_value("Intervju mandag")


def test_prov_igjen_nar_bare_svaret_ble_borte(fane):
    def mist_svaret(route: Route):
        route.fetch()
        route.abort()

    patch = re.compile(r"/soknader/tihlde-1$")
    fane.page.route(patch, mist_svaret)
    fane.skriv("Ring Kari")
    expect(fane.beskjed).to_contain_text("Ikke lagret. Sjekk at API-et kjører.")
    assert lagret().notat == "Ring Kari"
    fane.page.unroute(patch)
    fane.page.get_by_role("button", name="Prøv igjen").click()
    expect(fane.beskjed).to_have_text("Notat lagret.")


# --- Når fanen blir aktiv ---


def test_fanen_henter_endringer_nar_den_blir_aktiv(fane, annen):
    fane.notat.focus()
    annen.skriv("Intervju mandag")
    expect(annen.beskjed).to_have_text("Notat lagret.")

    fane.bli_aktiv()
    expect(fane.notat).to_have_value("Intervju mandag")
    expect(fane.notat).to_be_focused()
    fane.velg_status("intervju")
    expect(fane.beskjed).to_have_text("Status lagret.")
    assert (lagret().notat, lagret().status) == ("Intervju mandag", "intervju")


def test_uferdig_frist_star_nar_fanen_blir_aktiv(fane, annen):
    fane.frist.focus()
    fane.page.keyboard.type("0101")
    annen.skriv("Intervju mandag")
    expect(annen.beskjed).to_have_text("Notat lagret.")

    fane.bli_aktiv()
    expect(fane.beskjed).to_contain_text(KONFLIKT)
    expect(fane.frist).to_have_value("2028-01-01")
    expect(fane.notat).to_have_value("")


def test_nye_og_slettede_soknader_kommer_med(fane):
    lagre_jobb("2", "Tidlig", "2027-02-01")
    lagre_jobb("3", "Uten frist", None)
    fane.bli_aktiv()
    expect(fane.titler).to_have_text(["Tidlig", "Sommerjobb", "Uten frist"])
    expect(fane.page.get_by_role("heading", name="3 søknader")).to_be_visible()

    for id_ in "123":
        soknader.slett("tihlde", id_)
    fane.bli_aktiv()
    expect(fane.titler).to_have_count(0)
    expect(fane.page.get_by_role("heading", name="Ingen søknader ennå")).to_be_visible()

    lagre_jobb("4", "Ny")
    fane.bli_aktiv()
    expect(fane.titler).to_have_text(["Ny"])
    expect(fane.page.locator("#melding")).to_be_hidden()


def test_ulagret_notat_star_nar_soknaden_er_slettet(fane):
    fane.notat.fill("Ring Kari")
    soknader.slett("tihlde", "1")
    fane.bli_aktiv()
    expect(fane.notat).to_have_value("Ring Kari")
    fane.page.clock.run_for(LANG_PAUSE)
    expect(fane.beskjed).to_have_text("Ikke lagret. Søknaden er slettet et annet sted.")


def test_tregt_svar_setter_ikke_tilbake_det_du_nettopp_lagret(fane):
    ventende: list[Route] = []
    fane.page.route(API, ventende.append)
    with fane.page.expect_request(API):
        fane.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(fane.notat).to_have_value("")
    # Svaret hentes før du lagrer, men kommer fram etterpå
    gammelt = ventende[0].fetch()
    fane.skriv("Ring Kari")
    expect(fane.beskjed).to_have_text("Notat lagret.")
    with fane.page.expect_event("requestfinished"):
        ventende[0].fulfill(response=gammelt)
    expect(fane.notat).to_have_value("Ring Kari")
    expect(fane.beskjed).to_have_text("Notat lagret.")
