import json
from pathlib import Path

import httpx
import pytest

from jobbsok.kilder import Ufullstendig, tihlde
from jobbsok.modell import Jobb

DATA = Path(__file__).parent / "data" / "tihlde_jobs.json"


@pytest.fixture
def annonser() -> list[dict]:
    """Fiktive annonser i samme format som API-et."""
    return json.loads(DATA.read_text(encoding="utf-8"))["items"]


def test_utgatte_annonser_fjernes(annonser):
    assert [j.id for j in tihlde.parse(annonser)] == ["aaaa", "cccc"]


def test_felter_mappes_riktig(annonser):
    # Sammenligner hele objektet, så e-post og annonsetekst ikke kan snike seg med
    assert tihlde.parse(annonser)[0] == Jobb(
        kilde="tihlde",
        id="aaaa",
        tittel="Sommerjobb som utvikler",
        arbeidsgiver="Eksempel AS",
        sted="Trondheim",
        url="https://tihlde.org/annonser/aaaa",
        frist="2027-01-17",
        type="sommerjobb",
    )


@pytest.mark.parametrize(
    ("job_type", "forventet"),
    [("part_time", "deltid"), ("full_time", "heltid"), ("noe_nytt", None), (None, None)],
)
def test_type(job_type, forventet):
    assert tihlde.parse([{"id": "x", "jobType": job_type}])[0].type == forventet


def test_uten_frist(annonser):
    assert tihlde.parse(annonser)[1].frist is None


def test_manglende_felter_krasjer_ikke():
    jobb = tihlde.parse([{"id": "x", "title": "T", "company": None}])[0]
    assert (jobb.arbeidsgiver, jobb.sted, jobb.frist) == ("", "", None)


def test_ingen_annonser():
    assert tihlde.parse([]) == []


@pytest.fixture
def falsk_tihlde(monkeypatch):
    """Bytter ut nettet. Testen sender inn funksjonen som svarer på forespørslene."""
    ekte_klient = httpx.Client

    def bruk(svar) -> None:
        monkeypatch.setattr(
            tihlde.httpx,
            "Client",
            lambda **kwargs: ekte_klient(transport=httpx.MockTransport(svar), **kwargs),
        )

    return bruk


def _tre_sider(request: httpx.Request) -> httpx.Response:
    """Tre sider (0, 1 og 2) med én annonse på hver."""
    nr = int(request.url.params["page"])
    side = {
        "items": [{"id": str(nr), "title": f"Jobb {nr}", "expired": False}],
        "nextPage": nr + 1 if nr < 2 else None,
    }
    return httpx.Response(200, json=side)


def test_henter_alle_sider(falsk_tihlde, caplog):
    falsk_tihlde(_tre_sider)
    assert [j.id for j in tihlde.hent()] == ["0", "1", "2"]
    assert "stoppet etter" not in caplog.text


def test_advarer_nar_sidegrensen_nas(falsk_tihlde, caplog):
    falsk_tihlde(_tre_sider)
    with pytest.raises(Ufullstendig) as feil:
        tihlde.hent(maks_sider=2)
    # Jobbene som ble hentet, skal fortsatt kunne vises
    assert [j.id for j in feil.value.jobber] == ["0", "1"]
    assert "stoppet etter 2 sider" in caplog.text


@pytest.mark.parametrize(
    "svar",
    [httpx.Response(503), httpx.Response(200, text="<html>ikke JSON</html>")],
    ids=["nede", "ikke JSON"],
)
def test_feil_kastes_videre(falsk_tihlde, svar):
    # En tom liste ville sett ut som om TIHLDE ikke hadde noen annonser
    falsk_tihlde(lambda request: svar)
    with pytest.raises((httpx.HTTPError, ValueError)):
        tihlde.hent()
