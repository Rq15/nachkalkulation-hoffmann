from datetime import date, datetime, time
from decimal import Decimal

from pipeline.bereinigung import (dauer_stunden, normalisiere_auftragsnr, parse_datum,
                                  parse_zahl, parse_zeit, ueberschneidet)


def test_datum_in_beiden_formaten():
    assert parse_datum("08.10.2026") == date(2026, 10, 8)
    assert parse_datum("2026-10-22") == date(2026, 10, 22)
    assert parse_datum(datetime(2026, 11, 3)) == date(2026, 11, 3)
    assert parse_datum("2026-10-15 00:00:00") == date(2026, 10, 15)   # Excel-Datum als Text


def test_datum_unlesbar_wird_none():
    assert parse_datum("") is None
    assert parse_datum(None) is None
    assert parse_datum("31.02.2026") is None


def test_stunden_schreibweisen():
    assert parse_zahl("8") == Decimal("8")
    assert parse_zahl("8,5") == Decimal("8.5")
    assert parse_zahl("8.5") == Decimal("8.5")
    assert parse_zahl("8h") == Decimal("8")
    assert parse_zahl("-4") == Decimal("-4")
    assert parse_zahl("1770,14") == Decimal("1770.14")
    assert parse_zahl("1.770,14") == Decimal("1770.14")
    assert parse_zahl("acht") is None


def test_auftragsnummer_wird_vereinheitlicht():
    for roh in ("A-10033", "10033", "a-10033", " A-10033 ", "FB-10033", "FB 10033"):
        assert normalisiere_auftragsnr(roh) == "A-10033"
    assert normalisiere_auftragsnr("Kessler Mainz") is None
    assert normalisiere_auftragsnr("") is None


def test_dauer_und_ueberschneidung():
    assert dauer_stunden(parse_zeit("07:00"), parse_zeit("15:30")) == Decimal("8.5")
    assert ueberschneidet(time(7), time(11), time(10), time(14))
    assert not ueberschneidet(time(7), time(11), time(11), time(14))
    # Korrekturbuchung 00:00 bis 00:00 überschneidet sich mit nichts
    assert not ueberschneidet(time(0), time(0), time(7), time(8))
