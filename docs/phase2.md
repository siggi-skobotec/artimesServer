# Phase 2 · Speicherverwaltung

**Stand 13. Dezember 2026. Implementiert und simuliert getestet. Keine praktische Freigabe für Produktivdaten.**

Ziel ist Ubuntu Server 26.04 LTS einschließlich Point Releases. Die Implementierung enthält echte Schreibbefehle. Die Entwicklung lief auf Windows mit synthetischen Blockgeräten. Es gab keinen Zugriff auf den Zielserver, keine Formatierung realer oder virtueller Medien und keinen praktischen Ubuntu-Abnahmelauf.

## Bedienung

1. Im Browser als `admin` anmelden und **Speicher verwalten** öffnen. Die Auswahl ist unabhängig vom Ausblendefilter des Systemmonitors.
2. Namen, ganze Laufwerke, Redundanz und mindestens einen Verwendungszweck wählen. **Verbund hinzufügen** ergänzt eine Zeile. **Entwurf entfernen** verwirft ausschließlich die geplante Zeile. Namen, Zuordnung und Zwecke im Entwurf lassen sich bis zur Freigabe ändern.
3. **Plan prüfen** validiert alle Entwürfe im Daemon. Die Vorschau zeigt nur neue Verbünde mit den betroffenen Geräten, den geschätzten Kapazitäten und den Mountpoints. Änderungen an einem bestehenden Verbund werden abgelehnt. Weggelassene Verbünde bleiben unverändert.
4. Vor der Bestätigung Modell, Kennung, Kapazität, Mounts und Sicherung prüfen. Bei mehreren Geräten besonders die Seriennummern vergleichen. Die Sicherung wird in Phase 2 nicht automatisch verifiziert.
5. Die Warnung **ACHTUNG – VOLLSTÄNDIGER DATENVERLUST** gilt für alle im Plan genannten Geräte einschließlich unbekannter Partitionen und alter RAID- oder LVM-Signaturen. Das Häkchen und das Admin-Passwort werden in einem einzigen Formular bestätigt. Es gibt keine Rückfrage zu einzelnen Partitionen. Die Bestätigung ist nicht rückgängig zu machen.
6. Über **Status aktualisieren** den Auftrag verfolgen. Nach einem Browserabbruch zuerst den Status abrufen. Ein Verbindungsfehler sagt nichts darüber aus, ob der Daemon bereits mit dem Auftrag begonnen hat.

Die Administrationsseite ist nur für `admin` zugänglich. `user` sieht weiterhin die reduzierte Statusübersicht. Ausblenden im Systemmonitor ändert die Zuordnungsrechte und den Systemschutz nicht.

## Architektur und Rechte

| Komponente | Aufgabe |
|---|---|
| [web.py](../src/web.py) und [storage.tpl](../src/storage.tpl) | Unprivilegierte Formulare über HTTPS. Sitzungs-, Rollen-, Herkunfts- und CSRF-Prüfung. Eingaben werden im Browserformular und im Sitzungsentwurf gehalten. |
| [daemon.py](../src/daemon.py) | Lokaler Unix-Socket, Prüfung der Kernel-UID, begrenzte JSON-Nachrichten, separate Prüfung des Admin-Passworts und Drosselung. Nach der Freigabe läuft ein einzelner Hintergrundauftrag. |
| [storage.py](../src/storage.py) | Entwurfsregeln, Kapazitätsschätzung, einmalige Planreferenz, Status, Sperren, Fehler und Wiederaufnahme. |
| [linux_storage.py](../src/linux_storage.py) | Privilegierte Linux-Werkzeuge mit festen Argumentlisten ohne Shell. Frische Systemprüfung, GPT, Btrfs, systemd und Mounts. |
| [cli.py](../src/cli.py) | Lokaler Root-Zugang über dieselbe Validierung und Ausführung. |
| [install.sh](../install.sh) | Installiert Programme und Werkzeuge. Kein Provisionieren beim Installieren, Aktualisieren oder Booten. Verwendet dieselbe exklusive Sperre auf /opt wie der Speicherauftrag. |

Die vorhandene Anfrage `{"op":"status"}` bleibt lesend. Der Socket `/run/artimes/status.sock` akzeptiert eine JSON-Zeile je Verbindung, höchstens 65.536 Byte für Anfragen und 4 MiB für Antworten. Der Daemon akzeptiert ausschließlich Root und das Webdienstkonto. Eine erfolgreiche Antwort enthält `ok` und `status`, eine abgelehnte Anfrage ein Feld `error`.

| Operation | Eingabe und Wirkung |
|---|---|
| `storage.status` | Aktuelle Geräte, geschützte und gesperrte Pfade, eingerichtete Verbünde und Auftragsstatus. |
| `storage.plan` | Liste `pools` mit `name`, `devices`, `flags` und optional `mode`. Keine Änderung an Datenträgern. |
| `storage.apply` | Einmalige Planreferenz `token`, ausdrückliche Bestätigung `confirmed` und bei Webzugriff das vom Daemon geprüfte Admin-Passwort. Keine Gerätepfade oder Befehle als Ausführungseingabe. |
| `storage.resume` | Root oder Web-Admin mit erneutem Passwort und aktuellem Auftragsstand. Wiederaufnahme ohne erneutes Partitionieren oder Formatieren. |
| `storage.cancel` | Abbruch eines unveröffentlichten Auftrags mit aktuellem Auftragsstand und expliziter Bestätigung. Im Web zusätzlich Admin-Passwort. |

Je ein ausstehender Plan für Web und Root bleibt höchstens zehn Minuten im Speicher. Eine neue Planung derselben Schnittstelle ersetzt die vorige. Zurück zum Entwurf entwertet die Bestätigung in der Websitzung. Der Daemon prüft Referenz, SHA-256 des gespeicherten Plans und die Gerätezuordnung erneut. Eine erfolgreiche Übernahme entwertet alle übrigen Vorschauen. Das Passwort gehört weder in die Plan-Datei noch in eine Kommandozeile oder ins Journal.

### CLI

```bash
sudo artimesctl storage status
sudo artimesctl storage plan plan.json
```

Die Gerätewerte sind die stabilen `key`-Werte aus dem Speicherstatus. Die Platzhalter in diesem Beispiel bezeichnen keine realen Geräte.

```json
[
  {"name":"disk1","devices":["SCHLUESSEL_A","SCHLUESSEL_B"],"mode":"RAID1","flags":["DATA","DOCKER"]},
  {"name":"usb_backup1","devices":["SCHLUESSEL_C"],"flags":["BACKUP"]}
]
```

`sudo artimesctl storage apply plan.json` erzeugt eine **neue** Vorschau und verlangt im Terminal einmal die Eingabe `DATENVERLUST`. Nach Annahme liefert die CLI die Auftrags-ID. Eine automatische Übergabe der Bestätigung über eine Pipe ist ausgeschlossen. Eine unveränderte Konfiguration ergibt „Keine Änderungen“ ohne Schreibauftrag.

## Verbünde und Kapazitäten

Namen verwenden 1 bis 255 ASCII-Buchstaben, Ziffern, Bindestriche oder Unterstriche. Die Prüfung ignoriert Groß- und Kleinschreibung für die Eindeutigkeit. Ein Datenträger darf nur einem Verbund angehören. DOCKER darf über alle vorhandenen und geplanten Verbünde zusammen höchstens einmal vorkommen.

| Modus | Laufwerke | Daten / Metadaten | Berechnung vor Reserven |
|---|---:|---|---|
| SINGLE | genau 1 | single / dup | Kapazität des Geräts, keine Datenredundanz |
| RAID1 | ab 2 | raid1 / raid1 | Zwei Kopien auf unterschiedlichen Laufwerken |
| RAID1C3 | ab 3 | raid1c3 / raid1c3 | Drei Kopien auf unterschiedlichen Laufwerken |
| RAID0 | ab 2 | raid0 / raid1 | Kleinste Kapazität mal Anzahl als konservative Streifenschätzung. **Keine Datenredundanz** |

SINGLE und RAID1 sind die Voreinstellungen für ein beziehungsweise mehrere Geräte. RAID5 und RAID6 werden abgewiesen. Brutto ist die Summe der Gerätegrößen. Für Spiegelung mit k Kopien werden die Größen absteigend sortiert. Für jedes i von 0 bis k−1 wird die Summe ohne die i größten Laufwerke durch k−i geteilt. Das Minimum begrenzt die nutzbare Datenmenge. Die Schätzung berücksichtigt weder GPT noch Chunk-Zuteilung, Metadaten und Arbeitsreserven. Sie ist keine Platzgarantie.

| Zweck | Subvolume | Mountpoint |
|---|---|---|
| DATA | `@data` | `/srv/data/NAME` |
| DOCKER | `@docker` | `/srv/docker/NAME` mit `engine` und `containerd` |
| BACKUP | `@backup` | `/srv/backup/NAME` |

Alle Subvolumes teilen sich das Dateisystem. Anwendungsdaten gehören später über Bind-Mounts auf DATA. Die Implementierung ändert keine Docker-Datenpfade und migriert keine Container.

## Systemschutz und KISS-Initialisierung

Die Freigabe basiert auf einer neuen Abfrage von lsblk, Kernel-Mountinformationen, Swap, fstab und sysfs. Die Darstellung im Browser und der 30-Sekunden-Cache des Systemmonitors sind keine Freigabequelle. Die Zuordnung verfolgt Partitionen, mehrere Eltern bei RAID, LVM und Device Mapper bis zu den physischen Trägern. Für eingehängte Btrfs-Dateisysteme werden die Kernel-Mitglieder geprüft. Ein unklarer Systempfad, fremde aktive Abhängigkeiten, schreibgeschützte Geräte und mehrdeutige oder fehlende stabile Kennungen verhindern die Freigabe.

WWN oder Seriennummer liefern den dauerhaften Schlüssel. Während eines Auftrags werden zusätzlich Modell, Kapazität, Sektorgröße, sysfs-Pfad, Gerätenummer und Kernel-Disksequenz verglichen. Vor GPT und Formatierung erfolgt eine neue Prüfung. Offene Deskriptoren und BLKGETDISKSEQ sollen die Wiederverwendung desselben Linux-Namens erkennen. Die Wirksamkeit mit den konkreten Linux-Werkzeugen und USB-Bridges ist in der VM noch nachzuweisen.

1. Anwendungsstarts sperren, betroffene Dienste anhalten und nur zuvor erfasste, eindeutig zugeordnete einfache Mounts unter `/media/`, `/mnt/` oder `/srv/` regulär aushängen. Aktive Mehrgeräte-Dateisysteme und fremde Verbünde bleiben gesperrt. Keine erzwungenen Unmounts, keine fremden RAID- oder LVM-Deaktivierungen. Vor der ersten GPT prüft der Daemon bei allen leeren Mountverzeichnissen, ob sich das Immutable-Attribut setzen und mit lsattr nachweisen lässt.
2. [sfdisk](https://man7.org/linux/man-pages/man8/sfdisk.8.html) schreibt eine neue GPT mit einer ausgerichteten Linux-Datenpartition. Die Geometrie kommt vom Gerät, das Raster ist 1 MiB. Kein MBR-Fallback. Der Kernel liest die Tabelle neu ein. Nach udev werden GPT-Typ, PARTUUID, Größe und Kernelzuordnung geprüft.
3. Ein gemeinsamer Aufruf von [mkfs.btrfs](https://btrfs.readthedocs.io/en/latest/mkfs.btrfs.html) mit `-f -K` pro Verbund erzwingt die Erstellung mit vorgegebener UUID und Profilen. `-K` unterbindet den vollständigen Discard beim Formatieren. Kein routinemäßiges wipefs, keine vorherige Klassifikation alter Dateisysteme, kein Vollüberschreiben, kein Secure Erase. Es handelt sich nicht um forensisch sicheres Löschen. Bei echten Konflikten bleibt der Vorgang mit Diagnose stehen.
4. Btrfs-Mitglieder und Profile prüfen, Top-Level temporär unter dem privaten Zustandsverzeichnis mounten, Subvolumes und Docker-Unterordner anlegen und das Top-Level wieder aushängen. Symlinks und belegte Zielverzeichnisse werden abgelehnt.
5. Für jeden Verbund einen markierten Block in `/etc/fstab` atomar ergänzen. Fremde Inhalte müssen erhalten bleiben. UUID, Subvolume, [nofail und begrenzte Gerätewartezeit](https://man7.org/linux/man-pages/man5/systemd.mount.5.html) verhindern eine beabsichtigte harte Bootabhängigkeit des Hosts. Leere Zielverzeichnisse erhalten vor dem Mount das Immutable-Attribut. Wenn das Host-Dateisystem dies nicht unterstützt, scheitert die Einrichtung.
6. GPT, UUID und Gerätebestand, Daten- und Metadatenprofil, Subvolumes, exakte Mounts, Docker-Verzeichnisse und fstab prüfen. Die Schreibprobe erfolgt erst auf einem geprüften Mount über einen geöffneten Verzeichnisdeskriptor. Erst danach wird READY gespeichert und die Wiederfreigabe der Dienste geprüft.

## Wartungsmodus und Ausfälle

`/var/lib/artimes-storage/storage.json` enthält Verbünde, Auftrag, Status, Zeitpunkte, letzten erfolgreichen Schritt und Fehler. Vorherige Aufträge werden beim nächsten Auftrag als `job-ID.json` archiviert. `maintenance` ist die dauerhafte Startsperre im selben privaten Verzeichnis. Werkzeugaufrufe und Fehler lassen sich über `sudo journalctl -u artimes-rctrl` untersuchen.

Der Daemon berücksichtigt vorhandene Units für `artimes-backup.service`, den zugehörigen Timer, `artimes-app-*.service`, `docker.socket` und `docker.service`. `containerd.service` wird nur bei ausdrücklicher Kennzeichnung durch `/etc/artimes/containerd-exclusive` als dediziert behandelt. Diese Kennzeichnung darf bei gemeinsam genutztem containerd nicht gesetzt sein. Fremde Anwendungen und frei gestartete Backup-Prozesse werden nicht pauschal beendet. Die zugehörigen Artimes-Anwendungen und der Backupdienst selbst sind spätere Phasen.

Der Daemon ruft die vollständige Liste der installierten Units ab und wählt die unterstützten Dienste lokal aus. Fehlen alle optionalen Dienste, geht die Einrichtung mit leerer Stoppliste weiter. Schlägt die Abfrage selbst fehl, endet der Versuch vor Wartung und Partitionierung. Details liefert `sudo journalctl -u artimes-rctrl -n 50`.

Die erfassten Dienste erhalten systemd-Ergänzungen für Wartung und Mount-Abhängigkeiten. DATA und DOCKER werden konservativ für die erfassten Verbraucher vorausgesetzt. BACKUP bindet nur die Backup-Units. Nur zuvor aktive Dienste sollen nach Erfolg wieder starten. SSH, Netzwerk, Caddy und Artimes-Verwaltung bleiben außerhalb der Stoppliste.

| Zustand | Bedeutung |
|---|---|
| PLANNED | Virtuelle Auswahl, kein Schreibauftrag |
| PREPARING | Wartung und Freigabe |
| PARTITIONING / FORMATTING | GPT oder neues Btrfs wird geschrieben |
| MOUNTING / VERIFYING | Einrichtung und Nachprüfung |
| READY | Validierter Verbund beziehungsweise abgeschlossener Auftrag |
| MISSING / DEGRADED | Kein Mitglied vorhanden beziehungsweise Prüfung nicht vollständig erfolgreich |
| ERROR | Auftrag angehalten, Wartung bleibt aktiv |
| CANCELLED | Auftrag abgebrochen, bisherige Änderungen bleiben bestehen |

### Nach einem Fehler

1. In der Speicherverwaltung den fehlgeschlagenen Schritt, die [Fehlernummer](fehlernummern.md) und die Geräte prüfen. Ein laufender Auftrag lässt sich weder abbrechen noch erneut starten.
2. Benötigt ein Auftrag im Zustand `ERROR` eine korrigierte Version, nach dem Abruf und der Vorprüfung `sudo bash install.sh --update` verwenden. Der Installer prüft, ob die Wartungsmarke zum Journal passt. Installer und Speicherauftrag teilen sich die exklusive Sperre auf `/opt`. Das Update verändert weder den Auftrag noch die Wartungsmarke.
3. Nach erfolgreicher Btrfs-Erstellung **Prüfen und fortsetzen** wählen und das Admin-Passwort eingeben. Der Daemon prüft die Geräte und UUIDs. Er richtet fehlende Subvolumes und Mounts ein und prüft Daten- und Metadatenprofile. Danach den Status aktualisieren.
4. Falls der Auftrag aufgegeben werden soll, **Auftrag abbrechen und Wartungsmodus beenden** öffnen, den Abbruch bestätigen und das Admin-Passwort eingeben. Im Terminal ist `sudo artimesctl storage cancel` mit interaktiver Bestätigung verfügbar.

Ein Abbruch entfernt nur unveränderte Dienstabhängigkeiten des angehaltenen Auftrags. Er ist gesperrt, wenn neue Verbünde bereits übernommen, aktiv oder in der fstab eingetragen sind. Bestehende produktive Verbünde müssen bereit sein. Datenträger, geschützte Mountverzeichnisse und Protokoll bleiben erhalten. Zuvor gestoppte Dienste werden beim Abbruch nicht gestartet. Vor einem manuellen Start deren Speicherpfade prüfen.

Ein nicht lesbares Journal sperrt die Speicherverwaltung. Die lesende Inventarschnittstelle bleibt separat verfügbar. Bei einem Abbruch gibt es kein Rollback gelöschter Nutzdaten und keine automatische Wiederholung. Status und Journal prüfen. Nach einem Prozessabbruch kann der letzte Phasenname mit `running=false` stehen bleiben. Bei verifizierbaren Dateisystemen kann Root mit `sudo artimesctl storage resume` die Mount- und Prüfphase erneut anstoßen. Fehlt der Nachweis über die erwartete GPT oder Dateisystem-UUID, bleibt die Wartung für die manuelle Klärung aktiv. Die Sperrdatei nicht löschen. Bereits fertiggestellte Verbünde nicht neu formatieren.

## Testbericht und offene Abnahme

| Ebene | Ergebnis am Entwicklungsrechner |
|---|---|
| Phase 2 | 32 automatisierte Tests in [test_storage.py](../tests/test_storage.py) mit simulierten Geräten, temporären Dateien, WSGI und abgefangenen Linux-Befehlen |
| Bestehende Tests | 56 bestanden, ein Linux-spezifischer SO_PEERCRED-Test unter Windows übersprungen |
| Browser | Chrome mit isoliertem Profil und synthetischen Daten bis zur Bestätigungsseite für zwei unterschiedlich große Laufwerke mit RAID1, DATA und DOCKER. Kein echter Schreibauftrag. |
| Ubuntu Server 26.04.x | **Nicht praktisch getestet.** Keine freigegebene VM, kein Loop- oder Hardwaretest, keine Bootabnahme. |

Die Simulation prüft SYSTEM einschließlich indirekter Zuordnung, EFI und Swap, Gerätewechsel, doppelte Namen, Datenträger und DOCKER, ungültige Modi, Kapazitäten, die vier Profilkombinationen im Werkzeugaufruf, SINGLE, RAID1, USB-BACKUP und gemeinsame DATA-/DOCKER-Nutzung. Weitere Fälle umfassen unveränderte Übernahme, parallele Aufträge, Neustart bei Wartung, fehlendes Backupmedium, verweigerte Schreibprobe, fehlenden Mountschutz vor GPT, fehlendes Journal, fehlerhafte Profile, fremde fstab-Zeilen, Benutzerrechte und Browserbestätigung. MBR, GPT und alte Dateisysteme sind ausschließlich modellierte Ausgangszustände. Die Simulation weist keinen tatsächlichen Austausch alter Metadaten nach.

```bash
python3 -B -m unittest discover -s tests -v
```

Die Tests benötigen die in requirements.txt genannten Python-Pakete und Bash für die Installer-Tests. Die Tests dürfen niemals Werkzeuge gegen reale Produktivgeräte starten. Für eine praktische Freigabe separat eine isolierte VM ohne Host-Durchreichungen mit ausschließlich entbehrlichen virtuellen Festplatten und individuellen Seriennummern bereitstellen.

1. Systemdisk direkt und über LVM, dm-crypt, RAID, EFI, Swap und Mehrgeräte-Btrfs prüfen. Bei unklarer Auflösung darf kein Schreibbefehl starten. Nicht ausgewählte Testmedien vor und nach dem Durchlauf byteweise vergleichen.
2. MBR, GPT, alte Signaturen, verschiedene logische Sektorgrößen sowie ungleiche Kapazitäten mit allen Profilen prüfen. Kernel-Neueinlesen, udev, tatsächliche PARTUUIDs, Dateisysteme und ein zweites unverändertes Übernehmen nachweisen.
3. USB-Wechsel und Ausfälle an jeder Phasengrenze simulieren. Wiederanlauf ohne Formatierung, ohne unbeabsichtigten Dienststart und ohne Fallback-Schreibzugriff auf SYSTEM prüfen.
4. Dienste, Startreihenfolge, Systemstart ohne BACKUP, UUID-Konflikte, Mountschutz, fstab-Metadaten und Fehler bei vollem Zustandsdateisystem prüfen. Verwaltung und SSH müssen erreichbar bleiben.

Erst die praktische Abnahme kann die Sicherheit des Zusammenspiels von Kernel, Hardware, systemd, Dienstzuständen und externen Werkzeugen bestätigen.
