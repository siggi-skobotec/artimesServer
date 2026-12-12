# Netzwerk und Freigabekriterien nach Phase 1

Der Prototyp benötigt weder Domain noch öffentlichen Dienst. Für die spätere Produktionsfreigabe sind ein weltweit gültiger vollständiger DNS-Name, extern erreichbare Kundenanwendungen (insbesondere Nextcloud) und ein öffentlich vertrauenswürdiges HTTPS-Zertifikat Pflicht. Individuelle Domain im Servicevertrag oder kundeneigene Domain, keine feste Hauptdomain.

## Empfehlung für den Host

[Caddy](https://caddyserver.com/docs/automatic-https) vereint automatische Zertifikatsbeschaffung und Erneuerung mit dem [Reverse Proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy). Als eigener Hostdienst auf SYSTEM vor lokalen HTTP- oder Socket-Backends bevorzugen. Let's Encrypt als bevorzugten Aussteller konfigurieren. Nur der Proxy braucht private Zertifikatsschlüssel. Kein selbst entwickeltes ACME, TLS oder CA-System. [Apache](https://httpd.apache.org/docs/2.4/howto/reverse_proxy.html) mit [Certbot](https://eff-certbot.readthedocs.io/en/stable/using.html) ist möglich, erfordert aber getrennte Proxy- und Erneuerungskonfiguration. Die spätere Anwendung darf weiterhin Apache im Container nutzen. Noch keine praktische Proxyqualifizierung.

| TCP | Späterer Zweck |
|---|---|
| 22 | SSH nur lokal oder über gesicherte Wartung |
| 80 | Weiterleitung für freigegebene Anwendungen und ggf. ACME |
| 443 | Öffentliche Kundenanwendungen |
| 8443 (konfigurierbar) | Verwaltung nur lokal oder über gesicherte Wartung |

Vor Einrichtung Belegung und Bindungen für beide IP-Familien prüfen. Später Management-Backend von 8443 auf separaten lokalen Socket oder Port verschieben, externen Listener des Proxys auf zulässige Adressen und Netze beschränken. Keine administrative Route auf öffentlichen Hosts, keine automatische Firewall-, Router-, UPnP- oder IPv6-Freigabe. Gemeinsame Zertifikatsverwaltung für Verwaltung und Anwendungen. Validierungsweg vorab testen, Managementport dafür nie veröffentlichen. Bei fehlendem NAT-Loopback lokal denselben Namen per Split-DNS auflösen.

## DDNS

[Joker.com DynDNS2](https://joker.com/faq/books/jokercom-faq-en/page/dynamic-dns-dyndns) über HTTPS ist die einzige native Option. Alternativ externe DNS-Verwaltung ohne Schreibzugriff. Limit von 20 dynamischen Einträgen je Domain akzeptiert. Bei Erreichen entscheidet der Projektverantwortliche über weitere Domains, Ausbau oder Alternative. Kein Gateway, Plugin-System oder eigene Tunnel- oder DNS-Infrastruktur.

- Vollständigen Domainnamen, gesonderte Zugangsdaten und A/AAAA einzeln konfigurieren. Vor Verteilung den tatsächlichen Berechtigungsumfang je Kunde prüfen. Keine domainweiten Schreibrechte für fremde Kunden verteilen. Keine Geheimnisse in URLs, Git, Status oder Logs. Sicheren Authentifizierungsweg vor Implementierung verifizieren.
- Öffentliche geeignete Adressen getrennt ermitteln, standardmäßig alle 300 Sekunden prüfen (konfigurierbar). Ungeeignete, temporär ungeklärte oder nicht erreichbare Ziele nicht veröffentlichen. Nur Änderungen senden, Antwort auswerten, bei Fehlern mit zunehmendem Abstand wiederholen, tatsächliche DNS-Auflösung prüfen. Python-Standardbibliothek und systemd-Timer oder ddclient nach Praxistest wählen.
- DNS-Erfolg belegt keine Erreichbarkeit. Dual Stack, dynamische IP, DS-Lite, CGNAT, Router und Firewall beachten. Geeigneter Anschluss erforderlich. Dienste aus einem externen Netz je veröffentlichter IP-Familie testen.
- ADMIN zeigt Domain, Anbieter, Dienstzustand, öffentliche IPv4/IPv6, DNS-Einträge, letzte Prüfung, erfolgreiche Aktualisierung, Adresswechsel, Fehler, externe Erreichbarkeit, Zertifikatsgültigkeit und Erneuerungsstatus.
