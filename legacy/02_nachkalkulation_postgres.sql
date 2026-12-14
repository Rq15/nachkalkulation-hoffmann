-- Das Skript der Buchhaltung (nachkalkulation_monat.sql), 1:1 nach PostgreSQL
-- übersetzt, um sein Ergebnis mit der neuen Lösung vergleichen zu können.
-- Die Logik ist bewusst unverändert, inklusive aller Fehler.
-- Mit '11.2026' bricht es mit "division by zero" ab (A-10021 hat 0 Sollstunden).
SELECT
    a.Auftragsnr, a.Kunde, a.Auftragsart,
    a.Sollstunden::int                                         AS Soll,
    SUM(REPLACE(z.Stunden, ',', '.')::numeric(6,2))            AS Ist,
    SUM(REPLACE(z.Stunden, ',', '.')::numeric(6,2))
        / a.Sollstunden::int * 100                             AS Erfuellung_Prozent,
    SUM(REPLACE(z.Stunden, ',', '.')::numeric(6,2)) * 58       AS Lohnkosten,
    REPLACE(a.Auftragswert_EUR, ',', '.')::numeric(12,2)
        - SUM(REPLACE(z.Stunden, ',', '.')::numeric(6,2)) * 58 AS Deckungsbeitrag
FROM imp_zeiten z
LEFT JOIN imp_auftraege a ON a.Auftragsnr = z.Auftrag
LEFT JOIN imp_monteure m
       ON m.nachname || ', ' || m.vorname =
          (SELECT m2.nachname || ', ' || m2.vorname
             FROM imp_monteure m2 WHERE m2.personalnr = z.Personalnr LIMIT 1)
WHERE RIGHT(z.Datum, 7) = '10.2026'
  AND a.Status <> 'storniert'
GROUP BY a.Auftragsnr, a.Kunde, a.Auftragsart, a.Sollstunden, a.Auftragswert_EUR
ORDER BY Deckungsbeitrag;
