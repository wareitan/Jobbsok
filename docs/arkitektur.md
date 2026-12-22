# Arkitektur

## Flyt
1. **Kilder** (`src/jobbsok/kilder/`): hver kilde har en `hent()`-funksjon som returnerer en liste med `Jobb`. `kilder` i `preferanser.toml` bestemmer hvilke som brukes.
2. **Modell** (`modell.py`): felles dataklasse `Jobb`, så resten av koden ikke bryr seg om hvor annonsen kom fra.
3. **Filter** (`filter.py`): beholder jobbene som passer preferansene.
4. **Duplikater** (`duplikater.py`): lik arbeidsgiver, tittel og sted = samme jobb.
5. **Rangering** (`rangering.py`): gir poeng for ord i tittelen og forklarer poengsummen.
6. **Tjeneste** (`tjeneste.py`): kjører hele flyten. Brukes av både kommandolinjen og API-et.
7. **API** (`api.py`): FastAPI-app som serverer de rangerte jobbene og nettsiden.
8. **Nettside** (`frontend/`): henter `GET /jobber` én gang. Søk, sortering og kildevalg skjer i nettleseren.

## Valg og avveininger
| Valg | Hvorfor | Ulempe |
|---|---|---|
| Én modul per kilde | Kildene har ulike formater og regler. En ny kilde krever bare en modul med `hent()` og en linje i `KILDER` | Litt lik kode i `nav.py` og `tihlde.py` |
| En kilde som feiler, stopper ikke resten | Noen jobber er bedre enn ingen | Listen kan være ufullstendig. Det vises bare i loggen |
| Duplikat krever lik arbeidsgiver, tittel og sted | Bedre med et duplikat for mye enn å miste en ekte jobb | Små skrivefeil gir duplikater. «Oslo, Trondheim» sammenlignes som «Oslo», fordi bare første sted brukes |
| Filteret kjører før duplikatfjerningen | Ellers kan «Oslo» fortrenge «Oslo, Trondheim» og så bli filtrert bort, slik at jobben forsvinner | Rekkefølgen er viktig, og en test passer på den |
| Første forekomst beholdes | Enkelt og forutsigbart. Rekkefølgen i `kilder` avgjør hvem som vinner | Annonsen med mest informasjon er ikke alltid den som beholdes |
| Poeng ut fra ord i tittelen | Lett å forklare: hver jobb viser hvilke ord som ga poeng | En god jobb med en uvanlig tittel får få poeng |
| Mellomlager i minnet | Ingen database å sette opp | Tømmes når programmet stopper, så kommandolinjen henter alltid på nytt |
| Preferanser i TOML | Lett å lese og skrive, tillater kommentarer og støttes av Python uten ekstra pakker | Må redigeres for hånd |
| Nettside uten rammeverk | Én liste trenger ikke React eller et byggesteg. Filene serveres som de er | Mer kode for hånd hvis siden vokser. JavaScript-koden har ingen automatiske tester |
| Nettsiden serveres av API-et | Samme adresse, så CORS trengs ikke, og alt startes med én kommando | Nettside og API må kjøre sammen |
| Annonsetekst settes inn med `textContent` | Annonsene er skrevet av andre, og HTML i en tittel skal ikke kunne kjøre kode | Formatering i titler vises som vanlig tekst |
| Demodata for FINN | Vilkårene tillater ikke automatisk henting | Ingen ekte FINN-jobber |
