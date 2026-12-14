-- =====================================================================
-- Auswertungsschicht. Reine Views auf core, keine eigene Logik in Python.
-- Ein Dashboard (Metabase, Power BI, Grafana) liest nur aus diesem Schema.
-- =====================================================================

DROP VIEW IF EXISTS mart.nachkalkulation_auftrag;
DROP VIEW IF EXISTS mart.nachkalkulation_auftrag_monat;
DROP VIEW IF EXISTS mart.klaerungsliste;
DROP VIEW IF EXISTS mart.abstimmung;
DROP VIEW IF EXISTS core.auftrag;

-- Aktueller Stand jedes Auftrags (letzte Version)
CREATE VIEW core.auftrag AS
SELECT auftragsnr, kunde, ort, auftragsart, plandatum, sollstunden,
       auftragswert, status, gueltig_ab AS stand_vom
FROM core.auftrag_version
WHERE gueltig_bis IS NULL;

-- ---------------------------------------------------------------------
-- Kernauswertung: pro Auftrag und Monat
--   Stunden und Kosten liegen im Monat, in dem gearbeitet wurde.
--   Sollstunden und Auftragswert gibt es nur einmal pro Auftrag, deshalb
--   zusätzlich der aufgelaufene Stand bis Monatsende (kumuliert).
--   Stornierte Aufträge: Kosten bleiben sichtbar, Erlös ist 0.
--   Kosten = nur Lohn und Fremdleistung Krause. Material liegt nicht vor.
-- ---------------------------------------------------------------------
CREATE VIEW mart.nachkalkulation_auftrag_monat AS
WITH buchung AS (
    SELECT CASE zuordnung
               WHEN 'auftrag'      THEN auftragsnr
               WHEN 'gemeinkosten' THEN 'GEMEINKOSTEN'
               ELSE                     'NICHT ZUGEORDNET'
           END                              AS auftragsnr,
           date_trunc('month', datum)::date AS monat,
           quelle, stunden, kosten
    FROM core.zeitbuchung
    WHERE status = 'gueltig'
), monat AS (
    SELECT auftragsnr, monat,
           COALESCE(SUM(stunden) FILTER (WHERE quelle = 'intern'), 0) AS ist_stunden_intern,
           COALESCE(SUM(stunden) FILTER (WHERE quelle = 'krause'), 0) AS ist_stunden_krause,
           SUM(stunden)                                               AS ist_stunden,
           COALESCE(SUM(kosten)  FILTER (WHERE quelle = 'intern'), 0) AS kosten_intern,
           COALESCE(SUM(kosten)  FILTER (WHERE quelle = 'krause'), 0) AS kosten_krause,
           SUM(kosten)                                                AS kosten
    FROM buchung
    GROUP BY auftragsnr, monat
)
SELECT m.auftragsnr,
       a.kunde, a.ort, a.auftragsart, a.status,
       m.monat,
       a.sollstunden,
       m.ist_stunden_intern,
       m.ist_stunden_krause,
       m.ist_stunden,
       SUM(m.ist_stunden) OVER w                                AS ist_stunden_kumuliert,
       a.sollstunden - SUM(m.ist_stunden) OVER w                AS reststunden,
       m.kosten_intern,
       m.kosten_krause,
       m.kosten,
       SUM(m.kosten) OVER w                                     AS kosten_kumuliert,
       CASE WHEN a.status = 'storniert' THEN 0 ELSE a.auftragswert END AS erloes,
       CASE WHEN a.status = 'storniert' THEN 0 ELSE a.auftragswert END
           - SUM(m.kosten) OVER w                               AS deckungsbeitrag_kumuliert,
       a.status IN ('geplant', 'in Arbeit')                     AS vorlaeufig
FROM monat m
LEFT JOIN core.auftrag a USING (auftragsnr)
WINDOW w AS (PARTITION BY m.auftragsnr ORDER BY m.monat);

-- ---------------------------------------------------------------------
-- Gesamtsicht pro Auftrag: was bleibt am Ende übrig?
-- Enthält auch Aufträge ohne Buchungen.
-- ---------------------------------------------------------------------
CREATE VIEW mart.nachkalkulation_auftrag AS
WITH ist AS (
    SELECT auftragsnr,
           SUM(ist_stunden_intern) AS ist_stunden_intern,
           SUM(ist_stunden_krause) AS ist_stunden_krause,
           SUM(ist_stunden)        AS ist_stunden,
           SUM(kosten_intern)      AS kosten_intern,
           SUM(kosten_krause)      AS kosten_krause,
           SUM(kosten)             AS kosten,
           MIN(monat)              AS erster_monat,
           MAX(monat)              AS letzter_monat
    FROM mart.nachkalkulation_auftrag_monat
    GROUP BY auftragsnr
), alle AS (
    SELECT auftragsnr FROM core.auftrag
    UNION
    SELECT auftragsnr FROM ist
)
SELECT x.auftragsnr,
       a.kunde, a.ort, a.auftragsart, a.status, a.plandatum,
       a.sollstunden,
       COALESCE(i.ist_stunden_intern, 0) AS ist_stunden_intern,
       COALESCE(i.ist_stunden_krause, 0) AS ist_stunden_krause,
       COALESCE(i.ist_stunden, 0)        AS ist_stunden,
       COALESCE(i.ist_stunden, 0) - a.sollstunden AS abweichung_stunden,
       ROUND(COALESCE(i.ist_stunden, 0) / NULLIF(a.sollstunden, 0) * 100, 1) AS erfuellung_prozent,
       COALESCE(i.kosten_intern, 0)      AS kosten_intern,
       COALESCE(i.kosten_krause, 0)      AS kosten_krause,
       COALESCE(i.kosten, 0)             AS kosten,
       CASE WHEN a.status = 'storniert' THEN 0 ELSE a.auftragswert END AS erloes,
       CASE WHEN a.status = 'storniert' THEN 0 ELSE a.auftragswert END
           - COALESCE(i.kosten, 0)       AS deckungsbeitrag,
       a.status IN ('geplant', 'in Arbeit') AS vorlaeufig,
       i.erster_monat, i.letzter_monat
FROM alle x
LEFT JOIN core.auftrag a USING (auftragsnr)
LEFT JOIN ist i USING (auftragsnr);

-- ---------------------------------------------------------------------
-- Klärungsliste: alles, was aufgefallen ist, mit Wirkung auf das Ergebnis
-- ---------------------------------------------------------------------
CREATE VIEW mart.klaerungsliste AS
SELECT p.befund_id, p.schwere, p.regel,
       COALESCE(p.auftragsnr, b.auftragsnr) AS auftragsnr,
       b.datum, b.person, b.person_name, b.stunden, b.kosten,
       b.status                              AS buchungsstatus,
       p.beschreibung,
       COALESCE(p.herkunft, b.herkunft)      AS herkunft
FROM core.pruefbefund p
LEFT JOIN core.zeitbuchung b USING (buchung_id);

-- ---------------------------------------------------------------------
-- Abstimmung: jede gelieferte Zeile ist genau einem Status zugeordnet.
-- Damit lässt sich die Summe im Ergebnis gegen die Rohdaten nachrechnen.
-- ---------------------------------------------------------------------
CREATE VIEW mart.abstimmung AS
SELECT quelle, status, COUNT(*) AS zeilen, SUM(stunden) AS stunden, SUM(kosten) AS kosten
FROM core.zeitbuchung
GROUP BY quelle, status;
