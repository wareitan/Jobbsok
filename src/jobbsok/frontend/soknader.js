// «Mine søknader»: viser søknadene fra GET /soknader, og lagrer endringer mens du skriver.
//
// Siden sier aldri «Lagret» før API-et har svart. Feiler lagringen, blir teksten stående
// med en tydelig beskjed, så notatet ikke går tapt.

const STATUSER = { lagret: "Lagret", søkt: "Søkt", intervju: "Intervju", tilbud: "Tilbud", avslag: "Avslag" };
const SKRIVEPAUSE = 800; // millisekunder uten tasting før notatet lagres

// Radene med endringer API-et ikke har bekreftet
const ulagrede = new Set();

// --- Rekkefølge ---

/** Kommende frister først, så ukjente. Frister som er ute, haster ikke og kommer sist. */
function fristgruppe({ frist }) {
  if (!frist) return 1;
  return dagerIgjen(frist) >= 0 ? 0 : 2;
}

const etterFrist = (a, b) =>
  fristgruppe(a) - fristgruppe(b) || (a.frist ?? "").localeCompare(b.frist ?? "");

// --- Visning ---

/** Huset viser dager til fristen. Fargen varsler bare så lenge du ikke har søkt. */
function lagHus({ frist, status }) {
  let innhold = ["–", "frist"];
  let forklaring = "Ingen frist lagt inn";
  let niva = "";
  if (frist) {
    const dager = dagerIgjen(frist);
    const enhet = dager === 1 ? "dag" : "dager";
    innhold = dager < 0 ? ["Ute", "frist"] : [dager, enhet];
    forklaring = dager < 0 ? "Fristen er ute" : `${dager} ${enhet} til fristen`;
    if (status === "lagret" && dager >= 0) niva = dager <= 7 ? "hoy" : dager <= 14 ? "middels" : "";
  }
  const hus = lag("div", `poeng ${niva}`, lag("b", "", innhold[0]), innhold[1]);
  hus.role = "img";
  hus.ariaLabel = forklaring;
  return hus;
}

function lagFelt(navn, felt) {
  return lag("label", "felt", lag("span", "", navn), felt);
}

function lagRad(soknad) {
  const sti = `soknader/${encodeURIComponent(soknad.id)}`;
  let venter = {}; // endringer som ikke er sendt
  let sender = false;
  let slettet = false;
  let tidtaker;

  let hus = lagHus(soknad);
  const beskjed = lag("p", "beskjed");
  beskjed.role = "status";

  function visFeil(feil) {
    console.error(feil);
    if (feil.status === 404) {
      beskjed.replaceChildren(lag("b", "", "Ikke lagret. Søknaden er slettet et annet sted."));
      return;
    }
    beskjed.replaceChildren(
      lag("b", "", "Ikke lagret. Sjekk at API-et kjører."),
      lagKnapp("Prøv igjen", "stille", send),
    );
  }

  /** Samler endringene og sender dem etter en pause. */
  function endre(endringer, pause) {
    Object.assign(venter, endringer);
    ulagrede.add(rad);
    beskjed.textContent = "";
    clearTimeout(tidtaker);
    tidtaker = setTimeout(send, pause);
  }

  /** Sender én endring om gangen, så et gammelt svar ikke kan overskrive et nytt. */
  async function send() {
    clearTimeout(tidtaker);
    if (sender || slettet || !Object.keys(venter).length) return;
    sender = true;
    beskjed.textContent = "Lagrer …";
    while (Object.keys(venter).length && !slettet) {
      const sendt = venter;
      venter = {};
      try {
        Object.assign(soknad, await kall("PATCH", sti, sendt));
      } catch (feil) {
        // Legg endringene tilbake. Det som er skrevet i mellomtiden, er nyere og vinner
        venter = { ...sendt, ...venter };
        sender = false;
        if (!slettet) visFeil(feil);
        return;
      }
      const nytt = lagHus(soknad);
      hus.replaceWith(nytt);
      hus = nytt;
    }
    sender = false;
    ulagrede.delete(rad);
    beskjed.textContent = "Lagret";
  }

  const status = lag("select", "");
  for (const [verdi, navn] of Object.entries(STATUSER)) status.add(new Option(navn, verdi));
  status.value = soknad.status;
  status.onchange = () => endre({ status: status.value }, 0);

  const frist = lag("input", "");
  frist.type = "date";
  frist.min = "2000-01-01";
  frist.max = "2099-12-31";
  frist.value = soknad.frist ?? "";
  // En halvskrevet dato har tom verdi, men er ikke gyldig. Uten sjekken ville den slettet fristen
  frist.oninput = () => {
    if (frist.validity.valid) endre({ frist: frist.value || null }, SKRIVEPAUSE);
    else delete venter.frist;
  };
  frist.onblur = () => {
    if (frist.validity.valid) send();
    else beskjed.replaceChildren(lag("b", "", "Fristen er ikke lagret. Skriv hele datoen."));
  };

  const notat = lag("textarea", "");
  notat.value = soknad.notat;
  notat.placeholder = "Kontaktperson, hva du sendte, neste steg …";
  notat.oninput = () => endre({ notat: notat.value }, SKRIVEPAUSE);
  notat.onblur = send;

  // Sletting kan ikke angres, så den må bekreftes
  const sletting = lag("div", "sletting");
  function visSlettknapp() {
    const knapp = lagKnapp("Slett", "stille", bekreftSletting);
    knapp.ariaLabel = `Slett ${soknad.tittel}`;
    sletting.replaceChildren(knapp);
    return knapp;
  }
  function bekreftSletting() {
    const avbryt = lagKnapp("Avbryt", "stille", () => visSlettknapp().focus());
    sletting.replaceChildren(lag("p", "", "Slette søknaden og notatet?"), lagKnapp("Ja, slett", "", slett), avbryt);
    avbryt.focus();
  }
  async function slett() {
    slettet = true;
    clearTimeout(tidtaker);
    try {
      await kall("DELETE", sti);
    } catch (feil) {
      // 404 betyr at den allerede er borte, og det var det vi ville
      if (feil.status !== 404) {
        console.error(feil);
        slettet = false;
        beskjed.replaceChildren(lag("b", "", "Ikke slettet. Sjekk at API-et kjører."));
        visSlettknapp().focus();
        return;
      }
    }
    ulagrede.delete(rad);
    rad.remove();
    visAntall();
    el("overskrift").focus();
  }
  visSlettknapp();

  const hvem = [soknad.arbeidsgiver, `Fra ${kildenavn(soknad.kilde)}`].filter(Boolean).join(" · ");
  const om = lag("div", "", lagTittel(soknad), lag("p", "hvem", hvem), lagFelt("Notat", notat), beskjed);
  const side = lag("div", "side", lagFelt("Status", status), lagFelt("Frist", frist), sletting);
  const rad = lag("li", "jobb soknad", hus, om, side);
  return rad;
}

function visAntall() {
  const antall = el("liste").children.length;
  if (antall) {
    visOverskrift(antall === 1 ? "1 søknad" : `${antall} søknader`, "Nærmeste frist øverst. Endringer lagres mens du skriver.");
    return;
  }
  visOverskrift("Ingen søknader ennå");
  visMelding("Listen er tom", "Trykk «Lagre» på en jobb, så kan du følge den her.", "Finn jobber", () => location.assign("./"));
}

// --- Henting ---

async function hent() {
  visOverskrift("Henter søknader …");
  visLasterader();
  try {
    const soknader = await kall("GET", "soknader");
    el("liste").replaceChildren(...soknader.sort(etterFrist).map(lagRad));
    visAntall();
  } catch (feil) {
    console.error(feil);
    visHentefeil("Fikk ikke hentet søknadene", hent);
  }
}

// Nettleseren spør før siden lukkes hvis noe ikke er lagret
window.addEventListener("beforeunload", (hendelse) => {
  if (ulagrede.size) hendelse.preventDefault();
});

hent();
