# ArtimesServer v0.1 – Entwicklungsplan

Phase 1a–1e und die Speicherverwaltung in Phase 2 sind beauftragt. Spätere Schritte benötigen gesonderte Freigaben. Jede Zeile ist getrennt prüfbar. Umgebung, Version, Testdaten, Soll- und Ist-Ergebnis sowie Restfehler protokollieren. Kein Test mit Kundendaten.

## Phase 1 · Lesender Prototyp auf Ubuntu Server 26.04.x

Ziel ist die lokale Installation mit anschließender Browseransicht. Ausschließlich isolierte Linux-VM für Installations- und Integrationstests, echte lesende Inventarisierung, synthetische Daten nur in Tests, kein realer Zielserver und keine Datenträgeränderungen. Kein externes Repository und keine automatische Aktualisierung.

**Stand** · Implementierung vorhanden, [lokale Testergebnisse und offene praktische Abnahme](phase1.md). Die Tabelle nennt Abnahmekriterien, keine bereits erfolgte Ubuntu-Freigabe.

| Schritt | Umfang | Abnahme |
|---|---|---|
| 1a | Bash-Vorprüfung und Tests | Zuerst eine rein lesende Prüfung von OS, Serverprofil, Rechten, Werkzeugen, lokaler Quelle, Port und Fremdbestand. Automatisierte Positiv- und Negativfälle. Keine Paket-, Benutzer-, Datei-, Dienst- oder Netzwerkänderungen durch den Prüfmodus. |
| 1b | Lokale Laboreinrichtung | Aus festgelegtem lokalen Stand eine gemeinsame venv mit Ubuntu-Python einrichten. Fehlende Pakete kontrolliert behandeln. Benutzer und Verzeichnisse mit minimalen Rechten. Zweiter Lauf erhält Dateien und Identitäten. |
| 1c | Daemon und artimesctl | Realen Hardware-, SMART-, Verbund- und Speicherstatus über Unix-Socket liefern. Peer-UID und Dateirechte auf Linux testen. Unbekannte UID, Schreibversuch, fehlerhaftes JSON, Übergröße und Timeout sicher behandelt. Kein Netzwerklistener des Daemons. |
| 1d | Webdienst und Zugriff | Eigenes unprivilegiertes Konto. Individueller Erstzugang, direktes HTTPS über Caddy und lokale Zertifikate. USER sieht Übersicht, ADMIN zusätzlich Hardwaredetails, grafische Partitionen, Verbünde und Warnungen. Direkter USER-Aufruf einer ADMIN-Route gesperrt. Keine administrativen Änderungen möglich. |
| 1e | Zusammenführung und automatisierte Abnahme | install.sh richtet beide Python-Dienste und Caddy in frischer VM ein und nennt Adresse erst nach Funktionstest. CLI und Web liefern denselben Status. Web-Neustart unterbricht Daemon nicht. Daemon-Ausfall ergibt Diagnose. Boot ohne Produktivplatten erfolgreich. Ungültige Sitzung, CSRF, Portkonflikt, fehlende Quelle und erneute Ausführung getestet. |

Die lesenden Teile der Schritte 5–8 sind bereits Bestandteil von Phase 1. Dort folgen erweiterte Plattform- und Ausfalltests. Vor aktiver Speicherverwaltung in isolierter VM DUP mit single bei Anlage, Hinzufügen, Entfernen, 1→n→1, ENOSPC, Unterbrechung und Fehlern prüfen. Arbeitsreserven aus Messungen ableiten.

## Phase 2 · Neue Btrfs-Verbünde

Der [Abschlussbericht](phase2.md) beschreibt den implementierten Umfang aus den Schritten 6, 10 und 12, die Simulationen und die ausstehende VM-Abnahme. Maßgeblich sind eine GPT mit einer Datenpartition je Laufwerk, native Btrfs-Profile und Subvolumes pro Zweck. Die Übernahme vorhandener Verbünde, Migration und Erweiterung bleiben späteren Phasen vorbehalten.

## Spätere Abschnitte · jeweils gesondert freigeben

| Schritt | Umfang | Abnahme |
|---|---|---|
| 2 | Onlineinstallation und Recovery | Nach Verfügbarkeit autorisierter Quelle Download und Vertrauensprüfung testen. Fehlgeschlagener Abruf lässt aktiven Stand intakt. Reparatur ersetzt nur bestätigte eigene Teile. Konten, Konfiguration, Schlüssel und Pools bleiben identisch. |
| 3 | LAN- und Zugriffsschutz | Zertifikatserneuerung, Sitzungsablauf, Zugriffslimits, ADMIN-Recovery sowie IPv4-/IPv6-Bindung im Labor geprüft. Keine automatische öffentliche Freigabe. |
| 4 | Privilegiengrenze | Manipulierte Rolle, fremde ID, abgelaufene und wiederverwendete Freigabe sowie geänderter Plan scheitern im Daemon selbst. Bis dahin nur Lesekanal. |
| 5 | Hardwareerkennung | amd64- und arm64-Fixtures mit fehlenden Boarddaten liefern nachvollziehbare Werte. Server-Minimalprofil, Desktop, unbekannte Edition und HWE-Fall unterschieden. Keine Kernelbindung. |
| 6 | Datenträgerinventar und SYSTEM-Schutz | Testgraphen mit EFI, Swap, LUKS, LVM, md, Btrfs, ZFS-Signatur, eMMC und Mehrfachpfaden geprüft. Kein Systemträger auswählbar. Umbenennung, ID-Kollision und unbekannte Abhängigkeit sicher behandelt. |
| 7 | Gesundheit und Kapazität | SMART-, NVMe-, eMMC- und USB-Testdaten einschließlich Fehlern ergeben alle sechs Zustände. Warnung erreicht Pool. Fehlende Messwerte nie HEALTHY. Gemeinsamer Platz nur einmal gezählt. |
| 8 | Vollständige Browseransichten | USER- und ADMIN-Feldumfang, Aktualität, Tabellen, grafische Balken, Details und Fehleranzeigen geprüft. Manipulierte Gerätenamen bleiben Text. |
| 9 | Auftragsverwaltung | Simulierter Langläufer läuft nach Browserabbruch und Webdienst-Neustart weiter. Wiederholte ID erzeugt keinen zweiten Job. Status nach Neustart verfügbar. Timer und Bedienauftrag können keine konkurrierende kritische Aktion starten. |
| 10 | Wartung und Wiederanlauf | Testdienste geordnet gestoppt und nur zuvor aktive wieder gestartet. SSH und Diagnose bleiben erreichbar. Abbruch an jeder Phasengrenze, volle Zustandsplatte und unklarer Istzustand führen zu sicherer Sperre ohne Wiederholung. |
| 11 | Speicherassistent nur als Planung | Erstellen, Zuordnen, Rollenwahl, Erweiterung, Entfernen, Ersatz, Namen, Registrierung und Löschung ergeben nachvollziehbare Pläne oder konkrete Sperrgründe. Gerätewechsel, abgelaufene Bestätigung und Fremdsignatur verhindern Ausführung. |
| 12 | Btrfs-Neuanlage und Zuordnung im Labor | Ausschließlich künstliche ganze VM-Geräte. Ein Gerät und zwei ungleiche Geräte mit freigegebenen Profilen geprüft. Gemeinsame und getrennte Rollen nach Neustart korrekt. Bestehende Signaturen ohne Einzelbestätigung unangetastet. |
| 13 | Pooländerungen im Labor | Hinzufügen, Profilwechsel, Entfernen, Ersatz lesbarer Quelle und explizite Löschung einzeln geprüft. ENOSPC, fehlendes Mitglied, Zugriff und Abbruch blockieren unsichere Fortsetzung. Prüfsummen erhaltener Testdaten stimmen. |
| 14 | USB-Wechselmedien | Mehrere Medien bleiben getrennt registriert. Start mit abgezogenem Medium, Hotplug, Ereignisverlust, UUID-Klon und interne Platte geprüft. Kein unbekanntes Medium automatisch genutzt. Echte USB/UAS-Brücken später im Labor bestätigen. |
| 15 | Docker und Mount-Schutz | Engine, containerd, Socket und Compose bei fehlendem, falschem oder schreibgeschütztem Pool sowie Wartung gesperrt. Pull, Build, Testcontainer, Neustart und Mountverlust hinterlassen keine produktiven Daten auf SYSTEM. |
| 16 | Gemeinsames Selbstupdate | Daemon, Web, CLI, Installer und Updater wechseln zusammen. Fehlendes Netz, falsche Freigabe, aktiver Job, Stromausfall und defekter Dienst getestet. Vor produktiver Automatik zusätzlich Signaturen und Schlüsselwechsel prüfen. |
| 17 | Autonome Pflege | Timer, Scrub, Füllstand, Sicherheitsupdates und kontrollierter Neustart kollidieren nicht. Kein Releasewechsel. Logvolumen und Schreiblast gemessen. Lesender Monitoringzugang kann keine Aufträge auslösen. |
| 18 | Backup nach Strategieentscheidung | Pro USB-Medium eigenes ext4 und Restic-Repository. Automatische Sicherung mit konsistentem Testdatenbestand. Beide Recovery-Zugänge unabhängig auf fremdem Rechner ohne Artimes geprüft. Datenbank und Dateien gemeinsam nutzbar. |
| 19 | Ausfalltests und Plattformfreigabe | VM-Stromverlust vor und nach jedem kritischen Übergang, Netzwerkverlust und Ausfall aller Produktivgeräte geprüft. Danach mit gesonderter Freigabe N1 und ARM64-Laborgerät einschließlich Firmware-Wiederanlauf, regulärem Kernel und HWE soweit verfügbar prüfen. Keine offene Datengefährdung. |

## Entscheidungen vor den jeweiligen Schritten

- **Vor 2–4** Serverprofil, lokale Testquelle und ADMIN-Wiederherstellung praktisch bestätigen. IPv4-/IPv6-Zugriff, lokale Zertifikatskette und Domainprüfung testen. Unabhängige Freigabe gegenüber dem Daemon festlegen.
- **Vor 10–13** akzeptiertes single-Risiko dokumentieren. DUP-Testergebnisse, Mindestreserve, Löschumfang und erforderlichen Backupnachweis einschließlich leerer Erstinstallation freigeben. Solange Sicherungen fehlen, Änderungen ausschließlich an wegwerfbaren Testdaten.
- **Vor 15–17** Docker-Paketquelle und Speichertechnik, Update-Schlüsselwechsel, Wartungsfenster, Warnschwellen und Schreibbudget festlegen.
- **Vor 18–19** Backupintervalle, zulässige Ausfallzeit, Schlüsselverwahrung, externe Kopien und reale Hardware-Testmatrix freigeben. Vor Kundeneinsatz Wiederherstellung zwingend nachweisen.

ArtimesMaster, Serienimage, konkrete Anwendungsinstallation und spätere LTS-Migration werden separat geplant. Keine Veröffentlichung oder Lizenzentscheidung mit diesen Schritten verbinden.

Spätere Produktionsfreigabe nur nach [Netz- und Domainprüfung](netz.md). Kein App-Shop, Master, Serienimage oder automatischer Rollback in Phase 1.
