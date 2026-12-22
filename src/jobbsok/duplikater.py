"""Slår sammen jobber som ligger på flere kilder.

To jobber regnes som like hvis normalisert arbeidsgiver, tittel og sted er like, og
titlene ikke har ulike årstall. Mangler arbeidsgiveren, slås de aldri sammen.
Vi velger heller et duplikat for mye enn å slå sammen to ulike stillinger.
"""

import re
from collections import defaultdict
from dataclasses import replace

from jobbsok.modell import Jobb

# Selskapsformer som eget ord helt til slutt i navnet, f.eks. "DNB ASA" -> "dnb"
_SELSKAPSFORM = re.compile(r"\s+(asa|as|sa|ans|da)$")
# Årstall som eget ord, f.eks. "Sommerjobb 2027" -> "sommerjobb"
_ARSTALL = re.compile(r"\b(19|20)\d{2}\b")
# Tegn som kan bli hengende igjen når årstall fjernes, f.eks. "Sommerjobb - 2027"
_RESTTEGN = " -–,:|"


def _normaliser(tekst: str) -> str:
    """Felles regler: små bokstaver og ett mellomrom mellom ord."""
    return " ".join(tekst.casefold().split())


def _normaliser_arbeidsgiver(arbeidsgiver: str) -> str:
    return _SELSKAPSFORM.sub("", _normaliser(arbeidsgiver))


def _normaliser_tittel(tittel: str) -> str:
    uten_ar = _ARSTALL.sub("", tittel)
    return _normaliser(uten_ar).strip(_RESTTEGN)


def _normaliser_sted(sted: str) -> str:
    # Kildene skriver sted ulikt ("Oslo" og "Oslo, Norge"), så vi bruker bare første del
    return _normaliser(sted.split(",")[0])


def _arstall(tittel: str) -> frozenset[str]:
    return frozenset(treff.group() for treff in _ARSTALL.finditer(tittel))


def _nokkel(jobb: Jobb) -> tuple[str, ...]:
    arbeidsgiver = _normaliser_arbeidsgiver(jobb.arbeidsgiver)
    if not arbeidsgiver:
        # Tittel og sted er ikke nok til å si at to jobber er like. Da må det være samme annonse
        return jobb.kilde, jobb.id
    return arbeidsgiver, _normaliser_tittel(jobb.tittel), _normaliser_sted(jobb.sted)


def ligner(a: Jobb, b: Jobb) -> bool:
    """Om to jobber trolig er den samme. Har begge årstall i tittelen, må de være like."""
    ar_a, ar_b = _arstall(a.tittel), _arstall(b.tittel)
    if ar_a and ar_b and ar_a != ar_b:
        return False
    return _nokkel(a) == _nokkel(b)


def fjern_duplikater(jobber: list[Jobb]) -> list[Jobb]:
    """Beholder første forekomst av hver jobb, i opprinnelig rekkefølge.

    Mangler den frist eller type, hentes de fra det første duplikatet som har dem. Alt
    annet kommer fra den første, så id-en til en lagret søknad ikke endres.

    To gjennomløp med dict gir forventet O(n) tid og O(n) ekstra plass.
    """
    arstall = defaultdict(set)
    for jobb in jobber:
        if ar := _arstall(jobb.tittel):
            arstall[_nokkel(jobb)].add(ar)

    resultat: dict[tuple, Jobb] = {}
    for jobb in jobber:
        nokkel = _nokkel(jobb)
        # «Sommerjobb» og «Sommerjobb 2027» er samme jobb. Finnes også «Sommerjobb 2028», vet vi
        # ikke hvilken av dem den uten årstall er, så da holdes alle fra hverandre
        if len(arstall[nokkel]) > 1:
            nokkel = (*nokkel, _arstall(jobb.tittel))
        forste = resultat.setdefault(nokkel, jobb)
        frist, type_ = forste.frist or jobb.frist, forste.type or jobb.type
        if (frist, type_) != (forste.frist, forste.type):
            # En kopi, for den opprinnelige ligger i mellomlageret
            resultat[nokkel] = replace(forste, frist=frist, type=type_)
    return list(resultat.values())
