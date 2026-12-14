-- =====================================================================
-- Nachkalkulation Monat  (Stand: "läuft seit 2019, nicht anfassen")
-- Wird jeden Monatsanfang von der Buchhaltung in SSMS ausgeführt,
-- Ergebnis wird per Copy & Paste in "Nachkalk_Vorlage.xlsx" kopiert.
--
-- Vorher: CSVs über den Import-Assistenten in die Tabellen
--   imp_zeiten, imp_auftraege, imp_monteure laden (alle Spalten NVARCHAR).
-- =====================================================================

-- Monat hier anpassen!!
DECLARE @monat NVARCHAR(7) = '10.2026';

SELECT
    a.Auftragsnr,
    a.Kunde,
    a.Auftragsart,
    CAST(a.Sollstunden AS INT)                                         AS Soll,
    SUM(CAST(REPLACE(z.Stunden, ',', '.') AS DECIMAL(6,2)))            AS Ist,
    SUM(CAST(REPLACE(z.Stunden, ',', '.') AS DECIMAL(6,2)))
        / CAST(a.Sollstunden AS INT) * 100                              AS Erfuellung_Prozent,
    SUM(CAST(REPLACE(z.Stunden, ',', '.') AS DECIMAL(6,2))) * 58        AS Lohnkosten,
    CAST(REPLACE(a.Auftragswert_EUR, ',', '.') AS DECIMAL(12,2))
        - SUM(CAST(REPLACE(z.Stunden, ',', '.') AS DECIMAL(6,2))) * 58  AS Deckungsbeitrag
FROM imp_zeiten z
LEFT JOIN imp_auftraege a
       ON a.Auftragsnr = z.Auftrag
LEFT JOIN imp_monteure m
       ON m.nachname + ', ' + m.vorname =
          (SELECT TOP 1 m2.nachname + ', ' + m2.vorname
             FROM imp_monteure m2 WHERE m2.personalnr = z.Personalnr)
WHERE RIGHT(z.Datum, 7) = @monat
  AND a.Status <> 'storniert'
GROUP BY a.Auftragsnr, a.Kunde, a.Auftragsart, a.Sollstunden, a.Auftragswert_EUR
ORDER BY Deckungsbeitrag;
