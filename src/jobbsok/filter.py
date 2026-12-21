from jobbsok.modell import Jobb


def filtrer(jobber: list[Jobb], preferanser: dict) -> list[Jobb]:
    """Beholder jobbene som passer preferansene (sted, utelukk_ord osv.)."""
    steder = [s.lower() for s in preferanser.get("steder", [])]
    utelukk_ord = [o.lower() for o in preferanser.get("utelukk_ord", [])]

    resultat = []
    for jobb in jobber:
        # Er steder satt, må jobben ligge på ett av dem
        if steder and jobb.sted.lower() not in steder:
            continue
        # Hopp over jobber med et utelukket ord i tittelen
        tittel = jobb.tittel.lower()
        if any(ord in tittel for ord in utelukk_ord):
            continue
        resultat.append(jobb)
    return resultat
