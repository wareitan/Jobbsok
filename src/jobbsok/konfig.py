"""Leser og lagrer brukerens preferanser i en TOML-fil."""

import logging
import os
import tomllib
from hashlib import sha256
from pathlib import Path
from threading import Lock

import tomlkit

logger = logging.getLogger(__name__)

PREFERANSER = Path("preferanser.toml")
EKSEMPEL = Path("eksempel-preferanser.toml")

# API-et svarer på flere kall samtidig. Låsen hindrer at to lagringer sjekker versjonen før
# noen av dem har skrevet. På Windows kan filen heller ikke byttes ut mens den leses
_las = Lock()


class EndretImens(Exception):
    """Filen er endret siden den ble lest, så lagringen ville overskrevet noe nyere."""


def les_preferanser(sti: Path = PREFERANSER, reserve: Path = EKSEMPEL) -> dict:
    """Leser preferansene fra `sti`.

    Finnes ikke filen, brukes `reserve` (eksempelfilen), så prosjektet virker
    rett etter git clone. Finnes ingen av dem, kastes FileNotFoundError.
    """
    return les_med_versjon(sti, reserve)[0]


def les_med_versjon(sti: Path = PREFERANSER, reserve: Path = EKSEMPEL) -> tuple[dict, str]:
    """Som les_preferanser, men gir også versjonen som lagre_preferanser kan sjekke mot."""
    if not sti.exists():
        logger.warning("Fant ikke %s, bruker %s", sti, reserve)
    with _las:
        return _tolk(_les(sti, reserve))


def lagre_preferanser(
    nye: dict,
    sti: Path = PREFERANSER,
    reserve: Path = EKSEMPEL,
    *,
    versjon: str | None = None,
) -> tuple[dict, str]:
    """Skriver innstillingene i `nye` til `sti`. Kommentarer og andre innstillinger beholdes.

    None fjerner innstillingen. Finnes ikke filen, lages den som en kopi av `reserve`.
    Er `versjon` oppgitt, og filen er endret siden, kastes EndretImens og ingenting skrives.
    Gir innholdet og versjonen som ble skrevet.
    """
    with _las:
        gammelt = _les(sti, reserve)
        nytt = _flett(gammelt, nye)
        # Står det samme i filen fra før, går ingenting tapt. Da kan en lagring trygt gjentas
        if versjon not in (None, _versjon(gammelt)) and nytt != gammelt:
            raise EndretImens(f"{sti} er endret siden den ble lest")
        resultat = _tolk(nytt)  # før skrivingen, så ugyldig TOML aldri havner i filen
        _skriv(sti, nytt)
        return resultat


def _les(sti: Path, reserve: Path) -> bytes:
    return (sti if sti.exists() else reserve).read_bytes()


def _versjon(innhold: bytes) -> str:
    """Laget av innholdet, så endringer i en teksteditor også gir ny versjon."""
    return sha256(innhold).hexdigest()


def _tolk(innhold: bytes) -> tuple[dict, str]:
    return tomllib.loads(innhold.decode("utf-8")), _versjon(innhold)


def _skriv(sti: Path, innhold: bytes) -> None:
    """Skriver til en midlertidig fil og bytter den inn, så `sti` aldri er halvferdig."""
    midlertidig = sti.with_name(f"{sti.name}.tmp")  # samme mappe: byttet må skje på samme disk
    try:
        with midlertidig.open("wb") as f:
            f.write(innhold)
            f.flush()
            os.fsync(f.fileno())  # innholdet må være på disken før navnet peker på det
        os.replace(midlertidig, sti)
    finally:
        midlertidig.unlink(missing_ok=True)


def _flett(gammelt: bytes, nye: dict) -> bytes:
    """Filen med innstillingene i `nye` satt inn. Linjeskiftene er som før."""
    linjeskift = "\r\n" if b"\r\n" in gammelt else "\n"
    # tomllib kan bare lese. tomlkit kan også skrive, og tar vare på kommentarene
    fil = tomlkit.parse(gammelt.decode("utf-8").replace("\r\n", "\n"))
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
    return tomlkit.dumps(fil).replace("\n", linjeskift).encode("utf-8")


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
