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
| Valg | Hvorfor | Ulempe |
|---|---|---|
| Én modul per kilde | Kildene har ulike formater og regler. En ny kilde krever bare en modul med `hent()` og en linje i `KILDER` | Litt lik kode i `nav.py` og `tihlde.py` |
| En kilde som feiler, stopper ikke resten | Noen jobber er bedre enn ingen | Listen kan være ufullstendig. Det vises bare i loggen |
| Duplikat krever lik arbeidsgiver, tittel og sted | Bedre med et duplikat for mye enn å miste en ekte jobb | Små skrivefeil gir duplikater. «Oslo, Trondheim» sammenlignes som «Oslo», fordi bare første sted brukes |
| Første forekomst beholdes | Enkelt og forutsigbart. Rekkefølgen i `kilder` avgjør hvem som vinner | Annonsen med mest informasjon er ikke alltid den som beholdes |
| Poeng ut fra ord i tittelen | Lett å forklare: hver jobb viser hvilke ord som ga poeng | En god jobb med en uvanlig tittel får få poeng |
| Mellomlager i minnet | Ingen database å sette opp | Tømmes når programmet stopper, så kommandolinjen henter alltid på nytt |
| Preferanser i TOML | Lett å lese og skrive, tillater kommentarer og støttes av Python uten ekstra pakker | Må redigeres for hånd |
| Demodata for FINN | Vilkårene tillater ikke automatisk henting | Ingen ekte FINN-jobber |
