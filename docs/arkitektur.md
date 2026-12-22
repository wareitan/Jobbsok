# Arkitektur

## Flyt
1. **Kilder** (`src/jobbsok/kilder/`): hver kilde har en `hent()`-funksjon som returnerer en liste med `Jobb`. En tom liste betyr at kilden ikke har annonser. Er den nede, kastes en feil. `kilder` i `preferanser.toml` bestemmer hvilke som brukes.
2. **Modell** (`modell.py`): felles dataklasse `Jobb`, så resten av koden ikke bryr seg om hvor annonsen kom fra.
3. **Filter** (`filter.py`): beholder jobbene som passer preferansene. `ordtreff.py` avgjør om et ord finnes i tittelen, både her og i rangeringen.
4. **Duplikater** (`duplikater.py`): lik arbeidsgiver, tittel og sted = samme jobb. Mangler den første frist eller type, hentes de fra duplikatet.
5. **Rangering** (`rangering.py`): gir poeng for ord i tittelen og forklarer poengsummen. Ord med 0 poeng er unntak.
6. **Tjeneste** (`tjeneste.py`): kjører hele flyten. Til slutt hentes detaljer for de 30 øverste jobbene, fra kilder som har `hent_detaljer()`. Det er NAV, som bare oppgir frist, type og fagområde der. `stillingstype.py` gjør kildenes egne ord om til sommerjobb, deltid eller heltid. Brukes av både kommandolinjen og API-et.
7. **API** (`api.py`): FastAPI-app som serverer de rangerte jobbene og nettsiden.
8. **Nettside** (`frontend/`): tre sider som deler `felles.js` og `stil.css`.
   - **Jobber** (`index.html`, `app.js`): henter `GET /jobber` og `GET /kilder` én gang. Søk, sortering og valg av kilde og type skjer i nettleseren. Nye jobber merkes med «Ny i ditt søk».
   - **Mine søknader** (`soknader.html`, `soknader.js`): viser lagrede søknader og sender endringer til API-et. Notatet sendes mens du skriver, og fristen når du går ut av feltet. Søknadene hentes på nytt når fanen blir aktiv.
   - **Preferanser** (`preferanser.html`, `preferanser.js`): skjema for steder, ord og poeng. Etter hver lagring hentes `GET /jobber` og `GET /kilder` på nytt, så listen ved siden av viser virkningen. Skjemaet hentes på nytt når fanen blir aktiv.

Ved siden av flyten ligger **søknader** (`soknader.py`): lagrer, henter, endrer og sletter søknader i `data/soknader.db`. API-et bruker den i endepunktene under `/soknader`, og «Mine søknader» bruker endepunktene.

**Preferansene** leses fra `preferanser.toml` ved hvert kall (`konfig.py`), så en endring virker uten omstart. Annonsene hentes ikke på nytt, fordi mellomlageret holder dem slik kildene leverte dem, før filtrering og rangering.

**Nytt i søket:** En jobb er sett når minst halve tittelen har vært på skjermen på Jobber. Jobber lenger ned på siden, bak «Vis flere» eller i forhåndsvisningen i Preferanser teller ikke. Merket står ut besøket og er borte neste gang. Første gang en kilde svarer, er alt den har utgangspunktet, og ingenting merkes.

**To faner:** `GET /preferanser` gir en versjon, som er en sjekksum av hele filen. `PUT /preferanser` må sende den tilbake. Er filen endret i mellomtiden, blir svaret 409, og ingenting skrives. Siden slutter da å lagre og sier fra, og det du har skrevet, blir stående til du selv velger å forkaste det. «Mine søknader» virker likt, men med én versjon per søknad: en sjekksum av status, notat og frist.

## Valg og avveininger
| Valg | Hvorfor | Ulempe |
|---|---|---|
| Én modul per kilde | Kildene har ulike formater og regler. En ny kilde krever bare en modul med `hent()` og en linje i `KILDER` | Litt lik kode i `nav.py`, `tihlde.py` og `jobbnorge.py` |
| En kilde som feiler, stopper ikke resten | Noen jobber er bedre enn ingen | Listen kan være ufullstendig. Nettsiden sier fra, mens kommandolinjen bare logger det |
| Feil mellomlagres også: 2 minutter for NAV, 1 time for TIHLDE og Jobbnorge | En kilde som er nede, kalles ikke på nytt ved hvert kall, og TIHLDE hentes aldri oftere enn vi har lovet | Et kort nettbrudd kan skjule TIHLDE og Jobbnorge i en time. En omstart nullstiller ventetiden |
| NAV hentes for de siste 14 dagene | Med 7 dager forsvant aktive sommerjobber fra listen etter en uke. 14 dager ga 7169 aktive annonser mot 4289, og tok under ett sekund lenger (desember 2026) | Aktive annonser som ikke er endret på 14 dager, mangler fortsatt |
| Jobbnorge hentes for hele landet i ett kall | `hent()` slipper å kjenne preferansene, så et nytt sted virker uten ny henting | Svaret er på rundt 2 MB, og det meste filtreres bort |
| Nye kilder står sist i `kilder` | Den første beholdes ved duplikater, så lagrede søknader kjennes igjen | En jobb som finnes hos både NAV og Jobbnorge, lenker til NAV |
| Gamle annonser vises ikke når en ny henting feiler | De kan være inaktive, og NAV krever at slike fjernes | Jobbene fra kilden er borte til den svarer igjen |
| Eget `GET /kilder` for status | `GET /jobber` er fortsatt en ren liste. Begge bruker samme mellomlager, så kildene hentes bare én gang | Nettsiden gjør ett kall til |
| Duplikat krever lik arbeidsgiver, tittel og sted | Bedre med et duplikat for mye enn å miste en ekte jobb | Små skrivefeil gir duplikater. NAV skriver NTNU på engelsk i engelske annonser og Jobbnorge på norsk, så de vises to ganger. «Oslo, Trondheim» sammenlignes som «Oslo», fordi bare første sted brukes |
| Ulike årstall i tittelen er ulike jobber | «Sommerjobb 2027» og «Sommerjobb 2028» har hver sin frist | «Sommerjobb» slås sammen med «Sommerjobb 2027», men står for seg når begge årstallene finnes, fordi vi ikke vet hvilken den er |
| Jobber uten arbeidsgiver slås ikke sammen | Tittel og sted er ikke nok til å vite at to jobber er like | Kan gi duplikater |
| Filteret kjører før duplikatfjerningen | Ellers kan «Oslo» fortrenge «Oslo, Trondheim» og så bli filtrert bort, slik at jobben forsvinner | Rekkefølgen er viktig, og en test passer på den |
| Første forekomst beholdes, men kan få fristen fra et duplikat | Id-en endres ikke, så en lagret søknad kjennes igjen. NAV oppgir ikke alltid en dato, og uten dette forsvant fristen fra TIHLDE og Jobbnorge | Er kildene uenige om fristen, vinner den som står først i `kilder` |
| Detaljene fra NAV hentes etter rangeringen, for høyst 30 jobber | Hver annonse krever sitt eget kall. Rundt 10 kall tar et halvt sekund, mens alle de 7000 ville tatt nesten seks minutter (desember 2026) | Viser du flere enn 30 jobber, mangler resten frist og type. Detaljene hentes på nytt sammen med feeden, hvert 15. minutt |
| Feil i detaljene huskes til neste henting, og et tidsavbrudd stopper resten | Listen vises uansett, og siden venter ikke på hver annonse når NAV er treg | Etter en kort feil kan frist og type mangle i et kvarter |
| Typen er sommerjobb når kilden sier «Feriejobb», eller tittelen har «sommer» og stillingen ikke er fast | NAV og Jobbnorge kaller sommerjobber både «Sesong», «Engasjement», «Vikariat» og «Ekstrahjelp». Barnehagen «Sommerfryd» har faste stillinger | En sommerjobb som er ført opp som fast, vises som heltid eller deltid |
| Ukjent type vises som «Ukjent type» | En jobb skal ikke forsvinne uten at du ser hvorfor. Den har også sitt eget valg i filteret | Filteret på sommerjobb kan gå glipp av noen |
| Fagområdet vises, men gir ikke poeng | Bare NAV oppgir det, så poeng ville løftet NAV-jobber over like gode jobber fra andre. En sommerjobb for klimastudenter ligger dessuten under «Natur og miljø» | IT-jobber med uvanlige titler får fortsatt få poeng |
| Poeng ut fra ord i tittelen | Lett å forklare: hver jobb viser hvilke ord som ga poeng | En god jobb med en uvanlig tittel får få poeng |
| Ord på tre bokstaver eller færre må stå alene, lengre ord kan være del av et ord | «IT» skal ikke treffe «kvalitet», men «senior» må treffe «seniorrådgiver». I 4187 NAV-annonser (desember 2026) ville «IT» som del av ord skjult 355 jobber. Som helt ord skjuler det 24 | «kok» skjuler ikke lenger «kokk», så da må hele ordet skrives |
| 0 poeng er et unntak | «Veileder» fikk minus for «leder» i 55 av de samme annonsene. Med `veileder = 0` ble alle rettet, og ingen andre fikk nye poeng. Skjemaet og API-et trengte ingen nye felter | At 0 har en egen betydning, må forklares. Hvert unntak må skrives inn |
| Minus i eksempelfilen er −12, mer enn plussordene i en vanlig tittel til sammen | Med −6 kunne «Senior utvikler til IT» få pluss. I 6984 ulike titler fra hele landet (desember 2026) var det ingen studentjobb som hadde både plussord og minusord | Ett minusord er i praksis nok til å skjule jobben |
| Eksempelfilen er prøvd på hele landet, ikke bare Trondheim | Trondheim gikk fra 13 til 9 jobber, og de fire som forsvant, passet ikke. Resten av landet viste at «erfaren» ikke treffer «erfarne», og at mange studentannonser gjelder helsefag | Poengene er laget for en IT-student. Andre må endre dem |
| Et unntak gjelder bare det ene treffet | «Veileder og teamleder» skal fortsatt få minus | Unntaket må inneholde hele ordet det skal stoppe |
| `+` og `#` regnes med i korte ord | C++ og C# gir treff, og «C» treffer ikke i dem. Den vanlige ordgrensen `\b` virker ikke etter tegn | «C++20» gir ikke treff på «C++» |
| Mellomlager i minnet | Ingen database å sette opp | Tømmes når programmet stopper, så kommandolinjen henter alltid på nytt |
| Søknader i SQLite | Notater og status finnes bare hos brukeren og må overleve en omstart. `sqlite3` følger med Python og krever ingen server | Databasen ligger bare på én maskin, og må sikkerhetskopieres for hånd |
| Kilde og jobb-id er nøkkelen til en søknad | Samme annonse kan ikke lagres to ganger, og to kilder kan ha lik id | Ligger jobben på to kilder, kan den lagres én gang fra hver, men først etter et varsel |
| Varsel når en jobb ligner på en som er lagret | Forsvinner annonsen fra NAV mens den ligger hos Jobbnorge, får jobben ny id. Samme regel som i duplikatfjerningen brukes, så den er bare skrevet ett sted | Kildene må skrive tittel og arbeidsgiver likt. Ellers kommer det ikke noe varsel |
| Varselet stopper ikke lagringen, det spør | Treffet er usikkert, så du avgjør selv med «Lagre likevel» | Ett klikk til når to jobber bare ligner |
| Manglende kolonner legges til når databasen åpnes | Gamle søknader og notater blir med uten at du gjør noe | Søknader fra før stedet ble lagret, sammenlignes bare på arbeidsgiver og tittel. En eldre utgave av programmet kan ikke lese databasen etterpå |
| Bare tittel, arbeidsgiver, sted, lenke og frist lagres fra annonsen | Nok til å kjenne igjen jobben når annonsen er borte, eller når den dukker opp hos en annen kilde. Annonsetekst og kontaktpersoner trengs ikke | Resten av annonsen er tapt når den fjernes. Feltene oppdateres ikke hvis annonsen endres |
| `POST /soknader` tar bare imot id-en til jobben | API-et henter tittel, arbeidsgiver og lenke selv, så ingen kan sende inn egne verdier | Bare jobber som ligger i `/jobber` akkurat nå, kan lagres |
| `PATCH` endrer bare feltene som sendes | En ny status sletter ikke notatet | Fristen fjernes med `null`, mens notatet tømmes med tom tekst |
| Ukjente felter gir 422 | En skrivefeil blir oppdaget i stedet for oversett | Nettsiden må sende nøyaktig de feltene API-et kjenner |
| Ingen innlogging | Én bruker på egen maskin trenger det ikke | API-et må bare kjøre lokalt. Alle som når det, kan lese og endre notatene |
| Preferanser i TOML | Lett å lese og skrive, og tillater kommentarer. Nettsiden, kommandolinjen og en teksteditor bruker samme fil, så det finnes bare én fasit | Python kan bare lese TOML, så lagring krever pakken `tomlkit` |
| `tomlkit` endrer bare det som er nytt | Kommentarer og innstillinger som ikke er på siden, blir stående | Kommentaren til et ord forsvinner når ordet slettes |
| `PUT /preferanser` erstatter alt | Skjemaet sendes samlet, og samme kall to ganger gir samme resultat | Er noe halvferdig, venter hele lagringen |
| Versjon i stedet for å låse filen (optimistisk låsing) | Konflikter er sjeldne med én bruker, og en glemt fane kan ikke sperre for de andre | Du må skrive endringen på nytt etter en konflikt. Ingenting slås sammen automatisk |
| Versjonen er laget av innholdet i filen | Endringer i en teksteditor oppdages også, og ingenting ekstra må lagres | En ny kommentar i filen gir også konflikt. Lagrer en teksteditor akkurat mens API-et skriver, oppdages det ikke |
| Samme lagring to ganger er ingen konflikt | «Prøv igjen» virker også når lagringen gikk bra, men svaret ble borte | Ett unntak til i regelen |
| Preferansene skrives til en midlertidig fil som byttes inn | En feil midt i skrivingen ødelegger ikke `preferanser.toml` | Har et annet program låst filen, feiler lagringen på Windows. Da står den gamle, og siden sier fra |
| Tomme ord og like ord gir 422 | Et tomt utelukket ord finnes i alle titler og ville skjult alle jobbene. «IT» og «it» ville gitt poeng to ganger | Feil skrevet rett i filen blir ikke stoppet |
| Nettside uten rammeverk | Én liste trenger ikke React eller et byggesteg. Filene serveres som de er | Mer kode for hånd hvis siden vokser. JavaScript-koden testes bare gjennom nettleseren |
| Nettsiden serveres av API-et | Samme adresse, så CORS trengs ikke, og alt startes med én kommando | Nettside og API må kjøre sammen |
| Én HTML-fil per side | Ingen ruter i JavaScript, og hver side laster bare sin egen kode | Menyen står i alle filene og må endres tre steder |
| Notater lagres mens du skriver | Ingen knapp å glemme. Siden sier hva som er lagret, og først når API-et har svart. Ved feil blir teksten stående, og nettleseren spør før siden lukkes | Flere kall til API-et, og ingen angreknapp |
| Fristen lagres når du går ut av feltet | Datofeltet er innom andre gyldige datoer mens du taster. 10.03.2028 blir til 01.01.2028 før det nye året er skrevet | En ny frist er ikke lagret før du går videre. Nettleseren spør før siden lukkes |
| Fristen har sin egen feilmelding under feltet | Feilen blir stående når et notat lagres, og skjermlesere leser den sammen med feltet | To steder med beskjeder per søknad |
| Nettlesertester i egen mappe og egen jobb | De finner feil som testene av API-et ikke ser. Vanlig `pytest` er like rask og krever ikke nettleser | Må startes for seg. De dekker «Mine søknader», faner og konflikter der og på Preferanser, og nye jobber, typer og beskjeder på Jobber, ikke hele nettsiden |
| Én endring om gangen per søknad | Et tregt svar kan ikke overskrive en nyere endring | En treg lagring holder igjen den neste |
| Hver søknad har en versjon, og `PATCH` må sende den | Et gammelt notat i en glemt fane kan ikke overskrive et nytt. Samme mønster som i Preferanser, så det er bare én måte å gjøre det på | Endres status i én fane og notatet i en annen, blir det konflikt, selv om begge kunne vært beholdt. `DELETE` sjekker ikke versjonen |
| Versjonen regnes ut fra innholdet, i stedet for en teller i databasen | Databaser som finnes fra før, trenger ingen ny kolonne. Endres noe fram og tilbake, er det heller ingen konflikt | Må regnes ut på nytt for hver søknad som hentes |
| Lagringen låser databasen før den leser versjonen | Ellers kunne to lagringer sjekket samme versjon, og begge skrevet | Lagringer må vente på hverandre. Med én bruker merkes det ikke |
| Bare feltene byttes ut når en søknad er endret i en annen fane | Fokus og plassen på skjermen blir stående | Mer kode enn å lage raden på nytt |
| Raden flyttes når ny frist er lagret og du har forlatt raden | Den hopper ikke mens du skriver. Bare den ene raden flyttes, og ingen lages på nytt, så fokus, tekst og beskjeder blir stående | Listen kan være feil sortert så lenge du står i raden |
| Frister som er ute, står nederst på siden | De haster ikke, så de som kan søkes på, kommer først | Annen rekkefølge enn i `GET /soknader`, der den eldste fristen kommer først |
| Sette jobber huskes i nettleseren (`localStorage`) | Bare nettsiden trenger dem, og API-et slipper en ny tabell. Går de tapt, begynner merkingen bare på nytt | Hver nettleser husker for seg, og `localhost` og `127.0.0.1` regnes som to ulike sider. Id-ene slettes ikke, så listen vokser sakte |
| Merket heter «Ny i ditt søk», ikke «Nylig publisert» | Endrede preferanser kan vise en gammel annonse for første gang | Merket sier ikke hvor gammel annonsen er |
| Første besøk regnes per kilde | Er NAV nede første gang, blir ikke alle NAV-jobbene merket når den kommer tilbake | Slår du på en ny kilde, merkes ikke jobbene som ligger der fra før |
| En jobb kjennes igjen på id-en | Samme id som i `/jobber` og «Mine søknader» | Ligger jobben på to kilder og den første er nede, får den en annen id og kan bli merket på nytt |
| Annonsetekst settes inn med `textContent` | Annonsene er skrevet av andre, og HTML i en tittel skal ikke kunne kjøre kode | Formatering i titler vises som vanlig tekst |
| Demoen har egen mappe og egen port | Den kan prøves og vises fram uten å vise eller endre dine egne søknader. Nettleseren husker også sette jobber for seg | Poengene i `demo/` må holdes ved like for hånd. En test sjekker at de stemmer med README |
| `httpx` til kildene og `httpx2` til testklienten | Testklienten går over til `httpx2`, og advarer uten den. Kildene virker som før, så de er ikke flyttet | To nesten like pakker til kildene eventuelt flyttes også |
| Demodata for FINN | Vilkårene tillater ikke automatisk henting | Ingen ekte FINN-jobber |

## NAVs vilkår og lagrede søknader
[Vilkårene](https://arbeidsplassen.nav.no/vilkar-api) krever at inaktive annonser straks fjernes fra resultatlisten, og at personopplysninger ikke lagres lenger enn nødvendig. De sier ikke noe uttrykkelig om en privat søknadslogg. Prosjektet tolker det slik at en logg over jobber brukeren selv har valgt, er greit så lenge den bare brukes lokalt. NAV har ikke bekreftet tolkningen, og den må vurderes på nytt hvis nettsiden legges åpent på nett.
