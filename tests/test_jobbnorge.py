import json
from pathlib import Path

import httpx
import pytest

from jobbsok.filter import filtrer
from jobbsok.kilder import Ufullstendig, jobbnorge
from jobbsok.modell import Jobb

DATA = Path(__file__).parent / "data" / "jobbnorge_jobs.json"


@pytest.fixture
def svar() -> dict:
    """Fiktive annonser i samme format som API-et."""
    return json.loads(DATA.read_text(encoding="utf-8"))


@pytest.fixture
def jobber(svar) -> list[Jobb]:
    return jobbnorge.parse(svar["jobs"])


def test_felter_mappes_riktig(jobber):
    # Sammenligner hele objektet, så adresse og annonsetekst ikke kan snike seg med
    assert jobber[0] == Jobb(
        kilde="jobbnorge",
        id="1001",
        tittel="Sommerjobb som utvikler",
        arbeidsgiver="Eksempel universitet",
        sted="Trondheim",
        url="https://www.jobbnorge.no/ledige-stillinger/stilling/1001",
        frist="2027-01-31",
        type="sommerjobb",
    )


def test_avdelingen_vises_nar_annonsen_ber_om_det(jobber):
    assert jobber[1].arbeidsgiver == "Fiktiv Kunde"


def test_flere_steder_uten_gjentakelser(jobber):
    assert jobber[1].sted == "Oslo, Tromsø, Romsa"


@pytest.mark.parametrize("sted", ["Oslo", "Tromsø", "Romsa"])
def test_stedsfilteret_treffer_alle_stedene(jobber, sted):
    assert jobber[1] in filtrer(jobber, {"steder": [sted]})


def test_utlandet_uten_kommune_gir_tomt_sted(jobber):
    assert jobber[2].sted == ""


@pytest.mark.parametrize("deadline", ["Løpende", "Snarest", "", None])
def test_uten_dato_gir_ingen_frist(deadline):
    assert jobbnorge.parse([{"id": 1, "deadline": deadline}])[0].frist is None


def test_manglende_felter_krasjer_ikke():
    jobb = jobbnorge.parse([{"id": 1}])[0]
    assert (jobb.id, jobb.tittel, jobb.arbeidsgiver, jobb.sted, jobb.frist) == (
        "1",
        "",
        "",
        "",
        None,
    )


def test_ingen_annonser():
    assert jobbnorge.parse([]) == []


@pytest.fixture
def falsk_jobbnorge(monkeypatch):
    """Bytter ut nettet. Testen sender inn funksjonen som svarer på forespørslene."""
    ekte_klient = httpx.Client

    def bruk(svar) -> None:
        monkeypatch.setattr(
            jobbnorge.httpx,
            "Client",
            lambda **kwargs: ekte_klient(transport=httpx.MockTransport(svar), **kwargs),
        )

    return bruk


def test_henter_alle_med_ett_kall(falsk_jobbnorge, svar):
    kall = []

    def svarer(request: httpx.Request) -> httpx.Response:
        kall.append(dict(request.url.params))
        return httpx.Response(200, json=svar)

    falsk_jobbnorge(svarer)
    assert [j.id for j in jobbnorge.hent()] == ["1001", "1002", "1003"]
    # Antallet må sendes med. Ellers bestemmer Jobbnorge hvor mange vi får
    assert kall == [{"results": "5000"}]


def test_sier_fra_nar_det_kan_finnes_flere(falsk_jobbnorge, svar, caplog):
    falsk_jobbnorge(lambda request: httpx.Response(200, json=svar))
    with pytest.raises(Ufullstendig) as feil:
        jobbnorge.hent(maks_annonser=3)
    # Jobbene som ble hentet, skal fortsatt kunne vises
    assert [j.id for j in feil.value.jobber] == ["1001", "1002", "1003"]
    assert "stoppet etter 3 annonser" in caplog.text


@pytest.mark.parametrize(
    "svar",
    [httpx.Response(503), httpx.Response(200, text="<html>ikke JSON</html>")],
    ids=["nede", "ikke JSON"],
)
def test_feil_kastes_videre(falsk_jobbnorge, svar):
    # En tom liste ville sett ut som om Jobbnorge ikke hadde noen annonser
    falsk_jobbnorge(lambda request: svar)
    with pytest.raises((httpx.HTTPError, ValueError)):
        jobbnorge.hent()
