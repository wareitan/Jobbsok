"""Rekkefølgen på «Mine søknader» når en frist endres, på bred og smal skjerm.

Som i test_soknader.py har datoene samme dag og måned.
"""

import re

import pytest
from playwright.sync_api import Page, Route, expect

from jobbsok import soknader
from jobbsok.modell import Jobb

LITT = 100  # millisekunder på den falske klokken: nok til å sortere, for lite til å lagre et notat
FRISTER = {"Alfa": "2028-04-04", "Beta": "2028-05-05", "Gamma": "2028-06-06"}
ALFAS_API = re.compile(r"/soknader/tihlde-Alfa$")


class Rad:
    """Én søknad i listen."""

    def __init__(self, page: Page, tittel: str):
        self.rad = page.get_by_role("listitem").filter(has=page.get_by_role("heading", name=tittel))
        self.frist = self.rad.get_by_label("Frist", exact=True)
        self.notat = self.rad.get_by_label("Notat", exact=True)
        self.beskjed = self.rad.get_by_role("status")
        self.slett = self.rad.get_by_role("button", name=f"Slett {tittel}")


@pytest.fixture(params=[(1240, 900), (375, 800)], ids=["bred", "smal"], autouse=True)
def skjerm(request, page):
    page.set_viewport_size(dict(zip(("width", "height"), request.param, strict=True)))


@pytest.fixture
def rader(page, skjerm) -> list[Rad]:
    for tittel, frist in FRISTER.items():
        jobb = Jobb("tihlde", tittel, tittel, "Eksempel AS", "", "https://example.com/1", frist)
        soknader.lagre(jobb)
    page.goto("/soknader.html")
    sjekk_rekkefolge(page, "Alfa", "Beta", "Gamma")
    return [Rad(page, tittel) for tittel in FRISTER]


def sjekk_rekkefolge(page: Page, *titler: str):
    page.clock.run_for(LITT)
    expect(page.locator("#liste h2")).to_have_text(list(titler))


def tast(page: Page, felt, tekst: str):
    felt.focus()
    page.keyboard.type(tekst)


def test_raden_flyttes_forst_nar_du_forlater_den(page, rader):
    alfa, beta, _ = rader
    tast(page, alfa.frist, "07072028")
    alfa.slett.focus()  # ut av feltet, men fortsatt i raden
    expect(alfa.beskjed).to_have_text("Frist lagret.")
    sjekk_rekkefolge(page, "Alfa", "Beta", "Gamma")

    beta.notat.focus()
    sjekk_rekkefolge(page, "Beta", "Gamma", "Alfa")
    expect(alfa.beskjed).to_have_text("Frist lagret.")

    # Samme rekkefølge som etter en ny innlasting
    page.reload()
    sjekk_rekkefolge(page, "Beta", "Gamma", "Alfa")


def test_tidligere_frist_flytter_raden_opp(page, rader):
    alfa, _, gamma = rader
    tast(page, gamma.frist, "03032028")
    alfa.notat.focus()
    expect(gamma.beskjed).to_have_text("Frist lagret.")
    sjekk_rekkefolge(page, "Gamma", "Alfa", "Beta")


def test_uten_frist_havner_raden_etter_de_med_frist(page, rader):
    alfa, beta, _ = rader
    alfa.frist.focus()
    for tast_ in ["Backspace", "ArrowRight", "Backspace", "ArrowRight", "Backspace"]:
        page.keyboard.press(tast_)
    beta.notat.focus()
    expect(alfa.beskjed).to_have_text("Frist fjernet.")
    sjekk_rekkefolge(page, "Beta", "Gamma", "Alfa")


def test_de_andre_radene_beholder_fokus_tekst_og_feil(page, rader):
    alfa, beta, gamma = rader
    gamma.frist.press("Backspace")  # ufullstendig dato
    ventende: list[Route] = []
    page.route(ALFAS_API, ventende.append)
    with page.expect_request(ALFAS_API):
        tast(page, alfa.frist, "07072028")
        tast(page, beta.notat, "Ring")
    sjekk_rekkefolge(page, "Alfa", "Beta", "Gamma")  # svaret er ikke kommet ennå
    ventende[0].continue_()
    expect(alfa.beskjed).to_have_text("Frist lagret.")
    sjekk_rekkefolge(page, "Beta", "Gamma", "Alfa")

    page.keyboard.type(" Kari")  # skriver videre der markøren sto
    expect(beta.notat).to_have_value("Ring Kari")
    expect(gamma.frist).to_have_accessible_description("Skriv hele datoen.")
    assert gamma.frist.evaluate("felt => felt.validity.badInput")


def test_raden_du_star_i_blir_staende_pa_skjermen(page, rader):
    alfa, beta, _ = rader
    ventende: list[Route] = []
    page.route(ALFAS_API, ventende.append)
    with page.expect_request(ALFAS_API):
        tast(page, alfa.frist, "07072028")
        beta.notat.focus()
    # Radene over må være delvis ute av bildet, ellers er det ikke noe å rulle tilbake
    beta.rad.evaluate("rad => scrollBy(0, rad.getBoundingClientRect().top - 50)")
    for_ = beta.notat.bounding_box()
    ventende[0].continue_()
    expect(alfa.beskjed).to_have_text("Frist lagret.")
    sjekk_rekkefolge(page, "Beta", "Gamma", "Alfa")
    # To bilder tegnes, så nettleserens egen justering av rullingen også er ferdig
    page.screenshot()
    page.screenshot()
    assert beta.notat.bounding_box()["y"] == pytest.approx(for_["y"], abs=1)


def test_klikk_i_en_annen_rad_treffer_selv_om_listen_skal_flyttes(page, rader):
    alfa, beta, _ = rader
    tast(page, alfa.frist, "07072028")
    beta.slett.hover()
    page.mouse.down()  # flytter fokus, så fristen lagres før knappen er sluppet
    expect(alfa.beskjed).to_have_text("Frist lagret.")
    sjekk_rekkefolge(page, "Alfa", "Beta", "Gamma")
    page.mouse.up()
    expect(beta.rad.get_by_text("Slette søknaden og notatet?")).to_be_visible()
    sjekk_rekkefolge(page, "Beta", "Gamma", "Alfa")


def test_raden_star_til_fristen_er_bekreftet(page, rader):
    alfa, beta, _ = rader
    page.route(ALFAS_API, lambda route: route.abort())
    tast(page, alfa.frist, "07072028")
    beta.notat.focus()
    expect(alfa.beskjed).to_contain_text("Ikke lagret.")
    sjekk_rekkefolge(page, "Alfa", "Beta", "Gamma")

    page.unroute(ALFAS_API)
    alfa.rad.get_by_role("button", name="Prøv igjen").click()
    expect(alfa.beskjed).to_have_text("Frist lagret.")
    sjekk_rekkefolge(page, "Beta", "Gamma", "Alfa")
