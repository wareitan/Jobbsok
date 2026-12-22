"""Starter API-et og nettsiden for nettlesertestene, med oppdiktede jobber og midlertidige filer.

Ingenting går ut av maskinen: Kildene er byttet ut, og Chrome slår bare opp 127.0.0.1.
"""

import threading
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import uvicorn

from jobbsok import tjeneste
from jobbsok.api import app
from jobbsok.modell import Jobb

# Klokken i nettleseren står stille til testen flytter den, så ingen test må vente på ekte
START = "2027-01-04T12:00:00+01:00"
LITT_FOR = "2027-01-04T11:59:00+01:00"


def _nede() -> list[Jobb]:
    raise httpx.ConnectError("oppdiktet feil")


@pytest.fixture(scope="session")
def base_url():
    """API-et på en ledig port. page.goto("/") bruker denne adressen."""
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
    trad = threading.Thread(target=server.run, daemon=True)
    trad.start()
    while not server.started:
        assert trad.is_alive(), "API-et startet ikke"
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    trad.join()


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    """Bruker Chrome på maskinen, så Playwright ikke må laste ned sin egen nettleser."""
    return {
        "channel": "chrome",
        **browser_type_launch_args,
        "args": ["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"],
    }


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "locale": "nb-NO", "timezone_id": "Europe/Oslo"}


@pytest.fixture(autouse=True)
def egne_filer(monkeypatch, tmp_path):
    """Stiene i koden er relative, så databasen og preferansene havner i en midlertidig mappe."""
    monkeypatch.chdir(tmp_path)
    Path("preferanser.toml").write_text('kilder = ["nav", "tihlde"]', encoding="utf-8")


@pytest.fixture(autouse=True)
def kilder(monkeypatch):
    """NAV er nede, og TIHLDE har én jobb."""
    jobb = Jobb("tihlde", "1", "Sommerjobb", "Eksempel AS", "Trondheim", "https://example.com/1")
    falske = {
        "nav": SimpleNamespace(__name__="falsk_nav", hent=_nede),
        "tihlde": SimpleNamespace(__name__="falsk_tihlde", hent=lambda: [jobb]),
    }
    monkeypatch.setattr(tjeneste, "KILDER", falske)
    monkeypatch.setattr(tjeneste, "LAGER", tjeneste.Mellomlager())


@pytest.fixture
def page(page):
    # Klokken går til den stoppes, og kan ikke stilles tilbake. Derfor starter den litt før
    page.clock.install(time=LITT_FOR)
    page.clock.pause_at(START)
    page.set_default_timeout(5000)  # standarden på 30 sekunder gjør en feil i en test treg
    return page
