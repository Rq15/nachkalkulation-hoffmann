-- Lädt die CSVs der ersten Lieferung so, wie es die Buchhaltung mit dem
-- Import-Assistenten macht: alle Spalten als Text, ohne Bereinigung.
-- Voraussetzung: Datenbank per "docker compose up -d" gestartet (data liegt dann unter /data).
DROP TABLE IF EXISTS imp_auftraege, imp_monteure, imp_zeiten;

CREATE TABLE imp_auftraege (Auftragsnr text, Kunde text, Ort text, Auftragsart text,
  Plandatum text, Sollstunden text, Auftragswert_EUR text, Status text);
CREATE TABLE imp_monteure (personalnr text, vorname text, nachname text, eintritt text,
  austritt text, stundensatz_intern text, satz_gueltig_ab text, team text);
CREATE TABLE imp_zeiten (Datum text, Personalnr text, Auftrag text, Beginn text,
  Ende text, Stunden text, Taetigkeit text, Kommentar text);

COPY imp_auftraege FROM '/data/lieferung_1/erp_auftraege.csv'
  WITH (FORMAT csv, DELIMITER ';', HEADER true, ENCODING 'WIN1252');
COPY imp_monteure FROM '/data/lieferung_1/monteure.csv'
  WITH (FORMAT csv, DELIMITER ';', HEADER true, ENCODING 'UTF8');
COPY imp_zeiten FROM '/data/lieferung_1/zeiterfassung_export.csv'
  WITH (FORMAT csv, DELIMITER ';', HEADER true, ENCODING 'WIN1252');
