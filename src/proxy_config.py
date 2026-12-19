# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""One serialized Caddy transaction for network and package changes."""

from datetime import datetime, timezone
from http.client import HTTPConnection
import json
import logging
import os
from pathlib import Path
import socket
import stat
import struct
import subprocess
import time
from threading import RLock

import https_config as https
from storage import StorageError, atomic

LOCK = RLock()
ADMIN = Path("/run/artimes-https/admin.sock")
HOSTS = https.ROUTE.parent / "hosts.json"
LIVE = ADMIN.parent / "Caddyfile"
LAST = {}
_cached = None


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def admin(payload=None):
    """Use only the Caddy service socket. Never fall back to localhost:2019."""
    import pwd
    uid = pwd.getpwnam("caddy").pw_uid
    directory = ADMIN.parent.lstat()
    endpoint = ADMIN.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_mode & 0o077:
        raise PermissionError()
    if directory.st_uid != uid or not stat.S_ISSOCK(endpoint.st_mode) or endpoint.st_uid != uid:
        raise PermissionError()
    client = HTTPConnection("localhost", timeout=5)
    try:
        # Connect explicitly, before HTTPConnection can create a TCP socket.
        client.sock = socket.socket(socket.AF_UNIX)
        client.sock.settimeout(5)
        client.sock.connect(str(ADMIN))
        peer = client.sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        if struct.unpack("3i", peer)[1] != uid:
            raise PermissionError()
        headers = {"Host":"", "Content-Type":"application/json"}
        if payload is None:
            client.request("GET", "/config/", headers=headers)
        else:
            client.request("POST", "/load", json.dumps(payload).encode(), headers)
        response = client.getresponse()
        if response.status != 200:
            raise OSError("Caddy API")
        if payload is None:
            return json.loads(response.read(1048576))
    finally:
        client.close()


def adapt(text):
    """Cache only validated input. Never log the optional setup hash."""
    global _cached
    if _cached and _cached[0] == text:
        return _cached[1]
    import grp
    stage = HOSTS.parent / ".adapt"
    try:
        atomic(stage, text.encode(), 0o640)
        os.chown(stage, 0, grp.getgrnam("caddy").gr_gid)
        result = subprocess.run(["/usr/bin/caddy","adapt","--adapter","caddyfile","--config",str(stage)],
                                capture_output=True, timeout=8, check=True,
                                user="caddy", group="caddy", extra_groups=[], cwd="/")
    finally:
        stage.unlink(missing_ok=True)
    data = json.loads(result.stdout)
    if data["admin"]["listen"] != https.ADMIN or not data["apps"]["http"]["servers"]:
        raise ValueError()
    _cached = text, data
    return data


def record(message):
    LAST.update(at=stamp(), message=message)
    logging.info("Caddy · %s", message)


def write_runtime(text):
    # Stage in a root-owned directory on /run. Never open a Caddy-owned
    # pathname for writing as root. Rename replaces even a dangling symlink.
    import grp
    stage = HOSTS.parent / ".candidate"
    atomic(stage, text.encode(), 0o640)
    os.chown(stage, 0, grp.getgrnam("caddy").gr_gid)
    stage.replace(LIVE)


def runtime_matches(text):
    try:
        fd = os.open(LIVE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as stream:
            return stat.S_ISREG(os.fstat(fd).st_mode) and stream.read(1048576) == text.encode()
    except OSError:
        return False


def sync(names, current=None):
    """The caller holds LOCK from route selection to post-load verification."""
    try:
        text, port, domain = https.render(names)
        HOSTS.parent.mkdir(mode=0o755, exist_ok=True)
        HOSTS.parent.chmod(0o755)
        candidate = adapt(text)
    except Exception:
        record("Konfigurationsprüfung fehlgeschlagen")
        raise StorageError("[AS-2040] HTTPS-Konfiguration abgelehnt. Caddy-Version prüfen.") from None
    try:
        if current is None:
            current = admin()
        allowed = [f"{name}:{port}" for name in names + ([domain] if domain else [])]
        encoded = json.dumps(allowed).encode()
        changed = current != candidate
        if changed:
            admin(candidate)
            if admin() != candidate:
                raise ValueError()
            record("Konfiguration übernommen")
        # Only allow new Hosts once Caddy has actually accepted them.
        if not HOSTS.exists() or HOSTS.read_bytes() != encoded:
            atomic(HOSTS, encoded, 0o644)
        # Do not read arbitrary symlinks in a less privileged directory.
        if changed or not runtime_matches(text):
            write_runtime(text)
        return changed
    except Exception:
        record("Übernahme oder Kontrolle fehlgeschlagen")
        raise StorageError("[AS-2088] Caddy-Übernahme fehlgeschlagen. Admin-Socket und Listener prüfen.") from None


def current_names():
    # Keep the debounced host set during publication, including when ip fails.
    if HOSTS.exists():
        names = []
        for value in json.loads(HOSTS.read_bytes()):
            host = value.rsplit(":",1)[0]
            # The optional management FQDN has its own ACME issuer.
            if "." in host and not host.replace(".","").isdigit():
                continue
            names.append(host)
        return names
    try:
        return https.local_names()
    except SystemExit:
        raise StorageError("[AS-2040] Netzwerkadressen nicht verfügbar.") from None


# Publication errors must not cause a restart on each package timer tick.
# Record the attempt even if systemd rejects it.
_emergencies = []


def emergency_close(run):
    now = time.monotonic()
    if _emergencies and (now-_emergencies[-1] < 300 or len(_emergencies) >= 2):
        record("Caddy-Neustart begrenzt. Veröffentlichung prüfen.")
        raise StorageError("[AS-2089] HTTPS-Rücknahme nicht bestätigt.")
    _emergencies.append(now)
    record("Sicherheitsneustart ohne Anwendungsroute")
    run("systemctl", "restart", "caddy.service", timeout=45)
