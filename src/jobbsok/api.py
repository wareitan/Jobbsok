"""REST-API og nettside. Start med: uvicorn jobbsok.api:app --reload"""

import math
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from jobbsok import soknader, tjeneste
from jobbsok.konfig import lagre_preferanser, les_med_versjon, les_preferanser
from jobbsok.modell import EndretImens, Jobb, Type
from jobbsok.rangering import RangertJobb
from jobbsok.soknader import DATABASE, Soknad, Status, sjekk_frist
from jobbsok.tjeneste import finn_jobber, kildestatus

FRONTEND = Path(__file__).parent / "frontend"

app = FastAPI(title="jobbsok", description="Studentjobber, rangert etter dine preferanser.")

# Samme regel som i databasen. ValueError blir til 422
Frist = Annotated[str, AfterValidator(sjekk_frist)]


def _sjekk_ord(ord_: str) -> str:
    """Tom tekst finnes i alle titler, så et tomt utelukket ord ville fjernet alle jobbene."""
    if not ord_.strip():
        raise ValueError("Ordet kan ikke være tomt")
    return ord_


def _sjekk_like(poeng: dict[str, int]) -> dict[str, int]:
    """Rangeringen skiller ikke mellom store og små bokstaver, så «IT» og «it» gir dobbelt opp."""
    if len({ord_.casefold() for ord_ in poeng}) < len(poeng):
        raise ValueError("Samme ord står to ganger")
    return poeng


Ord = Annotated[str, AfterValidator(_sjekk_ord)]
# strict: "4" og true er ikke tall
Poeng = Annotated[int, Field(strict=True, ge=-100, le=100)]


class JobbSvar(BaseModel):
    """Slik ser en jobb ut i API-et."""

    id: str
    kilde: str
    tittel: str
    arbeidsgiver: str
    sted: str
    url: str
    frist: str | None
    type: Type | None  # null når kilden ikke sier det
    fagomrade: str | None
    poeng: int
    treff: dict[str, int]


class KildeSvar(BaseModel):
    """Hvordan siste henting fra en kilde gikk.

    `ok` med `antall` 0 betyr at kilden svarte, men ikke har noen aktive annonser.
    """

    navn: str
    status: tjeneste.Status
    antall: int  # annonser fra kilden, før preferansene er brukt
    neste_forsok_om: int  # sekunder til kilden kan hentes på nytt


class SoknadSvar(BaseModel):
    """Slik ser en søknad ut i API-et."""

    id: str  # samme id som jobben har i /jobber
    kilde: str
    tittel: str
    arbeidsgiver: str
    url: str
    frist: str | None
    status: Status
    notat: str
    versjon: str  # sendes tilbake i PATCH, så en gammel fane ikke overskriver noe nyere


class NySoknad(BaseModel):
    """Bare id-en trengs. Resten henter API-et fra jobben selv.

    `"likevel": true` lagrer jobben også når den ligner på en du har lagret.
    """

    # forbid: et feilstavet felt gir 422 i stedet for å bli oversett
    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": {"id": "nav-123"}})

    id: str
    likevel: bool = False


class SoknadEndring(BaseModel):
    """Felter som ikke sendes, endres ikke. `"frist": null` fjerner fristen.

    `versjon` må alltid med, og er den du fikk sist søknaden ble hentet eller endret.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "status": "søkt",
                "notat": "Sendt mandag",
                "frist": "2027-01-15",
                "versjon": "versjonen fra GET /soknader",
            }
        },
    )

    # None er bare en plassholder for «ikke sendt». Sendes null som status eller notat, blir det 422
    status: Status = None
    notat: str = None
    frist: Frist | None = None
    versjon: str


class PreferanserSvar(BaseModel):
    """Preferansene som kan endres på nettsiden. Resten av filen, som `kilder`, er ikke med."""

    steder: list[str] = []
    utelukk_ord: list[str] = []
    min_poeng: int | None = None
    poeng: dict[str, int] = {}
    versjon: str  # sendes tilbake i PUT, så en gammel fane ikke overskriver noe nyere


class NyePreferanser(BaseModel):
    """Alle feltene må sendes, for PUT erstatter alt. `"min_poeng": null` viser alle jobbene.

    `versjon` er den du fikk fra GET eller forrige PUT.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "steder": ["Trondheim"],
                "utelukk_ord": ["telefonsalg"],
                "min_poeng": 1,
                "poeng": {"sommerjobb": 5, "senior": -6},
                "versjon": "versjonen fra GET /preferanser",
            }
        },
    )

    steder: list[Ord]
    utelukk_ord: list[Ord]
    min_poeng: Poeng | None
    poeng: Annotated[dict[Ord, Poeng], AfterValidator(_sjekk_like)]
    versjon: str


def _api_id(kilde: str, id_: str) -> str:
    """Kilden er med i id-en, så to kilder ikke kan kollidere."""
    return f"{kilde}-{id_}"


def _til_svar(rangert: RangertJobb) -> JobbSvar:
    jobb = rangert.jobb
    return JobbSvar(
        id=_api_id(jobb.kilde, jobb.id),
        kilde=jobb.kilde,
        tittel=jobb.tittel,
        arbeidsgiver=jobb.arbeidsgiver,
        sted=jobb.sted,
        url=jobb.url,
        frist=jobb.frist,
        type=jobb.type,
        fagomrade=jobb.fagomrade,
        poeng=rangert.poeng,
        treff=rangert.treff,
    )


def _til_preferansesvar(preferanser: dict, versjon: str) -> PreferanserSvar:
    return PreferanserSvar(**(preferanser | {"versjon": versjon}))


def _til_soknadsvar(soknad: Soknad) -> SoknadSvar:
    return SoknadSvar(
        id=_api_id(soknad.kilde, soknad.jobb_id),
        kilde=soknad.kilde,
        tittel=soknad.tittel,
        arbeidsgiver=soknad.arbeidsgiver,
        url=soknad.url,
        frist=soknad.frist,
        status=soknad.status,
        notat=soknad.notat,
        versjon=soknad.versjon,
    )


def hent_jobber() -> list[JobbSvar]:
    """Egen funksjon, så testene kan bytte den ut og slippe nettet."""
    return [_til_svar(r) for r in finn_jobber(les_preferanser())]


def hent_database() -> Path:
    """Egen funksjon, så testene kan bruke en midlertidig database."""
    return DATABASE


Jobber = Annotated[list[JobbSvar], Depends(hent_jobber)]
Database = Annotated[Path, Depends(hent_database)]


def finn_soknad(soknad_id: str, database: Database) -> Soknad:
    """Søknaden med denne id-en, eller 404."""
    # Kilder kan ha bindestrek i navnet ("finn-demo"), så vi sammenligner hele id-en
    # i stedet for å dele den opp
    for soknad in soknader.hent_alle(database):
        if _api_id(soknad.kilde, soknad.jobb_id) == soknad_id:
            return soknad
    raise HTTPException(status_code=404, detail="Fant ikke søknaden")


FunnetSoknad = Annotated[Soknad, Depends(finn_soknad)]


# Vanlig def, ikke async: hentingen blokkerer, og FastAPI kjører den da i en egen tråd
@app.get("/jobber")
def liste_jobber(jobber: Jobber) -> list[JobbSvar]:
    """Alle jobbene som passer preferansene, de beste først."""
    return jobber


@app.get("/jobber/{jobb_id}", responses={404: {"description": "Jobben finnes ikke"}})
def hent_jobb(jobb_id: str, jobber: Jobber) -> JobbSvar:
    """Én jobb, for eksempel /jobber/nav-123."""
    for jobb in jobber:
        if jobb.id == jobb_id:
            return jobb
    raise HTTPException(status_code=404, detail="Fant ikke jobben")


@app.get("/kilder")
def liste_kilder() -> list[KildeSvar]:
    """Status for kildene i preferansene. Viser om /jobber mangler annonser fra noen av dem."""
    return [
        KildeSvar(
            navn=kilde.navn,
            status=kilde.status,
            antall=kilde.antall,
            neste_forsok_om=math.ceil(kilde.neste_forsok_om),
        )
        for kilde in kildestatus(les_preferanser())
    ]


@app.get("/soknader")
def liste_soknader(database: Database) -> list[SoknadSvar]:
    """Alle søknadene, med nærmeste frist først. De uten frist kommer sist."""
    return [_til_soknadsvar(s) for s in soknader.hent_alle(database)]


@app.post(
    "/soknader",
    status_code=201,
    responses={
        404: {"description": "Jobben finnes ikke"},
        409: {"description": "Jobben er lagret fra før, eller ligner på en som er det"},
    },
)
def lagre_soknad(ny: NySoknad, jobber: Jobber, database: Database) -> SoknadSvar:
    """Lagrer en jobb fra /jobber med status «lagret».

    Ligner den på en søknad fra en annen kilde, blir svaret 409 med id-en til søknaden i
    `detail.ligner_pa`. Send `likevel` for å lagre begge.
    """
    svar = hent_jobb(ny.id, jobber)
    jobb = Jobb(
        kilde=svar.kilde,
        id=svar.id.removeprefix(_api_id(svar.kilde, "")),
        tittel=svar.tittel,
        arbeidsgiver=svar.arbeidsgiver,
        sted=svar.sted,
        url=svar.url,
        frist=svar.frist,
    )
    finnes = soknader.hent(jobb.kilde, jobb.id, database) is not None
    if not finnes and not ny.likevel and (lik := soknader.finn_lignende(jobb, database)):
        detaljer = {
            "melding": "Jobben ligner på en du har lagret",
            "ligner_pa": _api_id(lik.kilde, lik.jobb_id),
        }
        raise HTTPException(status_code=409, detail=detaljer)
    if not soknader.lagre(jobb, database):
        raise HTTPException(status_code=409, detail="Jobben er lagret fra før")
    return _til_soknadsvar(finn_soknad(ny.id, database))


@app.patch(
    "/soknader/{soknad_id}",
    responses={
        404: {"description": "Søknaden finnes ikke"},
        409: {"description": "Søknaden er endret siden den ble hentet"},
    },
)
def endre_soknad(endring: SoknadEndring, soknad: FunnetSoknad, database: Database) -> SoknadSvar:
    """Endrer status, notat eller frist. Felter som ikke sendes, beholdes."""
    felter = endring.model_dump(exclude_unset=True)
    if "frist" in felter and felter["frist"] is None:
        felter["frist"] = ""  # soknader.endre() bruker tom tekst for å fjerne fristen
    try:
        lagret = soknader.endre(soknad.kilde, soknad.jobb_id, **felter, sti=database)
    except EndretImens as feil:
        raise HTTPException(
            status_code=409, detail="Søknaden er endret siden den ble hentet"
        ) from feil
    if lagret is None:  # slettet etter at finn_soknad() fant den
        raise HTTPException(status_code=404, detail="Fant ikke søknaden")
    # Ikke hentet på nytt: Da kunne svaret hatt versjonen til en fane som lagret rett etter
    return _til_soknadsvar(lagret)


@app.delete(
    "/soknader/{soknad_id}",
    status_code=204,
    responses={404: {"description": "Søknaden finnes ikke"}},
)
def slett_soknad(soknad: FunnetSoknad, database: Database) -> None:
    """Sletter søknaden og notatet for godt."""
    soknader.slett(soknad.kilde, soknad.jobb_id, database)


@app.get("/preferanser")
def hent_preferanser() -> PreferanserSvar:
    """Steder, ord og poeng som bestemmer hvilke jobber du ser."""
    return _til_preferansesvar(*les_med_versjon())


@app.put(
    "/preferanser",
    responses={409: {"description": "Preferansene er endret siden de ble hentet"}},
)
def endre_preferanser(nye: NyePreferanser) -> PreferanserSvar:
    """Lagrer i preferanser.toml. Neste kall til /jobber bruker de nye verdiene."""
    try:
        lagret = lagre_preferanser(nye.model_dump(exclude={"versjon"}), versjon=nye.versjon)
    except EndretImens as feil:
        raise HTTPException(
            status_code=409, detail="Preferansene er endret siden de ble hentet"
        ) from feil
    # Ikke hentet på nytt: Da kunne svaret hatt versjonen til en annen fane som lagret rett etter
    return _til_preferansesvar(*lagret)


# Må stå sist: "/" fanger opp alt som ikke traff en rute over.
# Siden og API-et har samme adresse, så vi trenger ikke CORS
app.mount("/", StaticFiles(directory=FRONTEND, html=True))
