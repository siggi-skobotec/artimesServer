# Anwendungen und kontinuierliche Funktionsüberwachung

## Bedienung

Unter **Anwendungen** sieht der Administrator die installierten Anwendungen mit ihrer Betriebsbereitschaft und aktiven Diagnosen. **Details** führt zu den Messwerten, **Konfiguration** zu den bisherigen Aktionen. Über **Anwendung hinzufügen** sind auch noch nicht installierte Pakete und die Wiederaufnahme einer fehlgeschlagenen Einrichtung erreichbar. Collabora wird mit Nextcloud verwaltet. **Technische Docker-Details** zeigt die Infrastruktur. Ein fehlender Docker-Healthcheck allein löst keinen Alarm aus.

Das Passwort für die erste Nextcloud-Anmeldung als `setup` gibt nur `sudo artimesctl applications setup` an einem Terminal aus. Der Webreport enthält keine Passwörter mehr. Alte Downloads können noch gültige Geheimnisse enthalten.

## Aufbau und Datenmodell

Der Dienst `artimes-rctrl` startet in `daemon.py` einen eigenen Sekundentakt für Systemmessungen, einen Schreiber und einen Monitor für Anwendungen. Das Paketjournal bleibt die Quelle für Installation, Sollzustand und Zeitplan. Der bestehende Worker führt Änderungen und Backups weiterhin unter der Speichersperre aus.

- `health.py` verwaltet Intervalle, fällige Arbeiten, Zustände und Diagnosen. Für jeden Prüftyp läuft höchstens ein Worker. Bei geänderter Paketidentität verwirft der Monitor verspätete Ergebnisse. Langsame Prüfungen laufen außerhalb der Sperre für den Statusabruf.
- `Monitor.probe(key, record, cloud, services)` liefert ein Paar aus Messwerten und optionalem Containerinventar. Die Prüfungen in `probes.py` und `backup_health.py` liefern Dictionaries oder signalisieren mit `Fault` eine Diagnose mit fester Meldung, Schweregrad und optionaler Sofortauslösung. Der Worker ergänzt Zeit und Dauer. Ausnahmen werden nicht als Rohtext weitergegeben.
- `health.php` erhält die fest vorgegebene Aufgabe über die Umgebung und den Programmtext per Standardeingabe. Ausführung im verwalteten Cloud-Container als www-data. Der privilegierte Daemon behält seine Beschränkung auf lokale Sockets und Netlink. Der Webdienst erhält keinen Docker-Zugriff.
- `applications.py`, `backups.py` und `data_backup.py` ergänzen das bestehende Journal um Versuche und Exportmesswerte. `resources.py` liefert die gemeinsamen Systemmessungen. Die Vorlagen verwenden keine V3-Beispieldaten.

Das JSON-Format mit `schema_version=1` enthält pro Anwendung ID, Anzeigenamen, `operational_state`, Prüfzeit, letzten Erfolg, Komponenten, Messwerte, aktive Zähler und Diagnosen. Die Prüfzeit bezeichnet den jüngsten Teiltest. Jede Komponente enthält ihre eigene Zeit, Dauer in ms einschließlich Docker-Aufruf, Messwerte und gegebenenfalls eine Veraltungsmarkierung. Zeiten sind ISO-8601 mit Zone, Größen in Byte, Dauern in Sekunden und Raten in dezimalen MB/s.

### Zustände und Fehlercodes

| Zustand | Bedeutung |
|---|---|
| ready | Alle erforderlichen Prüfungen erfolgreich |
| not_ready | Erforderliche Funktion ausgefallen oder aktive fatale Störung |
| unknown | Prüfung ausstehend, unklar oder älter als zwei Intervalle plus 15 Sekunden |
| initializing | Installation oder Ersteinrichtung |
| maintenance | Geplante Wartung oder Speicherarbeit |
| disabled | Absichtlich gestoppt |

Eine Diagnose enthält Code, Komponente, Meldung, Schweregrad, erste und letzte Beobachtung, Anzahl, Aktivstatus und Zeitpunkt der Behebung. Pro Code bleibt der letzte Vorfall im RAM. Dienstneustart und Wechsel der überwachten Installation setzen den Diagnosecache zurück. Wiederholte Ausfälle zählen als Beobachtungen desselben aktiven Vorfalls. Der erste vorübergehende Ausfall ergibt zunächst einen unbekannten Messwert. Der zweite löst die Diagnose aus. Ein fehlendes, volles oder schreibgeschütztes Ziel löst sofort Fatal aus.

Info beschreibt einen Zustand, Warning einen Prüfbedarf, Error eine Störung und Fatal den Ausfall einer erforderlichen Funktion. Eine Zeitüberschreitung beim Backup ändert die Bereitschaft allein nicht. Behobene Vorfälle bleiben in den Details ohne aktiven Zähler sichtbar. Office hängt von Nextcloud ab. Der Ausfall von Office blockiert Nextcloud nicht.

| Codes | Erste Prüfung |
|---|---|
| ENGINE, CLOUD, PUBLIC, DATA | Docker-Dienst, interner Status, öffentliche Adresse mit TLS, DOCKER-Mount und Datenrechte |
| CRON, CRON_DELAY, LOGS, SIZE | Cron-Container, Zeit des letzten Laufs, Logformat und Datenpfad |
| DB, DB_STATS, DB_SIZE, DB_LOGS | Anwendungszugriff, Statusrechte, Schema und Logtreiber |
| SLOW_QUERIES, INNODB_DEADLOCKS | Zunahme im letzten Messintervall untersuchen |
| REDIS, REDIS_WRITE, REDIS_STATS, REDIS_LIMIT, EVICTED_KEYS | Anmeldung, Schreibrechte, INFO, Speicherlimit und Verdrängung |
| OFFICE, OFFICE_PUBLIC, INTEGRATION | Discovery, Capabilities, HTTPS und richdocuments |
| CAPACITY, REPOSITORY, INTEGRITY | BACKUP-Einhängung, Platz, Schlüssel und letzte vollständige Prüfung |
| BACKUP_ATTEMPT, BACKUP_DURATION, MISSED, DUMP | Versuch, Zeitbudget, Fälligkeit und Datenbankexport |

Bestehende [AS-Fehlernummern](fehlernummern.md) bleiben für Verwaltungsaktionen gültig.

### Prüfintervalle und Schnittstellen

Die Standardwerte stehen in `health.INTERVALS`. Die Budgetprüfung läuft alle zehn Sekunden. Die Systemmessung hat einen getrennten Takt. Es gibt keinen zusätzlichen Backup-Zeitgeber.

| Abstand | Prüfung |
|---|---|
| 1 s | CPU, I/O-Wait, RAM, Swap |
| 10 s | Aktiver Lauf, Dauer, Fälligkeit und Dumpstatus |
| 15 s | Docker-Dienst und zugeordnete Container |
| 30 s | Internes status.php, SQL-Funktion, Redis PING |
| 60 s | Cron, Datenpfad, Protokolle, Office intern, BACKUP-Kapazität |
| 5 min | Öffentliches status.php, Redis-Schreibtest, SQL- und Redis-Statistik, Office extern und Integration, technische Übersicht |
| 1 h | Datenverzeichnis und SQL-Größen |
| 6 h und nach Sicherungsversuch | Lesender Repository-Zugriff außerhalb laufender Aufträge |

Langsame fehlgeschlagene Prüfungen werden frühestens nach einer Minute erneut angesetzt. HTTP hat drei Sekunden Verbindungszeit und sechs Sekunden Gesamtzeit. Der Docker-Client für PHP bekommt zehn Sekunden, die Größenmessung 200 Sekunden mit internem 180-Sekunden-Limit und die Repository-Prüfung 30 Sekunden.

**Nextcloud.** Intern und über die konfigurierte HTTPS-Domain müssen HTTP 200, gültiges JSON, Installation, Wartungszustand, Upgradeflag und Version plausibel sein. HTTPS aus dem Servernetz kann an internem DNS, Hairpin-NAT oder fehlendem CA-Vertrauen scheitern. Die Prüfung belegt keine Erreichbarkeit aus dem Internet. Der Datenpfad wird auf den richtigen Pool, Verzeichnisrechte und .ncdata geprüft. Es wird keine Nutzdatei geschrieben. Der [Hintergrunddienst](https://docs.nextcloud.com/server/latest/admin_manual/configuration_server/background_jobs_configuration.html) wird über Containerzustand und lastcron beurteilt. Nach 15 Minuten ohne Nachweis erscheint eine Warnung.

Die Größenmessung verwendet den physischen Ersatzwert von `du -sx -B1` einschließlich Papierkorb, Versionen und Cache. Bei Btrfs können Blöcke geteilt sein. Eine eindeutige logische Summe individueller Benutzerdateien ist noch offen. Das JSON-Dateilog wird ab Inode und Offset mit höchstens 4 MiB je Durchgang ausgewertet. Für die letzten 24 Stunden werden Ereignisse ab Level 3 gezählt. Große oder rotierte Protokolle können unvollständig sein.

**MariaDB.** PDO verwendet die vorhandene Anwendungskennung, kein Root-Passwort. Die Funktion erfordert Anmeldung, SELECT 1 und SELECT auf der validierten appconfig-Tabelle. Status und Größen verwenden [SHOW GLOBAL STATUS](https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/show/show-status), Systemvariablen und die sichtbaren Tabellen des eigenen Schemas in information_schema. Daten- und Indexgrößen sind Schätzungen. Namen und Präfixe sind auf Buchstaben, Ziffern und Unterstrich begrenzt. Es werden keine Rechte vergeben. Die Anwendungskennung besitzt über den Prüfbedarf hinausgehende Rechte. Der Nachweis eines separaten minimalen Rollenprofils steht aus. Die Logauswertung erfasst bis zu 2.000 Docker-Zeilen pro Abruf ab Zeitcursor und gibt nur Anzahlen aus. Separate Server-Logdateien werden nicht eingelesen.

**Redis.** Der Prüfdienst akzeptiert ausschließlich die beiden Schreibweisen `redis` und `tcp://redis` für den verwalteten Dienst. Ein anderer Host sperrt die Prüfung, bevor Zugangsdaten gesendet werden. Anmeldung über die verwaltete Konfiguration, PING und ausgewählte INFO-Felder. Ein zufälliger Schlüssel unter `artimes:healthcheck:` erhält mit NX und EX eine Lebensdauer von 30 Sekunden. Nach GET entfernt ein [atomarer Wertvergleich](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) ausschließlich den eigenen Wert. Bei Kollision folgen bis zu zwei neue Schlüssel. Kein Scan oder Löschen von Anwendungsschlüsseln. Bei Redis und MariaDB entfallen Zählerdifferenzen ohne Ausgangswert, nach erkennbaren Neustarts und bei Zählerrückgang.

**Office.** Die Gesamtanzeige setzt ein betriebsbereites Nextcloud voraus. Bei einer Störung zeigt die Karte die betroffenen Nextcloud-Prüfungen getrennt von den Office-Ergebnissen an. Beim installierbaren Collabora-Image werden /hosting/discovery mit XML-Struktur, erlaubten Hosts und Ausschluss von DTDs sowie /hosting/capabilities als JSON geprüft. Die Integration liest Aktivierung und interne sowie öffentliche WOPI-URL aus richdocuments. Keine periodische Aktivierung oder Änderung der Konfiguration. EuroOffice ist nur als simulierter Prüfadapter vorhanden. Editor, WebSocket, Rückkanal und Speichern eines Testdokuments sind noch nicht implementiert.

## Sicherungen

Das Zeitbudget ist der Abstand zwischen zwei geplanten lokalen Terminen in tatsächlichen Sekunden. Jeder Lauf behält seinen damaligen Wert. Ohne Zeitplan erfolgt keine Bewertung. Unter 75 % gibt es keine Zeitdiagnose, ab 75 % einschließlich genau 100 % eine Warnung, darüber einen Fehler. Ein langer Lauf wird nicht abgebrochen. Übersprungene Folgetermine werden zusammengefasst. Es entsteht keine Nachholwarteschlange.

Die letzten 40 Versuche einschließlich Unterbrechungen bleiben im Journal. Bei einem Abbruch ohne belastbare Dauer bleibt diese unbekannt. Die [Restic-Ausgabe](https://restic.readthedocs.io/en/stable/075_scripting.html) liefert den logischen Umfang und versionsabhängig die neu gepackten Bytes. Geteilt durch die gesamte Auftragsdauer und 1.000.000 ergeben sich zwei unterschiedliche MB/s-Werte. Die optionalen Betriebssystemraten verwenden die Differenz der Sektorzähler der Btrfs-Mitglieder mal 512 und enthalten fremde I/O. Systemmittel und Spitzen stammen aus dem gemeinsamen Sekundentakt.

Das Ziel muss als separates BACKUP-Subvolume mit der erwarteten UUID eingehängt sein. Der Monitor prüft freien Platz und Schreibrechte sowie Repository-Fingerabdruck, Schlüssel und lesbare Snapshot-Metadaten. Der Prüfcontainer erhält das Repository schreibgeschützt, ohne Netzwerk und ohne automatischen Image-Download. Die Metadatenabfrage erwirbt die vorhandene Speichersperre und verwendet `snapshots --no-lock`. Sie entfernt keine Locks. Restic-Code 3 gilt als Teilerfolg ohne Rotation. Die normale Sicherung prüft das Repository vor der Rotation. Die vollständige Datenprüfung bleibt manuell. Ein erfolgreicher Check ersetzt keinen Restore.

Bei neuen SQL-Exporten werden Export- und Kompressionscodes getrennt erfasst. Der dekomprimierte Datenstrom wird mit wc gezählt und der Exitcode von zstd geprüft. Die temporäre Datei wird erst danach atomar umbenannt. Der Restic-Auftrag verifiziert die Aufnahme von Dump und Metadaten. Die bestehenden Regeln bleiben erhalten. Restic behält 7 tägliche, 4 wöchentliche und 12 monatliche Stände. Lokale SQL-Exporte behalten 6 aktuelle, 7 tägliche, 4 wöchentliche und 6 monatliche Stände. Die Auftragsbezeichnung „24-7-12“ weicht davon ab und wurde nicht als Freigabe zur Löschung älterer Sicherungen interpretiert. Siehe [Sicherung und Wiederherstellung](data-backup.md).

## Systemmessung und Anzeige

Die erste CPU-Zeile aus `/proc/stat` enthält alle logischen Kerne. Der Monitor bildet die Differenzen der ersten acht Zähler. Die Summe abzüglich Idle und I/O-Wait geteilt durch die Summe ergibt die Auslastung. Steal, IRQ und SoftIRQ zählen zur Auslastung. Die bereits enthaltene Gastzeit wird nicht erneut addiert. I/O-Wait wird separat ausgewiesen. Start, Zählerrückgang und Lücken liefern zunächst keinen CPU-Wert. RAM ist MemTotal abzüglich MemAvailable, Swap ist SwapTotal abzüglich SwapFree. Fehlender Swap bleibt ohne Prozentwert.

Der monotone Takt hält 300 Sekunden im RAM. Je Messgröße entstehen unabhängig voneinander 240 Fenster à 15 Sekunden und 288 Fenster à 300 Sekunden mit Minimum, Median, Maximum und gültiger Anzahl. Fehlende Werte bleiben Lücken. Die Uhrzeit dient zur Anzeige und bei Neustart zur Altersbestimmung. Bei vorhandenem geprüftem DOCKER-Pool wird die Datei `.artimes-metrics-v1.json` alle fünf Minuten und beim regulären Stopp atomar geschrieben. Der Dienst liest die Historie beim Start oder bei nachträglicher Verfügbarkeit ein. Ohne diesen Pool bleibt die Historie im RAM.

Die Übersicht fragt aktuelle Werte alle zwei Sekunden ab. Die Anwendungsübersicht erneuert nur ihre Karten alle 15 Sekunden. Detailseiten zeigen den Stand beim Aufruf. Der Browser formatiert Zeitpunkte und Zahlen lokal. Dynamische Antworten verwenden no-store. Versionierte Grafiken und Skripte bleiben cachefähig. Das Bibliotheksmotiv verwendet seine natürliche Bildproportion und die Fensterhöhe. Von Faktor 1 bis einschließlich 1,15 wird es auf die Breite gestreckt. Darüber erscheinen das proportionale Bild, seitlicher Rahmen und schwarze Flächen. Unter 4:5 gilt die schmale Sonderansicht.

## Lokale Management-Schnittstelle

Der Webdienst verwendet den vorhandenen Unix-Socket mit Peer-Prüfung. `storage.health` liefert die Anwendungsdaten, `storage.metrics` optional ein ausgewähltes Zeitfenster mit interval 15 oder 300. Die Browserroute `/usage` erfordert eine Anmeldung. `/applications`, zugehörige Unterseiten und `/docker` sind auf Administratoren beschränkt. Änderungen behalten POST, CSRF, erneute Authentifizierung und die bisherigen Aktionslisten. Statusabrufe können weder eine Zieladresse noch einen auszuführenden Befehl festlegen. Protokollinhalte werden kategorisiert und dynamische Texte durch die Vorlagen maskiert.

```bash
sudo artimesctl applications list
sudo artimesctl applications status
sudo artimesctl applications status nextcloud
sudo artimesctl applications status office
sudo artimesctl applications status backupserver
sudo artimesctl system metrics
```

Die Befehle lesen JSON aus demselben Cache. Für Zabbix Agent 2 sind abhängige Items aus einem gemeinsamen Abruf vorgesehen. Geeignete Felder sind operational_state, counts, last_success, components, metrics.age_seconds, metrics.interval_utilization_percent, metrics.history, components.capacity.metrics, metrics.dump_failed sowie current.cpu und current.ram. Es wurden weder ein Zabbix-Agent noch sudo-Regeln eingerichtet. Der Einrichtungsbefehl gehört nicht zur Telemetrie.

## Lokaler Abschlussbericht

### Ausgeführt

- Windows, Python und Git Bash. Von 154 Tests außerhalb der Installer-Suite bestanden 153. Ein Linux-spezifischer Test wurde übersprungen. Elf isolierte Installer-Tests bestanden. Keine Installation ausgeführt. Die JS-Syntaxprüfungen und `git diff --check` waren erfolgreich.
- Mit synthetischen Daten geprüft wurden unter anderem Rollen und Cache, Diagnoseauflösung, Fehlerisolierung, SQL- und Redis-Rückmeldungen, Office-Parser, Ausfall eines optionalen Größenchecks, fehlende, volle und schreibgeschützte Backupziele, Teil- und Abbruchfälle, defekte komprimierte Exporte, Durchsatz, CLI-JSON, Uhrsprung, Lücken, Ringüberlauf und Wiederherstellung aus einer temporären Datei.
- Bei 3.600 Sekunden Budget ergaben 0 und 2.699 Sekunden keine Warnung, 2.700, 2.880 und 3.600 Sekunden eine Warnung und 3.601 Sekunden einen Fehler. Die Bereitschaft blieb erhalten.
- Chrome mit lokal gerenderten Vorlagen und simulierten Diensten. Sechs Ansichten in 16 Fenstergrößen einschließlich HD, Full HD, WQHD, 4K, 16:10, 3:2, 18:9, Ultrawide und schmalen Fenstern. Keine gemessenen seitlichen Seitenüberläufe im abschließenden Lauf. Am exakten Grenzwert mit simulierten Fenstermaßen wurde der Streckmodus aktiv, eine Einheit darüber der proportionale Modus. Kein erneuter Bildabruf bei Kartenaktualisierung und keine Passwortfelder in der Übersicht. 24-Stunden-Umschaltung im Browser geprüft.
- Lokale Einzelmessung mit 86.400 synthetischen Sekunden und vier Messgrößen. Für die Verarbeitung ohne Wartezeiten benötigte Python 1,07 Sekunden Wandzeit. Ein separater tracemalloc-Lauf ermittelte 868.866 Byte belegten Python-Speicher und 876.298 Byte Spitze. Die vollständige JSON-Antwort umfasste 171.293 Byte. 1.000 Statusabzüge mit drei simulierten Anwendungen dauerten 0,313 Sekunden. Diese Werte betreffen ausschließlich die lokale Berechnung ohne Kernelzugriffe, Container, PHP, Netzwerk, Persistenz oder Browser. Die reale CPU-Last, Prozessgröße und Plattenaktivität am Zielsystem sind offen.

### Ausstehende Laborabnahme

Es gibt für diesen Stand keinen Testnachweis mit realen Anwendungsdiensten. Auf dem Windows-Arbeitsplatz standen PHP-CLI, Docker und eine freigegebene Ubuntu-Testumgebung nicht zur Verfügung. Insbesondere das PHP-Skript wurde noch nicht mit PHP geparst oder ausgeführt.

1. Im isolierten Ubuntu-Labor den Dienst ohne Login starten. Socket-Rechte, parallele Clients, Neustart mit eingehängtem und verspätet eingebundenem DOCKER-Pool, Ausfall der Historienablage und echte Last der periodischen Prüfungen messen.
2. Mit den konkreten Image-Digests PHP-Syntax, Erweiterungen, Dateirechte, Netzwerknamen, SQL-Berechtigungen, Zähler, Logrotation und Cron nachweisen. Redis-Kollision, Ablauf nach Abbruch, falsche Zugangsdaten und Speicherdruck nur an einer Testinstanz prüfen. TLS, Discovery, Capabilities und WOPI mit realem Caddy prüfen.
3. Ein leeres Testrepository verwenden. Unterbrechung, Sperren, Timeout und Bereinigung eines gegebenenfalls weiterlaufenden Prüfcontainers, falschen Schlüssel, Mountwechsel, USB-Ruhezustand, zeitliche Überschneidungen und Betrieb über eine Zeitumstellung prüfen. DATA und SQL aus einem bestätigten Stand in eine getrennte Umgebung wiederherstellen.
4. Unterschiedliche echte Browser-Zoomstufen, weitere Browser, Logvolumen und gleichzeitige Langzeitnutzung prüfen. Ein dauerhaft exportiertes Diagnosearchiv, eine unabhängige externe Netzsonde, ein vollständiger Office-Editor-Test, ein produktives EuroOffice-Paket und ein Zabbix-Template sind nicht enthalten.
