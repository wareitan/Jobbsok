// «Preferanser»: endrer steder, ord og poeng med PUT /preferanser, og viser med en gang
// hvordan listen blir. Annonsene ligger i minnet hos API-et, så ny rangering går raskt.
//
// Skjemaet lagres samlet. Er noe halvferdig, venter hele lagringen til det er rettet.

const SKRIVEPAUSE = 500; // millisekunder uten tasting før det lagres
const ANTALL_VIST = 10;

const lister = { steder: [], utelukk_ord: [] };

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
  el("beskjed").textContent = "";
  clearTimeout(tidtaker);
  tidtaker = setTimeout(lagre, pause);
}

/** Sender ett skjema om gangen, så et gammelt svar ikke kan overskrive et nytt. */
async function lagre() {
  if (sender) return;
  const beskjed = el("beskjed");
  for (const felt of el("skjema").querySelectorAll("[aria-invalid]")) felt.removeAttribute("aria-invalid");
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
    await kall("PUT", "preferanser", data);
  } catch (feil) {
    console.error(feil);
    ulagret = true;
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
  for (const navn of Object.keys(lister)) {
    lister[navn] = preferanser[navn];
    visBrikker(navn);
  }
  el("min-poeng").value = preferanser.min_poeng ?? "";
  el("poeng").replaceChildren(...Object.entries(preferanser.poeng).map((par) => lagPoengrad(...par)));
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

// Nettleseren spør før siden lukkes hvis noe ikke er lagret
window.addEventListener("beforeunload", (hendelse) => {
  if (ulagret || sender) hendelse.preventDefault();
});

hent();
