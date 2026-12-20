# Fremdsoftware und Lizenzprüfung · ArtimesServer v0.1

Prüfstand 12. Dezember 2026 für die Veröffentlichung der eigenen Quellen unter [GPL-3.0-or-later](../NOTICE). Das Quellpaket enthält keine Wheels, virtuellen Umgebungen oder Ubuntu-Pakete. Für die verwendeten Python-Laufzeitpakete ist kein offensichtlicher Konflikt mit GPLv3 erkennbar. Diese Einschätzung bezieht sich auf die angegebenen Versionen und ihre aktuelle Verwendung. Die Lizenztexte der Fremdsoftware bleiben maßgeblich.

## Direkte und indirekte Python-Abhängigkeiten

Geprüft wurden [requirements.txt](../src/requirements.txt), Python-Importe einschließlich der Tests, Systemaufrufe und die METADATA-, Lizenz- und Quelldateien der eingesetzten Wheels. Beide Wheel-Hashes stimmen mit den Projektvorgaben und den öffentlichen PyPI-Metadaten überein. Originaltexte aus den Wheels folgen unten.

| Herkunft | Lizenz und Funktion | Bei Weitergabe beachten |
|---|---|---|
| [Bottle 0.13.5](https://pypi.org/project/bottle/0.13.5/), Marcel Hellkamp | MIT, GPLv3-kompatibel. Webrouting und SimpleTemplate. | Copyright und vollständige Erlaubnis einschließlich Haftungsausschluss bei Kopien oder wesentlichen Teilen erhalten. |
| [Waitress 3.0.2](https://pypi.org/project/waitress/3.0.2/), Zope Foundation and Contributors, gepflegt vom Pylons Project | [ZPL-2.1](https://opensource.org/license/zpl-2-1), GPL-kompatibel. WSGI-Server. | Originalhinweise, Bedingungen und Haftungsausschluss in Quellen erhalten, bei Binärweitergabe in Begleitmaterial wiedergeben. Änderungen je Datei mit Datum hervorheben. Keine Werbe- oder Markenrechte ableiten. |
| waitress/wasyncore.py, Sam Rushing | Eigene permissive Erlaubnis im Modul. Kein erkennbarer Zwang zu abweichender Lizenzierung. Keine ungeprüfte SPDX-Zuordnung. | Copyright in allen Kopien, Copyright und Erlaubnis in der Begleitdokumentation behalten. Namen ohne schriftliche Zustimmung nicht werblich für die Verteilung verwenden. |
| Eingebettete Multipart-Verarbeitung in bottle.py | Der Quellkommentar nennt [multipart](https://github.com/defnull/multipart) als Grundlage. MIT-Projekt, kein zusätzlich erforderliches Paket. | Hinweise im Bottle-Quelltext erhalten. Für isolierte Weiterverwendung des Ausschnitts die genaue Ursprungsversion gesondert klären. |

Bottle deklariert keine weiteren benötigten Pakete. Waitress nennt Sphinx, docutils und pylons-sphinx-themes für sein Dokumentations-Extra sowie pytest, pytest-cov und coverage für sein Test-Extra. Keines dieser Extras wird angefordert. Es gibt damit keine weiteren verpflichtenden transitiven PyPI-Laufzeitpakete. Bottle enthält optionale Server- und Templateadapter und kann vorhandenes ujson bevorzugen. ArtimesServer installiert sie nicht. Zusätzliche Pakete in abweichenden Umgebungen separat prüfen. Keine externen Browserbibliotheken, Schriftdateien oder eingebetteten Bildpakete.

## Laufzeit, Installations- und Systemwerkzeuge

ArtimesServer nutzt Ubuntu-Werkzeuge über normale Prozessaufrufe, Dateischnittstellen, Dienste und deren Text- oder JSON-Ausgaben. Die Einordnung als eigenständige Werkzeuge beruht auf ihrer konkreten Verwendung, siehe [GNU zur Abgrenzung von Programmen](https://www.gnu.org/licenses/gpl-faq.html#MereAggregation). Keine dieser Fremdkomponenten wird durch den Lizenzhinweis von ArtimesServer umgewidmet.

| Gruppe | Lizenzlage und Ergebnis für diesen Lieferumfang |
|---|---|
| [CPython und Standardbibliothek](https://docs.python.org/3/license.html) einschließlich venv, unittest, socketserver, wsgiref, hashlib und JSON | Aktuelles Ubuntu-Python unter PSF-Lizenz und historischen Zusatzhinweisen. GPL-kompatible aktuelle Laufzeit. Bei Mitlieferung vollständiges Python-Lizenzdokument samt Modulhinweisen und ggf. Änderungsangaben übernehmen. |
| [OpenSSL](https://openssl-library.org/source/license/) über Python für scrypt und HTTPS-Werkzeuge, native Bibliotheken wie glibc | OpenSSL ab 3.0 unter Apache-2.0, kompatibel mit GPLv3. glibc überwiegend LGPL-2.1-or-later. Bei Bündelung Versionsstand, NOTICE, Lizenzkopien, Quell- und Austauschpflichten prüfen. |
| [pip](https://github.com/pypa/pip/blob/main/LICENSE.txt), mit Ubuntu-Python bereitgestellte venv- und Wheel-Werkzeuge | pip unter MIT mit [eingebetteten Bibliotheken](https://pip.pypa.io/en/stable/development/vendoring-policy/) unter eigenen Lizenzen. Bei Weitergabe konkretes pip-Paket einschließlich seiner Lizenzdateien prüfen. |
| [Linux](https://github.com/torvalds/linux/blob/master/LICENSES/exceptions/Linux-syscall-note), [systemd](https://github.com/systemd/systemd), systemctl, SSH/OpenSSH, sudo | Linux GPL-2.0-only mit Linux-syscall-note, systemd überwiegend LGPL-2.1-or-later, OpenSSH und sudo mit mehreren überwiegend permissiven Lizenzen. Reguläre Benutzerschnittstellen und eigenständige Dienste. Mitgelieferte Units sind eigener Projektcode. |
| Bash, /bin/sh, coreutils (u. a. install, stat, sha256sum, id, mv), grep, diffutils (cmp), getent, useradd, ss | Bash und genannte GNU-Werkzeuge überwiegend GPL-3.0-or-later, /bin/sh je nach Implementierung, getent aus glibc, useradd aus shadow, ss aus iproute2 mit eigenen GPL- bzw. weiteren Dateilizenzen. Separate Aufrufe. |
| [util-linux](https://github.com/util-linux/util-linux/blob/master/README.licensing) mit lsblk und flock, [smartmontools](https://github.com/smartmontools/smartmontools) mit smartctl | util-linux umfasst mehrere Lizenzen, u. a. GPL, LGPL und BSD. smartmontools überwiegend GPL-2.0-or-later. Kein Einbinden der Binärprogramme in die Quellen. |
| [Caddy](https://github.com/caddyserver/caddy/blob/v2.6.2/LICENSE), OpenSSL und iproute2 (ip) | Separates [Ubuntu-Paket](https://packages.ubuntu.com/en/resolute/caddy) für den HTTPS-Proxy. Caddy unter Apache-2.0, kompatibel mit GPLv3. Kein mitgeliefertes Binary. Bei Bündelung Lizenz, ggf. NOTICE, eingebettete Go-Abhängigkeiten und Ubuntu-Begleitpakete einschließlich NSS-Werkzeugen prüfen. OpenSSL dient auch der Fingerabdruckanzeige, ip der Adressermittlung. |
| [Git](https://github.com/git/git/blob/master/COPYING), apt-get, dpkg-query, ca-certificates, ggf. wget | Git im Kern GPLv2, apt und dpkg aus der GPL-Familie, wget GPLv3 oder später. Zertifikatsbestand und Werkzeuge mit gesonderten Lizenzhinweisen. Keine Mitlieferung. |

## Ergänzung für Phase 2

Die Speicherverwaltung ruft eigenständige Ubuntu-Werkzeuge auf. [btrfs-progs](https://github.com/kdave/btrfs-progs/blob/master/COPYING) stellt `mkfs.btrfs` und `btrfs` bereit. Das Projekt führt den GPLv2-Lizenztext. Für `sfdisk` aus fdisk, `blkid`, `findmnt`, `findfs`, mount und umount gelten die komponentenspezifischen Hinweise von [util-linux](https://github.com/util-linux/util-linux/blob/master/README.licensing). `chattr` stammt aus [e2fsprogs](https://github.com/tytso/e2fsprogs/blob/master/NOTICE), `udevadm` und `systemd-escape` aus dem systemd-Umfeld. Keine dieser Binärdateien wird im Repository mitgeliefert oder in ArtimesServer eingebunden. Keine zusätzliche PyPI-Abhängigkeit. Die genaue Paketauflösung und die zugehörigen Lizenzdateien der installierten Ubuntu-Version müssen bei einer Image-Auslieferung erfasst werden.

## Docker und Serverpakete · Ergänzung vom 13. Dezember 2026

Die eigenen Quellen enthalten das [Manifest](../packages/nextcloud/nextcloud.json) und Steuerlogik. APT, Registry und Nextcloud-App-Store liefern externe Software erst beim Betrieb. Keine neuen Python-Laufzeitpakete. Die folgende Einordnung betrifft die Hauptprojekte, ohne pauschale Lizenzzuordnung für ganze Images.

| Komponente | Herkunft und Hinweise |
|---|---|
| Restic 0.20.0 | [Projektlizenz BSD-2-Clause](https://github.com/restic/restic/blob/v0.20.0/LICENSE), Copyright (c) 2014 Alexander Neumann. Bei Weitergabe Urhebervermerk, Bedingungen und Haftungsausschluss beifügen. Das [Herstellerimage](https://hub.docker.com/r/restic/restic/tags) wird separat geladen. [Alpine, OpenSSH, FUSE, jq und weitere Bestandteile](https://github.com/restic/restic/blob/v0.20.0/docker/Dockerfile) sowie Go-Abhängigkeiten je Image-Digest gesondert prüfen. |
| Docker Engine, CLI, Compose und containerd | [Moby](https://github.com/moby/moby), [CLI](https://github.com/docker/cli), [Compose](https://github.com/docker/compose) und [containerd](https://github.com/containerd/containerd) unter Apache-2.0. Bei Weitergabe Lizenz, einschlägige NOTICE-Angaben und Änderungshinweise beachten. Eingebettete Laufzeitwerkzeuge separat prüfen. |
| Hostwerkzeuge | [curl](https://curl.se/docs/copyright.html) mit eigenem Lizenz- und Urheberhinweis, [GnuPG](https://gnupg.org/) mit GPL-Komponenten, [Zstandard](https://github.com/facebook/zstd) unter BSD oder GPLv2. Maßgeblich sind die jeweiligen Paketdateien und Bibliotheken. |
| Nextcloud, Cron und HaRP | [Nextcloud Server](https://github.com/nextcloud/server) und [HaRP](https://github.com/nextcloud/HaRP) mit AGPLv3. Bei Änderungen insbesondere Quellzugang für Netzwerknutzer prüfen. [Office-Anbindung](https://github.com/nextcloud/richdocuments), [AppAPI](https://github.com/nextcloud/app_api), weitere Apps und enthaltene Proxyprogramme je Version separat erfassen. |
| MariaDB | [Server](https://github.com/MariaDB/server) unter GPL-2.0-only. Eigenständiger Prozess über SQL. Keinen GPLv2-only-Code in die eigenen GPLv3-Quellen übernehmen. Clientprogramme und Bibliotheken separat prüfen. |
| Redis | [Redis 8](https://redis.io/legal/licenses/) bietet AGPLv3 neben RSALv2 und SSPLv1. Für die Open-Source-Bewertung wird die AGPLv3-Option zugrunde gelegt. Module und konkrete Version verifizieren. |
| Collabora CODE | [Herstellerimage](https://hub.docker.com/r/collabora/code) und [Projekt](https://github.com/CollaboraOnline/online). Lizenzumfang des konkreten Builds einschließlich Office-Bibliotheken, Schriften, Wörterbüchern und Markenrechten ist offen. |

Eine vollständige Prüfung aller transitiven Komponenten ist **offen**. Vor Weitergabe pro Architektur die realen APT-Versionen, App-Versionen und Image-Digests dokumentieren, eine Stückliste (SBOM) einschließlich Basisimages, Systembibliotheken und eingebetteter Module erstellen und gegen Lizenztexte und Quellangebote prüfen. Das Repository erteilt keine Freigabe zur Weiterverteilung unprüfter Fremdimages.

## Grenzen und mögliche Konflikte

GPL-2.0-only und GPLv3 sind bei Zusammenführung zu einem einheitlichen Werk ohne Ausnahme grundsätzlich inkompatibel. Bei geänderter Integration, statischer Verknüpfung oder Einbettung erneut bewerten. Der Interpreter, das Ubuntu-Paketset und die rekursiven Abhängigkeiten der Systempakete hängen von Architektur, Point Release, Paketquellen und bereits installiertem Bestand ab. Es lag kein installierter Ubuntu-Zielbestand vor. Eine vollständige versionsgenaue Prüfung aller Systembibliotheken und deren transitiver Komponenten ist deshalb offen.

Vor einer Image- oder Geräteauslieferung die tatsächlich installierten Pakete und Versionen einschließlich indirekter Bibliotheken inventarisieren, die Paketdateien unter `/usr/share/doc/*/copyright` sowie Python-Metadaten, eingebettete Abhängigkeiten und Firmware prüfen. Passende Quellen, Lizenz- und Änderungshinweise sowie gegebenenfalls Installationsinformationen nach [GPLv3 § 6](https://www.gnu.org/licenses/gpl-3.0.html#section6) bereitstellen. Quellarchiv und diese Übersicht allein decken eine Geräteauslieferung nicht ab. Zabbix vor der Integration prüfen. Die optionale DDNS-Funktion verwendet die Python-Standardbibliothek und bestehende Systemwerkzeuge. [Joker.com und Google Public DNS](netz.md#ddns-für-nextcloud) sind externe Dienste. Es wird kein zusätzlicher DDNS-Client ausgeliefert.

## Ausschließlich lokale Prüfumgebung

Die nicht mitgelieferten Parser [tree-sitter 0.27.0](https://pypi.org/project/tree-sitter/0.27.0/) (Copyright (c) 2019 Max Brunsfeld, GitHub) und [tree-sitter-bash 0.25.1](https://pypi.org/project/tree-sitter-bash/0.25.1/) (Copyright (c) 2017 Max Brunsfeld) enthalten MIT-Lizenztexte. Bei Weitergabe Copyright und Erlaubnis erhalten. Ihre optionalen Extras gehören nicht zur Anwendung. Ein älteres Bottle-0.13.4-Wheel im lokalen Testcache ist kein Bestandteil der Installation. Entwicklungswerkzeuge und automatisch erzeugte Starter bleiben außerhalb der Veröffentlichung.

## Unveränderte Hinweise aus den Laufzeitpaketen

### Bottle · LICENSE

```text
Copyright (c) 2009-2024, Marcel Hellkamp.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

### Waitress · Urhebervermerke der Zope-Module

Gleichlautende Angaben sind hier einmal aufgeführt. Die Dateien in der Originaldistribution behalten ihre vollständigen Kopfzeilen.

```text
# Copyright (c) 2001, 2002 Zope Foundation and Contributors.
# Copyright (c) 2001-2004 Zope Foundation and Contributors.
# Copyright (c) 2001-2005 Zope Foundation and Contributors.
# Copyright (c) 2002 Zope Foundation and Contributors.
# Copyright (c) 2004 Zope Foundation and Contributors.
# Copyright (c) 2013 Zope Foundation and Contributors.
```

### Waitress · LICENSE.txt

```text
Zope Public License (ZPL) Version 2.1

A copyright notice accompanies this license document that identifies the
copyright holders.

This license has been certified as open source. It has also been designated as
GPL compatible by the Free Software Foundation (FSF).

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions in source code must retain the accompanying copyright
notice, this list of conditions, and the following disclaimer.

2. Redistributions in binary form must reproduce the accompanying copyright
notice, this list of conditions, and the following disclaimer in the
documentation and/or other materials provided with the distribution.

3. Names of the copyright holders must not be used to endorse or promote
products derived from this software without prior written permission from the
copyright holders.

4. The right to distribute this software or to use it for any purpose does not
give you the right to use Servicemarks (sm) or Trademarks (tm) of the
copyright
holders. Use of them is covered by separate agreement with the copyright
holders.

5. If any files are modified, you must cause the modified files to carry
prominent notices stating that you changed the files and the date of any
change.

Disclaimer

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS ``AS IS'' AND ANY EXPRESSED
OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES
OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO
EVENT SHALL THE COPYRIGHT HOLDERS BE LIABLE FOR ANY DIRECT, INDIRECT,
INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE,
EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

### Waitress · Sonderhinweis aus wasyncore.py

```text
# ======================================================================
# Copyright 1996 by Sam Rushing
#
#                         All Rights Reserved
#
# Permission to use, copy, modify, and distribute this software and
# its documentation for any purpose and without fee is hereby
# granted, provided that the above copyright notice appear in all
# copies and that both that copyright notice and this permission
# notice appear in supporting documentation, and that the name of Sam
# Rushing not be used in advertising or publicity pertaining to
# distribution of the software without specific, written prior
# permission.
#
# SAM RUSHING DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS SOFTWARE,
# INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS, IN
# NO EVENT SHALL SAM RUSHING BE LIABLE FOR ANY SPECIAL, INDIRECT OR
# CONSEQUENTIAL DAMAGES OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS
# OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT,
# NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN
# CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
# ======================================================================
```

## Funktionsüberwachung

Der Monitor verwendet die bestehende Python-Standardbibliothek und die vorhandenen Systemprogramme. Das mitgelieferte Skript `health.php` läuft im vorhandenen Nextcloud-Image mit dessen PHP-CLI, cURL, PDO MySQL, phpredis und Coreutils. Die SQL-Archivprüfung nutzt zusätzlich `wc` aus den vorhandenen GNU Coreutils. Dieser Stand übernimmt weder diese Binärdateien noch neue Bibliotheken ins Repository. Für Images und Systempakete gelten weiterhin die jeweiligen Lizenzhinweise der Anbieter.

## LincStation N1

Die experimentelle [Laufwerksanzeige](n1-leds.md) verwendet die Linux-Schnittstelle [i2c-dev](https://docs.kernel.org/i2c/dev-interface.html). Technische Referenz für SMBus-Adresse, Kanalbelegung und Mindestabstand der Zugriffe ist [wertarbyte/lncstn-leds](https://codeberg.org/wertarbyte/lncstn-leds) ([GPLv3](https://codeberg.org/wertarbyte/lncstn-leds/src/branch/master/LICENSE)). Artimes enthält eine eigene Python-Implementierung. Das Rust-Programm wird weder installiert noch mitgeliefert.
