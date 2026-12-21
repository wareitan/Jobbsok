from types import SimpleNamespace

from jobbsok import __main__ as kommandolinje
from jobbsok.modell import Jobb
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


def test_slar_sammen_kilder_og_fjerner_duplikater():
    a = lag_kilde("a", [lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester")])
    b = lag_kilde("b", [lag_jobb("b", "Utvikler"), lag_jobb("b", "Designer")])

    jobber = finn_jobber({}, [a, b])

    assert [j.id for j in jobber] == ["a-Utvikler", "a-Tester", "b-Designer"]


def test_filtrerer_etter_preferanser():
    kilde = lag_kilde("a", [lag_jobb("a", "Utvikler"), lag_jobb("a", "Tester", sted="Oslo")])

    jobber = finn_jobber({"steder": ["Trondheim"]}, [kilde])

    assert [j.id for j in jobber] == ["a-Utvikler"]


def test_kilde_som_feiler_stopper_ikke_resten(caplog):
    def feil():
        raise RuntimeError("nede")

    odelagt = SimpleNamespace(__name__="odelagt", hent=feil)
    virker = lag_kilde("a", [lag_jobb("a", "Utvikler")])

    jobber = finn_jobber({}, [odelagt, virker])

    assert [j.id for j in jobber] == ["a-Utvikler"]
    assert "odelagt" in caplog.text


def test_kommandolinjen_skriver_ut_jobbene(monkeypatch, capsys):
    monkeypatch.setattr(kommandolinje, "les_preferanser", lambda: {})
    monkeypatch.setattr(kommandolinje, "finn_jobber", lambda _: [lag_jobb("a", "Utvikler")])

    kommandolinje.main()

    utskrift = capsys.readouterr().out
    assert "Utvikler" in utskrift
    assert "Fant 1 jobber" in utskrift
