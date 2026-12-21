from jobbsok.duplikater import fjern_duplikater
from jobbsok.modell import Jobb


def lag_jobb(
    tittel: str = "Sommerjobb som utvikler",
    arbeidsgiver: str = "DNB",
    sted: str = "Oslo",
    kilde: str = "test",
) -> Jobb:
    return Jobb(
        kilde=kilde,
        id=f"{kilde}-{tittel}-{arbeidsgiver}-{sted}",
        tittel=tittel,
        arbeidsgiver=arbeidsgiver,
        sted=sted,
        url="https://example.com",
    )


def test_tom_liste():
    assert fjern_duplikater([]) == []


def test_selskapsform_ignoreres():
    jobber = [lag_jobb(arbeidsgiver="DNB"), lag_jobb(arbeidsgiver="DNB ASA")]
    assert len(fjern_duplikater(jobber)) == 1


def test_selskapsform_bare_pa_slutten():
    # "AS" midt i navnet skal ikke fjernes
    jobber = [lag_jobb(arbeidsgiver="AS Vinmonopolet"), lag_jobb(arbeidsgiver="Vinmonopolet")]
    assert len(fjern_duplikater(jobber)) == 2


def test_arstall_i_tittel_ignoreres():
    jobber = [
        lag_jobb(tittel="Sommerjobb som utvikler"),
        lag_jobb(tittel="Sommerjobb som utvikler 2027"),
        lag_jobb(tittel="Sommerjobb som utvikler - 2027"),
    ]
    assert len(fjern_duplikater(jobber)) == 1


def test_store_og_sma_bokstaver():
    jobber = [
        lag_jobb(tittel="Sommerjobb som utvikler"),
        lag_jobb(tittel="SOMMERJOBB som Utvikler"),
    ]
    assert len(fjern_duplikater(jobber)) == 1


def test_ekstra_mellomrom():
    jobber = [
        lag_jobb(tittel="Sommerjobb som utvikler"),
        lag_jobb(tittel="  Sommerjobb  som utvikler "),
    ]
    assert len(fjern_duplikater(jobber)) == 1


def test_sted_med_land_er_samme_sted():
    jobber = [lag_jobb(sted="Oslo"), lag_jobb(sted="Oslo, Norge")]
    assert len(fjern_duplikater(jobber)) == 1


def test_ulike_byer_er_ulike_jobber():
    jobber = [lag_jobb(sted="Oslo"), lag_jobb(sted="Trondheim")]
    assert len(fjern_duplikater(jobber)) == 2


def test_ulike_titler_samme_arbeidsgiver():
    jobber = [lag_jobb(tittel="Sommerjobb som utvikler"), lag_jobb(tittel="Sommerjobb i økonomi")]
    assert len(fjern_duplikater(jobber)) == 2


def test_samme_tittel_ulike_arbeidsgivere():
    jobber = [lag_jobb(arbeidsgiver="DNB"), lag_jobb(arbeidsgiver="Equinor")]
    assert len(fjern_duplikater(jobber)) == 2


def test_tre_like_gir_en():
    jobber = [lag_jobb(kilde="finn"), lag_jobb(kilde="nav"), lag_jobb(kilde="tihlde")]
    assert len(fjern_duplikater(jobber)) == 1


def test_forste_forekomst_beholdes():
    forste = lag_jobb(kilde="finn")
    andre = lag_jobb(kilde="nav")
    resultat = fjern_duplikater([forste, andre])
    assert resultat[0] is forste


def test_rekkefolgen_beholdes():
    a = lag_jobb(arbeidsgiver="A")
    b = lag_jobb(arbeidsgiver="B")
    c = lag_jobb(arbeidsgiver="C")
    assert fjern_duplikater([a, b, a, c, b]) == [a, b, c]
