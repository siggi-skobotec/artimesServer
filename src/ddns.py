# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Joker DynDNS2 for the installed cloud. Only the systemd worker uses IP sockets."""

from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPSConnection, HTTPException
from ipaddress import ip_address, ip_interface
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import time
from urllib.parse import urlencode

from https_config import domain_name, eligible, interface_hosts
from storage import StorageError, atomic

CONFIG = Path("/etc/artimes/ddns.json")
RESULT = Path("/var/lib/artimes-ddns/result.json")
ROUTE = Path("/run/artimes-publish/nextcloud.caddy")
TYPES = {"A": 4, "AAAA": 6}
POLL_SECONDS = 300
INTERVALS = (5, 10, 15, 30, 60)
SERVICE = "artimes-ddns.service"


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")


def load(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_bytes())


def read_result(path: Path) -> dict:
    """A lower-privileged worker owns this file. Never follow a link as root."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        return {}
    with os.fdopen(fd, "rb") as stream:
        try:
            data = json.loads(stream.read(16384))
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}


def cloud_name(cloud: dict) -> str:
    """Never use a browser-supplied hostname for an update or a TLS probe."""
    name = cloud.get("domain", "")
    if not cloud.get("installed") or name.endswith((".home.arpa", ".internal")):
        return ""
    return domain_name(name)


def save_config(name: str, fields: dict, old: dict) -> dict:
    if not name or fields.get("domain") != name:
        raise StorageError("[AS-2301] Öffentliche Nextcloud-Domain fehlt oder wurde geändert.")
    families = [kind for kind in TYPES if fields.get(kind) is True]
    interval = str(fields.get("interval"))
    if not families or interval not in {str(n) for n in INTERVALS}:
        raise StorageError("[AS-2302] A und/oder AAAA sowie gültiges Prüfintervall wählen.")
    login = fields.get("login")
    if not login and old.get("domain") == name:
        login = old.get("login")
    password = fields.get("token")
    # Retain a blank password only for the exact same host and login.
    if not password and old.get("domain") == name and old.get("login") == login:
        password = old.get("token")
    for value in (login, password):
        if not isinstance(value, str) or not 1 <= len(value) <= 256 or not value.isascii() or not value.isprintable():
            raise StorageError("[AS-2303] Gesonderte Joker-DynDNS-Zugangsdaten eingeben.")
    if ":" in login or password == fields.get("password"):
        raise StorageError("[AS-2303] Gesonderte Joker-DynDNS-Zugangsdaten eingeben.")
    return dict(domain=name, families=families, interval=int(interval), login=login,
                token=password, revision=secrets.token_hex(16), created=int(time.time()))


def control(directory: Path, fields: dict) -> dict:
    """Called under the daemon's DDNS lock after authorization."""
    action = fields.get("action")
    if action == "tick" and not CONFIG.exists():
        return {}
    config = load(CONFIG)
    cloud = load(directory / "packages.json").get("nextcloud", {})
    name = cloud_name(cloud)
    if action in ("disable", "save"):
        new = save_config(name, fields, config) if action == "save" else {}
        # Wait for an old job to stop before replacing credentials or disabling.
        systemctl("stop", SERVICE)
        if not new:
            CONFIG.unlink(missing_ok=True)
            return {}
        atomic(CONFIG, json.dumps(new).encode())
        config = new
    bound = bool(name and config.get("domain") == name)
    result = read_result(RESULT) if bound else {}
    if result.get("revision") != config.get("revision"):
        result = {}
    # DNS must recover even before the volatile Caddy route returns after
    # boot. An explicit stop or changed package identity still pauses writes.
    published = False
    if bound:
        try:
            with ROUTE.open(encoding="utf-8") as route:
                published = route.readline().strip() == "https://" + name + " {"
        except OSError:
            pass
    active = bound and cloud.get("desired", published) is True
    if action == "status":
        # A failed first run has no next check timestamp yet.
        due = result.get("next", config.get("created", 0))
        overdue = bool(active and time.time() > due + 120)
        if overdue or not active:
            # Never display a historic match as a fresh observation.
            result["ready"] = False
            for row in result.get("records",{}).values():
                row.update(state="unknown",match=False,message="Veraltet · keine aktuelle Prüfung")
            if not result.get("records"):
                result = {}
        result.pop("revision", None)
        return dict(domain=name, enabled=bool(config), bound=bound, active=active, published=published,
                    intervals=INTERVALS,
                    interval=max(5,config["interval"]) if bound else 5,
                    families=config["families"] if bound else ["A"], result=result,
                    overdue=overdue)
    if active and (action != "tick" or time.time() >= result.get("next", 0)):
        systemctl("start", "--no-block", SERVICE)
        return {"started":True}
    return {}


def systemctl(*args: str) -> None:
    try:
        subprocess.run(["systemctl", *args], check=True, timeout=15, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        raise StorageError("[AS-2305] DDNS-Dienst nicht verfügbar. systemctl status artimes-ddns prüfen.") from None


def https(host: str, path: str, auth=None) -> str:
    """Fixed endpoints with normal TLS verification. Never follow redirects."""
    headers = {"User-Agent": "ArtimesServer/0.1"}
    if auth:
        encoded = b64encode((auth["login"] + ":" + auth["token"]).encode()).decode()
        headers["Authorization"] = "Basic " + encoded
    conn = HTTPSConnection(host, timeout=8, context=ssl.create_default_context())
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        if response.status == 401 and auth:
            return "badauth"
        if response.status != 200:
            raise OSError("HTTP")
        return response.read(32768).decode().strip()
    finally:
        conn.close()


def public_ip(version: int) -> str:
    """NAT can hide IPv4. For IPv6 publish only a stable address of this host."""
    address = ip_address(https(f"ipv{version}.svc.joker.com", "/nic/myip"))
    if address.version != version or not address.is_global or address.is_multicast:
        raise ValueError("address")
    if version == 4:
        return str(address)

    # Privacy extensions often select a temporary outbound address. Require
    # either the exact stable IP or a unique permanent peer on the same prefix.
    raw = subprocess.check_output(["ip", "-j", "-d", "-6", "address", "show", "up", "scope", "global"],
                                  timeout=5, stderr=subprocess.DEVNULL)
    candidates = set()
    for link in json.loads(raw):
        if not eligible(link):
            continue
        for info in link.get("addr_info", []):
            if not interface_hosts({"addr_info":[info]}):
                continue
            if not info.get("local") or info.get("preferred_life_time") == 0:
                continue
            if any(info.get(k) for k in ("temporary", "tentative", "deprecated", "dadfailed")):
                continue
            interface = ip_interface(f"{info['local']}/{int(info['prefixlen'])}")
            if interface.ip == address:
                return str(address)
            if interface.ip.is_global and interface.network.prefixlen >= 64 and address in interface.network:
                candidates.add(str(interface.ip))
    if len(candidates) != 1:
        raise ValueError("ambiguous IPv6")
    return candidates.pop()


class Addresses(list):
    """Preserve list comparisons while carrying the recursive resolver TTL."""
    ttl = None


def resolve(name: str, kind: str) -> list:
    """Query public DNS over HTTPS so local split DNS cannot mask a stale record."""
    query = urlencode(dict(name=name, type=kind, edns_client_subnet="0.0.0.0/0"))
    data = json.loads(https("dns.google", "/resolve?" + query))
    if data["Status"] not in (0, 3) or data.get("TC"):
        raise ValueError("DNS")
    addresses = set()
    ttl = []
    for row in data.get("Answer", []):
        if row["type"] == 5:
            raise ValueError("CNAME")
        if row["type"] == (1 if kind == "A" else 28):
            address = ip_address(row["data"])
            if address.version != TYPES[kind]:
                raise ValueError()
            addresses.add(str(address))
            if "TTL" in row:
                ttl.append(int(row["TTL"]))
    result = Addresses(sorted(addresses))
    result.ttl = min(ttl, default=None)
    return result


def certificate(name: str) -> dict:
    """Check the actual certificate Caddy serves for this SNI on loopback.
    The system trust store checks name, chain and validity. This does not
    test the router or the public reachability of the server.
    """
    try:
        context = ssl.create_default_context()
        with socket.create_connection(("127.0.0.1", 443), timeout=5) as conn:
            with context.wrap_socket(conn, server_hostname=name) as tls:
                cert = tls.getpeercert()
        expires = ssl.cert_time_to_seconds(cert["notAfter"])
        issuer = dict(pair for group in cert["issuer"] for pair in group).get("organizationName", "")
        return dict(trusted=True, issuer=issuer, expiry=datetime.fromtimestamp(expires, timezone.utc).strftime("%d.%m.%Y"),
                    soon=expires - time.time() < 14 * 86400)
    except ssl.SSLCertVerificationError:
        return dict(trusted=False, error="Lokales oder ungültiges Zertifikat. DNS und TCP 443 prüfen.")
    except (OSError, ValueError, KeyError):
        return dict(trusted=False, error="Caddy auf TCP 443 noch nicht erreichbar.")


def inspect_record(config: dict, kind: str, old: dict, now: int, *, read_only=False) -> dict:
    """A provider acknowledgement is never a successful public DNS check."""
    enabled = kind in config["families"]
    row = dict(selected=enabled, dns=[], ip="", match=False, message="",
               updated=old.get("updated", ""), changed=old.get("changed", ""),
               previous=old.get("previous", ""), failures=old.get("failures", 0),
               retry=old.get("retry", 0))
    for key in ("attempt", "confirmed", "matched", "detected", "provider", "pending_until", "mismatch"):
        row[key] = old.get(key)
    row["state"] = "warning"
    try:
        row["dns"] = resolve(config["domain"], kind)
        row["ttl"] = getattr(row["dns"], "ttl", None)
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        row["message"] = "[AS-2306] Öffentliche DNS-Abfrage fehlgeschlagen. CNAME und DNS prüfen."
        return row
    if not enabled:
        row["match"] = not row["dns"]
        row["state"] = "disabled" if row["match"] else "error"
        row["message"] = "Nicht aktiv" if row["match"] else "Noch veröffentlicht. Eintrag bei Joker prüfen."
        return row
    try:
        address = public_ip(TYPES[kind])
    except (OSError, HTTPException, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        row["message"] = "[AS-2307] Keine geeignete öffentliche Adresse ermittelt. Keine Änderung."
        return row
    if row["previous"] and address != row["previous"]:
        row["changed"] = stamp()
        row.update(retry=0, failures=0, mismatch=None, pending_until=None)
    row.update(ip=address, previous=address, detected=now)
    if row["dns"] == [address]:
        row.update(match=True, state="current", matched=now, mismatch=None, pending_until=None, message="Stimmt überein", failures=0, retry=0)
        return row
    row["mismatch"] = row["mismatch"] or now
    row["state"] = "error"
    if len(row["dns"]) > 1:
        row["message"] = "[AS-2308] Mehrere Zieladressen vorhanden. Einträge bei Joker prüfen."
        return row
    if read_only:
        row["message"] = "DNS weicht von der Zieladresse ab. Keine Änderung vorgenommen."
        return row
    if row["retry"] > now:
        row["message"] = old.get("message") or "Aktualisierung ausstehend"
        if row.get("pending_until"):
            row["state"] = "pending" if now < row["pending_until"] else "warning"
            if now - row["mismatch"] > max(900, (row.get("ttl") or 0)*2):
                row.update(state="error", message="DNS weicht weiterhin vom bestätigten Ziel ab.")
        return row

    query = urlencode(dict(hostname=config["domain"], myip=address))
    try:
        reply = https("svc.joker.com", "/nic/update?" + query, config).split()
        status = reply[0].lower() if reply else ""
    except (OSError, HTTPException, ValueError):
        status = ""
    row.update(attempt=now, provider=status if status in ("good","nochg","badauth","nohost","notfqdn","abuse","911") else "error",
               pending_until=None)
    if status in ("good", "nochg"):
        row.update(confirmed=now, state="pending", pending_until=now+max(120, row.get("ttl") or 0))
        row.update(updated=stamp(), message="Von Joker bestätigt. Warte auf öffentliches DNS.")
    elif status == "badauth":
        row["message"] = "[AS-2309] Joker lehnt die DynDNS-Zugangsdaten ab."
    elif status in ("nohost", "notfqdn"):
        row["message"] = "[AS-2310] DynA oder DynAAAA für diesen Namen bei Joker einrichten."
    else:
        row["message"] = "[AS-2311] DDNS-Änderung nicht bestätigt. Anbieter und Verbindung prüfen."
    # Poll DNS on schedule while backing off repeated provider writes.
    row["failures"] = min(7, row["failures"] + 1)
    delay = max(300, config["interval"]*60, row.get("ttl") or 0)
    row["retry"] = now + min(21600, delay * 2 ** (row["failures"] - 1))
    if status in ("badauth", "abuse", "911"):
        row["retry"] = now + 21600
    return row


def poll(config: dict, old: dict) -> dict:
    now = int(time.time())
    if config["revision"] != old.get("revision"):
        old = {}
    records = {kind: inspect_record(config, kind, old.get("records", {}).get(kind, {}), now)
               for kind in TYPES}
    return dict(revision=config["revision"], records=records, checked=stamp(), epoch=now,
                ready=all(r["match"] for r in records.values()),
                certificate=certificate(config["domain"]), next=now + POLL_SECONDS)


def lookup(name: str) -> dict:
    """Resolve both families without contacting Joker or probing the web server."""
    name = domain_name(name)
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {kind: pool.submit(resolve, name, kind) for kind in TYPES}
        answers = {}
        for kind, job in jobs.items():
            try:
                answers[kind] = job.result()
            except (OSError, HTTPException, ValueError, KeyError, TypeError):
                # Empty means a confirmed absence. None means a failed lookup.
                answers[kind] = None
    return answers


def awaiting_dns(row: dict, now: float) -> bool:
    """Retry confirmed changes only within the original five-minute window."""
    confirmed = row.get("confirmed")
    return bool(confirmed and confirmed == row.get("attempt") and row.get("selected")
                and row.get("pending_until") and not row.get("match")
                and 0 <= now - confirmed < POLL_SECONDS)


def show_dns(status: dict, answers: dict, checked: str) -> None:
    """Overlay DNS on a private status copy. Preserve the updater's retry history."""
    result = status["result"]
    records = result.setdefault("records", {})
    result["dns_checked"] = checked
    now = time.time()
    for kind in TYPES:
        row = records.setdefault(kind, dict(ip="", changed="", updated="",
                                            selected=kind in status["families"]))
        addresses = answers.get(kind)
        row.update(dns=addresses or [], match=False)
        if addresses is None:
            row.update(state="unknown", message="[AS-2306] DNS-Abfrage fehlgeschlagen.")
        elif not row["selected"]:
            row.update(match=not addresses, state="error" if addresses else "disabled",
                       message="Noch veröffentlicht. Eintrag bei Joker prüfen." if addresses else "Nicht aktiv")
        elif status["overdue"] or not row.get("ip"):
            row.update(state="unknown", message="Keine aktuelle Zieladresse für den Vergleich.")
        elif addresses == [row["ip"]]:
            row.update(match=True, state="current", message="Stimmt überein")
        elif len(addresses) > 1:
            row.update(state="error", message="[AS-2308] Mehrere Zieladressen vorhanden.")
        elif awaiting_dns(row, now):
            row.update(state="pending", message="Von Joker bestätigt. Warte auf öffentliches DNS.")
        elif not row.get("message", "").startswith(("[AS-2309]", "[AS-2310]", "[AS-2311]")):
            row.update(state="error", message="DNS weicht von der Zieladresse ab.")
    result["ready"] = all(row["match"] for row in records.values())


def preview(name, families):
    """Check both record types concurrently without loading updater credentials."""
    config = dict(domain=domain_name(name), families=families)
    now = int(time.time())
    with ThreadPoolExecutor(max_workers=3) as pool:
        tls = pool.submit(certificate, name)
        jobs = {k:pool.submit(inspect_record,config,k,{},now,read_only=True) for k in TYPES}
        records = {k:job.result() for k,job in jobs.items()}
    return dict(records=records, certificate=tls.result(), checked=stamp(),
                ready=all(r["match"] for r in records.values()))


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--lookup"]:
        print(json.dumps(lookup(json.load(sys.stdin)["domain"])))
        raise SystemExit(0)

    if sys.argv[1:] == ["--preview"]:
        options = json.load(sys.stdin)
        print(json.dumps(preview(options["domain"], options["families"])))
        raise SystemExit(0)

    # LoadCredential supplies a per-run private copy. Write no network
    # payloads or credentials to the journal, even on unexpected failures.
    try:
        config = load(Path(os.environ["CREDENTIALS_DIRECTORY"]) / "ddns")
        path = Path(os.environ["STATE_DIRECTORY"]) / "result.json"
        atomic(path, json.dumps(poll(config, read_result(path))).encode())
    except Exception:
        raise SystemExit("DDNS-Prüfung fehlgeschlagen. Dienst und Konfiguration prüfen.") from None
