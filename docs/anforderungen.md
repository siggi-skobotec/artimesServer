# Fachanforderungen der Appliance

## Geltung

Phase 1 erfasst reale System-, Hardware-, Speicher- und Gesundheitsdaten lesend. Bei fehlenden Informationen ausdrücklich unbekannt melden. Keine synthetischen Betriebsdaten. Rollen admin und user, lokale Passwortwiederherstellung. Phase 2 ergänzt die bestätigte Neuanlage von Btrfs-Verbünden einschließlich Wartung und Auftragsstatus. Anwendungen, Backups und Migrationen bleiben spätere Ziele. [Netzanforderungen](netz.md) gelten für die spätere Freigabe.

## Plattform und Systemgrenze

Nur Ubuntu Server 26.04 LTS samt allen 26.04.x, bevorzugt minimal, reguläre Ubuntu-Kernel einschließlich HWE. Kein Desktop, Interim oder älteres Release. 28.04 erst nach Veröffentlichung und Qualifizierung. Keine automatischen Distributionswechsel. Für die Onlineinstallation sind Netzwerk, Internet, administrative Rechte und Ubuntu-Paketwerkzeuge erforderlich. SSH bleibt unabhängiger administrativer Notfallzugang. Keine parallelen unverwalteten Serverdienste einplanen. Nur Ubuntu-/Kerneltreiber. Keine herstellerspezifische Verwaltung.

Referenz für spätere Tests ist die LincPlus LincStation N1 mit Celeron N5105, 16 GB RAM, 128 GB System-eMMC, zwei 1-TB-NVMe-SSDs und externer USB-Festplatte. Keine Modellbindung. x86-64 und ARM64 berücksichtigen. Ein späteres generisches eMMC-Image muss ohne Geräteidentitäten, Hostschlüssel und Kundengeheimnisse erstellt werden. Individuelle Werte erst am Gerät erzeugen.

Modulvorschlag unter artimesServer für Python umfasst daemon, web, cli, inventory, jobs, storage, maintenance, backup_media und update. Docker und Backupsteuerung später ergänzen. Beide Dienste, Webressourcen, CLI, venv, Konfiguration, Aufträge, Überwachung und Wiederanlauf vollständig auf SYSTEM. [Betriebsentwurf](betrieb.md) für Installation, Rechte und Kommunikation beachten.

## Inventar und Schutz

- Rechnerhersteller, Produkt, Boardtyp, CPU, Architektur, RAM, OS-Version und physische Gerätezahl bestmöglich liefern. NVMe, SATA, SAS, SCSI, IDE, eMMC und USB nach Fähigkeiten behandeln. Virtuelle Zwischenschichten für die Schutzprüfung erhalten.
- Je Gerät interner Schlüssel, aktueller Linux-Name, Hersteller, Modell, Kapazität, Seriennummer soweit verfügbar, stabile Identität, Anzeigename, Registrierung, Gesundheit, Pool, Partitionen, Signaturen, Dateisysteme, Mounts, Belegung und verfügbarer Platz. Fehlende Werte ausdrücklich markieren. Mitglieder von logischem Speicher trennen.
- SYSTEM niemals durch Speicheroperationen verändern oder formatieren. Von Root, Boot, EFI, Swap und allen Systempfaden über Partitionen, Mapper, LUKS, LVM, md, Mehrgeräte-Dateisysteme und physische Eltern alle beteiligten Geräte und überlappenden Zugriffe sperren. Auch ungemounteten Fremdbestand prüfen. Bei unvollständiger Zuordnung keine betroffenen Änderungen. Fremde Verbünde einschließlich ZFS nur erkennen und anzeigen.
- Gerätename ist keine Identität. WWN, NVMe-Kennungen, Seriennummer und Topologie abgleichen. Duplikate, Medienwechsel, unbekannte Nutzer und inkonsistente Signaturen sperren. Nur ganze eindeutig geeignete Geräte. Nur die bestätigte Neuanlage darf eine GPT mit einer einzigen Datenpartition schreiben. Kein zusätzliches Volume-Management. Vorhandene Daten und Signaturen nur nach ausdrücklicher Freigabe entfernen.
- SMART, NVMe-Health, verfügbare eMMC-Lebensdauer, Temperatur, Medienfehler und Verschleiß über vorhandene Werkzeuge erheben. Fehlendes SMART allein schließt Geräte nicht aus. Bestätigte Nichtverfügbarkeit als gelben Hinweis SMART UNAVAILABLE anzeigen. Unvollständige Messwerte am Seitenende zusammenfassen. HEALTHY nur bei belastbarem positivem Befund, sonst UNKNOWN ohne Befund. WARNING, CRITICAL und FAILED sofort bis zum Pool melden. DISCONNECTED separat vom letzten Messwert führen. Fehlendes erwartetes Mitglied als Poolstörung behandeln.

## Produktivspeicher

Je ausgewähltem Laufwerk eine neue GPT mit einer ausgerichteten Linux-Datenpartition. Btrfs mit SINGLE, RAID1, RAID1C3 oder RAID0 nach [Phase 2](phase2.md). DATA, DOCKER und BACKUP erhalten je ein Subvolume ohne feste Größen oder Quotas. DOCKER darf nur einmal vergeben werden. Keine zusätzliche md- oder LVM-Schicht. Sicherheitsprüfungen und Wartung vor der einmalig bestätigten Neuanlage sind verbindlich.

Planbare Aktionen sind Neuanlage, Zuordnung kompatibler Pools und Rollen, Hinzufügen, Entfernen, Ersetzen, Anzeigenamen, Backupregistrierung und ausdrückliche Poollöschung. Voraussetzungen und Risiken an die ADMIN-Oberfläche liefern. Entfernen nur nach Prüfung von belegten Blöcken, Profilen, Metadaten und Arbeitsreserve. Kein Erfolg versprechen. Bei Defekt keine erzwungene Reparatur oder automatische Degradierung.

Docker und Compose später ohne klassische VM betreiben. Images, Layer, Buildcache, Docker-Root und persistente containerd-Inhalte nach DOCKER. Persistente Anwendungsdaten, Konfiguration und Datenbanken möglichst über explizite Bind-Mounts nach DATA. Geplant sind Nextcloud, Apache/PHP, MariaDB, Redis, Collabora und optional Nextcloud HaRP. Vor allen Startwegen einschließlich Socket-Aktivierung und Containerneustart korrekte Mounts, Pool-IDs, Rollen, Schreibbarkeit, Mitglieder und Wartungszustand prüfen. Bei Verlust Zugriffe stoppen. Keine Ausweichverzeichnisse auf SYSTEM.

## USB-Backups

Nur separate ganze USB-Geräte mit bestätigter USB-Abstammung, ohne Überschneidung mit SYSTEM oder Produktivspeicher. Bevorzugt externe Festplatten, je Medium eigenes ext4 und eigenes verschlüsseltes Restic-Repository. Kein gemeinsamer USB-Pool in v0.1. Unbekannte Medien nie automatisch formatieren oder nutzen. Registrierung und Formatierung getrennt freigeben.

Mehrere Medien (z. B. BACKUP_01 bis BACKUP_03) dauerhaft speichern. Je Medium interne ID, Anzeigename, Hersteller, Modell, optionale Seriennummer, Kapazität, stabile Gerätekennung, Dateisystem-UUID, Registrierungsdatum, letzte Erkennung, Verbindungsstatus und letzter Gesundheitsbefund. An- und Abstecken automatisch erkennen, bei Start und nach Ereignisverlust neu abgleichen. Später Repository-ID, Backupzeit und Integritätsprüfungen ergänzen.

Später unbeaufsichtigt konsistente Sicherungen mit lokalem Zugang sowie individuellen unabhängigen Service- und Kunden-Recovery-Zugängen ermöglichen. Wiederherstellung auf fremder Hardware ohne Artimes testen. Keine Schlüssel ausschließlich auf dem Ursprungsgerät aufbewahren. Strategie, Aufbewahrung und Konsistenzverfahren gesondert freigeben.

## Aufträge und Systempflege

Persistente eindeutige Jobs mit Phasen, Fortschritt, Fehler und Wiederaufnahmeprüfung. Kritische Arbeiten gegenseitig ausschließen, auch bei Timer-Start. Abbruch einer Browsersitzung oder Ausfall des Webdienstes darf Jobs nicht abbrechen. Bei relevanten Speicheränderungen gilt folgende Reihenfolge.

1. Konfliktsperre erwerben, Plan, Identität, Abhängigkeiten, Bestätigung und Backupstand prüfen.
2. Wartung und bisher aktive Dienste dauerhaft erfassen, neue produktive Starts blockieren.
3. Anwendungen und Container geordnet beenden, konkurrierende Backups und Updates ausschließen, nur betroffene Dienste stoppen. Netzwerk, SSH, beide Verwaltungsdienste und notwendiges Monitoring erhalten.
4. Offene Zugriffe, Zustand und Geräte erneut prüfen. Nur freigegebene Schritte ausführen und tatsächliches Ergebnis verifizieren.
5. Nur zuvor aktive Dienste kontrolliert unter der Wartungssperre starten und prüfen. Erst nach Erfolg Wartung beenden. Bei unklarer Lage geschützt bleiben und Hilfe anfordern.

Nach Stromausfall autonom booten, vor Produktivstart offene Vorgänge mit Istzustand abgleichen. Keine blinde Wiederholung. Reguläre Routinearbeiten über systemd-Timer und dieselbe Auftragskontrolle planen. Systemzustand, Gesundheit, Füllstand, Btrfs-Scrub, Medien, Backups und Integrität, Docker und Anwendungen, Ubuntu-Sicherheitsupdates, freigegebene Programmupdates, begrenzte Logs und kontrollierte Neustarts berücksichtigen. Später Zabbix Agent 2 nur lesende, bereinigte Statuswerte ohne Adminrechte geben. ArtimesMaster bleibt optional und außerhalb des aktuellen Entwurfs.

## Management-Weboberfläche

Vollständig auf dem Ubuntu-Host betreiben. Management unabhängig von Containern, Apache, Nextcloud, Produktivspeicher und externen Webressourcen halten. Lokale Templates, einfache CSS- und JavaScript-Mittel, bei Bedarf schlankes Python-Webframework. Port, HTTPS, Anmeldung und Sitzungsgrenzen gemäß [Betrieb](betrieb.md).

- **USER** erhält eine vereinfachte lesende Übersicht mit Serverstatus, Anwendungsverfügbarkeit, Speicherbelegung, Backupstatus, registrierten Backupmedien, Handlungsbedarf, Softwarestand und Wartungszustand. Keine administrativen Rohdaten oder Änderungsrechte.
- **ADMIN** erhält zusätzlich die vollständige Hardware- und SMART-Ansicht, Poolverwaltung, Assistenten, USB-Medienverwaltung, Aufträge, Wartungsmodus, Systemkonfiguration, Updates, Fehler und Diagnose sowie später Docker-, Anwendungs- und Backupkonfiguration.
- Bei Ausfall des Daemons Diagnose mit Verbindungszustand zeigen. Veraltete Werte mit Messzeit markieren. Keine vorgetäuschten Erfolge. Bei Ausfall des Webdienstes laufen Aufträge autonom weiter. Fortschritt nach neuer Anmeldung über persistente Job-ID abrufen.

### Designrichtlinie für die Weboberfläche

Die Oberfläche ist primär für Desktop- und Notebook-Bildschirme ausgelegt. Die Zielgrößen sind **HD, Full HD, WQHD und 4K** mit den Seitenverhältnissen **16:9, 16:10 und 3:2**. Auch Ultrawide und schmale Browserfenster bei unterschiedlichen Zoomstufen berücksichtigen. Maßgeblich ist die verfügbare Fläche in CSS-Pixeln. Bei Layoutänderungen in diesen Formaten prüfen, ob Navigation, Inhalte und Bedienelemente lesbar und ohne Überlappungen erreichbar bleiben.

Tablets und Smartphones gehören derzeit nicht zum Prüfumfang. Ob eine mobile Bedienung für die Serververwaltung sinnvoll ist, bleibt offen. Bei Bedarf erhalten Tablets und Smartphones jeweils eigene kompakte Templates, die auf die Aufgaben und Bedienung am jeweiligen Gerät zugeschnitten sind.

### Inventar in der ADMIN-Ansicht

Hersteller, Produkt, Rechner-/Boardtyp, CPU, Architektur, RAM, OS-Version und Anzahl relevanter physischer Geräte ausgeben. Nicht verfügbare Daten kennzeichnen. Virtuelle und temporäre Geräte standardmäßig ausblenden, Abhängigkeiten über Details sichtbar machen. ADMIN kann eindeutig zugeordnete Laufwerke für beide Webansichten aus- und einblenden. Inventar, Systemschutz und echte Warnungen bleiben erhalten. SYSTEM und alle geschützten Träger eindeutig kennzeichnen. LVM, mdadm, ZFS und sonstige Fremdverbünde nur anzeigen.

Je Gerät Linux-Name, Hersteller, Modell, Kapazität, Seriennummer soweit verfügbar, stabile ID, Anzeigename, Gesundheit, Pool, Partitionen, Dateisysteme, Mountpoints, Belegung, verfügbarer Platz und Registrierungsdatum. Unbekannt nicht als null Bytes darstellen. Grafischer Partitions- oder Kapazitätsbalken mit daneben aufklappbarer Detailtabelle. Erst physische Mitglieder, danach einmal die logische Poolkapazität. Gemeinsamen freien Platz für DOCKER und DATA nicht doppelt zählen. Verzeichnisgrößen sind keine Quotas.

HEALTHY, WARNING, CRITICAL, FAILED, UNKNOWN und DISCONNECTED mit Text darstellen. Warnungen und Ausfälle sofort hervorheben und am Pool zeigen. Fehlende Messwerte ergeben keinen positiven Befund. Getrennte USB-Medien samt letzter Erkennung und letztem Befund sichtbar halten.

### Speicherassistent

Nur vom Daemon zugelassene Aktionen anbieten. Ganze Geräte für Btrfs-Pool auswählen, unterstützten Bestand zuordnen, DOCKER und DATA gemeinsam oder auf zwei physisch getrennte Pools legen, Geräte hinzufügen, entfernen oder ersetzen, umbenennen, USB-Backup registrieren und Pools ausdrücklich löschen. Keine Partitionierung oder Verwaltung fremder Volume-Schichten.

Vor komplexen Änderungen verständlichen Plan mit betroffenen IDs, Kapazität, Datenverlust, Dienstausfall, Backupstatus und verbleibenden Risiken zeigen. Bei single kann ein Mitgliedsausfall den gesamten Pool kosten. Vorprüfung garantiert keinen Erfolg. Signaturentfernung und Löschung ausdrücklich bestätigen lassen. Bei Zustandsänderung neu planen. Wartungsmodus, Sperren und notwendige manuelle Schritte vom Daemon anzeigen. Keine automatische Wiederholung einer Änderung nach Kontaktverlust.
