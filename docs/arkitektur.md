# Arkitektur

## Flyt
1. **Kilder** (`src/jobbsok/kilder/`): hver kilde har en `hent()`-funksjon som returnerer en liste med `Jobb`.
2. **Modell** (`modell.py`): felles dataklasse `Jobb`, så resten av koden ikke bryr seg om hvor annonsen kom fra.
3. **Duplikater** (`duplikater.py`): samme arbeidsgiver + lik tittel = samme jobb.
4. **Filter** (`filter.py`): leser `preferanser.toml` og beholder jobbene som passer.
5. **API** (`api.py`): FastAPI-app som serverer de filtrerte jobbene.

## Valg og avveininger
<!-- F.eks.: hvorfor én modul per kilde, hvorfor TOML, hvordan du håndterer at en kilde er nede. -->
