# HTTPS, Netzwerk und Produktionsfreigabe

Der Prototyp benötigt weder Domain noch öffentlichen Dienst. Für die spätere Produktionsfreigabe sind ein weltweit gültiger vollständiger DNS-Name, extern erreichbare Kundenanwendungen (insbesondere Nextcloud) und ein öffentlich vertrauenswürdiges HTTPS-Zertifikat Pflicht. Individuelle Domain im Servicevertrag oder kundeneigene Domain, keine feste Hauptdomain.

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
sudo systemctl restart artimes-web caddy
sudo journalctl -u caddy -n 30
```

Caddy beantragt und erneuert das Zertifikat für den Domainnamen automatisch bei Let’s Encrypt. Der Name wird dabei öffentlich in Zertifikatstransparenzprotokollen sichtbar. Nach Bestätigung die Oberfläche über `https://server.example.org:8443` öffnen. Die lokale IP-Adresse bleibt während und nach der Prüfung mit lokalem Zertifikat erreichbar. Ein öffentliches Domainzertifikat gilt nicht für die lokale IP. Bei fehlerhafter Eingabe die Domain-Datei leeren und beide Dienste neu starten. Die spätere Bereitstellung öffentlicher Kundenanwendungen auf 443 und automatische DNS-Pflege bleiben offen.

## DDNS

[Joker.com DynDNS2](https://joker.com/faq/books/jokercom-faq-en/page/dynamic-dns-dyndns) über HTTPS ist die einzige native Option. Alternativ externe DNS-Verwaltung ohne Schreibzugriff. Limit von 20 dynamischen Einträgen je Domain akzeptiert. Bei Erreichen entscheidet der Projektverantwortliche über weitere Domains, Ausbau oder Alternative. Kein Gateway, Plugin-System oder eigene Tunnel- oder DNS-Infrastruktur.

- Vollständigen Domainnamen, gesonderte Zugangsdaten und A/AAAA einzeln konfigurieren. Vor Verteilung den tatsächlichen Berechtigungsumfang je Kunde prüfen. Keine domainweiten Schreibrechte für fremde Kunden verteilen. Keine Geheimnisse in URLs, Git, Status oder Logs. Sicheren Authentifizierungsweg vor Implementierung verifizieren.
- Öffentliche geeignete Adressen getrennt ermitteln, standardmäßig alle 300 Sekunden prüfen (konfigurierbar). Ungeeignete, temporär ungeklärte oder nicht erreichbare Ziele nicht veröffentlichen. Nur Änderungen senden, Antwort auswerten, bei Fehlern mit zunehmendem Abstand wiederholen, tatsächliche DNS-Auflösung prüfen. Python-Standardbibliothek und systemd-Timer oder ddclient nach Praxistest wählen.
- DNS-Erfolg belegt keine Erreichbarkeit. Dual Stack, dynamische IP, DS-Lite, CGNAT, Router und Firewall beachten. Geeigneter Anschluss erforderlich. Dienste aus einem externen Netz je veröffentlichter IP-Familie testen.
- ADMIN zeigt Domain, Anbieter, Dienstzustand, öffentliche IPv4/IPv6, DNS-Einträge, letzte Prüfung, erfolgreiche Aktualisierung, Adresswechsel, Fehler, externe Erreichbarkeit, Zertifikatsgültigkeit und Erneuerungsstatus.
