import re

import pytest
from fastapi.testclient import TestClient

from jobbsok import api
from jobbsok.modell import Jobb
from jobbsok.rangering import RangertJobb


def lag_rangert(id_: str, tittel: str, poeng: int) -> RangertJobb:
    jobb = Jobb("nav", id_, tittel, "Firma", "Trondheim", f"https://example.com/{id_}")
    return RangertJobb(jobb, poeng, {"utvikler": poeng} if poeng else {})


@pytest.fixture
def klient(monkeypatch) -> TestClient:
    """API-et med to faste jobber i stedet for ekte kilder."""
    jobber = [lag_rangert("1", "Utvikler", 4), lag_rangert("2", "Kokk", 0)]
    monkeypatch.setattr(api, "les_preferanser", lambda: {})
    monkeypatch.setattr(api, "finn_jobber", lambda _: jobber)
    return TestClient(api.app)


def test_liste_beholder_rekkefolgen(klient):
    svar = klient.get("/jobber")
    assert svar.status_code == 200
    assert [j["id"] for j in svar.json()] == ["nav-1", "nav-2"]


def test_hent_en_jobb(klient):
    svar = klient.get("/jobber/nav-1")
    assert svar.status_code == 200
    assert svar.json() == {
        "id": "nav-1",
        "kilde": "nav",
        "tittel": "Utvikler",
        "arbeidsgiver": "Firma",
        "sted": "Trondheim",
        "url": "https://example.com/1",
        "frist": None,
        "poeng": 4,
        "treff": {"utvikler": 4},
    }


def test_ukjent_id_gir_404(klient):
    svar = klient.get("/jobber/nav-999")
    assert svar.status_code == 404
    assert svar.json() == {"detail": "Fant ikke jobben"}


def test_ingen_jobber_gir_tom_liste(klient):
    api.app.dependency_overrides[api.hent_jobber] = lambda: []
    try:
        svar = klient.get("/jobber")
    finally:
        api.app.dependency_overrides.clear()
    assert svar.status_code == 200
    assert svar.json() == []


def test_forsiden_er_nettsiden(klient):
    svar = klient.get("/")
    assert svar.status_code == 200
    assert svar.headers["content-type"].startswith("text/html")


def test_alle_filene_nettsiden_bruker_finnes(klient):
    html = klient.get("/").text
    css = klient.get("/stil.css").text
    filer = re.findall(r'(?:src|href)="([^"]+)"', html) + re.findall(r"url\(([^)]+)\)", css)

    assert {"app.js", "stil.css", "brygger.svg", "dm-sans-400.ttf"} <= set(filer)
    for fil in filer:
        assert klient.get(f"/{fil}").status_code == 200, fil
