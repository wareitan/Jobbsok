"""REST-API og nettside. Start med: uvicorn jobbsok.api:app --reload"""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from jobbsok.konfig import les_preferanser
from jobbsok.rangering import RangertJobb
from jobbsok.tjeneste import finn_jobber

FRONTEND = Path(__file__).parent / "frontend"

app = FastAPI(title="jobbsok", description="Studentjobber, rangert etter dine preferanser.")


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


def _til_svar(rangert: RangertJobb) -> JobbSvar:
    jobb = rangert.jobb
    return JobbSvar(
        # Kilden er med i id-en, så to kilder ikke kan kollidere
        id=f"{jobb.kilde}-{jobb.id}",
        kilde=jobb.kilde,
        tittel=jobb.tittel,
        arbeidsgiver=jobb.arbeidsgiver,
        sted=jobb.sted,
        url=jobb.url,
        frist=jobb.frist,
        poeng=rangert.poeng,
        treff=rangert.treff,
    )


def hent_jobber() -> list[JobbSvar]:
    """Egen funksjon, så testene kan bytte den ut og slippe nettet."""
    return [_til_svar(r) for r in finn_jobber(les_preferanser())]


Jobber = Annotated[list[JobbSvar], Depends(hent_jobber)]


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


# Må stå sist: "/" fanger opp alt som ikke traff en rute over.
# Siden og API-et har samme adresse, så vi trenger ikke CORS
app.mount("/", StaticFiles(directory=FRONTEND, html=True))
