# Fehlernummern der Speicherverwaltung und Serverpakete und Serverpakete und Serverpakete und Serverpakete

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
| AS-1314 | Aktion im Systemmenü ausdrücklich bestätigen. |
| AS-1315 | Systemverwaltung nicht erreichbar. Artimes-Dienst prüfen. |
| AS-2401 | Jeden Anschluss genau einmal innerhalb seiner Laufwerksgruppe zuordnen. |
| AS-2402 | N1-Modell oder freier Intel-SMBus nicht erkannt. |
| AS-2403 | Unsicherer Pfad für die LED-Konfiguration. |
| AS-2404 | Systemaktion gesperrt. Wartungszustand und Aktion prüfen. |
| AS-2405 | Systemauftrag läuft bereits. Status aktualisieren. |
| AS-2406 | Systemauftrag konnte nicht starten. systemd-Protokoll prüfen. |
| AS-2407 | USB-Laufwerk fehlt oder ist nicht eindeutig. Status aktualisieren und Zuordnung prüfen. |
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

## Docker und Serverpakete

| Nummer | Bedeutung |
|---|---|
| AS-2001 | … konnte nicht gestartet werden. |
| AS-2002 | Ursache nicht eindeutig. Containerzustand und letzten Schritt im Protokoll prüfen. |
| AS-2003 | Bitte genau einen Speicherpool mit DOCKER einrichten. |
| AS-2004 | Ungültiger Docker-Mountpoint. |
| AS-2005 | Docker-Pool geändert. Automatische Migration gesperrt. |
| AS-2006 | Docker-Mount fehlt. |
| AS-2007 | Verlinkter Docker-Speicherpfad. |
| AS-2008 | Docker-Pool ist schreibgeschützt. |
| AS-2009 | Zu wenig freier Speicher im Docker-Pool. |
| AS-2010 | Docker bleibt während der Speicherwartung gesperrt. |
| AS-2011 | Docker-Startkonfiguration weicht ab. |
| AS-2012 | Docker nicht eingerichtet. |
| AS-2013 | Unsichere Docker-Dienstkonfiguration. |
| AS-2014 | Fremde Docker-Dienstkonfiguration. |
| AS-2015 | Unerwarteter Docker-Speicherpfad oder Treiber. |
| AS-2016 | containerd verwendet einen anderen Pfad. |
| AS-2017 | Unbekannte Paketdefinition. |
| AS-2018 | Verlinkter Paketpfad. |
| AS-2019 | Paketpfad muss privat sein. |
| AS-2020 | Architektur nicht unterstützt. |
| AS-2021 | Image nicht freigegeben. |
| AS-2022 | Architektur von … ungeeignet. |
| AS-2023 | Kein eindeutiger Digest für …. |
| AS-2024 | Docker-Pool gewechselt. |
| AS-2025 | Zu wenig Arbeitsspeicher. |
| AS-2026 | Fremdes Anwendungsverzeichnis. |
| AS-2027 | Paketbesitz unklar. Keine Änderungen. |
| AS-2028 | Ungültiger Zeitplan oder Kompressionswert. |
| AS-2029 | Vorgang unterbrochen. Zustand prüfen. |
| AS-2030 | Paketstatus nicht lesbar. |
| AS-2031 | Nur der lokale Zeitgeber darf diese Aktion starten. |
| AS-2032 | Unbekannte Paketaktion. |
| AS-2033 | Unbekanntes Serverpaket. |
| AS-2034 | Löschbestätigung fehlt. |
| AS-2035 | Wartung oder Paketauftrag läuft. |
| AS-2036 | Domain ungültig. |
| AS-2037 | Paketvorgang fehlgeschlagen. |
| AS-2038 | Paketdienst nicht erreichbar. Status erneut prüfen. |
| AS-2039 | DNS-Namen wie cloud.home.arpa verwenden. |
| AS-2040 | HTTPS-Vorprüfung fehlgeschlagen. Bei einem Programmstartfehler oder Zeitlimit die Meldung in `journalctl -u artimes-rctrl` prüfen. Bei einem Exitcode auch den temporären systemd-Prüfdienst und die Leserechte der Caddy-Gruppe prüfen. Caddy 2.6.2 erwartet `basicauth`. Artimes aktualisieren und die Einrichtung fortsetzen. |
| AS-2041 | Nextcloud verwendet nicht MariaDB. |
| AS-2042 | Redis-Sperren fehlen. |
| AS-2043 | Container fehlen oder sind nicht gesund. |
| AS-2044 | Nextcloud ist nicht bereit. |
| AS-2045 | HaRP-Registrierung fehlt. |
| AS-2046 | Secret fehlt oder ist verlinkt. |
| AS-2047 | Zugangsdaten fehlen. Sicherung erforderlich. |
| AS-2048 | Ungültiges Secret. |
| AS-2049 | Secret-Konfiguration weicht ab. |
| AS-2050 | Verlinktes Sicherungsverzeichnis. |
| AS-2051 | Verlinkte Sicherungsmetadaten. |
| AS-2052 | Ungültiger Sicherungsname. |
| AS-2053 | Datenbankexport oder Kompression fehlgeschlagen. |
| AS-2054 | Datenbankname ungültig. |
| AS-2055 | Nichttransaktionale Tabellen. Sicherung angehalten. |
| AS-2056 | Fremde Datei am Sicherungslink. |
| AS-2057 | Subvolume fehlt oder ist verlinkt. |
| AS-2058 | Subvolume-UUID fehlt. |
| AS-2059 | Verschachteltes Subvolume im Paket. Wiederherstellung nicht eindeutig. |
| AS-2060 | Ungültiger Snapshot-Pfad. |
| AS-2061 | Wiederherstellungspunkt verändert. |
| AS-2062 | ExApps oder weitere Container vorhanden. |
| AS-2063 | Paket läuft noch. |
| AS-2064 | Paket-Subvolume geändert. |
| AS-2065 | Snapshot-Ziel belegt. |
| AS-2066 | Wiederherstellung bereits begonnen. |
| AS-2067 | Wiederherstellung unvollständig. |
| AS-2068 | Wiederherstellung vor weiteren Aktionen prüfen. |
| AS-2069 | Bereits installiert. |
| AS-2070 | Paket ist nicht betriebsbereit. |
| AS-2071 | Paket nicht installiert. |
| AS-2072 | Kein sicherer Rücksetzpunkt. Manuelle Prüfung erforderlich. |
| AS-2073 | Datenbankmigration ausstehend. |
| AS-2074 | Wiederherstellungsdaten erfordern manuelle Prüfung. |
| AS-2075 | Fremde Paketdateien. Löschen gesperrt. |
| AS-2076 | Image-Version nicht eindeutig. |
| AS-2077 | Versionssprung gesperrt. |
| AS-2078 | MariaDB-Reihenwechsel gesperrt. |
| AS-2079 | Vorhandener Anwendungsstand fehlt. |
| AS-2080 | Fremdes Compose-Projekt gleichen Namens. |
| AS-2081 | Docker-Netzwerk bereits belegt. |
| AS-2082 | Bestehende Datenbank oder Nextcloud-Konfiguration fehlt. |
| AS-2083 | Löschung unterbrochen. Verbliebene Daten am Server prüfen. |
| AS-2084 | Weniger als 3 GiB RAM verfügbar. |
| AS-2085 | Separaten DNS-Namen für Nextcloud verwenden. |
| AS-2086 | Paket inzwischen geändert. Löschung gesperrt. |
| AS-2087 | Kein unterbrochener Auftrag zur Wiederherstellung. |
| AS-2088 | Caddy-Übernahme nach erfolgreicher Vorprüfung fehlgeschlagen. Privaten Admin-Socket unter `/run/artimes-https/admin.sock` prüfen. Lokale Portbelegung mit `sudo ss -ltnp 'sport = :443'` und Dienstprotokoll mit `sudo journalctl -u caddy -n 40` prüfen. |
| AS-2089 | Auch die Verwaltung ohne Nextcloud konnte nicht wieder gestartet werden. Auf dem Server `sudo systemctl status caddy` und das Dienstprotokoll prüfen. |
| AS-2090 | Kein Speicherplatz verfügbar. Freien Platz und Inodes im Docker-Pool prüfen. |
| AS-2091 | Docker meldet einen Adresskonflikt. Interne Container-IP und lokale Ports 19081 bis 19083 prüfen. |
| AS-2092 | Docker-Dienst nicht erreichbar. Pool und systemctl status docker prüfen. |
| AS-2093 | Container gestoppt oder nicht bereit. Unter „Container und Ressourcen“ den Zustand prüfen. |
| AS-2094 | Zugriff verweigert. Berechtigungen und Zugang zum betroffenen Dienst prüfen. |
| AS-2095 | Verbindung abgewiesen. Prüfen, ob der benötigte Dienst bereits läuft. |
| AS-2096 | Name konnte nicht aufgelöst werden. DNS und Docker-Netzwerk prüfen. |
| AS-2097 | Kein passendes Image gefunden. Version und Prozessorarchitektur prüfen. |
| AS-2098 | Unbekannte Option. Installierte Docker-, Compose- und Anwendungsversion prüfen. |
| AS-2099 | Nextcloud meldet eine unvollständige Einrichtung. Status des Assistenten prüfen. |
| AS-2100 | … · Zeitlimit von … Sekunden erreicht. |
| AS-2101 | … fehlgeschlagen (Code …). |
| AS-2102 | Nextcloud-Start vor Ende des Assistenten abgebrochen. Die alte Startoption ruft `occ maintenance:update:htaccess` zu früh auf. Artimes aktualisieren und unter Docker die Einrichtung mit „Wiederherstellung prüfen“ fortsetzen. Daten behalten. |
| AS-2103 | Das Nextcloud-Netz oder die Compose-Datei entspricht keinem bekannten Stand. Mit `sudo docker network inspect artimes-nextcloud` Projekt, Besitzkennung, Bridge, Gateway und IPAM prüfen. Keine manuelle Löschung bei ungeklärtem Besitz. |
| AS-2104 | Ein Dienst fehlt im Frontnetz oder hat die falsche IP. Nextcloud benötigt 172.30.221.2, Office 172.30.221.3. HaRP und Cron müssen im dynamischen Bereich 172.30.221.128/25 liegen. Endpunkte prüfen und Nextcloud über ArtimesServer erneut starten. |
| AS-2105 | Nicht verwalteter oder doppelter Container. Mit `sudo docker ps -a` auch gestoppte Container prüfen. Den Konflikt administrativ klären. ArtimesServer übernimmt oder löscht keine fremden Container. |
| AS-2106 | Die Größe des InnoDB-Redo-Logs konnte nicht bestätigt werden. Freien Platz und MariaDB-Protokoll prüfen. Keine InnoDB-Dateien manuell löschen. |

## DATA-Sicherung

| Nummer | Bedeutung |
|---|---|
| AS-2201 | Ungültiges Sicherungsintervall oder ungültige Startzeit. |
| AS-2202 | Kein DATA-Pool eingerichtet. |
| AS-2203 | Genau ein separates BACKUP-Ziel auswählen und einbinden. |
| AS-2204 | Das Sicherungsziel teilt Datenträger mit einem anderen Pool. |
| AS-2205 | DATA- oder BACKUP-Einhängung fehlt oder wurde ersetzt. |
| AS-2206 | Zusätzliche Einhängung unter DATA oder BACKUP. Sicherung angehalten. |
| AS-2207 | Restic-Repository fehlt oder ist unvollständig. Keine automatische Neuanlage. |
| AS-2208 | Restic-Image nicht eindeutig verifiziert. |
| AS-2209 | Sicherung unvollständig. Dateien nicht lesbar. Keine Rotation. |
| AS-2210 | Restic-Container startet nicht. Image, Mounts und laufende Aufträge prüfen. |
| AS-2211 | Restic fehlgeschlagen (Code …). Ziel, Platz und Schlüssel prüfen. |
| AS-2212 | Repository oder Schlüssel bereits vorhanden. Bestand vor Einrichtung prüfen. |
| AS-2213 | Lokaler Sicherungsschlüssel fehlt oder ist nicht geschützt. |
| AS-2214 | Sicherungsziel oder Repository wurde ausgetauscht. |
| AS-2215 | Neuer Sicherungsstand nicht bestätigt. Keine Rotation. |
| AS-2216 | Eigenes Backup-Passwort mit 16–128 Zeichen wählen und identisch wiederholen. |
| AS-2217 | DATA-Sicherung zuerst einrichten. |
| AS-2218 | Sicherungsauftrag fehlgeschlagen. Ziel und Speicherplatz prüfen. |
| AS-2219 | Datenbankverzeichnis ohne Paketzuordnung gefunden. Speicherjournal prüfen. |
| AS-2220 | Datenbankpaket nicht einsatzbereit. Einrichtung oder Wiederherstellung abschließen. |
| AS-2221 | MariaDB gestoppt oder nicht bereit. Paket starten und Sicherung erneut ausführen. |
| AS-2222 | SQL-Dump gehört nicht zur erwarteten Datenbank. |
| AS-2223 | SQL-Dump oder Prüfdatei fehlt oder wurde ersetzt. |
| AS-2224 | Prüfsumme, Größe oder Metadaten des SQL-Dumps stimmen nicht überein. |
| AS-2225 | SQL-Dump im neuen Restic-Stand nicht bestätigt. Keine Rotation. |

## DDNS und HTTPS

| Nummer | Bedeutung |
|---|---|
| AS-2301 | Öffentliche Nextcloud-Domain fehlt oder wurde geändert. |
| AS-2302 | A und/oder AAAA sowie gültiges Prüfintervall wählen. |
| AS-2303 | Gesonderte Joker-DynDNS-Zugangsdaten eingeben. |
| AS-2304 | Unbekannte DDNS-Aktion. |
| AS-2305 | DDNS-Dienst nicht verfügbar. systemctl status artimes-ddns prüfen. |
| AS-2306 | Öffentliche DNS-Abfrage fehlgeschlagen. CNAME und DNS prüfen. |
| AS-2307 | Keine geeignete öffentliche Adresse ermittelt. Keine Änderung. |
| AS-2308 | Mehrere Zieladressen vorhanden. Einträge bei Joker prüfen. |
| AS-2309 | Joker lehnt die DynDNS-Zugangsdaten ab. |
| AS-2310 | DynA oder DynAAAA für diesen Namen bei Joker einrichten. |
| AS-2311 | DDNS-Änderung nicht bestätigt. Anbieter und Verbindung prüfen. |
| AS-2312 | DDNS-Einstellungen nicht verfügbar. Verwaltungsdienst prüfen. |
| AS-2313 | Manuelle Domainprüfung zu früh wiederholt. Nach 15 Sekunden erneut versuchen. |
