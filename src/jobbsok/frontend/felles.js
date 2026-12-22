// Brukes av alle sidene, og lastes før skriptet til siden.
//
// Annonsene er skrevet av andre. All tekst settes derfor inn med textContent, aldri
// som HTML. Da vises <script> i en tittel som vanlig tekst i stedet for å kjøre.

const KILDENAVN = { nav: "NAV", tihlde: "TIHLDE", jobbnorge: "Jobbnorge", "finn-demo": "FINN-demo" };

const TYPENAVN = { sommerjobb: "Sommerjobb", deltid: "Deltid", heltid: "Heltid", ukjent: "Ukjent type" };

const el = (id) => document.getElementById(id);
const kildenavn = (kilde) => KILDENAVN[kilde] ?? kilde;
const typeTil = (jobb) => jobb.type ?? "ukjent";
const antallJobber = (n) => (n === 1 ? "1 jobb" : `${n} jobber`);

/** Lager et element med klasse og innhold. Tekst blir alltid tekst, aldri HTML. */
function lag(tagg, klasse, ...innhold) {
  const element = document.createElement(tagg);
  if (klasse) element.className = klasse;
  element.append(...innhold);
  return element;
}

function lagKnapp(tekst, klasse, handling) {
  const knapp = lag("button", klasse, tekst);
  knapp.type = "button";
  knapp.onclick = handling;
  return knapp;
}

/** Tittelen med lenke til annonsen, som åpnes i en ny fane. */
function lagTittel({ tittel, url }) {
  const lenke = lag("a", "", tittel || "Uten tittel");
  lenke.href = url;
  lenke.target = "_blank";
  lenke.rel = "noopener noreferrer";
  return lag("h2", "", lenke);
}

/** Huset med poengsummen. Fargen viser hvor nær den er den høyeste summen. */
function lagPoeng({ poeng }, hoyeste) {
  const andel = poeng / hoyeste;
  const niva = andel >= 0.75 ? "hoy" : andel >= 0.5 ? "middels" : "";
  return lag("div", `poeng ${hoyeste > 0 ? niva : ""}`, lag("b", "", poeng), "poeng");
}

/** Ordene som ga poeng, i en liste. Tom hvis ingen ord traff. */
function lagTreff({ treff }) {
  const ordene = Object.entries(treff).map(([ord, vekt]) =>
    lag("li", vekt < 0 ? "minus" : "", `${ord} `, lag("b", "", vekt < 0 ? `−${-vekt}` : `+${vekt}`)),
  );
  return ordene.length ? [lag("ul", "treff", ...ordene)] : [];
}

/** Lokal dato fra "2027-01-17". new Date(tekst) ville tolket den som UTC. */
function lesDato(tekst) {
  const [ar, maned, dag] = tekst.split("-").map(Number);
  return new Date(ar, maned - 1, dag);
}

function dagerIgjen(frist) {
  const idag = new Date();
  idag.setHours(0, 0, 0, 0);
  // Avrundes fordi et døgn er 23 eller 25 timer når klokken stilles
  return Math.round((lesDato(frist) - idag) / (24 * 60 * 60 * 1000));
}

/** Kaller API-et og gir svaret. Alt annet enn et vellykket svar kastes som en feil. */
async function kall(metode, sti, data) {
  const svar = await fetch(sti, {
    method: metode,
    headers: data && { "Content-Type": "application/json" },
    body: data && JSON.stringify(data),
  });
  if (!svar.ok) {
    const feil = new Error(`${metode} ${sti}: API-et svarte ${svar.status}`);
    feil.status = svar.status; // mangler når API-et ikke svarer i det hele tatt
    feil.detaljer = (await svar.json().catch(() => null))?.detail;
    throw feil;
  }
  return svar.status === 204 ? null : svar.json();
}

// --- Kildene ---

const iListe = new Intl.ListFormat("nb-NO"); // «NAV og TIHLDE»

const medStatus = (kilder, status) => kilder.filter((kilde) => kilde.status === status);
const alleFeilet = (kilder) => kilder.length > 0 && medStatus(kilder, "feil").length === kilder.length;

/** Status for kildene. Feiler kallet, gir det en tom liste, så jobbene vises likevel. */
async function hentKilder() {
  try {
    return await kall("GET", "kilder");
  } catch (feil) {
    console.error(feil);
    return [];
  }
}

/** Én setning per kilde som ikke svarte, med tidspunktet den kan prøves igjen. */
function lagFeiltekst(kilder) {
  return medStatus(kilder, "feil").map(({ navn, neste_forsok_om }) => {
    // Rundes opp til neste hele minutt, så klokkeslettet aldri er for tidlig
    const minutt = 60 * 1000;
    const tid = new Date(Math.ceil((Date.now() + neste_forsok_om * 1000) / minutt) * minutt);
    const klokken = tid.toLocaleTimeString("nb-NO", { hour: "2-digit", minute: "2-digit" });
    return `${kildenavn(navn)} svarte ikke, og kan prøves igjen kl. ${klokken}.`;
  }).join(" ");
}

/** Sier fra når noen av kildene mangler. Svarte ingen, forklarer meldingen under det i stedet. */
function visKildevarsel(kilder) {
  const setninger = [];
  if (!alleFeilet(kilder)) {
    const navn = (liste) => iListe.format(liste.map((kilde) => kildenavn(kilde.navn)));
    const delvis = medStatus(kilder, "ufullstendig");
    const feil = lagFeiltekst(kilder);
    if (feil) setninger.push(feil, `Viser bare annonser fra ${navn(kilder.filter((kilde) => kilde.status !== "feil"))}.`);
    if (delvis.length) setninger.push(`${navn(delvis)} har flere annonser enn vi henter, så listen er ufullstendig.`);
  }
  const tekst = setninger.join(" ");
  // Settes bare når den er ny, så skjermlesere ikke leser den opp etter hver lagring
  if (el("kildevarsel").textContent !== tekst) el("kildevarsel").textContent = tekst;
}

/** Hvorfor listen er tom: [tittel, forklaring]. */
function forklarTomListe(kilder) {
  const antall = kilder.reduce((sum, kilde) => sum + kilde.antall, 0);
  if (alleFeilet(kilder)) {
    return ["Fikk ikke kontakt med kildene", `${lagFeiltekst(kilder)} Mine søknader virker som vanlig.`];
  }
  if (kilder.length && !antall) {
    return ["Ingen annonser akkurat nå", "Kildene som svarte, har ingen aktive annonser."];
  }
  return [
    "Ingen jobber passer",
    `${antall ? `Ingen av de ${antall} annonsene passer preferansene dine. ` : ""}Prøv flere steder, færre ord som skjuler jobber, eller en lavere poengsum.`,
  ];
}

// --- Overskrift og meldinger ---

function visOverskrift(overskrift, ingress = "") {
  el("overskrift").textContent = overskrift;
  el("ingress").textContent = ingress;
}

function visMelding(tittel, tekst, knappetekst, handling) {
  const [h2, p, knapp] = el("melding").children;
  h2.textContent = tittel;
  p.textContent = tekst;
  knapp.textContent = knappetekst;
  knapp.onclick = handling;
  el("melding").hidden = false;
}

/** Grå rader som viser at noe er på vei. */
function visLasterader() {
  el("melding").hidden = true;
  const rader = Array.from({ length: 4 }, () => lag("li", "jobb laster", lag("i"), lag("i")));
  el("liste").replaceChildren(...rader);
}

/** Felles for sidene når listen ikke kan hentes. */
function visHentefeil(overskrift, provIgjen) {
  el("liste").replaceChildren();
  visOverskrift(overskrift);
  visMelding("API-et svarer ikke som det skal", "Sjekk at det kjører, og se etter feil i terminalen.", "Prøv igjen", provIgjen);
}
