import json
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
import pytest

from jobbsok.kilder import Ufullstendig, nav
from jobbsok.modell import Detaljer

DATA = Path(__file__).parent / "data" / "nav_feed.json"


@pytest.fixture
def oppforinger() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))["items"]


def test_bare_aktive_annonser(oppforinger):
    jobber = nav.parse(oppforinger)
    # cccc er inaktiv, og bbbb ble inaktiv i en senere oppføring
    assert [j.id for j in jobber] == ["aaaa"]


def test_felter_mappes_riktig(oppforinger):
    jobb = nav.parse(oppforinger)[0]
    assert jobb.kilde == "nav"
    assert jobb.tittel == "Studentassistent i IT-støtte"
    assert jobb.arbeidsgiver == "Eksempel AS"
    assert jobb.sted == "Trondheim"
    assert jobb.url == "https://arbeidsplassen.nav.no/stillinger/stilling/aaaa"
    assert jobb.frist is None


def test_siste_versjon_vinner(oppforinger):
    # Snur vi rekkefølgen, er bbbb sin siste versjon ACTIVE
    jobber = nav.parse(list(reversed(oppforinger)))
    assert {j.id for j in jobber} == {"aaaa", "bbbb"}
    bbbb = next(j for j in jobber if j.id == "bbbb")
    assert bbbb.sted == "Nordre Follo"


def test_tom_feed():
    assert nav.parse([]) == []


def _klient(tekst: str) -> httpx.Client:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=tekst))
    return httpx.Client(transport=transport)


def test_henter_token_fra_tekst():
    tekst = "Current public token for Nav Job Vacancy Feed:\neyJabc.def-123.ghi_456"
    assert nav._hent_token(_klient(tekst)) == "eyJabc.def-123.ghi_456"


def test_token_mangler():
    with pytest.raises(ValueError):
        nav._hent_token(_klient("ingen token her"))


def test_null_felter_krasjer_ikke():
    entry = {"uuid": "x", "status": "ACTIVE", "title": "T", "businessName": None, "municipal": None}
    jobb = nav.parse([{"_feed_entry": entry}])[0]
    assert jobb.arbeidsgiver == ""
    assert jobb.sted == ""


def test_rydder_linjeskift_og_doble_mellomrom():
    entry = {"uuid": "x", "status": "ACTIVE", "title": "Vi søker\nHR-sjef  nå"}
    assert nav.parse([{"_feed_entry": entry}])[0].tittel == "Vi søker HR-sjef nå"


@pytest.fixture
def falsk_nav(monkeypatch):
    """Later som NAV har tre sider med én aktiv annonse på hver."""

    def svar(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/publicToken":
            return httpx.Response(200, text="eyJabc.def.ghi")
        siste_del = request.url.path.split("/")[-1]
        nr = 1 if siste_del == "feed" else int(siste_del)
        entry = {"uuid": str(nr), "status": "ACTIVE", "title": f"Jobb {nr}"}
        neste = str(nr + 1) if nr < 3 else None
        side = {
            "items": [{"_feed_entry": entry}],
            "next_id": neste,
            "next_url": f"/api/v1/feed/{neste}" if neste else None,
        }
        return httpx.Response(200, json=side)

    ekte_klient = httpx.Client
    monkeypatch.setattr(
        nav.httpx,
        "Client",
        lambda **kwargs: ekte_klient(transport=httpx.MockTransport(svar), **kwargs),
    )


def test_henter_alle_sider(falsk_nav, caplog):
    assert [j.id for j in nav.hent()] == ["1", "2", "3"]
    assert "stoppet etter" not in caplog.text


def test_henter_endringer_fra_de_siste_14_dagene(monkeypatch):
    # Med 7 dager forsvant annonser som fortsatt var aktive
    ekte_klient = httpx.Client
    fra = []

    def svar(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/publicToken":
            return httpx.Response(200, text="eyJabc.def.ghi")
        fra.append(parsedate_to_datetime(request.headers["If-Modified-Since"]))
        return httpx.Response(200, json={"items": [], "next_id": None})

    monkeypatch.setattr(
        nav.httpx,
        "Client",
        lambda **kwargs: ekte_klient(transport=httpx.MockTransport(svar), **kwargs),
    )
    nav.hent()
    alder = datetime.now(UTC) - fra[0]
    assert timedelta(days=14) <= alder < timedelta(days=14, minutes=1)


def test_advarer_nar_sidegrensen_nas(falsk_nav, caplog):
    with pytest.raises(Ufullstendig) as feil:
        nav.hent(maks_sider=2)
    # Jobbene som ble hentet, skal fortsatt kunne vises
    assert [j.id for j in feil.value.jobber] == ["1", "2"]
    assert "stoppet etter 2 sider" in caplog.text


def test_feil_kastes_videre(monkeypatch):
    # En tom liste ville sett ut som om NAV ikke hadde noen annonser
    ekte_klient = httpx.Client
    nede = httpx.MockTransport(lambda request: httpx.Response(503))
    monkeypatch.setattr(nav.httpx, "Client", lambda **kwargs: ekte_klient(transport=nede, **kwargs))
    with pytest.raises(httpx.HTTPError):
        nav.hent()


@pytest.mark.parametrize(
    ("tekst", "frist"),
    [
        ("2027-01-11T00:00:00", "2027-01-11"),
        ("2026-12-28T00:00:00Z", "2026-12-28"),
        ("2027-02-28", "2027-02-28"),
        ("17.01.2027", "2027-01-17"),
        ("Snarest", None),
        ("Søknader behandles løpende", None),
        ("", None),
        (None, None),
    ],
)
def test_frist_i_alle_formatene_nav_bruker(tekst, frist):
    assert nav.parse_detaljer({"applicationDue": tekst}).frist == frist


def test_detaljer_tar_bare_med_det_som_vises():
    # Sammenligner hele objektet, så annonsetekst og kontaktpersoner ikke kan snike seg med
    annonse = {
        "title": "Sommerstudenter",
        "description": "<p>Fiktiv annonse</p>",
        "contactList": [{"name": "Oppdiktet Person"}],
        "applicationDue": "2027-01-11T00:00:00",
        "engagementtype": "Sesong",
        "extent": "Heltid",
        "occupationCategories": [
            {"level1": "IT", "level2": "Utvikling"},
            {"level1": "IT", "level2": "Drift"},
            {"level1": "Natur og miljø", "level2": "Annet"},
        ],
    }
    assert nav.parse_detaljer(annonse) == Detaljer("2027-01-11", "sommerjobb", "IT, Natur og miljø")


def test_tomme_detaljer_krasjer_ikke():
    assert nav.parse_detaljer({}) == Detaljer()
    assert nav.parse_detaljer({"title": None, "occupationCategories": None}) == Detaljer()


@pytest.fixture
def detaljkall(monkeypatch) -> list[str]:
    """NAV der annonsen "borte" gir 404, "rot" ikke er JSON, og "treg" aldri svarer.

    Listen fylles med id-ene det blir spurt om.
    """
    kall = []

    def svar(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/publicToken":
            return httpx.Response(200, text="eyJabc.def.ghi")
        assert request.headers["Authorization"] == "Bearer eyJabc.def.ghi"
        id_ = request.url.path.removeprefix("/api/v1/feedentry/")
        kall.append(id_)
        if id_ == "borte":
            return httpx.Response(404)
        if id_ == "rot":
            return httpx.Response(200, text="ikke json")
        if id_ == "treg":
            raise httpx.ReadTimeout("treg")
        return httpx.Response(200, json={"uuid": id_, "ad_content": {"extent": "Deltid"}})

    ekte_klient = httpx.Client
    monkeypatch.setattr(
        nav.httpx,
        "Client",
        lambda **kwargs: ekte_klient(transport=httpx.MockTransport(svar), **kwargs),
    )
    return kall


def test_en_annonse_uten_detaljer_stopper_ikke_resten(detaljkall):
    deltid = Detaljer(type="deltid")
    assert nav.hent_detaljer(["a", "borte", "rot", "b"]) == {"a": deltid, "b": deltid}


def test_stopper_nar_nav_ikke_svarer(detaljkall):
    # Ellers ville siden ventet på et tidsavbrudd for hver annonse
    assert list(nav.hent_detaljer(["a", "treg", "b"])) == ["a"]
    assert detaljkall == ["a", "treg"]
