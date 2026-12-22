// «Preferanser»: endrer steder, ord og poeng med PUT /preferanser, og viser med en gang
// hvordan listen blir. Annonsene ligger i minnet hos API-et, så ny rangering går raskt.
//
// Skjemaet lagres samlet. Er noe halvferdig, venter hele lagringen til det er rettet.
//
// Hver lagring sender versjonen skjemaet bygger på. Er filen endret et annet sted i mellomtiden,
// sier API-et nei. Da stopper lagringen, og skjemaet blir stående til du henter de nye verdiene.

const SKRIVEPAUSE = 500; // millisekunder uten tasting før det lagres
const ANTALL_VIST = 10;

const lister = { steder: [], utelukk_ord: [] };

let versjon; // mangler til preferansene er hentet første gang
let konflikt = false;
let ulagret = false;
let sender = false;
let tidtaker;
let sisteHenting = 0;

const erLike = (a, b) => a.toLowerCase() === b.toLowerCase();

// --- Skjemaet ---

/** Steder og utelukkede ord vises som brikker som kan fjernes. */
function visBrikker(navn) {
  const brikker = lister[navn].map((verdi, i) => {
    const fjern = lagKnapp("×", "", () => {
      lister[navn].splice(i, 1);
      visBrikker(navn);
      // Knappen er borte, så flytt fokus til neste brikke eller til feltet
      (el(navn).children[i]?.querySelector("button") ?? el(`nytt-${navn}`)).focus();
      endre();
    });
    fjern.ariaLabel = `Fjern ${verdi}`;
    return lag("li", "", verdi, fjern);
  });
  el(navn).replaceChildren(...brikker);
}

/** Komma skiller, så «Oslo, Bergen» blir to brikker. */
function leggTil(navn) {
  const felt = el(`nytt-${navn}`);
  const nye = felt.value.split(",").map((verdi) => verdi.trim()).filter(Boolean);
  felt.value = "";
  const liste = lister[navn];
  const antall = liste.length;
  for (const ny of nye) if (!liste.some((verdi) => erLike(verdi, ny))) liste.push(ny);
  if (liste.length === antall) return;
  visBrikker(navn);
  endre();
}

function lagPoengrad(ord = "", poeng = "") {
  const ordfelt = lag("input", "");
  ordfelt.value = ord;
  ordfelt.ariaLabel = "Ord";
  const poengfelt = lag("input", "");
  poengfelt.type = "number";
  poengfelt.min = -100;
  poengfelt.max = 100;
  poengfelt.value = poeng;
  poengfelt.ariaLabel = "Poeng";
  const fjern = lagKnapp("×", "", () => {
    const neste = rad.nextElementSibling;
    rad.remove();
    (neste?.querySelector("button") ?? el("nytt-ord")).focus();
    endre();
  });
  fjern.ariaLabel = "Fjern ordet";
  const rad = lag("li", "", ordfelt, poengfelt, fjern);
  return rad;
}

/** Verdiene i skjemaet. Kaster en feil med `felt` hvis noe mangler eller er ugyldig. */
function lesSkjema() {
  const stopp = (felt, tekst) => {
    throw Object.assign(new Error(tekst), { felt });
  };
  const poeng = [];
  for (const rad of el("poeng").children) {
    const [ordfelt, poengfelt] = rad.querySelectorAll("input");
    const ord = ordfelt.value.trim();
    // badInput: det står noe i feltet, men det er ikke et tall. Da er verdien tom
    const tomt = !poengfelt.value && !poengfelt.validity.badInput;
    if (!ord && tomt) continue; // ny rad som ikke er tatt i bruk
    if (!ord) stopp(ordfelt, "Skriv ordet som skal gi poeng.");
    if (poeng.some(([annet]) => erLike(annet, ord))) stopp(ordfelt, `«${ord}» står to ganger.`);
    if (tomt || !poengfelt.validity.valid) stopp(poengfelt, `Gi «${ord}» et helt tall fra −100 til 100.`);
    poeng.push([ord, Number(poengfelt.value)]);
  }
  const grense = el("min-poeng");
  if (!grense.validity.valid) stopp(grense, "Laveste poengsum må være et helt tall fra −100 til 100.");
  return {
    ...lister,
    min_poeng: grense.value ? Number(grense.value) : null,
    poeng: Object.fromEntries(poeng),
  };
}

// --- Lagring ---

function endre(pause = 0) {
  ulagret = true;
  if (konflikt) return; // beskjeden blir stående, og et nytt forsøk ville fått samme svar
  el("beskjed").textContent = "";
  clearTimeout(tidtaker);
  tidtaker = setTimeout(lagre, pause);
}

function fjernFeilmerker() {
  for (const felt of el("skjema").querySelectorAll("[aria-invalid]")) felt.removeAttribute("aria-invalid");
}

/** Sender ett skjema om gangen, så et gammelt svar ikke kan overskrive et nytt. */
async function lagre() {
  if (sender) return;
  const beskjed = el("beskjed");
  fjernFeilmerker();
  let data;
  try {
    data = lesSkjema();
  } catch (feil) {
    if (!feil.felt) throw feil;
    feil.felt.setAttribute("aria-invalid", "true");
    beskjed.replaceChildren(lag("b", "", `Ikke lagret ennå. ${feil.message}`));
    return;
  }
  sender = true;
  ulagret = false;
  beskjed.textContent = "Lagrer …";
  try {
    ({ versjon } = await kall("PUT", "preferanser", { ...data, versjon }));
  } catch (feil) {
    console.error(feil);
    ulagret = true;
    if (feil.status === 409) {
      visKonflikt();
      return;
    }
    beskjed.replaceChildren(
      lag("b", "", "Ikke lagret. Sjekk at API-et kjører."),
      lagKnapp("Prøv igjen", "stille", lagre),
    );
    return;
  } finally {
    sender = false;
  }
  if (ulagret) {
    lagre(); // noe ble endret mens vi ventet på svar
    return;
  }
  beskjed.textContent = "Lagret";
  const antall = await visListe();
  // På mobil ligger listen under skjemaet, så antallet står i beskjeden også
  if (antall !== undefined && beskjed.textContent === "Lagret") {
    beskjed.textContent = `Lagret. ${antallJobber(antall)} passer.`;
  }
}

// --- Endret et annet sted ---

/** Stopper lagringen. Det du har skrevet, blir stående til du selv velger å forkaste det. */
function visKonflikt(...tillegg) {
  konflikt = true;
  clearTimeout(tidtaker);
  el("beskjed").replaceChildren(
    lag("b", "", "Ikke lagret. Preferansene er endret et annet sted."),
    ...tillegg,
    lagKnapp("Forkast mine og hent de nye", "stille", hentDeNye),
  );
}

async function hentDeNye(hendelse) {
  hendelse.currentTarget.disabled = true; // to svar kunne overskrevet det du skriver etter det første
  let nye;
  try {
    nye = await kall("GET", "preferanser");
  } catch (feil) {
    console.error(feil);
    visKonflikt("Fikk ikke hentet dem. Sjekk at API-et kjører.");
    return;
  }
  konflikt = false;
  ulagret = false;
  visNye(nye);
}

/** Når fanen blir aktiv: henter det som er endret et annet sted. Rører ikke noe som er ulagret. */
async function oppdater() {
  if (!versjon || sender || konflikt) return;
  const forrige = versjon;
  let nye;
  try {
    nye = await kall("GET", "preferanser");
  } catch (feil) {
    console.error(feil); // ingen beskjed: versjonen sjekkes uansett når du lagrer
    return;
  }
  // Har du lagret mens vi ventet, kan svaret være eldre enn skjemaet
  if (sender || konflikt || versjon !== forrige || nye.versjon === versjon) return;
  if (ulagret) visKonflikt();
  else visNye(nye);
}

function visNye(preferanser) {
  visSkjema(preferanser);
  el("beskjed").textContent = "Hentet endringer fra et annet sted.";
  visListe();
}

// --- Listen ---

/** Viser de øverste jobbene med preferansene som er lagret. Gir antallet, hvis det er kjent. */
async function visListe() {
  const nummer = ++sisteHenting;
  let jobber, kilder;
  try {
    [jobber, kilder] = await Promise.all([kall("GET", "jobber"), hentKilder()]);
  } catch (feil) {
    if (nummer !== sisteHenting) return;
    console.error(feil);
    tomListe();
    visKildevarsel([]);
    visMelding("Fikk ikke hentet jobbene", "Sjekk at API-et kjører, og se etter feil i terminalen.", "Prøv igjen", visListe);
    return;
  }
  if (nummer !== sisteHenting) return; // et nyere kall er på vei
  visKildevarsel(kilder);
  if (!jobber.length) {
    tomListe();
    visMelding(...forklarTomListe(kilder), "Hent på nytt", visListe);
    return alleFeilet(kilder) ? undefined : 0; // uten kilder vet vi ikke hvor mange som passer
  }
  el("melding").hidden = true;
  el("antall").textContent = `${antallJobber(jobber.length)} passer`;
  const hoyeste = jobber[0].poeng; // API-et sorterer på poeng
  const rader = jobber.slice(0, ANTALL_VIST).map((jobb) =>
    lag("li", "jobb", lagPoeng(jobb, hoyeste), lag("div", "", lagTittel(jobb), ...lagTreff(jobb))),
  );
  el("liste").replaceChildren(...rader);
  el("alle").textContent = `Se alle ${jobber.length} jobbene`;
  el("alle").hidden = jobber.length <= ANTALL_VIST;
  return jobber.length;
}

function tomListe() {
  el("antall").textContent = "";
  el("liste").replaceChildren();
  el("alle").hidden = true;
}

// --- Henting ---

/** Fyller skjemaet. Rader som ikke er tatt i bruk og feltet du står i, beholdes. */
function visSkjema(preferanser) {
  const aktiv = document.activeElement;
  const aktivRad = aktiv.closest("#poeng li");
  const plass = aktivRad && [...aktivRad.children].indexOf(aktiv);
  const ordI = (rad) => rad.querySelector("input").value.trim();

  versjon = preferanser.versjon;
  fjernFeilmerker();
  for (const navn of Object.keys(lister)) {
    lister[navn] = preferanser[navn];
    visBrikker(navn);
  }
  el("min-poeng").value = preferanser.min_poeng ?? "";
  const tomme = [...el("poeng").children].filter((rad) => !ordI(rad));
  const rader = Object.entries(preferanser.poeng).map((par) => lagPoengrad(...par));
  el("poeng").replaceChildren(...rader, ...tomme);

  if (!aktivRad) return;
  const rad = tomme.includes(aktivRad) ? aktivRad : rader.find((ny) => erLike(ordI(ny), ordI(aktivRad)));
  rad?.children[plass].focus();
}

async function hent() {
  visOverskrift("Henter preferanser …");
  visLasterader();
  let preferanser;
  try {
    preferanser = await kall("GET", "preferanser");
  } catch (feil) {
    console.error(feil);
    visHentefeil("Fikk ikke hentet preferansene", hent);
    return;
  }
  visSkjema(preferanser);
  visOverskrift("Preferanser", "Endringer lagres mens du skriver, og listen oppdateres med en gang.");
  el("skjema").hidden = false;
  el("antall").textContent = "Henter jobber …";
  visListe();
}

for (const navn of Object.keys(lister)) {
  // change kommer både ved Enter og når du forlater feltet, så ingenting blir glemt
  el(`nytt-${navn}`).onchange = () => leggTil(navn);
  el(`nytt-${navn}`).nextElementSibling.onclick = () => el(`nytt-${navn}`).focus();
}
el("poeng").oninput = () => endre(SKRIVEPAUSE);
el("min-poeng").oninput = () => endre(SKRIVEPAUSE);
el("nytt-ord").onclick = () => {
  const rad = lagPoengrad();
  el("poeng").append(rad);
  rad.querySelector("input").focus();
};
el("skjema").onsubmit = (hendelse) => hendelse.preventDefault();

// focus trengs også: Går du fra en teksteditor til nettleseren, var fanen kanskje synlig hele tiden
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) oppdater();
});
window.addEventListener("focus", oppdater);

// Nettleseren spør før siden lukkes hvis noe ikke er lagret
window.addEventListener("beforeunload", (hendelse) => {
  if (ulagret || sender) hendelse.preventDefault();
});

hent();
