# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Build an explicit management host list without a public DNS dependency."""

from ipaddress import ip_address, ip_network
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys


def valid_name(name: str) -> bool:
    """Allow only DNS labels that can be inserted literally into a site address."""
    return len(name) <= 253 and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
        for part in name.split("."))


ADMIN = "unix//run/artimes-https/admin.sock"
ROUTE = Path("/run/artimes-publish/nextcloud.caddy")
SETTINGS = Path("/etc/artimes")


def eligible(link: dict, approved=()) -> bool:
    """Follow physical lower links for management VLANs, bridges and bonds."""
    name = link.get("ifname", "")
    kind = link.get("linkinfo", {}).get("info_kind", "")
    if not name:
        return not kind
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,15}", name) or name in (".", ".."):
        return False
    if kind == "veth" or re.match(r"^(docker\d+|br-[0-9a-f]{12}|veth.*)$", name):
        return False
    if name in approved:
        return True
    if kind not in ("", "bridge", "bond", "vlan", "team"):
        return False
    pending = [Path("/sys/class/net") / name]
    seen = set()
    while pending:
        path = pending.pop().resolve()
        if path in seen:
            continue
        seen.add(path)
        if (path / "device").exists():
            return True
        pending.extend(path.glob("lower_*"))
    return False


def interface_hosts(interface: dict) -> list[str]:
    """Keep usable addresses even when other entries on the same link are incomplete."""
    entries = interface.get("addr_info")
    if not isinstance(entries, list):
        return []

    hosts = []
    for info in entries:
        if not isinstance(info, dict):
            continue
        if info.get("scope","global") != "global":
            continue
        if any(info.get(k) for k in ("tentative", "dadfailed", "deprecated")):
            continue
        if any(info.get(k) in (0,"0") for k in ("valid_life_time","preferred_life_time")):
            continue

        # Only the local address identifies this server. Never substitute a
        # peer or broadcast address when the local field is absent.
        local = info.get("local")
        if not isinstance(local, str):
            continue
        try:
            address = ip_address(local)
        except ValueError:
            continue

        # The host is used in both Caddy site URLs and HTTP Host headers.
        if address.version == 6:
            if info.get("temporary") or "%" in local:
                continue
            if address not in ip_network("2000::/3") and address not in ip_network("fc00::/7"):
                continue
            hosts.append(f"[{address}]")
        elif not (address.is_loopback or address.is_multicast or address.is_unspecified
                  or address.is_link_local or address.is_reserved):
            hosts.append(str(address))

    return hosts


def base_names() -> list[str]:
    """Include loopback for health checks and usable interface addresses for clients."""
    names = ["127.0.0.1", "[::1]", "localhost"]
    hostname = socket.gethostname().lower().split(".")[0]
    if valid_name(hostname):
        names.append(hostname)

    return list(dict.fromkeys(names))


def discover(approved=()):
    # A failed query needs an actionable diagnostic. A successful query with
    # no usable LAN addresses still permits the local HTTPS health check.
    try:
        output = subprocess.check_output(
            ["ip", "-j", "-d", "address", "show", "up", "scope", "global"], timeout=5)
        interfaces = json.loads(output)
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Fehler beim Abrufen der Netzwerkadressen mit ip: {error}") from None
    except ValueError:
        raise SystemExit("Fehler: ip hat keine gültigen JSON-Daten geliefert.") from None

    if not isinstance(interfaces, list):
        raise SystemExit("Fehler: Die Ausgabe von ip enthält keine Schnittstellenliste.")

    links = {}
    for link in interfaces:
        if not isinstance(link, dict):
            raise SystemExit("Fehlerhafte Schnittstellenliste.")
        if link.get("ifname") and not isinstance(link.get("addr_info"), list):
            raise SystemExit("Unvollständige Adressinformationen.")
        if eligible(link, approved):
            addresses = interface_hosts(link)
            if addresses:
                links.setdefault(link.get("ifname",""), set()).update(addresses)
    return {name: sorted(values) for name,values in sorted(links.items())}


def names_for(links):
    return base_names() + sorted({ip for values in links.values() for ip in values})


def local_names() -> list[str]:
    return names_for(discover())


def login_links(names: list[str], port: int) -> list[str]:
    """Offer direct login links without relying on DNS on the client device."""
    ipv4 = []
    ipv6 = []
    for host in names:
        # Caddy also accepts local hostnames and loopback addresses. Neither
        # reliably identifies this server from another machine on the LAN.
        try:
            address = ip_address(host.strip("[]"))
        except ValueError:
            continue
        if address.is_loopback or address.is_unspecified:
            continue

        # Keep every interface available on multi-network servers. Show the
        # shorter IPv4 links first and retain URL brackets around IPv6 hosts.
        if address.version == 4:
            ipv4.append(f"https://{address}:{port}/login")
        else:
            ipv6.append(f"https://[{address}]:{port}/login")

    return ipv4 + ipv6


def domain_name(value: str) -> str:
    """An empty setting keeps the installation local. Reject invalid public names."""
    name = value.strip().lower()
    if not name:
        return ""
    if not valid_name(name) or "." not in name:
        raise ValueError("Ungültige öffentliche Domain")
    if not name.split(".")[-1].isalpha():
        raise ValueError("Ungültige öffentliche Domain")
    if name.endswith((".local", ".localhost", ".internal")):
        raise ValueError("Ungültige öffentliche Domain")
    return name


def config(port: int, names: list[str], domain: str) -> str:
    """Use the internal CA for local addresses and ACME only for the optional domain."""
    if not 1024 <= port <= 65535:
        raise ValueError("Ungültiger Managementport")
    domain = domain_name(domain)
    sites = ", ".join(f"https://{host}:{port}" for host in names)
    proxy = "reverse_proxy unix//run/artimes-web/http.sock"

    # Keep the management listener independent of HTTP redirects and the
    # TCP administration. Only the private Unix socket accepts reloads.
    text = f"""{{
    admin {ADMIN}
    auto_https disable_redirects
    skip_install_trust
    servers {{
        protocols h1 h2
    }}
}}

{sites} {{
    tls internal
    {proxy}
}}
"""
    if domain:
        text += f"""
https://{domain}:{port} {{
    tls {{
        issuer acme https://acme-v02.api.letsencrypt.org/directory {{
            disable_http_challenge
        }}
    }}
    {proxy}
}}
"""
    return text


def render(names, settings=SETTINGS):
    """Boot, installation, publication and live reconciliation share one source."""
    port = int((settings / "port").read_text())
    domain = domain_name((settings / "domain").read_text())
    content = config(port, names, domain)
    if ROUTE.exists():
        content += "\n" + ROUTE.read_text(encoding="utf-8")
    return content, port, domain


if __name__ == "__main__":
    # The installer reads the originals. The service receives private copies
    # from systemd so it never needs access to the account directory.
    options = sys.argv[1:]
    settings = Path("/etc/artimes") if options else Path(os.environ["CREDENTIALS_DIRECTORY"])
    try:
        names = local_names()
    except SystemExit:
        if options:
            raise
        # Boot must still work without iproute2 results. The daemon retries.
        names = base_names()
    content, port, domain = render(names, settings)
    if options == ["--addresses"]:
        for link in login_links(names, port):
            print(link)
    elif options == ["--check"]:
        # Adapt a temporary candidate without starting another listener.
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w") as test:
            test.write(content)
            test.flush()
            subprocess.run(["/usr/bin/caddy", "adapt", "--adapter", "caddyfile",
                            "--config", test.name], stdout=subprocess.DEVNULL, check=True)
    elif not options:
        target = Path("/run/artimes-https/Caddyfile")
        stage = target.with_suffix(".boot")
        stage.write_text(content)
        stage.replace(target)
    else:
        raise SystemExit("Unbekannte Option")
