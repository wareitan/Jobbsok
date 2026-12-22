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

from jobbsok.kilder import Ufullstendig
from jobbsok.modell import Jobb

logger = logging.getLogger(__name__)

BASE_URL = "https://pam-stilling-feed.nav.no"
TOKEN_URL = f"{BASE_URL}/api/publicToken"
ANNONSE_URL = "https://arbeidsplassen.nav.no/stillinger/stilling/{uuid}"
TIMEOUT = 30.0
# Eldre annonser kommer ikke med, selv om de er aktive. 14 dager var 31 sider i desember 2026,
# så MAKS_SIDER gir god plass i travlere perioder
DAGER = 14
MAKS_SIDER = 100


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


def hent(dager: int = DAGER, maks_sider: int = MAKS_SIDER) -> list[Jobb]:
    """Henter endringer fra de siste `dager` dagene, maks `maks_sider` sider à 1000.

    Feeden starter med de eldste endringene. Stopper vi for tidlig, mangler derfor
    de nyeste annonsene, og da kastes Ufullstendig med jobbene vi har.

    Er NAV nede, kastes httpx.HTTPError, eller ValueError hvis svaret ikke kan leses.
    """
    fra = datetime.now(UTC) - timedelta(days=dager)
    oppforinger: list[dict] = []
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
            raise Ufullstendig(parse(oppforinger))

    jobber = parse(oppforinger)
    logger.info("NAV: %d oppføringer, %d aktive jobber", len(oppforinger), len(jobber))
    return jobber
