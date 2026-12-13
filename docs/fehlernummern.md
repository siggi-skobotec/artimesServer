# Fehlernummern der Speicherverwaltung

Die Nummer bezeichnet die Fehlerart. Die Auftrags-ID im Protokoll bezeichnet den einzelnen Vorgang. Bestehende Nummern bleiben auch bei geänderten Meldungstexten vergeben. Für neue Fehler eine freie Nummer und einen Eintrag in dieser Liste ergänzen. Die Auslassungspunkte stehen für Angaben des jeweiligen Servers.

## Btrfs und unterbrochene Aufträge

### AS-1900

Ältere Versionen verglichen Profilnamen einschließlich Großschreibung. Dadurch konnte etwa `RAID0` trotz korrekt erwartetem `raid0` abgelehnt werden. Der tatsächliche Messwert wurde damals nicht gespeichert. Wenn Btrfs der letzte erfolgreiche Schritt war, den [angehaltenen Auftrag fortsetzen](phase2.md#wartungsmodus-und-ausfälle). Die Prüfung liest die Profile erneut. Es erfolgt keine zweite Formatierung.

### AS-1801 und AS-1802

AS-1801 betrifft Nutzdaten, AS-1802 die Metadaten. Für den Modus RAID0 erwartet ArtimesServer Daten auf RAID0 und Metadaten auf RAID1. Der zweite Wert schützt keine Nutzdaten vor Laufwerksausfall. Bei einer Abweichung die beiden gemeldeten Werte und die Gerätezuordnung prüfen. Weder ein fehlender Messwert noch ein Mischprofil genügt zur Freigabe. Die Software konvertiert keine Profile.

## Hinweise für Support und Wiki

Für einen Bericht genügen meist Fehlernummer, Version, Schritt, Modus und die erwarteten und erkannten Werte. Das lokale Protokoll lässt sich mit `sudo journalctl -u artimes-rctrl -n 50` lesen. Vor einer Veröffentlichung Kennungen, Seriennummern, Adressen und private Pfade entfernen. Keine Passwörter oder vollständigen Journale posten.

## Verzeichnis

| Nummer | Bedeutung |
|---|---|
| AS-1001 | Ungültiger Verbund. |
| AS-1002 | Unbekanntes Planfeld. |
| AS-1003 | Name ungültig. Erlaubt sind A–Z, a–z, 0–9, - und _. |
| AS-1004 | Mindestens einen Datenträger und einen Zweck auswählen. |
| AS-1005 | Doppelte Zuordnung im Verbund. |
| AS-1006 | Unbekannter Verwendungszweck. |
| AS-1007 | Ungültiger RAID-Modus. |
| AS-1008 | … benötigt mindestens … Datenträger. |
| AS-1009 | SINGLE benötigt genau einen Datenträger. |
| AS-1010 | Datenträger fehlt oder Kennung ist mehrdeutig. |
| AS-1011 | Systemdatenträger sind immer gesperrt. |
| AS-1012 | … gesperrt: … |
| AS-1013 | Ungültige Verbundliste. |
| AS-1014 | Verbundname mehrfach vergeben. |
| AS-1015 | Änderung bestehender Verbünde nicht unterstützt. |
| AS-1016 | Datenträger bereits zugeordnet. |
| AS-1017 | Nur ein DOCKER-Verbund ist zulässig. |
| AS-1018 | Unbekanntes Speicherjournal. |
| AS-1019 | Ungültige Verbundliste. |
| AS-1020 | Speicherjournal fehlt trotz früherer Vorgänge. |
| AS-1021 | Wartungsmodus aktiv. Vorgang prüfen. |
| AS-1022 | Wartungsmodus aktiv. |
| AS-1023 | Plan abgelaufen. Neu prüfen. |
| AS-1024 | Bestätigung passt nicht zum Plan. |
| AS-1025 | Identität oder Topologie geändert. Neu planen. |
| AS-1026 | Dienstprüfung fehlgeschlagen. Die zusätzliche Nummer bezeichnet die Ursache. |
| AS-1027 | Speicherauftrag konnte nicht gestartet werden. |
| AS-1028 | Kein unterbrochener Vorgang. |
| AS-1029 | Auftrag inzwischen geändert. Bitte den Status aktualisieren. |
| AS-1030 | Wartungssperre gehört zu einem anderen Auftrag. Journal prüfen. |
| AS-1031 | Verbund bereits übernommen. Bitte die Prüfung fortsetzen. |
| AS-1032 | Abbruch abschließen. Auftrag nicht fortsetzbar. |
| AS-1033 | Partitionierung unvollständig. Manuelle Prüfung erforderlich. |
| AS-1034 | Bestehender Verbund … nicht bereit. Mounts prüfen. |
| AS-1101 | Installation oder Speicherauftrag läuft bereits. |
| AS-1102 | Werkzeug konnte nicht gestartet werden oder Zeitlimit erreicht. |
| AS-1103 | Werkzeug meldet einen Fehler. Befehl, Rückgabecode und Details prüfen. |
| AS-1104 | Kein Blockgerät: … |
| AS-1105 | Unklare Geräteabhängigkeit: … |
| AS-1106 | Physischer Träger hat weitere Abhängigkeiten. |
| AS-1107 | Kein physischer Träger für …. |
| AS-1108 | Root-Mount nicht eindeutig. |
| AS-1109 | Leerer Btrfs-Gerätegraph. |
| AS-1110 | Btrfs-Mitglieder nicht eindeutig ermittelt. |
| AS-1111 | Systempfad nicht auflösbar: … |
| AS-1112 | Unbekannter Datenträger unter … |
| AS-1113 | Swapdatei nicht auflösbar. |
| AS-1114 | Keine Systemträger ermittelt. |
| AS-1115 | Speicherprüfung benötigt den Management-Daemon. |
| AS-1116 | Gerätewechsel während der Prüfung. |
| AS-1117 | Unvollständige Abhängigkeit bei …. |
| AS-1118 | Gerätepfad nicht eindeutig. |
| AS-1119 | Gerätewechsel: … (…) |
| AS-1120 | Partitionierung seit Planung verändert. |
| AS-1121 | Datenträger ist noch eingehängt. |
| AS-1122 | Gerätepfad gewechselt. |
| AS-1123 | Datenträger wurde neu angeschlossen. |
| AS-1124 | GPT nicht eindeutig. |
| AS-1125 | Unerwartete GPT-Partition. |
| AS-1126 | Partition nicht MiB-ausgerichtet. |
| AS-1127 | Partition nutzt nicht die gesamte Kapazität. |
| AS-1128 | Kernel hat die GPT nicht übernommen. |
| AS-1129 | Kernel und GPT widersprechen sich. |
| AS-1130 | Partition gewechselt. |
| AS-1131 | Partition geändert. |
| AS-1132 | Verlinkter Mountpfad: … |
| AS-1133 | Unsicherer Mountpfad: … |
| AS-1134 | Mountpoint belegt: … |
| AS-1135 | Unsichere /etc/fstab. |
| AS-1136 | Verbund bereits in /etc/fstab eingetragen. Bitte fortsetzen. |
| AS-1137 | Mountkonfiguration fehlt oder weicht ab. |
| AS-1138 | Beschädigter fstab-Block. |
| AS-1139 | Mountpoint bereits in /etc/fstab vergeben. |
| AS-1140 | fstab wurde gleichzeitig geändert. |
| AS-1141 | Mitglied fehlt oder ist mehrdeutig. |
| AS-1142 | Mitglied wird anderweitig verwendet. |
| AS-1143 | Unerwarteter Btrfs-Mount. |
| AS-1144 | Mitglied ist gesperrt. |
| AS-1145 | Geräteidentität weicht ab. |
| AS-1146 | Dateisystem oder UUID abweichend: … |
| AS-1147 | Mehrdeutige Btrfs-Mitglieder. |
| AS-1148 | Btrfs-UUID fehlt oder erscheint auf einem fremden Gerät. |
| AS-1149 | Btrfs-Mitglieder stimmen nicht überein. |
| AS-1150 | Btrfs-Mitglied fehlt. |
| AS-1151 | Fremdmount: … |
| AS-1152 | Mountschutz fehlt: … |
| AS-1153 | Falsches Top-Level-Dateisystem. |
| AS-1154 | Verlinktes Subvolume. |
| AS-1155 | Verlinkter Docker-Pfad. |
| AS-1156 | Falscher Mount: … |
| AS-1157 | Mount nicht verfügbar: … |
| AS-1158 | Docker-Verzeichnis fehlt: … |
| AS-1159 | Mount verschwunden. |
| AS-1160 | Werkzeug fehlt: … |
| AS-1161 | Neuer Mount seit Planung. |
| AS-1162 | Mount geändert. |
| AS-1163 | systemctl list-unit-files hat keine Systemdienste aufgelistet. |
| AS-1164 | Dienst im Übergang: … |
| AS-1165 | … bereits eingebunden. Bitte fortsetzen. |
| AS-1166 | Btrfs ist noch aktiv. Mounts am Server prüfen. |
| AS-1167 | Verlinktes Unit-Verzeichnis: … |
| AS-1168 | Verlinkte Dienstabhängigkeit: … |
| AS-1169 | Geänderte Dienstabhängigkeit bleibt erhalten. Bitte prüfen: … |
| AS-1170 | Unsicheres Unit-Verzeichnis: … |
| AS-1171 | Verlinkte Unit-Ergänzung: … |
| AS-1172 | Fremde Unit-Ergänzung: … |
| AS-1173 | Verlinkte Mount-Abhängigkeit. |
| AS-1174 | Mount-Abhängigkeit geändert: … |
| AS-1175 | Dienst nicht gestoppt: … |
| AS-1301 | Zu viele Versuche. Eine Minute warten. |
| AS-1302 | Admin-Passwort fehlt. |
| AS-1303 | Admin-Passwort falsch. |
| AS-1304 | Zugriff verweigert. |
| AS-1305 | Ungültige Anfrage. |
| AS-1306 | Speicherjournal nicht lesbar. Keine Speicherfreigabe. |
| AS-1307 | Datenverlust nicht bestätigt. |
| AS-1308 | Auftragsstand fehlt. Bitte Status aktualisieren. |
| AS-1309 | Abbruch des angezeigten Auftrags bestätigen. |
| AS-1310 | Speicherplan zu groß. |
| AS-1311 | Speicherjournal fehlt bei vorhandenen Artimes-Mounts. |
| AS-1312 | Unbekannte oder nicht erlaubte Operation. |
| AS-1313 | Speicherdienst konnte die Anfrage nicht verarbeiten. Dienstprotokoll prüfen. |
| AS-1401 | Plan erneut prüfen. |
| AS-1402 | Bestätigung fehlt. |
| AS-1403 | Ungültige Anzahl Verbünde. |
| AS-1501 | Bestätigung im interaktiven Terminal erforderlich. |
| AS-1502 | Abgebrochen. Keine Datenträger geändert. |
| AS-1503 | Ungültiger Aufruf von artimesctl storage. |
| AS-1504 | Kein angehaltener Speicherauftrag. |
| AS-1505 | Auftrag bleibt angehalten. |
| AS-1801 | Btrfs-Datenprofil fehlt, ist gemischt oder weicht vom Auftrag ab. |
| AS-1802 | Btrfs-Metadatenprofil fehlt, ist gemischt oder weicht vom Auftrag ab. |
| AS-1900 | Frühere Profilprüfung fehlgeschlagen. Der erkannte Wert fehlt im Altprotokoll. |
| AS-1901 | Unerwarteter Fehler beim Speichervorgang. Serverprotokoll prüfen. |
| AS-1902 | Antwort auf eine Aktion fehlt. Vor weiteren Aktionen den Auftragsstatus prüfen. |
| AS-1903 | Speicherstatus nicht verfügbar. Verbindung zum Verwaltungsdienst prüfen. |
| AS-1904 | Geräteübersicht unvollständig. Systemprotokoll prüfen. |
