-- =====================================================================
-- Datenmodell Nachkalkulation Fensterbau Hoffmann
--
-- Drei Schichten:
--   raw   Rohdaten, unverändert als Text, je Lieferung. Wird nie überschrieben.
--   core  bereinigte, typisierte Daten. Wird bei jedem Lauf komplett aus raw
--         neu aufgebaut, dadurch ist jeder Lauf wiederholbar.
--   mart  Auswertungen als Views (02_mart.sql). Hier dockt das Dashboard an.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS mart;

-- ---------------------------------------------------------------- raw
CREATE TABLE IF NOT EXISTS raw.lieferung (
    lieferung_id serial PRIMARY KEY,
    stichtag     date NOT NULL UNIQUE,      -- Exportdatum laut Kunde
    ordner       text NOT NULL,
    geladen_am   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.erp_auftraege (
    lieferung_id int NOT NULL REFERENCES raw.lieferung ON DELETE CASCADE,
    zeile        int NOT NULL,              -- Zeilennummer in der Datei
    auftragsnr text, kunde text, ort text, auftragsart text,
    plandatum text, sollstunden text, auftragswert_eur text, status text,
    PRIMARY KEY (lieferung_id, zeile)
);

CREATE TABLE IF NOT EXISTS raw.monteure (
    lieferung_id int NOT NULL REFERENCES raw.lieferung ON DELETE CASCADE,
    zeile        int NOT NULL,
    personalnr text, vorname text, nachname text, eintritt text, austritt text,
    stundensatz_intern text, satz_gueltig_ab text, team text,
    PRIMARY KEY (lieferung_id, zeile)
);

CREATE TABLE IF NOT EXISTS raw.zeiterfassung (
    lieferung_id int NOT NULL REFERENCES raw.lieferung ON DELETE CASCADE,
    zeile        int NOT NULL,
    datum text, personalnr text, auftrag text, beginn text, ende text,
    stunden text, taetigkeit text, kommentar text,
    PRIMARY KEY (lieferung_id, zeile)
);

CREATE TABLE IF NOT EXISTS raw.krause_stunden (
    lieferung_id int NOT NULL REFERENCES raw.lieferung ON DELETE CASCADE,
    blatt        text NOT NULL,             -- Tabellenblatt, z. B. "Oktober 2026"
    zeile        int NOT NULL,              -- Excel-Zeile
    datum text, mitarbeiter text, pers_nr text, baustelle text,
    stunden text, bemerkung text,
    PRIMARY KEY (lieferung_id, blatt, zeile)
);

-- --------------------------------------------------------------- core
-- Aufträge mit Historie: eine neue Version entsteht nur, wenn sich zwischen
-- zwei Lieferungen etwas geändert hat (z. B. Sollstunden oder Status).
CREATE TABLE IF NOT EXISTS core.auftrag_version (
    auftragsnr    text NOT NULL,
    gueltig_ab    date NOT NULL,            -- Stichtag der Lieferung
    gueltig_bis   date,                     -- NULL = aktuelle Version
    kunde text, ort text, auftragsart text,
    plandatum     date,
    sollstunden   numeric(8,2),
    auftragswert  numeric(12,2),
    status        text,
    PRIMARY KEY (auftragsnr, gueltig_ab)
);

CREATE TABLE IF NOT EXISTS core.monteur (
    personalnr text PRIMARY KEY,            -- nie über den Namen verknüpfen!
    vorname text, nachname text,
    eintritt date, austritt date, team text
);

-- Stundensätze mit Gültigkeit. ressource = Personalnummer oder 'KRAUSE'.
CREATE TABLE IF NOT EXISTS core.stundensatz (
    ressource  text NOT NULL,
    gueltig_ab date NOT NULL,
    satz       numeric(8,2) NOT NULL,
    PRIMARY KEY (ressource, gueltig_ab)
);

-- Alle Stunden, eigene Monteure und Krause, in einer Tabelle.
-- status:
--   gueltig      zählt im Ergebnis
--   duplikat     exakt doppelte Zeile in derselben Lieferung, zählt nicht
--   unveraendert identisch schon in früherer Lieferung vorhanden, zählt nicht
--   ersetzt      durch spätere Buchung derselben Person überschrieben
--   klaerung     unplausibel, zählt erst nach Klärung durch den Kunden
-- zuordnung:
--   auftrag | gemeinkosten | offen (Auftrag unbekannt oder nicht eindeutig)
CREATE TABLE IF NOT EXISTS core.zeitbuchung (
    buchung_id    int PRIMARY KEY,
    quelle        text NOT NULL CHECK (quelle IN ('intern', 'krause')),
    lieferung_id  int  NOT NULL,
    herkunft      text NOT NULL,            -- Datei/Blatt und Zeile der Rohdaten
    datum         date,
    person        text,                     -- P-xxx oder KR-xx
    person_name   text,
    auftrag_roh   text,
    auftragsnr    text,
    zuordnung     text NOT NULL CHECK (zuordnung IN ('auftrag', 'gemeinkosten', 'offen')),
    beginn        time,
    ende          time,
    stunden       numeric(6,2),
    taetigkeit    text,
    kommentar     text,
    kostensatz    numeric(8,2),
    kosten        numeric(12,2),
    status        text NOT NULL CHECK (status IN
                    ('gueltig', 'duplikat', 'unveraendert', 'ersetzt', 'klaerung')),
    ersetzt_durch int
);

-- Alles, was bei der Verarbeitung aufgefallen ist. Nichts wird still verworfen.
--   schwere = klaerung: der Kunde muss entscheiden
--   schwere = hinweis:  automatisch behandelt, zur Information
CREATE TABLE IF NOT EXISTS core.pruefbefund (
    befund_id    int PRIMARY KEY,
    schwere      text NOT NULL CHECK (schwere IN ('klaerung', 'hinweis')),
    regel        text NOT NULL,
    buchung_id   int,
    auftragsnr   text,
    herkunft     text,
    beschreibung text NOT NULL
);
