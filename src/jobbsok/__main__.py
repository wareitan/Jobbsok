"""Inngangspunkt: python -m jobbsok"""

import logging
import sys

from jobbsok.konfig import les_preferanser
from jobbsok.tjeneste import finn_jobber


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    # Windows kan mangle tegn (f.eks. emoji) når utskriften sendes til fil
    sys.stdout.reconfigure(errors="replace")

    jobber = finn_jobber(les_preferanser())
    for rangert in jobber:
        jobb = rangert.jobb
        print(jobb.tittel)
        print(f"  {rangert.forklaring()}")
        print(f"  {jobb.type or 'ukjent type'}, frist {jobb.frist or 'ikke oppgitt'}")
        print(f"  {jobb.arbeidsgiver}, {jobb.sted} [{jobb.kilde}]\n  {jobb.url}\n")
    print(f"Fant {len(jobber)} jobber")


if __name__ == "__main__":
    main()
