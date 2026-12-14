"""Schritt 2: Aus den Rohdaten (raw) die bereinigten Daten (core) aufbauen.

core wird bei jedem Lauf vollständig neu aus raw berechnet. Die Lieferungen
werden dabei in der Reihenfolge ihres Stichtags abgespielt. Das Ergebnis hängt
also nur von den Rohdaten ab, nicht davon, wie oft oder in welcher Reihenfolge
geladen wurde.

Die fachlichen Regeln stehen alle in dieser Datei und sind im README als
Annahmen beschrieben.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from .bereinigung import (dauer_stunden, normalisiere_auftragsnr, parse_datum,
                          parse_zahl, parse_zeit, text, ueberschneidet)
from .krause_zuordnung import ordne_zu

MAX_STUNDEN_PRO_BUCHUNG = Decimal(12)   # darüber gilt eine Buchung als unplausibel
KRAUSE = "KRAUSE"
MONATE = {"januar": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6, "juli": 7,
          "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12}


class Aufbau:
    def __init__(self, conn, config_ordner: Path):
        self.conn = conn
        self.config = config_ordner
        self.buchungen: list[dict] = []
        self.befunde: list[dict] = []
        self.auftraege: dict[str, dict] = {}      # aktueller Stand je Auftrag
        self.monteure: dict[str, dict] = {}
        self.saetze: dict[str, list[tuple[date, Decimal]]] = defaultdict(list)

    # ------------------------------------------------------------ Helfer
    def _abfrage(self, sql, parameter=()):
        with self.conn.cursor() as cur:
            cur.execute(sql, parameter)
            spalten = [s.name for s in cur.description]
            return [dict(zip(spalten, zeile)) for zeile in cur.fetchall()]

    def befund(self, schwere, regel, beschreibung, buchung=None, auftragsnr=None, herkunft=None):
        self.befunde.append({
            "befund_id": len(self.befunde) + 1, "schwere": schwere, "regel": regel,
            "buchung_id": buchung["buchung_id"] if buchung else None,
            "auftragsnr": auftragsnr, "herkunft": herkunft, "beschreibung": beschreibung,
        })

    def neue_buchung(self, **felder) -> dict:
        b = {"buchung_id": len(self.buchungen) + 1, "beginn": None, "ende": None,
             "taetigkeit": None, "kommentar": None, "person_name": None,
             "kostensatz": None, "kosten": None, "status": "gueltig",
             "ersetzt_durch": None, **felder}
        self.buchungen.append(b)
        return b

    def satz_am(self, ressource: str, tag: date | None) -> Decimal | None:
        """Stundensatz, der am Buchungstag gültig war."""
        if tag is None:
            return None
        gueltig = [satz for ab, satz in sorted(self.saetze.get(ressource, [])) if ab <= tag]
        return gueltig[-1] if gueltig else None

    def durchschnittssatz_intern(self, tag: date) -> Decimal | None:
        saetze = [s for p in self.monteure if (s := self.satz_am(p, tag)) is not None]
        return (sum(saetze) / len(saetze)).quantize(Decimal("0.01")) if saetze else None

    # ---------------------------------------------------------- Aufträge
    def baue_auftraege(self, lieferungen):
        versionen = []
        offen: dict[str, dict] = {}
        for lief in lieferungen:
            zeilen = self._abfrage(
                "SELECT * FROM raw.erp_auftraege WHERE lieferung_id = %s ORDER BY zeile",
                (lief["lieferung_id"],))
            for z in zeilen:
                nr = normalisiere_auftragsnr(z["auftragsnr"]) or text(z["auftragsnr"])
                neu = {
                    "auftragsnr": nr, "gueltig_ab": lief["stichtag"], "gueltig_bis": None,
                    "kunde": text(z["kunde"]), "ort": text(z["ort"]),
                    "auftragsart": text(z["auftragsart"]),
                    "plandatum": parse_datum(z["plandatum"]),
                    "sollstunden": parse_zahl(z["sollstunden"]),
                    "auftragswert": parse_zahl(z["auftragswert_eur"]),
                    "status": text(z["status"]),
                }
                alt = offen.get(nr)
                if alt is None:
                    versionen.append(neu)
                    offen[nr] = neu
                    continue
                felder = ["kunde", "ort", "auftragsart", "plandatum", "sollstunden",
                          "auftragswert", "status"]
                geaendert = [f for f in felder if alt[f] != neu[f]]
                if geaendert:
                    alt["gueltig_bis"] = lief["stichtag"]
                    versionen.append(neu)
                    offen[nr] = neu
                    for f in geaendert:
                        if f in ("sollstunden", "auftragswert"):
                            self.befund("hinweis", "AUFTRAG_GEAENDERT",
                                        f"{f} wurde im ERP nachträglich geändert: {alt[f]} -> {neu[f]} "
                                        f"(Lieferung {lief['stichtag']}). Gerechnet wird mit dem neuen Wert.",
                                        auftragsnr=nr)
        self.auftraege = offen
        with self.conn.cursor() as cur:
            for v in versionen:
                cur.execute(
                    "INSERT INTO core.auftrag_version VALUES (%(auftragsnr)s, %(gueltig_ab)s, "
                    "%(gueltig_bis)s, %(kunde)s, %(ort)s, %(auftragsart)s, %(plandatum)s, "
                    "%(sollstunden)s, %(auftragswert)s, %(status)s)", v)
        for nr, a in offen.items():
            if not a["sollstunden"]:
                self.befund("klaerung", "SOLLSTUNDEN_FEHLEN",
                            "Auftrag hat 0 Sollstunden. Ein Soll-Ist-Vergleich ist nicht möglich.",
                            auftragsnr=nr)

    # ---------------------------------------------- Monteure und Sätze
    def baue_monteure(self, lieferungen):
        for lief in lieferungen:
            zeilen = self._abfrage(
                "SELECT * FROM raw.monteure WHERE lieferung_id = %s ORDER BY zeile",
                (lief["lieferung_id"],))
            for z in zeilen:
                nr = text(z["personalnr"])
                self.monteure[nr] = {          # spätere Lieferung überschreibt Stammdaten
                    "personalnr": nr, "vorname": text(z["vorname"]), "nachname": text(z["nachname"]),
                    "eintritt": parse_datum(z["eintritt"]), "austritt": parse_datum(z["austritt"]),
                    "team": text(z["team"]),
                }
                ab, satz = parse_datum(z["satz_gueltig_ab"]), parse_zahl(z["stundensatz_intern"])
                if ab and satz is not None:    # Sätze werden gesammelt, nicht überschrieben
                    self.saetze[nr] = [s for s in self.saetze[nr] if s[0] != ab] + [(ab, satz)]

        with open(self.config / "krause_saetze.csv", encoding="utf-8", newline="") as f:
            for z in csv.DictReader(f, delimiter=";"):
                self.saetze[KRAUSE].append((parse_datum(z["gueltig_ab"]), parse_zahl(z["satz"])))

        with self.conn.cursor() as cur:
            for m in self.monteure.values():
                cur.execute("INSERT INTO core.monteur VALUES (%(personalnr)s, %(vorname)s, "
                            "%(nachname)s, %(eintritt)s, %(austritt)s, %(team)s)", m)
            for ressource, liste in self.saetze.items():
                for ab, satz in liste:
                    cur.execute("INSERT INTO core.stundensatz VALUES (%s, %s, %s)",
                                (ressource, ab, satz))

    # -------------------------------------------------- eigene Monteure
    @staticmethod
    def _fingerabdruck(b):
        return (b["datum"], b["person"], b["auftragsnr"] or b["auftrag_roh"], b["beginn"],
                b["ende"], b["stunden"], b["taetigkeit"])

    @staticmethod
    def _schluessel(b):
        """Fachlicher Schlüssel einer Buchung. Der Export hat keine Buchungs-ID."""
        return (b["datum"], b["person"], b["auftragsnr"] or b["auftrag_roh"], b["beginn"])

    def baue_interne_buchungen(self, lieferungen):
        for lief in lieferungen:
            zeilen = self._abfrage(
                "SELECT * FROM raw.zeiterfassung WHERE lieferung_id = %s ORDER BY zeile",
                (lief["lieferung_id"],))
            for z in zeilen:
                self._interne_buchung(lief, z)

    def _interne_buchung(self, lief, z):
        nr = normalisiere_auftragsnr(z["auftrag"])
        bekannt = nr in self.auftraege
        person = text(z["personalnr"])
        monteur = self.monteure.get(person)
        b = self.neue_buchung(
            quelle="intern", lieferung_id=lief["lieferung_id"], rang=lief["stichtag"],
            herkunft=f"Lieferung {lief['stichtag']}, zeiterfassung_export.csv, Zeile {z['zeile']}",
            datum=parse_datum(z["datum"]), person=person,
            person_name=f"{monteur['nachname']}, {monteur['vorname']}" if monteur else None,
            auftrag_roh=z["auftrag"], auftragsnr=nr if bekannt else None,
            zuordnung="auftrag" if bekannt else "offen",
            beginn=parse_zeit(z["beginn"]), ende=parse_zeit(z["ende"]),
            stunden=parse_zahl(z["stunden"]), taetigkeit=text(z["taetigkeit"]),
            kommentar=text(z["kommentar"]),
        )

        # --- Abgleich mit dem, was von dieser Person an diesem Tag schon da ist
        vorhanden = [x for x in self.buchungen
                     if x is not b and x["quelle"] == "intern" and x["person"] == person
                     and x["datum"] == b["datum"] and x["status"] in ("gueltig", "klaerung")]
        gleiche = [x for x in vorhanden if self._fingerabdruck(x) == self._fingerabdruck(b)]
        if gleiche:
            if gleiche[0]["rang"] == b["rang"]:
                b["status"] = "duplikat"
                self.befund("hinweis", "DUPLIKAT",
                            "Exakt gleiche Zeile kommt in derselben Lieferung doppelt vor. "
                            "Sie wird nur einmal gezählt.", buchung=b)
            else:
                b["status"] = "unveraendert"   # erneut geliefert, aber nichts geändert
            return

        # Gleicher Schlüssel (Tag, Person, Auftrag, Beginn) aus früherer Lieferung,
        # aber anderer Inhalt: Die neue Zeile ist eine Korrektur und ersetzt die alte.
        for x in vorhanden:
            if (x["rang"] < b["rang"] and self._schluessel(x) == self._schluessel(b)):
                x["status"], x["ersetzt_durch"] = "ersetzt", b["buchung_id"]
                self.befund("hinweis", "ERSETZT",
                            f"Durch Korrektur aus späterer Lieferung ersetzt: bisher "
                            f"{x['stunden']} Std., neu {b['stunden']} Std. "
                            f"Kommentar: {b['kommentar'] or 'keiner'}", buchung=x)

        # Überschneidung mit einer anderen gültigen Buchung derselben Person.
        # Das wird nicht automatisch bereinigt, sondern gemeldet.
        for x in vorhanden:
            if x["status"] == "ersetzt":
                continue
            if ueberschneidet(b["beginn"], b["ende"], x["beginn"], x["ende"]):
                self.befund("klaerung", "ZEIT_UEBERSCHNEIDUNG",
                            f"Überschneidet sich mit einer zweiten Buchung derselben Person am selben "
                            f"Tag ({x['auftragsnr'] or x['auftrag_roh']} {x['beginn']:%H:%M} bis "
                            f"{x['ende']:%H:%M}, {x['stunden']} Std.). Beide werden gezählt, "
                            "möglicherweise sind Stunden doppelt erfasst.", buchung=b)

        # --- Prüfungen der Buchung selbst
        if not bekannt:
            self.befund("klaerung", "AUFTRAG_UNBEKANNT",
                        f"Auftrag '{text(z['auftrag'])}' gibt es im ERP nicht. Stunden und Kosten "
                        "stehen unter NICHT ZUGEORDNET.", buchung=b)
        if monteur is None:
            self.befund("klaerung", "PERSON_UNBEKANNT",
                        f"Personalnummer {person} fehlt in der Monteurliste. Gerechnet wird mit dem "
                        "Durchschnittssatz der eigenen Monteure.", buchung=b)

        if b["datum"] is None or b["stunden"] is None:
            b["status"] = "klaerung"
            self.befund("klaerung", "NICHT_LESBAR",
                        f"Datum '{z['datum']}' oder Stunden '{z['stunden']}' nicht lesbar. "
                        "Zählt nicht im Ergebnis.", buchung=b)
            return

        ist_korrektur = (b["taetigkeit"] or "").lower() == "korrektur"
        spanne = dauer_stunden(b["beginn"], b["ende"])
        if b["stunden"] > MAX_STUNDEN_PRO_BUCHUNG or (b["stunden"] <= 0 and not ist_korrektur):
            b["status"] = "klaerung"
            self.befund("klaerung", "STUNDEN_UNPLAUSIBEL",
                        f"{b['stunden']} Stunden bei {z['beginn']} bis {z['ende']} sind nicht "
                        "plausibel. Zählt erst nach Klärung im Ergebnis.", buchung=b)
        elif b["stunden"] < 0:
            self.befund("hinweis", "KORREKTURBUCHUNG",
                        f"Negative Korrekturbuchung ({b['stunden']} Std.) wird verrechnet. "
                        f"Kommentar: {b['kommentar']}", buchung=b)
        elif spanne is not None and spanne > 0 and b["stunden"] > spanne:
            self.befund("klaerung", "STUNDEN_GROESSER_ZEITSPANNE",
                        f"{b['stunden']} Stunden gebucht, zwischen {z['beginn']} und {z['ende']} "
                        f"liegen aber nur {spanne.normalize()}. Wird wie gebucht gezählt.", buchung=b)

        if monteur and monteur["austritt"] and b["datum"] > monteur["austritt"]:
            b["status"] = "klaerung"
            self.befund("klaerung", "NACH_AUSTRITT",
                        f"{b['person_name']} ist am {monteur['austritt']:%d.%m.%Y} ausgetreten, "
                        "die Buchung liegt danach. Zählt erst nach Klärung im Ergebnis.", buchung=b)

    # ------------------------------------------------------------ Krause
    def baue_krause_buchungen(self, lieferungen):
        """Krause liefert jedes Mal alle Monate. Gültig ist deshalb immer nur
        die neueste Datei, sie ersetzt die vorherige vollständig."""
        mit_krause = [l for l in lieferungen if self._abfrage(
            "SELECT 1 FROM raw.krause_stunden WHERE lieferung_id = %s LIMIT 1", (l["lieferung_id"],))]
        if not mit_krause:
            return
        lief = mit_krause[-1]
        zeilen = self._abfrage(
            "SELECT * FROM raw.krause_stunden WHERE lieferung_id = %s ORDER BY blatt, zeile",
            (lief["lieferung_id"],))

        manuell = {}
        with open(self.config / "krause_zuordnung_manuell.csv", encoding="utf-8", newline="") as f:
            for z in csv.DictReader(f, delimiter=";"):
                if text(z.get("baustelle")) and text(z.get("auftragsnr")):
                    manuell[z["baustelle"].strip().lower()] = z["auftragsnr"].strip()

        kuerzel = {text(z["mitarbeiter"]): text(z["pers_nr"]) for z in zeilen if text(z["pers_nr"])}
        katalog = {nr: a for nr, a in self.auftraege.items()}

        for z in zeilen:
            herkunft = f"Lieferung {lief['stichtag']}, Krause Blatt {z['blatt']}, Zeile {z['zeile']}"
            name = text(z["mitarbeiter"])
            person = text(z["pers_nr"])
            ergaenzt = None
            if person is None and name:
                treffer = {k: v for k, v in kuerzel.items() if name.lower() in k.lower()}
                if len(set(treffer.values())) == 1:
                    ergaenzt, person = next(iter(treffer.items()))

            datum = parse_datum(z["datum"])
            datum_aus_bemerkung = False
            if datum is None:
                m = re.search(r"(\d{1,2})\.(\d{1,2})\.", z["bemerkung"] or "")
                jahr = re.search(r"(\d{4})", z["blatt"])
                if m and jahr:
                    try:
                        datum = date(int(jahr.group(1)), int(m.group(2)), int(m.group(1)))
                        datum_aus_bemerkung = True
                    except ValueError:
                        pass

            z_ord = ordne_zu(z["baustelle"], katalog, manuell)
            b = self.neue_buchung(
                quelle="krause", lieferung_id=lief["lieferung_id"], rang=lief["stichtag"],
                herkunft=herkunft,
                datum=datum, person=person, person_name=ergaenzt or name,
                auftrag_roh=z["baustelle"], auftragsnr=z_ord.auftragsnr, zuordnung=z_ord.zuordnung,
                stunden=parse_zahl(z["stunden"]), kommentar=text(z["bemerkung"]),
            )

            if ergaenzt:
                self.befund("hinweis", "KRAUSE_KUERZEL_ERGAENZT",
                            f"Personalkürzel fehlte, '{name}' wurde {ergaenzt} ({person}) zugeordnet.",
                            buchung=b)
            elif person is None:
                self.befund("klaerung", "KRAUSE_PERSON_UNKLAR",
                            f"Mitarbeiter '{name}' ohne Personalkürzel, nicht eindeutig.", buchung=b)
            if datum_aus_bemerkung:
                self.befund("hinweis", "KRAUSE_DATUM_AUS_BEMERKUNG",
                            f"Datum fehlte und wurde aus der Bemerkung '{z['bemerkung']}' gelesen.",
                            buchung=b)
            if b["datum"] is None or b["stunden"] is None:
                b["status"] = "klaerung"
                self.befund("klaerung", "NICHT_LESBAR",
                            f"Datum '{z['datum']}' oder Stunden '{z['stunden']}' nicht lesbar. "
                            "Zählt nicht im Ergebnis.", buchung=b)
            elif b["stunden"] > MAX_STUNDEN_PRO_BUCHUNG or b["stunden"] <= 0:
                b["status"] = "klaerung"
                self.befund("klaerung", "STUNDEN_UNPLAUSIBEL",
                            f"{b['stunden']} Stunden sind nicht plausibel.", buchung=b)

            if z_ord.zuordnung == "offen":
                kandidaten = ", ".join(z_ord.kandidaten) or "keine"
                self.befund("klaerung", "KRAUSE_NICHT_ZUGEORDNET",
                            f"Baustelle '{z['baustelle']}' passt nicht eindeutig zu einem Auftrag "
                            f"(Kandidaten: {kandidaten}). Kosten stehen unter NICHT ZUGEORDNET, bis "
                            "die Zuordnung in config/krause_zuordnung_manuell.csv eingetragen ist.",
                            buchung=b)
            elif z_ord.methode == "text":
                self.befund("hinweis", "KRAUSE_PER_TEXT_ZUGEORDNET",
                            f"Baustelle '{z['baustelle']}' wurde über Kunde, Ort und Auftragsart "
                            f"eindeutig {z_ord.auftragsnr} zugeordnet.", buchung=b)
            elif z_ord.zuordnung == "gemeinkosten":
                self.befund("hinweis", "KRAUSE_GEMEINKOSTEN",
                            f"Baustelle '{z['baustelle']}' gehört zu keinem Auftrag und wird als "
                            "Gemeinkosten geführt.", buchung=b)

        # Hat Krause gegenüber der vorherigen Datei rückwirkend etwas geändert?
        if len(mit_krause) > 1:
            def schluessel(z):
                return (z["blatt"], z["datum"], z["mitarbeiter"], z["baustelle"], z["stunden"])
            neu = {schluessel(z) for z in zeilen}
            alt = self._abfrage(
                "SELECT * FROM raw.krause_stunden WHERE lieferung_id = %s ORDER BY blatt, zeile",
                (mit_krause[-2]["lieferung_id"],))
            for z in alt:
                if schluessel(z) not in neu:
                    self.befund(
                        "hinweis", "KRAUSE_RUECKWIRKEND_GEAENDERT",
                        f"In der vorherigen Datei stand: {(z['datum'] or '')[:10]} {z['mitarbeiter']}, "
                        f"{z['baustelle']}, {z['stunden']} Std. Diese Zeile gibt es so nicht mehr. "
                        "Gerechnet wird mit der neuesten Datei.",
                        auftragsnr=normalisiere_auftragsnr(z["baustelle"]),
                        herkunft=f"Lieferung {mit_krause[-2]['stichtag']}, Krause Blatt {z['blatt']}, "
                                 f"Zeile {z['zeile']}")

    # ------------------------------------------------------------ Kosten
    def bewerte(self):
        for b in self.buchungen:
            if b["stunden"] is None or b["datum"] is None:
                continue
            if b["quelle"] == "krause":
                satz = self.satz_am(KRAUSE, b["datum"])
            else:
                satz = self.satz_am(b["person"], b["datum"]) or self.durchschnittssatz_intern(b["datum"])
            if satz is None:
                self.befund("klaerung", "KEIN_STUNDENSATZ",
                            "Für diesen Tag ist kein Stundensatz hinterlegt.", buchung=b)
                continue
            b["kostensatz"] = satz
            b["kosten"] = (b["stunden"] * satz).quantize(Decimal("0.01"))

    def querpruefungen(self):
        # Buchung nach Austritt: arbeitet die Person inzwischen bei Krause?
        for f in self.befunde:
            if f["regel"] != "NACH_AUSTRITT":
                continue
            b = self.buchungen[f["buchung_id"] - 1]
            doppelt = [k for k in self.buchungen if k["quelle"] == "krause"
                       and k["datum"] == b["datum"] and k["person_name"] == b["person_name"]]
            if doppelt:
                k = doppelt[0]
                f["beschreibung"] += (
                    f" Am selben Tag rechnet Krause {k['stunden']} Std. für {k['person_name']} ab "
                    f"('{k['auftrag_roh']}'). Vermutlich dieselbe Arbeit, doppelt erfasst.")

        summen = defaultdict(lambda: [Decimal(0), Decimal(0)])
        for b in self.buchungen:
            if b["status"] == "gueltig" and b["zuordnung"] == "auftrag":
                summen[b["auftragsnr"]][0] += b["stunden"]
                summen[b["auftragsnr"]][1] += b["kosten"] or 0
        for nr, (stunden, kosten) in sorted(summen.items()):
            if self.auftraege[nr]["status"] == "storniert":
                self.befund("hinweis", "STORNIERT_MIT_KOSTEN",
                            f"Auftrag ist storniert, es sind aber {stunden} Stunden und {kosten} Euro "
                            "Kosten angefallen. Erlös wird mit 0 angesetzt.", auftragsnr=nr)

    # ----------------------------------------------------------- Ablauf
    def lauf(self):
        with self.conn.cursor() as cur:
            cur.execute("TRUNCATE core.auftrag_version, core.monteur, core.stundensatz, "
                        "core.zeitbuchung, core.pruefbefund")
        lieferungen = self._abfrage("SELECT lieferung_id, stichtag FROM raw.lieferung ORDER BY stichtag")
        self.baue_auftraege(lieferungen)
        self.baue_monteure(lieferungen)
        self.baue_interne_buchungen(lieferungen)
        self.baue_krause_buchungen(lieferungen)
        self.bewerte()
        self.querpruefungen()

        spalten = ["buchung_id", "quelle", "lieferung_id", "herkunft", "datum", "person",
                   "person_name", "auftrag_roh", "auftragsnr", "zuordnung", "beginn", "ende",
                   "stunden", "taetigkeit", "kommentar", "kostensatz", "kosten", "status",
                   "ersetzt_durch"]
        with self.conn.cursor() as cur:
            for b in self.buchungen:
                cur.execute(f"INSERT INTO core.zeitbuchung ({', '.join(spalten)}) VALUES "
                            f"({', '.join('%(' + s + ')s' for s in spalten)})", b)
            for f in self.befunde:
                cur.execute("INSERT INTO core.pruefbefund VALUES (%(befund_id)s, %(schwere)s, "
                            "%(regel)s, %(buchung_id)s, %(auftragsnr)s, %(herkunft)s, "
                            "%(beschreibung)s)", f)
        return len(self.buchungen), len(self.befunde)
