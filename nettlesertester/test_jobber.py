from pathlib import Path

from playwright.sync_api import Page, expect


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
