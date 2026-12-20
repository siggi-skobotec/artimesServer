# Docker und Nextcloud · Entwicklungsbericht vom 13.12.2026

**Stand für den Testbetrieb.** Die lokale Prüfung umfasst Programmabläufe, simulierte Systemaufrufe und die Weboberfläche. Eine Installation auf Ubuntu mit laufenden Containern steht aus. Es gibt noch keine Freigabe für Nutzdaten. Der [vollständige Auftrag](docker-auftrag.md) enthält in Abschnitt 29 die Abnahmekriterien.

## Inbetriebnahme im Testnetz

1. Einen frischen Ubuntu Server 26.04.x LTS auf amd64 oder arm64 verwenden. Bestehende Docker- oder containerd-Installationen werden nicht automatisch migriert. Zuerst [Installation](../README.md#installation) mit dem zu prüfenden Git-Stand durchführen. Bei lokalen, noch nicht veröffentlichten Commits das vollständige Checkout verwenden und die Revision mit `git rev-parse HEAD` vergleichen.
2. Unter **Speicher verwalten** genau einen Pool mit **DOCKER** verwenden. Bei einem vorhandenen passenden Pool ist keine Neuformatierung erforderlich. Eine Neuanlage löscht die ausgewählten Datenträger. Nur leere Testlaufwerke verwenden. Im Reiter **Docker** nach dem nächsten Minutenwechsel den Pool und den Engine-Status prüfen.
3. Im lokalen DNS `cloud.home.arpa` auf die Serveradresse legen. Einen eigenen Namen für die Verwaltung behalten. Port 443 und das Netz 172.30.221.0/24 müssen verfügbar sein. Keine Routerfreigabe für den LAN-Test einrichten. Das öffentliche Caddy-Stammzertifikat aus `/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt` über einen vertrauenswürdigen Weg prüfen und auf Testclients importieren. Den privaten Schlüssel niemals kopieren.
4. Als ArtimesServer-Administrator **Anwendungen → Anwendung hinzufügen → Nextcloud einrichten** öffnen, den DNS-Namen prüfen, erneut das Passwort von `admin` eingeben und die Installation bestätigen. Den Status aktualisieren. Bei einer Störung Schritt und [Fehlernummer](fehlernummern.md#docker-und-serverpakete) festhalten.
5. Bei **Erstinstallation ausstehend** am Server `sudo artimesctl applications setup` ausführen. Auf `https://cloud.home.arpa` den vorgeschalteten Schutz mit `setup` und dem angezeigten Passwort öffnen. Im Assistenten einen **eigenen Nextcloud-Administrator** anlegen. Werden technische Datenbankangaben verlangt, Installation anhalten und Image-Stand sowie Autokonfiguration prüfen.
6. Der Zeitgeber prüft den Abschluss, richtet Hintergrundaufgaben, Office und AppAPI ein und entfernt den Einrichtungsschutz nach erfolgreicher Prüfung. Für die Ersteinrichtung ein privates Fenster nutzen und den technischen Zugang nicht speichern. Bei **Betriebsbereit** alle privaten Fenster schließen und im normalen Browser mit dem Nextcloud-Konto anmelden. Bei HTTP 429 wiederholte Anmeldeversuche stoppen und die [Nextcloud-Schutzfunktion](https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/bruteforce_configuration.html) prüfen. Die technische Anmeldung ist dann entbehrlich.

### Endgültige Domain bereits im LAN verwenden

Im lokalen DNS die gewünschte Domain direkt auf die LAN-Adresse des Servers legen. Caddy versucht für öffentliche Namen zuerst Let's Encrypt über TCP 443. Scheitert die Ausstellung, ist als [zweiter Aussteller](https://caddyserver.com/docs/caddyfile/directives/tls#issuers) die lokale Caddy-CA eingerichtet. Das kann beim ersten Aufruf etwas dauern. Bis zur öffentlichen Ausstellung müssen die Testgeräte der geprüften lokalen CA vertrauen.

Für den späteren Internetbetrieb öffentliche A- und AAAA-Einträge sowie die Erreichbarkeit über TCP 443 prüfen. Beim nächsten Erneuerungsversuch erhält Let's Encrypt erneut Vorrang. Eine Änderung am Router löst keinen sofortigen Zertifikatswechsel aus. Auch bei einer späteren Störung kann wieder ein internes Zertifikat zum Einsatz kommen. Den Aussteller vor öffentlicher Nutzung kontrollieren.

Die lokale CA begrenzt den Zugriff nicht auf das LAN. Nach Abschluss der Einrichtung kann Nextcloud unter dieser Domain öffentlich erreichbar sein. ArtimesServer ändert keine Routerfreigaben. Der Managementport bleibt separat zu schützen.

### Einrichtung nach AS-2040 mit Caddy 2.6.2 fortsetzen

Die ältere Vorlage enthielt die erst ab Caddy 2.8 verwendete [Schreibweise basic_auth](https://caddyserver.com/docs/caddyfile/directives/basic_auth). Die Vorprüfung verwarf die Nextcloud-Route. Deshalb sieht man im Journal eventuell nur den erfolgreichen Start der Verwaltung. Den korrigierten Stand [installieren](../README.md#aktualisieren), dann als admin unter **Anwendungen → Nextcloud → Konfiguration** mit erneutem Passwort **Wiederherstellung prüfen** wählen. Bei unterbrochener Ersteinrichtung mit bereits angelegten Containern und gewünschtem Betrieb führt die Aktion den Start fort. Das Paket nicht löschen. Bei unterbrochenen Updates gelten die Hinweise zur Wiederherstellung weiter unten.

## Aufbau und Quellstand

| Bereich | Neue oder geänderte Dateien und Zweck |
|---|---|
| Installation | `install.sh`, `src/deploy.py`, `src/docker_host.py` prüfen Plattform, APT, Release, Startsperren und Speicherbindung. |
| Steuerung | `src/daemon.py`, `src/cli.py`, `src/applications.py`, `systemd/artimes-packages.service` und `.timer` koordinieren Aufträge und Zeitpläne. |
| Katalog | `packages/nextcloud/nextcloud.json`, `src/packages_host.py` definieren Anforderungen, Herkunft, Verzeichnisse und Compose-Aufrufe. `src/nextcloud.py` enthält den anwendungsspezifischen Lebenszyklus. Weitere Anwendungen brauchen einen geprüften Treiber. |
| Oberfläche | `src/web.py`, `src/dashboard.tpl`, `src/storage.tpl`, `src/docker.tpl`, `src/private.js` liefern Navigation, Status, Administration und Report. `src/https_config.py` bindet die Anwendungsroute ein. |
| Sicherung | `src/backups.py` und `src/checkpoints.py` verwalten Dumps und Btrfs-Stände. |
| Nachweise | `tests/test_apps.py`, `tests/test_installer.py`, `tests/test_phase1.py`, `tests/test_storage.py`, `tests/restore-lab.sh`, README, dieser Bericht, Auftrag, Fehlernummern und Fremdsoftwarehinweise. |

Die [Docker-Paketquelle für Ubuntu](https://docs.docker.com/engine/install/ubuntu/) liefert Engine, CLI, containerd.io und das Compose-Plugin ab 2.33.1. Die Startsperren für docker.service, docker.socket und containerd.service werden vor der Paketinstallation eingerichtet. Der bestehende Root-Dienst verarbeitet über den lokalen Socket genau definierte Aktionen. Der Webprozess erhält keinen Docker-Socket. Ein systemd-Zeitgeber ruft jede Minute `artimesctl docker tick` auf. Die gemeinsame Sperre verhindert parallele Schreibaufträge von Installer, Speicherverwaltung und Paketen.

Der Zeitgeber aktiviert die Laufzeit erst nach Prüfung von Pool, UUID, Mount, Schreibbarkeit, Platz und Wartungszustand. Die Bindung steht in `/etc/artimes/docker-pool.json`. systemd-Drop-ins koppeln die Dienste über BindsTo und After an die Mount-Unit und prüfen vor dem Start erneut. Ein Poolwechsel erfordert eine geplante Migration. Die Container haben keine eigene Neustartautomatik. Der Zeitgeber berücksichtigt Sollzustand und unterbrochene Aufträge. Bei teilweisem Ausfall kann ein manueller Neustart nötig sein.

## Images und Versionen

| Dienst | Katalogvorgabe | Bezug |
|---|---|---|
| Nextcloud und Cron | `docker.io/library/nextcloud:35-apache` | [Offizielle Images](https://github.com/docker-library/official-images/blob/master/library/nextcloud) |
| MariaDB | `docker.io/library/mariadb:11.4` | [Nextcloud-Systemanforderungen](https://docs.nextcloud.com/server/stable/admin_manual/installation/system_requirements.html) |
| Redis | `docker.io/library/redis:8.6` | [Offizielle Images](https://github.com/docker-library/official-images/blob/master/library/redis) |
| Collabora CODE | `docker.io/collabora/code:26.04.6.2.1` | [Hersteller-Tags](https://hub.docker.com/r/collabora/code/tags) |
| HaRP | `ghcr.io/nextcloud/nextcloud-appapi-harp:v0.4.8` | [Herstelleranleitung](https://github.com/nextcloud/HaRP/blob/v0.4.8/README.md) |

**Tatsächlich gestartete Versionen und Digests liegen noch nicht vor.** Auf dem Entwicklungsrechner war Docker nicht verfügbar. Beim Pull werden Betriebssystem, Architektur und eindeutiger Repository-Digest geprüft. Compose verwendet die aufgelösten Digests. Cron übernimmt exakt das Cloud-Image. Für die Abnahme die Datei `state/deployment.json`, die Ausgabe von `docker version`, `docker compose version` und die installierten App-Versionen erfassen. Verfügbarkeit und Zusammenspiel aller Tags müssen auf beiden Architekturen bestätigt werden.

Die [Autokonfiguration des Apache-Images](https://github.com/nextcloud/docker/blob/master/35/apache/config/autoconfig.php) erhält MYSQL_HOST und einheitlich die Dateivarianten für Datenbank, Benutzer und Passwort. Damit bleibt die Wahl des Administrators beim Benutzer. Es werden keine Nextcloud-Adminvariablen gesetzt.

## Speicher und Vertrauen

Unter `/srv/docker/<Pool>/` liegen die folgenden Verzeichnisse. Die [separate containerd-Ablage](https://docs.docker.com/engine/storage/containerd/) wird zusätzlich zum Docker-Datenpfad gebunden.

```text
engine/
containerd/
applications/nextcloud/
  owner
  state/                     Btrfs-Subvolume
    html/                    Nextcloud, Daten, Konfiguration und Apps
    database/                MariaDB
    harp-certs/
    secrets/
    compose.json
    manifest.json
    deployment.json
  backup/database/           SQL-Dumps und Metadaten
  snapshots/                 schreibgeschützte Wiederherstellungspunkte
```

SYSTEM enthält weiterhin Programm, Dienstkonfiguration, Journal und Verwaltungszustand in `/var/lib/artimes-storage/packages.json`. Diese Datei enthält die Zuordnung zum Paket und gehört zusammen mit Speicherzustand, Domain- und Dienstkonfiguration in die geschützte externe Sicherung. Redis nutzt temporären Speicher. Vor Änderungen werden Besitzerkennung, Pool und Subvolume geprüft. **Entfernen** erhält den Datenbestand. Endgültiges Löschen benötigt Passwort, passende Instanz und `LÖSCHEN nextcloud`. Es gibt keine globale Docker-Bereinigung.

### MariaDB und InnoDB-Redo-Log

Artimes startet MariaDB mit `--innodb-log-file-size=256M` (268.435.456 Byte). Bei laufenden Installationen überprüft der erste erfolgreiche Fünf-Minuten-Check nach dem Update die aktive Größe. Unter 128 MiB vergrößert Artimes das Log auf 256 MiB und liest den Wert erneut aus. [MariaDB 11.4 unterstützt diese Änderung im Betrieb](https://mariadb.com/docs/server/server-usage/storage-engines/innodb/innodb-system-variables#innodb_log_file_size). Für den Wechsel von 96 auf 256 MiB werden dauerhaft 160 MiB zusätzlicher Speicherplatz benötigt.

Beim nächsten verwalteten Start ergänzt Artimes die fehlende Option in älteren Compose-Dateien. Eine explizite Größenangabe bleibt dabei erhalten. InnoDB verwaltet seine Logdateien selbst.

### Collabora meldet einen Socket-Fehler beim Öffnen

Bei `Failed to fetch preset uri[https://cloud/apps/richdocuments/settings/…]` versucht Collabora die Office-Einstellungen über den falschen Port abzurufen. Intern läuft Apache unter `http://cloud`. Artimes setzt die [Nextcloud-Bedingung für den HTTPS-Proxy](https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/reverse_proxy_configuration.html) `overwritecondaddr` auf `^172\.30\.221\.1$`. Damit gilt die HTTPS-Vorgabe für Caddy, während Anfragen von Collabora über HTTP beantwortet werden. Die öffentliche Nextcloud-Adresse bleibt unverändert.

Die Einrichtung setzt die Bedingung vor der Office-Aktivierung. Bestehende Installationen erhalten sie beim ersten erfolgreichen Paketcheck nach dem Update. Eigene Bedingungen bleiben erhalten. Zur Kontrolle ein Dokument öffnen, bearbeiten, speichern und erneut öffnen. Die Statusprüfung vergleicht Rückrufadresse und IP-Freigabe mit den Artimes-Vorgaben. Sie öffnet keine Dokumente.

### Adressvergabe und Umstellung bestehender Installationen

Im Netz `artimes-nextcloud` (172.30.221.0/24) nutzt das Gateway die Adresse .1, Nextcloud .2 und Office .3. Docker vergibt dynamische Adressen für HaRP und Cron ausschließlich aus 172.30.221.128/25. Damit bleiben die festen Adressen auch bei ausgeschalteten Diensten frei. Nextcloud und Office starten weiterhin zuerst.

Beim ersten Paketlauf nach dem ArtimesServer-Update wird eine aktivierte Installation automatisch geprüft. Für eine gestoppte Installation geschieht das erst beim nächsten Start. **Bei der Umstellung ist Nextcloud kurz nicht erreichbar.** Der Dienst prüft Besitz, Container und Netzwerk sowie die neue Compose-Konfiguration. Er schließt die Route und ersetzt nur die vier Frontcontainer und die bisherige verwaltete Bridge. MariaDB, Redis, das Backend-Netz, Bind-Mounts und Volumes bleiben erhalten. Bei einem Abbruch prüft der nächste Start die Datei und das tatsächlich vorhandene Netz erneut. Bei einem unterbrochenen Start mit AS-2091 aus der Zeit vor der Netzumstellung versucht der Zeitgeber die reguläre Einrichtung des neuen Netzes, sofern Nextcloud bereits konfiguriert und aktiviert ist und kein Update oder Rollback ansteht. Bei anderen unterbrochenen Aufträgen zuerst „Wiederherstellung prüfen“ verwenden.

Vor der Freigabe und bei der regelmäßigen Zustandsprüfung vergleicht ArtimesServer die aktiven Adressen mit dem Netzplan. Die minütliche Paketprüfung erkennt auch einzelne fehlende Dienste. Unbekannte Netzkonfigurationen und fremde Container blockieren die Umstellung. Siehe [AS-2103 bis AS-2105](fehlernummern.md).

Nur von ArtimesServer verwaltete Container sind zulässig. Die Prüfung umfasst auch gestoppte Container. Die kurzlebigen Restic-Aufträge benutzen dieselbe exklusive Auftragssperre. ArtimesServer meldet Verstöße und sperrt Paketstarts, Updates und die Migration. Es beendet keine fremden Container. Direkter Zugriff auf die Docker-API bleibt privilegiert und kann diese Anwendungsprüfung umgehen.

Caddy terminiert HTTPS auf dem Host. Die flüchtige Route liegt in `/run/artimes-publish/nextcloud.caddy`. Bei Änderungen startet Caddy neu, wodurch die Verwaltung kurz unerreichbar sein kann. Für .home.arpa und .internal gelten interne Zertifikate und private Quelladressen. Der [Einrichtungsschutz](https://caddyserver.com/docs/caddyfile/directives/basic_auth) entfernt den Authorization-Header vor der Weiterleitung. Nur Loopback erhält die Ports 19081 für Nextcloud, 19082 für Office und 19083 für den ExApps-Pfad. SQL und Redis liegen im internen Backend-Netz. Für Office werden interne HTTP-Adressen, WOPI-Freigabe für 172.30.221.3 und lokale Serverzugriffe verwendet. Letztere erweitern den Zugriff der Cloud auf interne Ziele und erfordern ein vertrauenswürdiges Netz und geprüfte Apps.

**HaRP besitzt über den Docker-Socket faktisch Root-Rechte auf dem Host.** Keine zusätzlichen, von ArtimesServer unverwalteten ExApp-Container starten. Host-Bind-Mounts über HaRP sind eingeschränkt. Zusätzliche Container sperren vorsorglich Updates und Entfernung. Eine automatische Sicherung beliebiger ExApp-Daten ist offen. Die [AppAPI-Registrierung](https://docs.nextcloud.com/server/stable/admin_manual/exapps_management/ManagingDeployDaemons.html) liest den Schlüssel über Standardeingabe ein. Während OCC läuft, können privilegierte Beobachter das Argument im Container sehen.

Neue Passwörter für `setup`, MariaDB und Redis haben 24 Zeichen. Sie enthalten Groß- und Kleinbuchstaben, Ziffern und mindestens eines der Zeichen `-`, `.` und `_`. Der Generator lässt leicht verwechselbare Zeichen aus. Der technische HaRP-Schlüssel behält 64 Hexzeichen. Ein Update erhält alle bestehenden Zugangsdaten.

Zufällige technische Passwörter verbleiben in einem privaten Verzeichnis. Einzelne Dateien sind für den jeweiligen Dienst lesbar eingebunden. Der Report enthält nur Einrichtungsinformationen ohne Passwörter. Das Setup-Passwort ist am lokalen Root-Terminal über `artimesctl applications setup` abrufbar. Webzugriffe erfordern Administratorrechte, CSRF-Prüfung und erneute Passwortprüfung. Die Anzeige wird nach 60 Sekunden entfernt. Downloads und Kopien bleiben vertraulich und müssen verschlüsselt aufbewahrt werden. Daten, Dumps und Snapshots auf dem Pool sind nicht automatisch verschlüsselt.

## Nextcloud-Hinweise nach der Installation

Beim ersten erfolgreichen Fünf-Minuten-Check einer neuen oder bereits laufenden Nextcloud-Version ergänzt Artimes fehlende [Systemwerte](https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/config_sample_php_parameters.html). Eigene Werte bleiben erhalten.

- `default_phone_region` ist für Deutschland auf `DE` voreingestellt.
- `serverid` erhält für den einzigen Webserver die Zahl `1`, wenn die ID fehlt oder auf `-1` steht. Die Instanz-ID bleibt erhalten.
- `maintenance_window_start` erhält den Wert `0`. Nextcloud plant geeignete tägliche Hintergrundaufgaben zwischen 00 und 04 Uhr UTC ein.
- Caddy sendet für die fertig eingerichtete öffentliche Nextcloud-Domain `Strict-Transport-Security: max-age=15552000`. Die Regel gilt für 180 Tage. Bei einem späteren Zertifikatsfehler können Browser den Zugriff blockieren. Einrichtung, lokale Domains unter `.home.arpa` oder `.internal` und die Verwaltungsroute setzen diesen Header nicht.

Artimes startet `occ maintenance:repair --include-expensive` einmal je erkannter Nextcloud-Version innerhalb der eingestellten **Wartungsstunde** (Vorgabe 03 Uhr Serverzeit), auch bei ausgeschalteten automatischen Updates. Der Befehl umfasst neben den MIME-Migrationen weitere Reparaturen und kann den gemeinsamen Auftragsplatz lange belegen. Bei verpasster Stunde folgt der nächste Versuch am Folgetag. Bei Abbruch oder Zeitüberschreitung nach dem Start bleibt ein Hinweis im Paket sichtbar. Vor einer manuellen Wiederholung prüfen, ob der PHP-Prozess noch läuft. Artimes wiederholt den Auftrag für diese Version nicht automatisch.

## Betrieb und Wiederherstellung

- Standardmäßig alle vier Stunden SQL-Export über [mariadb-dump](https://mariadb.com/docs/server/clients-and-utilities/backup-restore-and-import-clients/mariadb-dump) mit Transaktion, Routinen, Ereignissen und Triggern. Die Kompression läuft mit Zstandard Stufe 15 und zwei Threads. Nach erfolgreicher Pipeline, Kompressionstest und SHA-256-Erfassung wird `latest.sql.zst` atomar ersetzt. Es bleiben die letzten sechs Erfolge sowie je ein Stand aus sieben Tagen, vier Kalenderwochen und sechs Monaten. Zeiträume können dieselbe Datei verwenden.
- Um 03 Uhr Ortszeit prüft der Zeitgeber standardmäßig Updates. Einstellungen im Docker-Reiter ändern. Verpasste Zeitfenster werden nicht tagsüber nachgeholt. Bei Überschneidung hat die Updateprüfung Vorrang. Schon die Prüfung kann Images herunterladen. Unveränderte Digests und Apps führen zu keinem Austausch. Neue Tag-Reihen erfordern eine Katalogänderung. App-Updates hängen von der OCC-Ausgabe ab.
- Vor einer Änderung schließen die HTTPS-Routen der Anwendung. Cron stoppt, Nextcloud geht in Wartung, ein zusätzlicher Dump entsteht. Erst nach Stopp des gesamten Pakets wird das geprüfte Subvolume schreibgeschützt gesichert. Nach Migration und Funktionsprüfung erfolgt die Freigabe. Standardmäßig bleiben drei Punkte.
- Bei Fehlern nach dem Snapshot versucht der Dienst die Rückkehr zum vorherigen Paket einschließlich Datenbank, Dateien, Secrets und Images. Der fehlerhafte Baum bleibt als `failed-…` zur Prüfung erhalten. Nach erfolgreichem Rücksetzen pausiert die Automatik. Speicherplatz dieser Bäume überwachen.
- Bei Unterbrechung zuerst Fehlerschritt, freien Platz, Mount und Paketstatus prüfen. **Wiederherstellung prüfen** nur nach Sichtung auslösen. Ohne sicheren Rücksetzpunkt oder bei unterbrochenem Verzeichnistausch ist manuelle Prüfung nötig. Keine Marker löschen und keinen Pool neu anlegen. Vor Eingriffen alle verbliebenen Stände extern sichern.

**Ein SQL-Dump allein enthält keine Benutzerdateien.** Die lokalen Dumps und Btrfs-Snapshots liegen auf demselben Pool. Die [Restic-Sicherung](data-backup.md) überträgt zusätzlich bei jedem Sicherungslauf einen neuen MariaDB-Dump mit Prüfsumme auf das BACKUP-Ziel. Für einen Totalausfall zusätzlich konsistente Stände der Benutzerdateien samt Konfiguration, Verwaltungsdaten und Image-Referenzen verschlüsselt auf ein unabhängiges Medium übertragen. Die Wiederherstellung nach vollständigem Poolverlust einschließlich neuer UUIDs ist noch kein automatisierter Vorgang.

## Lokale Testergebnisse

Am 13.12.2026 unter Windows mit Python, Git Bash und synthetischen Testdaten durchgeführt.

| Prüfung | Ergebnis |
|---|---|
| Python unittest für test_apps, test_phase1, test_deploy und Speicherverwaltung gemäß Muster `test_[apds]*.py` | 104 Tests, 103 bestanden, 1 übersprungen. SO_PEERCRED benötigt Linux. |
| Installer unter Git Bash mit simulierten Systemwerkzeugen | Alle 11 Tests bestanden, einschließlich Startsperren vor APT, Wiederholung, Plattform und Fehlerausgaben. |
| Docker-Reiter mit Beispieldaten im Browser | Sichtprüfung durchgeführt. Webtests prüfen Rechte, erneute Anmeldung und Report. |
| Laborimport | Nur Shell-Syntax geprüft. Keine echte Datenbank gestartet. |

Insgesamt 114 bestandene Tests und eine offene Linux-Prüfung. Die 24 Pakettests umfassen simulierte Mount- und Platzfehler, fremde Ressourcen, Registry-Ausfall, Architektur und Digests, Geheimnisse, Assistent, Zeitfenster, Rotation, Abbruch, Versionssprünge, Rollback und Löschschutz. Diese Ergebnisse belegen keine praktische Funktion der externen Dienste.

## Praktische Abnahme auf Ubuntu · vollständig offen

Für jeden Versuch Git-Revision, Architektur, Uhrzeit, Versionen, Soll- und Ist-Ergebnis ohne Secrets protokollieren. Fehler ausschließlich in rücksetzbaren Labor-VMs mit synthetischen Daten provozieren. Vor jedem Fehlerfall einen unabhängigen VM-Stand anlegen.

1. **Installation und Speicher.** Vor und nach Einrichtung des Pools, bei erneutem Installerlauf und nach Neustart die folgenden Daten vergleichen. Ohne gültigen Mount müssen Engine, Socket und containerd gesperrt bleiben. Bei fehlendem, falschem, vollem oder schreibgeschütztem Laufwerk keinen Ersatzspeicher auf SYSTEM akzeptieren. Auch den Verlust des Mounts bei laufendem Betrieb prüfen.

   ```bash
   sudo artimesctl docker status
   systemctl is-active docker.service docker.socket containerd.service
   systemctl list-timers artimes-packages.timer
   findmnt -t btrfs
   ```

   Erst mit bestätigtem Mount die Engine abfragen. DockerRootDir und den containerd-Parameter --root mit dem eingebundenen Pool vergleichen. Auf unerwartete Daten in /var/lib/docker und /var/lib/containerd prüfen.

   ```bash
   sudo docker info --format '{{.DockerRootDir}} {{.Driver}}'
   systemctl show containerd.service -p ExecStart
   sudo docker ps -a
   sudo ss -lnt
   ```

2. **Erstinstallation.** Durchlauf mit und ohne Registry-Zugriff, ungeeigneter Architektur, blockierter Datenbank, falschen Zugangsdaten, ungültiger Proxykonfiguration und Abbruch wiederholen. Keine doppelte Instanz und kein ungeschützter Assistent. Status nach Korrektur und erneuter Ausführung prüfen.
3. **Funktion und Persistenz.** Zwei Testkonten, Datei mit Prüfsumme, Freigabe und Office-Dokument anlegen. Speichern, gemeinsam bearbeiten, erneut öffnen. In Nextcloud Cron-Ausführung, Redis-Sperren und AppAPI-Testdeployment prüfen. Nach Neustart, Containerneuerstellung und Entfernen mit Datenerhalt erneut Dateien, Konten, Konfiguration, Secrets und Integrationen vergleichen.
4. **Sicherheit.** Mit zweitem Client LAN-Zugriff und Zertifikatskette prüfen. Keine direkt erreichbaren Datenbank-, Redis-, HaRP-Verwaltungs- oder Loopback-Ports. Mit user und falschem Passwort Aktionen, Report und Ersteinrichtung ablehnen. Zeitablauf und Cache prüfen. Logs auf synthetische Testpasswörter kontrollieren. Parallelaktionen und Fremdverzeichnisse müssen blockiert werden.
5. **Sicherungen.** Automatische und manuelle Dumps erzeugen. Uhrzeit, Größe, SHA-256, Zstandard-Test, Rotation und Ziel von latest.sql.zst kontrollieren. Fehler bei Export und Kompression provozieren. Letzter Erfolg muss erhalten bleiben. Für den Import eine reguläre synthetische Dumpdatei und das bereits lokal vorhandene MariaDB-Image auf einen separaten Laborhost bringen. DIGEST durch die 64 Hexzeichen des erfassten Digests ersetzen.

   ```bash
   bash tests/restore-lab.sh --isolated-lab DUMP.sql.zst docker.io/library/mariadb@sha256:DIGEST
   ```

   Das Skript importiert in eine kurzlebige, netzisolierte Instanz mit tmpfs, prüft Tabellen und entfernt diese Instanz. Erwartet wird das Standardpräfix oc_. Zusätzlich in einer isolierten Kopie Dateien, Konfiguration und Datenbank zusammen wiederherstellen und Testlogin sowie Dateiinhalt prüfen.
6. **Updates.** Container-IDs bei unverändertem Stand vergleichen. Geänderte Digests, App-Update, gesperrten Versionssprung, überlappenden Dump und Wartungsfenster testen. Vor und nach Snapshot-Erzeugung jeweils gesondert abbrechen. Bei Migrationsfehler und Neustart sollen entweder der vollständige vorige Stand oder eine gesperrte Instanz mit nachvollziehbarem Fehler vorliegen. Daten und Digest nach Rollback vergleichen.
7. **Ressourcen.** Es gibt bislang **keine Messwerte**. Die Installationsgrenzen von 6 GiB Gesamtspeicher, 3 GiB verfügbarem RAM und 20 GiB freiem Speicherplatz sind vorläufig. Vor Änderungen beim Update werden 5 GiB freier Platz verlangt. PHP-Limit 768 MiB und InnoDB-Puffer 512 MiB sind Konfigurationswerte. Auf beiden Plattformen im Leerlauf, bei gleichzeitiger Office-Nutzung und Upload sowie bei Export und Update regelmäßig `free -h`, `sudo docker stats --no-stream`, `sudo docker system df` und `sudo btrfs filesystem usage /srv/docker/POOL` erfassen. Spitzenwerte, Swap, OOM-Ereignisse und Laufzeiten protokollieren. Erst danach Mindestwerte festlegen.

Vor Freigabe zusätzlich die [Fremdsoftwareprüfung](THIRD_PARTY_NOTICES.md) für die tatsächlich gezogenen Images abschließen.
