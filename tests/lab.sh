#!/bin/bash
# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
# Non-mutating checks on an already installed, designated Ubuntu lab VM.
set -euo pipefail
export PATH=/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin

# Require an explicit mode before reading any service or account metadata.
usage() {
    echo "sudo bash tests/lab.sh baseline|verify" >&2
    exit 2
}

[[ $EUID == 0 ]] || usage
[[ $# == 1 ]] || usage
case "$1" in
    baseline|verify) ;;
    *) usage ;;
esac

# Verify both startup at boot and current service state.
for service in artimes-rctrl artimes-web caddy; do
    systemctl is-enabled --quiet "$service"
    systemctl is-active --quiet "$service"
done

# Check process ownership independently of the unit definitions.
web=$(systemctl show -p MainPID --value artimes-web)
daemon=$(systemctl show -p MainPID --value artimes-rctrl)
[[ $(stat -c %u "/proc/$web") == "$(id -u artimes-web)" && $(id -u artimes-web) != 0 ]]
[[ $(stat -c %u "/proc/$daemon") == 0 ]]
[[ -S /run/artimes/status.sock ]]
[[ -S /run/artimes-web/http.sock ]]

# Only the reverse proxy should own the externally reachable listener.
proxy=$(systemctl show -p MainPID --value caddy)
[[ $(stat -c %u "/proc/$proxy") == "$(id -u caddy)" && $(id -u caddy) != 0 ]]
port=$(cat /etc/artimes/port)
listeners=$(ss -H -ltnp "sport = :$port")
[[ $listeners == *"pid=$proxy,"* && $listeners != *"pid=$web,"* ]]
[[ $listeners == *"*:$port "* || $listeners == *"0.0.0.0:$port "* || $listeners == *"[::]:$port "* ]]

# Validate the actual JSON contract without printing the inventory.
artimesctl status | /usr/bin/python3 -I -c '
import json,sys
report=json.load(sys.stdin)
assert report["root"]["size"] > 0
assert any(d["system"] for d in report["disks"]), "SYSTEM-Zuordnung prüfen"
print("Inventar vorhanden. Laufwerke:", len(report["disks"]))
'

# Verify local TLS trust and the anonymous redirect on the restricted page.
/usr/bin/python3 -I - "$port" <<'PY'
import http.client,ssl,sys
port=int(sys.argv[1])
context=ssl.create_default_context(cafile="/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt")
for path, statuses in [("/login", (200,)), ("/admin", (302,303))]:
    conn=http.client.HTTPSConnection("127.0.0.1", port, timeout=5, context=context)
    conn.request("GET",path)
    assert conn.getresponse().status in statuses
    conn.close()
PY

# Compare persistent files across repeated installations of the HTTPS version.
# Only the aggregate fingerprint is displayed. Keep it on the lab server.
settings=(
    /etc/artimes/port
    /etc/artimes/accounts.json
    /etc/artimes/domain
    /var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt
)
digest=$(sha256sum "${settings[@]}" | sha256sum | cut -d' ' -f1)

if [[ $1 == baseline ]]; then
    echo "Prüfsumme für den lokalen Vergleich aufbewahren: $digest"
else
    read -r -p "Lokale Vergleichsprüfsumme: " before
    if [[ $before != "$digest" ]]; then
        echo "Konfiguration verändert" >&2
        exit 1
    fi
fi
echo "Dienst-, Socket- und Anmeldeprüfung bestanden."
