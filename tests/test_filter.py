import pytest

from jobbsok.filter import filtrer
from jobbsok.modell import Jobb


def lag_jobb(tittel: str, sted: str = "Trondheim") -> Jobb:
    return Jobb(
        kilde="test",
        id="1",
        tittel=tittel,
        arbeidsgiver="Firma",
        sted=sted,
        url="https://example.com",
    )


def test_fjerner_utelukkede_ord():
    jobber = [lag_jobb("Servitør"), lag_jobb("Utvikler")]
    resultat = filtrer(jobber, {"utelukk_ord": ["servitør"], "steder": ["Trondheim"]})
    assert [j.tittel for j in resultat] == ["Utvikler"]


@pytest.mark.parametrize(
    ("ord_", "tittel", "beholdes"),
    [
        ("salg", "Telefonsalg", False),  # langt ord kan være del av et ord
        ("IT", "Kvalitetsleder", True),  # kort ord må stå alene
        ("IT", "Vikar til IT-avdelingen", False),
        ("C#", "Utvikler (C#)", False),
        ("SERVITØR", "Servitører", False),
    ],
)
def test_utelukkede_ord_treffer_som_i_rangeringen(ord_, tittel, beholdes):
    assert bool(filtrer([lag_jobb(tittel)], {"utelukk_ord": [ord_]})) is beholdes


@pytest.mark.parametrize(
    ("sted", "beholdes"),
    [
        ("Trondheim", True),
        ("TRONDHEIM", True),
        ("Oslo, Trondheim", True),  # ett av flere steder holder
        ("Gløshaugen, Dragvoll", True),
        ("Oslo", False),
        ("Oslo, Bergen", False),
        ("Trondheimsfjorden", False),  # hele stedsnavnet må stemme
        ("", False),
    ],
)
def test_sted(sted, beholdes):
    preferanser = {"steder": ["Trondheim", "Gløshaugen"]}
    assert bool(filtrer([lag_jobb("Utvikler", sted)], preferanser)) is beholdes


def test_uten_steder_beholdes_alt():
    assert len(filtrer([lag_jobb("Utvikler", "Oslo"), lag_jobb("Utvikler", "")], {})) == 2
