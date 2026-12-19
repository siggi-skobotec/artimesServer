# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Short-lived, unprivileged HTTPS client. Only the daemon supplies targets."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPResponse
from ipaddress import ip_address
import json
import socket
import ssl
import sys
import time


def iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def check_cloud(body, result):
    """Reject unrelated web pages, redirects and ambiguous status values."""
    data = json.loads(body)
    fields = ("installed", "maintenance", "needsDbUpgrade")
    if data.get("productname") != "Nextcloud" or not all(type(data.get(k)) is bool for k in fields):
        raise ValueError()
    result.update({k: data[k] for k in fields})
    for key, message in (("installed", "Einrichtung ausstehend"), ("maintenance", "Wartungsmodus"),
                         ("needsDbUpgrade", "Datenbankupgrade erforderlich")):
        if data[key] != (key == "installed"):
            result["error"] = message
            return
    result.update(ok=True, error="")


def check(job, ca):
    start = time.monotonic()
    host, address, port, local, cloud = job
    result = dict(ok=False, host=host, port=port, local_ca=local, tls=None, tcp=False,
                  error="TCP-Verbindung fehlgeschlagen")
    try:
        # Keep the original identity for SNI, hostname validation and Host,
        # even when deliberately steering the connection to loopback.
        authority = f"[{host}]" if ":" in host else host
        if port != 443:
            authority += f":{port}"
        path = "/status.php" if cloud else "/healthz"
        with socket.create_connection((address, port), timeout=3) as raw:
            result.update(tcp=True, tls=False, error="TLS-Handshake fehlgeschlagen")
            if local and not ca:
                result["error"] = "Lokale Stamm-CA fehlt"
                return result
            context = ssl.create_default_context(cadata=ca if local else None)
            with context.wrap_socket(raw, server_hostname=host) as conn:
                cert = conn.getpeercert()
                end = ssl.cert_time_to_seconds(cert["notAfter"])
                issuer = dict(pair for group in cert["issuer"] for pair in group)
                result.update(tls=True, issuer=issuer.get("commonName", ""),
                              valid_from=iso(ssl.cert_time_to_seconds(cert["notBefore"])),
                              valid_until=iso(end), remaining_seconds=int(end-time.time()),
                              soon=not local and end-time.time() < 14*86400,
                              error="HTTP-Antwort fehlt")
                conn.sendall(f"GET {path} HTTP/1.1\r\nHost: {authority}\r\nConnection: close\r\n\r\n".encode())
                with HTTPResponse(conn) as response:
                    response.begin()
                    result.update(http=response.status, error=f"HTTP {response.status}")
                    if response.status != 200:
                        return result
                    result["error"] = "Unerwartete Antwort"
                    body = response.read(65537)
                    if len(body) <= 65536:
                        if cloud:
                            check_cloud(body, result)
                        elif body == b'ArtimesServer-Web':
                            result.update(ok=True, error="")
    except ssl.SSLCertVerificationError as error:
        result["error"] = {10:"Zertifikat abgelaufen", 62:"Falscher Zertifikatsname",
                           64:"Falsche Zertifikatsadresse"}.get(error.verify_code, "Zertifikatskette ungültig")
    except Exception:
        # Never pass remote payloads or exception text to the management API.
        pass
    finally:
        result["latency_ms"] = round(1000*(time.monotonic()-start), 1)
        result["checked_at"] = iso(time.time())
    return result


def probe(options):
    jobs = {}
    ca = options.get("ca")
    for value in options.get("names", []):
        host = value.strip("[]")
        try:
            address = str(ip_address(host))
        except ValueError:
            address = "127.0.0.1"
        jobs[value] = host, address, options["port"], True, False
    if options.get("management"):
        host = options["management"]
        jobs["Management-Domain"] = host, "127.0.0.1", options["port"], False, False
    name = options.get("domain")
    if name and not options.get("public"):
        jobs["Proxy"] = name, "127.0.0.1", 443, name.endswith(".home.arpa"), True
    answers = {}
    # getaddrinfo can wait for DNS. This branch always runs in a separate
    # transient service, never in the worker responsible for LAN recovery.
    if name and options.get("public"):
        for kind, family in (("A",socket.AF_INET),("AAAA",socket.AF_INET6)):
            try:
                addresses = sorted({str(ip_address(item[4][0])) for item in
                                    socket.getaddrinfo(name, 443, family, socket.SOCK_STREAM)})
            except socket.gaierror:
                addresses = []
            answers[kind] = addresses
            for addr in addresses[:8]:
                jobs[kind+" "+addr] = name, addr, 443, False, True
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = dict(zip(jobs, pool.map(lambda job: check(job, ca), jobs.values())))
    return dict(paths=results, answers=answers)


if __name__ == "__main__":
    print(json.dumps(probe(json.load(sys.stdin))))
