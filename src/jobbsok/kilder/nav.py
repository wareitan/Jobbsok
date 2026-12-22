"""Henter stillinger fra NAVs offentlige stillingsfeed (arbeidsplassen.nav.no).

Dokumentasjon: https://navikt.github.io/pam-stilling-feed/
Vilkår: https://arbeidsplassen.nav.no/vilkar-api

Feeden er en logg over endringer, ikke et søk: samme annonse kan dukke opp
flere ganger (f.eks. først ACTIVE, så INACTIVE). Vi går gjennom alle
oppføringene i rekkefølge, lar den siste versjonen av hver annonse vinne og
beholder bare aktive annonser (vilkårene krever at inaktive fjernes).
"""

import logging
import re
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx

from jobbsok.modell import Jobb

logger = logging.getLogger(__name__)

BASE_URL = "https://pam-stilling-feed.nav.no"
TOKEN_URL = f"{BASE_URL}/api/publicToken"
ANNONSE_URL = "https://arbeidsplassen.nav.no/stillinger/stilling/{uuid}"
TIMEOUT = 30.0


def _rydd(tekst: str | None) -> str:
    """Fjerner linjeskift og doble mellomrom. Manglende felt gir tom tekst."""
    return " ".join((tekst or "").split())


def parse(oppforinger: list[dict]) -> list[Jobb]:
    """Gjør feed-oppføringer (i rekkefølge) om til aktive Jobb-objekter."""
    siste: dict[str, dict] = {}
    for oppforing in oppforinger:
        entry = oppforing["_feed_entry"]
        # Senere oppføringer overskriver tidligere for samme annonse
        siste[entry["uuid"]] = entry

    return [
        Jobb(
            kilde="nav",
            id=uuid,
            tittel=_rydd(entry.get("title")),
            arbeidsgiver=_rydd(entry.get("businessName")),
            # NAV skriver kommunen med store bokstaver, f.eks. "TRONDHEIM"
            sted=_rydd(entry.get("municipal")).title(),
            url=ANNONSE_URL.format(uuid=uuid),
        )
        for uuid, entry in siste.items()
        if entry["status"] == "ACTIVE"
    ]


def _hent_token(klient: httpx.Client) -> str:
    """Henter det offentlige tokenet. NAV bytter det jevnlig, så vi henter det hver gang."""
    svar = klient.get(TOKEN_URL)
    svar.raise_for_status()
    treff = re.search(r"eyJ[\w.-]+", svar.text)
    if treff is None:
        raise ValueError("Fant ikke token i svaret fra NAV")
    return treff.group(0)


def hent(dager: int = 7, maks_sider: int = 50) -> list[Jobb]:
    """Henter endringer fra de siste `dager` dagene, maks `maks_sider` sider à 1000.

    Feeden starter med de eldste endringene. Stopper vi for tidlig, mangler derfor
    de nyeste annonsene, så vi logger en advarsel hvis sidegrensen nås.

    Er NAV nede, logges feilen og vi returnerer en tom liste, så de andre kildene
    fortsatt kan brukes.
    """
    fra = datetime.now(UTC) - timedelta(days=dager)
    oppforinger: list[dict] = []
    try:
        with httpx.Client(base_url=BASE_URL, timeout=TIMEOUT) as klient:
            token = _hent_token(klient)
            headere = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "If-Modified-Since": format_datetime(fra, usegmt=True),
            }
            url = "/api/v1/feed"
            for _ in range(maks_sider):
                svar = klient.get(url, headers=headere)
                svar.raise_for_status()
                side = svar.json()
                oppforinger.extend(side["items"])
                # next_id er null når vi har nådd slutten av feeden
                if not side.get("next_id"):
                    break
                url = side["next_url"]
            else:
                # Kjøres bare når løkken går ut uten break, altså før slutten er nådd
                logger.warning("NAV: stoppet etter %d sider, nyeste annonser mangler", maks_sider)
    except (httpx.HTTPError, ValueError) as feil:
        logger.error("Klarte ikke å hente fra NAV: %s", feil)
        return []

    jobber = parse(oppforinger)
    logger.info("NAV: %d oppføringer, %d aktive jobber", len(oppforinger), len(jobber))
    return jobber
