"""Kommandozeile der Nachkalkulation.

  python -m pipeline laden data/lieferung_1 --stichtag 2026-12-01
  python -m pipeline laden data/lieferung_2 --stichtag 2026-12-10
  python -m pipeline export
  python -m pipeline demo        # beide Beispiel-Lieferungen laden und exportieren

Die Datenbank kommt aus der Umgebungsvariable DATABASE_URL.
"""
from __future__ import annotations

import argparse
import csv
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import psycopg

from .aufbau import Aufbau
from .einlesen import lade_lieferung

WURZEL = Path(__file__).resolve().parent.parent
STANDARD_DB = "postgresql://postgres:hoffmann@localhost:5432/hoffmann"

EXPORTE = {
    "nachkalkulation_auftrag_monat.csv":
        "SELECT * FROM mart.nachkalkulation_auftrag_monat ORDER BY auftragsnr, monat",
    "nachkalkulation_auftrag.csv":
        "SELECT * FROM mart.nachkalkulation_auftrag ORDER BY deckungsbeitrag NULLS LAST, auftragsnr",
    "klaerungsliste.csv":
        "SELECT * FROM mart.klaerungsliste ORDER BY schwere DESC, regel, befund_id",
    "abstimmung.csv":
        "SELECT * FROM mart.abstimmung ORDER BY quelle, status",
}


def verbinde():
    return psycopg.connect(os.environ.get("DATABASE_URL", STANDARD_DB))


def schema_anlegen(conn):
    for datei in ("01_schema.sql", "02_mart.sql"):
        conn.execute((WURZEL / "sql" / datei).read_text(encoding="utf-8"))


def laden(conn, ordner: Path, stichtag: date):
    """Eine Lieferung laden und danach core neu aufbauen. Alles in einer
    Transaktion: Schlägt etwas fehl, bleibt der vorherige Stand erhalten."""
    print(f"Lade {ordner} (Stichtag {stichtag})")
    schema_anlegen(conn)
    lade_lieferung(conn, ordner, stichtag)
    buchungen, befunde = Aufbau(conn, WURZEL / "config").lauf()
    conn.commit()
    print(f"  core neu aufgebaut: {buchungen} Buchungszeilen, {befunde} Prüfbefunde")


def _deutsch(wert):
    """Zahlen mit Komma, damit Excel die CSV direkt richtig öffnet."""
    if isinstance(wert, Decimal):
        return f"{wert:.2f}".replace(".", ",")
    if isinstance(wert, bool):
        return "ja" if wert else "nein"
    return "" if wert is None else wert


def export(conn, ziel: Path):
    ziel.mkdir(exist_ok=True)
    for datei, sql in EXPORTE.items():
        with conn.cursor() as cur:
            cur.execute(sql)
            kopf = [s.name for s in cur.description]
            zeilen = cur.fetchall()
        with open(ziel / datei, "w", encoding="utf-8-sig", newline="") as f:
            schreiber = csv.writer(f, delimiter=";")
            schreiber.writerow(kopf)
            schreiber.writerows([[_deutsch(w) for w in z] for z in zeilen])
        print(f"  {ziel.name}/{datei}: {len(zeilen)} Zeilen")


def main():
    parser = argparse.ArgumentParser(prog="pipeline", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    befehle = parser.add_subparsers(dest="befehl", required=True)
    p = befehle.add_parser("laden", help="eine Lieferung laden")
    p.add_argument("ordner", type=Path)
    p.add_argument("--stichtag", type=date.fromisoformat, required=True,
                   help="Exportdatum der Lieferung, z. B. 2026-12-01")
    befehle.add_parser("export", help="Auswertungen als CSV nach ergebnis/ schreiben")
    befehle.add_parser("demo", help="beide Beispiel-Lieferungen laden und exportieren")
    args = parser.parse_args()

    with verbinde() as conn:
        if args.befehl == "laden":
            laden(conn, args.ordner, args.stichtag)
        elif args.befehl == "export":
            export(conn, WURZEL / "ergebnis")
        elif args.befehl == "demo":
            laden(conn, WURZEL / "data" / "lieferung_1", date(2026, 12, 1))
            laden(conn, WURZEL / "data" / "lieferung_2", date(2026, 12, 10))
            export(conn, WURZEL / "ergebnis")


if __name__ == "__main__":
    main()
