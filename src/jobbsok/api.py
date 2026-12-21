"""REST-API. Start med: uvicorn jobbsok.api:app --reload"""

from fastapi import FastAPI

app = FastAPI(title="jobbsok")


@app.get("/jobber")
def liste_jobber():
    # TODO: returner filtrerte jobber
    return []
