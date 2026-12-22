"""Finner ord i titler. Brukes både til poeng og til ord som skjuler jobben."""

import re

# Så korte ord må stå alene. Ellers ville "it" gitt treff i "kapital".
MAKS_KORT_ORD = 3


def finn(ord_: str, tittel: str) -> list[tuple[int, int]]:
    """Start og slutt for hvert treff. Lange ord kan være del av et ord ("sommerstudenter")."""
    monster = re.escape(ord_.casefold())
    if ord_ and len(ord_) <= MAKS_KORT_ORD:
        # \b virker ikke etter "c++" og "c#", for den krever en bokstav eller et tall på den ene
        # siden. + og # regnes med i ordet, så "c" ikke treffer i "c++"
        monster = rf"(?<!\w){monster}(?![\w+#])"
    return [treff.span() for treff in re.finditer(monster, tittel.casefold())]
