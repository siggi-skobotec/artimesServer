# ArtimesServer – verbindliche Entwicklungsregeln

KISS hat Vorrang. Eine standardisierte Stand-alone-Appliance für Privatpersonen, Selbstständige und kleine Unternehmen. Ein Projekt, eine Freigabe, eine aktive Python-venv. Keine universelle Fremdsystemverwaltung. Vorhandene Linux-Funktionen und freie Software bevorzugen. Keine vorsorglichen Plugins, eigenen Scheduler oder zentralen Pflichtdienste.

## Geltung und Arbeitsweise

- Für Gestaltung und Prüfung der Weboberfläche gilt die [Desktop-Designrichtlinie](docs/anforderungen.md#designrichtlinie-für-die-weboberfläche). Mobile Ansichten sind eine separate, optionale Aufgabe.

- Eigene Quell-, Konfigurations- und Testdateien ausführlich auf Englisch kommentieren. Zweck, Annahmen und Folgen erklären. Logische Schritte mit Leerzeilen trennen und komplexe Bedingungen aufteilen. Besonders bei `install.sh` hat Lesbarkeit Vorrang.
- Beim Wegfall einer verwalteten Datei ihren historischen Zielpfad in `src/deploy.py` für spätere Updates erhalten. Löschungen nur für unveränderte, durch das bisherige Manifest belegte Kopien vorsehen und mit synthetischen Daten testen.

- Eigene Quelldateien unter GPL-3.0-or-later mit SPDX-Kennung und Verweis auf [NOTICE](NOTICE) führen. [LICENSE](LICENSE) unverändert erhalten. Fremde Hinweise und Lizenzen bewahren. Bei Abhängigkeitsänderungen auch indirekte Bestandteile prüfen und [THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md) aktualisieren.

- [Fachanforderungen](docs/anforderungen.md) und [Betriebsregeln](docs/betrieb.md) mitlesen. [Machbarkeit](docs/FEASIBILITY.md) und [Roadmap](docs/ROADMAP.md) trennen Vorschläge, Entscheidungen und Tests. Architekturänderungen abstimmen.
- Phase 1a–1e und die Implementierung von [Phase 2](docs/phase2.md) sind beauftragt. Testdaten nur in Tests. Schreibende Speicheroperationen ausschließlich nach serverseitiger Prüfung und einmaliger Bestätigung des konkreten Plans. Automatisierte Tests ausschließlich mit simulierten Geräten. Spätere Phasen gesondert freigeben. Keine Installation am N1, destruktiven Eingriffe, Remotes, Veröffentlichung oder Lizenzfestlegung ohne Freigabe. Bestand prüfen, nichts ungefragt überschreiben, im Projektbereich bleiben.
- Nur Ubuntu Server 26.04.x LTS einschließlich regulärer HWE-Kernel, amd64 und arm64 berücksichtigen. Keine Herstellertreiber oder automatischen Releasewechsel. Hardwarefähigkeiten statt Modelllisten prüfen.
- install.sh in einfachem Bash für Einrichtung und Reparatur. Fachlogik in Python aus Ubuntu, modular und testbar, öffentliche Schnittstellen typisieren, Klassen nur bei Nutzen. Standardbibliothek zuerst, notwendige Pakete festlegen und prüfen. venv am Ziel erzeugen, nie kopieren oder versionieren.
- Management Daemon mit erforderlichen Root-Rechten ohne Netzwerk-API. Webdienst immer unprivilegiert, serverseitige Rollenprüfung, HTTPS über Caddy auf allen Schnittstellen, Anwendung nur per Unix-Socket. Beide unabhängig über systemd betreiben. Webdienst und artimesctl nutzen nur validierte lokale Operationen. Peer und Rechte im Daemon selbst prüfen. Keine freie Befehlsausführung.
- Alle Managementkomponenten auf SYSTEM. Ohne Docker, Produktivdatenträger, Bedienrechner oder Master betriebsfähig bleiben. Kritische Jobs persistent serialisieren, nach Ausfällen Istzustand prüfen. Fehler verständlich und ohne Geheimnisse protokollieren. Schreiblast begrenzen.
- Datensicherheit vor Komfort. SYSTEM samt allen Trägern schützen. Fremdkonfigurationen, Identitäten und Daten bewahren. Bei Zweifel Änderungen sperren. Destruktive Aktionen einzeln am aktuellen Objekt bestätigen lassen. Keine verlustbehaftete Autoreparatur.
- Programm, Konfiguration, Geheimnisse und Kundendaten trennen. Keine Zugangsdaten in Git, Dokumentation, URLs, Logs oder Prozessargumenten. Reproduzierbar installieren, letzten funktionierenden Stand offline erhalten. Wiederherstellung ohne Artimes auf anderer Hardware ermöglichen. Tests nur mit synthetischen Daten und isolierten Laborgeräten.

- [Netz- und Freigabevorgaben](docs/netz.md) beachten. Produktivbetrieb erfordert öffentliche Kundenanwendungen mit gültigem DNS und HTTPS. Keine automatischen Portfreigaben. Der Betreiber regelt die Erreichbarkeit des Managementports per Firewall (IPv4 und IPv6). SSH bleibt unabhängig. Joker.com ist der einzige geplante native DDNS-Anbieter. Entwicklung nur mit bewusst ausgelösten Updates aus vertrauenswürdiger Quelle auf Testsystemen.
