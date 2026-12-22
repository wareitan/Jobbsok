from types import SimpleNamespace

from jobbsok import __main__ as kommandolinje
from jobbsok.modell import Jobb
from jobbsok.rangering import RangertJobb
from jobbsok.tjeneste import finn_jobber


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


def test_kommandolinjen_skriver_ut_jobbene(monkeypatch, capsys):
    rangert = RangertJobb(lag_jobb("a", "Utvikler"), 4, {"utvikler": 4})
    monkeypatch.setattr(kommandolinje, "les_preferanser", lambda: {})
    monkeypatch.setattr(kommandolinje, "finn_jobber", lambda _: [rangert])

    kommandolinje.main()

    utskrift = capsys.readouterr().out
    assert "Utvikler" in utskrift
    assert "4 poeng: utvikler +4" in utskrift
    assert "Fant 1 jobber" in utskrift
