# ArtimesServer – Docker-Infrastruktur und automatische Bereitstellung von Serverpaketen

## 1. Aufgabenstellung

ArtimesServer wird um eine vollständige Verwaltung von Docker-basierten Serveranwendungen erweitert.

Ziel ist es, dem Administrator eine möglichst einfach zu bedienende Plattform bereitzustellen, auf der komplexe Serveranwendungen ohne Kenntnisse von Docker, Linux, Datenbanken oder Webservern installiert und betrieben werden können.

ArtimesServer übernimmt:

- Installation der Docker-Infrastruktur.
- Integration in die vorhandene Storage-Pool-Verwaltung.
- Bereitstellung von Serverpaketen.
- Automatische Konfiguration der Container.
- Verwaltung der Zugangsdaten.
- Überwachung der Anwendungen.
- Automatische Aktualisierung.
- Wiederherstellung nach fehlgeschlagenen Updates.
- Regelmäßige Datenbank-Dumps.
- Vorbereitung der Anwendungen für ein späteres übergeordnetes Backup-System.

In dieser Entwicklungsphase wird ausschließlich das Serverpaket **Nextcloud** implementiert.

Die Infrastruktur soll jedoch so aufgebaut werden, dass weitere Serverpakete später mit möglichst geringem Entwicklungsaufwand hinzugefügt werden können.

## 2. Bestehende Projektarchitektur

Vor Beginn der Implementierung ist die vorhandene Projektstruktur zu analysieren.

Insbesondere sind zu berücksichtigen:

- Bestehendes Installationsscript.
- Management-Daemon.
- CLI und Kommunikationsschnittstellen.
- Administrationsoberfläche.
- Benutzer- und Rechteverwaltung.
- Wartungsmodus.
- Festplattenverwaltung.
- Storage-Pools.
- BTRFS-Dateisysteme.
- Bestehende Konfigurationsdateien.
- Logging und Fehlerbehandlung.

Bereits vorhandene Funktionen sind weiterzuverwenden und gegebenenfalls sinnvoll zu erweitern.

Es sollen keine redundanten Management-Dienste und keine konkurrierenden Konfigurationssysteme geschaffen werden.

Die unterstützte Zielplattform bleibt ausschließlich Ubuntu Server 26.04 LTS einschließlich aller zugehörigen Point Releases.

Andere Distributionen und Ubuntu-Interim-Releases werden nicht unterstützt.

Die Implementierung soll grundsätzlich architekturunabhängig sein und insbesondere AMD64 und ARM64 berücksichtigen, soweit die verwendeten Images verfügbar sind.

## 3. Grundlegende Docker-Philosophie

Für sämtliche durch ArtimesServer verwalteten Container gilt:

**Ein Container ist eine jederzeit austauschbare Betriebseinheit und darf keine unersetzbaren Daten enthalten.**

Die vollständige Betriebskonfiguration eines Containers muss aus seiner Startkonfiguration und den explizit eingebundenen persistenten Daten hervorgehen.

Es gelten folgende verbindliche Grundsätze:

1. Verwendung unveränderter offizieller beziehungsweise vom jeweiligen Hersteller gepflegter Docker-Images.
2. Keine eigenen Docker-Images, solange die Original-Images den benötigten Funktionsumfang bereitstellen.
3. Keine manuellen Veränderungen innerhalb laufender Container.
4. Keine Aktualisierung von Softwarepaketen innerhalb von Containern mittels APT oder vergleichbarer Paketverwaltungen.
5. Konfiguration bevorzugt über Docker Compose, Umgebungsvariablen und Startparameter.
6. Falls erforderlich, Einbindung von Konfigurationsdateien über Bind Mounts.
7. Von Anwendungen selbst erzeugte persistente Konfigurationsdateien werden ebenfalls außerhalb der Container gespeichert.
8. Sämtliche unersetzbaren Anwendungsdaten müssen auf dem vorgesehenen Storage-Pool liegen.
9. Container werden bei Aktualisierungen ersetzt, nicht nachträglich modifiziert.
10. Die vollständige Wiederherstellung einer Anwendung aus ihrer Paketdefinition, Startkonfiguration, ihren Secrets und persistenten Daten muss möglich sein.

Automatisierte Aufrufe offizieller Administrationsschnittstellen innerhalb von Containern, beispielsweise Nextcloud OCC oder `mariadb-dump`, sind ausdrücklich erlaubt.

Dabei handelt es sich nicht um manuelle Änderungen am Container-Image.

### 3.1 Priorität der Konfigurationsmöglichkeiten

Die Konfiguration soll in folgender Reihenfolge erfolgen:

| Priorität | Konfigurationsmechanismus |
|---|---|
| 1 | Umgebungsvariablen |
| 2 | Startparameter |
| 3 | Extern bereitgestellte Konfigurationsdateien |
| 4 | Offizielle Administrationsschnittstellen |
| 5 | Persistenter, von der Anwendung erzeugter Zustand |

Konfigurationsdateien sollen nicht unnötig erzeugt werden, wenn entsprechende Startparameter verfügbar sind.

Von ArtimesServer vorgegebene Konfigurationsdateien sind möglichst schreibgeschützt einzubinden.

Von der Anwendung selbst erzeugte Konfigurationsdateien müssen dagegen beschreibbar bleiben.

## 4. Docker-Grundinstallation

Das vorhandene Installationsscript von ArtimesServer ist zu erweitern.

Es soll automatisch die notwendige Docker-Infrastruktur installieren.

Hierzu gehören insbesondere:

- Docker Engine.
- Docker CLI.
- containerd.
- Docker Compose V2.
- Erforderliche Systemwerkzeuge.
- Zstandard zur Kompression von Datenbanksicherungen.

Docker soll bevorzugt über das offizielle Docker-APT-Repository für die unterstützte Ubuntu-Version installiert werden.

Die Installation muss wiederholbar und idempotent sein.

Ein erneuter Aufruf des Installationsscripts darf keine bestehende Docker-Konfiguration oder Anwendungsinstallation zerstören.

Versionskonflikte mit bereits vorhandenen Docker-Installationen müssen erkannt und verständlich gemeldet werden.

Es dürfen keine fremden Container oder vorhandenen Docker-Daten ungefragt gelöscht werden.

### 4.1 Verhalten ohne Storage-Pool

Docker darf erst in Betrieb genommen werden, wenn ein gültiger Storage-Pool mit der Kennzeichnung `docker` vorhanden und erfolgreich gemountet ist.

Die Softwarepakete dürfen bereits vorher installiert werden.

Es ist jedoch sicherzustellen, dass Docker und containerd während der Paketinstallation nicht unkontrolliert mit ihren Standardspeicherpfaden gestartet werden.

Solange kein gültiger Docker-Pool existiert:

- Bleibt die Docker-Infrastruktur deaktiviert.
- Werden keine Anwendungs-Images heruntergeladen.
- Werden keine Container gestartet.
- Wird der Administrator im Docker-Reiter über den fehlenden Storage-Pool informiert.

Auch ein durch APT ausgelöster Dienstneustart darf diese Schutzmechanismen nicht umgehen.

## 5. Integration in die Storage-Pool-Verwaltung

Die bereits implementierte Storage-Pool-Verwaltung ist weiterzuverwenden.

Wie bereits festgelegt, darf gleichzeitig nur ein Storage-Pool die Kennzeichnung `docker` besitzen.

Sobald dieser Pool eingerichtet und gemountet wurde, müssen die Docker-Speicherpfade automatisch konfiguriert werden.

Es sind insbesondere folgende Speicherbereiche zu berücksichtigen:

- Docker Engine.
- Docker-Images.
- Container-Layer.
- containerd.
- Docker-Volumes.
- Persistente Anwendungsdaten.
- Anwendungsbezogene Konfigurationen.
- Datenbank-Dumps.
- Anwendungs-Snapshots.

### 5.1 Docker-Speicherpfade

Als Orientierung dient folgende Verzeichnisstruktur:

    <docker-pool>/
    ├── engine/
    ├── containerd/
    └── applications/

Die tatsächlichen Pfade sind aus der bestehenden Storage-Pool-Konfiguration abzuleiten.

Sie dürfen nicht mehrfach unabhängig voneinander fest hinterlegt werden.

Docker `data-root` muss entsprechend konfiguriert werden.

Zusätzlich ist ausdrücklich der Speicherpfad von containerd zu berücksichtigen. Bei aktuellen Docker-Versionen befinden sich Images und Container-Snapshots gegebenenfalls im separaten containerd Image Store.

Die Eignung des verwendeten Storage-Treibers beziehungsweise Snapshotters für BTRFS ist zu überprüfen.

Es soll keine unnötige zusätzliche RAID- oder Dateisystemebene geschaffen werden.

### 5.2 Schutz der Systemplatte

Dieser Punkt ist sicherheitskritisch.

Falls der Docker-Pool nicht verfügbar ist, darf Docker niemals auf der Systemplatte in einem leeren Mountpoint weiterarbeiten.

Es sind geeignete systemd-Abhängigkeiten und zusätzliche Mountpoint-Prüfungen einzurichten.

Vor jeder relevanten Operation muss geprüft werden:

- Existiert der konfigurierte Pool?
- Ist der Pool tatsächlich gemountet?
- Handelt es sich um das erwartete Dateisystem beziehungsweise die erwartete Pool-Identität?
- Ist der Pool beschreibbar?
- Ist ausreichend Speicherplatz verfügbar?

Die bloße Existenz eines Verzeichnisses ist keine ausreichende Prüfung.

Dies gilt insbesondere für:

- Systemstart.
- Docker-Start.
- Containerinstallation.
- Updates.
- Datenbanksicherungen.
- Snapshot-Erstellung.
- Wiederherstellungen.

Bei Fehlern muss die Operation abgebrochen werden.

Der Administrator erhält eine entsprechende Meldung.

Die Systemplatte darf im Rahmen dieser Implementierung weder neu partitioniert noch formatiert werden.

### 5.3 Änderungen der Pool-Konfiguration

Falls bereits Docker-Anwendungen vorhanden sind, darf eine Änderung oder Entfernung der Docker-Kennzeichnung nicht ohne Weiteres durchgeführt werden.

Eine bestehende Installation darf dadurch nicht versehentlich gelöscht oder unbrauchbar gemacht werden.

Die bestehende Festplattenverwaltung ist um entsprechende Abhängigkeitsprüfungen zu ergänzen.

Eine automatische Migration vollständiger Docker-Pools ist in dieser Phase noch nicht erforderlich.

## 6. Neues Adminmenü: Docker

In der vorhandenen Administrationsoberfläche ist ein neuer Reiter mit der Bezeichnung **Docker** einzurichten.

Die Darstellung soll sich an der bestehenden Benutzeroberfläche orientieren.

Der Docker-Reiter soll keine vollständige Portainer-Alternative werden.

Der Schwerpunkt liegt auf der Verwaltung vollständiger Serveranwendungen.

### 6.1 Allgemeiner Docker-Status

Folgende Informationen sollen angezeigt werden:

- Docker installiert oder nicht installiert.
- Docker Engine aktiv oder inaktiv.
- Installierte Docker-Version.
- Docker-Compose-Version.
- Verwendeter Storage-Pool.
- Verwendete Speicherpfade.
- Verfügbarer Speicherplatz.
- Speicherverbrauch der Docker-Infrastruktur.
- Anzahl installierter Serverpakete.
- Anzahl laufender Container.
- Status automatischer Updates.

### 6.2 Verfügbare Serverpakete

In diesem Bereich werden installierbare Anwendungen angeboten.

Aktuell existiert ausschließlich:

**Nextcloud – vollständiger Cloud-Server mit Office- und AppAPI-Unterstützung**

Das Serverpaket enthält sämtliche vorgesehenen Komponenten.

Eine individuelle Auswahl einzelner Bestandteile ist in dieser Entwicklungsphase ausdrücklich nicht vorgesehen.

Die Oberfläche soll dennoch so aufgebaut werden, dass später weitere Serverpakete hinzugefügt werden können.

### 6.3 Installierte Serverpakete

Für installierte Serverpakete sollen mindestens folgende Funktionen bereitgestellt werden:

- Status anzeigen.
- Anwendung öffnen.
- Starten.
- Stoppen.
- Neustarten.
- Aktualisierung suchen.
- Aktualisierung auslösen.
- Datenbanksicherung auslösen.
- Protokolle anzeigen.
- Technische Details anzeigen.
- Zugangsdaten geschützt anzeigen.
- Installationsreport herunterladen.
- Anwendung deinstallieren.

Die einzelnen Container sollen in einer aufklappbaren Detailansicht dargestellt werden.

Dabei sind insbesondere Image, Version, Status, Healthcheck und Ressourcenverbrauch anzuzeigen.

Der Administrator soll im Normalbetrieb nicht jeden Container einzeln verwalten müssen.

Start, Stop und Neustart erfolgen grundsätzlich auf Ebene des vollständigen Anwendungspakets.

Ein bewusst gestopptes Paket darf durch den automatischen Updater oder einen gewöhnlichen Systemneustart nicht unbeabsichtigt wieder in Betrieb genommen werden.

## 7. Allgemeines Serverpaket-System

Serverpakete sind deklarativ zu beschreiben.

Die Verwaltung der Pakete soll generisch aufgebaut werden.

Nextcloud darf nicht vollständig fest in die Benutzeroberfläche oder den Management-Daemon einprogrammiert werden.

Als Orientierung dient folgende Repository-Struktur:

    packages/
    └── nextcloud/
        ├── manifest.json
        ├── compose.yaml
        ├── install.*
        ├── configure.*
        ├── update.*
        ├── healthcheck.*
        └── backup.*

Die konkrete Dateistruktur und Programmiersprache sind an die bereits vorhandene Projektarchitektur anzupassen.

Es sollen keine unnötigen zusätzlichen Programmiersprachen oder Frameworks eingeführt werden.

Das Paketmanifest soll unter anderem enthalten:

- Eindeutige Paket-ID.
- Anzeigename.
- Beschreibung.
- Paketversion.
- Enthaltene Komponenten.
- Image-Quellen.
- Freigegebene Image-Versionen.
- Unterstützte Architekturen.
- Systemanforderungen.
- Persistente Speicherbereiche.
- Netzwerkbedarf.
- Installations- und Konfigurationsmechanismen.
- Update-Richtlinien.
- Backup-Fähigkeiten.
- Healthchecks.
- Abhängigkeiten.

ArtimesServer verwaltet die Integration der Anwendungen.

Die eigentlichen Docker-Images werden direkt von den jeweiligen Originalherstellern bezogen.

Ein eigener Docker-Registry-Server ist nicht erforderlich.

## 8. Serverpaket Nextcloud

Das Nextcloud-Paket soll folgende Komponenten enthalten:

| Komponente | Vorgesehenes Image | Funktion |
|---|---|---|
| Nextcloud | `docker.io/library/nextcloud` – Apache-Variante | Hauptanwendung |
| MariaDB | `docker.io/library/mariadb` | Eigenständige Datenbank |
| Redis | `docker.io/library/redis` | Cache und File Locking |
| Cron | Identisches Nextcloud-Image | Hintergrundaufgaben |
| Collabora CODE | `docker.io/collabora/code` | Office-Dokumentenbearbeitung |
| HaRP | `ghcr.io/nextcloud/nextcloud-appapi-harp` | Nextcloud AppAPI und ExApps |

Zusätzlich ist eine geeignete Reverse-Proxy-Infrastruktur bereitzustellen beziehungsweise eine bereits vorhandene Infrastruktur weiterzuverwenden.

Es ist ausdrücklich nicht die Nextcloud All-in-One-Distribution zu verwenden.

ArtimesServer soll selbst die Verwaltung der Container übernehmen.

### 8.1 Auswahl der Image-Versionen

Es sind aktuelle, stabile und miteinander kompatible Versionen zu verwenden.

Für MariaDB ist zunächst die LTS-Reihe 11.4 vorgesehen, sofern diese mit der ausgewählten Nextcloud-Version kompatibel und weiterhin unterstützt ist.

Für Nextcloud muss eine Version gewählt werden, die HaRP offiziell unterstützt.

Collabora CODE muss mit der ausgewählten Nextcloud-Version und der dazugehörigen Collabora-Integrations-App kompatibel sein.

Die tatsächlichen Versionsstände sind vor der Implementierung anhand der Herstellerdokumentation zu überprüfen.

Unkontrollierte `latest`-Tags sind nicht zulässig.

Die auf dem System tatsächlich verwendeten Image-Digests sind zu dokumentieren, damit Aktualisierungen reproduzierbar bleiben.

## 9. Installation des Nextcloud-Pakets

Der Administrator soll lediglich das Serverpaket Nextcloud auswählen und dessen Installation bestätigen müssen.

Die Anzahl notwendiger Benutzerabfragen ist auf das technisch unvermeidbare Minimum zu beschränken.

Insbesondere darf der Administrator nicht nach folgenden Einstellungen gefragt werden:

- Datenbankname.
- Datenbankbenutzer.
- MariaDB-Root-Passwort.
- Datenbankbenutzerpasswort.
- Redis-Passwort.
- Docker-Netzwerk.
- Container-Namen.
- Interne Ports.
- HaRP-Shared-Key.
- Speicherpfade.
- PHP-Standardkonfiguration.

Diese Werte sind automatisch zu bestimmen beziehungsweise zu generieren.

Sofern für den Zugriff eine Domain, DNS-Konfiguration oder Zertifikatsentscheidung erforderlich ist, darf diese gezielt abgefragt werden.

### 9.1 Installationsablauf

Die Installation soll in nachvollziehbaren Schritten erfolgen:

1. Systemanforderungen und Storage-Pool überprüfen.
2. Kompatibilität der CPU-Architektur mit sämtlichen Images prüfen.
3. Verfügbarkeit von Speicherplatz und Arbeitsspeicher prüfen.
4. Anwendungsverzeichnis erstellen.
5. Sichere Zugangsdaten erzeugen.
6. Docker-Compose-Konfiguration generieren.
7. Erforderliche persistente Verzeichnisse und Subvolumes erstellen.
8. Docker-Netzwerke einrichten.
9. Images herunterladen.
10. MariaDB starten und initialisieren.
11. Redis starten.
12. Nextcloud starten.
13. Collabora CODE starten.
14. HaRP starten.
15. Reverse Proxy konfigurieren.
16. Nextcloud-Erstinstallation bereitstellen.
17. Zugangsdatenreport erzeugen.
18. Installationsstatus anzeigen.
19. Nach Abschluss der Nextcloud-Erstinstallation die ergänzenden Integrationen automatisch konfigurieren.
20. Abschließende Funktionsprüfung durchführen.

Der Fortschritt soll in der Administrationsoberfläche sichtbar sein.

Länger laufende Operationen dürfen nicht an die Lebensdauer einer Browserverbindung gekoppelt sein.

Ein Browser-Refresh oder Verbindungsabbruch darf die Installation nicht unterbrechen.

### 9.2 Wiederholbarkeit

Die Installation muss idempotent sein.

Falls eine Installation unterbrochen wurde, soll ArtimesServer den bestehenden Zustand erkennen und die Installation kontrolliert fortsetzen oder einen definierten Wiederherstellungsweg anbieten.

Bereits erzeugte Zugangsdaten dürfen nicht bei jedem Installationsversuch neu generiert werden.

Ein erneuter Installationsversuch darf keine bestehende Datenbank überschreiben.

## 10. Nextcloud-Erstinstallation

Der normale Nextcloud-Installationsassistent soll erhalten bleiben.

ArtimesServer legt ausdrücklich keinen Nextcloud-Administrator an.

Insbesondere dürfen die folgenden Umgebungsvariablen nicht zur automatischen Einrichtung des Nextcloud-Administrators verwendet werden:

- `NEXTCLOUD_ADMIN_USER`
- `NEXTCLOUD_ADMIN_PASSWORD`

Stattdessen werden sämtliche Datenbankparameter über die offiziellen Konfigurationsmechanismen des Nextcloud-Images bereitgestellt:

- `MYSQL_HOST`
- `MYSQL_DATABASE`
- `MYSQL_USER`
- `MYSQL_PASSWORD_FILE`

Die Datenbank muss vollständig vorbereitet sein.

Die Verwendung von SQLite ist nicht vorgesehen.

Beim erstmaligen Öffnen von Nextcloud soll der Benutzer lediglich seinen gewünschten Nextcloud-Administrator mit Benutzername und Passwort anlegen.

Der Benutzer soll keine technischen Datenbankparameter eingeben müssen.

Die Erstinstallation muss vor unbefugtem Zugriff geschützt werden. Ein öffentlich erreichbarer, noch nicht initialisierter Nextcloud-Installationsassistent darf nicht bereitgestellt werden.

### 10.1 Automatische Nachkonfiguration

Einige Funktionen können erst nach Abschluss des Nextcloud-Installationsassistenten eingerichtet werden.

ArtimesServer muss deshalb den Installationszustand von Nextcloud überwachen.

Hierzu sollen die offiziellen Statusschnittstellen beziehungsweise OCC verwendet werden.

Sobald die Erstinstallation abgeschlossen ist, werden automatisch:

- Die vorgesehenen Nextcloud-Apps installiert beziehungsweise aktiviert.
- Redis und File Locking überprüft.
- Der Hintergrundaufgabenmodus auf Cron eingestellt.
- Collabora CODE registriert.
- AppAPI aktiviert.
- HaRP als Deploy Daemon registriert.
- Die vorgesehenen Sicherheitseinstellungen vorgenommen.
- Die vollständige Installation überprüft.

Hierfür darf kein Nextcloud-Administratorpasswort erforderlich sein.

Die Konfiguration soll über OCC mit dem vorgesehenen Systembenutzer innerhalb des Nextcloud-Containers erfolgen.

Die Nachkonfiguration muss wiederholbar sein und darf bereits gesetzte Benutzereinstellungen nicht bei jedem Durchlauf überschreiben.

Bis zum Abschluss dieser Nachkonfiguration erhält das Paket den Status „Erstinstallation ausstehend“ beziehungsweise „Konfiguration läuft“.

## 11. MariaDB

MariaDB wird als eigenständiger Container betrieben.

Die Datenbank darf nicht mit dem Nextcloud-Container zusammengefasst werden.

Für Nextcloud wird eine eigene Datenbankinstanz verwendet.

Auch zukünftige Serverpakete sollen grundsätzlich ihre jeweils eigenen Datenbankinstanzen erhalten.

MariaDB darf keinen öffentlich erreichbaren Netzwerkport bereitstellen.

Der Zugriff erfolgt ausschließlich über die vorgesehenen internen Docker-Netzwerke.

### 11.1 Konfiguration

MariaDB soll bevorzugt über Startparameter und Umgebungsvariablen konfiguriert werden.

Dazu gehören:

- Datenbankname.
- Datenbankbenutzer.
- Zugangsdaten.
- Transaktionsisolation.
- InnoDB Buffer Pool.
- Verbindungsgrenzen.
- Sinnvolle Logging-Parameter.

Die Ressourcenparameter müssen für einen ressourcenschonenden Mini-Server geeignet sein.

Sie sollen gegebenenfalls aus dem verfügbaren Arbeitsspeicher abgeleitet werden.

Falls zusätzliche Konfigurationsdateien notwendig sind, sind diese im Anwendungsverzeichnis abzulegen und schreibgeschützt einzubinden.

Dabei soll eine einzelne zusätzliche `.cnf`-Datei gegenüber dem vollständigen Ersetzen der herstellereigenen Konfigurationsverzeichnisse bevorzugt werden.

Die vom Hersteller bereitgestellte Standardkonfiguration soll weiterhin über das Image aktualisiert werden können.

## 12. Redis und Hintergrundaufgaben

Redis wird grundsätzlich mitinstalliert.

Redis übernimmt insbesondere:

- Cache-Funktionen.
- Transactional File Locking.
- Weitere von Nextcloud unterstützte Redis-Funktionen.

Redis darf keinen öffentlich zugänglichen Port bereitstellen.

Der Zugriff ist auf die notwendigen Container zu beschränken.

Für Nextcloud ist zusätzlich ein eigenständiger Cron-Container einzurichten.

Dieser verwendet dasselbe Nextcloud-Image und denselben Versionsstand beziehungsweise Image-Digest wie der Hauptcontainer.

Die notwendigen persistenten Verzeichnisse werden gemeinsam verwendet.

Es ist sicherzustellen, dass der Cron-Container:

- Erst nach erfolgreicher Nextcloud-Initialisierung regulär arbeitet.
- Während Updates und Wartungsoperationen angehalten wird.
- Keine zusätzlichen oder konkurrierenden Nextcloud-Installationen erzeugt.
- Nach Abschluss der Wartung wieder gestartet wird.

## 13. Collabora CODE

Collabora CODE wird als eigenständiger Container installiert.

Die Verwendung des in Nextcloud integrierten CODE-Servers ist nicht vorgesehen.

Der eigenständige Container soll automatisch konfiguriert und mit Nextcloud verbunden werden.

Hierzu gehören insbesondere:

- Installation beziehungsweise Aktivierung der passenden Nextcloud-Integrations-App.
- Konfiguration der Collabora-Server-URL.
- Konfiguration der zulässigen Nextcloud-Hosts.
- WOPI-Konfiguration.
- Einschränkung erlaubter WOPI-Zugriffe.
- Reverse-Proxy-Konfiguration.
- WebSocket-Unterstützung.
- Prüfung der Erreichbarkeit aus dem Browser.
- Prüfung der Kommunikation zwischen Collabora und Nextcloud.

Die Collabora-Integration ist entsprechend der tatsächlich ausgewählten Nextcloud-Version einzurichten.

Es darf nicht ungeprüft davon ausgegangen werden, dass sämtliche App-Namen und Konfigurationsparameter über alle Nextcloud-Hauptversionen identisch bleiben.

Die Installation gilt erst dann als vollständig erfolgreich, wenn Dokumente über Nextcloud geöffnet, bearbeitet und wieder gespeichert werden können.

## 14. HaRP und Nextcloud AppAPI

HaRP wird grundsätzlich mitinstalliert.

Es ist das offizielle Nextcloud-HaRP-Image zu verwenden.

ArtimesServer generiert automatisch den notwendigen Shared Key.

Die erforderliche Konfiguration soll möglichst über die offiziell unterstützten Startparameter erfolgen.

Dazu gehören insbesondere:

- `HP_SHARED_KEY_FILE`, sofern vom verwendeten Image unterstützt.
- `NC_INSTANCE_URL`.
- Vertrauenswürdige Reverse-Proxy-Adressen.
- Erforderliche Netzwerkparameter.
- Persistente Zertifikate und Schlüssel.

Die Registrierung als Nextcloud Deploy Daemon soll nach Abschluss der Nextcloud-Erstinstallation automatisch erfolgen.

### 14.1 Sicherheit

Der für HaRP gegebenenfalls erforderliche Zugriff auf den Docker-Socket ist als privilegierter Zugriff zu behandeln.

Bei einer rootful Docker-Installation kann dieser Zugriff effektiv einer Root-Berechtigung auf dem Host entsprechen.

Daraus ergeben sich folgende Anforderungen:

- Ausschließlich das offizielle HaRP-Image verwenden.
- Docker-Socket nicht in weitere unnötige Container einbinden.
- Docker-API nicht öffentlich bereitstellen.
- HaRP-Verwaltungsschnittstellen nicht öffentlich bereitstellen.
- Interne und öffentliche Kommunikationswege klar trennen.
- Shared Keys geschützt speichern.
- Verfügbare Einschränkungen für ExApp-Bind-Mounts nutzen.
- Installation externer Apps ausschließlich berechtigten Nextcloud-Administratoren ermöglichen.

HaRP darf nicht unnötig mit `privileged: true` gestartet werden.

Die verbleibende weitreichende Berechtigung von HaRP ist in der Projektdokumentation ausdrücklich zu dokumentieren.

### 14.2 Externe Nextcloud-Apps

Von Nextcloud über AppAPI erzeugte Container sind grundsätzlich Nextcloud zugeordnet.

ArtimesServer soll diese erkennen und in der technischen Detailansicht anzeigen können.

Die eigenständige Verwaltung einzelner ExApps erfolgt durch Nextcloud.

ArtimesServer darf diese Container nicht ungefragt ersetzen, aktualisieren oder löschen.

Ihre persistenten Docker-Volumes müssen bei der Entwicklung des späteren Backup-Systems berücksichtigt werden.

Bei einem Update oder Rollback des Nextcloud-Pakets muss geprüft werden, ob die vorhandenen ExApps betroffen sind.

Kann für diese kein sicherer Migrations- oder Wiederherstellungsweg gewährleistet werden, ist das automatische Update zurückzustellen und eine Warnung auszugeben.

## 15. Netzwerk und Reverse Proxy

Die einzelnen Serverpakete sollen ihre eigenen Docker-Netzwerke erhalten.

Datenbanken und interne Dienste werden nicht unnötig nach außen freigegeben.

Ein zentraler Reverse Proxy soll den Zugriff auf Serveranwendungen ermöglichen.

Falls im bestehenden Projekt bereits eine entsprechende Infrastruktur vorhanden ist, ist diese weiterzuverwenden.

Anderenfalls ist eine einfache, erweiterbare Lösung zu implementieren.

Zu berücksichtigen sind:

- Nextcloud-Weboberfläche.
- Collabora CODE.
- HaRP-ExApp-Routing.
- WebSockets.
- HTTPS.
- Trusted Domains.
- Trusted Proxies.
- Weitergeleitete Client-Adressen.
- Upload-Größen.
- Geeignete Timeouts.
- IPv4 und IPv6.
- Vermeidung von Portkonflikten mit ArtimesServer.

HaRP benötigt insbesondere eine korrekte Weiterleitung des vorgesehenen `/exapps/`-Pfades.

Collabora muss sowohl durch Nextcloud als auch durch die Browser der Benutzer erreichbar sein.

Es darf nicht vorausgesetzt werden, dass ein lediglich innerhalb des Docker-Netzwerks auflösbarer Containername im Benutzerbrowser erreichbar ist.

### 15.1 Lokaler Betrieb

Die Installation soll grundsätzlich auch ohne öffentliche Internetdomain möglich sein.

Eine öffentliche Erreichbarkeit darf nicht automatisch eingerichtet werden.

Für einen rein lokalen Betrieb ist eine dokumentierte lokale Adressierungs- und Zertifikatslösung vorzusehen.

Die Zertifikatsprüfung darf nicht zur Vereinfachung pauschal deaktiviert werden.

Falls zusätzliche DNS-Einträge oder vertrauenswürdige Zertifikate notwendig sind, ist dies verständlich anzuzeigen.

Für den produktiven Zugriff ist HTTPS vorzusehen.

## 16. Persistente Anwendungsverzeichnisse

Sämtliche anwendungsspezifischen Dateien sollen in einem gemeinsamen Anwendungsbereich gespeichert werden.

Als Orientierung dient folgende Struktur:

    <docker-pool>/
    ├── engine/
    ├── containerd/
    └── applications/
        └── nextcloud/
            ├── manifest.json
            ├── compose.yaml
            ├── deployment.json
            ├── .env
            ├── secrets/
            ├── persistent/
            │   ├── nextcloud/
            │   │   ├── html/
            │   │   ├── config/
            │   │   ├── custom_apps/
            │   │   └── data/
            │   ├── mariadb/
            │   │   ├── config/
            │   │   └── data/
            │   ├── collabora/
            │   └── harp/
            ├── backup/
            │   └── database/
            └── snapshots/

Die konkrete Struktur darf an die vorhandene ArtimesServer-Architektur angepasst werden.

Nicht benötigte Verzeichnisse sollen nicht künstlich erzeugt werden.

### 16.1 Bind Mounts

Persistente Daten der regulären Paketcontainer sollen bevorzugt über explizite Bind Mounts eingebunden werden.

Beispielsweise:

| Host-Verzeichnis | Container-Verzeichnis |
|---|---|
| `persistent/nextcloud/html/` | `/var/www/html/` |
| `persistent/nextcloud/config/` | `/var/www/html/config/` |
| `persistent/nextcloud/data/` | `/var/www/html/data/` |
| `persistent/nextcloud/custom_apps/` | `/var/www/html/custom_apps/` |
| `persistent/mariadb/data/` | `/var/lib/mysql/` |
| Zusätzliche MariaDB-Konfiguration | Unterstütztes MariaDB-Konfigurationsverzeichnis |

Die Besonderheiten des offiziellen Nextcloud-Docker-Images sind zu berücksichtigen.

Insbesondere verwendet dieses Image das persistente HTML-Verzeichnis auch zur Installation und Aktualisierung der Nextcloud-Software.

Dieses Verhalten ist zu respektieren.

Es soll kein eigenes konkurrierendes Nextcloud-Installationsverfahren entwickelt werden.

### 16.2 Konfigurationsdateien

Die Nextcloud-`config.php` ist Bestandteil des persistenten Anwendungszustandes.

Sie muss außerhalb des austauschbaren Container-Dateisystems gespeichert werden.

Dasselbe gilt für andere dauerhaft benötigte, von der Anwendung erzeugte Konfigurationsdateien.

Startparameter und von ArtimesServer vorgegebene Konfigurationen sind weiterhin bevorzugt in Docker Compose beziehungsweise der deklarativen Paketkonfiguration abzubilden.

Die Anwendungskonfiguration ist von der Docker-Infrastruktur zu trennen.

Hostbezogene Docker- und systemd-Konfigurationen dürfen sich selbstverständlich an den dafür vorgesehenen Stellen unter `/etc` befinden.

## 17. Automatische Erzeugung von Zugangsdaten

Alle technischen Zugangsdaten werden von ArtimesServer selbstständig erzeugt.

Hierzu gehören insbesondere:

- MariaDB-Root-Passwort.
- MariaDB-Anwendungsbenutzerpasswort.
- Gegebenenfalls Zugangsdaten eines dedizierten Backup-Benutzers.
- Redis-Passwort.
- HaRP-Shared-Key.
- Weitere technisch erforderliche Schlüssel.

Es ist ein kryptografisch sicherer Zufallszahlengenerator zu verwenden.

Die Geheimnisse müssen eine ausreichende Entropie besitzen und mit den jeweiligen Anwendungen kompatibel sein.

Es dürfen keine Standardpasswörter verwendet werden.

### 17.1 Speicherung

Die Zugangsdaten sollen in einem geschützten Secrets-Bereich des Anwendungspakets gespeichert werden.

Soweit vom jeweiligen Image unterstützt, sind dateibasierte Secrets und `_FILE`-Umgebungsvariablen zu verwenden.

Dabei ist zu beachten, dass Docker Compose Secrets auf einem normalen Docker-Host keine automatisch verschlüsselte Geheimnisverwaltung darstellen.

Die Dateiberechtigungen müssen entsprechend abgesichert werden.

Nur die jeweils erforderlichen System- beziehungsweise Containerbenutzer erhalten Zugriff.

Zugangsdaten dürfen nicht erscheinen in:

- Git-Repositories.
- Normalen Protokolldateien.
- Installationsfortschrittsmeldungen.
- Ungefilterten Diagnoseinformationen.
- Kommandozeilenargumenten, soweit technisch vermeidbar.
- Ungeschützten API-Antworten.
- Browser-LocalStorage.
- Allgemein lesbaren Konfigurationsdateien.

Falls eine offizielle Administrationsschnittstelle ein Secret zwingend als Argument erwartet, ist der Aufruf als besonders schützenswerte Operation zu behandeln und die verbleibende Einschränkung zu dokumentieren.

## 18. Installations- und Zugangsdatenreport

Nach erfolgreicher technischer Bereitstellung ist ein Installationsreport zu erzeugen.

Dieser soll durch den Administrator heruntergeladen und sicher abgelegt werden können.

Der Report soll enthalten:

- Serverpaket.
- Installationsdatum.
- Installierte Versionen.
- Verwendete Images.
- URLs der Anwendungen.
- Speicherpfade.
- Datenbankname.
- Datenbankbenutzer.
- MariaDB-Anwendungspasswort.
- MariaDB-Root-Passwort.
- Redis-Zugangsdaten.
- HaRP-Shared-Key.
- Hinweise zur Wiederherstellung.
- Hinweise zur sicheren Aufbewahrung.

Das vom Benutzer später selbst angelegte Nextcloud-Administratorpasswort gehört nicht in diesen Report.

Es ist ArtimesServer nicht bekannt und soll auch nicht erfasst werden.

Der Zugangsdatenreport darf nicht automatisch an ungeschützten Stellen als zusätzliche Klartextdatei gespeichert werden.

Er soll bei Bedarf aus dem geschützten Secrets-Bereich erzeugt werden.

Der Download ist ausdrücklich als vertraulich zu kennzeichnen.

## 19. Geschützte Anzeige technischer Zugangsdaten

Im Docker-Reiter wird bei jedem installierten Serverpaket eine aufklappbare Sektion eingerichtet:

**Technische Zugangsdaten / vertrauliche Informationen**

Diese Sektion ist standardmäßig geschlossen.

Das Öffnen allein darf noch keine Zugangsdaten sichtbar machen.

Zum Anzeigen oder Herunterladen muss der Administrator sein aktuelles ArtimesServer-Administratorpasswort erneut eingeben.

Hierbei handelt es sich um eine serverseitig durchzusetzende erneute Authentifizierung.

Eine reine JavaScript-Sperre ist nicht ausreichend.

Nach erfolgreicher Authentifizierung können die technischen Zugangsdaten angezeigt und bei Bedarf kopiert werden.

Die Freigabe soll zeitlich begrenzt sein, beispielsweise auf 60 Sekunden.

Beim Schließen der Sektion oder Verlassen der Seite sind die angezeigten Zugangsdaten wieder zu verbergen.

Der Browser soll die entsprechenden Antworten nicht zwischenspeichern.

Der Zugriff auf technische Zugangsdaten soll protokolliert werden, jedoch ohne die Geheimnisse selbst zu protokollieren.

Es ist eine geeignete Begrenzung fehlgeschlagener Passwortversuche vorzusehen.

## 20. Automatische Anwendungsaktualisierung

ArtimesServer erhält eine eigene automatische Updateverwaltung für Serverpakete.

Hierfür soll kein zusätzlicher Container wie Watchtower eingesetzt werden.

Die Zeitsteuerung soll durch systemd-Timer oder die bereits bestehende ArtimesServer-Aufgabenverwaltung erfolgen.

Die Standardkonfiguration lautet:

| Einstellung | Standardwert |
|---|---|
| Automatische Updates | Aktiviert |
| Prüfintervall | Täglich |
| Wartungszeitpunkt | 03:00 Uhr |
| Sicherheitsupdates | Automatisch |
| Bugfix-Updates | Automatisch |
| Freigegebene Hauptversionen | Automatisch |
| Wiederherstellungspunkt | Verpflichtend |
| Automatisches Rollback | Verpflichtend, soweit sicher möglich |

Der Administrator muss den Wartungszeitpunkt ändern können.

Die Zeitzone des Servers ist zu berücksichtigen.

Ein verpasster Wartungstermin darf nicht ungefragt während des Tages zu einer längeren Anwendungsunterbrechung führen.

### 20.1 Update-Philosophie

Docker-Images werden durch neuere Images ersetzt.

Die Startkonfiguration und persistenten Daten bleiben erhalten.

Es erfolgen keine klassischen Softwareupdates innerhalb laufender Container.

Die offiziellen Start- und Migrationsmechanismen der jeweiligen Images sind zu verwenden.

Insbesondere der klassische webbasierte Nextcloud-Core-Updater ist nicht als regulärer Updateweg vorgesehen.

### 20.2 Update-Richtlinien

Es ist zwischen folgenden Updateklassen zu unterscheiden:

- Neue Image-Builds innerhalb derselben Version.
- Sicherheitsupdates.
- Bugfix-Releases.
- Nebenversionswechsel.
- Hauptversionswechsel.
- Aktualisierungen installierter Nextcloud-Apps.

Automatische Aktualisierungen dürfen ausschließlich innerhalb definierter Kompatibilitäts- und Freigaberegeln erfolgen.

ArtimesServer soll regelmäßig nach tatsächlich verfügbaren neueren Images suchen.

Auch ein veränderter Image-Digest bei unverändertem Versionstag ist zu berücksichtigen.

Nextcloud-Hauptversionen dürfen niemals übersprungen werden.

Datenbank-Hauptversionen dürfen nicht ungeprüft aktualisiert werden.

Eine vollständige, getestete Paketkombination kann später über den ArtimesServer-Paketkatalog freigegeben werden.

Freigegebene Hauptversionsupdates sollen ohne erneute Benutzerinteraktion installiert werden können.

Für noch nicht freigegebene oder nicht sicher automatisierbare Updates ist eine Meldung anzuzeigen.

Die Benutzerentscheidung ist damit nicht bei jedem einzelnen Sicherheitsupdate erforderlich.

### 20.3 Ablauf eines Updates

Der Updateprozess soll folgende Schritte umfassen:

1. Exklusive Sperre für das betroffene Anwendungspaket anfordern.
2. Storage-Pool und freien Speicherplatz überprüfen.
3. Verfügbare Updates ermitteln.
4. Kompatibilität der Komponenten prüfen.
5. Neue Images herunterladen, während die Anwendung noch läuft.
6. Bisherige Image-Digests und Paketkonfiguration sichern.
7. Prüfen, ob ein Update tatsächlich erforderlich ist.
8. Wartungsmodus aktivieren und Schreibzugriffe unterbinden.
9. Hintergrundaufgaben und betroffene ExApps anhalten.
10. Zusätzlichen konsistenten Datenbank-Dump erzeugen.
11. Datenbank und weitere zustandsbehaftete Dienste kontrolliert stoppen.
12. Konsistente BTRFS-Wiederherstellungspunkte erzeugen.
13. Container mit den neuen Images und der vorgesehenen Startkonfiguration neu erstellen.
14. Datenbank- und Anwendungsmigrationen abwarten.
15. Nextcloud-Apps und Integrationen kontrolliert aktualisieren.
16. Healthchecks und Funktionsprüfungen durchführen.
17. Bei Erfolg die Anwendung wieder freigeben.
18. Updateergebnis protokollieren.
19. Wiederherstellungspunkte nach definierten Regeln verwalten.

Falls sich seit der letzten Prüfung nichts geändert hat, darf kein unnötiger Neustart stattfinden.

Der normale Benutzer soll Aktualisierungen möglichst nicht bemerken.

Eine kurze Unterbrechung während notwendiger Migrationen ist akzeptabel.

### 20.4 Nextcloud-App-Updates

Updates gewöhnlicher Nextcloud-Apps sollen über die offiziell unterstützten Nextcloud-Schnittstellen erfolgen.

Dabei ist die Kompatibilität mit der installierten Nextcloud-Version zu berücksichtigen.

Auch App-Updates können Datenbankmigrationen auslösen.

Sie sind deshalb in das Wartungs-, Backup- und Wiederherstellungskonzept einzubeziehen.

Von Benutzern ausdrücklich deaktivierte oder entfernte Apps dürfen nicht ungefragt wieder aktiviert beziehungsweise installiert werden, sofern sie nicht zwingender Bestandteil des Serverpakets sind.

## 21. BTRFS-Wiederherstellungspunkte

Die vorhandene BTRFS-Infrastruktur soll für lokale Wiederherstellungspunkte genutzt werden.

Hierzu sind geeignete Subvolume-Strukturen vorzusehen.

Es muss gewährleistet sein, dass sämtliche für eine Wiederherstellung notwendigen Daten gemeinsam auf einen konsistenten Zustand zurückgesetzt werden können.

Hierzu gehören insbesondere:

- Nextcloud-Softwarebestand im persistenten HTML-Verzeichnis.
- Nextcloud-Konfiguration.
- Nextcloud-Benutzerdaten.
- Installierte Apps.
- MariaDB-Datenbank.
- Secrets.
- Docker-Compose-Konfiguration.
- Paketmanifest.
- Image-Digests.
- HaRP-Konfiguration.
- Weitere vom Update betroffene persistente Daten.

### 21.1 Subvolume-Struktur

Es ist ausdrücklich zu beachten, dass BTRFS-Snapshots verschachtelte Subvolumes nicht automatisch rekursiv sichern.

Die Verzeichnis- und Subvolume-Struktur muss deshalb bewusst geplant werden.

Alle für eine Wiederherstellung erforderlichen Subvolumes sind als zusammengehörige Wiederherstellungseinheit zu verwalten.

Es dürfen keine inkonsistenten Kombinationen aus verschiedenen Sicherungszeitpunkten entstehen.

Docker-Engine-Verzeichnisse und containerd-Layer sollen nicht pauschal als Ersatz für ein Anwendungsbackup gesichert oder zurückgesetzt werden.

### 21.2 Rollback

Falls ein Update fehlschlägt:

1. Anwendung weiterhin gesperrt halten.
2. Betroffene Container stoppen.
3. Bisherige Paketkonfiguration wiederherstellen.
4. Sämtliche betroffenen persistenten Daten auf den gemeinsamen Wiederherstellungspunkt zurücksetzen.
5. Bisherige Image-Digests verwenden.
6. Container erneut starten.
7. Funktionsprüfungen durchführen.
8. Bei Erfolg den vorherigen Betriebszustand freigeben.
9. Administrator über das fehlgeschlagene Update informieren.

Einfach nur das alte Nextcloud- oder MariaDB-Image zu starten, nachdem die Datenbank bereits migriert wurde, ist nicht zulässig.

Ein automatisches Rollback ist nur dann durchzuführen, wenn der vollständige vorherige Zustand konsistent wiederhergestellt werden kann.

Falls das nicht möglich ist, bleibt die Anwendung im Wartungs- beziehungsweise Fehlerzustand.

Es darf keinesfalls versucht werden, einen scheinbar funktionierenden Zustand durch unkontrollierte Datenänderungen zu erzwingen.

### 21.3 Aufbewahrung

Standardmäßig sollen die letzten drei erfolgreichen Update-Wiederherstellungspunkte aufbewahrt werden.

Der Wert soll konfigurierbar sein.

Ein Wiederherstellungspunkt, der für eine noch nicht abgeschlossene oder fehlgeschlagene Operation benötigt wird, darf nicht automatisch gelöscht werden.

Der Speicherverbrauch der Snapshots ist zu überwachen.

BTRFS-Snapshots ersetzen kein externes Backup.

## 22. Regelmäßige SQL-Datenbanksicherungen

Für Serverpakete mit einer SQL-Datenbank soll eine generische Datenbank-Dump-Infrastruktur vorgesehen werden.

In dieser Entwicklungsphase wird sie für MariaDB innerhalb des Nextcloud-Pakets implementiert.

Die Sicherung erfolgt durch einen vom Host gestarteten Prozess.

Es ist kein zusätzlicher Backup-Container erforderlich.

Das offizielle MariaDB-Image soll unverändert bleiben.

### 22.1 Erstellung des Dumps

Das im MariaDB-Container enthaltene `mariadb-dump` soll verwendet werden.

Der erzeugte SQL-Datenstrom wird direkt auf den Host geleitet und dort komprimiert.

Es soll nach Möglichkeit keine große unkomprimierte temporäre SQL-Datei angelegt werden.

Für die logische Sicherung sind insbesondere folgende Funktionen zu berücksichtigen:

    mariadb-dump
      --single-transaction
      --quick
      --routines
      --events
      --triggers
      --default-character-set=utf8mb4
      --databases nextcloud

Die tatsächlichen Parameter und Datenbanknamen sind aus der Paketkonfiguration abzuleiten.

Es ist zu prüfen, dass die zu sichernden Datenbanktabellen mit dem verwendeten konsistenten Sicherungsverfahren kompatibel sind.

Nichttransaktionale Tabellen dürfen nicht stillschweigend als konsistent gesichert betrachtet werden.

Der Datenbank-Dump soll im normalen Betrieb ohne Unterbrechung von Nextcloud erfolgen können.

Schemaänderungen und Anwendungsupdates dürfen währenddessen nicht stattfinden.

Der Zugriff soll möglichst über einen dedizierten Datenbank-Backup-Benutzer mit den erforderlichen minimalen Berechtigungen erfolgen.

Die Zugangsdaten sind geschützt bereitzustellen.

### 22.2 Kompression

Als Kompressionsverfahren wird Zstandard eingesetzt.

Standardmäßig ist folgende Konfiguration vorgesehen:

    zstd -15 -T2

Kompressionsstufe und Anzahl der Threads sollen konfigurierbar sein.

Die Kompression darf die Nutzbarkeit des Servers nicht erheblich beeinträchtigen.

Es ist eine geeignete CPU- und I/O-Priorisierung vorzusehen.

Die resultierenden Dateien erhalten die Endung `.sql.zst`.

### 22.3 Zeitsteuerung

Standardmäßig wird alle vier Stunden ein vollständiger Datenbank-Dump erstellt.

Vorgesehene Uhrzeiten:

- 00:00 Uhr.
- 04:00 Uhr.
- 08:00 Uhr.
- 12:00 Uhr.
- 16:00 Uhr.
- 20:00 Uhr.

Das Intervall soll konfigurierbar sein.

Vor jedem relevanten Anwendungsupdate ist zusätzlich ein Datenbank-Dump zu erstellen.

Falls bereits eine Sicherung oder Wartungsoperation läuft, muss die weitere Operation warten oder kontrolliert verschoben werden.

Es dürfen niemals zwei Datenbanksicherungen desselben Pakets oder ein Datenbank-Dump und eine Datenbankmigration gleichzeitig ausgeführt werden.

### 22.4 Aufbewahrungsstrategie

Die Anzahl der Datenbank-Dumps soll begrenzt werden.

Mit zunehmendem Alter nimmt die zeitliche Auflösung der Sicherungen ab.

Standardmäßig gilt:

| Kategorie | Aufbewahrung |
|---|---|
| Vierstündliche Sicherungen | 6 Sicherungen |
| Tägliche Sicherungen | 7 Tage |
| Wöchentliche Sicherungen | 4 Wochen |
| Monatliche Sicherungen | 6 Monate |

Damit ergeben sich regulär maximal 23 archivierte Sicherungsstände, bei Überschneidungen entsprechend weniger.

Temporäre oder ausdrücklich geschützte Update-Dumps können zusätzlich vorhanden sein.

Ein einzelner Dump kann mehreren Aufbewahrungskategorien zugeordnet werden.

Es dürfen hierfür keine unnötigen Dateikopien erzeugt werden.

Die Aufbewahrungslogik soll anhand tatsächlicher erfolgreicher Sicherungszeitpunkte erfolgen.

Fehlgeschlagene oder ausgefallene Sicherungen dürfen nicht dazu führen, dass der letzte brauchbare Sicherungsstand gelöscht wird.

### 22.5 Dateistruktur

Die Datenbank-Dumps werden im jeweiligen Anwendungspaket abgelegt:

    <docker-pool>/
    └── applications/
        └── nextcloud/
            └── backup/
                └── database/
                    ├── nextcloud_2026-12-13_000000.sql.zst
                    ├── nextcloud_2026-12-13_040000.sql.zst
                    ├── nextcloud_2026-12-13_080000.sql.zst
                    └── latest.sql.zst

Die tatsächliche Benennung muss eindeutig sein und Kollisionen bei mehrfachen Sicherungen oder Zeitumstellungen vermeiden.

UTC-Zeitstempel sind für die technische Dateibenennung geeignet.

`latest.sql.zst` kann als symbolischer Link auf die letzte erfolgreiche Sicherung realisiert werden.

Der Link ist atomar zu aktualisieren.

### 22.6 Zuverlässigkeit

Für jeden Datenbank-Dump gelten folgende Anforderungen:

- Erstellung zunächst als `.partial`-Datei.
- Geschützte Dateiberechtigungen bereits bei der Erstellung.
- Überprüfung sämtlicher Rückgabewerte innerhalb der Verarbeitungskette.
- Integritätsprüfung mittels `zstd -t`.
- Erst nach erfolgreichem Abschluss atomare Umbenennung.
- Aktualisierung des Links auf die letzte erfolgreiche Sicherung.
- Entfernung alter Sicherungen erst nach erfolgreicher Erstellung eines neuen Dumps.
- Schutz vor parallelen Sicherungsvorgängen.
- Fehlerprotokollierung.
- Anzeige fehlgeschlagener Sicherungen im Adminmenü.
- Überwachung des verfügbaren Speicherplatzes.

Zusätzlich sollen geeignete Metadaten gespeichert werden:

- Sicherungszeitpunkt.
- Datenbankname.
- MariaDB-Version.
- Anwendungsversion.
- Dateigröße.
- Prüfsumme.
- Sicherungsstatus.

Die Kompressionsprüfung ersetzt keinen tatsächlichen Wiederherstellungstest.

Mindestens im Rahmen der Abnahme ist ein erzeugter Dump in eine separate Testdatenbank einzuspielen und zu überprüfen.

### 22.7 Vorbereitung für externe Backups

Die Datenbank-Dumps müssen so abgelegt werden, dass ein späteres übergeordnetes Datei-Backup-System sie ohne spezielle Datenbankkenntnisse sichern kann.

Hierfür soll eine generische Schnittstelle bereitgestellt werden, über die Anwendungspakete ihre sicherungsrelevanten Verzeichnisse und Zustandsinformationen bekannt geben können.

Ein regelmäßiger SQL-Dump stellt einen konsistenten Datenbankstand dar, aber nicht notwendigerweise einen zeitlich konsistenten Stand zusammen mit den Nextcloud-Benutzerdaten.

Ein späteres vollständiges Anwendungsbackup muss deshalb Datenbank, Dateien, Konfiguration und weitere persistente Daten zeitlich koordinieren.

Die Implementierung des vollständigen externen USB-Backup-Systems ist nicht Bestandteil dieser Entwicklungsphase.

## 23. Anzeige der Datenbanksicherungen

In den Eigenschaften des Nextcloud-Pakets ist eine Sektion „Datenbanksicherungen“ einzurichten.

Folgende Informationen sind anzuzeigen:

- Automatische Sicherungen aktiv oder inaktiv.
- Letzte erfolgreiche Sicherung.
- Letzter Sicherungsversuch.
- Nächste geplante Sicherung.
- Sicherungsintervall.
- Anzahl vorhandener Sicherungen.
- Gesamter Speicherverbrauch.
- Größe der letzten Sicherung.
- Aufbewahrungsrichtlinie.
- Eventuelle Fehler.

Der Administrator soll eine zusätzliche Sicherung manuell auslösen können.

Die vorhandenen Sicherungen sollen mit Datum, Größe und Status angezeigt werden können.

Ein allgemeiner Datenbank-Wiederherstellungsassistent ist noch nicht erforderlich.

Die Wiederherstellung muss jedoch dokumentiert und im Rahmen der Implementierung getestet werden.

## 24. Logging und Ressourcenverwaltung

ArtimesServer ist für den Betrieb auf vergleichsweise ressourcenschonender Hardware vorgesehen.

Die Docker-Infrastruktur darf deshalb keine unkontrollierten Ressourcenverbraucher erzeugen.

Insbesondere ist Folgendes sicherzustellen:

- Begrenzung der Container-Logs.
- Begrenzung der Anzahl rotierter Logdateien.
- Sinnvolle PHP-Speichereinstellungen.
- Geeignete MariaDB-Speichereinstellungen.
- Begrenzung beziehungsweise Priorisierung ressourcenintensiver Hintergrundprozesse.
- Überwachung des freien Speichers.
- Überwachung des Arbeitsspeichers.
- Anzeige von Container-Neustartschleifen.
- Erkennung dauerhaft fehlerhafter Container.

Container-Logs sollen über die Administrationsoberfläche zugänglich sein.

Vertrauliche Informationen müssen bei der Ausgabe technischer Diagnosedaten berücksichtigt und möglichst herausgefiltert werden.

Die vollständige Nextcloud-Paketinstallation einschließlich Collabora und HaRP muss hinsichtlich ihres tatsächlichen RAM-Bedarfs überprüft werden.

Die Anforderungen sind anhand realer Messungen zu dokumentieren.

Es dürfen keine unrealistisch niedrigen Speicherlimits gesetzt werden, die Datenbankmigrationen oder Updates unzuverlässig machen.

## 25. Wartungsmodus und konkurrierende Operationen

Die bestehende Wartungsmodus-Infrastruktur von ArtimesServer soll weiterverwendet werden.

Zusätzlich ist ein anwendungsspezifischer Wartungszustand vorzusehen.

Ein Nextcloud-Update soll nicht unnötig den gesamten ArtimesServer außer Betrieb setzen.

Folgende Operationen müssen sinnvoll gegeneinander gesperrt werden:

- Installation.
- Aktualisierung.
- Datenbank-Dump.
- Snapshot-Erstellung.
- Wiederherstellung.
- Deinstallation.
- Änderungen der Storage-Pool-Konfiguration.

Globale Storage-Operationen müssen betroffene Anwendungspakete berücksichtigen.

Ein einfacher, nachvollziehbarer Sperrmechanismus ist gegenüber komplexen zusätzlichen Scheduling-Systemen zu bevorzugen.

Der aktuelle Operationszustand muss dauerhaft gespeichert werden, damit nach einem Stromausfall oder einem Systemabsturz erkannt werden kann, ob eine Operation unvollständig geblieben ist.

Nach einem unterbrochenen Update darf die Anwendung nicht ungeprüft für Benutzer freigegeben werden.

## 26. Deinstallation

Die Deinstallation eines Serverpakets muss zwischen zwei unterschiedlichen Operationen unterscheiden.

### 26.1 Anwendung entfernen, Daten erhalten

Dies ist das Standardverhalten.

Dabei werden:

- Container gestoppt und entfernt.
- Nicht mehr benötigte anwendungsspezifische Netzwerke entfernt.
- Paketbezogene automatische Aufgaben deaktiviert.
- Zugehörige Reverse-Proxy-Einträge deaktiviert.

Erhalten bleiben insbesondere:

- Benutzerdaten.
- Datenbanken.
- Konfigurationen.
- Secrets.
- Datenbank-Dumps.
- Wiederherstellungspunkte.

Eine spätere Wiederinstallation unter Verwendung der erhaltenen Daten soll möglich sein.

### 26.2 Anwendung einschließlich Daten löschen

Hierfür ist eine separate, ausdrücklich destruktive Operation vorzusehen.

Der Administrator muss deutlich darauf hingewiesen werden, dass sämtliche Daten des betreffenden Anwendungspakets dauerhaft gelöscht werden.

Eine erneute Administratorauthentifizierung und eindeutige Bestätigung sind erforderlich.

Es dürfen ausschließlich die zweifelsfrei dem betreffenden Paket zugeordneten Daten entfernt werden.

Fremde Container, fremde Docker-Volumes und andere Serverpakete dürfen nicht betroffen sein.

Globale destruktive Befehle wie ein unkontrolliertes `docker system prune --volumes` sind nicht zulässig.

## 27. Status- und Fehlerverwaltung

Serverpakete sollen eindeutige Betriebszustände besitzen.

Mindestens folgende Zustände sind vorzusehen:

| Zustand | Bedeutung |
|---|---|
| Nicht installiert | Keine aktive Installation vorhanden |
| Installation läuft | Bereitstellung wird durchgeführt |
| Erstinstallation ausstehend | Nextcloud-Administrator muss angelegt werden |
| Konfiguration läuft | Automatische Nachkonfiguration |
| Betriebsbereit | Sämtliche notwendigen Prüfungen erfolgreich |
| Eingeschränkter Betrieb | Anwendung läuft, einzelne Funktionen gestört |
| Gestoppt | Paket bewusst angehalten |
| Update verfügbar | Aktualisierung erkannt |
| Update läuft | Aktualisierung wird durchgeführt |
| Wiederherstellung läuft | Vorheriger Zustand wird wiederhergestellt |
| Fehler | Eingriff oder automatische Wiederherstellung erforderlich |
| Storage nicht verfügbar | Vorgesehener Speicher fehlt |

Die Benutzeroberfläche soll verständliche Fehlermeldungen anzeigen.

Technische Details müssen zusätzlich einsehbar sein.

Ein laufender Container allein ist kein ausreichender Nachweis, dass eine Anwendung ordnungsgemäß funktioniert.

Der Management-Daemon muss den tatsächlichen Zustand der einzelnen Komponenten berücksichtigen.

## 28. Sicherheitsanforderungen an die Management-Schnittstellen

Sämtliche Verwaltungsoperationen müssen serverseitig autorisiert werden.

Die Administrationsoberfläche darf nicht direkt mit dem Docker-Socket kommunizieren.

Docker-Operationen erfolgen über den bestehenden Management-Daemon beziehungsweise eine dafür vorgesehene privilegierte Backend-Komponente.

Es sind ausschließlich definierte Operationen anzubieten.

Beliebige durch den Browser übermittelte Shell-Befehle dürfen nicht ausgeführt werden.

Pfade, Paket-IDs, Dateinamen und weitere Benutzereingaben sind zu validieren.

Besonders sensible Operationen wie das Anzeigen von Secrets oder das Löschen persistenter Daten benötigen eine erneute Authentifizierung.

Vorhandene Authentifizierungs-, Sitzungs- und Protokollierungsmechanismen sind weiterzuverwenden.

## 29. Abnahmekriterien

Die Implementierung gilt erst dann als abgeschlossen, wenn die folgenden Funktionen getestet und dokumentiert wurden.

### 29.1 Grundinstallation

- ArtimesServer installiert Docker und die erforderlichen Werkzeuge.
- Docker bleibt ohne gültigen Storage-Pool deaktiviert.
- Docker startet automatisch, sobald ein gültiger Pool eingerichtet wurde.
- Docker Engine und containerd verwenden den vorgesehenen Pool.
- Ein fehlender Pool führt nicht zur Verwendung der Systemplatte.
- Die vorhandene Storage-Verwaltung funktioniert weiterhin.
- Das Installationsscript kann erneut ausgeführt werden.

### 29.2 Nextcloud

- Nextcloud kann durch Auswahl des Serverpakets installiert werden.
- Alle vorgesehenen Images werden automatisch bezogen.
- MariaDB läuft isoliert.
- Redis funktioniert.
- Der Cron-Container funktioniert.
- Technische Zugangsdaten werden automatisch erzeugt.
- Der Nextcloud-Installationsassistent bleibt erhalten.
- Der Benutzer muss nur seinen Nextcloud-Administrator anlegen.
- Nextcloud verwendet tatsächlich MariaDB und nicht SQLite.
- Nach Abschluss des Installationsassistenten erfolgt die automatische Nachkonfiguration.
- Collabora kann Dokumente öffnen, bearbeiten und speichern.
- HaRP ist funktionsfähig registriert.
- Eine geeignete Test-ExApp kann bereitgestellt werden.
- Sämtliche notwendigen persistenten Dateien befinden sich auf dem vorgesehenen Pool.

### 29.3 Austauschbarkeit der Container

- Alle regulären Nextcloud-Paketcontainer können gelöscht und neu erzeugt werden.
- Die Anwendung bleibt anschließend vollständig nutzbar.
- Benutzerkonten bleiben erhalten.
- Dateien bleiben erhalten.
- Datenbankinhalte bleiben erhalten.
- Konfigurationen bleiben erhalten.
- Secrets bleiben erhalten.
- Die Office- und HaRP-Integration bleibt erhalten.
- Es sind keine manuellen Änderungen innerhalb der Container notwendig.

### 29.4 Automatische Updates

- Neue Images werden erkannt.
- Identische Images führen nicht zu unnötigen Neustarts.
- Updates können zum geplanten Wartungszeitpunkt durchgeführt werden.
- Vor Updates wird ein zusätzlicher SQL-Dump erzeugt.
- Konsistente BTRFS-Wiederherstellungspunkte werden erzeugt.
- Notwendige Migrationen werden durchgeführt.
- Die Anwendung wird anschließend wieder freigegeben.
- Ein absichtlich provozierter Updatefehler führt zu einer kontrollierten Wiederherstellung oder einem sicheren Fehlerzustand.
- Ein absichtlich unterbrochener Updatevorgang wird beim nächsten Systemstart erkannt.
- Unzulässige Versionssprünge werden verhindert.

### 29.5 Datenbanksicherung

- Regelmäßige automatische SQL-Dumps funktionieren.
- Dumps werden komprimiert.
- Fehlerhafte Dumps werden nicht als gültige Sicherungen behandelt.
- Der Link zur letzten erfolgreichen Sicherung funktioniert.
- Die Aufbewahrungsstrategie funktioniert.
- Ein künstlich provozierter Sicherungsfehler wird angezeigt.
- Update und Datenbanksicherung können nicht gleichzeitig auf derselben Datenbank arbeiten.
- Ein SQL-Dump kann erfolgreich in einer separaten Testdatenbank wiederhergestellt werden.
- Das Backup-System überschreibt oder löscht nicht die letzte brauchbare Sicherung.

### 29.6 Sicherheitsprüfungen

- Datenbanken und Redis sind nicht öffentlich erreichbar.
- HaRP-Verwaltungsschnittstellen sind nicht öffentlich erreichbar.
- Unbefugte Benutzer können keine Verwaltungsoperationen auslösen.
- Technische Zugangsdaten sind erst nach erneuter Authentifizierung sichtbar.
- Zugangsdaten erscheinen nicht in gewöhnlichen Logs.
- Der Zugangsdatenreport ist nur autorisierten Administratoren zugänglich.
- Der Nextcloud-Erstinstallationsassistent kann nicht durch unbefugte externe Benutzer übernommen werden.
- Destruktive Operationen können nicht versehentlich fremde Daten löschen.

### 29.7 Fehlerfälle

Zusätzlich sind insbesondere folgende Szenarien zu testen:

- Kein Docker-Pool vorhanden.
- Storage-Pool während des Systemstarts nicht verfügbar.
- Falsches Dateisystem unter dem erwarteten Mountpoint.
- Storage-Pool schreibgeschützt.
- Storage-Pool voll.
- Fehlende Internetverbindung.
- Docker-Registry nicht erreichbar.
- Inkompatible Image-Architektur.
- Datenbank startet nicht.
- Fehlerhafte Zugangsdaten.
- Abbruch der Installation.
- Serverneustart während eines Updates.
- Fehlgeschlagene Datenbankmigration.
- Fehlerhafte Reverse-Proxy-Konfiguration.
- Fehlgeschlagener Datenbank-Dump.
- Mehrfaches gleichzeitiges Auslösen derselben Operation.

## 30. Vorgehensweise bei der Implementierung

Die Aufgabe ist in logisch aufeinander aufbauenden Entwicklungsabschnitten umzusetzen.

| Phase | Aufgabe |
|---|---|
| 1 | Analyse und Erweiterung der bestehenden Projektarchitektur |
| 2 | Docker-Installation und Storage-Pool-Integration |
| 3 | Generisches Serverpaket-System |
| 4 | Docker-Reiter und Verwaltungsoperationen |
| 5 | Nextcloud, MariaDB, Redis und Cron |
| 6 | Collabora, HaRP und Reverse Proxy |
| 7 | Secrets, Zugangsdatenreport und geschützte Anzeige |
| 8 | Automatische Datenbank-Dumps |
| 9 | BTRFS-Wiederherstellungspunkte |
| 10 | Automatische Updateverwaltung und Rollback |
| 11 | Integrationstests, Fehlerfalltests und Dokumentation |

Nach jedem Entwicklungsabschnitt sind geeignete Tests durchzuführen.

Es sollen nachvollziehbare Git-Commits erzeugt werden.

Die Implementierung soll sich an den bestehenden Coding-Konventionen orientieren.

Unnötige Refactorings bereits funktionierender Komponenten sind zu vermeiden.

**Keep it simple.**

Es sollen keine zusätzlichen Verwaltungscontainer, Datenbankserver, Webframeworks oder komplexen Orchestrierungssysteme eingeführt werden, wenn die vorhandenen Komponenten, Docker Compose und systemd ausreichen.

Kubernetes, Docker Swarm, Portainer, Watchtower und vergleichbare zusätzliche Managementsysteme sind nicht Bestandteil dieser Aufgabe.

## 31. Offizielle technische Referenzen

Bei der Implementierung sind insbesondere die offiziellen Dokumentationen zu berücksichtigen:

- Docker Engine für Ubuntu: https://docs.docker.com/engine/install/ubuntu/
- Docker-Daemon-Konfiguration: https://docs.docker.com/engine/daemon/
- Docker Compose: https://docs.docker.com/compose/
- Nextcloud Docker Image: https://github.com/nextcloud/docker
- Nextcloud Administration Manual: https://docs.nextcloud.com/server/stable/admin_manual/
- MariaDB Docker Image: https://hub.docker.com/_/mariadb
- Redis Docker Image: https://hub.docker.com/_/redis
- Collabora CODE: https://hub.docker.com/r/collabora/code
- Collabora-Dokumentation: https://sdk.collaboraonline.com/docs/
- Nextcloud HaRP: https://github.com/nextcloud/HaRP
- Nextcloud AppAPI: https://nextcloud.github.io/app_api/

Versionsabhängige Parameter und Schnittstellen sind anhand der tatsächlich eingesetzten Versionen zu überprüfen.

Die in diesem Auftrag genannten Dateipfade und Kommandos stellen teilweise Architekturvorgaben beziehungsweise Beispiele dar und ersetzen diese Prüfung nicht.

## 32. Abschlussbericht

Nach Abschluss ist eine ausführliche technische Dokumentation im Projektverzeichnis abzulegen.

Dieser Implementierungsauftrag soll ebenfalls als Markdown-Datei im Repository gespeichert werden.

Der Abschlussbericht soll mindestens enthalten:

- Implementierte Funktionen.
- Neue und geänderte Dateien.
- Architekturentscheidungen.
- Tatsächlich verwendete Image-Versionen.
- Speicherstruktur.
- Netzwerkstruktur.
- Sicherheitskonzept.
- Installationsablauf.
- Updateverfahren.
- Backup- und Wiederherstellungsverfahren.
- Gemessenen Ressourcenverbrauch.
- Durchgeführte Tests.
- Testergebnisse.
- Bekannte Einschränkungen.
- Noch offene Aufgaben.
- Anleitung zur praktischen Abnahme auf dem Zielserver.

Tests, die aufgrund der lokalen Entwicklungsumgebung nicht durchgeführt werden konnten, sind ausdrücklich als offen zu kennzeichnen.

Insbesondere dürfen simulierte Tests nicht als erfolgreiche praktische Abnahme unter Ubuntu Server ausgewiesen werden.

## 33. Übergeordnetes Entwicklungsziel

ArtimesServer soll kein allgemeiner Docker-Manager für technisch versierte Administratoren werden.

ArtimesServer soll eine wartungsarme, weitgehend selbstständig arbeitende Serverplattform werden.

Der normale Administrator wählt eine Anwendung aus.

ArtimesServer übernimmt Installation, Konfiguration, Datenhaltung, Aktualisierung, Überwachung und die technischen Sicherungsmechanismen.

Der Benutzer soll sich anschließend auf die eigentliche Nutzung seiner Anwendung konzentrieren können.

Die darunterliegende Docker-Infrastruktur bleibt austauschbar, nachvollziehbar und vollständig durch ArtimesServer verwaltet.
