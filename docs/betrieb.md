# Betrieb im isolierten Ubuntu-Labor

Nur auf ausdrücklich vorgesehenem Ubuntu Server 26.04.x mit systemd, administrativem Zugriff. Kein Einsatz auf dem N1 oder bei Kunden. Alle Verwaltungsbestandteile auf SYSTEM ablegen. Ein lokales vertrauenswürdiges Projektverzeichnis bereitstellen. Linux-Zeilenenden erhalten. Quelle vor privilegierter Ausführung prüfen. Keine heruntergeladenen Skripte direkt in eine Shell leiten.

## Installation

Für den [Download von GitHub](../README.md#installation) zuerst den vollständigen Quellstand beziehen. Das einzelne Skript lädt mit `bash install.sh --download` den Branch `main` ohne sudo in den neuen Ordner `artimesServer`. Die folgenden Befehle im vollständigen Projektverzeichnis ausführen. Der erste Befehl prüft nur die Voraussetzungen. Ohne Argument erfolgt ebenfalls nur die Prüfung. Erst die zweite Zeile richtet das System ein.

```bash
sudo bash install.sh --check
sudo bash install.sh --install
sudo artimesctl status
```

Optional bei der ersten Ausführung mit --install oder --check zusätzlich --port 8443 angeben. Serverprofil, Root-Rechte, lokale Quelle, Werkzeuge, Pakete, Port und Fremdbestand prüfen. Der Installer verwendet apt-get für fehlende Basispakete und Ubuntu-Python mit einer gemeinsamen venv je Stand. Erstinstallation benötigt Paketquellen und PyPI oder vorbereitete Pakete und passende Wheels im Unterordner wheels. Bottle liefert Routing und HTML-Templates, Waitress den WSGI-Server. Keine externe Managementdatenbank. Konfiguration und gesalzene scrypt-Hashes in /etc/artimes getrennt vom Programm unter /opt/artimes. Beide lokalen Passwörter am Terminal ohne Echo festlegen. Kein Standardpasswort.

Für `admin` und `user` gelten jeweils 10 bis 256 Zeichen. Bei falscher Länge oder abweichender Wiederholung fragt der Installer nur das betroffene Passwort erneut ab. Erst wenn beide Passwörter bestätigt sind, speichert er die Konten gemeinsam.

Bei einem Abbruch während der Ersteinrichtung die angezeigte Ursache beheben und im Projektordner `sudo bash install.sh --install` erneut ausführen. Bereits gespeicherte Konten bleiben erhalten.

## Zugriff

Öffne eine vom Installer angezeigte Adresse im Browser, etwa `https://192.168.1.50:8443`. Für IPv6 die Adresse in eckige Klammern setzen. Caddy nimmt HTTPS auf allen Schnittstellen entgegen. Es gibt keine Quellnetzbeschränkung in ArtimesServer. Router und Firewall einschließlich IPv6 bleiben in der Verantwortung des Betreibers. Eine fehlende IPv4-Portweiterleitung schließt eine direkte Erreichbarkeit über IPv6 nicht aus.

**Erste Anmeldung:** Caddy stellt Zertifikate für den Rechnernamen und die beim Start erkannten IP-Adressen über seine eigene lokale Zertifizierungsstelle aus. Deren Stammzertifikat ist selbstsigniert. Neue Browser vertrauen ihm zunächst nicht. Vor Eingabe von Passwörtern die Identität prüfen.

1. Nur das öffentliche Stammzertifikat `/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt` über einen vertrauenswürdigen Weg auf den Bedienrechner übertragen. Niemals Schlüsseldateien kopieren.
2. Den SHA-256-Fingerabdruck des Stammzertifikats mit der Installationsausgabe am Server vergleichen. Er lässt sich dort erneut anzeigen.

```bash
sudo openssl x509 -in /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt -noout -fingerprint -sha256
```

3. Wenn du dieser Zertifizierungsstelle vertraust, das geprüfte Stammzertifikat möglichst nur in einem separaten Browserprofil als vertrauenswürdig importieren. Das Vertrauen gilt auch für weitere von dieser Stelle signierte Namen. Keine Warnung ungeprüft übergehen. Alternativ die [bestätigte Domain](netz.md#domain-einrichten) nutzen.

Die Sitzung läuft nach 30 Minuten ab. Cookies sind mit Secure, HttpOnly und SameSite=Strict geschützt. Bei geänderten IP-Adressen den [automatischen Abgleich](netzwerkmonitor.md) abwarten und über die neue Adresse anmelden.

admin sieht Details und kann neue Speicherverbünde anlegen. user sieht nur die reduzierte Übersicht. Über lokale Konsole oder verifiziertes SSH mit Root-Rechten:

```bash
sudo artimesctl password reset admin
sudo artimesctl password reset user
sudo systemctl status artimes-rctrl artimes-web caddy
```

Der Passwortwechsel macht bisherige Sitzungen dieses Kontos ungültig. Verlust des Daemons ergibt eine Diagnose. Browserabbruch und Webausfall dürfen den Daemon nicht stoppen.

## Datenträger in der Webansicht

Die Admin-Übersicht zeigt **Speicherpools** vor den physischen Datenträgern. Eindeutig zugeordnete Laufwerke erscheinen direkt im Pool mit Gesundheitszustand und, soweit verfügbar, Temperatur. Seriennummern, UUID und Mountpoints stehen unter **Technische Details**. Die Systemplatte bleibt separat sichtbar. Diese Gruppierung ändert keine Anzeigeeinstellungen und lässt Warnungen und Laufwerkszahlen erhalten.

Als `admin` kannst du unter **Physische Datenträger** einzelne Laufwerke ausblenden. Unter **Ausgeblendete Datenträger** holst du sie mit **Einblenden** zurück. Die Auswahl gilt für beide Konten und bleibt bei Neustarts und Updates erhalten. Sie ändert nur die Darstellung. Der Inventardienst erfasst weiterhin alle Laufwerke. Echte Warnungen bleiben sichtbar, auch bei ausgeblendeten Geräten.

Der Webdienst speichert die Auswahl in `/var/lib/artimes-web/hidden-disks`. Für die Zuordnung verwendet er einen Prüfwert aus Gerätekennung, Modell und Kapazität. Fehlt die Gerätekennung, nutzt er die verfügbaren Dateisystem-UUIDs. Bei fehlender oder mehrdeutiger Zuordnung bleibt der Datenträger sichtbar. Ein neuer Linux-Gerätename allein ändert die Zuordnung nicht.

**SMART UNAVAILABLE** bedeutet, dass SMART auf diesem Laufwerk oder über den verwendeten Adapter nicht verfügbar ist. Der gelbe Hinweis zählt nicht als Laufwerkswarnung. Bei einem unklaren Messfehler bleibt der Zustand **UNKNOWN**. Ergänzende Hinweise stehen unter **Unvollständige Messwerte** am Seitenende.

Die Systemlaufwerke stehen zuerst. Alle Partitionsbalken sind gleich breit. Ihre Farben zeigen die Belegung des jeweiligen Dateisystems. Dunkelgrün steht für belegt, Hellgrün für frei und Graublau für den übrigen, etwa reservierten Platz. Schraffierte Balken kennzeichnen fehlende Einzelmessungen. Die Belegung gemeinsamer Speicher steht unter **Logische Speicher & Verbünde**.

## Speicherverwaltung

Für Planung, Freigabe und Fehlerbehandlung gilt der [Betriebsablauf von Phase 2](phase2.md). Der Installer richtet die Werkzeuge und Dienste ein. Er erstellt keine GPT oder Btrfs-Dateisysteme. Ein Update während eines laufenden Speicherauftrags ist gesperrt.

`sudo artimesctl storage status` zeigt den letzten Auftrag, die Wartungssperre und die Gerätekennungen. Bei einem Fehler keine Partitionstabelle manuell überschreiben und die Wartungsmarke nicht löschen. Vor einer Wiederaufnahme den letzten erfolgreichen Schritt und den tatsächlichen Gerätebestand vergleichen.

## Dienste und Grenzen

Das Ubuntu-Paket caddy aus universe läuft als eigener Dienst. Der Installer reserviert den Caddy-Dienst per systemd-Ergänzung vor der Paketinstallation und übernimmt keine bestehende fremde Einrichtung. Die generierte Datei /run/artimes-https/Caddyfile gilt nur bis zum nächsten Start. Änderungen an /etc/caddy/Caddyfile wirken in dieser Konfiguration nicht. Der Proxy erhält über die Gruppe artimes-http nur Zugriff auf /run/artimes-web/http.sock. Zertifikatsschlüssel bleiben bei Caddy. Der Verwaltungsdaemon besitzt einen getrennten Socket.

artimes-rctrl.service besitzt die notwendigen Root-Rechte und keinen Netzwerklistener. artimes-web.service läuft mit eigenem Systemkonto ohne sudo, ohne Schreibrecht auf Software, Zugangsdaten oder Units. Beide starten unabhängig über systemd. Unix-Socket mit Peer-UID-Prüfung. Die kanonische JSON-Anfrage `{"op":"status"}` mit Zeilenende bleibt erhalten. Zusätzlich gibt es die in [Phase 2](phase2.md) beschriebenen Speicheroperationen. Keine frei wählbaren Werkzeuge, Argumente oder Pfade. Für die Webfreigabe prüft der Daemon die einmalige Planreferenz und das Admin-Passwort. Wiederaufnahme nur als Root über die CLI.

## Bewusste Entwicklungsupdates und manuelle Wiederherstellung

1. Im Projektordner als Eigentümer mit `bash install.sh --fetch` den Branch `main` aktualisieren. Dafür müssen ein HTTPS-Remote namens `origin` und ein Arbeitsbaum ohne lokale Änderungen vorliegen. Der Abruf ändert nur den Quellstand.
2. Quelle und Installationsskript prüfen. Mit `sudo bash install.sh --check` die geplanten Dateiänderungen anzeigen.
3. Mit `sudo bash install.sh --install` einen neueren Stand installieren. Bei gleichem Stand prüft der Installer die Installation und ergänzt fehlende verwaltete Dateien. Ein unveränderter Lauf startet bereits laufende Dienste nicht neu.

Der Installer vergleicht die Git-Historie mit der installierten Revision. Einen erkennbar älteren Stand lehnt er ab. Lässt sich die Reihenfolge nicht feststellen, etwa bei einem Quellarchiv ohne Git, ist nach eigener Prüfung `sudo bash install.sh --update` erforderlich. Phase 1 bietet weder signierte Releases noch eine automatische Rücknahme.

### Was beim Update aufgeräumt wird

Der Installer prüft die gespeicherten SHA-256-Prüfsummen des aktiven Releases. Für `artimesctl`, die beiden Artimes-Dienste und die Caddy-Ergänzung vergleicht er die installierte Datei mit der alten und der neuen Vorlage. Er ersetzt unveränderte alte Kopien und entfernt entfallene Dateien nur an bekannten Zielpfaden mit passendem Manifest. Entfallene Artimes-Dienste werden vorher gestoppt und deaktiviert.

Bei abweichenden lokalen Inhalten bricht die Vorprüfung mit dem betroffenen Pfad ab. Änderungen sichern und mit der Vorlage unter `/opt/artimes/current` vergleichen. Fremde Dateien werden nicht pauschal gelöscht. Konten, Port, Domain, Zertifikate und alte Releases bleiben erhalten. Beim Wechsel vom SSH-Tunnel zu Caddy legt der Installer eine fehlende Domainangabe leer an. Vor dem Wechsel die Firewall für den Managementport prüfen.

### Manuelle Wiederherstellung

Bei Fehlern zuerst Dienststatus und Journal prüfen. Vorherigen geprüften Stand aus /opt/artimes/releases auswählen, Caddy und beide Python-Dienste stoppen, den Symlink /opt/artimes/current als Root auf diesen vollständigen Stand zurücksetzen und die zum Stand gehörenden Dienste neu starten. Vorher Pfad, Besitz und Integrität prüfen. Bei geänderten Units die dazugehörigen geprüften Unit-Dateien samt Caddy-Ergänzung wiederherstellen und systemctl daemon-reload ausführen. CLI und Login prüfen. Keine Konten, Konfigurationen, Daten oder Gerätekennungen neu anlegen. Paketänderungen sind separat zu prüfen. Bei unklarer Lage anhalten. Alte Stände nicht automatisch löschen.

Später gemeinsame signierte Freigaben, Sperre gegen kritische Jobs, Wechselprotokoll, kompatible Zustandsmigration und getestete Rückkehr zum letzten bestätigten Stand vorsehen. Keine Aktualisierung von Kundendaten durch Software-Rollback.
