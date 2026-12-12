# ArtimesServer v0.1

ArtimesServer zeigt Systeminformationen, Datenträger und deren Gesundheitszustand im Browser an.

**Der Prototyp ist nur für Testserver vorgesehen.** Die Weboberfläche bietet ausschließlich Lesezugriff.

## Installation

Du benötigst Ubuntu Server 26.04.x LTS, Internetzugang, Git, SSH und ein Konto mit sudo-Rechten.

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

Lege während der Installation je ein Passwort für `admin` und `user` fest (15–256 Zeichen).

### 3. Weboberfläche öffnen

Öffne auf deinem Rechner einen SSH-Tunnel. Ersetze `BENUTZER` durch deinen Linux-Benutzernamen und `SERVER` durch den Hostnamen oder die IP-Adresse des Servers.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8443:127.0.0.1:8443 BENUTZER@SERVER
```

Lass das Terminal offen und rufe [http://127.0.0.1:8443](http://127.0.0.1:8443) im Browser auf.

## Dokumentation

- [Betrieb, Updates und Passwort zurücksetzen](docs/betrieb.md)
- [Anforderungen](docs/anforderungen.md) und [Netzwerk](docs/netz.md)
- [Entwicklungsregeln](AGENTS.md), [Machbarkeit](docs/FEASIBILITY.md) und [Roadmap](docs/ROADMAP.md)
- [Testbericht zu Phase 1](docs/phase1.md)

## Lizenz

Copyright © 2026 Siegurt Skoda (SkoBoTec UG).

ArtimesServer steht unter der [GNU GPL Version 3 oder höher](LICENSE) (`GPL-3.0-or-later`).

[Urheberhinweise](NOTICE) · [Lizenzen der Fremdsoftware](docs/THIRD_PARTY_NOTICES.md)
