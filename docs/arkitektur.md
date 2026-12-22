# Arkitektur

## Flyt
1. **Kilder** (`src/jobbsok/kilder/`): hver kilde har en `hent()`-funksjon som returnerer en liste med `Jobb`. `kilder` i `preferanser.toml` bestemmer hvilke som brukes.
2. **Modell** (`modell.py`): felles dataklasse `Jobb`, så resten av koden ikke bryr seg om hvor annonsen kom fra.
3. **Duplikater** (`duplikater.py`): samme arbeidsgiver + lik tittel = samme jobb.
4. **Filter** (`filter.py`): leser `preferanser.toml` og beholder jobbene som passer.
5. **Rangering** (`rangering.py`): gir poeng for ord i tittelen og forklarer poengsummen.
6. **Tjeneste** (`tjeneste.py`): kjører hele flyten. Brukes av både kommandolinjen og API-et.
7. **API** (`api.py`): FastAPI-app som serverer de rangerte jobbene.

## Valg og avveininger
<!-- F.eks.: hvorfor én modul per kilde, hvorfor TOML, hvordan du håndterer at en kilde er nede. -->
