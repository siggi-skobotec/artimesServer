# ArtimesServer v0.1

ArtimesServer zeigt Systeminformationen, Datenträger und deren Gesundheitszustand im Browser an.

**Der Prototyp ist nur für Testserver vorgesehen.** Die Weboberfläche liest System- und Laufwerksdaten aus. Sie verändert keine Datenträger.

## Installation

Du benötigst Ubuntu Server 26.04.x LTS, Internetzugang, Git und ein Konto mit sudo-Rechten.

### 1. Herunterladen

Führe auf dem Testserver in einem leeren Ordner **eine** der beiden Varianten aus.

**Mit Git**

```bash
git clone https://github.com/siggi-skobotec/artimesServer.git
```

**Mit wget und Git**

```bash
wget https://raw.githubusercontent.com/siggi-skobotec/artimesServer/main/install.sh
bash install.sh --download
```

### 2. Installieren

```bash
cd artimesServer
sudo bash install.sh --check && sudo bash install.sh --install
```

Lege für beide Webkonten je ein Passwort mit 10 bis 256 Zeichen fest. Die Eingabe bleibt unsichtbar. Dein Ubuntu-Passwort bleibt unverändert.

- `admin` sieht alle Systemdetails einschließlich der Seriennummern der Laufwerke.
- `user` sieht eine Übersicht zu Speicherplatz und Laufwerkszustand.

### 3. Weboberfläche öffnen

Öffne die angezeigte HTTPS-Adresse, zum Beispiel `https://192.168.1.50:8443`. Melde dich mit `admin` oder `user` und dem zugehörigen Passwort an.

Caddy erstellt zunächst ein lokales Zertifikat. Falls der Browser warnt, [prüfe das Zertifikat vor der Anmeldung](docs/betrieb.md#zugriff). Für einen eigenen Domainnamen unterstützt Caddy [Let’s Encrypt](docs/netz.md#domain-einrichten).

**Zugriffsschutz:** Der Managementport ist auf allen Netzwerkschnittstellen erreichbar. Wenn du nur lokalen Zugriff möchtest, sperre eingehende Internetverbindungen auf diesen Port für IPv4 und IPv6 in der Firewall.

## Datenträger ausblenden

Klicke als `admin` unter **Physische Datenträger** beim gewünschten Laufwerk auf **Ausblenden**. Die Auswahl gilt für beide Konten. Unter **Ausgeblendete Datenträger** kannst du das Laufwerk wieder einblenden.

## Aktualisieren

Im Ordner `artimesServer` den neuen Stand abrufen und prüfen.

```bash
bash install.sh --fetch
sudo bash install.sh --check
```

Wenn die angezeigten Änderungen passen, führe `sudo bash install.sh --install` erneut aus. Konten, Port und Domain bleiben erhalten.

## Dokumentation

- [Betrieb, Updates und Passwort zurücksetzen](docs/betrieb.md)
- [Anforderungen](docs/anforderungen.md) und [Netzwerk](docs/netz.md)
- [Entwicklungsregeln](AGENTS.md), [Machbarkeit](docs/FEASIBILITY.md) und [Roadmap](docs/ROADMAP.md)
- [Testbericht zu Phase 1](docs/phase1.md)

## Lizenz

Copyright © 2026 Siegurt Skoda (SkoBoTec UG).

ArtimesServer steht unter der [GNU GPL Version 3 oder höher](LICENSE) (`GPL-3.0-or-later`).

[Urheberhinweise](NOTICE) · [Lizenzen der Fremdsoftware](docs/THIRD_PARTY_NOTICES.md)
