# Prüfprotokoll zur Quellveröffentlichung · 12. Dezember 2026

**Umfang:** ArtimesServer v0.1, eigener Programmcode und Dokumentation. Keine Veröffentlichung vorgenommen. Das getrennte Archiv artimesRCtrl, lokale Laufzeiten, Wheels, generierte Starter und Arbeitsdateien gehören nicht zum Quellpaket.

## Lizenz und Herkunft

- [NOTICE](../NOTICE) übernimmt die Herkunftsangabe des Projektverantwortlichen. Eigene Software unter GPL-3.0-or-later. Der Zusatz „or later“ steht in NOTICE und den SPDX-Kennungen. Die Lizenzdatei selbst bleibt unverändert.
- [LICENSE](../LICENSE) wurde von [GNU](https://www.gnu.org/licenses/gpl-3.0.txt) heruntergeladen und mit einem zweiten Abruf byteweise verglichen. 35.149 Bytes, SHA-256 `3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986`.
- 17 eigene Quell-, Installations-, Test- und Konfigurationsdateien mit SPDX-Kennungen und NOTICE-Verweis geprüft. Der Installer übernimmt alle drei Rechtsdokumente in den jeweiligen Softwarestand.
- [Fremdsoftware](THIRD_PARTY_NOTICES.md) dokumentiert die geprüften Pakete, darin enthaltene Lizenzhinweise und die Grenzen der Prüfung. Die beiden Wheel-Hashes wurden mit PyPI verglichen. Originaltexte von Bottle, Waitress und der Sonderhinweis aus wasyncore.py wurden byteweise abgeglichen. Der lokale Testbestand blieb unverändert.
- Bei künftigen Änderungen die Rechte an neuen Beiträgen und eventuelle weitere ursprüngliche Rechteinhaber prüfen. Die Herkunftsangabe ist keine unabhängige Prüfung von Arbeitsverträgen oder Rechteübertragungen.

## Vertraulichkeit

Lokale Prüfung einschließlich versteckter und ignorierter Dateien, Wheel-Inhalte und eingebetteter Starterarchive. Geprüft wurden verdächtige Dateinamen, private Schlüsselblöcke, gängige Tokenformate, Zugangsdaten in URLs, Passwort- und Geheimniszuweisungen, interne Pfade, Adressen und auffällige Zeichenfolgen. Treffer im Projekt waren unter anderem Prüfsummen, technische Bezeichner und Dokumentationslinks. Keine Zugangsdaten oder privaten Schlüssel in den zur Veröffentlichung ausgewählten Dateien erkannt. Die gewünschte öffentliche Namensangabe steht bewusst in den Urhebervermerken.

Generierte Dateien der ignorierten lokalen Testumgebung enthalten benutzerspezifische Installationspfade. Diesen Ordner weder einchecken noch mitliefern. Für die Weitergabe ausschließlich die geprüfte Quellauswahl verwenden. Musterprüfungen können unbekannte Formate oder verschleierte Geheimnisse übersehen.

**Git-Historie zum damaligen Prüfzeitpunkt:** Vor der Einrichtung des GitHub-Repositories erkannte Git im Projekt keinen Arbeitsbaum. Auch in den Unterordnern war kein .git vorhanden. Es standen keine Commits, Branches, Tags oder Reflogs zur Prüfung bereit. Vor dem ersten Push den tatsächlichen Index prüfen. Wird eine frühere Historie importiert, vor Weitergabe sämtliche erreichbaren Revisionen, weitere Referenzen, Reflogs und gegebenenfalls Git-LFS-Inhalte separat prüfen. Bei einem bestätigten Fund zuerst betroffene Zugangsdaten sperren oder austauschen.

## Funktionstests und verbleibende Grenzen

Nach Ergänzung der Lizenzhinweise bestanden vier Bash-/Vorprüfungstests und 21 Python-Tests. Der Test der tatsächlichen Linux-Peer-UID wurde übersprungen. Keine Neuinstallation auf Ubuntu vorgenommen. Die [praktische Abnahme](phase1.md) und die versionsgenaue Prüfung einer späteren System- oder Geräteauslieferung bleiben offen.
