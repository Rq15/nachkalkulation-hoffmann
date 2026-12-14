"""Ende-zu-Ende-Test gegen eine echte PostgreSQL mit den beiden Beispiel-Lieferungen.

Läuft nur, wenn TEST_DATABASE_URL gesetzt ist, z. B.
  TEST_DATABASE_URL=postgresql://postgres:hoffmann@localhost:5432/hoffmann_test pytest
Achtung: Die Schemas raw, core und mart dieser Datenbank werden neu aufgebaut.
"""
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from pipeline.__main__ import laden

WURZEL = Path(__file__).resolve().parent.parent
URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL nicht gesetzt")

L1 = (WURZEL / "data" / "lieferung_1", date(2026, 12, 1))
L2 = (WURZEL / "data" / "lieferung_2", date(2026, 12, 10))


@pytest.fixture()
def conn():
    with psycopg.connect(URL) as c:
        c.execute("DROP SCHEMA IF EXISTS raw, core, mart CASCADE")
        yield c


def ergebnis(c):
    return c.execute("SELECT * FROM mart.nachkalkulation_auftrag_monat ORDER BY 1, monat").fetchall()


def wert(c, sql):
    return c.execute(sql).fetchone()[0]


def test_jede_rohzeile_hat_genau_einen_status(conn):
    laden(conn, *L1)
    laden(conn, *L2)
    assert wert(conn, "SELECT count(*) FROM raw.zeiterfassung") == 158 + 17
    assert wert(conn, "SELECT count(*) FROM core.zeitbuchung WHERE quelle = 'intern'") == 158 + 17


def test_erneutes_laden_aendert_nichts(conn):
    laden(conn, *L1)
    laden(conn, *L2)
    vorher = ergebnis(conn)
    laden(conn, *L2)
    laden(conn, *L1)          # auch in anderer Reihenfolge
    assert ergebnis(conn) == vorher


def test_duplikate_zaehlen_einmal(conn):
    laden(conn, *L1)
    assert wert(conn, "SELECT count(*) FROM core.zeitbuchung WHERE status = 'duplikat'") == 14


def test_korrektur_aus_zweiter_lieferung_ersetzt_alte_buchung(conn):
    laden(conn, *L1)
    laden(conn, *L2)
    stunden = conn.execute(
        "SELECT status, stunden FROM core.zeitbuchung WHERE person = 'P-102' "
        "AND datum = '2026-11-12' AND auftragsnr = 'A-10029' ORDER BY status").fetchall()
    assert stunden == [("ersetzt", Decimal("8.00")), ("gueltig", Decimal("5.50"))]


def test_stundensatz_gilt_zum_buchungstag(conn):
    laden(conn, *L1)
    laden(conn, *L2)
    saetze = conn.execute(
        "SELECT DISTINCT date_trunc('month', datum)::date, kostensatz FROM core.zeitbuchung "
        "WHERE person = 'P-102' AND status = 'gueltig' ORDER BY 1").fetchall()
    assert saetze == [(date(2026, 10, 1), Decimal("52.00")), (date(2026, 11, 1), Decimal("55.00"))]
    krause = conn.execute(
        "SELECT DISTINCT date_trunc('month', datum)::date, kostensatz FROM core.zeitbuchung "
        "WHERE quelle = 'krause' ORDER BY 1").fetchall()
    assert [k[1] for k in krause] == [Decimal("62.00"), Decimal("62.00"), Decimal("64.00")]


def test_krause_gilt_nur_die_neueste_datei(conn):
    laden(conn, *L1)
    laden(conn, *L2)
    assert wert(conn, "SELECT count(*) FROM core.zeitbuchung WHERE quelle = 'krause'") == 26
    assert wert(conn, "SELECT stunden FROM core.zeitbuchung WHERE quelle = 'krause' "
                      "AND person = 'KR-01' AND datum = '2026-11-20'") == Decimal("6.00")


def test_stornierter_auftrag_zeigt_kosten_ohne_erloes(conn):
    laden(conn, *L1)
    laden(conn, *L2)
    erloes, db = conn.execute(
        "SELECT erloes, deckungsbeitrag FROM mart.nachkalkulation_auftrag "
        "WHERE auftragsnr = 'A-10013'").fetchone()
    assert erloes == 0 and db < 0


def test_summe_im_ergebnis_stimmt_mit_gueltigen_buchungen_ueberein(conn):
    laden(conn, *L1)
    laden(conn, *L2)
    assert wert(conn, "SELECT sum(ist_stunden) FROM mart.nachkalkulation_auftrag_monat") == \
           wert(conn, "SELECT sum(stunden) FROM core.zeitbuchung WHERE status = 'gueltig'")
    assert wert(conn, "SELECT sum(kosten) FROM mart.nachkalkulation_auftrag") == \
           wert(conn, "SELECT sum(kosten) FROM core.zeitbuchung WHERE status = 'gueltig'")
