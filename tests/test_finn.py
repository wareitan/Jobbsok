from pathlib import Path

from jobbsok.duplikater import fjern_duplikater
from jobbsok.kilder import finn
from jobbsok.konfig import les_preferanser
from jobbsok.modell import Jobb
from jobbsok.tjeneste import finn_jobber

DEMO = Path(__file__).parent.parent / "demo" / "eksempel-preferanser.toml"


def test_felter_mappes_riktig():
    annonse = {"id": "7", "tittel": "Utvikler", "firma": "Eksempel AS", "sted": "Trondheim"}
    assert finn.parse([annonse]) == [
        Jobb(
            kilde="finn-demo",
            id="7",
            tittel="Utvikler",
            arbeidsgiver="Eksempel AS",
            sted="Trondheim",
            url="https://example.com/finn-demo/7",
        )
    ]


def test_alt_er_merket_som_demo():
    jobber = finn.hent()
    assert jobber
    assert {j.kilde for j in jobber} == {"finn-demo"}
    assert all(j.url.startswith("https://example.com/") for j in jobber)


def test_demodata_har_et_duplikat():
    assert [j.id for j in fjern_duplikater(finn.hent())] == ["1", "3", "4"]


def test_demodata_gjennom_hele_flyten():
    # 2 er et duplikat av 1, 3 har feil sted, og 4 får for få poeng
    preferanser = {
        "steder": ["Trondheim"],
        "min_poeng": 1,
        "poeng": {"utvikler": 4, "sommerjobb": 5, "senior": -6},
    }
    rangert = finn_jobber(preferanser, [finn])
    assert [(r.jobb.id, r.poeng) for r in rangert] == [("1", 9)]


def test_demoen_i_readme_stemmer():
    preferanser = les_preferanser(DEMO)
    assert [r.poeng for r in finn_jobber(preferanser)] == [9]
    preferanser["steder"] = []
    assert [r.poeng for r in finn_jobber(preferanser)] == [9, 7]
    del preferanser["min_poeng"]
    assert [r.poeng for r in finn_jobber(preferanser)] == [9, 7, -2]
