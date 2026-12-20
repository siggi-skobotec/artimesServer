# ArtimesServer v0.1

ArtimesServer zeigt Systeminformationen, Datenträger und deren Gesundheitszustand im Browser an.

**Der Prototyp ist nur für Testserver vorgesehen.** Die Speicherverwaltung kann ganze Datenträger löschen. Die praktische Abnahme auf Ubuntu steht noch aus.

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

- `admin` sieht alle Systemdetails und kann neue Btrfs-Verbünde erstellen.
- `user` sieht eine Übersicht zu Speicherplatz und Laufwerkszustand.

### 3. Weboberfläche öffnen

Öffne die angezeigte HTTPS-Adresse, zum Beispiel `https://192.168.1.50:8443`. Melde dich mit `admin` oder `user` und dem zugehörigen Passwort an.

Caddy erstellt zunächst ein lokales Zertifikat. Falls der Browser warnt, [prüfe das Zertifikat vor der Anmeldung](docs/betrieb.md#zugriff). Für einen eigenen Domainnamen unterstützt Caddy [Let’s Encrypt](docs/netz.md#domain-einrichten).

**Zugriffsschutz:** Der Managementport ist auf allen Netzwerkschnittstellen erreichbar. Wenn du nur lokalen Zugriff möchtest, sperre eingehende Internetverbindungen auf diesen Port für IPv4 und IPv6 in der Firewall.

## Speicher verwalten

Öffne als `admin` **Speicher verwalten**. Wähle Laufwerke, Namen, Redundanz und Verwendungszwecke und klicke auf **Plan prüfen**. Bis dahin bleiben die Datenträger unverändert.

**Die Bestätigung löscht die Daten auf allen im Plan aufgeführten Laufwerken.** Prüfe zuerst die Gerätekennungen und deine Sicherung. Verwende vor der praktischen Abnahme nur eine isolierte VM mit entbehrlichen Testlaufwerken.

## Nextcloud einrichten

Der Installer richtet Docker auf einem frischen Testserver ein. Eine bestehende Docker-Installation wird nicht übernommen. Docker bleibt bis zur Einbindung eines Speicherpools mit dem Zweck **DOCKER** gesperrt.

1. Richte im lokalen DNS `cloud.home.arpa` für die LAN-Adresse des Servers ein.
2. Öffne als `admin` **Anwendungen → Anwendung hinzufügen → Nextcloud einrichten** und bestätige die Installation.
3. Rufe am Server mit `sudo artimesctl applications setup` das Einrichtungspasswort ab. Melde dich auf `https://cloud.home.arpa` als `setup` mit diesem Passwort an.
4. Lege im Nextcloud-Assistenten dein eigenes Administratorkonto an. Prüfe anschließend unter **Anwendungen** den Status.

Die [Anleitung und der Testbericht](docs/docker.md) beschreiben Zertifikate, Sicherungen und die noch ausstehende Abnahme. Verwende vorerst nur Testdaten.

## DDNS & HTTPS

Bei Adresswechseln aktualisiert ArtimesServer die HTTPS-Verwaltung automatisch. Unter **Übersicht → Netzwerk & Erreichbarkeit** findest du den [Netzwerkstatus](docs/netzwerkmonitor.md).

Für eine öffentliche Nextcloud-Domain bei Joker.com DynDNS aktivieren und DynA (IPv4), DynAAAA (IPv6) oder beide einrichten. Unter **DDNS & HTTPS** die passenden Adressfamilien wählen, die separaten DynDNS-Zugangsdaten eintragen und **Speichern und abgleichen** wählen.

ArtimesServer prüft die DNS-Einträge standardmäßig alle fünf Minuten. Caddy benötigt für Let’s Encrypt von außen erreichbares TCP 443 auf jeder veröffentlichten Adresse. [Einrichtung und Zertifikatsprüfung](docs/netz.md#ddns-für-nextcloud)

## DATA sichern

Unter **Anwendungen → Anwendung hinzufügen → BackupServer einrichten** das separate BACKUP-Ziel wählen, ein eigenes Backup-Passwort vergeben und den Zeitplan festlegen. Das Passwort außerhalb des Servers aufbewahren. **Einrichten und jetzt sichern** startet die erste Sicherung aller DATA-Pools.

ArtimesServer sichert die verwaltete Nextcloud-Datenbank bei jedem Lauf als frischen SQL-Dump zusammen mit DATA. Es bleiben 7 Tages-, 4 Wochen- und 12 Monatsstände. Nextcloud-Dateien und Konfiguration auf DOCKER benötigen zusätzlich eine eigene Sicherung. [Anleitung und Wiederherstellung](docs/data-backup.md)

## Datenträger ausblenden

Klicke als `admin` unter **Physische Datenträger** beim gewünschten Laufwerk auf **Ausblenden**. Die Auswahl gilt für beide Konten. Unter **Ausgeblendete Datenträger** kannst du das Laufwerk wieder einblenden. Der Anzeigefilter schützt kein Laufwerk vor der Auswahl in der Speicherverwaltung.

## Aktualisieren

Im Ordner `artimesServer` den neuen Stand abrufen und prüfen.

```bash
bash install.sh --fetch
sudo bash install.sh --check
```

Wenn die angezeigten Änderungen passen, führe `sudo bash install.sh --update` aus. Konten, Port und Domain bleiben erhalten.

### Speicherauftrag angehalten

Bei `ERROR` prüfe unter **Speicherverwaltung** den letzten Schritt und die [Fehlernummer](docs/fehlernummern.md). Falls die Fehlerbehebung ein Update benötigt, verwende nach der Vorprüfung `sudo bash install.sh --update`. Die Wartung bleibt dabei aktiv.

Mit **Prüfen und fortsetzen** verwendest du das angelegte Btrfs ohne erneute Formatierung. **Auftrag abbrechen und Wartungsmodus beenden** verwirft einen noch nicht eingebundenen oder eingetragenen Auftrag. Bereits vorgenommene Änderungen bleiben bestehen. [Details zur Wiederaufnahme](docs/phase2.md#wartungsmodus-und-ausfälle)

## Dokumentation

- [Anwendungen, Funktionsprüfungen und Systemauslastung](docs/anwendungen.md)
- [Betrieb, Updates und Passwort zurücksetzen](docs/betrieb.md)
- [Anforderungen](docs/anforderungen.md) und [Netzwerk](docs/netz.md)
- [Entwicklungsregeln](AGENTS.md), [Machbarkeit](docs/FEASIBILITY.md) und [Roadmap](docs/ROADMAP.md)
- [Testbericht zu Phase 1](docs/phase1.md) und [Speicherverwaltung in Phase 2](docs/phase2.md)

## Lizenz

Copyright © 2026 Siegurt Skoda (SkoBoTec UG).

ArtimesServer steht unter der [GNU GPL Version 3 oder höher](LICENSE) (`GPL-3.0-or-later`).

[Urheberhinweise](NOTICE) · [Lizenzen der Fremdsoftware](docs/THIRD_PARTY_NOTICES.md)

## Systemmenü

Unter **System** können Administratoren die [Laufwerksanzeigen der LincStation N1](docs/n1-leds.md) einrichten, ArtimesServer aktualisieren und den Server neu starten. Jede Änderung erfordert eine Bestätigung und das ArtimesServer-Adminpasswort.

Beim Öffnen oder Aktualisieren der Systemseite vergleicht Artimes die installierte Git-Kennung mit `main` auf GitHub. Der Verwaltungsdienst speichert das Ergebnis auch bei Fehlern für zwei Minuten über alle Browser hinweg. Die Prüfung installiert nichts.

- **Update starten** lädt den aktuellen Stand von `main` aus diesem GitHub-Projekt über `git pull --ff-only` in ein separates temporäres Verzeichnis und führt `install.sh --update` als root aus. Das setzt Vertrauen in den veröffentlichten Quellstand voraus. Das persönliche Git-Verzeichnis bleibt unverändert. Der installierte Commit muss in der Historie von `main` liegen.
- **Server neu starten** trennt alle Verbindungen. Vorher offene Dokumente speichern. Während laufender Speicheraufträge sind Update und Neustart gesperrt.

Nach einem Update die Systemseite erneut aufrufen und den letzten Auftrag prüfen. Bei Fehlern hilft `sudo journalctl -u artimes-system-job`.
