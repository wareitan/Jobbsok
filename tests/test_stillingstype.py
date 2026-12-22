import pytest

from jobbsok import stillingstype


@pytest.mark.parametrize(
    ("tittel", "ansettelse", "omfang", "forventet"),
    [
        # Kildene er ikke enige om hva en sommerjobb heter
        ("Internship teknologi", "Feriejobb", "Heltid", "sommerjobb"),
        ("Seks sommerstudenter", "Sesong", "Heltid", "sommerjobb"),
        ("Sommerstudenter innen klima", "Engasjement", "Heltid", "sommerjobb"),
        ("Sommerstudent: Geolog", "Ekstrahjelp", "Heltid", "sommerjobb"),
        ("Summer Intern", "Prosjekt", "Heltid", "sommerjobb"),
        # «Sommer» i navnet på arbeidsplassen
        ("Pedagogisk leder i Sommerfryd", "Fast", "Heltid", "heltid"),
        # Sesongen kan også være om vinteren
        ("Skiheisvakt", "Sesong", "Deltid", "deltid"),
        ("Utvikler", "Fast", " heltid ", "heltid"),
        ("Utvikler", None, "Deltid", "deltid"),
        # Vi gjetter ikke
        ("Utvikler", "Fast", "Fast prosent", None),
        ("Sommerjobb", None, None, None),
        ("Utvikler", "", "", None),
    ],
)
def test_type(tittel, ansettelse, omfang, forventet):
    assert stillingstype.finn(tittel, ansettelse, omfang) == forventet
