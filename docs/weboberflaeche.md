# Entwicklungsbericht zur Weboberfläche

## Gestaltung

Das bisherige `cover` schnitt das Bibliotheksmotiv auf breiten Bildschirmen oben und unten ab. Die unveränderte PNG-Datei liegt jetzt auf einer festen Ebene, oben zentriert und auf die Fensterhöhe skaliert. Bis einschließlich 15 % zusätzlicher Breite füllt das Motiv das Fenster durch horizontale Streckung. Darüber erscheint es proportional mit seitlichem Rahmen auf Schwarz. Bei sehr schmalen Fenstern unter 4:5 begrenzt die Breite die Bildhöhe, damit der Schriftzug sichtbar bleibt. Freie Flächen sind dunkel.

Navigation und Hauptinhalt beginnen bei 19 % der Bildhöhe. Das Menü sitzt horizontal mittig zwischen linkem Fensterrand und Hauptinhalt. Nur der Inhalt scrollt durch eine weiche Maskierung. Schmale Fenster erhalten eine Symbolleiste mit zugänglichen Namen. Typografie, Farben und Abstände liegen gemeinsam in `src/style.css`. Alle Seiten verwenden weiterhin die lokalen Bottle-Vorlagen. Rollen, Anmeldung, Unix-Socket, Port und Verwaltungslogik bleiben unverändert.

Die Übersicht fasst den Systemstatus in drei Gruppen zusammen. Hardware und Betriebssystem stehen bei ausreichend Platz nebeneinander. Die CPU- und RAM-Diagramme zeigen 60 Minuten oder 24 Stunden auf derselben Prozentskala. Der [Daemon erfasst die Werte unabhängig vom Browser](anwendungen.md). Ausgebliebene Messungen hinterlassen Lücken.

## Zeiten und Messwerte

`src/layout.js` lokalisiert markierte Zeitstempel und Messwerte mit den Einstellungen des Browsers. Rohdaten, Gerätekennungen, Formularwerte und vertrauliche Reports bleiben unverändert. Das Tagesdatum des Zertifikats bleibt ein Kalenderdatum. Der nächste Datenbanktermin enthält im bisherigen Datenformat keine Zeitzone und bleibt als Serverzeit gekennzeichnet. Ohne JavaScript bleiben die serverseitigen Textwerte sichtbar.

## Auslieferung

Die bisherige globale Cache-Regel erfasste auch die Hintergrundgrafik. Der Webdienst bildet beim Start aus den Namen und Inhalten der öffentlichen Dateien einen gemeinsamen SHA-256-Wert. Nur erfolgreiche Abrufe unter `/assets/<Hash>/<Dateiname>` erhalten `public, max-age=31536000, immutable`. CSS verweist relativ auf die zugehörigen Grafiken. Eine geänderte Datei erneuert die URL des gesamten Pakets. Alle übrigen Antworten behalten `no-store`, einschließlich HTML, Anmeldung, Messwerten, Fehlerseiten und Reports.

## Frühere lokale Prüfung vor dem Anwendungsentwurf V3

- 130 Anwendungstests und 11 Installer-Tests bestanden. Ein Linux-spezifischer Test wurde unter Windows übersprungen. Der neue Cache-Test prüft auch fehlerhafte Pfade, HTTPS und den Versionswechsel nach einer Bildänderung.
- Chrome mit synthetischen Daten für Anmeldung, Übersicht, Speicher, Docker und DDNS. Geprüft wurden unter anderem 1280 × 720, 1920 × 1080, 1920 × 1200, 1800 × 1200, 2560 × 1440, 3840 × 2160, 3440 × 1440 und schmale Fenster bis 390 CSS-Pixel. Keine gemessenen seitlichen Seitenüberläufe oder Überschneidungen zwischen Navigation und Hauptbereich. Scrolltasten und Fokusposition wurden stichprobenartig geprüft.
- Browserprofile für Deutsch in Berlin und Englisch in New York zeigten Winter- und Sommerzeit, unterschiedliche Zahlenformate sowie einen Strich für ein ungültiges Kalenderdatum.

Für diese frühere Prüfung lag kein separater HTML-Referenzentwurf vor. Der aktuelle [Bericht zur Anwendungsverwaltung](anwendungen.md) berücksichtigt den V3-Entwurf. Der visuelle Abgleich erfolgte anhand der Vorgaben und lokaler Bildschirmaufnahmen. Die Skalierung wurde über CSS-Fenstergrößen und unterschiedliche Pixeldichten simuliert. Weitere Browser, echte Betriebssystem-Zoomstufen und der Produktivserver wurden nicht geprüft.
