# jobbsok

Et lite verktøy som henter studentjobber fra flere norske jobbsider, filtrerer dem etter egne preferanser og viser dem på en nettside.

![Jobber: tre rangerte annonser, der to er merket med «Ny i ditt søk»](docs/skjermbilde.jpg)

*Alle skjermbildene viser oppdiktede annonser. Du kan [prøve demoen](#prøv-demoen) selv, uten nett.*

<details>
<summary>Se «Mine søknader» og «Preferanser»</summary>

![Mine søknader: status, frist og notat for hver jobb](docs/soknader.jpg)

![Preferanser: skjemaet til venstre, og listen det gir til høyre](docs/preferanser.jpg)

</details>

> 🚧 Under arbeid (desember 2026).

## Hvorfor
Som informatikkstudent i Trondheim brukte jeg mye tid på å sjekke Finn, NAV og linjeforeningenes jobbsider hver dag. Dette prosjektet samler annonsene på ett sted og sorterer bort det som ikke passer.

## Funksjoner
- Henter annonser fra NAV, TIHLDE og Jobbnorge, med én modul per kilde
- Demokilde for FINN med oppdiktede annonser
- Slår sammen duplikater på tvers av kilder, og beholder fristen hvis bare én av dem har den
- Viser frist, fagområde og om jobben er sommerjobb, deltid eller heltid, når kilden oppgir det
- Filtrerer på sted og ord i tittelen
- Rangerer jobbene og forklarer poengsummen. Et ord med 0 poeng er et unntak: `veileder = 0` gjør at `leder` ikke trekker ned for «Veileder»
- Mellomlagrer annonsene, så ikke hvert API-kall går på nettet
- Sier fra på nettsiden når en kilde ikke svarer eller listen er ufullstendig
- Nettside med søk, sortering og valg av kilde og type. Virker på mobil og i mørkt tema
- Merker jobber du ikke har sett før, med «Ny i ditt søk»
- Kommandolinje og REST-API
- «Mine søknader»: lagre jobber og følg dem med status, frist og notat, også etter at annonsen er borte. Nærmeste frist står øverst, og en gammel fane kan ikke overskrive et nyere notat
- Sier fra før du lagrer samme jobb på nytt fra en annen kilde
- «Preferanser»: endre steder, ord og poeng i nettleseren, og se med en gang hvordan listen blir. To åpne faner kan ikke overskrive hverandre

## Datakilder
| Kilde | Data | Grunnlag |
|---|---|---|
| NAV | Ekte | [Offentlig stillingsfeed](https://navikt.github.io/pam-stilling-feed/) med egne [vilkår](https://arbeidsplassen.nav.no/vilkar-api). Bare annonser som er lagt ut eller endret de siste 14 dagene, kommer med |
| TIHLDE | Ekte | [Åpent API](https://github.com/TIHLDE/Photon/blob/main/apps/api/src/routes/job/list.ts) uten nøkkel. Jeg har ingen egen avtale, så det hentes høyst én gang i timen mens API-et kjører, også etter en feil, og bare til lokal bruk |
| Jobbnorge | Ekte | [Åpent API](https://publicapi.jobbnorge.no/swagger/index.html) uten nøkkel, kalt «Jobbnorge Public API». Jeg har ikke funnet egne vilkår for det, så det hentes like sjelden som TIHLDE, og bare til lokal bruk |
| FINN | **Demo** (av som standard) | [Brukervilkårene](https://www.finn.no/vilkar/brukervilkar-finn) forbyr automatisk henting uten skriftlig samtykke. Kilden `finn-demo` er fire oppdiktede annonser |

Velg kilder med `kilder` i `preferanser.toml`.

Testene bruker bare fiktive annonser.

## Arkitektur
Se [docs/arkitektur.md](docs/arkitektur.md).

```
kilder (nav, tihlde, jobbnorge, finn-demo) → filter → duplikatfjerning → rangering → kommandolinje og API → nettside
```

## Kom i gang
Du trenger Python 3.12 eller nyere.
```bash
git clone https://github.com/wareitan/jobbsok.git
cd jobbsok
python -m venv .venv
.venv\Scripts\activate        # Mac og Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### Prøv demoen
Demoen har fire oppdiktede annonser og trenger ikke nett. Den kjører i sin egen mappe, så den rører ikke dine egne søknader og preferanser.
```bash
cd demo
uvicorn jobbsok.api:app --port 8001
```

1. Åpne http://127.0.0.1:8001. Fire annonser er blitt til én: Resten er et duplikat, på feil sted eller får for få poeng.
2. Gå til **Preferanser** og fjern stedet «Trondheim». Nå passer to jobber.
3. Tøm feltet «Laveste poengsum». Nå passer alle tre, og «Senior utvikler» står nederst med −2 poeng.
4. Gå tilbake til **Jobber**. De to du ikke har sett før, er merket med «Ny i ditt søk».
5. Trykk **Lagre** på en jobb, og gå til **Mine søknader**. Der kan du endre status, frist og notat.

Stopp med Ctrl+C, og gå tilbake med `cd ..`. Vil du begynne på nytt, sletter du `demo/preferanser.toml` og mappen `demo/data`, og åpner siden i et nytt privat vindu. Ellers husker nettleseren hvilke jobber du har sett.

### Med ekte annonser
```bash
cp eksempel-preferanser.toml preferanser.toml
python -m jobbsok
```

Det viser jobbene i terminalen. Start nettsiden og API-et slik:
```bash
uvicorn jobbsok.api:app
```

Åpne http://127.0.0.1:8000.

- `/`: jobbene
- `/soknader.html`: søknadene dine
- `/preferanser.html`: steder, ord og poeng
- `GET /jobber`: alle jobbene som passer, de beste først
- `GET /jobber/{id}`: én jobb, for eksempel `/jobber/nav-123`
- `GET /kilder`: om hver kilde svarte, hvor mange annonser den hadde, og når den kan hentes på nytt
- `GET /soknader`: alle søknadene, tidligste frist først
- `POST /soknader`: lagre en jobb, for eksempel `{"id": "nav-123"}`. Ligner den på en du har lagret, blir svaret 409. Send også `"likevel": true` for å lagre begge
- `PATCH /soknader/{id}`: endre status, notat eller frist. Versjonen fra `GET /soknader` må med. Er søknaden endret siden, blir svaret 409
- `DELETE /soknader/{id}`: slett en søknad
- `GET /preferanser`: steder, ord og poeng, og versjonen av filen
- `PUT /preferanser`: erstatt dem. Alle feltene må sendes, også versjonen. Er filen endret siden, blir svaret 409
- `/docs`: interaktiv dokumentasjon

Søknadene ligger i `data/soknader.db` og preferansene i `preferanser.toml`, begge på din egen maskin. Hvilke jobber du har sett, huskes i nettleseren. API-et har ingen innlogging, så det skal bare kjøre lokalt.

### Sikkerhetskopi
De to filene er ikke med i Git, og finnes bare hos deg. Stopp API-et med Ctrl+C først, så databasen ikke endres mens den kopieres. Kjør så dette i prosjektmappen:
```bash
mkdir ../jobbsok-kopi
cp data/soknader.db ../jobbsok-kopi/
cp preferanser.toml ../jobbsok-kopi/
```

Neste gang trengs ikke `mkdir`, og de nye kopiene erstatter de gamle. Legg gjerne mappen på en annen disk, så du har den hvis maskinen ryker. Notatene dine ligger i databasen, så ikke del den.

For å hente kopien tilbake, stopper du API-et og kopierer filene motsatt vei:
```bash
cp ../jobbsok-kopi/soknader.db data/
cp ../jobbsok-kopi/preferanser.toml .
```

### Tester
Kjør testene:
```bash
pytest
```

Nettlesertestene kjøres for seg, og bruker Chrome på maskinen:
```bash
pip install -r requirements-nettleser.txt
pytest nettlesertester
```

De taster i siden som en bruker, med oppdiktede jobber og midlertidige filer. Ingenting hentes fra nettet.

## Teknologi
Python 3.12, httpx, FastAPI, SQLite, tomlkit, pytest, Playwright, Ruff og GitHub Actions. Nettsiden er vanlig HTML, CSS og JavaScript. Skrifttypen er [DM Sans](src/jobbsok/frontend/dm-sans-lisens.txt).

## Bruk av AI
Jeg har brukt dette prosjektet til å lære hvordan man styrer et AI-verktøy gjennom et helt utviklingsløp, fra idé til testet kode på GitHub. Claude Code skrev koden, mens jeg hadde rollen som produkteier:

- **Mål og prioritering:** Jeg valgte et problem jeg selv har, og bestemte hva som skulle bygges og i hvilken rekkefølge.
- **Vurdering av løsninger:** Jeg tok stilling til planene før de ble bygget, og ba om forbedringer der det trengtes.
- **Kvalitet:** Endringene er delt i små commits, og tester og kodesjekk kjører automatisk ved hver push.

## Hva jeg lærte
- **Sjekk vilkårene før du henter data.** FINN forbyr automatisk henting uten samtykke, så den kilden er demodata. TIHLDE har et åpent API, men et åpent API er ikke det samme som en avtale. Derfor hentes det sjelden og bare til lokal bruk.
- **Ekte data er rotete.** Stedsfilteret krevde først nøyaktig «Trondheim», og mistet en studentjobb på «Gløshaugen, Dragvoll». Testene var grønne, og feilen ble først synlig med ekte annonser.
- **Les hvordan et API virker.** NAV leverer en logg over endringer, ikke en liste over ledige jobber. Samme annonse kan komme flere ganger, og de eldste kommer først. Stopper man for tidlig, mangler de nyeste.
- **Et felles format gjør det lett å utvide.** Alle kildene returnerer `Jobb`-objekter, så TIHLDE og Jobbnorge kunne legges til uten å endre duplikatfjerningen, rangeringen eller API-et.
- **Én kilde skal ikke stoppe resten.** Er NAV nede, vises fortsatt jobbene fra de andre kildene, og nettsiden sier at NAV mangler. Først ga en feil bare en tom liste. Da så det ut som om det ikke fantes jobber, og kilden ble kalt på nytt hver gang.
- **Noen feil finnes bare i nettleseren.** Et datofelt er innom andre gyldige datoer mens du taster. Tok man en pause etter dag og måned, ble feil frist lagret, selv om alle testene av API-et var grønne. Nå taster egne nettlesertester datoen slik en bruker gjør.
