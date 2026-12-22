"""Gir jobber poeng ut fra ord i tittelen, og sorterer de beste øverst."""

from dataclasses import dataclass

from jobbsok import ordtreff
from jobbsok.modell import Jobb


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


def _finn_treff(tittel: str, vekter: dict[str, int]) -> dict[str, int]:
    """Ordene som gir poeng. Et treff inne i et unntak, altså et ord med 0 poeng, teller ikke."""
    unntak = [
        spenn for ord_, vekt in vekter.items() if not vekt for spenn in ordtreff.finn(ord_, tittel)
    ]

    def teller(start: int, slutt: int) -> bool:
        return not any(fra <= start and slutt <= til for fra, til in unntak)

    return {
        ord_: vekt
        for ord_, vekt in vekter.items()
        if vekt and any(teller(*spenn) for spenn in ordtreff.finn(ord_, tittel))
    }


def ranger(jobber: list[Jobb], vekter: dict[str, int]) -> list[RangertJobb]:
    """Høyest poengsum først. Ved lik poengsum beholdes den opprinnelige rekkefølgen.

    Ord med 0 poeng er unntak: `{"leder": -6, "veileder": 0}` gir minus til «Teamleder»,
    men ikke til «Veileder».
    """
    rangert = []
    for jobb in jobber:
        treff = _finn_treff(jobb.tittel, vekter)
        rangert.append(RangertJobb(jobb, sum(treff.values()), treff))
    # sorted() er stabil, også med reverse=True
    return sorted(rangert, key=lambda r: r.poeng, reverse=True)
