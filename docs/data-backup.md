# Versionierte DATA-Sicherung

## Einrichten

1. Einen eingebundenen DOCKER-Pool, mindestens einen DATA-Pool und einen getrennten Pool mit ausschließlich BACKUP bereitstellen. Bereits eingerichtete Pools weiterverwenden. Keine Laufwerke neu formatieren.
2. Als `admin` unter **Anwendungen → Anwendung hinzufügen → BackupServer einrichten** die Quellen prüfen und das Ziel auswählen. Alle verwalteten DATA-Pools werden bei jedem Lauf neu ermittelt. Ein neues Repository belegt ausschließlich den Ordner `artimes-data` im ausgewählten BACKUP-Mount. Ein vorhandener gleichnamiger Ordner wird nicht übernommen.
3. Ein eigenes Backup-Passwort mit 16–128 Zeichen wählen, bestätigen und zusätzlich in einem unabhängigen Passwortmanager aufbewahren. Bei Verlust von Server und Passwort sind die verschlüsselten Daten nicht wiederherstellbar. Für geplante Aufträge liegt das Passwort auf SYSTEM unter `/var/lib/artimes-storage/restic.key`, nur für root lesbar. Das Passwort nie direkt in eine Befehlszeile oder in ein Supportprotokoll schreiben.
4. Zeitplan auswählen. Vorgabe ist täglich um 02:15 Uhr Serverzeit. Alternativ sind Intervalle von 1, 2, 4, 6, 8 oder 12 Stunden sowie rein manueller Betrieb möglich. Die Uhrzeit bestimmt das Raster. Bei sechs Stunden ab 02:15 laufen Sicherungen um 02:15, 08:15, 14:15 und 20:15.
5. ArtimesServer-Adminpasswort eingeben und **Einrichten und jetzt sichern** wählen. Über **Status aktualisieren** den Fortschritt prüfen. Die erste Sicherung startet auch im manuellen Modus. Spätere Änderungen mit **Zeitplan speichern** bestätigen. **Jetzt sichern** startet einen einzelnen Lauf. **Sicherung prüfen** liest alle gespeicherten Daten und kann bei großen Archiven lange dauern.

## Umfang und Grenzen

Beispiel für einen Server mit `main_disk` und `backup1`:

| Auf dem Host | Im Restic-Container |
|---|---|
| `/srv/data/main_disk` | `/data/main_disk` nur lesbar |
| Aktueller MariaDB-Export der verwalteten Nextcloud mit Prüfdatei | `/databases/nextcloud.sql.zst` und `/databases/nextcloud.sql.zst.json` nur lesbar |
| `/srv/backup/backup1/artimes-data` | `/repo` schreibbar |
| `/var/lib/artimes-storage/restic.key` | `/key` nur lesbar |

Die Sicherung umfasst auch versteckte Dateien. Symbolische Links werden als Links gesichert. Zusätzliche Mounts unter DATA oder BACKUP blockieren den Auftrag. Beim Lesen können sich Dateien ändern. Für einen konsistenten Stand zusammengehöriger Dateien die schreibende Anwendung anhalten oder einen konsistenten Export auf DATA ablegen. Es gibt keinen atomaren Zeitpunkt über mehrere Pools.

**Die Nextcloud-Datenbank ist enthalten.** Bei der ersten Sicherung, jedem geplanten Lauf und „Jetzt sichern“ erstellt Artimes einen neuen transaktionalen MariaDB-Export. Das gilt auch bei deaktiviertem lokalen Dump-Zeitplan. Die Integritätsprüfung „Sicherung prüfen“ liest nur das Archiv. Artimes prüft den Export, die Zstandard-Kompression, SHA-256 und beide Dateipfade im neuen Stand vor der Rotation. Unter „Sicherungsstände“ zeigt „DATA + SQL-Dump“ die Versionen mit Datenbank an. Ältere DATA-Stände bleiben unverändert.

Ist das Datenbankpaket gestoppt, mit Daten entfernt oder in einer unterbrochenen Migration, kann kein frischer Export garantiert werden. Der gesamte Sicherungslauf stoppt dann ohne Restic-Rotation. Paket wieder in Betrieb nehmen und „Jetzt sichern“ wählen. Vor jedem Lauf muss auch auf DOCKER Platz für den Export sein.

Erfasst wird die im Paket deklarierte MariaDB-Datenbank `nextcloud`. Fremde Container, MariaDB-Systemtabellen, die laufenden Datenbankdateien und der Redis-Cache werden nicht kopiert. Für Nextcloud-Nutzerdateien und Konfiguration auf DOCKER ist zusätzlich eine [vollständige Anwendungssicherung](docker.md#betrieb-und-wiederherstellung) erforderlich. Das Archiv allein ist kein vollständiges Nextcloud-Abbild.

## Ablauf

Artimes verwendet das [Restic-Herstellerimage](https://hub.docker.com/r/restic/restic/tags) aus dem [Paketmanifest](../packages/restic/restic.json). Die Einrichtung prüft die Architektur und speichert den Digest. Aktualisierungen des Images erfolgen derzeit nicht automatisch. Die kurzlebigen Container benötigen weder Netzwerk noch Docker-Socket. Nur der eigentliche Dateiexport erhält lesenden Zugriff auf DATA. Es gibt keinen dauerhaft laufenden Sicherungsdienst.

Der vorhandene Minutentimer und die gemeinsame Sperre koordinieren Speicherverwaltung, Updates und Sicherungen. Zur vollen Stunde hat der Nextcloud-Zeitplan Vorrang. Belegte Zeitfenster können sich verzögern. Nach einer Pause wird höchstens der zuletzt fällige Lauf nachgeholt. Bei abgebrochenem Auftrag zuerst die Ursache klären und manuell sichern. Während langer Sicherungen können zeitgleiche Nextcloud-Wartungsfenster entfallen.

Vor dem Schreiben prüft Artimes Datenträger, Dateisystem-UUID, Btrfs-Subvolume und Repository-Konfiguration. Fehlt das Ziel, wird kein Ersatzordner auf SYSTEM angelegt. Bei einem Fehler bleiben vorhandene Sicherungen erhalten. Keine automatische Formatierung, kein automatisches Entsperren verwaister Restic-Sperren. Bei unterbrochener Ersteinrichtung mit bereits angelegtem Schlüssel oder Repository ist eine manuelle Bestandsprüfung erforderlich. [Fehlernummern](fehlernummern.md#data-sicherung)

[Restic](https://restic.readthedocs.io/en/stable/040_backup.html) speichert geänderte Inhalte dedupliziert. Neue Stände erhalten zunächst den Tag `candidate`. Erst nach vollständigem Lauf, erneuter Mountprüfung und erfolgreicher Strukturprüfung erhalten sie den Tag `data`. Unvollständige Kandidaten zählen nicht zur Rotation und können bis zur manuellen Prüfung Platz belegen.

Die [Aufbewahrungsregeln](https://restic.readthedocs.io/en/stable/060_forget.html) gelten pro Quellpfadgruppe. Aus den letzten sieben belegten Tagen, vier belegten Wochen und zwölf belegten Monaten bleibt jeweils der neueste Stand. Ein Stand kann mehrere Regeln erfüllen. Bei mehreren Läufen pro Tag können frühere Zwischenstände desselben Tages bereits bei der nächsten Sicherung entfallen. Anschließend gibt Restic nicht mehr benötigte Datenblöcke frei. Für den Umbau des Archivs muss freier Platz vorhanden sein.

## Einzelne Version unabhängig von Artimes wiederherstellen

Auf einem separaten Testrechner mit Restic 0.20.0 das BACKUP-Dateisystem einbinden. Den Pfad unten anpassen. Währenddessen keine anderen Sicherungsjobs auf dem Repository ausführen. Restic fragt nach dem separat verwahrten Backup-Passwort. Das Wiederherstellungsziel muss genügend freien Platz haben und außerhalb des Repositorys liegen.

```bash
repo=/srv/backup/backup1/artimes-data
sudo restic -r "$repo" snapshots --tag data
```

Die gewünschte ID aus der Liste auswählen. Im Beispiel `SNAPSHOT_ID` ersetzen. Die [Wiederherstellung](https://restic.readthedocs.io/en/stable/050_restore.html) erfolgt in ein neues Verzeichnis, damit bestehende Dateien unverändert bleiben.

```bash
ziel=$(mktemp -d "$HOME/artimes-restore.XXXXXXXX") || exit 1
sudo restic -r "$repo" restore SNAPSHOT_ID --target "$ziel" --verify
sudo ls -la "$ziel/data"
```

Zeitstempel, Dateiinhalte und Berechtigungen prüfen. Erst danach gewünschte Dateien zurückkopieren. Für den Test mindestens eine zwischenzeitlich geänderte und eine gelöschte Datei in zwei Versionen vergleichen.

### Datenbank aus einem Stand mit SQL-Dump prüfen

Nach der Wiederherstellung stehen Export und Prüfdatei unter `$ziel/databases`. Der Name im JSON verweist auf den ursprünglichen lokalen Dump. Im Archiv verwendet Artimes einen festen Dateinamen.

```bash
dump="$ziel/databases/nextcloud.sql.zst"
sudo zstd -t -- "$dump"
sudo sha256sum "$dump"
sudo cat "$dump.json"
```

Die Prüfsumme muss dem Feld `sha256` entsprechen. Für einen synthetischen Teststand den [isolierten Laborimport](docker.md#praktische-abnahme-auf-ubuntu--vollständig-offen) mit einer passenden MariaDB-Version verwenden. Der Dump enthält die Datenbankauswahl. Nur in eine separate, leere Testinstanz importieren. Für eine vollständige Wiederherstellung zusätzlich die dazu passenden Nextcloud-Dateien und Konfiguration bereithalten.

## Teststand

Zwei Teststände mit DATA-Datei, Zstandard-komprimiertem SQL und JSON-Prüfdatei wurden mit Restic gesichert und separat wiederhergestellt. SHA-256 und die per SQLite importierten synthetischen Testwerte stimmten für beide Versionen. Der Import eines echten MariaDB-Dumps in einen isolierten MariaDB-Container ist noch offen.

Unter Windows mit dem prüfsummenverifizierten Restic 0.20.0, synthetischen Daten und zwölf datierten Versionen getestet. Nach der Rotation blieben acht überlappende Stände. Zwei Versionen einschließlich einer später gelöschten Datei wurden in getrennte Verzeichnisse wiederhergestellt und geprüft. Auch `check --read-data` war erfolgreich. Die Python-Tests simulieren Docker und die Speichergeräte. Auf Ubuntu stehen insbesondere Docker-Bind-Mounts, echte Btrfs-Pools, USB-Ausfall, Serverneustart und der Zeitplan im Dauerbetrieb noch zur Abnahme aus.
