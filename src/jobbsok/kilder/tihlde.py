"""Henter stillingsannonser fra linjeforeningen TIHLDE (tihlde.org/annonser).

API-et er åpent og krever ingen nøkkel. Kildekoden kaller det «Public endpoint»:
https://github.com/TIHLDE/Photon/blob/main/apps/api/src/routes/job/list.ts

Vi har ingen egen avtale med TIHLDE. Derfor henter vi sjelden (se LEVETID), lenker
tilbake til annonsen hos dem og tar ikke vare på annonsetekst eller kontaktinfo.
"""

import logging

import httpx

from jobbsok.kilder import Ufullstendig
from jobbsok.modell import Jobb, Type

logger = logging.getLogger(__name__)

API_URL = "https://photon.tihlde.org/api/jobs"
ANNONSE_URL = "https://tihlde.org/annonser/{id}"
TIMEOUT = 30.0
SIDESTORRELSE = 100  # det meste API-et tillater

# Overstyrer levetiden i mellomlageret. Det kommer få nye annonser, så hver time holder
LEVETID = 60 * 60  # sekunder
# Også etter en feil: vi har lovet å hente høyst én gang i timen
FEILPAUSE = LEVETID

TYPER: dict[str, Type] = {
    "summer_job": "sommerjobb",
    "part_time": "deltid",
    "full_time": "heltid",
}


def _rydd(tekst: str | None) -> str:
    """Fjerner linjeskift og doble mellomrom. Manglende felt gir tom tekst."""
    return " ".join((tekst or "").split())


def _frist(deadline: str | None) -> str | None:
    """Gjør "2027-01-17T22:55:00.000Z" om til "2027-01-17".

    Tiden er i UTC. En frist rett etter midnatt norsk tid blir derfor dagen før,
    altså den siste hele dagen du kan søke. Fristen blir aldri vist for sent.
    """
    return deadline[:10] if deadline else None


def parse(annonser: list[dict]) -> list[Jobb]:
    """Gjør annonser fra API-et om til Jobb-objekter, uten dem som har gått ut."""
    return [
        Jobb(
            kilde="tihlde",
            id=annonse["id"],
            tittel=_rydd(annonse.get("title")),
            arbeidsgiver=_rydd(annonse.get("company")),
            sted=_rydd(annonse.get("location")),
            url=ANNONSE_URL.format(id=annonse["id"]),
            frist=_frist(annonse.get("deadline")),
            type=TYPER.get(annonse.get("jobType")),
        )
        for annonse in annonser
        # API-et tar med annonser ut hele fristdagen, også etter klokkeslettet
        if not annonse.get("expired")
    ]


def hent(maks_sider: int = 5) -> list[Jobb]:
    """Henter alle aktive annonser, maks `maks_sider` sider à 100.

    Er det flere sider, kastes Ufullstendig med jobbene vi har. Er TIHLDE nede, kastes
    httpx.HTTPError, eller ValueError hvis svaret ikke kan leses.
    """
    annonser: list[dict] = []
    with httpx.Client(timeout=TIMEOUT) as klient:
        side_nr = 0  # API-et teller sider fra 0
        for _ in range(maks_sider):
            svar = klient.get(API_URL, params={"page": side_nr, "pageSize": SIDESTORRELSE})
            svar.raise_for_status()
            side = svar.json()
            annonser.extend(side["items"])
            # nextPage er null på siste side
            if side["nextPage"] is None:
                break
            side_nr = side["nextPage"]
        else:
            # Kjøres bare når løkken går ut uten break, altså før siste side
            logger.warning("TIHLDE: stoppet etter %d sider, annonser mangler", maks_sider)
            raise Ufullstendig(parse(annonser))

    jobber = parse(annonser)
    logger.info("TIHLDE: %d annonser, %d aktive jobber", len(annonser), len(jobber))
    return jobber
