"""Kobler sammen kilder, duplikatfjerning, filter og rangering.

Både kommandolinjen (__main__.py) og API-et bruker denne modulen, så logikken
finnes bare ett sted.
"""

import logging
import time
from collections.abc import Callable, Iterable
from threading import Lock
from types import ModuleType

from jobbsok.duplikater import fjern_duplikater
from jobbsok.filter import filtrer
from jobbsok.kilder import nav, tihlde
from jobbsok.modell import Jobb
from jobbsok.rangering import RangertJobb, ranger

logger = logging.getLogger(__name__)

# Hver kilde er en modul med funksjonen hent() -> list[Jobb].
# TODO: legg til finn (demodata) når den er ferdig
KILDER = (nav, tihlde)

LEVETID = 15 * 60  # sekunder. En kilde kan ha sin egen LEVETID


class Mellomlager:
    """Husker jobbene fra hver kilde i minnet, så ikke hvert kall går på nettet.

    Vi lagrer det kildene leverer, før filtrering. Da virker endrede preferanser med en gang.
    """

    def __init__(self, levetid: float = LEVETID, klokke: Callable[[], float] = time.monotonic):
        # monotonic påvirkes ikke av at systemklokken stilles. Testene sender inn sin egen klokke
        self._levetid = levetid
        self._klokke = klokke
        self._lagret: dict[str, tuple[float, list[Jobb]]] = {}
        self._las = Lock()

    def hent(self, kilde: ModuleType) -> list[Jobb]:
        """Jobbene fra kilden, enten fra minnet eller hentet på nytt."""
        # API-et kjører i flere tråder. Med låsen venter kall nummer to i stedet for å hente selv
        with self._las:
            na = self._klokke()
            if kilde.__name__ in self._lagret:
                tidspunkt, jobber = self._lagret[kilde.__name__]
                if na - tidspunkt < getattr(kilde, "LEVETID", self._levetid):
                    return jobber
            jobber = kilde.hent()
            # En tom liste betyr som regel at kilden er nede, så da prøver vi igjen neste gang
            if jobber:
                self._lagret[kilde.__name__] = (na, jobber)
            return jobber


LAGER = Mellomlager()


def finn_jobber(preferanser: dict, kilder: Iterable[ModuleType] = KILDER) -> list[RangertJobb]:
    """Henter fra alle kildene (via mellomlageret), fjerner duplikater, filtrerer og rangerer.

    Er min_poeng satt i preferansene, tas bare jobber med minst så mange poeng med.
    """
    jobber: list[Jobb] = []
    for kilde in kilder:
        try:
            jobber.extend(LAGER.hent(kilde))
        except Exception:
            # Bredt med vilje: en feil i én kilde skal aldri stoppe de andre
            logger.exception("Kilden %s feilet, fortsetter uten den", kilde.__name__)
    aktuelle = filtrer(fjern_duplikater(jobber), preferanser)
    rangert = ranger(aktuelle, preferanser.get("poeng", {}))
    min_poeng = preferanser.get("min_poeng")
    if min_poeng is None:
        return rangert
    return [r for r in rangert if r.poeng >= min_poeng]
