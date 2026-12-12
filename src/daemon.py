# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Local read-only inventory service. No network listener."""

import json
import os
from pathlib import Path
import socket
import socketserver
import struct
import time

from inventory import snapshot

SOCKET = "/run/artimes/status.sock"
REQUEST = b'{"op":"status"}\n'
LIMIT = 4 * 1024 * 1024


def peer_uid(conn: socket.socket) -> int:
    """Read the UID from the Linux kernel credentials (PID, UID, GID)."""
    credentials = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    return struct.unpack("3i", credentials)[1]


def answer(uid: int, web_uid: int, message: bytes, collect) -> dict:
    """Authorize the peer and the exact operation before collecting any data."""
    if uid not in (0, web_uid):
        return {"error": "ACCESS_DENIED"}
    if message != REQUEST:
        return {"error": "INVALID_REQUEST"}
    return {"ok": True, "status": collect()}


class Cache:
    """Share a snapshot for 30 seconds to limit repeated hardware probes."""

    def __init__(self) -> None:
        self.expires = 0

    def get(self) -> dict:
        if time.monotonic() >= self.expires:
            self.data = snapshot()
            self.expires = time.monotonic() + 30
        return self.data


class Handler(socketserver.StreamRequestHandler):
    """Handle a single bounded request per connection to the local socket."""

    timeout = 3

    def handle(self) -> None:
        """Map probe failures to protocol errors without sending exception details."""
        try:
            uid = peer_uid(self.request)
            msg = self.rfile.readline(128)
            try:
                result = answer(uid, self.server.web_uid, msg, self.server.cache.get)
                payload = json.dumps(result, allow_nan=False).encode() + b"\n"
                if len(payload) > LIMIT:
                    payload = b'{"error":"LIMIT"}\n'
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                payload = b'{"error":"INVENTORY_UNAVAILABLE"}\n'
            self.wfile.write(payload)
        except OSError:
            return


def status() -> dict:
    """Verify the daemon identity and reject truncated or malformed responses."""
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(45)
        sock.connect(SOCKET)
        if peer_uid(sock) != 0:
            raise PermissionError("Daemon-Identität ungültig")
        sock.sendall(REQUEST)
        with sock.makefile("rb") as stream:
            raw = stream.readline(LIMIT)
    if not raw.endswith(b"\n"):
        raise ValueError("Unvollständige Antwort")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Status nicht verfügbar")
    if data.get("ok") is not True:
        raise ValueError("Status nicht verfügbar")
    if not isinstance(data.get("status"), dict):
        raise ValueError("Status nicht verfügbar")
    return data["status"]


def main() -> None:
    """Replace a stale socket and grant access to the web service group."""
    import pwd
    path = Path(SOCKET)
    if path.is_socket():
        path.unlink()
    with socketserver.UnixStreamServer(SOCKET, Handler) as server:
        server.web_uid = pwd.getpwnam("artimes-web").pw_uid
        server.cache = Cache()
        os.chmod(path, 0o660)
        server.serve_forever()


if __name__ == "__main__":
    main()
