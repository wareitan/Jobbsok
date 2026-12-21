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
