# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Build an explicit management host list without a public DNS dependency."""

from ipaddress import ip_address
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


def interface_hosts(interface: dict) -> list[str]:
    """Keep usable addresses even when other entries on the same link are incomplete."""
    entries = interface.get("addr_info")
    if not isinstance(entries, list):
        return []

    hosts = []
    for info in entries:
        if not isinstance(info, dict):
            continue
        if info.get("tentative") or info.get("dadfailed"):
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
            hosts.append(f"[{address}]")
        else:
            hosts.append(str(address))

    return hosts


def local_names() -> list[str]:
    """Include loopback for health checks and usable interface addresses for clients."""
    names = ["127.0.0.1", "[::1]", "localhost"]
    hostname = socket.gethostname().lower().split(".")[0]
    if valid_name(hostname):
        names.append(hostname)

    # A failed query needs an actionable diagnostic. A successful query with
    # no usable LAN addresses still permits the local HTTPS health check.
    try:
        output = subprocess.check_output(
            ["ip", "-j", "address", "show", "up", "scope", "global"], timeout=5)
        interfaces = json.loads(output)
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Fehler beim Abrufen der Netzwerkadressen mit ip: {error}") from None
    except ValueError:
        raise SystemExit("Fehler: ip hat keine gültigen JSON-Daten geliefert.") from None

    if not isinstance(interfaces, list):
        raise SystemExit("Fehler: Die Ausgabe von ip enthält keine Schnittstellenliste.")

    for interface in interfaces:
        if isinstance(interface, dict):
            names.extend(interface_hosts(interface))

    return list(dict.fromkeys(names))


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
    # Caddy admin API. Only the Unix socket connects it to the application.
    text = f"""{{
    admin off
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


if __name__ == "__main__":
    # The installer reads the originals. The service receives private copies
    # from systemd so it never needs access to the account directory.
    options = sys.argv[1:]
    settings = Path("/etc/artimes") if options else Path(os.environ["CREDENTIALS_DIRECTORY"])
    port = int((settings / "port").read_text())
    domain = domain_name((settings / "domain").read_text())
    names = local_names()
    content = config(port, names, domain)
    # A root-owned, volatile application route is published only after
    # validating the package. A cold boot starts with management alone.
    application = Path("/run/artimes-publish/nextcloud.caddy")
    if application.exists():
        content += "\n" + application.read_text(encoding="utf-8")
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
        Path("/run/artimes-https/Caddyfile").write_text(content)
    else:
        raise SystemExit("Unbekannte Option")
