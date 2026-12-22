from dataclasses import dataclass
from typing import Literal

Type = Literal["sommerjobb", "deltid", "heltid"]


@dataclass
class Jobb:
    kilde: str  # f.eks. "nav"
    id: str  # id hos kilden
    tittel: str
    arbeidsgiver: str
    sted: str
    url: str
    frist: str | None = None  # ÅÅÅÅ-MM-DD hvis kjent
    type: Type | None = None  # None betyr ukjent
    fagomrade: str | None = None  # f.eks. "IT". Bare NAV oppgir det


@dataclass(frozen=True)
class Detaljer:
    """Det en kilde bare oppgir på siden til hver enkelt annonse."""

    frist: str | None = None
    type: Type | None = None
    fagomrade: str | None = None


class EndretImens(Exception):
    """Det som skulle lagres, bygger på noe som er endret i mellomtiden."""
