// «Mine søknader»: viser søknadene fra GET /soknader. Notatet lagres mens du skriver, og
// fristen når du går ut av feltet.
//
// Siden sier aldri at noe er lagret før API-et har svart. Feiler lagringen, blir teksten
// stående med en tydelig beskjed, så notatet ikke går tapt.
//
// Hver lagring sender versjonen raden bygger på. Er søknaden endret et annet sted i mellomtiden,
// svarer API-et 409. Da slutter raden å lagre til du velger å forkaste det du har skrevet.

const STATUSER = { lagret: "Lagret", søkt: "Søkt", intervju: "Intervju", tilbud: "Tilbud", avslag: "Avslag" };
const SKRIVEPAUSE = 800; // millisekunder uten tasting før notatet lagres

// For hver rad:
//   soknad      det API-et sist har bekreftet
//   plass       kopi av søknaden fra da raden sist ble sortert
//   harUlagret  funksjon som sier om raden har endringer API-et ikke har bekreftet
//   oppdater    funksjon som tar imot en nyere utgave av søknaden, eller undefined hvis den er slettet
const rader = new Map();

// --- Rekkefølge ---

/** Kommende frister først, så ukjente. Frister som er ute, haster ikke og kommer sist. */
function fristgruppe({ frist }) {
  if (!frist) return 1;
  return dagerIgjen(frist) >= 0 ? 0 : 2;
}

const etterFrist = (a, b) =>
  fristgruppe(a) - fristgruppe(b) ||
  (a.frist ?? "").localeCompare(b.frist ?? "") ||
  a.tittel.localeCompare(b.tittel, "nb");

/** Setter raden på plassen fristen tilsier. */
function settInn(rad) {
  const { plass } = rader.get(rad);
  const neste = [...el("liste").children].find(
    (annen) => annen !== rad && etterFrist(plass, rader.get(annen).plass) < 0,
  );
  if (!rad.isConnected || rad.nextElementSibling !== (neste ?? null)) el("liste").insertBefore(rad, neste ?? null);
}

let pekerNede = false;
let sorteringstidtaker;

/** Venter til nettleseren er ferdig med å flytte fokus, så vi vet hvilken rad du står i. */
function sorterSnart() {
  clearTimeout(sorteringstidtaker);
  sorteringstidtaker = setTimeout(sorter);
}

/** Flytter radene som har fått ny frist, bortsett fra den du står i.
 *
 * De lages ikke på nytt, så tekst og beskjeder blir med. De andre radene røres ikke.
 */
function sorter() {
  if (pekerNede) return; // ellers kan knappen du trykker på, flytte seg før du slipper
  const aktiv = document.activeElement?.closest(".soknad");
  const topp = aktiv?.getBoundingClientRect().top;
  for (const [rad, info] of rader) {
    if (rad === aktiv || info.plass.frist === info.soknad.frist) continue;
    info.plass = { ...info.soknad };
    settInn(rad);
  }
  // Raden du står i, skal stå stille på skjermen selv om noe over den er flyttet
  if (aktiv) scrollBy(0, aktiv.getBoundingClientRect().top - topp);
}

// --- Visning ---

const visDato = (dato) =>
  lesDato(dato).toLocaleDateString("nb-NO", { day: "numeric", month: "long", year: "numeric" });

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

/** Hva API-et har bekreftet, for eksempel «Notat lagret.» */
function beskrivLagring({ status, notat, frist }) {
  const setninger = [];
  if (status !== undefined) setninger.push("Status lagret.");
  if (notat !== undefined) setninger.push("Notat lagret.");
  if (frist !== undefined) setninger.push(frist ? "Frist lagret." : "Frist fjernet.");
  return setninger.join(" ");
}

function lagFelt(navn, felt) {
  return lag("label", "felt", lag("span", "", navn), felt);
}

function lagRad(soknad) {
  const sti = `soknader/${encodeURIComponent(soknad.id)}`;
  let venter = {}; // endringer i status og notat som ikke er sendt. Fristen leses fra feltet
  let sender = false;
  let slettet = false;
  let konflikt = false;
  let tidtaker;

  let hus = lagHus(soknad);
  const beskjed = lag("p", "beskjed");
  beskjed.role = "status";

  // --- Fristen ---

  const frist = lag("input", "");
  frist.type = "date";
  frist.min = "2000-01-01";
  frist.max = "2099-12-31";
  frist.value = soknad.frist ?? "";
  const fristfeil = lag("p", "beskjed");
  fristfeil.id = `fristfeil-${soknad.id}`;
  fristfeil.role = "alert";
  const fristknapp = lag("div", "");

  // En halvskrevet dato har tom verdi, akkurat som et tomt felt. Bare badInput skiller dem.
  // Chrome sier heller ikke alltid fra om den med «input», så feltet leses når svaret trengs
  const fristErEndret = () => frist.validity.badInput || frist.value !== (soknad.frist ?? "");

  function finnFristfeil() {
    if (!fristErEndret() || frist.validity.valid) return "";
    return frist.validity.badInput ? "Skriv hele datoen." : "Året må være mellom 2000 og 2099.";
  }

  /** Datoen er innom andre gyldige datoer mens du taster, så den er først klar når du går ut. */
  const fristErKlar = () => document.activeElement !== frist && fristErEndret() && !finnFristfeil();

  function visFristfeil() {
    const feil = finnFristfeil();
    fristfeil.replaceChildren(...(feil ? [lag("b", "", feil)] : []));
    fristknapp.replaceChildren();
    if (!feil) {
      frist.removeAttribute("aria-invalid");
      frist.removeAttribute("aria-describedby");
      return;
    }
    frist.setAttribute("aria-invalid", "true");
    frist.setAttribute("aria-describedby", fristfeil.id);
    const tekst = soknad.frist ? `Bruk ${visDato(soknad.frist)}` : "Tøm feltet";
    fristknapp.append(lagKnapp(tekst, "stille", angreFrist));
  }

  function angreFrist() {
    frist.value = soknad.frist ?? "";
    visFristfeil();
    frist.focus(); // knappen er borte, så fokus må ha et sted å være
  }

  frist.oninput = () => {
    // «Frist lagret.» gjelder ikke lenger. En beskjed om notatet eller status må få stå
    if (!sender && !konflikt && !Object.keys(venter).length) beskjed.textContent = "";
    if (!finnFristfeil()) visFristfeil(); // en ny feil vises først når du går ut av feltet
  };
  frist.onblur = () => {
    // Bytter du vindu, er feltet fortsatt det aktive, og datoen kan være halvferdig
    if (document.activeElement === frist) return;
    visFristfeil();
    send();
  };

  // --- Lagring ---

  const harNoeASende = () => Object.keys(venter).length > 0 || fristErKlar();

  function visFeil(feil) {
    console.error(feil);
    if (feil.status === 409) {
      visKonflikt();
      return;
    }
    if (feil.status === 404) {
      visSlettet();
      return;
    }
    beskjed.replaceChildren(
      lag("b", "", "Ikke lagret. Sjekk at API-et kjører."),
      lagKnapp("Prøv igjen", "stille", () => {
        beskjed.textContent = "";
        send();
      }),
    );
  }

  function visSlettet() {
    beskjed.replaceChildren(lag("b", "", "Ikke lagret. Søknaden er slettet et annet sted."));
  }

  /** Stopper lagringen. Det du har skrevet, blir stående til du selv velger å forkaste det. */
  function visKonflikt(...tillegg) {
    konflikt = true;
    clearTimeout(tidtaker);
    beskjed.replaceChildren(
      lag("b", "", "Ikke lagret. Søknaden er endret et annet sted."),
      ...tillegg,
      lagKnapp("Forkast mine og hent de nye", "stille", hentDenNye),
    );
  }

  async function hentDenNye(hendelse) {
    hendelse.currentTarget.disabled = true; // to svar kunne overskrevet det du skriver etter det første
    let ny;
    try {
      ny = (await kall("GET", "soknader")).find(({ id }) => id === soknad.id);
    } catch (feil) {
      console.error(feil);
      visKonflikt("Fikk ikke hentet den. Sjekk at API-et kjører.");
      return;
    }
    if (!ny) {
      visSlettet();
      return;
    }
    konflikt = false;
    venter = {};
    visNy(ny);
    notat.focus(); // knappen er borte, så fokus må ha et sted å være
  }

  /** Bytter bare innholdet i feltene, så fokus og plassen på skjermen blir stående. */
  function visNy(ny) {
    Object.assign(soknad, ny);
    status.value = soknad.status;
    if (notat.value !== soknad.notat) notat.value = soknad.notat; // ellers flyttes skrivemerket
    frist.value = soknad.frist ?? "";
    visFristfeil();
    byttHus();
    beskjed.textContent = "";
    sorterSnart();
  }

  function byttHus() {
    const nytt = lagHus(soknad);
    hus.replaceWith(nytt);
    hus = nytt;
  }

  const harUlagret = () => sender || konflikt || Object.keys(venter).length > 0 || fristErEndret();

  /** Tar imot søknaden slik den er nå. `forrige` er versjonen raden hadde da den ble hentet. */
  function oppdater(ny, forrige) {
    // Har du lagret mens vi ventet, kan svaret være eldre enn raden
    if (sender || konflikt || slettet || soknad.versjon !== forrige) return;
    if (!ny) {
      if (!harUlagret()) fjern(); // ellers sier neste lagring fra at den er slettet
    } else if (ny.versjon !== soknad.versjon) {
      if (harUlagret()) visKonflikt();
      else visNy(ny);
    }
  }

  function fjern() {
    const haddeFokus = rad.contains(document.activeElement);
    rader.delete(rad);
    rad.remove();
    visAntall();
    if (haddeFokus) el("overskrift").focus();
  }

  /** Samler endringene og sender dem etter en pause. */
  function endre(endringer, pause) {
    Object.assign(venter, endringer);
    if (konflikt) return; // beskjeden blir stående, og et nytt forsøk ville fått samme svar
    beskjed.textContent = "";
    clearTimeout(tidtaker);
    tidtaker = setTimeout(send, pause);
  }

  /** Sender én endring om gangen, så et gammelt svar ikke kan overskrive et nytt. */
  async function send() {
    clearTimeout(tidtaker);
    if (sender || slettet || konflikt || !harNoeASende()) return;
    sender = true;
    beskjed.textContent = "Lagrer …";
    const lagret = {};
    while (harNoeASende() && !slettet) {
      const sendt = venter;
      venter = {};
      const endringer = fristErKlar() ? { ...sendt, frist: frist.value || null } : sendt;
      try {
        Object.assign(soknad, await kall("PATCH", sti, { ...endringer, versjon: soknad.versjon }));
      } catch (feil) {
        // Legg endringene tilbake. Det som er skrevet i mellomtiden, er nyere og vinner.
        // Fristen står fortsatt i feltet
        venter = { ...sendt, ...venter };
        sender = false;
        if (!slettet) visFeil(feil);
        return;
      }
      Object.assign(lagret, endringer);
      if (fristfeil.textContent) visFristfeil(); // knappen skal vise den fristen som nå er lagret
      byttHus();
    }
    sender = false;
    const uendret = !("frist" in lagret) && fristErEndret();
    beskjed.textContent = beskrivLagring(lagret) + (uendret ? " Fristen er ikke endret." : "");
    sorterSnart();
  }

  const status = lag("select", "");
  for (const [verdi, navn] of Object.entries(STATUSER)) status.add(new Option(navn, verdi));
  status.value = soknad.status;
  status.onchange = () => endre({ status: status.value }, 0);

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
    fjern();
    el("overskrift").focus();
  }
  visSlettknapp();

  const hvem = [soknad.arbeidsgiver, `Fra ${kildenavn(soknad.kilde)}`].filter(Boolean).join(" · ");
  const om = lag("div", "", lagTittel(soknad), lag("p", "hvem", hvem), lagFelt("Notat", notat), beskjed);
  const side = lag("div", "side", lagFelt("Status", status), lag("div", "", lagFelt("Frist", frist), fristfeil, fristknapp), sletting);
  const rad = lag("li", "jobb soknad", hus, om, side);
  rad.id = soknad.id;
  rader.set(rad, {
    soknad,
    plass: { ...soknad },
    harUlagret,
    oppdater,
  });
  return rad;
}

function visAntall() {
  const antall = el("liste").children.length;
  if (antall) {
    el("melding").hidden = true;
    visOverskrift(antall === 1 ? "1 søknad" : `${antall} søknader`, "Nærmeste frist øverst. Notatet lagres mens du skriver, og fristen når du går ut av feltet.");
    return;
  }
  visOverskrift("Ingen søknader ennå");
  visMelding("Listen er tom", "Trykk «Lagre» på en jobb, så kan du følge den her.", "Finn jobber", () => location.assign("./"));
}

// --- Henting ---

/** soknader.html#nav-1 går til søknaden. Nettleseren leter før listen er hentet, så vi gjør det selv. */
function visValgt() {
  const rad = el(decodeURIComponent(location.hash.slice(1)));
  if (!rader.has(rad)) return;
  rad.scrollIntoView({ block: "center" });
  rad.querySelector("h2 a").focus({ preventScroll: true });
}

let hentet = false; // listen er på skjermen

async function hent() {
  visOverskrift("Henter søknader …");
  visLasterader();
  try {
    const soknader = await kall("GET", "soknader");
    el("liste").replaceChildren(...soknader.sort(etterFrist).map(lagRad));
    hentet = true;
    visAntall();
    visValgt();
  } catch (feil) {
    console.error(feil);
    visHentefeil("Fikk ikke hentet søknadene", hent);
  }
}

/** Når fanen blir aktiv: henter det som er endret et annet sted. Rører ikke noe som er ulagret. */
async function oppdater() {
  if (!hentet) return;
  const forrige = new Map([...rader.values()].map(({ soknad }) => [soknad.id, soknad.versjon]));
  let soknader;
  try {
    soknader = await kall("GET", "soknader");
  } catch (feil) {
    console.error(feil); // ingen beskjed: versjonen sjekkes uansett når du lagrer
    return;
  }
  const nye = new Map(soknader.map((soknad) => [soknad.id, soknad]));
  for (const info of [...rader.values()]) {
    const { id } = info.soknad;
    if (forrige.has(id)) info.oppdater(nye.get(id), forrige.get(id));
    nye.delete(id);
  }
  // Resten er lagret et annet sted. De som var her da vi spurte, er slettet mens vi ventet
  for (const [id, soknad] of nye) if (!forrige.has(id)) settInn(lagRad(soknad));
  visAntall();
}

el("liste").addEventListener("focusout", sorterSnart);
window.addEventListener("pointerdown", () => {
  pekerNede = true;
});
for (const slippes of ["pointerup", "pointercancel"]) {
  window.addEventListener(slippes, () => {
    pekerNede = false;
    sorterSnart();
  });
}

// focus trengs også: Går du mellom to vinduer, kan begge være synlige hele tiden
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) oppdater();
});
window.addEventListener("focus", oppdater);

// Nettleseren spør før siden lukkes hvis noe ikke er lagret
window.addEventListener("beforeunload", (hendelse) => {
  if ([...rader.values()].some((info) => info.harUlagret())) hendelse.preventDefault();
});

hent();
