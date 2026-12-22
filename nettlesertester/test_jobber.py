from playwright.sync_api import Page, expect


def test_varsler_nar_en_kilde_er_nede(page: Page):
    page.goto("/")
    expect(page.get_by_role("heading", name="1 jobb som passer deg")).to_be_visible()
    # Klokken står på 12.00, og NAV får to minutters pause etter en feil
    expect(page.locator("#kildevarsel")).to_have_text(
        "NAV svarte ikke, og kan prøves igjen kl. 12:02. Viser bare annonser fra TIHLDE."
    )
    expect(page.get_by_role("link", name="Sommerjobb")).to_be_visible()
