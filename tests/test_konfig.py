from pathlib import Path

import pytest

from jobbsok.konfig import lagre_preferanser, les_preferanser

EKSEMPELFIL = Path(__file__).parent.parent / "eksempel-preferanser.toml"


def test_leser_verdier(tmp_path):
    fil = tmp_path / "preferanser.toml"
    fil.write_text('steder = ["Trondheim"]\nutelukk_ord = ["servitør"]\n', encoding="utf-8")

    preferanser = les_preferanser(fil)

    assert preferanser["steder"] == ["Trondheim"]
    assert preferanser["utelukk_ord"] == ["servitør"]


def test_bruker_reserve_nar_filen_mangler(tmp_path):
    reserve = tmp_path / "eksempel.toml"
    reserve.write_text('steder = ["Oslo"]\n', encoding="utf-8")

    preferanser = les_preferanser(tmp_path / "finnes-ikke.toml", reserve)

    assert preferanser["steder"] == ["Oslo"]


def test_feiler_nar_ingen_fil_finnes(tmp_path):
    with pytest.raises(FileNotFoundError):
        les_preferanser(tmp_path / "a.toml", tmp_path / "b.toml")


def test_eksempelfilen_er_gyldig():
    # Sikrer at eksempelfilen i repoet ikke har syntaksfeil
    preferanser = les_preferanser(EKSEMPELFIL)
    assert "steder" in preferanser


NYE = {
    "steder": ["Trondheim", "Molde"],
    "utelukk_ord": [],
    "min_poeng": 2,
    "poeng": {"student": 5, "C++": 3},
}


def test_lagring_beholder_kommentarer_og_andre_innstillinger(tmp_path):
    fil = tmp_path / "preferanser.toml"
    fil.write_text(
        """\
# Mine valg
kilder = ["nav"]
steder = [
  "Trondheim", # hjemme
  "Oslo",
]
utelukk_ord = ["servitør"]

[poeng]
student = 4 # viktigst
leder = -6
""",
        encoding="utf-8",
    )

    lagre_preferanser(NYE, fil)

    assert les_preferanser(fil) == {"kilder": ["nav"]} | NYE
    tekst = fil.read_text(encoding="utf-8")
    for kommentar in ("# Mine valg", "# hjemme", "# viktigst"):
        assert kommentar in tekst


def test_none_fjerner_innstillingen(tmp_path):
    fil = tmp_path / "preferanser.toml"
    fil.write_text('min_poeng = 1\nsteder = ["Oslo"]\n', encoding="utf-8")

    lagre_preferanser({"min_poeng": None}, fil)
    lagre_preferanser({"min_poeng": None}, fil)  # tåler at den alt er borte

    assert les_preferanser(fil) == {"steder": ["Oslo"]}


def test_forste_lagring_lager_filen_og_lar_eksempelfilen_vaere(tmp_path):
    fil = tmp_path / "preferanser.toml"
    for_ = EKSEMPELFIL.read_bytes()

    lagre_preferanser(NYE, fil, EKSEMPELFIL)

    assert EKSEMPELFIL.read_bytes() == for_
    lagret = les_preferanser(fil)
    assert NYE.items() <= lagret.items()
    assert lagret["kilder"] == les_preferanser(EKSEMPELFIL)["kilder"]


@pytest.mark.parametrize("start", ["", "poeng = {student = 4, leder = -6}", "poeng.student = 4"])
def test_lagring_taaler_ulike_skrivemater(tmp_path, start):
    fil = tmp_path / "preferanser.toml"
    fil.write_text(start, encoding="utf-8")

    lagre_preferanser(NYE, fil)

    assert les_preferanser(fil) == NYE


def test_ugyldig_fil_blir_ikke_overskrevet(tmp_path):
    fil = tmp_path / "preferanser.toml"
    fil.write_text("steder = [", encoding="utf-8")

    with pytest.raises(ValueError):
        lagre_preferanser(NYE, fil)

    assert fil.read_text(encoding="utf-8") == "steder = ["
