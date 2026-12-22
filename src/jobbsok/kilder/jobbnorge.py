"""Henter stillingsannonser fra Jobbnorge (jobbnorge.no). De fleste er i det offentlige.

API-et heter «Jobbnorge Public API», er åpent og krever ingen nøkkel:
https://publicapi.jobbnorge.no/swagger/index.html

Vi har ikke funnet egne vilkår for API-et. Derfor henter vi sjelden (se LEVETID), lenker
tilbake til annonsen hos dem og tar ikke vare på annonseteksten.
"""

import logging
from datetime import datetime

import httpx

from jobbsok import stillingstype
from jobbsok.kilder import Ufullstendig
from jobbsok.modell import Jobb

logger = logging.getLogger(__name__)

API_URL = "https://publicapi.jobbnorge.no/v3/Jobs"
ANNONSE_URL = "https://www.jobbnorge.no/ledige-stillinger/stilling/{id}"
TIMEOUT = 30.0
# Ett kall gir alle annonsene i landet. Det var 1613 i desember 2026, så her er det god plass
MAKS_ANNONSER = 5000

# Overstyrer levetiden i mellomlageret. Svaret er på rundt 2 MB, så hver time holder
LEVETID = 60 * 60  # sekunder
FEILPAUSE = LEVETID  # også etter en feil


def _rydd(tekst: str | None) -> str:
    """Fjerner linjeskift og doble mellomrom. Manglende felt gir tom tekst."""
    return " ".join((tekst or "").split())


def _arbeidsgiver(annonse: dict) -> str:
    """Noen annonser ber om at avdelingen vises, f.eks. når et byrå lyser ut for en kunde."""
    if annonse.get("regardDepartmentAsEmployer") and annonse.get("department"):
        return _rydd(annonse["department"])
    return _rydd(annonse.get("employer"))


def _sted(steder: list[dict] | None) -> str:
    """Alle kommunene, uten gjentakelser: "Oslo, Bergen". Utlandet har ofte ingen kommune.

    Kommuner med flere navn deles opp, så "Tromsø - Romsa" passer når du søker på "Tromsø".
    """
    navn = [
        _rydd(del_)
        for sted in steder or []
        for del_ in (sted.get("municipality") or "").split(" - ")
    ]
    return ", ".join(dict.fromkeys(n for n in navn if n))  # dict beholder rekkefølgen


def _frist(deadline: str | None) -> str | None:
    """Gjør "31.01.2027" om til "2027-01-31". "Løpende" og andre tekster gir ingen frist."""
    try:
        return datetime.strptime(deadline or "", "%d.%m.%Y").date().isoformat()
    except ValueError:
        return None


def parse(annonser: list[dict]) -> list[Jobb]:
    """Gjør annonser fra API-et om til Jobb-objekter."""
    return [
        Jobb(
            kilde="jobbnorge",
            id=str(annonse["id"]),
            tittel=_rydd(annonse.get("title")),
            arbeidsgiver=_arbeidsgiver(annonse),
            sted=_sted(annonse.get("locations")),
            url=ANNONSE_URL.format(id=annonse["id"]),
            frist=_frist(annonse.get("deadline")),
            type=stillingstype.finn(
                annonse.get("title") or "", annonse.get("jobDuration"), annonse.get("jobScope")
            ),
        )
        for annonse in annonser
    ]


def hent(maks_annonser: int = MAKS_ANNONSER) -> list[Jobb]:
    """Henter alle aktive annonser med ett kall.

    Får vi så mange som vi ba om, kan det finnes flere. Da kastes Ufullstendig med jobbene vi
    har. Er Jobbnorge nede, kastes httpx.HTTPError, eller ValueError hvis svaret ikke kan leses.
    """
    with httpx.Client(timeout=TIMEOUT) as klient:
        svar = klient.get(API_URL, params={"results": maks_annonser})
        svar.raise_for_status()
        jobber = parse(svar.json()["jobs"])

    if len(jobber) >= maks_annonser:
        logger.warning("Jobbnorge: stoppet etter %d annonser, resten mangler", len(jobber))
        raise Ufullstendig(jobber)
    logger.info("Jobbnorge: %d aktive jobber", len(jobber))
    return jobber
