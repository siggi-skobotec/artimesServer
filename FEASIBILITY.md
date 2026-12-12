# ArtimesServer v0.1 – Machbarkeit der zusammengeführten Architektur

**12.12.2026 · Technisch realisierbar, noch keine Betriebsfreigabe.** [Testergebnisse und Abnahmegrenzen von Phase 1](docs/phase1.md). Die folgenden Bewertungen zu öffentlichem HTTPS, LAN und automatischen Updates betreffen spätere Phasen.

Ein Installationsweg, ein Softwarestand und ein lokaler Verwaltungsdienst genügen. Die Hauptverantwortung für sichere Erstidentität und Reparatur liegt jetzt beim Installer. Der später im LAN erreichbare Webdienst erweitert die Angriffsfläche. Die größten Datenrisiken bleiben Geräteverwechslung, der Verlust eines single-Pools und Fehlstarts bei fehlenden Mounts.

## Ausgangslage und Auswirkungen

Vor der Zusammenführung enthielt der Arbeitsbereich 13 Dateien mit Regeln, Spezifikationen, READMEs und Git-Ausschlüssen. Kein Anwendungs- oder Installationscode und keine lokale Git-Historie waren zu migrieren. Die aktive Dokumentation liegt vollständig in artimesServer. Das alte Verzeichnis bleibt bis zur ausdrücklichen Löschfreigabe archiviert.

Entfallen sind das separate Provisionierungsprojekt, Desktop- und Windows-Laufzeit, plattformübergreifender Python-Starter, SSH-Client und Passwortmaske, lokaler Browserdienst am Bedienplatz, Weiterleitung, externer Programmvertrag samt Versionsabgleich sowie doppelte Updatewege. Keine Übergangsschicht. SSH bleibt unabhängiger Notfallzugang. Die grafischen Funktionen liegen vollständig im Webdienst.

Gleich bewertete Teilanforderungen stehen zusammen. **D** bedeutet direkt umsetzbar, **E** umsetzbar mit Einschränkungen, **K** technisch kritisch, **W** widersprüchlich und **O** noch nicht ausreichend spezifiziert. W bezeichnet auch Zielkonflikte bei einer absoluten Auslegung. Verlinkte Eigenschaften stammen aus der Dokumentation. Bewertungen, Maßnahmen, Modulnamen und Grenzwerte sind Entwurf oder Annahme. Getestetes steht ausschließlich im Prüfprotokoll. Online-Handbücher können neuere Versionen beschreiben als die installierten Ubuntu-Pakete.

## 1 · Plattform und Verantwortlichkeiten (§§ 2–6, 9)

| Anforderung | Urteil | Begründung und Entwurf |
|---|---|---|
| Dediziertes System, KISS, freie Komponenten, autonomer Betrieb | D | Standardisierte Neuinstallation. Linux verwaltet Boot, Geräte, Timer und Dienste. Kein zentraler Pflichtdienst oder eigener Scheduler. |
| Fremdbestand erkennen und erhalten | E | Manifest eigener Dateien und Sollzustand vergleichen. Unbekannte Abweichung melden und stoppen. Vollständige Erkennung fremder Dienste ist nicht garantierbar. |
| Ubuntu Server 26.04.x inklusive HWE, Minimalinstallation, keine anderen Systeme | E | ID und VERSION_ID prüfen, Point Release separat anzeigen. [VARIANT_ID](https://www.freedesktop.org/software/systemd/man/latest/os-release.html) ist optional. Installationsherkunft, Server-/Desktop-Pakete und dokumentiertes Basisprofil zusätzlich prüfen. Unklar bedeutet nur Diagnose. Keine Kernelnummer fest verdrahten. |
| Sicherheitsupdates ohne Generationswechsel, spätere 28.04 | D | Nur freigegebene Quellen innerhalb der LTS. Kein automatischer Releasewechsel. Nachfolger separat qualifizieren. |
| x86-64, ARM64, wechselnde Boards, Controller, Kernel und Laufwerke | E | Ubuntu-Treiber, Fähigkeiten statt Modelllisten. Firmware, USB-Brücken und verfügbare Binärpakete pro Plattform testen. N1 ist ein Referenzfall, kein Mindestprofil. |
| Unbeaufsichtigter Start nach Stromrückkehr | E | Firmware muss Wiederanlauf nach Netzrückkehr unterstützen und aktiviert haben. Boot darf nicht auf externe Medien oder manuelle Entsperrung warten. Erst mit realem Stromtest freigeben. |
| Immer automatisch produktiv starten und zugleich bei unklarer Lage gesperrt bleiben | W | Autostart für OS und Verwaltung bei intaktem SYSTEM. Produktion nur nach sicherer Prüfung. Bei defektem SYSTEM ist externe Wiederherstellung erforderlich. |
| Ubuntu-Python für Daemon, Web und CLI, modulare typisierte Schnittstellen | D | Überwiegend I/O und Systemwerkzeuge. Python bietet JSON, SQLite, Prozesse, Sockets und Tests. Go vereinfacht Binärverteilung, Rust stärkt Speichersicherheit, C# bietet gute Typisierung und Laufzeitwerkzeuge. Keines löst Identitäts-, Mount- oder Vertrauensprobleme. Kein erheblicher Wechselvorteil. |
| Root-Dienst auf SYSTEM unabhängig von Produktivspeicher | D | Dienststart ohne Abhängigkeit von Docker oder Pool-Mounts. Auch CLI, Datenbank, Logs, Starter und Reparaturinformationen auf SYSTEM. Fehlende Pools als Zustand liefern. |
| Reproduzierbare Erstinstallation, spätere Serienimages | E | Vorprüfung, Veränderungen einzeln verifizieren, bei Wiederholung nur fehlende eigene Teile ergänzen. Generisches Image ohne machine-id-Kopie, SSH-Hostschlüssel, Kunden- oder Recovery-Schlüssel. Eindeutigkeit am Erststart prüfen. |

## 2 · Installation, Zugriffsgrenzen und Recovery

Konkrete Reihenfolge in [Betrieb](docs/betrieb.md), Funktionsumfang in [Fachanforderungen](docs/anforderungen.md). Bash beschränkt sich auf die Einrichtung. Daemon und Webdienst können geprüfte Python-Module im selben Release nutzen. Die CLI ist ein lokaler Client. Keine zusätzliche Infrastruktur erforderlich.

| Anforderung | Urteil | Begründung und Entwurf |
|---|---|---|
| Direkter Einstieg mit wget und install.sh | E | Ohne Artimes-Vorinstallation möglich. Erst die Datei prüfen, dann privilegiert starten. Ubuntu empfiehlt [apt-get für Skripte](https://documentation.ubuntu.com/server/how-to/software/package-management/). Abbruch bei Paketfehler, unklarer Edition oder Fremdbestand. |
| Lokaler Entwicklungsstand ohne Codeberg | D | [Git-Bundle](https://git-scm.com/docs/git-bundle) oder kontrollierter lokaler Checkout in isolierter VM. Abhängigkeiten über Ubuntu-Paketquelle oder bereitgestellten Bestand. |
| Gemeinsame virtuelle Umgebung | D | [venv](https://docs.python.org/3/library/venv.html) am endgültigen Pfad mit Ubuntu-Python erzeugen. Root besitzt Code und venv. Webprozess darf keine importierbare Datei ändern. [Paket-Hashes](https://pip.pypa.io/en/stable/topics/secure-installs/) und feste Versionen prüfen. Keine Paketinstallation durch Dienste beim Start. |
| Zwei unabhängig überwachte systemd-Dienste | D | [systemd-Ausführungskontext](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html) trennt Benutzer und Rechte. Webdienst ohne sudo und Gerätezugriff. Gemeinsame venv ist eine gemeinsame Fehlerquelle. Beide Prozesse vor Wechsel testen. |
| Unix-Socket für Web und CLI | D | [SO_PEERCRED](https://man7.org/linux/man-pages/man7/unix.7.html) liefert lokale Prozessidentität. Dateirechte und erlaubte Operationen je UID prüfen. Keine Netzwerk-API des Daemons. |
| Schutz gegen einen kompromittierten Webprozess | K | Socket-Zugang darf keine pauschale Root-Vollmacht sein. Rollenangaben sind manipulierbar. Minimale Lesedaten, unabhängige Berechtigungsprüfung und an Plan gebundene Freigabe. Für besonders kritische Änderungen unabhängige lokale Bestätigung erwägen. |
| Dauerhaft privilegierter Python-Dienst | K | Kleine erlaubte Operationsliste, strenge Schemata, Mengenlimits, keine dynamischen Imports aus Schreibpfaden. Root-eigene Laufzeit, isolierter Python-Start, absolute Werkzeugpfade, feste Umgebung. [systemd-Härtung](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html) je Funktion testen. Private Geräte- oder Mount-Namensräume können Verwaltung verhindern. Bei Bedarf privilegierte Schritte später isolieren. |
| HTTPS im LAN, Port 8443 konfigurierbar | E | Portvorprüfung ersetzt keinen erfolgreichen Bind. IPv6 und externe Erreichbarkeit getrennt prüfen. Selbstsignierte Zertifikate brauchen einen unabhängig verifizierten Fingerabdruck und passenden Hostnamen. [TLS und Zertifikatsprüfung](https://docs.python.org/3/library/ssl.html). |
| Individueller Erstzugang und USER/ADMIN | E | Lokale Eingabe vor Netzwerkstart. [Passwort-Hashing](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [Autorisierung pro Anfrage](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [Sitzungsschutz](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) und [CSRF-Abwehr](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) gemeinsam testen. Keine externen Identitätsdienste nötig. |
| Idempotente Prüfung und Reparatur | E | Eigenen Bestand anhand Manifest und Dateibesitz erkennen. Konflikte anzeigen, nur bestätigte Programmteile ersetzen. Defektes SYSTEM benötigt separate Wiederherstellung. |
| Gemeinsames Selbstupdate inklusive Installer und Updater | K | [Atomarer Verweiswechsel](https://man7.org/linux/man-pages/man2/rename.2.html) im selben Dateisystem schützt nur den Verweis. Für Stromausfall zusätzlich dauerhafte Wechselmarke, Synchronisation, Tests beider Dienste und Rückfallstand. Keine automatische Rücknahme von apt oder Kundendaten. |
| Vertrauenswürdige Freigaben | O | Signierung in der Entwicklung zurückgestellt. Vor Produktivautomatik initiales Vertrauen für install.sh, unabhängige Schlüsselverteilung, Rotation, Widerruf und Downgrade-Schutz definieren. [git verify-tag](https://git-scm.com/docs/git-verify-tag) allein autorisiert keinen Unterzeichner. |

## 3 · Inventar, Identität und Medien (§§ 4, 10–14)

| Anforderung | Urteil | Begründung und Entwurf |
|---|---|---|
| Hardware- und Datenträgertabellen, Details, Anzeigenamen, Balken | D | Optionale Felder und Messzeit liefern. Physische Geräte zuerst, logischen Speicher einmal zeigen. Balken für echte Partitionen oder Poolbelegung, keine erfundenen physischen DATA-Anteile. |
| Hardwareunabhängiges Inventar, fremde Verbünde | E | [lsblk](https://man7.org/linux/man-pages/man8/lsblk.8.html) mit expliziten JSON-Spalten, sysfs, udev, blkid und [findmnt](https://man7.org/linux/man-pages/man8/findmnt.8.html) kombinieren. Mehrfachkanten erhalten. ZFS, md und LVM nur bei vorhandenen Informationen genauer auflösen. Keine automatische Aktivierung. |
| Dauerhafte physische Identität und Schutz aller SYSTEM-Träger | K | Seriennummern können fehlen oder doppelt sein, UUIDs sind klonbar, USB-Brücken können das Gehäuse identifizieren. Interne ID ist nur Registerschlüssel. Schutzalgorithmus unten. |
| Gesundheit über SMART, NVMe, eMMC und Poolstatus | E | [smartctl](https://man.archlinux.org/man/smartctl.8.en) und ggf. NVMe-Werkzeuge nutzen, eMMC-Werte nur bei tatsächlich verfügbaren Attributen. Rückgabebits, Datenalter und Messfehler unterscheiden. Kein SMART-Zwang, UNKNOWN statt gesund. Warnung sofort an Pool und UI melden. |
| Exakte Warnschwellen und Aktualität | O | Herstellerwerte, Temperaturdauer, Fehlerzuwachs und maximales Messalter je Geräteklasse qualifizieren. Keine universelle Prozentgrenze erfinden. |
| Ausschließlich separate USB-Backups | E | USB-Vorfahren in sysfs und udev-Eigenschaften prüfen, auch bei UAS. Wechselmedienbit allein ungeeignet. Bei unklarer Verbindung sperren. USB reduziert gemeinsame Fehlerquellen, garantiert keine getrennte Stromversorgung oder Controller. |
| Wechselmedienregister, Erkennung bei Start und Hotplug | D | SQLite auf SYSTEM, Historie auch getrennt erhalten. [udev](https://www.freedesktop.org/software/systemd/man/latest/udev.html) meldet Ereignisse, Dienst gleicht nach kurzer Beruhigung und periodisch ab. Keine Langläufer in Regeln. Unbekannte Medien bleiben ungenutzt. |
| Eigene ext4-Dateisysteme und unabhängige Repositories | D | Je USB-Medium eigene Fehlergrenze und Rotation. Gemeinsamer Pool erhöht Abhängigkeit von gleichzeitiger Anwesenheit und erschwert Austausch. Kein Bedarf in v0.1 belegt. |

**Vor jeder Änderung** alle relevanten Mounts einschließlich separatem /usr, /var, /opt, /boot, EFI, Swap und Swapdatei-Träger erfassen. Über Major/Minor, sysfs slaves/holders, Partitionseltern, Dateisystemmitglieder und ggf. Multipath-Aliase einen Schutzgraphen bilden. Auch ungemountete Boot- und Systemsignaturen berücksichtigen. Alle sich überschneidenden Kandidaten ausschließen. Bei unbekannter Reichweite alle Speicheränderungen sperren. UI-Filter erst nach Schutzberechnung anwenden.

Für erlaubte Geräte mehrere Merkmale und aktuelle Nutzung unter Sperre erneut abgleichen. Dateisystem-UUID und Btrfs-Mitgliedskennung getrennt speichern. Hotplug invalidiert den Plan. Exklusiven Zugriff nutzen, wo Werkzeuge ihn unterstützen. Ein Restfenster zwischen Prüfung und externem Werkzeug bleibt. Kein Erzwingen bei uneindeutiger Zuordnung. IDs und Mounts danach erneut lesen.

## 4 · Speicher und produktive Dienste (§§ 11–14)

| Anforderung | Urteil | Begründung und Entwurf |
|---|---|---|
| Ganze Geräte, Btrfs single, unterschiedliche Größen und Anschlüsse | E | [mkfs.btrfs](https://btrfs.readthedocs.io/en/latest/mkfs.btrfs.html) unterstützt mehrere Geräte und getrennte Profile. Unterschiedliche Leistung und Verbindungsstabilität wirken auf den ganzen Pool. Keine Partitionen oder weiteren Volume-Schichten nötig. |
| Metadatenprofil | E | Durchgehend DUP bevorzugt, auch bei mehreren Geräten vorab praktisch verifizieren. Beide Kopien können mit demselben Gerät ausfallen. Nutzdaten single ohne Redundanz bewusst akzeptiert. |
| Gemeinsamer Platz ohne Quotas und feste Bereiche | D | Ein Mount je Pool, normale Verzeichnisse DOCKER und DATA. Alternativ zwei disjunkte Pools. Rollen als Zuordnung zu Pool-ID und relativem festen Verzeichnis speichern. Ein voller gemeinsamer Pool kann beide Rollen blockieren. |
| Kapazität annähernd als Summe | E | Rohsumme getrennt von [geschätztem Btrfs-Freiraum](https://btrfs.readthedocs.io/en/latest/btrfs-filesystem.html) und tatsächlich verfügbarem Platz darstellen. Metadaten, Reserven und Blockgruppen berücksichtigen. Keine exakte Verzeichnisaufteilung bei gemeinsam genutzten Extents. |
| Erstellen, Bestand zuordnen und erweitern | E | Leere oder ausdrücklich freigegebene ganze Geräte, unterstützte Profile, vollständige Mitgliedschaft und eindeutige Rollen voraussetzen. [Hinzufügen](https://btrfs.readthedocs.io/en/latest/btrfs-device.html) verteilt Altbestand nicht automatisch neu. Profilwechsel separat planen und verifizieren. |
| Entfernen, Ersetzen und Poollöschung | K | Entfernen erfordert erfolgreiche Umlagerung. Freie Bytes genügen als Kriterium nicht. [Replace](https://btrfs.readthedocs.io/en/latest/btrfs-replace.html) braucht lesbare Quelle oder rekonstruierbare Blöcke und ausreichendes Ziel. Löschung nur nach Rollenauflösung, vollständiger Mitgliederprüfung und expliziter Freigabe. |
| Datenverlust und beschädigte Medien | K | single hat keine zweite Datenkopie. [Scrub](https://btrfs.readthedocs.io/en/latest/btrfs-scrub.html) kann Prüfsummenfehler erkennen, Reparatur braucht intakte Kopien. Fehlendes Mitglied sperrt Produktivbetrieb. Keine automatische Zwangsreparatur. Wiederherstellung aus unabhängig geprüftem Backup einplanen. |
| Docker, Compose und spätere Anwendungen | E | [Docker dokumentiert Ubuntu 26.04](https://docs.docker.com/engine/install/ubuntu/). Paketquelle, Version, Snapshotter auf Btrfs und verfügbare Images je CPU prüfen. Anwendungsinstallation und klassische VMs außerhalb des ersten Prototyps. |
| Alle produktiven Docker-/containerd-Daten verlagern und Fehlstarts verhindern | K | [Docker data-root](https://docs.docker.com/engine/daemon/) erfasst den containerd Image Store nicht vollständig. Beide persistenten Wurzeln konfigurieren und alle Startpfade testen. Siehe Startschutz. |
| Unbeaufsichtigte konsistente Backups ohne Pflicht-Subvolumes | E | Anwendung in Wartung bringen, Schreibvorgänge beenden und verifizierte Datenbankexporte mit den zugehörigen Dateien sichern. [Restic unterstützt Datenströme](https://restic.readthedocs.io/en/stable/040_backup.html). Erfolg des Exportprozesses separat prüfen. Ausfallzeit einplanen. |
| Verschlüsseltes Repository, drei Zugänge, externe Wiederherstellung | E | [Restic unterstützt mehrere Schlüssel](https://restic.readthedocs.io/en/stable/070_encryption.html) für dasselbe Repository. Drei getrennte Zugangsdaten sind keine getrennten Berechtigungsstufen. Lokaler Zugang für Automatik, individuelle Service- und Kundenzugänge getrennt extern verwahren und jeweils ohne Artimes testen. |
| Backupstrategie und Wiederanlaufziele | O | Maximaler Datenverlust, Ausfalldauer, Rotation, Offline-Kopie, Retention, Prüfintervalle, Schlüsseltreuhand und Anforderungen vor Speicheränderungen festlegen. Angeschlossene Medien sind bei Root-Kompromittierung gefährdet. |

**Grenzfall von zwei Geräten auf eines.** Vor Entfernen Belegung des Opfers, tatsächlich auf übrigen Geräten allokierbaren Platz, Metadaten, Systemblockgruppen und temporäre Arbeitsreserve prüfen. Keine automatische Profilkonvertierung. Insbesondere vorhandenes RAID1 ist nach Reduktion auf ein Gerät nicht haltbar. Keine pauschale Vollbalance. Gemischte Profile nach Abbruch erneut auslesen. Pool löschen und sicher Daten vernichten sind getrennte Ziele, Löschumfang vor Implementierung bestimmen.

**Startschutz.** Mounts dürfen den Verwaltungsboot nicht blockieren. Produktionsdienste mit [systemd-Abhängigkeiten](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html) an konkrete Mount-Units binden, Reihenfolge mit After und Lebensdauer mit BindsTo sichern. Zusätzlich exakte Mountgrenze, erwartete FSID, Mitglieder, Rollen, Schreibbarkeit und persistente Wartung prüfen. Kein bloßer Verzeichnistest. Bei gemeinsamer Engine konservativ beide benötigten Pools voraussetzen. Auch Paketinstallation, Socket-Aktivierung, containerd, Neustartregeln und Compose berücksichtigen. Keine automatische Erzeugung fehlender [Bind-Quellpfade](https://docs.docker.com/engine/storage/bind-mounts/). Unbeabsichtigte Writes durch geschützte leere Unterlage verhindern und im Labor nachweisen. Laufenden I/O-Fehler separat überwachen, da ein Mount bestehen bleiben kann.

Persistente Engine-Daten, Volumes, BuildKit, Snapshotter, Images, Layer, Containerlogs und temporäre produktive Schreibpfade inventarisieren. Flüchtiger Laufzeitzustand unter /run bleibt zulässig. Keine Umleitung von Anwendungslogs in unbegrenzte Systemjournale. Bestehende Laufzeitdaten nie durch bloße Pfadänderung migrieren. Nach Pull, Build, Containerstart und Ausfall SYSTEM auf unerwartete Inhalte prüfen.

**Konsistenzgrenze.** Ohne Subvolume je Rolle gibt es keinen isolierten Btrfs-Snapshot eines normalen DATA-Verzeichnisses. Bei gemeinsamem Pool kann ein Snapshot des gesamten geeigneten Subvolumes auch DOCKER enthalten. Über mehrere Pools entsteht kein gemeinsamer atomarer Zeitpunkt. Für v0.1 zunächst Schreibpause bis zur gesicherten konsistenten Kopie empfehlen. Anwendungen, Konfiguration, Datenbankstand und benötigte Versionsinformationen gemeinsam restaurieren. Ohne funktionsfähige Quellhardware müssen Standardwerkzeuge und externe Recovery-Informationen reichen.

## 5 · Aufträge, Wartung und Erweiterungen (§§ 15–19)

| Anforderung | Urteil | Begründung und Entwurf |
|---|---|---|
| Persistente Jobs, Fortschritt, erneute Abfrage | D | SQLite auf SYSTEM, ein schreibender Worker, kurze Transaktionen, eindeutige IDs. Wiederholte identische Anfragen deduplizieren. Fortschritt als Phase und nur bei belastbarer Quelle als Prozent. |
| Wartungsmodus, Parallelität und Wiederanlauf | K | [SQLite-Transaktionen](https://www.sqlite.org/atomiccommit.html) umfassen externe Werkzeuge nicht. Schrittabsicht vorher dauerhaft schreiben und Ergebnis danach verifizieren. Boot-Sperre muss schon vor Docker wirken. |
| Monitoring, Timer, Scrub, Backup, Logs und Reboots | E | systemd-Timer reichen zur Auslösung, alle kritischen Jobs nutzen dieselbe Sperre. [Ubuntu-Automatik](https://documentation.ubuntu.com/server/how-to/software/automatic-updates/) arbeitet mit eigenen Timern. Mit Paketpflege koordinieren, konkurrierende Starts verhindern und Reboots nur im sicheren Fenster erlauben. |
| Wenig eMMC-Schreiblast bei dauerhaften Zuständen | E | Zustandswechsel synchron sichern, Messwerte bündeln, Fortschritt drosseln, nur Änderungen und begrenzte Historie schreiben. Journalgröße begrenzen, Debuglogs standardmäßig aus. Dauerhaftigkeit nie für weniger Schreibzugriffe abschalten. |
| Zabbix Agent 2 | D | Bereinigte Statusdatei mit Zeitstempel und Leserechten oder fester [UserParameter](https://www.zabbix.com/documentation/current/en/manual/config/items/userparameters) ohne freie Argumente. Kein Zugriff auf Admin-Socket oder sudo. |
| ArtimesMaster | O | Bestehende fachliche Aufträge später wiederverwenden. Rollen, Mandanten, Freigaben und Transport bleiben offen. Kein Masterprotokoll in v0.1. |
| Gefahrloses Testen | D | Fixtures und simulierte Werkzeugantworten für Parser und Fehler. Später isolierte Wegwerf-VMs nur mit künstlichen Disk-Images, ohne Hostgeräte oder Kundendaten. USB-Brücken, Firmware und Stromwiederkehr erfordern gesondert freigegebene Laborhardware. |

**Zustände.** Ein Plan ist noch kein Auftrag. Nach gültigem submit folgt QUEUED → CHECKING → RUNNING → VERIFYING → RESTORING → SUCCEEDED. Ablehnung vor Eingriff führt zu REJECTED, verifiziert sicherer Fehler zu FAILED. Bei unklarem Teilergebnis oder Absturz zunächst RECOVERING, bei fehlendem sicheren Folgeschritt NEEDS_ADMIN mit aktiver Sperre. Wartung ist ein eigener dauerhafter Zustand. Vorher aktive Dienste und Schrittabsichten speichern. Bei vollem SYSTEM oder unlesbarer Datenbank keine neuen Eingriffe. Netzwerk, SSH und Diagnose erhalten. Stabile Fehlercodes, Phase, betroffene IDs und sichere nächste Schritte liefern. Keine rohen Prozessausgaben mit möglichen Geheimnissen.

## Offene Entscheidungen

- **Phase 1** ist für eine Ubuntu-Server-VM freigegeben. SSH-Tunnel, Bottle und Waitress, lokale Passwortwiederherstellung per CLI. Derzeit keine TLS-Schlüsselverteilung. Für späteren LAN-Betrieb [Caddy und DDNS](docs/netz.md) praktisch qualifizieren.
- **Vor Änderungen über das Web** Nachweis gegenüber dem Daemon und ggf. zusätzliche lokale Freigabe für destruktive Operationen entscheiden.
- **Vor Produktivbetrieb** Release-Vertrauen, Datenmigration und Rückfallgrenzen, DUP-Eignung, Reserve, Löschumfang, Backup- und Recovery-Ziele sowie die in der [Roadmap](ROADMAP.md) aufgeführten Betriebsparameter freigeben.

## Prüfprotokoll der Architekturänderung

Alle 13 Ausgangsdateien mit dem Stand vor der unterbrochenen Arbeit abgeglichen. In allen drei Verzeichnissen ergab die Git-Prüfung keinen Arbeitsbaum. Dokumentationsquellen zu Ubuntu, systemd, Linux-Sockets, Dateiumschaltung und Websicherheit ausgewertet. Lokale Dokumentprüfung auf UTF-8, Links, interne JSON-Beispiele, vollständige Übernahme der Inventar- und Speicheranforderungen sowie verbliebene Altverweise.

Bei der Architekturprüfung keine Installation, keine Linux-, Hardware-, Dienst-, TLS-, Anmelde-, Update-, Ausfall- oder Recovery-Tests. Die Bewertungen sind Analyseergebnisse. Weitere Prüfungen sind als Abnahmekriterien geplant.
