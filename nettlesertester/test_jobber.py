from pathlib import Path
from types import SimpleNamespace

import pytest
from playwright.sync_api import Page, expect

from jobbsok import soknader, tjeneste
from jobbsok.modell import Jobb


def test_varsler_nar_en_kilde_er_nede(page: Page):
    page.goto("/")
    expect(page.get_by_role("heading", name="1 jobb som passer deg")).to_be_visible()
    # Klokken står på 12.00, og NAV får to minutters pause etter en feil
    expect(page.locator("#kildevarsel")).to_have_text(
        "NAV svarte ikke, og kan prøves igjen kl. 12:02. Viser bare annonser fra TIHLDE."
    )
    expect(page.get_by_role("link", name="Sommerjobb")).to_be_visible()


def test_lagre_forklarer_at_jobben_er_skjult_av_preferansene(page: Page):
    page.goto("/")
    knapp = page.get_by_role("button", name="Lagre Sommerjobb")
    expect(knapp).to_be_visible()
    # Som når preferansene endres i en annen fane. Annonsen finnes fortsatt hos kilden
    with Path("preferanser.toml").open("a", encoding="utf-8") as fil:
        fil.write('\nutelukk_ord = ["sommerjobb"]')
    knapp.click()
    expect(page.get_by_role("alert")).to_have_text(
        "Ikke lagret. Jobben er ikke i gjeldende søk lenger. Last siden på nytt."
    )


@pytest.fixture
def ulike_typer(monkeypatch):
    def lag(id_: str, tittel: str, **felter) -> Jobb:
        return Jobb("tihlde", id_, tittel, "Eksempel AS", "Oslo", "https://example.com", **felter)

    jobber = [
        lag("1", "Jobb A", type="sommerjobb", fagomrade="IT"),
        lag("2", "Jobb B", type="heltid"),
        lag("3", "Jobb C"),
    ]
    kilde = SimpleNamespace(__name__="falsk_tihlde", hent=lambda: jobber)
    monkeypatch.setitem(tjeneste.KILDER, "tihlde", kilde)


def test_viser_bare_valgt_type(page: Page, ulike_typer):
    page.goto("/")
    typer = page.get_by_label("Type")
    # Bare typene som finnes, kan velges. «Deltid» ville gitt en tom liste
    expect(typer.locator("option")).to_have_text(
        ["Alle typer", "Sommerjobb (1)", "Heltid (1)", "Ukjent type (1)"]
    )
    titler = page.locator("#liste h2")
    typer.select_option("sommerjobb")
    expect(titler).to_have_text(["Jobb A"])
    # En jobb uten type kan også finnes igjen
    typer.select_option("ukjent")
    expect(titler).to_have_text(["Jobb C"])
    typer.select_option("")
    expect(titler).to_have_count(3)


def test_viser_type_og_fagomrade(page: Page, ulike_typer):
    page.goto("/")
    expect(page.locator(".om")).to_have_text(["Sommerjobb · IT", "Heltid", "Ukjent type"])


def test_nullstill_tar_ogsa_bort_typen(page: Page, ulike_typer):
    page.goto("/")
    page.get_by_label("Type").select_option("sommerjobb")
    page.get_by_role("searchbox").fill("finnes ikke")
    page.get_by_role("button", name="Nullstill søket").click()
    expect(page.locator("#liste h2")).to_have_count(3)
    expect(page.get_by_label("Type")).to_have_value("")


@pytest.fixture
def lagret_fra_nav():
    """Samme jobb som TIHLDE har, lagret mens den lå hos NAV."""
    for nr in range(5):
        annen = Jobb("nav", f"annen-{nr}", f"Annen {nr}", "Firma", "", "https://example.com")
        soknader.lagre(annen)
    soknader.lagre(
        Jobb("nav", "a 1", "Sommerjobb 2027", "Eksempel", "Trondheim", "https://example.com")
    )


def test_varsler_nar_jobben_ligner_pa_en_lagret(page: Page, lagret_fra_nav):
    page.goto("/")
    page.get_by_role("button", name="Lagre Sommerjobb").click()
    expect(page.get_by_role("alert")).to_have_text("Du har kanskje lagret denne.")
    vis = page.get_by_role("link", name="Vis søknad")
    expect(vis).to_be_focused()  # knappen som hadde fokus, er borte
    assert soknader.hent("tihlde", "1") is None

    vis.click()
    tittel = page.get_by_role("link", name="Sommerjobb 2027")
    expect(tittel).to_be_focused()
    expect(tittel).to_be_in_viewport()


def test_lagre_likevel(page: Page, lagret_fra_nav):
    page.goto("/")
    page.get_by_role("button", name="Lagre Sommerjobb").click()
    page.get_by_role("button", name="Lagre Sommerjobb likevel").click()
    expect(page.get_by_role("link", name="Sommerjobb er lagret")).to_be_focused()
    expect(page.get_by_role("alert")).to_have_count(0)
    assert soknader.hent("tihlde", "1")
    assert soknader.hent("nav", "a 1")
