"""Én modul per jobbside. Hver modul har en funksjon hent() -> list[Jobb].

En tom liste betyr at kilden svarte, men ikke har noen aktive annonser. Er kilden nede,
kaster hent() feilen videre, så resten av programmet kan se forskjell.
"""

from jobbsok.modell import Jobb


class Ufullstendig(Exception):
    """Kilden hadde flere sider enn vi henter. `jobber` er de vi rakk å hente."""

    def __init__(self, jobber: list[Jobb]):
        super().__init__(f"Stoppet etter {len(jobber)} jobber")
        self.jobber = jobber
