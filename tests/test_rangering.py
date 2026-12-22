import pytest

from jobbsok.modell import Jobb
from jobbsok.rangering import ranger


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
