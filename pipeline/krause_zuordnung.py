"""Ordnet den Freitext "Baustelle" aus dem Krause-Stundennachweis einem Auftrag zu.

Reihenfolge:
  1. Manuelle Zuordnung des Kunden (config/krause_zuordnung_manuell.csv)
  2. Auftragsnummer steht im Text (FB-10010, 10034, FB 10034)
  3. "Lager" und ähnliches: Gemeinkosten, kein Auftrag
  4. Abgleich von Kunde, Ort und Auftragsart mit den ERP-Aufträgen.
     Übernommen wird nur ein eindeutiger Treffer. Bei mehreren Kandidaten
     wird nicht geraten, der Fall geht mit den Kandidaten in die Klärungsliste.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .bereinigung import normalisiere_auftragsnr, text

# Abkürzungen, die Herr Krause verwendet
SYNONYME = {
    "wiga": "wintergarten",
    "rolladen": "rollladen",
    "haustuer": "haustür",
    "fenster": "fenstertausch",
}
GEMEINKOSTEN_WOERTER = ("lager", "werkstatt", "büro", "buero")


@dataclass
class Zuordnung:
    zuordnung: str                 # auftrag | gemeinkosten | offen
    auftragsnr: str | None
    methode: str                   # manuell | nummer | gemeinkosten | text | keine
    kandidaten: list[str] = field(default_factory=list)


def _woerter(wert: str | None) -> set[str]:
    if not wert:
        return set()
    roh = wert.lower().replace("-", " ").replace(",", " ").split()
    return {SYNONYME.get(w, w) for w in roh}


def ordne_zu(baustelle: str | None, auftraege: dict[str, dict],
             manuell: dict[str, str] | None = None) -> Zuordnung:
    """auftraege: auftragsnr -> {'kunde', 'ort', 'auftragsart'}"""
    baustelle = text(baustelle)
    if baustelle is None:
        return Zuordnung("offen", None, "keine")

    # 1. Entscheidung des Kunden geht immer vor
    if manuell and baustelle.lower() in manuell:
        ziel = manuell[baustelle.lower()]
        if ziel.upper() == "GEMEINKOSTEN":
            return Zuordnung("gemeinkosten", None, "manuell")
        return Zuordnung("auftrag", ziel, "manuell")

    # 2. Auftragsnummer im Text
    nummer = normalisiere_auftragsnr(baustelle)
    if nummer:
        if nummer in auftraege:
            return Zuordnung("auftrag", nummer, "nummer")
        return Zuordnung("offen", None, "keine")

    # 3. Gemeinkosten
    woerter = _woerter(baustelle)
    if any(w.startswith(g) for w in woerter for g in GEMEINKOSTEN_WOERTER):
        return Zuordnung("gemeinkosten", None, "gemeinkosten")

    # 4. Textabgleich: jedes Wort der Baustelle muss im Auftrag vorkommen
    kandidaten = []
    for nr, a in auftraege.items():
        merkmale = _woerter(a["kunde"]) | _woerter(a["ort"]) | _woerter(a["auftragsart"])
        if woerter <= merkmale:
            kandidaten.append(nr)
    kandidaten.sort()
    if len(kandidaten) == 1:
        return Zuordnung("auftrag", kandidaten[0], "text", kandidaten)
    return Zuordnung("offen", None, "keine", kandidaten)
