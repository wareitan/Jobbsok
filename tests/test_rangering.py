from pathlib import Path

import pytest

from jobbsok.filter import filtrer
from jobbsok.konfig import les_preferanser
from jobbsok.modell import Jobb
from jobbsok.rangering import ranger

EKSEMPELFIL = Path(__file__).parent.parent / "eksempel-preferanser.toml"


def lag_jobb(tittel: str) -> Jobb:
    return Jobb("test", tittel, tittel, "Firma", "Trondheim", "https://example.com")


def titler(rangert) -> list[str]:
    return [r.jobb.tittel for r in rangert]


def test_hoyest_poeng_forst():
    jobber = [lag_jobb("Kokk"), lag_jobb("Utvikler"), lag_jobb("Sommerjobb som utvikler")]
    rangert = ranger(jobber, {"utvikler": 4, "sommerjobb": 5})
    assert titler(rangert) == ["Sommerjobb som utvikler", "Utvikler", "Kokk"]
    assert [r.poeng for r in rangert] == [9, 4, 0]


def test_lik_poengsum_beholder_rekkefolgen():
    jobber = [lag_jobb("Utvikler B"), lag_jobb("Kokk"), lag_jobb("Utvikler A")]
    assert titler(ranger(jobber, {"utvikler": 4})) == ["Utvikler B", "Utvikler A", "Kokk"]


def test_minuspoeng_trekker_ned():
    jobber = [lag_jobb("Senior utvikler"), lag_jobb("Kokk")]
    rangert = ranger(jobber, {"utvikler": 4, "senior": -6})
    assert titler(rangert) == ["Kokk", "Senior utvikler"]
    assert rangert[1].poeng == -2


@pytest.mark.parametrize(
    ("ord_", "tittel", "treffer"),
    [
        ("IT", "Student til IT-avdelingen", True),
        ("IT", "Rådgiver kapital", False),  # kort ord må stå alene
        ("student", "Seks sommerstudenter", True),  # langt ord kan være del av et ord
        ("UTVIKLER", "Utvikler", True),
        ("C++", "C++ utvikler", True),
        ("C++", "Utvikler (C++)", True),
        ("C++", "Utvikler C++", True),
        ("c#", "C#-utvikler", True),
        ("C#", "Utvikler C#/.NET", True),
        ("C++", "Utvikler C#", False),
        ("C", "Utvikler C", True),
        ("C", "Utvikler C++", False),  # C, C++ og C# er tre ulike språk
        ("C", "Utvikler C#", False),
    ],
)
def test_ordtreff(ord_, tittel, treffer):
    assert bool(ranger([lag_jobb(tittel)], {ord_: 1})[0].treff) is treffer


def test_forklaring():
    jobb = lag_jobb("Seks sommerstudenter")
    vekter = {"sommerstudent": 5, "student": 4, "senior": -6}
    assert ranger([jobb], vekter)[0].forklaring() == "9 poeng: sommerstudent +5, student +4"


def test_uten_treff_og_uten_vekter():
    assert ranger([lag_jobb("Kokk")], {"utvikler": 4})[0].forklaring() == "0 poeng"
    assert ranger([lag_jobb("Kokk")], {})[0].poeng == 0
    assert ranger([], {"utvikler": 4}) == []


@pytest.mark.parametrize(
    ("tittel", "treff"),
    [
        ("Veileder", {}),
        ("Studentveiledere", {"student": 4}),
        ("VEILEDER", {}),
        ("Teamleder", {"leder": -6}),
        ("Veileder og teamleder", {"leder": -6}),  # unntaket gjelder bare det ene treffet
        ("Leder for veiledere", {"leder": -6}),
    ],
)
def test_null_poeng_er_et_unntak(tittel, treff):
    vekter = {"student": 4, "leder": -6, "veileder": 0}
    assert ranger([lag_jobb(tittel)], vekter)[0].treff == treff


def test_unntak_gjelder_ogsa_ord_som_gir_pluss():
    vekter = {"utvikler": 4, "produktutvikler": 0}
    rangert = ranger([lag_jobb("Produktutvikler"), lag_jobb("Systemutvikler")], vekter)
    assert [(r.jobb.tittel, r.poeng) for r in rangert] == [
        ("Systemutvikler", 4),
        ("Produktutvikler", 0),
    ]


def test_ord_med_poeng_skjuler_ikke_hverandre():
    # Bare 0 er et unntak. Ellers ville «sommerstudent» tatt poengene fra «student»
    rangert = ranger([lag_jobb("Sommerstudent")], {"sommerstudent": 5, "student": 4})
    assert rangert[0].poeng == 9


@pytest.mark.parametrize(
    ("tittel", "poeng"),
    [
        ("Uerfaren utvikler", 4),
        ("Uerfarne utviklere", 4),
        ("Erfaren utvikler", -8),
        ("Erfarne utviklere", -8),
        ("Seniorutvikler", -8),
        ("Seniorrådgiver", -12),
        ("Studentveileder", 4),
        ("Avdelingsleder", -12),
        ("Vi gleder oss til å møte sommerstudentene", 9),
        ("Student til halvlederlab", 4),
    ],
)
def test_eksempelfilen_gir_riktige_poeng(tittel, poeng):
    vekter = les_preferanser(EKSEMPELFIL)["poeng"]
    assert ranger([lag_jobb(tittel)], vekter)[0].poeng == poeng


@pytest.fixture
def eksempel():
    return les_preferanser(EKSEMPELFIL)


def vises(tittel: str, preferanser: dict) -> bool:
    """Om tittelen kommer med i listen, uansett sted."""
    beholdt = filtrer([lag_jobb(tittel)], {**preferanser, "steder": []})
    return any(r.poeng >= preferanser["min_poeng"] for r in ranger(beholdt, preferanser["poeng"]))


@pytest.mark.parametrize(
    "tittel",
    [
        "Fem sommerstudenter til teknologiavdelingen",
        "Studentassistent i programmering",
        "Internship innen teknologi",
        "Summer Interns 2027",
        "Junior systemutvikler",
        "Full Stack Developer",
        "IT-konsulent",
        "Sommerjobb i kiosk",  # ikke IT, men skal være med
    ],
)
def test_eksempelfilen_viser(tittel, eksempel):
    assert vises(tittel, eksempel)


@pytest.mark.parametrize(
    "tittel",
    [
        "Campusutvikler",
        "Forretningsutvikler",
        "Medisinstudent med lisens",
        "Sommerjobb for sykepleierstudenter",
        "Bioingeniørstudenter til sommeren",
        "Stipendiat for forskerlinjestudenter",
        "Associate Professor in IT",
        "PhD-student i informatikk",
        "Senior fullstack-utvikler til IT-avdelingen",
        "Erfarne utviklere",
        "IT Manager",
        "Seksjonssjef for utviklere",
        "Kokk",
    ],
)
def test_eksempelfilen_viser_ikke(tittel, eksempel):
    assert not vises(tittel, eksempel)


def test_eksempelfilen_setter_studentjobber_over_andre_jobber(eksempel):
    jobber = [lag_jobb(t) for t in ("IT-konsulent", "Sommerjobb i kiosk", "Sommerstudent til IT")]
    assert titler(ranger(jobber, eksempel["poeng"]))[0] == "Sommerstudent til IT"
