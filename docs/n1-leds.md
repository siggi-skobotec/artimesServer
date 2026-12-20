# LincStation N1 · Laufwerksanzeigen

**Experimentell und standardmäßig deaktiviert.** Der Installer liefert das Modul mit und legt keine Freigabedatei an. Ohne diese Datei öffnet Artimes keinen I²C-Bus. Der Betreiber hat die Funktion der sechs Laufwerksanzeigen am Testgerät bestätigt. Der zusätzliche USB-Kanal wurde bislang nur simuliert.

## Vor der Freigabe

Der [inoffizielle N1-Protokollbericht](https://codeberg.org/wertarbyte/lncstn-leds) beschreibt einen Controller an SMBus-Adresse `0x26`. Der Autor warnt vor möglichen Hardwareschäden bei abweichenden Platinen. DMI und die Adresse allein bestätigen den Chip nicht. Vor dem ersten Schreibzugriff Controller, Registerbelegung, Steckplatzreihenfolge und BIOS anhand der konkreten Platine oder Herstellerunterlagen prüfen. Bei Unsicherheit deaktiviert lassen. Keine zweite LED-Steuerung parallel betreiben.

Artimes prüft Hersteller, Produkt, Board, bestätigte BIOS-Version und den Intel-I801-Adapter an `0000:00:1f.4`. Die Linux-Busnummer darf sich ändern. Das Modul führt keinen Adressscan aus und erzwingt keinen Zugriff auf belegte Geräte.

| Frontanzeige | Physischer Anschluss im Beispiel |
|---|---|
| SATA 1 und 2 | Intel AHCI `00:17.0`, ata1 und ata2 |
| M.2 1 bis 4 | PCIe-Root-Ports `00:1c.4` bis `00:1c.7` |

Die gemeldete Bestückung M.2 1 und 3 passt zu den erkannten Ports .4 und .6. Linux-Gerätenummern, USB-Laufwerke, eMMC und manuelles Ausblenden im Browser beeinflussen die Zuordnung nicht.

## Einrichtung unter System

Als Administrator **System → LincStation N1 → Laufwerksanzeigen** öffnen. Unter **Steckplätze zuordnen** die Reihenfolge prüfen. Erst nach der Hardwareprüfung bestätigen und das ArtimesServer-Adminpasswort eingeben. Die Auswahl wird sofort übernommen und bei weiteren Starts geladen.

**Automatisch** verwendet die Laufwerkszustände. **Alle gesteuerten Laufwerks-LEDs ausschalten** schaltet auch eine zugeordnete USB-Anzeige aus. Betriebsanzeige und Lichtleiste bleiben unverändert. Nach dem Speichern den Status aktualisieren, um mögliche Busfehler zu sehen.

### Front-LED `<..>` für USB

Bei bereits aktiver LED-Steuerung übernimmt die siebte Frontanzeige nach dem Update automatisch das einzige USB-Laufwerk in einem BACKUP-Pool. Bei keinem oder mehreren passenden Poolmitgliedern bleibt sie dunkel. Unter **System** lässt sich stattdessen ein bestimmtes USB-Laufwerk oder **Ausschalten** wählen. Die Liste enthält eindeutig identifizierbare USB-Datenträger außer Systemlaufwerken. Größe und Modell helfen bei der Auswahl. Die Zuordnung bleibt bei einer Änderung des Linux-Gerätenamens erhalten.

Im Automatikmodus leuchtet die LED weiß. Sie blinkt mit 2 Hz, wenn das gewählte Laufwerk fehlt, die Zuordnung mehrdeutig wird oder SMART einen Fehler oder eine Warnung meldet. Bei fehlender SMART-Unterstützung zeigt Dauerlicht nur die Anwesenheit an. Die Netzwerkschnittstelle bleibt unverändert.

## Lokale Konfiguration

Beispiel für `/etc/artimes/n1-leds.json` im Besitz von root, Modus 0600. Die Liste nennt je LED den zugehörigen Anschluss in der Reihenfolge SATA 1, SATA 2, M.2 1 bis 4. Jeder Anschluss darf genau einmal vorkommen.

```json
{
  "enabled": false,
  "mode": "auto",
  "usb": "backup",
  "confirmed_bios": "LincStation_N1_A7FD1BED_202507301518",
  "led_order": ["sata1", "sata2", "m2_1", "m2_2", "m2_3", "m2_4"]
}
```

Erst nach der manuellen Prüfung `enabled` auf `true` setzen. Artimes liest die Datei beim Start von `artimes-rctrl.service`. Bei einem BIOS-Wechsel bleibt die Steuerung bis zur erneuten Bestätigung aus. Zum Abschalten die Datei entfernen oder `enabled` auf `false` setzen und den Dienst im Leerlauf neu starten. Das beendet die Schreibzugriffe. Der Controller kann den letzten Zustand beibehalten.

## Anzeige nach Freigabe

- Leer beim Start · aus
- Laufwerk vorhanden · weiß, auch bei fehlender SMART-Unterstützung
- SMART-Warnung, kritischer Zustand, Ausfall oder im Betrieb verschwundenes Laufwerk · weiß blinkend mit 2 Hz (250 ms an, 250 ms aus)

Die Anzeige übernimmt ungefähr alle 30 Sekunden die vorhandene Inventarprüfung. Längere SMART-Abfragen können die Aktualisierung verzögern. Bei einem Fehler während der Inventarabfrage bleibt die letzte Anzeige stehen. Ein Fehler am Bus beendet die LED-Steuerung und wird im Journal gemeldet. Die Anzeige ersetzt keine Überwachung des Btrfs-Verbunds.
