# Phase 1 · Betrieb im isolierten Ubuntu-Labor

Nur auf ausdrücklich vorgesehenem Ubuntu Server 26.04.x mit systemd, administrativem Zugriff und gesichertem SSH. Kein Einsatz auf dem N1 oder bei Kunden. Alle Verwaltungsbestandteile auf SYSTEM ablegen. Ein lokales vertrauenswürdiges Projektverzeichnis bereitstellen. Linux-Zeilenenden erhalten. Quelle vor privilegierter Ausführung prüfen. Keine heruntergeladenen Skripte direkt in eine Shell leiten.

## Installation

Für den [Download von GitHub](../README.md#installation) zuerst den vollständigen Quellstand beziehen. Das einzelne Skript lädt mit `bash install.sh --download` den Branch `main` ohne sudo in den neuen Ordner `artimesServer`. Die folgenden Befehle im vollständigen Projektverzeichnis ausführen. Der erste Befehl prüft nur die Voraussetzungen. Ohne Argument erfolgt ebenfalls nur die Prüfung. Erst die zweite Zeile richtet das System ein.

```bash
sudo bash install.sh --check
sudo bash install.sh --install
sudo artimesctl status
```

Optional bei der ersten Ausführung mit --install oder --check zusätzlich --port 8443 angeben. Serverprofil, Root-Rechte, lokale Quelle, Werkzeuge, Pakete, Port und Fremdbestand prüfen. Der Installer verwendet apt-get für fehlende Basispakete und Ubuntu-Python mit einer gemeinsamen venv je Stand. Erstinstallation benötigt Paketquellen und PyPI oder vorbereitete Pakete und passende Wheels im Unterordner wheels. Bottle liefert Routing und HTML-Templates, Waitress den WSGI-Server. Keine externe Managementdatenbank. Konfiguration und gesalzene scrypt-Hashes in /etc/artimes getrennt vom Programm unter /opt/artimes. Beide lokalen Passwörter am Terminal ohne Echo festlegen. Kein Standardpasswort.

## Zugriff

SSH-Hostschlüssel zuerst über einen unabhängigen Kanal mit dem Server vergleichen. Bei Änderung anhalten. Auf dem Bedienrechner mit den eigenen Verbindungsdaten einen Tunnel starten, z. B. für einen bereits konfigurierten SSH-Hostalias:

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8443:127.0.0.1:8443 SERVERALIAS
```

Im Browser http://127.0.0.1:8443 öffnen. Bei anderem Port beide Tunnelports und Browseradresse anpassen. HTTP ist nur am Loopback beider vertrauenswürdiger Endpunkte vorgesehen, dazwischen verschlüsselt SSH. Keine Netzbindung, keine Proxyweitergabe. Keine gemeinsam genutzten Browserprofile oder nicht vertrauenswürdigen lokalen Dienste. Sitzungen sind serverseitig, zeitlich begrenzt, mit HttpOnly und SameSite=Strict. Secure-Cookies erst mit [HTTPS](netz.md). Abmelden und Tunnel schließen.

admin sieht Details, user nur die reduzierte Übersicht. Alle Statusdaten sind lesend. Über lokale Konsole oder verifiziertes SSH mit Root-Rechten:

```bash
sudo artimesctl password reset admin
sudo artimesctl password reset user
sudo systemctl status artimes-rctrl artimes-web
```

Der Passwortwechsel macht bisherige Sitzungen dieses Kontos ungültig. Verlust des Daemons ergibt eine Diagnose. Browserabbruch und Webausfall dürfen den Daemon nicht stoppen.

## Dienste und Grenzen

artimes-rctrl.service besitzt die notwendigen Root-Rechte und keinen Netzwerklistener. artimes-web.service läuft mit eigenem Systemkonto ohne sudo, ohne Schreibrecht auf Software, Zugangsdaten oder Units. Beide starten unabhängig über systemd. Unix-Socket mit Peer-UID-Prüfung. Genau eine kanonische JSON-Anfrage `{"op":"status"}` mit Zeilenende. Alle anderen Operationen abweisen. Keine frei wählbaren Werkzeuge, Argumente oder Pfade. Spätere privilegierte Änderungen benötigen eine unabhängige Rechteprüfung des Daemons, ausdrückliche Bestätigung am aktuellen Plan und Schutz vor Wiederholung. Peer-UID allein ist kein Benutzernachweis.

## Bewusste Entwicklungsupdates und manuelle Wiederherstellung

Im eigenen geprüften Checkout als dessen Eigentümer ohne sudo mit `bash install.sh --fetch` abrufen. Das setzt ein konfiguriertes HTTPS-origin, einen sauberen Arbeitsbaum und main voraus. Nur Fast-Forward, keine Veröffentlichung. Der Abruf verändert ausschließlich den Entwicklungscheckout. Bei lokaler Dateiquelle ohne Git stattdessen einen separaten geprüften Stand bereitstellen. Den neuen Inhalt einschließlich install.sh vor dem folgenden privilegierten Schritt prüfen.

Ohne Remote bleibt der lokale Betrieb möglich. Bei vorhandenem autorisiertem HTTPS-Repository nur im vertrauenswürdigen Labor den Branch main in einem sauberen lokalen Arbeitsbaum prüfen und aktualisieren. Keine unkontrollierten Root-Pulls. Lokale Änderungen vorher sichern. Erst nach Sichtprüfung mit sudo bash install.sh --update aus dem neuen Stand wechseln. Ein Downloadfehler darf die laufende Installation nicht ersetzen. install.sh und Updateweg gehören zum selben Stand. Keine Signierung oder automatische Rücknahme in Phase 1.

Bei Fehlern zuerst Dienststatus und Journal prüfen. Vorherigen geprüften Stand aus /opt/artimes/releases auswählen, beide Dienste stoppen, den Symlink /opt/artimes/current als Root auf diesen vollständigen Stand zurücksetzen und beide Dienste neu starten. Vorher Pfad, Besitz und Integrität prüfen. Bei geänderten Units die dazugehörigen geprüften Unit-Dateien wiederherstellen und systemctl daemon-reload ausführen. CLI und Login prüfen. Keine Konten, Konfigurationen, Daten oder Gerätekennungen neu anlegen. Paketänderungen sind separat zu prüfen. Bei unklarer Lage anhalten. Alte Stände nicht automatisch löschen.

Später gemeinsame signierte Freigaben, Sperre gegen kritische Jobs, Wechselprotokoll, kompatible Zustandsmigration und getestete Rückkehr zum letzten bestätigten Stand vorsehen. Keine Aktualisierung von Kundendaten durch Software-Rollback.
