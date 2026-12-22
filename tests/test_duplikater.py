from dataclasses import replace
from itertools import permutations

import pytest

from jobbsok.duplikater import fjern_duplikater
from jobbsok.modell import Jobb


def lag_jobb(
    tittel: str = "Sommerjobb som utvikler",
    arbeidsgiver: str = "DNB",
    sted: str = "Oslo",
    kilde: str = "test",
    frist: str | None = None,
    type: str | None = None,
) -> Jobb:
    return Jobb(
        kilde=kilde,
        id=f"{kilde}-{tittel}-{arbeidsgiver}-{sted}",
        tittel=tittel,
        arbeidsgiver=arbeidsgiver,
        sted=sted,
        url=f"https://example.com/{kilde}",
        frist=frist,
        type=type,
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


# --- Årstall ---


def test_ulike_arstall_er_ulike_jobber():
    jobber = [lag_jobb(tittel="Sommerjobb 2027"), lag_jobb(tittel="Sommerjobb 2028")]
    assert fjern_duplikater(jobber) == jobber


def test_samme_arstall_er_samme_jobb():
    jobber = [
        lag_jobb(tittel="Sommerjobb 2027"),
        lag_jobb(tittel="Sommerjobb 2028"),
        lag_jobb(tittel="Sommerjobb - 2027"),
    ]
    assert fjern_duplikater(jobber) == jobber[:2]


def test_uten_arstall_star_for_seg_nar_det_finnes_flere_arstall():
    # Vi vet ikke hvilken av dem den hører til, og da kan fristen havne på feil jobb
    uten = lag_jobb(tittel="Sommerjobb", kilde="tihlde", frist="2027-01-17")
    jobber = [lag_jobb(tittel="Sommerjobb 2027"), lag_jobb(tittel="Sommerjobb 2028"), uten]
    for rekkefolge in permutations(jobber):
        assert fjern_duplikater(list(rekkefolge)) == list(rekkefolge)


# --- Uten arbeidsgiver ---


@pytest.mark.parametrize("arbeidsgiver", ["", "  "])
def test_uten_arbeidsgiver_slas_ikke_sammen(arbeidsgiver):
    jobber = [
        lag_jobb(arbeidsgiver=arbeidsgiver, kilde="nav"),
        lag_jobb(arbeidsgiver=arbeidsgiver, kilde="tihlde", frist="2027-01-17"),
    ]
    assert fjern_duplikater(jobber) == jobber


def test_samme_annonse_to_ganger_uten_arbeidsgiver():
    # Id-en er lik, så dette er sikkert et duplikat
    jobb = lag_jobb(arbeidsgiver="")
    assert fjern_duplikater([jobb, jobb]) == [jobb]


# --- Fristen ---


def test_fristen_beholdes_uansett_rekkefolge():
    nav = lag_jobb(kilde="nav")
    tihlde = lag_jobb(tittel="Sommerjobb som utvikler 2027", kilde="tihlde", frist="2027-01-17")
    # Alt annet kommer fra den første, så id-en til en lagret søknad fortsatt stemmer
    assert fjern_duplikater([nav, tihlde]) == [replace(nav, frist="2027-01-17")]
    assert fjern_duplikater([tihlde, nav]) == [tihlde]


def test_forste_frist_vinner_nar_kildene_er_uenige():
    jobber = [
        lag_jobb(kilde="nav"),
        lag_jobb(kilde="tihlde", frist="2027-01-17"),
        lag_jobb(kilde="finn", frist="2027-02-01"),
    ]
    assert [j.frist for j in fjern_duplikater(jobber)] == ["2027-01-17"]


def test_type_og_frist_kan_komme_fra_hvert_sitt_duplikat():
    nav = lag_jobb(kilde="nav")
    tihlde = lag_jobb(kilde="tihlde", type="sommerjobb")
    jobbnorge = lag_jobb(kilde="jobbnorge", type="heltid", frist="2027-01-17")
    assert fjern_duplikater([nav, tihlde, jobbnorge]) == [
        replace(nav, type="sommerjobb", frist="2027-01-17")
    ]


def test_plassen_i_listen_beholdes_nar_fristen_hentes():
    a, b = lag_jobb(arbeidsgiver="A"), lag_jobb(arbeidsgiver="B")
    med_frist = replace(a, kilde="tihlde", frist="2027-01-17")
    assert [j.arbeidsgiver for j in fjern_duplikater([a, b, med_frist])] == ["A", "B"]


def test_jobbene_som_sendes_inn_endres_ikke():
    # De ligger i mellomlageret og brukes på nytt ved neste kall
    nav = lag_jobb(kilde="nav")
    fjern_duplikater([nav, lag_jobb(kilde="tihlde", frist="2027-01-17")])
    assert nav.frist is None
