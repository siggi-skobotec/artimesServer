# Netzwerk und Erreichbarkeit · Entwicklungsbericht

## Fehlerbild und Ursache

Der gemeldete Befund war ein erfolgreicher TLS-Handshake auf Loopback und ein SSL_ERROR_INTERNAL_ERROR_ALERT auf der LAN-IP. In der generierten Caddyfile fehlten die LAN-Adressen. Der Quellstand vor dieser Änderung las die Adressen ausschließlich beim Start von Caddy und beim Start des Webdienstes. Bei nachträglicher Zuweisung fehlte dadurch sowohl die lokale Zertifikatsidentität als auch der Eintrag in der Hostliste des Webdienstes. Dieser Mechanismus ist im Code und mit simuliertem spätem DHCP belegt.

Beide Dienste hatten bereits Wants und After für network-online.target. Welcher Zeitpunkt der Adresszuweisung, welcher Netzwerkdienst oder welche Ausgabe von ip beim konkreten Neustart vorlag, ist ohne Bootjournal offen. Das Ziel ist kein dauerhaftes Signal für jede nutzbare Adresse.

## Automatischer Abgleich

Der bestehende Dienst artimes-rctrl startet den Netzwerkmonitor unabhängig von Anmeldung, Ressourcenmessung und Docker. Der Webserver bekommt keine Administrationsrechte. Der neue Code benötigt keine zusätzlichen Python-Pakete.

- `https_config.py` erzeugt die Konfiguration für Installation, Dienststart und laufenden Abgleich. Bei fehlender Verbindung bleiben die Loopback-Adressen und der lokale Hostname verfügbar.
- `network.py` prüft alle 15 Sekunden den Dienst, PID, Admin-Socket, die aktuelle Konfiguration und die Schnittstellen. Die Werte in INTERVALS steuern den Takt. Zwei übereinstimmende Erfassungen entprellen Änderungen. Nachträgliche Adressen werden normalerweise innerhalb von 15 bis 30 Sekunden übernommen. Die Zertifikatsausstellung kann zusätzlich dauern. Bei einem Abfragefehler bleibt die letzte Konfiguration erhalten.
- Die Auswahl folgt physischen Geräten und ihren unteren Schnittstellen bei VLANs, Bonds und Bridges. Weitere zugelassene Schnittstellennamen, etwa für ein Verwaltungs-VPN, kann root in `/etc/artimes/management-interfaces` hinterlegen, durch Leerzeichen oder Zeilenumbrüche getrennt. Docker-Standardbrücken, veth, temporäre IPv6-Adressen, Link-Local und noch nicht verwendbare Adressen werden ausgeschlossen. Neue Zertifikatsidentitäten ändern keine Router- oder Firewallregeln.
- `proxy_config.py` serialisiert Änderungen mit der Veröffentlichung von Nextcloud. Der Adapter läuft als caddy. Vor der Übernahme wird die JSON-Konfiguration mit der aktiven [Caddy-API](https://caddyserver.com/docs/api) verglichen. GET /config/ und POST /load verwenden nur den Unix-Socket. Ein abgelehnter Ladevorgang lässt die bisherige Konfiguration aktiv. Der Dienst liest die tatsächlich übernommene Konfiguration zurück. Bei Ausfall zuvor funktionierender gemeinsamer Zugänge kann er die geprüfte frühere Adressliste mit der aktuell freigegebenen Route wiederherstellen.
- Der Webdienst liest die atomar ersetzte Hostliste aus `/run/artimes-publish/hosts.json`. Die HTTPS- und Origin-Prüfung bleibt bestehen. Eine fehlende Monitoring-Antwort verhindert die Anmeldung nicht.
- Das Drop-in `artimes-caddy.conf` legt Benutzer und Gruppe caddy, das private Laufzeitverzeichnis mit Modus 0700 und UMask 0077 fest. Der Daemon prüft Verzeichnis, Socket und Peer-UID. Es gibt keinen TCP-Fallback für die Admin-API. Das Protokoll berücksichtigt den [leeren Host-Header bei Unix-Sockets in Caddy 2.6.2](https://github.com/caddyserver/caddy/blob/v2.6.2/cmd/commandfuncs.go#L562-L576). Die installierte Version wird ausgelesen. Ein praktischer Versionsnachweis steht aus.
- Bei Fehlern hat systemd mit Restart=on-failure Vorrang. Nach drei bestätigten Ausfällen mit fehlendem Admin-Zugang und fehlgeschlagenem Dienst oder lokalem TLS/TCP sind höchstens zwei Wiederherstellungsversuche pro Daemonlauf mit mindestens fünf Minuten Abstand vorgesehen. Ein bewusst gestoppter Dienst bleibt gestoppt. Eine getrennte, ebenfalls begrenzte Sicherheitsmaßnahme greift, wenn sich eine zurückgenommene Anwendungsroute nicht mehr über die API schließen lässt. DNS-Fehler lösen keinen Neustart aus.

## Zertifikate und Zugangswege

XDG_DATA_HOME bleibt `/var/lib/caddy/.local/share`. Der dauerhafte CA-Pfad ist `/var/lib/caddy/.local/share/caddy/pki/authorities/local`. Nur der öffentliche Anteil aus root.crt wird an die lokale Prüfung übergeben. Weder der Installer noch der Monitor löscht Schlüssel oder das CA-Verzeichnis. Die Lebensdauer der realen CA wurde noch nicht über einen Serverneustart verglichen.

`network_probe.py` läuft per systemd-run als kurzlebiger unprivilegierter Benutzer mit Zeitlimit. Der Verwaltungsdaemon selbst bleibt auf AF_UNIX und AF_NETLINK beschränkt. Der Worker prüft alle 30 Sekunden Loopback, lokale Hostidentität über Loopback und die vorgesehenen Adressen mit TLS und einer festen Antwort von /healthz. Dieser Endpunkt erzeugt keine Browsersitzung und liefert keine Systemdaten. Lokale Zertifikate werden gegen die lokale CA geprüft. Ein kurzer Restzeitraum allein löst hier keine Warnung aus. Öffentliche Zertifikate verwenden den Systemvertrauensspeicher und eine Warnschwelle von 14 Tagen. Alle fünf Minuten wird nach jüngsten tls.renew-Fehlern im Caddy-Journal gesucht. Das ist eine begrenzte Auswertung des JSON-Logformats.

Für [TLS-ALPN-01](https://letsencrypt.org/docs/challenge-types/#tls-alpn-01) muss eingehendes TCP 443 bei Caddy ankommen. Der Managementport 8443 allein reicht nicht. Bei einer separaten Verwaltungsdomain ist zu prüfen, ob der Challenge-Listener 443 nutzen kann. Es wird keine automatische Weiterleitung auf die Verwaltung eingerichtet.

Nextcloud wird über drei Wege beurteilt.

1. Intern nutzt die Anzeige den vorhandenen Anwendungsmonitor.
2. Alle 30 Sekunden prüft der lokale Client den konfigurierten Host über Loopback auf 443 mit unveränderter Zertifikatsidentität und SNI.
3. Ein unabhängiger Worker prüft ungefähr jede Minute die lokal aufgelösten IPv4- und IPv6-Ziele. Der Client folgt keinen Redirects. Nur HTTP 200 mit passender Nextcloud-Produktkennung und typkorrekten Statusfeldern gilt als plausible Antwort. Installation, Wartung und Upgradebedarf werden separat beurteilt. Das verwaltete Paket veröffentlicht Nextcloud im URL-Wurzelpfad. Unterpfade und eine eindeutige Instanzkennung sind noch nicht unterstützt.

Die Übersicht trennt die lokale Betriebsbereitschaft von Warnungen und Fehlern einzelner Wege. Split-DNS, CGNAT und NAT-Loopback können die Ergebnisse beeinflussen. Eine unabhängige externe Sonde ist für Zabbix vorgesehen und erscheint bis dahin als „Nicht geprüft“.

## Veröffentlichung und DynDNS

Der gewünschte Betrieb steht im Paketjournal auf SYSTEM. Nach Kaltstart fehlt die Datei unter /run erwartungsgemäß. Der bestehende Pakettimer prüft die Bootkennung, den gewünschten Zustand, Speicher, Eigentümer, Compose-Projekt und die Dienste. Erst nach den Paketprüfungen wird die Route neu erzeugt. Bei temporärem Ausfall einer konfigurierten Instanz kann der nächste Timerlauf erneut starten. Deaktivierte Instanzen, offene Migrationen und unterbrochene Wiederherstellungen bleiben gesperrt.

Der Netzwerkmonitor löst den bestehenden artimes-ddns.service aus. Es gibt weiterhin nur einen Updater. Der [Joker-Dienst](https://joker.com/faq/books/jokercom-faq-en/page/dynamic-dns-dyndns) liefert die öffentliche Quelladresse. Für IPv6 verlangt ArtimesServer eine passende stabile lokale GUA oder eine eindeutige stabile Adresse im selben Präfix. Das Backend vergleicht sämtliche relevanten A- und AAAA-Antworten des öffentlichen rekursiven Resolvers. Die Detailseite zeigt zusätzlich die lokale DNS-Antwort und die gemeldete TTL. Eine direkte autoritative Abfrage ist noch offen.

Nur good und nochg gelten als Bestätigung des Providers. Erst der spätere DNS-Abgleich bestätigt das Ergebnis. Die Prüfung läuft ungefähr minütlich und nach Adressänderungen. Schreibwiederholungen berücksichtigen TTL, eingestelltes Intervall und steigende Wartezeiten. Die bestehenden Zugangsdaten bleiben erhalten. Sie werden nicht in der Statusantwort ausgegeben. Details zur Einrichtung stehen in [Netzwerk und HTTPS](netz.md).

## Bedienung und Zabbix

Unter **Übersicht → Netzwerk & Erreichbarkeit** sehen Administratoren die Zusammenfassung, unter **Details** die einzelnen Wege, Zeitpunkte, Zertifikate und die letzten 40 Ereignisse im RAM. Die Konfiguration bleibt unter **DDNS & HTTPS**. Das Dashboard aktualisiert nur den Statuskasten. Die lesende Socket-Operation storage.network liefert das gemeinsame Ergebnis mit schema_version 1.

```bash
sudo artimesctl network status
sudo artimesctl network status --json
sudo artimesctl network dns
sudo artimesctl network https
```

Für Zabbix eignen sich ready, process, admin, web, tls, records.A, records.AAAA, internal, paths.Proxy, public, external, attempts, counts und checked_at. Die Ausgabe enthält keine Rohkonfiguration. Ein Zabbix-Agent wurde nicht installiert.

## Testergebnisse und Grenzen

- Windows mit Python und Git Bash. Von 172 Tests bestanden 171. Ein Linux-spezifischer Test wurde übersprungen. Elf separate Installer-Tests bestanden. JavaScript-Syntax und Git-Diff geprüft.
- Simuliert wurden unter anderem der konkrete Loopback/LAN-Fehler, Start ohne Adresse, DHCP, IPv6-Präfixwechsel, ausgefallene Ermittlung, übernommene oder verworfene Konfiguration, Wechsel der Hostliste mit Origin-Prüfung, begrenzte Wiederherstellung, Paketstart, DNS-Verzögerung, IPv4-Ausfall trotz IPv6-Erfolg und Rollenprüfung. Die Tests ersetzen keine Prüfung der Linux-Berechtigungen.
- Tatsächliche TLS-Verbindungen über 127.0.0.1 zu einem temporären Python-Testserver mit eigener Test-CA. Korrekte IP und DNS-Identität erfolgreich, falscher Name und abgelaufene Zertifikate abgewiesen. Keine Änderung des Systemvertrauensspeichers.
- Chrome mit lokal gerenderten Vorlagen und synthetischen Ergebnissen in 16 Fenstergrößen. Eine Netzwerk-Karte ohne Eingabefelder, keine gemessenen seitlichen Überläufe. Keine Verbindung zu einem Kundensystem.
- Lokale Einzelmessung mit zwei simulierten LAN-Adressen. 1.000 simulierte Durchläufe dauerten 0,396 Sekunden und 1.000 Statusabzüge 0,054 Sekunden. Ein JSON-Ergebnis umfasste 1.295 Byte. tracemalloc ermittelte bei den Statusabzügen 3.008 Byte zusätzliche Spitze. Die Messung schließt reale Prozesse, DNS, TLS und Docker aus. Der tatsächliche Ressourcenbedarf auf Ubuntu ist offen.

### Noch ausstehende Abnahme im isolierten Ubuntu-Labor

Auf dem Entwicklungsrechner sind weder WSL noch die Zielumgebung mit systemd, Caddy und Docker eingerichtet. Kein echter Neustart, keine Live-Updates bei Joker, keine Prüfung einer realen Kundeninstallation und keine Bestätigung der externen Erreichbarkeit.

1. Vor dem Neustart Caddy-Version, Dienstzustände und Fingerabdruck der öffentlichen CA festhalten. Nur auf einem dafür eingerichteten Testserver mit Testdaten arbeiten.
2. Kaltstart mit und ohne LAN durchführen, später das Kabel anschließen. Bootjournal und Adresszeitpunkte vergleichen. Die gültigen LAN-Adressen und den Status ohne manuelles Neuladen prüfen.
3. Bei DHCP- und IPv6-Wechseln HTTPS von einem zweiten LAN-Client testen. Caddy-PID und CA-Fingerabdruck vergleichen. Port 2019 darf nicht lauschen. Direkter Socket-Zugriff durch artimes-web und gewöhnliche Benutzer muss scheitern.
4. Eine aktivierte Testinstanz und eine deaktivierte Instanz getrennt prüfen. Speicher, Container, Route, interne Antwort, SNI und beide DNS-Wege kontrollieren. Mit einer Testdomain die tatsächliche Joker-Antwort, DNS-Übernahme sowie die Erneuerung über 443 testen. Externe Erreichbarkeit separat von außerhalb messen.

```bash
caddy version
sudo systemctl status artimes-rctrl artimes-web caddy artimes-packages.timer
sudo journalctl -b -o short-monotonic -u systemd-networkd -u systemd-networkd-wait-online -u caddy -u artimes-rctrl
sudo openssl x509 -in /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt -noout -fingerprint -sha256
sudo ss -ltnp
sudo stat /run/artimes-https /run/artimes-https/admin.sock
sudo artimesctl network status --json
sudo artimesctl applications status nextcloud
```
