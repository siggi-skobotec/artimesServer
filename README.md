# ArtimesServer v0.1

ArtimesServer ist eine autonome Server-Appliance für Privathaushalte, Selbstständige und kleine Unternehmen. Alle Managementkomponenten laufen auf einem dedizierten Ubuntu Server 26.04.x LTS. Für die lokale Entwicklung erfolgt der Browserzugriff über einen SSH-Tunnel.

**Phase 1 · lesender Entwicklungsprototyp** – keine Produktionsfreigabe. Nur für eine ausdrücklich vorgesehene Ubuntu-Server-Testumgebung. Keine automatische öffentliche Freigabe.

[Phase-1-Bericht und offene Abnahme](docs/phase1.md) · [Installation und SSH-Tunnel](docs/betrieb.md) · [Spätere Domain- und Proxyintegration](docs/netz.md)

## Dokumentation

- [Entwicklungsregeln](AGENTS.md)
- [Fachliche Anforderungen und Weboberfläche](docs/anforderungen.md)
- [Installation, lokale Schnittstelle, Updates und Wiederherstellung](docs/betrieb.md)
- [Machbarkeit, Grenzen und offene Entscheidungen](FEASIBILITY.md)
- [Phase 1 und spätere Abnahmeschritte](ROADMAP.md)

Das Verzeichnis artimesServer bildet die vollständige Projektwurzel für das spätere Codeberg-Repository.

## Lizenz

Copyright © 2026 Siegurt Skoda (SkoBoTec UG).

ArtimesServer steht unter der **GNU General Public License, Version 3 oder nach eigener Wahl jeder späteren Version** (`GPL-3.0-or-later`). Die Software wird ohne Gewährleistung im Umfang der Lizenz bereitgestellt.

Der vollständige Lizenztext steht in [LICENSE](LICENSE). [NOTICE](NOTICE) beschreibt die Herkunft und Urheberschaft. Für Fremdsoftware gelten die [jeweiligen Lizenzbedingungen](THIRD_PARTY_NOTICES.md).
