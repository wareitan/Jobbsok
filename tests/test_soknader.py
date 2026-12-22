import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from jobbsok.modell import EndretImens, Jobb
from jobbsok.soknader import (
    STATUSER,
    Soknad,
    endre,
    finn_lignende,
    hent,
    hent_alle,
    lagre,
    slett,
)


@pytest.fixture
def sti(tmp_path) -> Path:
    """En egen database per test. Mappen finnes ikke, akkurat som data/ etter git clone."""
    return tmp_path / "data" / "test.db"


def lag_jobb(id_: str = "1", kilde: str = "nav", **felter) -> Jobb:
    standard = {
        "tittel": "Sommerstudent",
        "arbeidsgiver": "Firma",
        "sted": "Trondheim",
        "url": "https://example.com/1",
    }
    return Jobb(kilde=kilde, id=id_, **(standard | felter))


def test_lagret_jobb_kan_hentes(sti):
    assert lagre(lag_jobb(frist="2027-01-15"), sti) is True

    assert hent("nav", "1", sti) == Soknad(
        kilde="nav",
        jobb_id="1",
        tittel="Sommerstudent",
        arbeidsgiver="Firma",
        url="https://example.com/1",
        frist="2027-01-15",
        status="lagret",
        notat="",
        sted="Trondheim",
    )


def test_tom_database(sti):
    assert hent_alle(sti) == []
    assert hent("nav", "1", sti) is None


def test_samme_jobb_lagres_bare_en_gang(sti):
    lagre(lag_jobb(), sti)
    endre("nav", "1", status="søkt", notat="Sendt mandag", sti=sti)

    assert lagre(lag_jobb(tittel="Ny tittel"), sti) is False

    [soknad] = hent_alle(sti)
    assert (soknad.tittel, soknad.status, soknad.notat) == (
        "Sommerstudent",
        "søkt",
        "Sendt mandag",
    )


def test_samme_id_hos_to_kilder_er_to_soknader(sti):
    assert lagre(lag_jobb(kilde="nav"), sti)
    assert lagre(lag_jobb(kilde="tihlde"), sti)

    assert len(hent_alle(sti)) == 2


def test_naermeste_frist_kommer_forst_og_ukjent_frist_sist(sti):
    lagre(lag_jobb("uten"), sti)
    lagre(lag_jobb("sen", frist="2027-02-01"), sti)
    lagre(lag_jobb("tidlig", frist="2027-01-15"), sti)

    assert [s.jobb_id for s in hent_alle(sti)] == ["tidlig", "sen", "uten"]


def test_endre_ett_felt_beholder_resten(sti):
    lagre(lag_jobb(frist="2027-01-15"), sti)
    endre("nav", "1", notat="Ring Kari", sti=sti)

    assert endre("nav", "1", status="intervju", sti=sti)

    soknad = hent("nav", "1", sti)
    assert (soknad.status, soknad.notat, soknad.frist) == ("intervju", "Ring Kari", "2027-01-15")


def test_endre_rorer_ikke_andre_soknader(sti):
    lagre(lag_jobb("1"), sti)
    lagre(lag_jobb("2"), sti)

    endre("nav", "1", status="avslag", sti=sti)

    assert hent("nav", "2", sti).status == "lagret"


def test_frist_kan_legges_til_for_hand(sti):
    lagre(lag_jobb(), sti)  # NAV oppgir ikke frist

    endre("nav", "1", frist="2027-01-20", sti=sti)

    assert hent("nav", "1", sti).frist == "2027-01-20"


def test_tom_tekst_fjerner_notat_og_frist(sti):
    lagre(lag_jobb(frist="2027-01-15"), sti)
    endre("nav", "1", notat="Utdatert", sti=sti)

    endre("nav", "1", notat="", frist="", sti=sti)

    soknad = hent("nav", "1", sti)
    assert (soknad.notat, soknad.frist) == ("", None)


@pytest.mark.parametrize("status", STATUSER)
def test_alle_gyldige_statuser_godtas(sti, status):
    lagre(lag_jobb(), sti)

    endre("nav", "1", status=status, sti=sti)

    assert hent("nav", "1", sti).status == status


@pytest.mark.parametrize("status", ["ukjent", "Søkt", ""])
def test_ugyldig_status_avvises(sti, status):
    lagre(lag_jobb(), sti)

    with pytest.raises(ValueError, match="Ugyldig status"):
        endre("nav", "1", status=status, sti=sti)

    assert hent("nav", "1", sti).status == "lagret"


@pytest.mark.parametrize("frist", ["snart", "15.01.2027", "20270115", "2027-02-30"])
def test_ugyldig_frist_avvises(sti, frist):
    lagre(lag_jobb(), sti)

    with pytest.raises(ValueError, match="Ugyldig frist"):
        endre("nav", "1", frist=frist, sti=sti)
    with pytest.raises(ValueError, match="Ugyldig frist"):
        lagre(lag_jobb("2", frist=frist), sti)

    [soknad] = hent_alle(sti)
    assert soknad.frist is None


def test_slett_fjerner_bare_den_ene(sti):
    lagre(lag_jobb("1"), sti)
    lagre(lag_jobb("2"), sti)

    assert slett("nav", "1", sti) is True

    assert [s.jobb_id for s in hent_alle(sti)] == ["2"]


def test_ukjent_soknad_kan_ikke_endres_eller_slettes(sti):
    assert endre("nav", "finnes-ikke", status="søkt", sti=sti) is None
    assert slett("nav", "finnes-ikke", sti) is False


def test_sql_i_teksten_lagres_som_vanlig_tekst(sti):
    farlig = "'); DROP TABLE soknader; --"
    lagre(lag_jobb(tittel=farlig), sti)

    endre("nav", "1", notat=farlig, sti=sti)

    soknad = hent("nav", "1", sti)
    assert (soknad.tittel, soknad.notat) == (farlig, farlig)


def test_bare_avtalte_felter_lagres(sti):
    """Nye kolonner må være et bevisst valg, på grunn av NAVs vilkår."""
    lagre(lag_jobb(), sti)

    kobling = sqlite3.connect(sti)
    kolonner = [rad[1] for rad in kobling.execute("PRAGMA table_info(soknader)")]
    kobling.close()

    assert kolonner == [
        "kilde",
        "jobb_id",
        "tittel",
        "arbeidsgiver",
        "url",
        "frist",
        "status",
        "notat",
        "sted",
    ]


def test_gammel_versjon_overskriver_ikke(sti):
    lagre(lag_jobb(), sti)
    gammel = hent("nav", "1", sti).versjon
    endre("nav", "1", notat="Intervju mandag", versjon=gammel, sti=sti)

    # Også når det er et annet felt som endres. Ingenting slås sammen automatisk
    for endring in ({"notat": "Ring Kari"}, {"status": "søkt"}, {"frist": "2027-01-15"}):
        with pytest.raises(EndretImens):
            endre("nav", "1", **endring, versjon=gammel, sti=sti)

    soknad = hent("nav", "1", sti)
    assert (soknad.notat, soknad.status, soknad.frist) == ("Intervju mandag", "lagret", None)


def test_endring_gir_soknaden_med_ny_versjon(sti):
    lagre(lag_jobb(), sti)
    versjoner = [hent("nav", "1", sti).versjon]
    for endring in ({"notat": "Hei"}, {"status": "søkt"}, {"frist": "2027-01-15"}):
        soknad = endre("nav", "1", **endring, versjon=versjoner[-1], sti=sti)
        assert soknad == hent("nav", "1", sti)
        versjoner.append(soknad.versjon)
    assert len(set(versjoner)) == 4


def test_samme_lagring_to_ganger_er_ingen_konflikt(sti):
    # Skjer når lagringen gikk bra, men svaret ble borte
    lagre(lag_jobb(), sti)
    gammel = hent("nav", "1", sti).versjon
    for _ in range(2):
        assert endre("nav", "1", notat="Hei", versjon=gammel, sti=sti).notat == "Hei"


def test_bare_en_av_flere_samtidige_lagringer_vinner(sti):
    lagre(lag_jobb(), sti)
    versjon = hent("nav", "1", sti).versjon

    def forsok(notat: str) -> str | None:
        try:
            return endre("nav", "1", notat=notat, versjon=versjon, sti=sti).notat
        except EndretImens:
            return None

    with ThreadPoolExecutor() as trader:
        lagret = [n for n in trader.map(forsok, [f"Notat {i}" for i in range(8)]) if n]
    assert lagret == [hent("nav", "1", sti).notat]


@pytest.fixture
def gammel_database(sti) -> Path:
    """En database fra før stedet ble lagret, med én søknad."""
    sti.parent.mkdir()
    kobling = sqlite3.connect(sti)
    kobling.executescript("""
        CREATE TABLE soknader (
            kilde TEXT NOT NULL, jobb_id TEXT NOT NULL, tittel TEXT NOT NULL,
            arbeidsgiver TEXT NOT NULL, url TEXT NOT NULL, frist TEXT,
            status TEXT NOT NULL DEFAULT 'lagret', notat TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (kilde, jobb_id)
        );
        INSERT INTO soknader VALUES (
            'nav', '1', 'Sommerstudent', 'Firma', 'https://example.com/1', '2027-01-15',
            'intervju', 'Intervju mandag'
        );
    """)
    kobling.close()
    return sti


def test_gammel_database_oppgraderes_uten_a_miste_noe(gammel_database):
    [soknad] = hent_alle(gammel_database)
    assert (soknad.status, soknad.notat, soknad.frist, soknad.sted) == (
        "intervju",
        "Intervju mandag",
        "2027-01-15",
        None,
    )
    assert endre("nav", "1", notat="Ferdig", sti=gammel_database).notat == "Ferdig"
    assert lagre(lag_jobb("2"), gammel_database)
    assert hent("nav", "2", gammel_database).sted == "Trondheim"


def test_flere_kall_kan_oppgradere_samtidig(gammel_database):
    # Nettsiden kan spørre flere ganger idet API-et starter
    with ThreadPoolExecutor() as trader:
        svar = list(trader.map(lambda _: len(hent_alle(gammel_database)), range(8)))
    assert svar == [1] * 8


@pytest.mark.parametrize(
    ("felter", "forventet"),
    [
        ({}, True),
        ({"tittel": "Sommerstudent 2027", "arbeidsgiver": "Firma AS"}, True),
        ({"sted": "Oslo"}, False),
        ({"arbeidsgiver": "Annet firma"}, False),
        ({"tittel": "Sommerstudent i Oslo"}, False),
    ],
)
def test_finner_samme_jobb_fra_en_annen_kilde(sti, felter, forventet):
    lagre(lag_jobb("1", kilde="nav"), sti)
    lignende = finn_lignende(lag_jobb("99", kilde="jobbnorge", **felter), sti)
    assert lignende == (hent("nav", "1", sti) if forventet else None)


def test_annet_arstall_er_en_annen_jobb(sti):
    lagre(lag_jobb(tittel="Sommerstudent 2027"), sti)
    assert finn_lignende(lag_jobb("2", tittel="Sommerstudent 2028"), sti) is None
    assert finn_lignende(lag_jobb("2", tittel="Sommerstudent 2027"), sti)


def test_soknaden_ligner_ikke_pa_seg_selv(sti):
    lagre(lag_jobb(), sti)
    assert finn_lignende(lag_jobb(), sti) is None


def test_uten_lagret_sted_avgjor_arbeidsgiver_og_tittel(gammel_database):
    assert finn_lignende(lag_jobb("2", sted="Oslo"), gammel_database)
    assert finn_lignende(lag_jobb("2", tittel="Kokk"), gammel_database) is None
