from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import httpx
import pytest

from jobbsok import __main__ as kommandolinje
from jobbsok import tjeneste
from jobbsok.kilder import Ufullstendig, finn, jobbnorge, nav, tihlde
from jobbsok.modell import Detaljer, Jobb
from jobbsok.rangering import RangertJobb
from jobbsok.tjeneste import (
    FEILPAUSE,
    LEVETID,
    MAKS_DETALJER,
    Kildestatus,
    Mellomlager,
    finn_jobber,
    kildestatus,
    velg_kilder,
)


class FalskKlokke:
    """En klokke testene stiller selv, så de slipper å vente."""

    def __init__(self):
        self.tid = 0.0

    def __call__(self) -> float:
        return self.tid


@pytest.fixture(autouse=True)
def klokke(monkeypatch) -> FalskKlokke:
    """Gir hver test et tomt mellomlager, så testene ikke påvirker hverandre."""
    klokke = FalskKlokke()
    monkeypatch.setattr(tjeneste, "LAGER", Mellomlager(klokke=klokke))
    return klokke


def lag_jobb(kilde: str, tittel: str, sted: str = "Trondheim") -> Jobb:
    return Jobb(
        kilde=kilde,
        id=f"{kilde}-{tittel}",
        tittel=tittel,
        arbeidsgiver="Firma",
        sted=sted,
        url="https://example.com",
    )


def lag_kilde(navn: str, jobber: list[Jobb]) -> SimpleNamespace:
    """En falsk kilde, så testene ikke trenger nett."""
    return SimpleNamespace(__name__=navn, hent=lambda: jobber)


def lag_kilde_med_svar(*svar: list[Jobb] | Exception) -> SimpleNamespace:
    """En falsk kilde som gir ett nytt svar per henting, og teller hentingene i `kall`."""

    def hent() -> list[Jobb]:
        resultat = svar[kilde.kall]
        kilde.kall += 1
        if isinstance(resultat, Exception):
            raise resultat
        return resultat

    kilde = SimpleNamespace(__name__="a", hent=hent, kall=0)
    return kilde


def ider(rangert: list[RangertJobb]) -> list[str]:
    return [r.jobb.id for r in rangert]


def test_slar_sammen_kilder_og_fjerner_duplikater():
    a = lag_kilde("a", [lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester")])
    b = lag_kilde("b", [lag_jobb("b", "Utvikler"), lag_jobb("b", "Designer")])

    jobber = finn_jobber({}, [a, b])

    assert ider(jobber) == ["a-Utvikler", "a-Tester", "b-Designer"]


def test_filtrerer_etter_preferanser():
    kilde = lag_kilde("a", [lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester", sted="Oslo")])

    jobber = finn_jobber({"steder": ["Trondheim"]}, [kilde])

    assert ider(jobber) == ["a-Utvikler"]


def test_duplikat_pa_feil_sted_skjuler_ikke_jobb_med_flere_steder():
    # Begge regnes som "Oslo" i duplikatsjekken, men bare den andre ligger i Trondheim
    a = lag_kilde("a", [lag_jobb("a", "Utvikler", sted="Oslo")])
    b = lag_kilde("b", [lag_jobb("b", "Utvikler", sted="Oslo, Trondheim")])

    jobber = finn_jobber({"steder": ["Trondheim"]}, [a, b])

    assert ider(jobber) == ["b-Utvikler"]


def test_rangerer_og_bruker_min_poeng():
    kilde = lag_kilde("a", [lag_jobb("a", "Kokk"), lag_jobb("a", "Utvikler")])
    preferanser = {"poeng": {"utvikler": 4}}

    assert ider(finn_jobber(preferanser, [kilde])) == ["a-Utvikler", "a-Kokk"]
    assert ider(finn_jobber(preferanser | {"min_poeng": 1}, [kilde])) == ["a-Utvikler"]


def test_kilde_som_feiler_stopper_ikke_resten(caplog):
    def feil():
        raise RuntimeError("nede")

    odelagt = SimpleNamespace(__name__="odelagt", hent=feil)
    virker = lag_kilde("a", [lag_jobb("a", "Utvikler")])

    jobber = finn_jobber({}, [odelagt, virker])

    assert ider(jobber) == ["a-Utvikler"]
    assert "odelagt" in caplog.text


def test_demodata_er_av_som_standard():
    assert velg_kilder({}) == [nav, tihlde, jobbnorge]


def test_velger_kilder_fra_preferansene():
    assert velg_kilder({"kilder": ["finn-demo", "nav"]}) == [finn, nav]
    assert velg_kilder({"kilder": []}) == []


def test_ukjent_kilde_gir_advarsel(caplog):
    assert velg_kilder({"kilder": ["navv", "tihlde"]}) == [tihlde]
    assert "navv" in caplog.text


def test_finn_jobber_bruker_kildene_i_preferansene(monkeypatch):
    kilde = lag_kilde("a", [lag_jobb("a", "Utvikler")])
    monkeypatch.setitem(tjeneste.KILDER, "a", kilde)

    assert ider(finn_jobber({"kilder": ["a"]})) == ["a-Utvikler"]


def test_nytt_kall_innen_levetiden_henter_ikke_pa_nytt(klokke):
    kilde = lag_kilde_med_svar([lag_jobb("a", "Utvikler")])

    forste = finn_jobber({}, [kilde])
    klokke.tid = LEVETID - 1

    assert finn_jobber({}, [kilde]) == forste
    assert kilde.kall == 1


def test_henter_pa_nytt_etter_levetiden_og_fjerner_inaktive(klokke):
    utvikler, tester = lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester")
    kilde = lag_kilde_med_svar([utvikler, tester], [tester])

    assert ider(finn_jobber({}, [kilde])) == ["a-Utvikler", "a-Tester"]
    klokke.tid = LEVETID

    assert ider(finn_jobber({}, [kilde])) == ["a-Tester"]
    assert kilde.kall == 2


def test_kilde_kan_ha_egen_levetid(klokke):
    kilde = lag_kilde_med_svar([lag_jobb("a", "Utvikler")], [lag_jobb("a", "Tester")])
    kilde.LEVETID = 2 * LEVETID

    finn_jobber({}, [kilde])
    klokke.tid = 2 * LEVETID - 1
    assert ider(finn_jobber({}, [kilde])) == ["a-Utvikler"]

    klokke.tid = 2 * LEVETID
    assert ider(finn_jobber({}, [kilde])) == ["a-Tester"]


@pytest.mark.parametrize(
    ("svar", "ventetid"),
    [
        ([], LEVETID),
        (Ufullstendig([]), LEVETID),
        (httpx.ConnectError("nede"), FEILPAUSE),
        (RuntimeError("feil i koden"), FEILPAUSE),
    ],
    ids=["tomt", "ufullstendig", "nede", "uventet feil"],
)
def test_venter_for_nytt_forsok_uansett_utfall(klokke, svar, ventetid):
    kilde = lag_kilde_med_svar(svar, [lag_jobb("a", "Utvikler")])

    for _ in range(3):
        assert finn_jobber({}, [kilde]) == []
    klokke.tid = ventetid - 1
    assert finn_jobber({}, [kilde]) == []
    assert kilde.kall == 1

    klokke.tid = ventetid
    assert ider(finn_jobber({}, [kilde])) == ["a-Utvikler"]


def test_ventetiden_starter_nar_hentingen_er_ferdig(klokke):
    # Et tidsavbrudd kan ta lang tid. Det skal ikke spise opp pausen
    def treg_feil():
        hentinger.append(1)
        klokke.tid += FEILPAUSE
        raise httpx.ReadTimeout("treg")

    hentinger = []
    kilde = SimpleNamespace(__name__="a", hent=treg_feil)
    finn_jobber({}, [kilde])
    finn_jobber({}, [kilde])
    assert len(hentinger) == 1


def test_tihlde_hentes_hoyst_en_gang_i_timen_ogsa_ved_feil(monkeypatch, klokke):
    hentinger = []

    def nede():
        hentinger.append(1)
        raise httpx.ConnectError("nede")

    monkeypatch.setattr(tihlde, "hent", nede)
    finn_jobber({"kilder": ["tihlde"]})
    klokke.tid = 60 * 60 - 1
    finn_jobber({"kilder": ["tihlde"]})
    assert len(hentinger) == 1

    klokke.tid = 60 * 60
    finn_jobber({"kilder": ["tihlde"]})
    assert len(hentinger) == 2


def test_gamle_jobber_vises_ikke_nar_ny_henting_feiler(klokke):
    # De kan være inaktive, og NAV krever at inaktive annonser fjernes
    kilde = lag_kilde_med_svar([lag_jobb("a", "Utvikler")], httpx.ConnectError("nede"))
    finn_jobber({}, [kilde])
    klokke.tid = LEVETID
    assert finn_jobber({}, [kilde]) == []


def test_nettfeil_gir_en_kort_linje_i_loggen(caplog):
    kilde = lag_kilde_med_svar(httpx.ConnectError("ingen kontakt"))
    finn_jobber({}, [kilde])
    assert "ingen kontakt" in caplog.text
    assert "Traceback" not in caplog.text


@pytest.fixture
def tre_kilder(monkeypatch) -> dict:
    """En kilde som virker, en som er nede og en som stopper ved sidegrensen."""
    kilder = {
        "virker": lag_kilde_med_svar([lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester")]),
        "nede": lag_kilde_med_svar(httpx.ConnectError("nede"), []),
        "stor": lag_kilde_med_svar(Ufullstendig([lag_jobb("c", "Kokk")])),
    }
    for navn, kilde in kilder.items():
        kilde.__name__ = navn
        monkeypatch.setitem(tjeneste.KILDER, navn, kilde)
    return kilder


def test_status_per_kilde(tre_kilder, klokke):
    preferanser = {"kilder": list(tre_kilder)}
    assert ider(finn_jobber(preferanser)) == ["a-Utvikler", "a-Tester", "c-Kokk"]
    klokke.tid = 30

    assert kildestatus(preferanser) == [
        Kildestatus("virker", "ok", 2, LEVETID - 30),
        Kildestatus("nede", "feil", 0, FEILPAUSE - 30),
        Kildestatus("stor", "ufullstendig", 1, LEVETID - 30),
    ]
    # Statusen kommer fra samme henting som jobbene
    assert [kilde.kall for kilde in tre_kilder.values()] == [1, 1, 1]


def test_status_blir_ok_etter_vellykket_forsok(tre_kilder, klokke):
    preferanser = {"kilder": ["nede"]}
    assert kildestatus(preferanser)[0].status == "feil"
    klokke.tid = FEILPAUSE
    # Vellykket, men uten annonser
    assert kildestatus(preferanser) == [Kildestatus("nede", "ok", 0, LEVETID)]


def test_antallet_i_status_er_for_filtrering(tre_kilder):
    preferanser = {"kilder": ["virker"], "steder": ["Bergen"]}
    assert finn_jobber(preferanser) == []
    assert kildestatus(preferanser)[0].antall == 2


def test_nye_preferanser_gir_ikke_nytt_forsok_nar_en_kilde_er_nede(tre_kilder):
    for steder in (["Trondheim"], ["Oslo"], []):
        finn_jobber({"kilder": ["virker", "nede"], "steder": steder})
    assert tre_kilder["nede"].kall == 1


def test_nye_preferanser_virker_uten_ny_henting():
    kilde = lag_kilde_med_svar([lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester", sted="Oslo")])

    assert ider(finn_jobber({"steder": ["Trondheim"]}, [kilde])) == ["a-Utvikler"]
    assert ider(finn_jobber({"steder": ["Oslo"]}, [kilde])) == ["a-Tester"]
    assert kilde.kall == 1


def test_samtidige_kall_henter_bare_en_gang():
    i_gang, slipp = Event(), Event()
    hentinger = []

    def treg_hent() -> list[Jobb]:
        hentinger.append(1)
        i_gang.set()
        slipp.wait(timeout=5)
        return [lag_jobb("a", "Utvikler")]

    kilde = SimpleNamespace(__name__="a", hent=treg_hent)
    with ThreadPoolExecutor() as trader:
        forste = trader.submit(finn_jobber, {}, [kilde])
        assert i_gang.wait(timeout=5)
        # Det første kallet henter fortsatt når det andre starter
        andre = trader.submit(finn_jobber, {}, [kilde])
        slipp.set()

        assert ider(forste.result()) == ider(andre.result()) == ["a-Utvikler"]
    assert len(hentinger) == 1


@pytest.fixture
def med_detaljer(monkeypatch) -> SimpleNamespace:
    """En kilde med to jobber, der bare "a-Utvikler" har detaljer. `spurt` er id-ene per kall."""

    def hent_detaljer(ider: list[str]) -> dict[str, Detaljer]:
        kilde.spurt.append(ider)
        if kilde.feil:
            raise kilde.feil
        return {i: Detaljer("2027-01-11", "heltid", "IT") for i in ider if i == "a-Utvikler"}

    kilde = lag_kilde("a", [lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester")])
    kilde.hent_detaljer, kilde.spurt, kilde.feil = hent_detaljer, [], None
    monkeypatch.setitem(tjeneste.KILDER, "a", kilde)
    return kilde


def test_detaljer_fylles_inn(med_detaljer):
    utvikler, tester = (r.jobb for r in finn_jobber({}, [med_detaljer]))
    assert (utvikler.frist, utvikler.type, utvikler.fagomrade) == ("2027-01-11", "heltid", "IT")
    # Jobben vises også når detaljene mangler
    assert (tester.frist, tester.type, tester.fagomrade) == (None, None, None)


def test_detaljer_hentes_ikke_to_ganger(med_detaljer, klokke):
    # Heller ikke for "a-Tester", som ikke ga svar
    assert finn_jobber({}, [med_detaljer]) == finn_jobber({}, [med_detaljer])
    assert med_detaljer.spurt == [["a-Utvikler", "a-Tester"]]

    klokke.tid = LEVETID
    finn_jobber({}, [med_detaljer])
    assert len(med_detaljer.spurt) == 2


def test_detaljer_hentes_bare_for_jobbene_som_passer(med_detaljer):
    finn_jobber({"poeng": {"tester": 1}, "min_poeng": 1}, [med_detaljer])
    assert med_detaljer.spurt == [["a-Tester"]]
    # Nye preferanser spør bare om den som mangler
    finn_jobber({}, [med_detaljer])
    assert med_detaljer.spurt == [["a-Tester"], ["a-Utvikler"]]


def test_ovre_grense_for_detaljer(med_detaljer):
    jobber = [lag_jobb("a", f"Jobb {i}") for i in range(MAKS_DETALJER + 5)]
    med_detaljer.hent = lambda: jobber
    assert len(finn_jobber({}, [med_detaljer])) == MAKS_DETALJER + 5
    assert [len(ider) for ider in med_detaljer.spurt] == [MAKS_DETALJER]


@pytest.mark.parametrize("feil", [httpx.ConnectError("nede"), KeyError("feil i koden")])
def test_feil_i_detaljene_stopper_ikke_listen(med_detaljer, feil):
    med_detaljer.feil = feil
    for _ in range(2):
        assert ider(finn_jobber({}, [med_detaljer])) == ["a-Utvikler", "a-Tester"]
    assert len(med_detaljer.spurt) == 1


def test_kildens_egen_frist_gar_foran_duplikatets(med_detaljer):
    kopier = [lag_jobb("b", "Utvikler"), lag_jobb("b", "Tester")]
    for kopi in kopier:
        kopi.frist, kopi.type = "2027-02-01", "deltid"
    jobber = [r.jobb for r in finn_jobber({}, [med_detaljer, lag_kilde("b", kopier)])]
    assert [(j.frist, j.type) for j in jobber] == [
        ("2027-01-11", "heltid"),
        ("2027-02-01", "deltid"),  # uten detaljer beholdes det duplikatet sa
    ]


def test_kommandolinjen_skriver_ut_jobbene(monkeypatch, capsys):
    rangert = RangertJobb(lag_jobb("a", "Utvikler"), 4, {"utvikler": 4})
    monkeypatch.setattr(kommandolinje, "les_preferanser", lambda: {})
    monkeypatch.setattr(kommandolinje, "finn_jobber", lambda _: [rangert])

    kommandolinje.main()

    utskrift = capsys.readouterr().out
    assert "Utvikler" in utskrift
    assert "4 poeng: utvikler +4" in utskrift
    assert "ukjent type, frist ikke oppgitt" in utskrift
    assert "Firma, Trondheim [a]" in utskrift
    assert "Fant 1 jobber" in utskrift
