#!/bin/bash
# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
# Non-mutating checks on an already installed, designated Ubuntu lab VM.
set -euo pipefail
export PATH=/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin
[[ $EUID == 0 && $# == 1 && ( $1 == baseline || $1 == verify ) ]] || {
    echo "sudo bash tests/lab.sh baseline|verify" >&2
    exit 2
}
for service in artimes-rctrl artimes-web; do
    systemctl is-enabled --quiet "$service"
    systemctl is-active --quiet "$service"
done
web=$(systemctl show -p MainPID --value artimes-web)
daemon=$(systemctl show -p MainPID --value artimes-rctrl)
[[ $(stat -c %u "/proc/$web") == "$(id -u artimes-web)" && $(id -u artimes-web) != 0 ]]
[[ $(stat -c %u "/proc/$daemon") == 0 ]]
[[ -S /run/artimes/status.sock ]]
port=$(cat /etc/artimes/port)
listeners=$(ss -H -ltnp "sport = :$port")
[[ $listeners == *"127.0.0.1:$port "* && $listeners != *$'\n'* && $listeners == *"pid=$web,"* ]]
artimesctl status | /usr/bin/python3 -I -c '
import json,sys
report=json.load(sys.stdin)
assert report["root"]["size"] > 0
assert any(d["system"] for d in report["disks"]), "SYSTEM-Zuordnung prüfen"
print("Inventar vorhanden. Laufwerke:", len(report["disks"]))
'
/usr/bin/python3 -I - "$port" <<'PY'
import http.client,sys
port=int(sys.argv[1])
for path, statuses in [("/login", (200,)), ("/admin", (302,303))]:
    conn=http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET",path)
    assert conn.getresponse().status in statuses
    conn.close()
PY
digest=$(sha256sum /etc/artimes/port /etc/artimes/accounts.json | sha256sum | cut -d' ' -f1)
if [[ $1 == baseline ]]; then
    echo "Prüfsumme für den lokalen Vergleich aufbewahren: $digest"
else
    read -r -p "Lokale Vergleichsprüfsumme: " before
    [[ -n $before && $before == "$digest" ]] || { echo "Konfiguration verändert" >&2; exit 1; }
fi
echo "Dienst-, Socket- und Anmeldeprüfung bestanden."
