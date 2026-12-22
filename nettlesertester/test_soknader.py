"""Fristen på «Mine søknader», med ekte tastetrykk i datofeltet.

Datoene som tastes, har samme dag og måned. Da virker testene også når nettleseren
vil ha måneden først.
"""

import re

import pytest
from playwright.sync_api import Page, Route, expect

from jobbsok import soknader
from jobbsok.modell import Jobb

LANG_PAUSE = 10_000  # millisekunder på den falske klokken, godt over pausen i soknader.js
API = re.compile(r"/soknader/tihlde-1$")
HELE_DATOEN = "Skriv hele datoen."
FEIL_AR = "Året må være mellom 2000 og 2099."


class Side:
    """«Mine søknader» med én søknad."""

    def __init__(self, page: Page, frist: str | None):
        jobb = Jobb("tihlde", "1", "Sommerjobb", "Eksempel AS", "", "https://example.com/1", frist)
        soknader.lagre(jobb)
        self.page = page
        self.frist = page.get_by_label("Frist", exact=True)
        self.notat = page.get_by_label("Notat", exact=True)
        self.beskjed = page.get_by_role("status")
        self.sendt = []  # innholdet i hver PATCH
        page.on("request", self._husk)
        page.goto("/soknader.html")
        expect(self.frist).to_have_value(frist or "")

    def _husk(self, foresporsel):
        if foresporsel.method == "PATCH":
            # Versjonen er med i alle, og har sine egne tester i test_faner.py
            data = foresporsel.post_data_json
            assert data.pop("versjon")
            self.sendt.append(data)

    def tast(self, felt, tekst: str):
        felt.focus()
        self.page.keyboard.type(tekst)

    def forlat_feltet(self):
        """Flytter fokus med et klikk på overskriften, som ikke er et felt."""
        self.page.get_by_role("heading", name="1 søknad").click()

    def tom_datofeltet(self):
        self.frist.focus()
        for tast in ["Backspace", "ArrowRight", "Backspace", "ArrowRight", "Backspace"]:
            self.page.keyboard.press(tast)

    def sjekk_fristfeil(self, tekst: str):
        # Beskrivelsen er det en skjermleser leser opp, så dette sjekker også aria-describedby
        expect(self.frist).to_have_accessible_description(tekst)
        expect(self.frist).to_have_attribute("aria-invalid", "true")
        expect(self.page.get_by_text(tekst)).to_be_visible()

    def sjekk_ingen_fristfeil(self):
        expect(self.frist).to_have_accessible_description("")
        expect(self.frist).not_to_have_attribute("aria-invalid", "true")

    def lagret(self) -> soknader.Soknad:
        return soknader.hent("tihlde", "1")


@pytest.fixture
def side(page) -> Side:
    return Side(page, frist="2028-03-10")


@pytest.fixture
def side_uten_frist(page) -> Side:
    return Side(page, frist=None)


# --- Når fristen lagres ---


def test_pause_midt_i_datoen_lagrer_ingenting(side):
    side.tast(side.frist, "0101")
    # Året står igjen fra før, så feltet har en gyldig dato som ikke er ferdig
    expect(side.frist).to_have_value("2028-01-01")
    side.page.clock.run_for(LANG_PAUSE)
    side.page.keyboard.type("2029")
    side.forlat_feltet()
    expect(side.beskjed).to_have_text("Frist lagret.")
    assert side.sendt == [{"frist": "2029-01-01"}]
    assert side.lagret().frist == "2029-01-01"


def test_bytte_av_vindu_lagrer_ikke_halvferdig_dato(side):
    side.tast(side.frist, "0101")
    # Nettleseren sender blur når vinduet mister fokus, men feltet er fortsatt det aktive
    side.frist.dispatch_event("blur")
    side.page.keyboard.type("2029")
    side.forlat_feltet()
    expect(side.beskjed).to_have_text("Frist lagret.")
    assert side.sendt == [{"frist": "2029-01-01"}]


def test_notat_som_lagres_mens_du_taster_tar_ikke_med_fristen(side):
    ventende: list[Route] = []
    side.page.route(API, ventende.append)
    side.tast(side.notat, "Ring Kari")
    with side.page.expect_request(API):
        side.tast(side.frist, "0101")  # notatet sendes når du går ut av det
    ventende[0].continue_()
    expect(side.beskjed).to_have_text("Notat lagret. Fristen er ikke endret.")
    assert side.sendt == [{"notat": "Ring Kari"}]
    assert side.lagret().frist == "2028-03-10"


def test_tomt_felt_fjerner_fristen(side):
    side.tom_datofeltet()
    side.page.clock.run_for(LANG_PAUSE)
    assert side.sendt == []
    side.forlat_feltet()
    expect(side.beskjed).to_have_text("Frist fjernet.")
    side.sjekk_ingen_fristfeil()
    assert side.sendt == [{"frist": None}]
    assert side.lagret().frist is None


# --- Ugyldig dato ---


@pytest.mark.parametrize(
    ("taster", "feil"),
    [("05051999", FEIL_AR), ("05052100", FEIL_AR), (None, HELE_DATOEN)],
    ids=["for tidlig", "for sent", "ufullstendig"],
)
def test_fristfeilen_star_nar_et_notat_lagres(side, taster, feil):
    if taster:
        side.tast(side.frist, taster)
    else:
        side.frist.press("Backspace")  # fjerner bare den første delen av datoen
    side.forlat_feltet()
    side.sjekk_fristfeil(feil)

    side.tast(side.notat, "Ring Kari")
    side.page.clock.run_for(LANG_PAUSE)
    expect(side.beskjed).to_have_text("Notat lagret. Fristen er ikke endret.")
    side.sjekk_fristfeil(feil)
    assert side.sendt == [{"notat": "Ring Kari"}]
    assert side.lagret().frist == "2028-03-10"


def test_rettet_dato_lagres(side):
    side.tast(side.frist, "05051999")
    side.forlat_feltet()
    side.sjekk_fristfeil(FEIL_AR)
    side.tast(side.frist, "05052029")
    side.sjekk_ingen_fristfeil()
    side.forlat_feltet()
    expect(side.beskjed).to_have_text("Frist lagret.")
    assert side.lagret().frist == "2029-05-05"


def test_tilbake_til_lagret_dato(side):
    side.tast(side.frist, "05051999")
    side.forlat_feltet()
    side.page.get_by_role("button", name="Bruk 10. mars 2028").click()
    expect(side.frist).to_have_value("2028-03-10")
    expect(side.frist).to_be_focused()
    side.sjekk_ingen_fristfeil()

    side.tast(side.notat, "Ring Kari")
    side.forlat_feltet()
    expect(side.beskjed).to_have_text("Notat lagret.")
    assert side.sendt == [{"notat": "Ring Kari"}]


def test_tom_feltet_nar_ingen_frist_er_lagret(side_uten_frist):
    side = side_uten_frist
    side.tast(side.frist, "0505")
    side.forlat_feltet()
    side.sjekk_fristfeil(HELE_DATOEN)
    side.page.get_by_role("button", name="Tøm feltet").click()
    side.sjekk_ingen_fristfeil()
    # Var dag og måned fortsatt i feltet, ville det vært ugyldig
    assert side.frist.evaluate("felt => felt.validity.valid")
    side.forlat_feltet()
    side.sjekk_ingen_fristfeil()
    assert side.sendt == []


# --- Mislykket lagring ---


def test_prov_igjen_sender_det_nyeste_notatet(side):
    ventende: list[Route] = []
    side.page.route(API, ventende.append)
    side.tast(side.notat, "Ring")
    with side.page.expect_request(API):
        side.page.clock.run_for(LANG_PAUSE)
    side.page.keyboard.type(" Kari")  # skrives mens den første lagringen er underveis
    ventende[0].abort()
    expect(side.beskjed).to_contain_text("Ikke lagret. Sjekk at API-et kjører.")
    expect(side.notat).to_have_value("Ring Kari")
    assert side.lagret().notat == ""

    side.page.unroute(API)
    side.page.get_by_role("button", name="Prøv igjen").click()
    expect(side.beskjed).to_have_text("Notat lagret.")
    assert side.lagret().notat == "Ring Kari"


def test_prov_igjen_sender_fristen(side):
    side.page.route(API, lambda route: route.abort())
    side.tast(side.frist, "05052029")
    side.forlat_feltet()
    expect(side.beskjed).to_contain_text("Ikke lagret. Sjekk at API-et kjører.")
    side.page.unroute(API)
    side.page.get_by_role("button", name="Prøv igjen").click()
    expect(side.beskjed).to_have_text("Frist lagret.")
    assert side.lagret().frist == "2029-05-05"


def test_forkastet_frist_sendes_ikke_senere(side):
    side.page.route(API, lambda route: route.abort())
    side.tast(side.frist, "05052029")
    side.forlat_feltet()
    expect(side.beskjed).to_contain_text("Ikke lagret.")
    side.page.unroute(API)

    side.frist.press("Backspace")  # den nye datoen er ikke ferdig, og den gamle gjelder ikke
    side.tast(side.notat, "Ring Kari")
    side.page.clock.run_for(LANG_PAUSE)
    expect(side.beskjed).to_have_text("Notat lagret. Fristen er ikke endret.")
    assert side.sendt[1:] == [{"notat": "Ring Kari"}]
    assert side.lagret().frist == "2028-03-10"


# --- Lukking av siden ---


def test_nettleseren_spor_for_en_uferdig_frist_gar_tapt(side_uten_frist):
    side = side_uten_frist
    side.tast(side.frist, "05")
    with side.page.expect_event("dialog") as dialog:
        side.page.close(run_before_unload=True)
    assert dialog.value.type == "beforeunload"
    dialog.value.accept()


def test_nettleseren_spor_ikke_nar_alt_er_lagret(side):
    dialoger = []
    side.page.on("dialog", lambda dialog: (dialoger.append(dialog.type), dialog.accept()))
    side.tast(side.frist, "05052029")
    side.forlat_feltet()
    expect(side.beskjed).to_have_text("Frist lagret.")
    with side.page.expect_event("close"):
        side.page.close(run_before_unload=True)
    assert dialoger == []
