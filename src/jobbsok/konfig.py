"""Leser og lagrer brukerens preferanser i en TOML-fil."""

import logging
import tomllib
from pathlib import Path

import tomlkit

logger = logging.getLogger(__name__)

PREFERANSER = Path("preferanser.toml")
EKSEMPEL = Path("eksempel-preferanser.toml")


def les_preferanser(sti: Path = PREFERANSER, reserve: Path = EKSEMPEL) -> dict:
    """Leser preferansene fra `sti`.

    Finnes ikke filen, brukes `reserve` (eksempelfilen), så prosjektet virker
    rett etter git clone. Finnes ingen av dem, kastes FileNotFoundError.
    """
    if not sti.exists():
        logger.warning("Fant ikke %s, bruker %s", sti, reserve)
        sti = reserve
    # tomllib krever at filen åpnes i binærmodus
    with sti.open("rb") as f:
        return tomllib.load(f)


def lagre_preferanser(nye: dict, sti: Path = PREFERANSER, reserve: Path = EKSEMPEL) -> None:
    """Skriver innstillingene i `nye` til `sti`. Kommentarer og andre innstillinger beholdes.

    None fjerner innstillingen. Finnes ikke filen, lages den som en kopi av `reserve`.
    """
    # tomllib kan bare lese. tomlkit kan også skrive, og tar vare på kommentarene
    fil = tomlkit.parse((sti if sti.exists() else reserve).read_text(encoding="utf-8"))
    for navn, verdi in nye.items():
        if verdi is None:
            fil.pop(navn, None)
        elif navn not in fil:
            fil[navn] = verdi
        elif isinstance(verdi, list):
            _oppdater_liste(fil[navn], verdi)
        elif isinstance(verdi, dict):
            _oppdater_tabell(fil[navn], verdi)
        elif fil[navn] != verdi:
            fil[navn] = verdi
    # Teksten er ferdig før filen åpnes, så en feil over ødelegger ikke den gamle filen
    sti.write_text(tomlkit.dumps(fil), encoding="utf-8")


# Bare det som er endret, skrives om. Da beholder resten kommentarene på samme linje


def _oppdater_liste(gammel: list, ny: list) -> None:
    for i in reversed(range(len(gammel))):  # bakfra, så indeksene stemmer etter en sletting
        if gammel[i] not in ny:
            del gammel[i]
    gammel.extend([verdi for verdi in ny if verdi not in gammel])


def _oppdater_tabell(gammel: dict, ny: dict) -> None:
    for navn in list(gammel):
        if navn not in ny:
            del gammel[navn]
    for navn, verdi in ny.items():
        if gammel.get(navn) != verdi:
            gammel[navn] = verdi
