"""REST-API og nettside. Start med: uvicorn jobbsok.api:app --reload"""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, ConfigDict

from jobbsok import soknader
from jobbsok.konfig import les_preferanser
from jobbsok.modell import Jobb
from jobbsok.rangering import RangertJobb
from jobbsok.soknader import DATABASE, Soknad, Status, sjekk_frist
from jobbsok.tjeneste import finn_jobber

FRONTEND = Path(__file__).parent / "frontend"

app = FastAPI(title="jobbsok", description="Studentjobber, rangert etter dine preferanser.")

# Samme regel som i databasen. ValueError blir til 422
Frist = Annotated[str, AfterValidator(sjekk_frist)]


class JobbSvar(BaseModel):
    """Slik ser en jobb ut i API-et."""

    id: str
    kilde: str
    tittel: str
    arbeidsgiver: str
    sted: str
    url: str
    frist: str | None
    poeng: int
    treff: dict[str, int]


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


class NySoknad(BaseModel):
    """Bare id-en sendes inn. Resten henter API-et fra jobben selv."""

    # forbid: et feilstavet felt gir 422 i stedet for å bli oversett
    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": {"id": "nav-123"}})

    id: str


class SoknadEndring(BaseModel):
    """Felter som ikke sendes, endres ikke. `"frist": null` fjerner fristen."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {"status": "søkt", "notat": "Sendt mandag", "frist": "2027-01-15"}
        },
    )

    # None er bare en plassholder for «ikke sendt». Sendes null som status eller notat, blir det 422
    status: Status = None
    notat: str = None
    frist: Frist | None = None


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
        poeng=rangert.poeng,
        treff=rangert.treff,
    )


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


@app.get("/soknader")
def liste_soknader(database: Database) -> list[SoknadSvar]:
    """Alle søknadene, med nærmeste frist først. De uten frist kommer sist."""
    return [_til_soknadsvar(s) for s in soknader.hent_alle(database)]


@app.post(
    "/soknader",
    status_code=201,
    responses={
        404: {"description": "Jobben finnes ikke"},
        409: {"description": "Jobben er lagret fra før"},
    },
)
def lagre_soknad(ny: NySoknad, jobber: Jobber, database: Database) -> SoknadSvar:
    """Lagrer en jobb fra /jobber med status «lagret»."""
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
    if not soknader.lagre(jobb, database):
        raise HTTPException(status_code=409, detail="Jobben er lagret fra før")
    return _til_soknadsvar(finn_soknad(ny.id, database))


@app.patch("/soknader/{soknad_id}", responses={404: {"description": "Søknaden finnes ikke"}})
def endre_soknad(
    soknad_id: str, endring: SoknadEndring, soknad: FunnetSoknad, database: Database
) -> SoknadSvar:
    """Endrer status, notat eller frist. Felter som ikke sendes, beholdes."""
    felter = endring.model_dump(exclude_unset=True)
    if "frist" in felter and felter["frist"] is None:
        felter["frist"] = ""  # soknader.endre() bruker tom tekst for å fjerne fristen
    soknader.endre(soknad.kilde, soknad.jobb_id, **felter, sti=database)
    # Hentes på nytt, så svaret viser det som faktisk ble lagret
    return _til_soknadsvar(finn_soknad(soknad_id, database))


@app.delete(
    "/soknader/{soknad_id}",
    status_code=204,
    responses={404: {"description": "Søknaden finnes ikke"}},
)
def slett_soknad(soknad: FunnetSoknad, database: Database) -> None:
    """Sletter søknaden og notatet for godt."""
    soknader.slett(soknad.kilde, soknad.jobb_id, database)


# Må stå sist: "/" fanger opp alt som ikke traff en rute over.
# Siden og API-et har samme adresse, så vi trenger ikke CORS
app.mount("/", StaticFiles(directory=FRONTEND, html=True))
