import re

import pytest
from fastapi.testclient import TestClient

from jobbsok import api
from jobbsok.modell import Jobb
from jobbsok.rangering import RangertJobb
from jobbsok.tjeneste import Kildestatus


def lag_rangert(id_: str, tittel: str, poeng: int) -> RangertJobb:
    jobb = Jobb("nav", id_, tittel, "Firma", "Trondheim", f"https://example.com/{id_}")
    return RangertJobb(jobb, poeng, {"utvikler": poeng} if poeng else {})


@pytest.fixture
def klient(monkeypatch, tmp_path) -> TestClient:
    """API-et med to faste jobber og en midlertidig database."""
    jobber = [lag_rangert("1", "Utvikler", 4), lag_rangert("2", "Kokk", 0)]
    monkeypatch.setattr(api, "les_preferanser", lambda: {})
    monkeypatch.setattr(api, "finn_jobber", lambda _: jobber)
    monkeypatch.setattr(api, "DATABASE", tmp_path / "test.db")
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
        "type": None,
        "fagomrade": None,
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


def test_status_for_kildene(klient, monkeypatch):
    status = [Kildestatus("nav", "feil", 0, 90.2), Kildestatus("tihlde", "ok", 12, 3000)]
    monkeypatch.setattr(api, "kildestatus", lambda _: status)
    svar = klient.get("/kilder")
    assert svar.status_code == 200
    # Sekundene rundes opp, så ingen prøver igjen for tidlig
    assert svar.json() == [
        {"navn": "nav", "status": "feil", "antall": 0, "neste_forsok_om": 91},
        {"navn": "tihlde", "status": "ok", "antall": 12, "neste_forsok_om": 3000},
    ]


def test_forsiden_er_nettsiden(klient):
    svar = klient.get("/")
    assert svar.status_code == 200
    assert svar.headers["content-type"].startswith("text/html")


@pytest.mark.parametrize(
    ("side", "skript"),
    [
        ("/", "app.js"),
        ("/soknader.html", "soknader.js"),
        ("/preferanser.html", "preferanser.js"),
    ],
)
def test_alle_filene_nettsiden_bruker_finnes(klient, side, skript):
    html = klient.get(side).text
    css = klient.get("/stil.css").text
    filer = re.findall(r'(?:src|href)="([^"]+)"', html) + re.findall(r"url\(([^)]+)\)", css)

    assert {
        skript,
        "felles.js",
        "soknader.html",
        "preferanser.html",
        "stil.css",
        "brygger.svg",
        "dm-sans-400.ttf",
    } <= set(filer)
    for fil in filer:
        assert klient.get(f"/{fil}").status_code == 200, fil


LAGRET = {
    "id": "nav-1",
    "kilde": "nav",
    "tittel": "Utvikler",
    "arbeidsgiver": "Firma",
    "url": "https://example.com/1",
    "frist": None,
    "status": "lagret",
    "notat": "",
}


def test_ingen_soknader_gir_tom_liste(klient):
    svar = klient.get("/soknader")
    assert svar.status_code == 200
    assert svar.json() == []


def test_lagre_soknad(klient):
    svar = klient.post("/soknader", json={"id": "nav-1"})
    assert svar.status_code == 201
    assert svar.json() == LAGRET
    assert klient.get("/soknader").json() == [LAGRET]


def test_dobbel_lagring_gir_409_og_beholder_notatet(klient):
    klient.post("/soknader", json={"id": "nav-1"})
    klient.patch("/soknader/nav-1", json={"notat": "Ring Kari"})

    svar = klient.post("/soknader", json={"id": "nav-1"})

    assert svar.status_code == 409
    assert svar.json() == {"detail": "Jobben er lagret fra før"}
    assert klient.get("/soknader").json() == [LAGRET | {"notat": "Ring Kari"}]


def test_ukjent_jobb_kan_ikke_lagres(klient):
    svar = klient.post("/soknader", json={"id": "nav-999"})
    assert svar.status_code == 404
    assert klient.get("/soknader").json() == []


@pytest.mark.parametrize("data", [{}, {"id": None}, {"id": "nav-1", "tittel": "Min egen"}])
def test_ugyldig_ny_soknad_gir_422(klient, data):
    assert klient.post("/soknader", json=data).status_code == 422
    assert klient.get("/soknader").json() == []


def test_endre_bare_feltene_som_sendes(klient):
    klient.post("/soknader", json={"id": "nav-1"})
    klient.patch("/soknader/nav-1", json={"notat": "Ring Kari", "frist": "2027-01-15"})

    svar = klient.patch("/soknader/nav-1", json={"status": "søkt"})

    assert svar.status_code == 200
    forventet = LAGRET | {"status": "søkt", "notat": "Ring Kari", "frist": "2027-01-15"}
    assert svar.json() == forventet
    assert klient.get("/soknader").json() == [forventet]


def test_null_fjerner_fristen(klient):
    klient.post("/soknader", json={"id": "nav-1"})
    klient.patch("/soknader/nav-1", json={"frist": "2027-01-15"})

    svar = klient.patch("/soknader/nav-1", json={"frist": None})

    assert svar.status_code == 200
    assert svar.json()["frist"] is None


@pytest.mark.parametrize(
    "data",
    [
        {"status": "ukjent"},
        {"status": None},
        {"notat": None},
        {"notat": 5},
        {"frist": "15.01.2027"},
        {"frist": ""},
        {"tittel": "Min egen"},
        # Ett gyldig felt skal ikke lagres når et annet er ugyldig
        {"notat": "Hei", "status": "ukjent"},
    ],
)
def test_ugyldig_endring_gir_422_og_endrer_ingenting(klient, data):
    klient.post("/soknader", json={"id": "nav-1"})

    assert klient.patch("/soknader/nav-1", json=data).status_code == 422

    assert klient.get("/soknader").json() == [LAGRET]


def test_slett_soknad(klient):
    klient.post("/soknader", json={"id": "nav-1"})
    klient.post("/soknader", json={"id": "nav-2"})

    svar = klient.delete("/soknader/nav-1")

    assert svar.status_code == 204
    assert svar.content == b""
    assert [s["id"] for s in klient.get("/soknader").json()] == ["nav-2"]


def test_ukjent_soknad_gir_404(klient):
    for svar in (
        klient.patch("/soknader/nav-1", json={"status": "søkt"}),
        klient.delete("/soknader/nav-1"),
    ):
        assert svar.status_code == 404
        assert svar.json() == {"detail": "Fant ikke søknaden"}


def test_soknaden_finnes_selv_om_annonsen_er_borte(klient, monkeypatch):
    klient.post("/soknader", json={"id": "nav-1"})
    monkeypatch.setattr(api, "finn_jobber", lambda _: [])

    assert klient.get("/soknader").json() == [LAGRET]
    assert klient.patch("/soknader/nav-1", json={"status": "avslag"}).status_code == 200
    assert klient.delete("/soknader/nav-1").status_code == 204


def test_kilde_med_bindestrek_i_navnet(klient, monkeypatch):
    jobb = Jobb("finn-demo", "a-1", "Utvikler", "Firma", "Trondheim", "https://example.com")
    monkeypatch.setattr(api, "finn_jobber", lambda _: [RangertJobb(jobb, 0, {})])

    assert klient.post("/soknader", json={"id": "finn-demo-a-1"}).status_code == 201
    svar = klient.patch("/soknader/finn-demo-a-1", json={"status": "søkt"})

    assert (svar.json()["id"], svar.json()["status"]) == ("finn-demo-a-1", "søkt")


PREFERANSER = {
    "steder": ["Trondheim"],
    "utelukk_ord": ["servitør"],
    "min_poeng": 1,
    "poeng": {"utvikler": 4, "senior": -6},
}


@pytest.fixture
def mappe(monkeypatch, tmp_path):
    """Kjører i en midlertidig mappe med egen eksempelfil, så ekte preferanser ikke røres."""
    eksempel = """\
kilder = ["finn-demo"]
steder = ["Trondheim"]
utelukk_ord = ["servitør"]
min_poeng = 1

[poeng]
utvikler = 4
senior = -6
"""
    (tmp_path / "eksempel-preferanser.toml").write_text(eksempel, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def hent_versjon(klient: TestClient) -> str:
    return klient.get("/preferanser").json()["versjon"]


def test_hent_preferanser(mappe):
    svar = TestClient(api.app).get("/preferanser")
    assert svar.status_code == 200
    assert svar.json() == PREFERANSER | {"versjon": svar.json()["versjon"]}


def test_tomme_preferanser_gir_tomme_felter(mappe):
    (mappe / "preferanser.toml").write_text("", encoding="utf-8")
    svar = TestClient(api.app).get("/preferanser").json()
    del svar["versjon"]
    assert svar == {"steder": [], "utelukk_ord": [], "min_poeng": None, "poeng": {}}


def test_nye_preferanser_gir_ny_rangering_uten_omstart(mappe):
    klient = TestClient(api.app)
    assert [j["poeng"] for j in klient.get("/jobber").json()] == [4]

    nye = PREFERANSER | {"min_poeng": None, "poeng": {"utvikler": 2, "senior": 7}}
    svar = klient.put("/preferanser", json=nye | {"versjon": hent_versjon(klient)})

    assert svar.status_code == 200
    assert svar.json() == nye | {"versjon": hent_versjon(klient)}
    assert klient.get("/preferanser").json() == svar.json()
    jobber = klient.get("/jobber").json()
    assert [(j["tittel"], j["poeng"]) for j in jobber] == [
        ("Senior utvikler", 9),
        ("Sommerjobb som utvikler 2027", 2),
    ]


@pytest.mark.parametrize(
    "endring",
    [
        {"steder": [""]},
        {"steder": "Trondheim"},
        {"utelukk_ord": [" "]},
        {"min_poeng": "1"},
        {"min_poeng": 1.5},
        {"poeng": {"": 4}},
        {"poeng": {"utvikler": None}},
        {"poeng": {"utvikler": True}},
        {"poeng": {"utvikler": 101}},
        {"poeng": {"IT": 3, "it": 3}},
        {"kilder": ["nav"]},
    ],
)
def test_ugyldige_preferanser_gir_422_og_lagres_ikke(mappe, endring):
    klient = TestClient(api.app)
    data = PREFERANSER | {"versjon": hent_versjon(klient)} | endring
    svar = klient.put("/preferanser", json=data)
    assert svar.status_code == 422
    assert not (mappe / "preferanser.toml").exists()


@pytest.mark.parametrize("felt", [*PREFERANSER, "versjon"])
def test_alle_preferansene_maa_sendes(mappe, felt):
    klient = TestClient(api.app)
    data = PREFERANSER | {"versjon": hent_versjon(klient)}
    del data[felt]
    assert klient.put("/preferanser", json=data).status_code == 422


def test_preferanser_med_gammel_versjon_gir_409_og_lagres_ikke(mappe):
    klient = TestClient(api.app)
    gammel = hent_versjon(klient)
    forste = PREFERANSER | {"steder": ["Bergen"], "versjon": gammel}
    assert klient.put("/preferanser", json=forste).status_code == 200

    svar = klient.put("/preferanser", json=PREFERANSER | {"min_poeng": 3, "versjon": gammel})

    assert svar.status_code == 409
    assert svar.json() == {"detail": "Preferansene er endret siden de ble hentet"}
    lagret = klient.get("/preferanser").json()
    assert (lagret["steder"], lagret["min_poeng"]) == (["Bergen"], 1)
