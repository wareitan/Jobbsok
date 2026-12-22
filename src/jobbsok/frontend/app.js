// Henter jobbene én gang fra GET /jobber. Søk, sortering og kildevalg skjer her i
// nettleseren, så siden svarer med en gang.
//
// Annonsene er skrevet av andre. All tekst settes derfor inn med textContent, aldri
// som HTML. Da vises <script> i en tittel som vanlig tekst i stedet for å kjøre.

const KILDENAVN = { nav: "NAV", tihlde: "TIHLDE", "finn-demo": "FINN-demo" };
const PER_SIDE = 50;

const el = (id) => document.getElementById(id);

// Alt som bestemmer hva siden viser. Endres noe her, kalles vis()
const tilstand = { jobber: [], sok: "", sortering: "poeng", kilde: null, antall: PER_SIDE };

/** Lager et element med klasse og innhold. Tekst blir alltid tekst, aldri HTML. */
function lag(tagg, klasse, ...innhold) {
  const element = document.createElement(tagg);
  if (klasse) element.className = klasse;
  element.append(...innhold);
  return element;
}

const kildenavn = (kilde) => KILDENAVN[kilde] ?? kilde;
const antallJobber = (n) => (n === 1 ? "1 jobb" : `${n} jobber`);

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
  const andel = jobb.poeng / hoyeste;
  const niva = andel >= 0.75 ? "hoy" : andel >= 0.5 ? "middels" : "";
  const poeng = lag("div", `poeng ${hoyeste > 0 ? niva : ""}`, lag("b", "", jobb.poeng), "poeng");

  const lenke = lag("a", "", jobb.tittel || "Uten tittel");
  lenke.href = jobb.url;
  lenke.target = "_blank";
  lenke.rel = "noopener noreferrer";

  const treff = Object.entries(jobb.treff).map(([ord, vekt]) =>
    lag("li", vekt < 0 ? "minus" : "", `${ord} `, lag("b", "", vekt < 0 ? `−${-vekt}` : `+${vekt}`)),
  );
  const hvem = [jobb.arbeidsgiver, jobb.sted].filter(Boolean).join(" · ");
  const om = lag("div", "", lag("h2", "", lenke), lag("p", "hvem", hvem));
  if (treff.length) om.append(lag("ul", "treff", ...treff));

  return lag("li", "jobb", poeng, om, lagFrist(jobb));
}

/** Knapper for kildene. Er det bare én kilde, er det ingenting å velge mellom. */
function visKilder() {
  const kilder = [...new Set(tilstand.jobber.map((jobb) => jobb.kilde))];
  const knapper = [null, ...kilder].map((kilde) => {
    const antall = tilstand.jobber.filter((jobb) => !kilde || jobb.kilde === kilde).length;
    const knapp = lag("button", "", `${kilde ? kildenavn(kilde) : "Alle"} ${antall}`);
    knapp.type = "button";
    knapp.setAttribute("aria-pressed", kilde === tilstand.kilde);
    knapp.onclick = () => {
      for (const annen of knapper) annen.setAttribute("aria-pressed", annen === knapp);
      endre({ kilde });
    };
    return knapp;
  });
  el("kilder").replaceChildren(...knapper);
  el("kilder").hidden = kilder.length < 2;
}

function visMelding(tittel, tekst, knappetekst, handling) {
  const [h2, p, knapp] = el("melding").children;
  h2.textContent = tittel;
  p.textContent = tekst;
  knapp.textContent = knappetekst;
  knapp.onclick = handling;
  el("melding").hidden = false;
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
  el("overskrift").textContent = "Henter jobber …";
  el("ingress").textContent = "Første gang kan det ta noen sekunder.";
  el("antall").textContent = "";
  el("kontroller").inert = true;
  el("melding").hidden = true;
  const rader = Array.from({ length: 4 }, () => lag("li", "jobb laster", lag("i"), lag("i")));
  el("liste").replaceChildren(...rader);
}

async function hent() {
  visLasting();
  try {
    const svar = await fetch("jobber");
    if (!svar.ok) throw new Error(`API-et svarte ${svar.status}`);
    tilstand.jobber = await svar.json();
  } catch (feil) {
    console.error(feil);
    el("liste").replaceChildren();
    el("overskrift").textContent = "Fikk ikke hentet jobbene";
    el("ingress").textContent = "";
    visMelding("API-et svarer ikke som det skal", "Sjekk at det kjører, og se etter feil i terminalen.", "Prøv igjen", hent);
    return;
  }

  if (!tilstand.jobber.length) {
    el("liste").replaceChildren();
    el("overskrift").textContent = "Ingen jobber akkurat nå";
    el("ingress").textContent = "";
    visMelding(
      "Listen er tom",
      "Enten passer ingen annonser med preferanser.toml, eller så svarer ikke kildene. Feil hos kildene står i terminalen.",
      "Hent på nytt",
      hent,
    );
    return;
  }

  el("overskrift").textContent = `${antallJobber(tilstand.jobber.length)} som passer deg`;
  el("ingress").textContent = "Ordene under hver jobb viser hvorfor den fikk poengene.";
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

// Nettleseren kan huske valgene etter en oppdatering, så les dem fra feltene
tilstand.sok = el("sok").value.trim();
tilstand.sortering = el("sortering").value;
hent();
