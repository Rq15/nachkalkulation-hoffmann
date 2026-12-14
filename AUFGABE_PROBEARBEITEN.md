# Praxisaufgabe – Data Engineering 2026

## Rahmen

- Abgabe als **Link zu einem öffentlichen Git-Repo**. Den Zeitrahmen und den Präsentationstermin bekommst du mit dieser Aufgabe.
- KI-Tools sind erlaubt.
- Technik und Datenmodell sind dir überlassen. Unsere Empfehlung: Python und PostgreSQL.
- In der Präsentation erklärst du uns deine Lösung so, **als wären wir der Kunde**. Danach sprechen wir darüber, wie du sie erweitern würdest.

## Die Anfrage des Kunden

> Hallo zusammen,
>
> wir möchten endlich wissen, ob sich unsere Montageaufträge rechnen. Bisher macht das unsere Buchhaltung einmal im Monat mit dem SQL-Skript im Anhang und kopiert das Ergebnis nach Excel. Ehrlich gesagt trauen wir den Zahlen nicht so richtig.
>
> Anbei unsere Exporte: die Aufträge aus dem ERP, die Monteure aus der Personalabteilung und die Zeitbuchungen aus der App. Die erste Lieferung ist vom 01.12., die zweite vom 10.12. In der zweiten stehen bei den Zeitbuchungen nur die Buchungen, die seit dem ersten Export neu sind oder geändert wurden.
>
> Seit Oktober arbeiten wir bei größeren Aufträgen außerdem mit dem Montageteam Krause zusammen. Herr Krause schickt uns seine Stunden als Excel-Datei, jedes Mal mit allen bisherigen Monaten. Er rechnet 62 Euro pro Stunde ab, ab Dezember 64 Euro. Welche seiner Stunden zu welchem Auftrag gehören, ordnet bei uns bisher jemand von Hand zu.
>
> Was wir brauchen: pro Auftrag und Monat die geplanten und die tatsächlichen Stunden, die Kosten und was am Ende übrig bleibt. Später sollen die Daten jede Nacht automatisch kommen und die Zahlen in einem Dashboard landen.
>
> Viele Grüße
> Sabine Hoffmann, Geschäftsführerin, Fensterbau Hoffmann GmbH

## Anhang

- `data/lieferung_1/` – Exporte vom 01.12.2026
- `data/lieferung_2/` – Exporte vom 10.12.2026
- `legacy/nachkalkulation_monat.sql` – das bisherige Skript der Buchhaltung
