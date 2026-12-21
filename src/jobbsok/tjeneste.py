"""Kobler sammen kilder, duplikatfjerning og filter.

Både kommandolinjen (__main__.py) og API-et bruker denne modulen, så logikken
finnes bare ett sted.
"""

import logging
from collections.abc import Iterable
from types import ModuleType

from jobbsok.duplikater import fjern_duplikater
from jobbsok.filter import filtrer
from jobbsok.kilder import nav
from jobbsok.modell import Jobb

logger = logging.getLogger(__name__)

# Hver kilde er en modul med funksjonen hent() -> list[Jobb].
# TODO: legg til finn og tihlde når de er ferdige
KILDER = (nav,)


def finn_jobber(preferanser: dict, kilder: Iterable[ModuleType] = KILDER) -> list[Jobb]:
    """Henter fra alle kildene, fjerner duplikater og filtrerer etter preferansene."""
    jobber: list[Jobb] = []
    for kilde in kilder:
        try:
            jobber.extend(kilde.hent())
        except Exception:
            # Bredt med vilje: en feil i én kilde skal aldri stoppe de andre
            logger.exception("Kilden %s feilet, fortsetter uten den", kilde.__name__)
    return filtrer(fjern_duplikater(jobber), preferanser)
