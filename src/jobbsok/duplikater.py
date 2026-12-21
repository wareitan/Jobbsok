"""Fjerner jobber som ligger på flere kilder.

To jobber regnes som like hvis normalisert arbeidsgiver, tittel og sted er like.
Vi velger heller et duplikat for mye enn å slå sammen to ulike stillinger.
"""

import re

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


def _nokkel(jobb: Jobb) -> tuple[str, str, str]:
    return (
        _normaliser_arbeidsgiver(jobb.arbeidsgiver),
        _normaliser_tittel(jobb.tittel),
        _normaliser_sted(jobb.sted),
    )


def fjern_duplikater(jobber: list[Jobb]) -> list[Jobb]:
    """Beholder første forekomst av hver jobb, i opprinnelig rekkefølge.

    Ett gjennomløp med et set gir forventet O(n) tid og O(n) ekstra plass.
    """
    sett: set[tuple[str, str, str]] = set()
    resultat = []
    for jobb in jobber:
        nokkel = _nokkel(jobb)
        if nokkel in sett:
            continue
        sett.add(nokkel)
        resultat.append(jobb)
    return resultat
