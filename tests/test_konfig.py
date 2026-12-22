import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from jobbsok.konfig import EndretImens, lagre_preferanser, les_med_versjon, les_preferanser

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


# --- Versjon: en gammel fane skal ikke overskrive noe nyere ---


@pytest.fixture
def fil(tmp_path) -> Path:
    fil = tmp_path / "preferanser.toml"
    fil.write_text('steder = ["Oslo"] # hovedstaden\n', encoding="utf-8")
    return fil


def test_lagring_med_gammel_versjon_avvises(fil):
    _, gammel = les_med_versjon(fil)
    lagre_preferanser({"steder": ["Bergen"]}, fil, versjon=gammel)

    with pytest.raises(EndretImens):
        lagre_preferanser({"steder": ["Molde"]}, fil, versjon=gammel)

    assert les_preferanser(fil) == {"steder": ["Bergen"]}


def test_endring_i_en_teksteditor_gir_ny_versjon(fil):
    _, gammel = les_med_versjon(fil)
    fil.write_text('steder = ["Bodø"]\n', encoding="utf-8")

    with pytest.raises(EndretImens):
        lagre_preferanser({"steder": ["Molde"]}, fil, versjon=gammel)

    assert les_preferanser(fil) == {"steder": ["Bodø"]}


def test_lagring_gir_innholdet_og_versjonen_som_ble_skrevet(fil):
    _, versjon = les_med_versjon(fil)
    for sted in ("Bergen", "Molde"):  # versjonen fra den første lagringen gjelder i den neste
        lagret, versjon = lagre_preferanser({"steder": [sted]}, fil, versjon=versjon)
        assert lagret == {"steder": [sted]}
        assert (lagret, versjon) == les_med_versjon(fil)


def test_samme_lagring_to_ganger_er_ingen_konflikt(fil):
    # Som når svaret på den første ble borte på veien, og du trykker «Prøv igjen»
    _, gammel = les_med_versjon(fil)
    forste = lagre_preferanser({"steder": ["Bergen"]}, fil, versjon=gammel)

    assert lagre_preferanser({"steder": ["Bergen"]}, fil, versjon=gammel) == forste


def test_versjonen_gjelder_ogsa_for_eksempelfilen(tmp_path):
    fil = tmp_path / "preferanser.toml"
    _, versjon = les_med_versjon(fil, EKSEMPELFIL)

    lagre_preferanser({"steder": ["Bergen"]}, fil, EKSEMPELFIL, versjon=versjon)

    with pytest.raises(EndretImens):
        lagre_preferanser({"steder": ["Molde"]}, fil, EKSEMPELFIL, versjon=versjon)
    assert les_preferanser(fil)["steder"] == ["Bergen"]


def test_bare_en_av_to_samtidige_lagringer_gar_gjennom(fil, monkeypatch):
    # Pausen gir den andre tid til å sjekke versjonen før den første har skrevet
    bytt = os.replace
    monkeypatch.setattr(os, "replace", lambda *stier: (time.sleep(0.1), bytt(*stier)))
    _, versjon = les_med_versjon(fil)

    def lagre(sted: str) -> str | None:
        try:
            lagre_preferanser({"steder": [sted]}, fil, versjon=versjon)
        except EndretImens:
            return None
        return sted

    with ThreadPoolExecutor() as trader:
        lagret = [sted for sted in trader.map(lagre, ["Bergen", "Molde"]) if sted]

    assert len(lagret) == 1
    assert les_preferanser(fil) == {"steder": lagret}


# --- Skrivingen: enten hele den nye filen, eller hele den gamle ---


@pytest.mark.parametrize("steg", ["fsync", "replace"])
def test_feil_under_skriving_lar_den_gamle_filen_sta(fil, monkeypatch, steg):
    for_ = fil.read_bytes()

    def full_disk(*_):
        raise OSError("oppdiktet feil: disken er full")

    monkeypatch.setattr(os, steg, full_disk)
    with pytest.raises(OSError, match="oppdiktet"):
        lagre_preferanser(NYE, fil)

    assert fil.read_bytes() == for_
    assert list(fil.parent.iterdir()) == [fil]  # den midlertidige filen er ryddet bort
