from dataclasses import dataclass


@dataclass
class Jobb:
    kilde: str          # f.eks. "finn"
    id: str             # id hos kilden
    tittel: str
    arbeidsgiver: str
    sted: str
    url: str
    frist: str | None = None   # ÅÅÅÅ-MM-DD hvis kjent
