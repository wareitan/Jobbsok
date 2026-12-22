from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import pytest

from jobbsok import __main__ as kommandolinje
from jobbsok import tjeneste
from jobbsok.kilder import finn, nav, tihlde
from jobbsok.modell import Jobb
from jobbsok.rangering import RangertJobb
from jobbsok.tjeneste import LEVETID, Mellomlager, finn_jobber, velg_kilder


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
    assert velg_kilder({}) == [nav, tihlde]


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


@pytest.mark.parametrize("nede", [[], RuntimeError("nede")])
def test_lagrer_ikke_nar_kilden_er_nede(nede):
    kilde = lag_kilde_med_svar(nede, [lag_jobb("a", "Utvikler")])

    assert finn_jobber({}, [kilde]) == []
    # Klokken står stille, så dette ville gitt tom liste hvis svaret var lagret
    assert ider(finn_jobber({}, [kilde])) == ["a-Utvikler"]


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


def test_kommandolinjen_skriver_ut_jobbene(monkeypatch, capsys):
    rangert = RangertJobb(lag_jobb("a", "Utvikler"), 4, {"utvikler": 4})
    monkeypatch.setattr(kommandolinje, "les_preferanser", lambda: {})
    monkeypatch.setattr(kommandolinje, "finn_jobber", lambda _: [rangert])

    kommandolinje.main()

    utskrift = capsys.readouterr().out
    assert "Utvikler" in utskrift
    assert "4 poeng: utvikler +4" in utskrift
    assert "Firma, Trondheim [a]" in utskrift
    assert "Fant 1 jobber" in utskrift
