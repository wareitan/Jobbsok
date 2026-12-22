"""Demokilde for FINN, med oppdiktede annonser. Ingenting hentes fra finn.no.

FINN tillater ikke automatisk henting uten skriftlig samtykke (punkt 6):
https://www.finn.no/vilkar/brukervilkar-finn

Kilden heter derfor "finn-demo" og er av til du legger den til i `kilder` i
preferansene. Formatet er vårt eget, ikke FINNs. Annonsene er valgt slik at hvert
steg i flyten har noe å gjøre: et duplikat, feil sted og for få poeng.
"""

import json
from pathlib import Path

from jobbsok.modell import Jobb

DATA = Path(__file__).parent / "data" / "finn_demo.json"
ANNONSE_URL = "https://example.com/finn-demo/{id}"


def parse(annonser: list[dict]) -> list[Jobb]:
    """Gjør demoannonser om til Jobb-objekter."""
    return [
        Jobb(
            kilde="finn-demo",
            id=annonse["id"],
            tittel=annonse["tittel"],
            arbeidsgiver=annonse["firma"],
            sted=annonse["sted"],
            url=ANNONSE_URL.format(id=annonse["id"]),
            type=annonse.get("type"),
        )
        for annonse in annonser
    ]


def hent() -> list[Jobb]:
    """Leser demoannonsene fra fil."""
    return parse(json.loads(DATA.read_text(encoding="utf-8"))["annonser"])
