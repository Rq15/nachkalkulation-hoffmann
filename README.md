# Nachkalkulation Fensterbau Hoffmann

Praxisaufgabe Data Engineering 2026. Die Aufgabenstellung steht in [AUFGABE_PROBEARBEITEN.md](AUFGABE_PROBEARBEITEN.md).

## Kurzfassung für den Kunden

Sie wollten wissen, ob sich Ihre Montageaufträge rechnen, und Sie trauen den bisherigen Zahlen nicht. Beides lässt sich jetzt beantworten.

**Die bisherigen Zahlen waren tatsächlich falsch.** Das alte Skript rechnet mit pauschal 58 Euro, kennt die Stunden von Herrn Krause nicht, zählt einige Buchungen doppelt und lässt andere stillschweigend weg. Für Oktober 2026 weist es 421,5 Stunden und 24.447 Euro Lohnkosten aus. Tatsächlich sind es 526 Stunden und 26.765,54 Euro.

**Was die neue Auswertung zeigt** (Stand Lieferung vom 10.12.2026):

| Auftrag | Befund |
|---|---|
| A-10013 Wintergarten Frankfurt | storniert, aber 103 Stunden gebucht. 5.192,50 Euro Kosten ohne Erlös. Im alten Skript unsichtbar. |
| A-10034 Wintergarten Rüsselsheim | noch in Arbeit, bereits 183 statt 80 geplanter Stunden. Aktuell 3.097,01 Euro im Minus. |
| A-10010 Wintergarten Rüsselsheim | abgeschlossen mit 152,5 statt 72 Stunden. Es bleiben 631,72 Euro, das alte Skript zeigte 1.254,72 Euro. |
| A-10040 Wintergarten Wiesbaden | storniert, 6 Stunden und 352 Euro bereits angefallen. |

Auffällig: Alle vier Problemfälle sind Wintergärten. Die übrigen Aufträge rechnen sich. Allerdings liegen 27 der 36 Aufträge mit Buchungen über ihren Sollstunden, die Planwerte sind also systematisch zu niedrig.

**Was noch offen ist:** 1.592 Euro Kosten konnten keinem Auftrag sicher zugeordnet werden, 31 Stunden sind unplausibel und zählen erst nach Ihrer Klärung. Beides steht einzeln in der [Klärungsliste](ergebnis/klaerungsliste.csv). Es wird nichts geraten und nichts stillschweigend gelöscht.

**Wichtige Einschränkung:** Gerechnet werden nur Lohnkosten und die Fremdleistung Krause. Materialkosten liegen in den Exporten nicht vor. "Was übrig bleibt" ist deshalb der Betrag nach Arbeitskosten, nicht der Gewinn.

## Ergebnisdateien

Die Auswertungen liegen fertig im Ordner `ergebnis/` und lassen sich direkt in Excel öffnen.

| Datei | Inhalt |
|---|---|
| [nachkalkulation_auftrag_monat.csv](ergebnis/nachkalkulation_auftrag_monat.csv) | pro Auftrag und Monat: Soll, Ist (eigene Monteure und Krause), Kosten, aufgelaufener Deckungsbeitrag |
| [nachkalkulation_auftrag.csv](ergebnis/nachkalkulation_auftrag.csv) | pro Auftrag gesamt, schlechtester Deckungsbeitrag zuerst |
| [klaerungsliste.csv](ergebnis/klaerungsliste.csv) | jede Auffälligkeit mit Originalzeile, Begründung und Wirkung auf das Ergebnis |
| [abstimmung.csv](ergebnis/abstimmung.csv) | Kontrollsumme: was mit jeder gelieferten Zeile passiert ist |

## So läuft es

```mermaid
flowchart LR
    A[CSV ERP, Monteure, Zeiten] --> R
    B[Excel Krause] --> R
    R[raw: Rohdaten unverändert, je Lieferung] --> C
    K[config: Krause-Sätze, manuelle Zuordnung] --> C
    C[core: bereinigt, mit Historie und Prüfbefunden] --> M
    M[mart: Auswertungen als Views] --> D[CSV heute, Dashboard später]
```

1. **raw**: Jede gelieferte Zeile wird unverändert als Text gespeichert, zusammen mit Lieferung und Zeilennummer. Dadurch lässt sich jede Zahl bis zur Originalzeile zurückverfolgen.
2. **core**: Die Daten werden bereinigt, typisiert und geprüft. Diese Schicht wird bei jedem Lauf vollständig aus `raw` neu berechnet.
3. **mart**: Die Auswertungen sind SQL-Views. Hier dockt später das Dashboard an.

## Starten

Voraussetzung: Docker und Python ab 3.10.

```bash
docker compose up -d                      # PostgreSQL starten
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pipeline demo                   # beide Lieferungen laden, Ergebnis nach ergebnis/
```

Einzelne Lieferung laden, so wie es später der Nachtlauf tut:

```bash
python -m pipeline laden data/lieferung_1 --stichtag 2026-12-01
python -m pipeline laden data/lieferung_2 --stichtag 2026-12-10
python -m pipeline export
```

Tests:

```bash
pytest                                    # Bereinigung und Krause-Zuordnung
TEST_DATABASE_URL=postgresql://postgres:hoffmann@localhost:5432/hoffmann_test pytest   # zusätzlich Ende-zu-Ende
```

Die Verbindung kommt aus der Umgebungsvariable `DATABASE_URL`. Ohne Angabe wird die Datenbank aus `docker-compose.yml` verwendet.

## Datenmodell

| Tabelle | Zweck |
|---|---|
| `raw.lieferung` | eine Zeile pro Lieferung mit Stichtag |
| `raw.erp_auftraege`, `raw.monteure`, `raw.zeiterfassung`, `raw.krause_stunden` | Rohdaten als Text |
| `core.auftrag_version` | Aufträge mit Gültigkeit. Ändert das ERP Sollstunden oder Status, entsteht eine neue Version, die alte bleibt erhalten. |
| `core.monteur` | Stammdaten, Schlüssel ist die Personalnummer |
| `core.stundensatz` | Stundensatz mit Gültig-ab-Datum, für eigene Monteure und für Krause |
| `core.zeitbuchung` | alle Stunden beider Quellen mit Status, Zuordnung, Kostensatz und Kosten |
| `core.pruefbefund` | alles, was bei der Verarbeitung aufgefallen ist |
| `mart.nachkalkulation_auftrag_monat` | die bestellte Auswertung |
| `mart.nachkalkulation_auftrag`, `mart.klaerungsliste`, `mart.abstimmung` | Gesamtsicht, offene Punkte, Kontrollsumme |

Jede Buchung hat genau einen Status: `gueltig` (zählt), `duplikat`, `unveraendert`, `ersetzt` (zählen nicht) oder `klaerung` (zählt erst nach Entscheidung des Kunden).

## Annahmen

Diese Entscheidungen habe ich getroffen, weil die Daten sie nicht eindeutig vorgeben. Jede lässt sich an einer Stelle im Code ändern (`pipeline/aufbau.py`).

1. **Zeitbuchungen haben keine ID.** Als Schlüssel dient deshalb Tag, Personalnummer, Auftrag und Beginn. Kommt in der zweiten Lieferung eine Zeile mit gleichem Schlüssel und anderem Inhalt, ersetzt sie die alte (Beispiel: P-102 am 12.11. von 8 auf 5,5 Stunden). Ist sie identisch, passiert nichts. Fünf der 17 Zeilen der zweiten Lieferung sind solche unveränderten Wiederholungen.
2. **Exakt doppelte Zeilen** in derselben Lieferung zählen einmal (14 Fälle, 78 Stunden).
3. **Überschneidende Buchungen** derselben Person am selben Tag werden nicht automatisch bereinigt, sondern gemeldet. Das kommt 20 Mal vor. Ob eine Umbuchung oder ein Fehler vorliegt, kann nur der Kunde sagen.
4. **Monatssicht:** Stunden und Kosten liegen im Monat der Buchung. Sollstunden und Auftragswert gibt es nur einmal pro Auftrag. Sie werden nicht künstlich auf Monate verteilt, stattdessen zeigt jede Monatszeile den aufgelaufenen Stand.
5. **Kosten:** Stunden mal Stundensatz, der am Buchungstag galt. Jörg Schäfer kostet im Oktober 52 Euro und ab November 55 Euro, Krause 62 Euro und ab Dezember 64 Euro.
6. **Stornierte Aufträge:** Kosten bleiben sichtbar, der Erlös ist 0.
7. **Krause-Datei:** Sie enthält jedes Mal alle Monate. Gültig ist immer nur die neueste Datei. Rückwirkende Änderungen werden gemeldet.
8. **Krause-Zuordnung:** erst Auftragsnummer im Text, dann Abgleich von Kunde, Ort und Auftragsart. Übernommen wird nur ein eindeutiger Treffer. So sind 23 von 26 Zeilen automatisch eingeordnet (22 auf Aufträge, eine als Gemeinkosten). Die drei übrigen trägt der Kunde einmalig in `config/krause_zuordnung_manuell.csv` ein, danach gilt die Entscheidung dauerhaft.
9. **Nicht plausible Buchungen** (über 12 Stunden, 0 Stunden, Buchung nach Austritt) zählen erst nach Klärung.
10. **Unbekannter Auftrag oder unbekannte Person:** Die Stunden zählen, stehen aber unter `NICHT ZUGEORDNET` beziehungsweise werden mit dem Durchschnittssatz bewertet. So stimmt die Gesamtsumme.

## Was am alten Skript falsch ist

`legacy/02_nachkalkulation_postgres.sql` ist das Skript der Buchhaltung, unverändert nach PostgreSQL übersetzt. Damit lässt sich der Vergleich nachstellen.

| Fehler | Wirkung |
|---|---|
| Verknüpfung der Monteure über den Namen | Es gibt zwei Thomas Müller. Jede ihrer Buchungen wird doppelt gezählt. |
| Monatsfilter über die letzten sieben Zeichen des Datums | 11 Buchungen im Format `2026-10-22` werden nie gefunden. |
| Stornierte Aufträge ausgeschlossen | 103 Stunden auf A-10013 verschwinden. |
| Auftragsnummer muss exakt passen | 23 Buchungen mit `10033`, `a-10010` oder Leerzeichen fallen weg. |
| Pauschal 58 Euro | Die echten Sätze liegen zwischen 45 und 55 Euro. |
| Krause fehlt | 180,5 Stunden und 11.243 Euro Fremdleistung fehlen komplett. |
| Keine Duplikatprüfung | 14 doppelte Zeilen werden mitgezählt. |
| Voller Auftragswert in jedem Monat | Aufträge über zwei Monate zeigen den Erlös zweimal. |
| Division durch Sollstunden | Für November bricht das Skript ab, weil A-10021 null Sollstunden hat. |

## Fragen an den Kunden

1. Kann die Zeiterfassungs-App eine eindeutige Buchungs-ID und einen Änderungszeitpunkt exportieren? Das macht Annahme 1 überflüssig.
2. Sind die 14 exakt doppelten Buchungen Exportfehler oder echte zweite Einsätze?
3. Lukas Weiß ist zum 31.10. ausgetreten, bucht aber am 12.11. acht Stunden auf A-10030. Am selben Tag rechnet Krause acht Stunden für einen Lukas Weiß auf derselben Baustelle ab. Ist das dieselbe Arbeit?
4. Auf welchen Auftrag gehören die Buchungen auf `A-19999` ("Auftrag nachtragen")?
5. Wer ist `P-199` ("Leiharbeiter") und was kostet er pro Stunde?
6. Zu welchen Aufträgen gehören bei Krause "Kessler Mainz", "Kessler Rüsselsheim" und "Wiesbaden Haustür"?
7. Die Korrektur von minus 4 Stunden am 27.10. bezieht sich auf eine Buchung vom 24.10., die im Export nicht vorkommt. Fehlt dort etwas?
8. Die Sollstunden von A-10005 wurden nach Abschluss von 8 auf 4 gesenkt. Ist das gewollt?
9. Gibt es Materialkosten je Auftrag im ERP? Erst damit wird aus dem Deckungsbeitrag ein Ergebnis.

## Ausblick

**Nachtlauf.** Der Befehl `laden` ist dafür gebaut: Er läuft in einer Transaktion und lässt sich gefahrlos wiederholen. Nötig sind noch ein fester Ablageort für die Exporte (zum Beispiel SFTP oder ein Cloud-Speicher mit einem Ordner pro Tag), ein Zeitplaner (cron für den Anfang, Airflow oder Dagster, sobald mehr Strecken dazukommen) und eine Benachrichtigung, wenn ein Lauf scheitert oder neue Klärungsfälle entstehen.

**Dashboard.** Metabase oder Power BI liest direkt aus dem Schema `mart`. Sinnvolle erste Seiten: Deckungsbeitrag je Auftrag, Soll gegen Ist je Auftragsart, Anteil Krause, offene Klärungsfälle.

**Wachstum.** Der komplette Neuaufbau von `core` ist bei dieser Datenmenge die sicherste Lösung. Bei deutlich mehr Daten würde ich nur die betroffenen Monate neu rechnen und die Umformungen nach dbt verlagern.

**Krause.** Statt Freitext eine Vorlage mit Auftragsnummer als Pflichtfeld. Das beseitigt die Handarbeit an der Quelle.

**Datenqualität.** Die Prüfregeln als Kennzahl über die Zeit verfolgen. Sinkt die Zahl der Klärungsfälle nicht, liegt das Problem in der Erfassung und nicht in der Auswertung.

## Aufbau des Repos

```
pipeline/     Python: einlesen, bereinigen, aufbauen, exportieren
sql/          Datenmodell (01_schema.sql) und Auswertungen (02_mart.sql)
config/       Krause-Stundensätze und manuelle Zuordnungen
tests/        19 Tests
ergebnis/     fertige Auswertungen als CSV
legacy/       altes Skript, Original und PostgreSQL-Fassung
data/         die beiden Lieferungen des Kunden
```
