# jobbsok

Et lite verktøy som henter studentjobber fra flere norske jobbsider, filtrerer dem etter egne preferanser og gjør dem tilgjengelige via et enkelt REST-API.

> 🚧 Under arbeid (desember 2026).

## Hvorfor
Som informatikkstudent i Trondheim brukte jeg mye tid på å sjekke Finn, NAV og linjeforeningenes jobbsider hver dag. Dette prosjektet samler annonsene på ett sted og sorterer bort det som ikke passer.

## Funksjoner (planlagt)
- [ ] Henter annonser fra Finn, NAV og TIHLDE (én modul per kilde)
- [ ] Fjerner duplikater på tvers av kilder
- [ ] Filtrerer etter preferanser (sted, omfang, nøkkelord) fra en konfigurasjonsfil
- [ ] REST-API: `GET /jobber`, `GET /jobber/{id}`
- [ ] Tester for filtrering og parsing

## Arkitektur
Se [docs/arkitektur.md](docs/arkitektur.md).

```
kilder (finn, nav, tihlde) → normalisering → duplikatfjerning → filter → API
```

## Kom i gang
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
cp eksempel-preferanser.toml preferanser.toml
python -m jobbsok
```

Kjør testene:
```bash
pytest
```

## Teknologi
Python 3.12, httpx, BeautifulSoup, FastAPI, pytest.

## Bruk av AI
<!-- Skriv ærlig her: hva du gjorde selv, og hva du brukte AI til (f.eks. idé, skjelett, feilsøking). -->

## Hva jeg lærte
<!-- Fyll inn underveis: vanskelige valg, ting som overrasket deg. -->
