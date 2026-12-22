# jobbsok

Et lite verktøy som henter studentjobber fra flere norske jobbsider, filtrerer dem etter egne preferanser og gjør dem tilgjengelige via et enkelt REST-API.

> 🚧 Under arbeid (desember 2026).

## Hvorfor
Som informatikkstudent i Trondheim brukte jeg mye tid på å sjekke Finn, NAV og linjeforeningenes jobbsider hver dag. Dette prosjektet samler annonsene på ett sted og sorterer bort det som ikke passer.

## Funksjoner (planlagt)
- [x] Henter annonser fra NAV og TIHLDE (én modul per kilde)
- [x] Demodata for FINN
- [ ] Fjerner duplikater på tvers av kilder
- [ ] Filtrerer etter preferanser (sted, omfang, nøkkelord) fra en konfigurasjonsfil
- [ ] REST-API: `GET /jobber`, `GET /jobber/{id}`
- [ ] Tester for filtrering og parsing

## Datakilder
| Kilde | Data | Grunnlag |
|---|---|---|
| NAV | Ekte | [Offentlig stillingsfeed](https://navikt.github.io/pam-stilling-feed/) med egne [vilkår](https://arbeidsplassen.nav.no/vilkar-api) |
| TIHLDE | Ekte | [Åpent API](https://github.com/TIHLDE/Photon/blob/main/apps/api/src/routes/job/list.ts) uten nøkkel. Jeg har ingen egen avtale, så det hentes høyst én gang i timen mens API-et kjører, og bare til lokal bruk |
| FINN | **Demo** (av som standard) | [Brukervilkårene](https://www.finn.no/vilkar/brukervilkar-finn) forbyr automatisk henting uten skriftlig samtykke. Kilden `finn-demo` er fire oppdiktede annonser |

Velg kilder med `kilder` i `preferanser.toml`. Med `kilder = ["finn-demo"]` kan du prøve hele flyten uten nett: fire annonser blir til én, fordi resten er et duplikat, på feil sted eller får for få poeng.

Testene bruker bare fiktive annonser.

## Arkitektur
Se [docs/arkitektur.md](docs/arkitektur.md).

```
kilder (nav, tihlde, finn-demo) → normalisering → duplikatfjerning → filter → API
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
