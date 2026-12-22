"""Lagrer søknadene dine i en SQLite-database, så de overlever en omstart.

Annonser forsvinner fra kildene, så vi tar vare på det du trenger for å kjenne igjen
jobben. Annonsetekst og kontaktpersoner lagres ikke.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Literal, get_args

from jobbsok.modell import EndretImens, Jobb

DATABASE = Path("data/soknader.db")
Status = Literal["lagret", "søkt", "intervju", "tilbud", "avslag"]
STATUSER = get_args(Status)

_TABELL = """
CREATE TABLE IF NOT EXISTS soknader (
    kilde        TEXT NOT NULL,
    jobb_id      TEXT NOT NULL,
    tittel       TEXT NOT NULL,
    arbeidsgiver TEXT NOT NULL,
    url          TEXT NOT NULL,
    frist        TEXT,
    status       TEXT NOT NULL DEFAULT 'lagret',
    notat        TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (kilde, jobb_id)
)
"""


@dataclass
class Soknad:
    kilde: str
    jobb_id: str  # id hos kilden. Sammen med kilde er den nøkkelen
    tittel: str
    arbeidsgiver: str
    url: str
    frist: str | None  # ÅÅÅÅ-MM-DD hvis kjent
    status: str  # en av STATUSER
    notat: str

    @property
    def versjon(self) -> str:
        """Laget av feltene som kan endres, så den er ny når ett av dem er det."""
        return sha256(json.dumps([self.status, self.notat, self.frist]).encode()).hexdigest()


@contextmanager
def _koble_til(sti: Path) -> Iterator[sqlite3.Connection]:
    """Åpner databasen, og lager mappen og tabellen hvis de mangler."""
    sti.parent.mkdir(parents=True, exist_ok=True)
    # `with kobling` lagrer endringene, eller angrer dem ved feil, men lukker ikke filen.
    # Det gjør closing()
    with closing(sqlite3.connect(sti)) as kobling, kobling:
        kobling.row_factory = sqlite3.Row
        kobling.execute(_TABELL)
        yield kobling


def sjekk_frist(frist: str) -> str:
    """Gir fristen tilbake uendret, eller ValueError hvis formatet ikke er ÅÅÅÅ-MM-DD.

    Fristen lagres som tekst, og sorteres bare riktig i dette formatet.
    """
    try:
        # fromisoformat godtar også "20270115", så vi sjekker at teksten er uendret
        gyldig = date.fromisoformat(frist).isoformat() == frist
    except ValueError:
        gyldig = False
    if not gyldig:
        raise ValueError(f"Ugyldig frist {frist!r}. Bruk ÅÅÅÅ-MM-DD")
    return frist


def lagre(jobb: Jobb, sti: Path = DATABASE) -> bool:
    """Lagrer jobben med status "lagret". Gir False hvis den er lagret fra før.

    En jobb som er lagret fra før, røres ikke, så status og notat går ikke tapt.
    """
    if jobb.frist is not None:
        sjekk_frist(jobb.frist)
    with _koble_til(sti) as kobling:
        resultat = kobling.execute(
            """
            INSERT INTO soknader (kilde, jobb_id, tittel, arbeidsgiver, url, frist)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (kilde, jobb_id) DO NOTHING
            """,
            (jobb.kilde, jobb.id, jobb.tittel, jobb.arbeidsgiver, jobb.url, jobb.frist),
        )
        return resultat.rowcount == 1


def hent_alle(sti: Path = DATABASE) -> list[Soknad]:
    """Alle søknadene, med nærmeste frist først. De uten frist kommer sist."""
    with _koble_til(sti) as kobling:
        rader = kobling.execute("SELECT * FROM soknader ORDER BY frist IS NULL, frist, tittel")
        return [Soknad(**rad) for rad in rader]


def hent(kilde: str, jobb_id: str, sti: Path = DATABASE) -> Soknad | None:
    """Én søknad, eller None hvis den ikke finnes."""
    with _koble_til(sti) as kobling:
        return _hent(kobling, kilde, jobb_id)


def _hent(kobling: sqlite3.Connection, kilde: str, jobb_id: str) -> Soknad | None:
    rad = kobling.execute(
        "SELECT * FROM soknader WHERE kilde = ? AND jobb_id = ?", (kilde, jobb_id)
    ).fetchone()
    return Soknad(**rad) if rad else None


def endre(
    kilde: str,
    jobb_id: str,
    *,
    status: str | None = None,
    notat: str | None = None,
    frist: str | None = None,
    versjon: str | None = None,
    sti: Path = DATABASE,
) -> Soknad | None:
    """Endrer feltene du sender inn. Gir søknaden slik den ble, eller None hvis den ikke finnes.

    None betyr «ikke endre». Tom tekst fjerner notatet eller fristen.
    Ugyldig status eller frist gir ValueError.
    Er `versjon` oppgitt, og søknaden er endret siden, kastes EndretImens og ingenting lagres.
    """
    if status is not None and status not in STATUSER:
        raise ValueError(f"Ugyldig status {status!r}. Velg blant: {', '.join(STATUSER)}")
    if frist:
        sjekk_frist(frist)
    with _koble_til(sti) as kobling:
        # Låser for skriving før vi leser. Ellers kunne to lagringer sjekket samme versjon
        kobling.execute("BEGIN IMMEDIATE")
        gammel = _hent(kobling, kilde, jobb_id)
        if gammel is None:
            return None
        ny = replace(
            gammel,
            status=gammel.status if status is None else status,
            notat=gammel.notat if notat is None else notat,
            frist=gammel.frist if frist is None else frist or None,
        )
        # Blir innholdet det samme, går ingenting tapt. Da kan en lagring trygt gjentas
        if versjon not in (None, gammel.versjon) and ny != gammel:
            raise EndretImens(f"Søknaden {kilde}-{jobb_id} er endret siden den ble lest")
        kobling.execute(
            """
            UPDATE soknader SET status = ?, notat = ?, frist = ?
            WHERE kilde = ? AND jobb_id = ?
            """,
            (ny.status, ny.notat, ny.frist, kilde, jobb_id),
        )
        return ny


def slett(kilde: str, jobb_id: str, sti: Path = DATABASE) -> bool:
    """Sletter hele raden, også notatet. Gir False hvis søknaden ikke finnes."""
    with _koble_til(sti) as kobling:
        resultat = kobling.execute(
            "DELETE FROM soknader WHERE kilde = ? AND jobb_id = ?", (kilde, jobb_id)
        )
        return resultat.rowcount == 1
