"""«Ny i ditt søk» på Jobber: En jobb er ny til tittelen har vært på skjermen der."""

from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from playwright.sync_api import Page, expect

from jobbsok import tjeneste
from jobbsok.modell import Jobb

MERKE = "Ny i ditt søk"


class Kilder:
    """Annonsene i hver kilde. None betyr at kilden er nede."""

    def __init__(self):
        self.titler: dict[str, list[str] | None] = {"nav": ["A", "B"], "tihlde": ["T"]}

    def hent(self, kilde: str) -> list[Jobb]:
        if self.titler[kilde] is None:
            raise httpx.ConnectError("oppdiktet feil")
        return [
            Jobb(kilde, tittel, f"Jobb {tittel}", "Eksempel AS", "", "https://example.com/1")
            for tittel in self.titler[kilde]
        ]


@pytest.fixture
def annonser(kilder, monkeypatch) -> dict[str, list[str] | None]:
    """Kan endres underveis i testen. Mellomlageret er slått av, så endringen synes med en gang."""
    falske = Kilder()
    for navn in falske.titler:
        modul = SimpleNamespace(
            __name__=f"falsk_{navn}",
            hent=lambda navn=navn: falske.hent(navn),
            LEVETID=0,
            FEILPAUSE=0,
        )
        monkeypatch.setitem(tjeneste.KILDER, navn, modul)
    return falske.titler


@pytest.fixture
def page(page):
    page.set_viewport_size({"width": 1280, "height": 1500})  # plass til de første jobbene
    return page


def tegn(page: Page):
    """Venter til nettleseren har meldt fra om hva som er på skjermen."""
    page.evaluate(
        "new Promise((ferdig) => new IntersectionObserver(ferdig).observe(document.body))"
    )


def besok(page: Page):
    page.goto("/")
    expect(page.locator("#liste h2").first).to_be_visible()
    tegn(page)


def sjekk_nye(page: Page, *titler: str):
    nye = page.get_by_role("listitem").filter(has=page.get_by_text(MERKE, exact=True))
    expect(nye.get_by_role("heading")).to_have_text([f"Jobb {tittel}" for tittel in titler])


def skriv_preferanser(tekst: str):
    Path("preferanser.toml").write_text(f'kilder = ["nav", "tihlde"]\n{tekst}', encoding="utf-8")


# --- Første og neste besøk ---


def test_ingenting_er_nytt_ved_forste_besok(page, annonser):
    besok(page)
    expect(page.locator("#liste h2")).to_have_count(3)
    sjekk_nye(page)


def test_ny_jobb_er_merket_til_du_har_sett_den(page, annonser):
    besok(page)
    annonser["nav"].append("C")
    besok(page)
    sjekk_nye(page, "C")
    expect(page.locator("#ingress")).to_contain_text("1 jobb er ny i ditt søk.")

    besok(page)
    sjekk_nye(page)
    expect(page.locator("#ingress")).not_to_contain_text("i ditt søk")


def test_merket_star_mens_du_soker(page, annonser):
    annonser["nav"].append("Q")
    besok(page)
    annonser["nav"].append("C")
    besok(page)
    page.get_by_label("Søk").fill("Q")
    expect(page.locator("#liste h2")).to_have_text(["Jobb Q"])
    sjekk_nye(page)
    page.get_by_label("Søk").fill("")
    sjekk_nye(page, "C")


def test_jobb_lenger_ned_er_ny_til_du_har_rullet_dit(page, annonser):
    annonser["nav"][:] = [str(i) for i in range(40)]
    besok(page)
    annonser["nav"] += ["C", "D"]
    besok(page)
    besok(page)
    sjekk_nye(page, "C", "D")

    page.get_by_role("heading", name="Jobb D").scroll_into_view_if_needed()
    tegn(page)
    besok(page)
    sjekk_nye(page)


def test_jobb_bak_vis_flere_er_ny_til_den_vises(page, annonser):
    annonser["nav"][:] = [str(i) for i in range(60)]
    besok(page)
    annonser["nav"].append("C")
    besok(page)
    sjekk_nye(page)
    expect(page.locator("#ingress")).to_contain_text("1 jobb er ny i ditt søk.")
    besok(page)
    page.get_by_role("button", name="Vis flere").click()
    sjekk_nye(page, "C")


def test_tilbakeknappen_regner_ut_merkene_pa_nytt(page, annonser):
    besok(page)
    annonser["nav"].append("C")
    besok(page)
    annonser["nav"].append("D")
    # Playwright slår av kopien nettleseren viser ved «Tilbake», så hendelsen må etterlignes
    page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    sjekk_nye(page, "D")
    tegn(page)
    page.evaluate("dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")
    sjekk_nye(page)


def test_to_faner_glemmer_ikke_hva_den_andre_har_sett(page, annonser):
    annonser["nav"][:] = [str(i) for i in range(40)]
    besok(page)
    annonser["nav"].append("C")
    besok(page)  # C er lenger ned, og ikke sett
    annonser["nav"].insert(0, "D")
    annen = page.context.new_page()
    annen.set_viewport_size({"width": 1280, "height": 1500})
    besok(annen)
    sjekk_nye(annen, "D", "C")

    page.get_by_role("heading", name="Jobb C").scroll_into_view_if_needed()
    tegn(page)
    besok(page)
    sjekk_nye(page)


# --- Preferanser ---


def test_endrede_preferanser_kan_vise_gamle_annonser_som_nye(page, annonser):
    skriv_preferanser('utelukk_ord = ["Jobb B"]')
    besok(page)
    skriv_preferanser("")
    besok(page)
    sjekk_nye(page, "B")


def test_sett_jobb_er_ikke_ny_etter_a_ha_vaert_skjult(page, annonser):
    besok(page)
    skriv_preferanser('utelukk_ord = ["Jobb B"]')
    besok(page)
    expect(page.locator("#liste h2")).to_have_count(2)
    skriv_preferanser("")
    besok(page)
    expect(page.locator("#liste h2")).to_have_count(3)
    sjekk_nye(page)


def test_forhandsvisningen_i_preferanser_teller_ikke_som_sett(page, annonser):
    besok(page)
    annonser["nav"].append("C")
    page.goto("/preferanser.html")
    expect(page.get_by_role("heading", name="Jobb C")).to_be_visible()
    expect(page.get_by_text(MERKE)).to_have_count(0)
    tegn(page)
    besok(page)
    sjekk_nye(page, "C")


# --- Kildene ---


def test_kilde_som_var_nede_forste_gang_gir_ikke_en_hel_liste_med_nye(page, annonser):
    annonser["nav"] = None
    besok(page)
    annonser["nav"] = ["A", "B"]
    besok(page)
    expect(page.locator("#liste h2")).to_have_count(3)
    sjekk_nye(page)
    annonser["nav"].append("C")
    besok(page)
    sjekk_nye(page, "C")


def test_forste_jobb_fra_en_tom_kilde_er_ny(page, annonser):
    annonser["tihlde"] = []
    besok(page)
    annonser["tihlde"] = ["T"]
    besok(page)
    sjekk_nye(page, "T")


def test_jobbene_er_ikke_nye_nar_kilden_kommer_tilbake(page, annonser):
    besok(page)
    annonser["nav"] = None
    besok(page)
    annonser["nav"] = ["A", "B"]
    besok(page)
    expect(page.locator("#liste h2")).to_have_count(3)
    sjekk_nye(page)


# --- Lagringen i nettleseren ---


@pytest.mark.parametrize(
    "skript",
    [
        "localStorage.setItem('jobbsok-sett', '{')",
        "Object.defineProperty(window, 'localStorage', { get() { throw new Error('sperret') } })",
    ],
    ids=["ødelagt", "sperret"],
)
def test_listen_vises_selv_om_lagringen_svikter(page, annonser, skript):
    page.add_init_script(skript)
    besok(page)
    expect(page.locator("#liste h2")).to_have_count(3)
    sjekk_nye(page)
