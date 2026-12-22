"""Kobler sammen kilder, filter, duplikatfjerning og rangering.

Både kommandolinjen (__main__.py) og API-et bruker denne modulen, så logikken
finnes bare ett sted.
"""

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from threading import Lock
from types import ModuleType
from typing import Literal

import httpx

from jobbsok.duplikater import fjern_duplikater
from jobbsok.filter import filtrer
from jobbsok.kilder import Ufullstendig, finn, jobbnorge, nav, tihlde
from jobbsok.modell import Detaljer, Jobb
from jobbsok.rangering import RangertJobb, ranger

logger = logging.getLogger(__name__)

# Hver kilde er en modul med funksjonen hent() -> list[Jobb]. Se kilder/__init__.py.
# Nøklene er navnene som brukes i `kilder` i preferansene.
KILDER: dict[str, ModuleType] = {
    "nav": nav,
    "tihlde": tihlde,
    "jobbnorge": jobbnorge,
    "finn-demo": finn,
}
# Brukes når preferansene ikke sier noe. Demodata må slås på med vilje.
# Den første beholdes ved duplikater, så nye kilder står sist. Da endres ikke id-ene som er lagret
STANDARDKILDER = ("nav", "tihlde", "jobbnorge")

# Hvor lenge vi venter før kilden kalles igjen, i sekunder. En kilde kan ha sine egne verdier
LEVETID = 15 * 60
FEILPAUSE = 2 * 60  # kortere, så jobbene kommer raskt tilbake når kilden virker igjen

# Detaljer krever ett kall per annonse, så de hentes bare for jobbene øverst i listen. Med
# eksempelfilen er det rundt 10. Grensen er for den som viser alle jobbene i hele landet
MAKS_DETALJER = 30

Status = Literal["ok", "ufullstendig", "feil"]


@dataclass(frozen=True)
class Henting:
    """Resultatet av siste forsøk på å hente fra en kilde."""

    jobber: list[Jobb]
    status: Status
    neste_forsok: float  # tidspunkt på klokken til mellomlageret
    # Fylles etter hvert som jobbene vises, og er borte når kilden hentes på nytt.
    # None betyr at vi prøvde, men ikke fikk svar
    detaljer: dict[str, Detaljer | None] = field(default_factory=dict)


@dataclass(frozen=True)
class Kildestatus:
    navn: str  # slik kilden heter i preferansene
    status: Status
    antall: int  # annonser fra kilden, før filtrering
    neste_forsok_om: float  # sekunder


class Mellomlager:
    """Husker siste henting fra hver kilde i minnet, så ikke hvert kall går på nettet.

    Vi lagrer det kildene leverer, før filtrering. Da virker endrede preferanser med en gang.
    Feil huskes også. Ellers ville en kilde som er nede, blitt kalt på nytt hver gang.
    """

    def __init__(self, klokke: Callable[[], float] = time.monotonic):
        # monotonic påvirkes ikke av at systemklokken stilles. Testene sender inn sin egen klokke
        self.klokke = klokke
        self._lagret: dict[str, Henting] = {}
        self._las = Lock()

    def hent(self, kilde: ModuleType) -> Henting:
        """Siste henting fra kilden, enten fra minnet eller gjort på nytt. Kaster aldri feil."""
        # API-et kjører i flere tråder. Med låsen venter kall nummer to i stedet for å hente selv
        with self._las:
            lagret = self._lagret.get(kilde.__name__)
            if lagret and self.klokke() < lagret.neste_forsok:
                return lagret
            jobber, status = _hent_fra(kilde)
            if status == "feil":
                pause = getattr(kilde, "FEILPAUSE", FEILPAUSE)
            else:
                pause = getattr(kilde, "LEVETID", LEVETID)
            # Klokken leses på nytt, så et langt tidsavbrudd ikke spiser opp pausen
            henting = Henting(jobber, status, self.klokke() + pause)
            self._lagret[kilde.__name__] = henting
            return henting

    def detaljer(self, kilde: ModuleType, ider: list[str]) -> dict[str, Detaljer | None]:
        """Detaljene til annonsene. Bare de vi ikke har prøvd før, hentes. Kaster aldri feil."""
        with self._las:
            lagret = self._lagret.get(kilde.__name__)
            if lagret is None:
                return {}
            mangler = [id_ for id_ in ider if id_ not in lagret.detaljer]
            if mangler:
                nye = _hent_detaljer_fra(kilde, mangler)
                lagret.detaljer.update({id_: nye.get(id_) for id_ in mangler})
            return {id_: lagret.detaljer[id_] for id_ in ider}


def _hent_fra(kilde: ModuleType) -> tuple[list[Jobb], Status]:
    """Henter fra kilden og gjør feil om til en status, så én kilde aldri stopper de andre."""
    try:
        return kilde.hent(), "ok"
    except Ufullstendig as feil:
        return feil.jobber, "ufullstendig"
    except (httpx.HTTPError, ValueError) as feil:
        # Ventet: kilden er nede, eller svaret kan ikke leses. Én linje i loggen holder
        logger.error("Klarte ikke å hente fra %s: %s", kilde.__name__, feil)
    except Exception:
        # Bredt med vilje. Dette er trolig en feil i koden vår, så vi logger alt
        logger.exception("Kilden %s feilet, fortsetter uten den", kilde.__name__)
    return [], "feil"


def _hent_detaljer_fra(kilde: ModuleType, ider: list[str]) -> dict[str, Detaljer]:
    """Uten detaljer mangler bare frist og type, så en feil her skal aldri skjule jobbene."""
    try:
        return kilde.hent_detaljer(ider)
    except (httpx.HTTPError, ValueError) as feil:
        logger.error("Klarte ikke å hente detaljer fra %s: %s", kilde.__name__, feil)
    except Exception:
        logger.exception("Detaljene fra %s feilet, fortsetter uten dem", kilde.__name__)
    return {}


LAGER = Mellomlager()


def velg_kilder(preferanser: dict) -> list[ModuleType]:
    """Kildene som står i preferansene, i samme rekkefølge. Ukjente navn gir en advarsel."""
    valgte = []
    for navn in preferanser.get("kilder", STANDARDKILDER):
        if navn in KILDER:
            valgte.append(KILDER[navn])
        else:
            logger.warning("Ukjent kilde %r. Velg blant: %s", navn, ", ".join(KILDER))
    return valgte


def kildestatus(preferanser: dict) -> list[Kildestatus]:
    """Hvordan det gikk med hver kilde i preferansene.

    Bruker samme mellomlager som finn_jobber(), så dette gir ingen ekstra henting.
    """
    resultat = []
    for navn in preferanser.get("kilder", STANDARDKILDER):
        if navn not in KILDER:
            continue  # velg_kilder() advarer om ukjente navn
        henting = LAGER.hent(KILDER[navn])
        ventetid = max(0, henting.neste_forsok - LAGER.klokke())
        resultat.append(Kildestatus(navn, henting.status, len(henting.jobber), ventetid))
    return resultat


def _legg_til_detaljer(rangert: list[RangertJobb]) -> list[RangertJobb]:
    """Fyller inn frist, type og fagområde for de øverste jobbene, hvis kilden har detaljer."""
    ider: dict[str, list[str]] = {}
    for r in rangert[:MAKS_DETALJER]:
        if hasattr(KILDER.get(r.jobb.kilde), "hent_detaljer"):
            ider.setdefault(r.jobb.kilde, []).append(r.jobb.id)
    detaljer = {navn: LAGER.detaljer(KILDER[navn], liste) for navn, liste in ider.items()}

    resultat = []
    for r in rangert:
        if d := detaljer.get(r.jobb.kilde, {}).get(r.jobb.id):
            # Kopier, for de opprinnelige ligger i mellomlageret. Det kilden selv sier, går
            # foran det som er hentet fra et duplikat
            jobb = replace(
                r.jobb,
                frist=d.frist or r.jobb.frist,
                type=d.type or r.jobb.type,
                fagomrade=d.fagomrade,
            )
            r = replace(r, jobb=jobb)
        resultat.append(r)
    return resultat


def finn_jobber(preferanser: dict, kilder: Iterable[ModuleType] | None = None) -> list[RangertJobb]:
    """Henter fra kildene (via mellomlageret), filtrerer, fjerner duplikater og rangerer.

    Uten `kilder` brukes de som står i preferansene. Testene sender inn sine egne.
    Er min_poeng satt i preferansene, tas bare jobber med minst så mange poeng med.
    De øverste får frist og type fra detaljene sine, hvis kilden har dem der.
    """
    if kilder is None:
        kilder = velg_kilder(preferanser)
    jobber: list[Jobb] = []
    for kilde in kilder:
        jobber.extend(LAGER.hent(kilde).jobber)
    # Filteret må gå først. Ellers kan "Oslo" fortrenge duplikatet "Oslo, Trondheim",
    # og så bli fjernet av stedsfilteret, slik at jobben forsvinner helt
    aktuelle = fjern_duplikater(filtrer(jobber, preferanser))
    rangert = ranger(aktuelle, preferanser.get("poeng", {}))
    min_poeng = preferanser.get("min_poeng")
    if min_poeng is not None:
        rangert = [r for r in rangert if r.poeng >= min_poeng]
    # Til slutt, så det bare gjøres kall for jobber som faktisk vises
    return _legg_til_detaljer(rangert)
