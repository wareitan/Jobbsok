"""Gir jobber poeng ut fra ord i tittelen, og sorterer de beste øverst."""

import re
from dataclasses import dataclass

from jobbsok.modell import Jobb

# Så korte ord må stå alene. Ellers ville "it" gitt treff i "kapital".
MAKS_KORT_ORD = 3


@dataclass
class RangertJobb:
    jobb: Jobb
    poeng: int
    treff: dict[str, int]  # ordene som ga poeng, f.eks. {"student": 4}

    def forklaring(self) -> str:
        """F.eks. "9 poeng: sommerstudent +5, student +4"."""
        if not self.treff:
            return f"{self.poeng} poeng"
        deler = ", ".join(f"{ord_} {vekt:+d}" for ord_, vekt in self.treff.items())
        return f"{self.poeng} poeng: {deler}"


def _finnes(ord_: str, tittel: str) -> bool:
    """Korte ord må være hele ord. Lange ord kan være del av et ord ("sommerstudenter")."""
    ord_, tittel = ord_.casefold(), tittel.casefold()
    if len(ord_) <= MAKS_KORT_ORD:
        return re.search(rf"\b{re.escape(ord_)}\b", tittel) is not None
    return ord_ in tittel


def ranger(jobber: list[Jobb], vekter: dict[str, int]) -> list[RangertJobb]:
    """Høyest poengsum først. Ved lik poengsum beholdes den opprinnelige rekkefølgen."""
    rangert = []
    for jobb in jobber:
        treff = {ord_: vekt for ord_, vekt in vekter.items() if _finnes(ord_, jobb.tittel)}
        rangert.append(RangertJobb(jobb, sum(treff.values()), treff))
    # sorted() er stabil, også med reverse=True
    return sorted(rangert, key=lambda r: r.poeng, reverse=True)
