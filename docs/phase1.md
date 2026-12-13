# Phase 1 · Implementierungs- und Abnahmebericht

**Stand 13.12.2026.** Der Prototyp liegt als Quellstand vor. Die lokalen Tests sind bestanden. Die praktische Abnahme auf Ubuntu Server 26.04.x steht aus. Keine Freigabe für Kundenbetrieb oder Änderungen am LincStation N1.

## Bestand und Änderungen

Ausgangsbestand waren 15 Dateien im Arbeitsbereich. In artimesServer befanden sich ausschließlich Regeln, Spezifikationen und Git-Ausschlüsse. Kein lokaler Git-Arbeitsbaum, keine Anwendung und keine Zielinstallation. Das Archiv artimesRCtrl blieb unverändert. Kein Remote wurde angelegt und keine Datei veröffentlicht.

| Bereich | Geänderte oder neue Dateien |
|---|---|
| Regeln und Dokumentation | AGENTS.md im Arbeitsbereich und im Projekt, README.md, ROADMAP.md, FEASIBILITY.md, docs/anforderungen.md, docs/betrieb.md, docs/netz.md und dieser Bericht |
| Installation | install.sh, src/requirements.txt, .gitattributes, .gitignore, systemd/artimes-rctrl.service, systemd/artimes-web.service |
| Lokaler Dienst | src/daemon.py, src/inventory.py, src/artimesctl, src/cli.py |
| Anmeldung und Browser | src/auth.py, src/web.py, src/dashboard.tpl, src/style.css |
| Tests | tests/test_deploy.py, tests/test_installer.py, tests/test_phase1.py, tests/lab.sh |

## Architektur und praktische Grenzen

- Der [Installer](../install.sh) trennt Vorprüfung und Einrichtung. Der reguläre Start beider Dienste benötigt kein Internet. Ein bereits eingerichtetes Release wird bei gleicher Quelle wiederverwendet. Geänderte Installationsdateien sperren die Aktualisierung. Git-Abruf und Aktivierung sind getrennte, bewusste Aktionen. Ein Git-Stand ohne Repository wird als lokal gekennzeichnet.
- Ein Python-Daemon ohne TCP-Listener, eine gemeinsame venv und ein unprivilegierter Webdienst. [Bottle 0.13.5](https://pypi.org/project/bottle/0.13.5/) übernimmt Routing und maskierte Templates. [Waitress 3.0.2](https://pypi.org/project/waitress/3.0.2/) stellt den WSGI-Server bereit. Beide Wheels sind in requirements.txt per SHA-256 festgelegt. Keine weiteren direkten Python-Laufzeitpakete. Standardbibliothek für scrypt, JSON, Socket, Prozesse und Tests. Zwei Konten benötigen derzeit keine SQL-Datenbank. Keine Jobs oder Scheduler.
- Seit 13.12.2026 direkter HTTPS-Zugang über Caddy. ADMIN und USER werden serverseitig getrennt. Sitzungen im Arbeitsspeicher laufen nach 30 Minuten ab. Neustart meldet ab. Ab acht Fehlversuchen pro Minute wird die Anmeldung vorübergehend global begrenzt. Die [optionale Domainprüfung](netz.md) ist konfiguriert, Joker.com bleibt geplant.
- Der Daemon liest echte Daten aus Linux, lsblk und smartctl. Keine Testdaten im Betriebsweg. Inventar wird höchstens 30 Sekunden zwischengespeichert. Aktuelle Gerätekennungen sind Beobachtungen, keine Freigabe zum Schreiben. Überwachung läuft bei Abfragen, kein periodischer Hintergrundscan.
- Systemzuordnung über Mounts, Swap und Gerätebaum einschließlich virtueller Ebenen. Unbekannte, inaktive oder unvollständige Verbünde, ZFS, Multipath, Swapdateien, Controller hinter USB-Brücken und Btrfs-Sonderfälle erfordern weitere Qualifizierung. Keine vollständige physische Zuordnung garantieren. Die Anzeige SYSTEM kennzeichnet erkannte Träger. Der Prototyp bietet grundsätzlich keine Datenträgeränderungen.
- SMART-Status beruht auf auslesbaren Meldungen, Fehlerbits, NVMe- und eMMC-Werten. Keine Prognose oder pauschale Temperaturgrenze. Einzelne Abfragen können Laufwerke aufwecken. Viele langsame Geräte können das Socket-Zeitlimit überschreiten. Bei fehlenden Messwerten keine fiktiven Gesundheitsdaten. Registrierungsdatum und Anzeigename sind ohne spätere Geräteverwaltung nicht belegt.
- Lesende Anwenderübersicht konzentriert sich auf Erreichbarkeit, Systembelegung, Version und Warnungen. Anwendung, Sicherung und Wartungszustand werden erst mit den zugehörigen Funktionen ergänzt. Keine vorgetäuschten Statuswerte.

## Durchgeführte Prüfungen

Windows-Arbeitsbereich mit Python 3.12.14 der vorhandenen Codex-Laufzeit und GNU Bash 5.3.15 aus Git. Kein eingerichtetes WSL, keine ausdrücklich ausgewiesene Ubuntu-Test-VM verfügbar. Testabhängigkeiten ausschließlich unter dem ignorierten Projektpfad .venv-test. Bottle 0.13.4 wurde zunächst heruntergeladen und vor den Tests durch 0.13.5 ersetzt. Die beiden verwendeten Python-Wheels wurden ohne Index mit Hashprüfung in das Testverzeichnis installiert. Zusätzlich statische Bash-Parserprüfung mit tree-sitter und tree-sitter-bash. Diese Werkzeuge sind keine Laufzeitabhängigkeiten.

| Testgruppe | Ergebnis | Aussage |
|---|---|---|
| tests/test_deploy.py | 8 bestanden | Temporäre Verzeichnisse für Vorschau, Ersetzen, Wiederholen, Löschen, Reparieren und Abbruch bei Konflikten. Dienstverwaltung simuliert, Unix-Dateirechte unter Windows ausgenommen. |
| tests/test_installer.py | 10 bestanden | Bash-Syntax der drei Shell-Dateien. Abgetrennter Vorprüfungsteil mit simuliertem Serverprofil, Rootstatus, Paketstand, freiem und belegtem Port, unzulässigen Parametern. Simulierte Git-Stände für Upgrade, Downgrade und unklare Reihenfolge. Abschlussmeldung mit und ohne LAN-Adresse sowie Abbruchmeldung und Fehlercode bei gescheiterter Kontoeinrichtung. Keine Systemänderungen. |
| Inventory | 8 bestanden | Synthetische LVM-, md-, Swap-, Btrfs- und SMART-Fälle, Systemmarkierung, fehlende Werte und fehlende Linux-Messquellen. |
| Local | 9 bestanden, 1 übersprungen | Nachrichtenprüfung, simulierte UID, Cache, CLI-JSON, verweigerte Passwortänderung, wiederholte Konto-Initialisierung, Passwortgrenzen, Wiederholung nach Tippfehlern, Abbruch ohne teilweise gespeicherte Konten und Handler mit Speicherstreams. Echte Peer-UID über Linux-Socket ausstehend. |
| NetworkAddresses | 3 bestanden | Fehlende oder ungültige lokale Adressen, gültige IPv4- und IPv6-Adressen im selben Datensatz, Betrieb ohne LAN-Adresse und Fehler bei der Netzwerkabfrage. |
| Browser | 16 bestanden | LAN-Links für IPv4 und IPv6. Direkte WSGI-Aufrufe ohne Netzwerk. ADMIN-/USER-Anmeldung, maskierte Gerätedaten, grafische Elemente, Rollen, Host, Origin einschließlich `null`, CSRF, falsches Passwort, Drosselung, Abmeldung, Ablauf, Widerruf nach Kontowechsel, Daemon-Ausfall. |
| **Summe** | **54 bestanden, 1 übersprungen, 0 fehlgeschlagen** | Kein Nachweis einer vollständigen Ubuntu-Installation. |

Unverändertes install.sh --check lehnte die Windows-Umgebung erwartungsgemäß vor der Installation ab. Keine produktiven Zugangsdaten verwendet. Kein Dienst wurde auf dem Entwicklungsrechner eingerichtet. Die automatisierten WSGI-Tests prüfen HTML-Antworten. Die visuelle Abnahme auf dem Zielgerät steht aus.

### Browserprüfung der Webanmeldung

Ein zusätzlicher Test mit Chrome im Hintergrund nutzte ein temporäres Profil, einen lokalen HTTPS-Testserver und synthetische Konten und Inventardaten. Vor der Korrektur sendete Chrome das Formular mit `Origin: null`. Beide Rollen erhielten HTTP 403. Mit `Referrer-Policy: same-origin` sendete Chrome die erwartete HTTPS-Herkunft. Für beide Rollen folgte auf HTTP 303 eine Übersicht mit HTTP 200. Der Test verwendete weder Caddy noch die Ubuntu-Dienste.

Im selben Testaufbau hat Chrome einen simulierten 4-GB-USB-Stick ohne SMART über die Schaltflächen ausgeblendet und wieder eingeblendet. Die Anzahl sichtbarer Laufwerke wechselte von vier auf drei und zurück auf vier. Die WSGI-Tests prüfen zusätzlich einen geänderten Gerätepfad nach Neustart der Anwendung, die Rollenprüfung und die Warnung bei einem ausgeblendeten Verbundmitglied.

In Chrome wurde die Darstellung mit synthetischen Partitionen und einem USB-Stick geprüft. Automatisierte Tests prüfen USB hinter SCSI, die Unterscheidung von MMC und SD, die Reihenfolge der Systemträger sowie die Belegung einschließlich reservierter Kapazität. Die Zuordnung auf realer Hardware steht aus.

## Nachtrag zum HTTPS-Zugang · 13.12.2026

src/https_config.py und systemd/artimes-caddy.conf ergänzen den Installationsumfang. Mit Caddy 2.6.2 unter Windows wurden die generierten Konfigurationen für lokale Namen, IPv4 und IPv6 sowie eine Beispieldomain auf zwei Ports über caddy adapt geprüft. Die Python-Tests prüfen unter anderem HTTPS-Weiterleitung zur Anmeldung, Hostprüfung, sichere Cookies und getrennte Aussteller. Keine echte Zertifikatsausstellung, kein öffentlicher Netzwerkzugriff und kein Start der Ubuntu-Dienste getestet. In der VM zusätzlich prüfen, dass ohne Domain nur der Managementport lauscht, die lokale Anmeldung während der Domainprüfung erhalten bleibt und die Firewall beide IP-Familien wie vorgesehen schützt.

## Nachtrag zum Updateverfahren · 13.12.2026

`src/deploy.py` vergleicht die verwalteten Dateien mit den Prüfsummen des aktiven Releases. Auf einer isolierten Ubuntu-VM zusätzlich den Wechsel vom älteren Webdienst zu Caddy prüfen. Vorher Konten und Port lokal vergleichen und die Firewall prüfen. Bei einer geänderten Unit muss die Vorprüfung den Pfad melden und abbrechen. Nach Wiederherstellung der Originaldatei das Update erneut ausführen. Beim nächsten unveränderten Durchlauf dürfen keine weiteren Ersetzungen oder Löschungen anstehen.

## Abnahme auf der noch bereitzustellenden VM

| Kriterium | Nachweis jetzt | Offen auf Ubuntu |
|---|---|---|
| Nicht verändernde Vorprüfung | Bash-Tests mit simulierten Beobachtungen | Vorher-nachher-Vergleich realer Systemzustände, Server-Minimalprofil und Paketverfügbarkeit |
| Lokale Installation, venv und Dienststart | Quelltext und Syntax geprüft | Realer apt-/venv-Lauf, Rechte, Dateibesitz, Units und Startverhalten |
| Lokale Kommunikation und artimesctl | JSON und Handler getrennt geprüft | Linux-Socket, Peer-UID, Dateirechte und CLI gegen Dienst |
| Abgesicherter Webzugang | Rollen und Sessions über WSGI geprüft | Caddy, Unix-Socket, Zertifikatskette, echte Anmeldung und Passwortreset |
| Inventar und Speicherbelegung | Parser, Status und HTML mit Testdaten geprüft | Hardware, SMART, Systemträger, Kapazitätsvergleich und grafische Darstellung am Gerät |
| Keine destruktiven Aufträge | Nur kanonische Statusanfrage angenommen | Negativtest am aktiven Unix-Socket |
| Wiederinstallation und Offline-Betrieb | Kontenerhalt isoliert geprüft | Konfigurationsvergleich, Offline-Zweitlauf, Neustart und Ausfall der Produktivplatten |

### Empfohlener nächster Schritt innerhalb Phase 1

Eine frische, ausdrücklich freigegebene Ubuntu-Server-26.04.x-VM mit separater Systemplatte und kleinen virtuellen Zusatzplatten verwenden. Snapshot vor der Einrichtung erstellen. Keine Kundenmedien durchreichen.

1. Vertrauenswürdige lokale Quelle bereitstellen. [Vorprüfung und Installation](betrieb.md) durchführen. Systemzustand, Dienstkonten, installierte Pakete und Ports vor und nach der Vorprüfung vergleichen.
2. Im Projektordner mit der installierten Laufzeit die Tests ausführen. Der Linux-Test darf dort nicht übersprungen werden.

```bash
/opt/artimes/current/.venv/bin/python -B -m unittest discover -s tests -v
sudo bash tests/lab.sh baseline
```

3. Vergleichsprüfsumme nur lokal aufbewahren. ADMIN und USER im Browser über HTTPS prüfen, Status gegen lsblk, findmnt und verfügbare SMART-Ausgaben vergleichen. Browser, Fehlermeldungen, ausgeloggte und unberechtigte Direktaufrufe prüfen.
4. Bei unveränderter Quelle ohne Internet die Installation wiederholen. Danach und nach einem kontrollierten VM-Neustart jeweils sudo bash tests/lab.sh verify ausführen. Die Prüfung kontrolliert aktive und aktivierte Units, Prozessidentitäten, Caddy-Listener, Socket, CLI, Login-Schranke und unveränderte Konten-/Portdateien.
5. Webausfall und Daemon-Ausfall in der VM getrennt prüfen. Neustart ohne Zusatzplatten, Passwortreset mit alter Sitzung, Ausfall der Paketquelle und manuelle Wiederherstellung testen. Keine Pooländerungen vornehmen.

## Entscheidungen vor späteren Phasen

Server-Minimalprofil gegen reale Paketauswahl prüfen. Die strikte Prüfung der Metapakete kann angepasste Serverinstallationen ablehnen. Freigabe der nächsten Phase erst nach praktischer Abnahme. Für spätere Arbeiten bleiben die unabhängige Autorisierung kritischer Vorgänge, DDNS-Rechte je Kunde, Zertifikatsvalidierung, Geräteidentität, DUP-Tests und Reserven, Warnschwellen, Backupziele und signierte Releases offen. Vorerst Caddy, JSON-Konten und direkte Systemwerkzeuge beibehalten. Zusätzliche Infrastruktur erst bei nachgewiesenem Bedarf vorsehen.
