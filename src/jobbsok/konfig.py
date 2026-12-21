"""Leser brukerens preferanser fra en TOML-fil."""

import logging
import tomllib
from pathlib import Path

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
