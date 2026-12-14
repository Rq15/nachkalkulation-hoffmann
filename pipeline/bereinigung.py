"""Reine Bereinigungsfunktionen ohne Datenbank. Jede ist einzeln getestet.

Grundsatz: Was sich nicht sicher lesen lässt, wird zu None und landet in der
Klärungsliste. Es wird nie geraten.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation


def text(wert) -> str | None:
    """Leere Zellen und reine Leerzeichen werden zu None."""
    if wert is None:
        return None
    wert = str(wert).strip()
    return wert or None


def parse_datum(wert) -> date | None:
    """Liest 08.10.2026, 2026-10-08 und Excel-Datumswerte."""
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    wert = text(wert)
    if wert is None:
        return None
    wert = wert[:10]  # Excel-Datum als Text: "2026-10-15 00:00:00"
    for muster in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(wert, muster).date()
        except ValueError:
            pass
    return None


def parse_zahl(wert) -> Decimal | None:
    """Liest 8, 8,5, 8.5, '8h', -4 und Beträge wie 1770,14."""
    wert = text(wert)
    if wert is None:
        return None
    wert = wert.lower().replace("std", "").replace("h", "").replace(" ", "")
    if "," in wert:  # deutsches Format: Punkt = Tausender, Komma = Dezimal
        wert = wert.replace(".", "").replace(",", ".")
    try:
        return Decimal(wert)
    except InvalidOperation:
        return None


def parse_zeit(wert) -> time | None:
    wert = text(wert)
    if wert is None:
        return None
    try:
        return datetime.strptime(wert, "%H:%M").time()
    except ValueError:
        return None


_AUFTRAG = re.compile(r"(?<!\d)(\d{5})(?!\d)")


def normalisiere_auftragsnr(wert) -> str | None:
    """'10033', 'a-10010', ' A-10036 ', 'FB-10010', 'FB 10034' -> 'A-10033' usw.

    Gibt None zurück, wenn keine fünfstellige Auftragsnummer enthalten ist.
    Ob es den Auftrag wirklich gibt, wird später gegen das ERP geprüft.
    """
    wert = text(wert)
    if wert is None:
        return None
    treffer = _AUFTRAG.findall(wert)
    if len(treffer) != 1:
        return None
    return f"A-{treffer[0]}"


def dauer_stunden(beginn: time | None, ende: time | None) -> Decimal | None:
    """Zeitspanne zwischen Beginn und Ende in Stunden (ohne Pausenabzug)."""
    if beginn is None or ende is None:
        return None
    minuten = (ende.hour * 60 + ende.minute) - (beginn.hour * 60 + beginn.minute)
    return Decimal(minuten) / Decimal(60)


def ueberschneidet(b1: time | None, e1: time | None, b2: time | None, e2: time | None) -> bool:
    """True, wenn sich zwei Zeiträume am selben Tag überschneiden."""
    if None in (b1, e1, b2, e2):
        return False
    if b1 >= e1 or b2 >= e2:  # z. B. Korrekturbuchung 00:00 bis 00:00
        return False
    return b1 < e2 and b2 < e1
