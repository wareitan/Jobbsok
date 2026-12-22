"""Gjør kildenes egne ord for stillingstype om til de tre typene nettsiden viser."""

import re

from jobbsok.modell import Type

_SOMMER = re.compile("sommer|summer")
_OMFANG: dict[str, Type] = {"heltid": "heltid", "deltid": "deltid"}


def finn(tittel: str, ansettelse: str | None, omfang: str | None) -> Type | None:
    """Typen ut fra tittelen, ansettelsen («Fast», «Sesong») og omfanget («Heltid»).

    Kildene kaller sommerjobber både «Feriejobb», «Sesong», «Engasjement» og «Vikariat», så
    tittelen må hjelpe til. Faste stillinger er unntaket: «Sommerfryd» er en barnehage.
    Sier ikke kilden nok, er typen ukjent. Vi gjetter ikke.
    """
    ansettelse = (ansettelse or "").strip().casefold()
    if ansettelse == "feriejobb":
        return "sommerjobb"
    if ansettelse and ansettelse != "fast" and _SOMMER.search(tittel.casefold()):
        return "sommerjobb"
    return _OMFANG.get((omfang or "").strip().casefold())
