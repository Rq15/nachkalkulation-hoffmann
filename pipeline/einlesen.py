"""Schritt 1: Dateien einer Lieferung unverändert in das Schema raw laden.

Hier wird nichts bereinigt und nichts verworfen. Jede Zeile behält ihre
Herkunft (Lieferung, Datei, Zeilennummer), damit sich jede Zahl im Ergebnis
bis zur Originalzeile zurückverfolgen lässt.
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import openpyxl

# Die Exporte kommen aus verschiedenen Systemen mit verschiedenen Kodierungen.
CSV_DATEIEN = {
    "erp_auftraege.csv": ("raw.erp_auftraege", "cp1252"),
    "monteure.csv": ("raw.monteure", "utf-8-sig"),
    "zeiterfassung_export.csv": ("raw.zeiterfassung", "cp1252"),
}
KRAUSE_DATEI = "krause_stundennachweis.xlsx"
KRAUSE_SPALTEN = ["Datum", "Mitarbeiter", "Pers.-Nr.", "Baustelle", "Stunden", "Bemerkung"]


def lies_csv(pfad: Path, kodierung: str) -> list[list[str]]:
    """Gibt die Datenzeilen zurück (ohne Kopfzeile). Trennzeichen ist Semikolon."""
    with open(pfad, encoding=kodierung, newline="") as f:
        zeilen = list(csv.reader(f, delimiter=";"))
    return zeilen[1:]


def lies_krause(pfad: Path) -> list[tuple]:
    """Liest alle Monatsblätter. Titelzeilen und Summenzeile werden übersprungen.

    Rückgabe: (blatt, excel_zeile, datum, mitarbeiter, pers_nr, baustelle, stunden, bemerkung)
    """
    ergebnis = []
    mappe = openpyxl.load_workbook(pfad, data_only=False)
    for blatt in mappe.worksheets:
        kopf_gefunden = False
        for nr, zeile in enumerate(blatt.iter_rows(values_only=True), start=1):
            werte = list(zeile[:6]) + [None] * (6 - len(zeile[:6]))
            if not kopf_gefunden:
                kopf_gefunden = [str(w).strip() if w else "" for w in werte] == KRAUSE_SPALTEN
                continue
            if all(w is None for w in werte):
                continue
            if str(werte[0]).strip().lower() == "summe":
                continue
            ergebnis.append((blatt.title, nr, *[None if w is None else str(w) for w in werte]))
        if not kopf_gefunden:
            raise ValueError(f"{pfad.name}, Blatt {blatt.title}: Kopfzeile nicht gefunden")
    return ergebnis


def lade_lieferung(conn, ordner: Path, stichtag: date) -> int:
    """Lädt einen Lieferordner. Ein erneuter Lauf mit demselben Stichtag
    ersetzt die Rohdaten dieser Lieferung, es entsteht nichts doppelt."""
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO raw.lieferung (stichtag, ordner) VALUES (%s, %s) "
            "ON CONFLICT (stichtag) DO UPDATE SET ordner = EXCLUDED.ordner, geladen_am = now() "
            "RETURNING lieferung_id",
            (stichtag, str(ordner)),
        )
        lieferung_id = cur.fetchone()[0]
        for tabelle in ("raw.erp_auftraege", "raw.monteure", "raw.zeiterfassung", "raw.krause_stunden"):
            cur.execute(f"DELETE FROM {tabelle} WHERE lieferung_id = %s", (lieferung_id,))

        for datei, (tabelle, kodierung) in CSV_DATEIEN.items():
            pfad = ordner / datei
            if not pfad.exists():
                print(f"  Hinweis: {datei} fehlt in {ordner}")
                continue
            zeilen = lies_csv(pfad, kodierung)
            for nr, zeile in enumerate(zeilen, start=2):  # Zeile 1 ist die Kopfzeile
                zeile = (zeile + [None] * 8)[:8]
                cur.execute(
                    f"INSERT INTO {tabelle} VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (lieferung_id, nr, *zeile),
                )
            print(f"  {datei}: {len(zeilen)} Zeilen")

        pfad = ordner / KRAUSE_DATEI
        if pfad.exists():
            zeilen = lies_krause(pfad)
            for zeile in zeilen:
                cur.execute(
                    "INSERT INTO raw.krause_stunden VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (lieferung_id, *zeile),
                )
            print(f"  {KRAUSE_DATEI}: {len(zeilen)} Zeilen")
    return lieferung_id
