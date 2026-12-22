from jobbsok import ordtreff
from jobbsok.modell import Jobb


def _steder(sted: str) -> set[str]:
    """Deler opp flere steder i ett felt: "Oslo, Trondheim" -> {"oslo", "trondheim"}."""
    return {del_.strip().lower() for del_ in sted.split(",")}


def filtrer(jobber: list[Jobb], preferanser: dict) -> list[Jobb]:
    """Beholder jobbene som passer preferansene (sted, utelukk_ord osv.)."""
    steder = {s.lower() for s in preferanser.get("steder", [])}
    utelukk_ord = preferanser.get("utelukk_ord", [])

    resultat = []
    for jobb in jobber:
        # Er steder satt, må jobben ligge på minst ett av dem
        if steder and steder.isdisjoint(_steder(jobb.sted)):
            continue
        # Hopp over jobber med et utelukket ord i tittelen
        if any(ordtreff.finn(ord_, jobb.tittel) for ord_ in utelukk_ord):
            continue
        resultat.append(jobb)
    return resultat
