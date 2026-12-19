# HTTPS, Netzwerk und Produktionsfreigabe

Der Prototyp benötigt weder Domain noch öffentlichen Dienst. Für die spätere Produktionsfreigabe sind ein weltweit gültiger vollständiger DNS-Name, extern erreichbare Kundenanwendungen (insbesondere Nextcloud) und ein öffentlich vertrauenswürdiges HTTPS-Zertifikat Pflicht. Individuelle Domain im Servicevertrag oder kundeneigene Domain, keine feste Hauptdomain.

Die [Netzwerküberwachung](netzwerkmonitor.md) gleicht die lokalen Verwaltungsadressen laufend ab. Den Status zeigt **Übersicht → Netzwerk & Erreichbarkeit → Details**.

## Caddy auf dem Host

[Caddy](https://caddyserver.com/docs/automatic-https) vereint automatische Zertifikatsbeschaffung und Erneuerung mit dem [Reverse Proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy). ArtimesServer nutzt Caddy auf SYSTEM vor dem lokalen Web-Socket. Nur der Proxy braucht private Zertifikatsschlüssel. Kein selbst entwickeltes ACME, TLS oder CA-System. [Apache](https://httpd.apache.org/docs/2.4/howto/reverse_proxy.html) mit [Certbot](https://eff-certbot.readthedocs.io/en/stable/using.html) ist möglich, erfordert aber getrennte Proxy- und Erneuerungskonfiguration. Die spätere Anwendung darf weiterhin Apache im Container nutzen. Noch keine praktische Proxyqualifizierung.

| TCP | Zweck |
|---|---|
| 22 | SSH nur lokal oder über gesicherte Wartung |
| 80 | Weiterleitung für freigegebene Anwendungen und ggf. ACME |
| 443 | Öffentliche Kundenanwendungen |
| 8443 (konfigurierbar) | HTTPS-Verwaltung auf allen Schnittstellen, Zugriff per Firewall steuern |

Die Webanwendung verlangt Benutzername und Passwort unabhängig vom Netz. Nur Caddy lauscht auf dem Managementport. Keine automatische Firewall-, Router-, UPnP- oder IPv6-Freigabe. Der Betreiber begrenzt den Zugang. Bei fehlendem NAT-Loopback lokal denselben Namen per Split-DNS auflösen. Ohne Domain fordert ArtimesServer keine öffentlichen Zertifikate an.

## Domain einrichten

Optional einen eigenen öffentlichen DNS-Namen auf die erreichbare Serveradresse setzen. Alle veröffentlichten A- und AAAA-Einträge müssen stimmen. Für [TLS-ALPN-01](https://letsencrypt.org/docs/challenge-types/#tls-alpn-01) muss TCP 443 bei Ausstellung und Erneuerung von außen bei Caddy ankommen. Kein anderer Dienst darf ihn belegen. Bei Bedarf lokale DNS-Auflösung einrichten. Eine Internetfreigabe von 8443 ist dafür überflüssig. Der Installer ändert keine Netzwerkregeln.

Auf dem Server den Beispielnamen durch die eigene Domain ersetzen. Die Datei enthält ausschließlich den vollständigen DNS-Namen ohne URL, Port oder Pfad.

```bash
echo 'server.example.org' | sudo tee /etc/artimes/domain
sudo artimesctl network status
sudo journalctl -u caddy -n 30
```

Caddy beantragt und erneuert das Zertifikat für den Domainnamen automatisch bei Let’s Encrypt. Der Name wird dabei öffentlich in Zertifikatstransparenzprotokollen sichtbar. Nach Bestätigung die Oberfläche über `https://server.example.org:8443` öffnen. Die lokale IP-Adresse bleibt während und nach der Prüfung mit lokalem Zertifikat erreichbar. Ein öffentliches Domainzertifikat gilt nicht für die lokale IP. Bei fehlerhafter Eingabe die Domain-Datei leeren und den nächsten Abgleich abwarten.

## DDNS für Nextcloud

Der folgende Ablauf verwendet den bereits bei der Nextcloud-Installation gewählten öffentlichen Namen, etwa `cloud.example.org`. Die Verwaltungsdomain in `/etc/artimes/domain` bleibt davon unabhängig. Für rein lokale Namen wie `cloud.home.arpa` ist DDNS gesperrt. Externe DNS-Verwaltung bleibt bei ausgeschaltetem DDNS möglich.

1. Prüfe, welche Adressen von außen erreichbar sind. Bei DS-Lite oder CGNAT ist eine eingehende IPv4-Verbindung oft unmöglich. Für IPv4 TCP 443 an Caddy weiterleiten, für IPv6 TCP 443 zur stabilen Serveradresse in der Firewall zulassen. Keine Freigabe für die Verwaltung erforderlich.
2. Aktiviere [DynDNS bei Joker.com](https://joker.com/faq/books/jokercom-faq-en/page/dynamic-dns-dyndns). Prüfe bestehende DNS-Einträge und lege für den Host [DynA und/oder DynAAAA](https://joker.com/faq/books/jokercom-faq-en/page/dns-records-supported-by-jokercom-nameservice) an. Verwende die separaten DynDNS-Zugangsdaten. Die Rechte können mehrere Einträge der Domain betreffen. Vor Weitergabe an Kunden den Berechtigungsumfang prüfen. Joker nennt ein Limit von 20 dynamischen Einträgen je Domain.
3. Öffne als admin **DDNS & HTTPS**. Kontrolliere die angezeigte Domain, wähle IPv4 (A), IPv6 (AAAA) oder beide und das Wiederholungsintervall für fehlgeschlagene Updates. Gib die DynDNS-Zugangsdaten ein und bestätige mit dem ArtimesServer-Adminpasswort über **Speichern und abgleichen**.
4. Bei jedem Aufruf von **DDNS & HTTPS** mit aktivem DDNS fragt der Server A und AAAA frisch ab. Er vergleicht sie mit der zuletzt gemessenen Zieladresse. Der Zeitpunkt „IP-Wechsel erkannt“ bezeichnet die Messung. **Erneut prüfen** zeigt einen frischen DNS- und Zertifikatstest, ohne Einstellungen zu speichern oder DNS-Einträge zu ändern. **Jetzt abgleichen** startet den regulären Abgleich mit den gespeicherten Zugangsdaten und kann DNS-Einträge aktualisieren. Ein abgewählter Eintrag wird bei Joker nicht gelöscht. Dort verbliebene Adressen prüfen, insbesondere [veraltete IPv6-Ziele](https://letsencrypt.org/docs/ipv6-support/).
5. Prüfe aus einem externen Netz jede aktivierte Adressfamilie und das Zertifikat im Browser. Die Anzeige prüft das lokal von Caddy für den Domainnamen ausgelieferte Zertifikat einschließlich Aussteller und Ablaufdatum. Sie testet weder Router noch Firewall. [Caddy](https://caddyserver.com/docs/caddyfile/directives/tls#issuers) versucht bei der Ausstellung und Erneuerung zuerst Let’s Encrypt per TLS-ALPN-01. Bis zum nächsten erfolgreichen Versuch kann ein lokales Zertifikat aktiv bleiben. DDNS erzwingt keinen Neustart und löscht keine Zertifikate.

### Betrieb und Fehlerdiagnose

Nach einer Bestätigung von Joker fragt der Netzwerkmonitor das öffentliche DNS alle 15 Sekunden ab, bis die Änderung sichtbar ist, höchstens fünf Minuten. Dafür muss kein Browser geöffnet sein. Diese Abfragen verändern weder DNS-Einträge noch die Wartezeit bis zur nächsten Schreibanforderung.

Der Netzwerkmonitor startet bei Fälligkeit den bestehenden `artimes-ddns.service`. Die DNS-Prüfung erfolgt regulär alle fünf Minuten sowie bei einem Adresswechsel. Das gespeicherte Intervall bestimmt die Wartezeit bis zur erneuten Schreibanforderung, mindestens fünf Minuten. DynDNS läuft bei aktivierter Nextcloud auch ohne Caddy-Route weiter. Ein bewusster Stopp, eine entfernte Installation oder ein anderer Domainname pausiert automatische Änderungen. Überfällige Ergebnisse sind als veraltet markiert. **DDNS deaktivieren** entfernt die lokale Konfiguration samt Zugangsdaten und lässt externe Einträge bestehen.

Joker ermittelt die öffentliche Adresse je ausgewählter Familie. Für IPv6 muss eine stabile lokale Adresse eindeutig zugeordnet werden können. Der Dienst fragt beide DNS-Typen über [Google Public DNS per HTTPS](https://developers.google.com/speed/public-dns/docs/doh/json) ab. Google erhält dabei den Domainnamen und sieht die Quelladresse. Bei CNAME, mehreren Zielen desselben Typs oder fehlgeschlagener Abfrage wird der betroffene Typ nicht geändert. Bei Abweichung sendet der Dienst die neue Adresse an Joker. Erst eine passende öffentliche DNS-Antwort bestätigt den Abgleich. Wiederholte Schreibversuche warten zwischen fünf Minuten und sechs Stunden.

Die Datei `/etc/artimes/ddns.json` enthält das DynDNS-Passwort im Klartext und ist nur für root lesbar. systemd stellt sie dem isolierten Dienst über LoadCredential bereit. Die Anmeldung erfolgt über HTTP Basic innerhalb von HTTPS. Zugangsdaten gehören weder in URLs noch in Protokolle oder Supportanfragen. Bei überfälliger Prüfung `systemctl status artimes-ddns` und `systemctl status artimes-rctrl` prüfen. Bei Zertifikatsproblemen hilft `journalctl -u caddy -n 30`.

Die automatisierten Tests simulieren Anbieter und Zertifikatsprüfung. Vor Produktivfreigabe sind ein echter Adresswechsel mit Joker, der externe Zugriff je Adressfamilie und der Wechsel vom lokalen zum öffentlichen Zertifikat zu prüfen.
