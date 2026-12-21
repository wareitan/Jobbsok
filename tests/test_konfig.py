from pathlib import Path

import pytest

from jobbsok.konfig import les_preferanser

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
