# ArtimesServer v0.1

ArtimesServer ist eine autonome Server-Appliance für Privathaushalte, Selbstständige und kleine Unternehmen. Alle Managementkomponenten laufen auf einem dedizierten Ubuntu Server 26.04.x LTS. Für die lokale Entwicklung erfolgt der Browserzugriff über einen SSH-Tunnel.

**Phase 1 · lesender Entwicklungsprototyp** – keine Produktionsfreigabe. Nur für eine ausdrücklich vorgesehene Ubuntu-Server-Testumgebung. Keine automatische öffentliche Freigabe.

## Installation

Vorausgesetzt werden **Ubuntu Server 26.04.x LTS** mit systemd, ein Konto mit sudo-Rechten, Internetzugang und SSH für den späteren Browserzugriff. Alle Installationsbefehle auf dem Testserver ausführen. Fehlende Werkzeuge lassen sich mit `sudo apt-get update && sudo apt-get install -y git wget ca-certificates less` nachinstallieren.

### 1. Projekt herunterladen

In einem leeren Arbeitsordner als normaler Benutzer ausführen. Der direkte Git-Klon lädt alle benötigten Dateien einschließlich `install.sh`.

```bash
git clone --single-branch --branch main https://github.com/siggi-skobotec/artimesServer.git
```

**Alternative mit wget** · Die [Rohdatei](https://raw.githubusercontent.com/siggi-skobotec/artimesServer/main/install.sh) enthält das Bash-Skript. Die GitHub-Seite mit `/blob/` liefert HTML.

```bash
wget --https-only -O install.sh https://raw.githubusercontent.com/siggi-skobotec/artimesServer/main/install.sh
less install.sh
```

Nach erfolgreichem Download und Prüfung des Skripts den restlichen Quellcode mit Git laden. Dieser Schritt benötigt kein sudo.

```bash
bash install.sh --download
```

Beide Wege erzeugen den Unterordner `artimesServer`. Das einzelne Skript reicht für die Installation nicht aus.

### 2. Voraussetzungen prüfen und installieren

```bash
cd artimesServer
less install.sh
sudo bash install.sh --check
```

Den Quellstand vor der Installation prüfen. Erst nach erfolgreicher Vorprüfung fortfahren.

```bash
sudo bash install.sh --install
sudo artimesctl status
```

Der Installer richtet die gemeinsame Python-Umgebung und beide systemd-Dienste ein. Er fragt die Passwörter für `admin` und `user` zweimal verdeckt ab (je 15–256 Zeichen). Die Basisinstallation formatiert keine Datenträger. Für einen anderen Managementport bei beiden Aufrufen beispielsweise `--port 9443` ergänzen.

### 3. Weboberfläche öffnen

Auf dem **Bedienrechner** die SSH-Verbindung öffnen. `BENUTZER` und `SERVER` durch den Linux-Benutzernamen und den Hostnamen oder die IP-Adresse ersetzen. Den SSH-Hostschlüssel vor der ersten Anmeldung unabhängig vergleichen.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8443:127.0.0.1:8443 BENUTZER@SERVER
```

Das Terminal offen lassen und [http://127.0.0.1:8443](http://127.0.0.1:8443) im Browser öffnen. Bei einem anderen Port beide Portangaben und die Browseradresse anpassen. Der Webdienst lauscht ausschließlich auf dem Server-Loopback. SSH verschlüsselt die Verbindung zwischen den Rechnern.

## Dokumentation

- [Phase-1-Bericht und offene Abnahme](docs/phase1.md)
- [Spätere Domain- und Proxyintegration](docs/netz.md)
- [Entwicklungsregeln](AGENTS.md)
- [Fachliche Anforderungen und Weboberfläche](docs/anforderungen.md)
- [Installation, lokale Schnittstelle, Updates und Wiederherstellung](docs/betrieb.md)
- [Machbarkeit, Grenzen und offene Entscheidungen](docs/FEASIBILITY.md)
- [Phase 1 und spätere Abnahmeschritte](docs/ROADMAP.md)

Der Anwendungscode liegt in `src/`, die Dienstdefinitionen in `systemd/`, die Tests in `tests/` und die Projektdokumentation in `docs/`.

## Lizenz

Copyright © 2026 Siegurt Skoda (SkoBoTec UG).

ArtimesServer steht unter der **GNU General Public License, Version 3 oder nach eigener Wahl jeder späteren Version** (`GPL-3.0-or-later`). Die Software wird ohne Gewährleistung im Umfang der Lizenz bereitgestellt.

Der vollständige Lizenztext steht in [LICENSE](LICENSE). [NOTICE](NOTICE) beschreibt die Herkunft und Urheberschaft. Für Fremdsoftware gelten die [jeweiligen Lizenzbedingungen](docs/THIRD_PARTY_NOTICES.md).
