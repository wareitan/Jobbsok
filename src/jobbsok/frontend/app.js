// Henter jobbene én gang fra GET /jobber. Søk, sortering og kildevalg skjer her i
// nettleseren, så siden svarer med en gang. Felles funksjoner ligger i felles.js.

const PER_SIDE = 50;

// Alt som bestemmer hva siden viser. Endres noe her, kalles vis()
const tilstand = { jobber: [], kilder: [], sok: "", sortering: "poeng", kilde: null, antall: PER_SIDE };

// Hva vi vet om lagringen av hver jobb, ut fra id-en
const lagring = { lagret: new Set(), underveis: new Set(), feil: new Map() };

// --- Søk og sortering ---

/** Alle ordene i søket må finnes i tittel, arbeidsgiver eller sted. */
function passerSok(jobb, sok) {
  const tekst = `${jobb.tittel} ${jobb.arbeidsgiver} ${jobb.sted}`.toLowerCase();
  return sok.toLowerCase().split(/\s+/).every((ord) => tekst.includes(ord));
}

// sort() er stabil, så like jobber beholder rekkefølgen fra API-et
const SORTERINGER = {
  poeng: (a, b) => b.poeng - a.poeng,
  // Jobber uten frist havner sist
  frist: (a, b) => (a.frist ?? "9999").localeCompare(b.frist ?? "9999"),
  arbeidsgiver: (a, b) => a.arbeidsgiver.localeCompare(b.arbeidsgiver, "nb"),
};

function velgJobber() {
  return tilstand.jobber
    .filter((jobb) => !tilstand.kilde || jobb.kilde === tilstand.kilde)
    .filter((jobb) => passerSok(jobb, tilstand.sok))
    .sort(SORTERINGER[tilstand.sortering]);
}

// --- Visning ---

function lagFrist(jobb) {
  const boks = lag("div", "frist");
  if (jobb.frist) {
    const dager = dagerIgjen(jobb.frist);
    const dato = lesDato(jobb.frist).toLocaleDateString("nb-NO", { day: "numeric", month: "long" });
    let igjen = `${dager} dager igjen`;
    if (dager === 1) igjen = "1 dag igjen";
    if (dager === 0) igjen = "Siste dag i dag";
    if (dager < 0) igjen = "Fristen er ute";
    boks.append(lag("b", "", `Frist ${dato}`), lag("span", dager <= 7 ? "haster" : "", igjen));
  } else {
    boks.append(lag("span", "", "Se frist i annonsen"));
  }
  boks.append(lag("span", "", `Fra ${kildenavn(jobb.kilde)}`));
  return boks;
}

function lagJobb(jobb, hoyeste) {
  const hvem = [jobb.arbeidsgiver, jobb.sted].filter(Boolean).join(" · ");
  const om = lag("div", "", lagTittel(jobb), lag("p", "hvem", hvem), ...lagTreff(jobb));
  return lag("li", "jobb annonse", lagPoeng(jobb, hoyeste), om, lag("div", "side", lagFrist(jobb), lagLagring(jobb)));
}

/** «Lagre»-knappen, eller en lenke til søknadene når API-et har bekreftet lagringen. */
function lagLagring(jobb) {
  const boks = lag("div", "lagring");
  boks.id = `lagring-${jobb.id}`;
  if (lagring.lagret.has(jobb.id)) {
    const lenke = lag("a", "", "✓ Lagret");
    lenke.href = "soknader.html";
    lenke.ariaLabel = `${jobb.tittel} er lagret. Gå til Mine søknader`;
    boks.append(lenke);
    return boks;
  }
  const underveis = lagring.underveis.has(jobb.id);
  const knapp = lagKnapp(underveis ? "Lagrer …" : "Lagre", "stille", () => lagre(jobb));
  knapp.ariaLabel = `${knapp.textContent} ${jobb.tittel}`;
  boks.append(knapp);
  if (lagring.feil.has(jobb.id)) {
    const feil = lag("p", "beskjed", lag("b", "", lagring.feil.get(jobb.id)));
    feil.role = "alert";
    boks.append(feil);
  }
  return boks;
}

/** Bytter ut bare knappen, så resten av listen og fokus blir stående. */
function visLagring(jobb) {
  const gammel = el(`lagring-${jobb.id}`);
  if (!gammel) return; // jobben er skjult av søket
  const haddeFokus = gammel.contains(document.activeElement);
  const ny = lagLagring(jobb);
  gammel.replaceWith(ny);
  if (haddeFokus) ny.firstChild.focus();
}

async function lagre(jobb) {
  if (lagring.underveis.has(jobb.id)) return;
  lagring.underveis.add(jobb.id);
  lagring.feil.delete(jobb.id);
  visLagring(jobb);
  try {
    await kall("POST", "soknader", { id: jobb.id });
    lagring.lagret.add(jobb.id);
  } catch (feil) {
    if (feil.status === 409) {
      lagring.lagret.add(jobb.id); // lagret fra før, for eksempel i en annen fane
    } else {
      console.error(feil);
      // 404 sier bare at jobben ikke er i GET /jobber nå. Den kan være skjult av
      // preferansene, borte fra kilden, eller mangle fordi kilden er nede
      const hvorfor = feil.status === 404 ? "Jobben er ikke i gjeldende søk lenger. Last siden på nytt." : "Prøv igjen.";
      lagring.feil.set(jobb.id, `Ikke lagret. ${hvorfor}`);
    }
  }
  lagring.underveis.delete(jobb.id);
  visLagring(jobb);
}

/** Knapper for kildene. Er det bare én kilde, er det ingenting å velge mellom. */
function visKilder() {
  const kilder = [...new Set(tilstand.jobber.map((jobb) => jobb.kilde))];
  const knapper = [null, ...kilder].map((kilde) => {
    const antall = tilstand.jobber.filter((jobb) => !kilde || jobb.kilde === kilde).length;
    const knapp = lagKnapp(`${kilde ? kildenavn(kilde) : "Alle"} ${antall}`, "", () => {
      for (const annen of knapper) annen.setAttribute("aria-pressed", annen === knapp);
      endre({ kilde });
    });
    knapp.setAttribute("aria-pressed", kilde === tilstand.kilde);
    return knapp;
  });
  el("kilder").replaceChildren(...knapper);
  el("kilder").hidden = kilder.length < 2;
}

function vis() {
  const valgte = velgJobber();
  const hoyeste = Math.max(...tilstand.jobber.map((jobb) => jobb.poeng));
  const synlige = valgte.slice(0, tilstand.antall);

  el("liste").replaceChildren(...synlige.map((jobb) => lagJobb(jobb, hoyeste)));
  el("flere").hidden = synlige.length === valgte.length;
  el("antall").textContent = `Viser ${synlige.length} av ${antallJobber(valgte.length)}`;
  el("melding").hidden = true;
  if (!valgte.length) {
    el("antall").textContent = "";
    visMelding("Ingen treff", "Prøv færre ord, eller vis alle jobbene igjen.", "Nullstill søket", nullstill);
  }
}

function endre(endringer) {
  Object.assign(tilstand, { antall: PER_SIDE }, endringer);
  vis();
}

function nullstill() {
  el("sok").value = "";
  endre({ sok: "", kilde: null });
  visKilder();
  el("sok").focus();
}

// --- Henting ---

function visLasting() {
  visOverskrift("Henter jobber …", "Første gang kan det ta noen sekunder.");
  el("antall").textContent = "";
  el("kildevarsel").textContent = "";
  el("kontroller").inert = true;
  visLasterader();
}

/** Finner ut hvilke jobber som er lagret. Feiler det, vises jobbene likevel. */
async function hentLagrede() {
  try {
    const soknader = await kall("GET", "soknader");
    lagring.lagret = new Set(soknader.map((soknad) => soknad.id));
  } catch (feil) {
    console.error(feil);
  }
}

/** API-et henter hver kilde bare én gang, selv om /jobber og /kilder kalles samtidig. */
async function hentAlt() {
  [tilstand.jobber, tilstand.kilder] = await Promise.all([kall("GET", "jobber"), hentKilder(), hentLagrede()]);
}

async function hent() {
  visLasting();
  try {
    await hentAlt();
  } catch (feil) {
    console.error(feil);
    visHentefeil("Fikk ikke hentet jobbene", hent);
    return;
  }
  visJobber();
}

function visJobber() {
  visKildevarsel(tilstand.kilder);
  if (!tilstand.jobber.length) {
    el("liste").replaceChildren();
    el("antall").textContent = "";
    el("kontroller").inert = true;
    visOverskrift(alleFeilet(tilstand.kilder) ? "Fikk ikke hentet jobbene" : "Ingen jobber akkurat nå");
    visMelding(...forklarTomListe(tilstand.kilder), "Hent på nytt", hent);
    return;
  }

  visOverskrift(`${antallJobber(tilstand.jobber.length)} som passer deg`, "Ordene under hver jobb viser hvorfor den fikk poengene.");
  el("kontroller").inert = false;
  visKilder();
  vis();
}

el("sok").oninput = (hendelse) => endre({ sok: hendelse.target.value.trim() });
el("sortering").onchange = (hendelse) => endre({ sortering: hendelse.target.value });
el("flere").onclick = () => {
  const forste = tilstand.antall;
  endre({ antall: tilstand.antall + PER_SIDE });
  // Flytt fokus til den første nye jobben, så tastaturbrukere fortsetter der de var
  el("liste").children[forste].querySelector("a").focus();
};
el("kontroller").onsubmit = (hendelse) => hendelse.preventDefault();

// «Tilbake» kan vise en gammel kopi av siden, så sjekk på nytt hva som er lagret,
// og om preferansene har gitt en annen liste
window.addEventListener("pageshow", async (hendelse) => {
  if (!hendelse.persisted) return;
  const for_ = JSON.stringify(tilstand.jobber);
  try {
    await hentAlt();
  } catch (feil) {
    console.error(feil); // den gamle listen blir stående
  }
  visKildevarsel(tilstand.kilder);
  if (JSON.stringify(tilstand.jobber) === for_) tilstand.jobber.forEach(visLagring);
  else visJobber();
});

// Nettleseren kan huske valgene etter en oppdatering, så les dem fra feltene
tilstand.sok = el("sok").value.trim();
tilstand.sortering = el("sortering").value;
hent();
