// Brukes av alle sidene, og lastes før skriptet til siden.
//
// Annonsene er skrevet av andre. All tekst settes derfor inn med textContent, aldri
// som HTML. Da vises <script> i en tittel som vanlig tekst i stedet for å kjøre.

const KILDENAVN = { nav: "NAV", tihlde: "TIHLDE", "finn-demo": "FINN-demo" };

const el = (id) => document.getElementById(id);
const kildenavn = (kilde) => KILDENAVN[kilde] ?? kilde;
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
    throw feil;
  }
  return svar.status === 204 ? null : svar.json();
}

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
