# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Local inventory and serialized storage operations. No network listener."""

from collections import deque
import json
import logging
import os
from pathlib import Path
import socket
import socketserver
import struct
from threading import Lock, Thread
import signal
from resources import Resources
from health import Monitor
from network import Network
import time

import auth
import ddns
from applications import Controller
from inventory import snapshot
import linux_storage
import n1_leds
import system_admin
from storage import Manager, StorageError, require

SOCKET = "/run/artimes/status.sock"
REQUEST = b'{"op":"status"}\n'
LIMIT = 4 * 1024 * 1024
REQUEST_LIMIT = 65536


class StorageAPI:
    """Keep write authorization in the privileged process, not in form fields."""

    def __init__(self, manager):
        self.manager = manager
        self.apps = None
        self.resources = Resources(manager)
        self.monitor = None
        self.network = Network(self)
        self.attempts = deque()
        self.lock = Lock()
        self.ddns_lock = Lock()
        self.system_lock = Lock()
        self.update_check = system_admin.UpdateCheck()
        self.leds = None

    def authenticate(self, password) -> None:
        # A local web UID alone is never permission to destroy data.
        with self.lock:
            now = time.monotonic()
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            require(len(self.attempts) < 5, "Zu viele Versuche. Eine Minute warten.", 1301)
            self.attempts.append(now)
            require(isinstance(password, str) and len(password) <= 256, "Admin-Passwort fehlt.", 1302)
            require(auth.verify(auth.accounts(), "admin", password), "Admin-Passwort falsch.", 1303)
            self.attempts.pop()

    def dispatch(self, uid: int, web_uid: int, message: bytes) -> dict:
        require(uid in (0, web_uid), "Zugriff verweigert.", 1304)
        request = json.loads(message)
        require(isinstance(request, dict), "Ungültige Anfrage.", 1305)
        operation = request.get("op")
        owner = "root" if uid == 0 else "web"
        manager = self.manager
        if operation == "storage.network":
            return self.network.snapshot()
        if operation == "storage.metrics":
            interval = request.get("interval")
            if interval not in (15, 300, None):
                raise ValueError()
            return self.resources.snapshot(interval)
        if operation == "storage.health":
            if self.monitor is None:
                raise ValueError()
            return self.monitor.snapshot()
        require(manager is not None, "Speicherjournal nicht lesbar. Keine Speicherfreigabe.", 1306)
        if operation == "storage.system":
            action = request.get("action")
            if action == "status":
                # Never delay a reboot or an installation with a version query.
                data = system_admin.status()
                if not data["busy"]:
                    data["check"] = self.update_check.get()
                return dict(**data, leds=self.leds.snapshot())
            require(action in ("leds", "update", "reboot") and request.get("confirmed") is True,
                    "Systemaktion bestätigen.", 1314)
            if uid != 0:
                self.authenticate(request.get("password"))
            with self.system_lock:
                if action == "leds":
                    self.leds.save(request.get("mode"), request.get("order"), request.get("usb"))
                else:
                    system_admin.launch(action, manager)
            return {"accepted": True}
        if operation == "storage.ddns":
            action = request.get("action")
            if action in ("lookup", "observation"):
                return self.network.lookup(cached=action == "observation")
            if action == "recheck":
                return self.network.recheck()
            if action not in ("status", "save", "check", "disable"):
                raise StorageError("[AS-2304] Unbekannte DDNS-Aktion.")
            if action != "status" and uid != 0:
                self.authenticate(request.get("password"))
            with self.ddns_lock:
                return ddns.control(manager.directory, request)
        if operation == "storage.apps":
            # Keep damaged package metadata isolated from storage recovery.
            with self.lock:
                if self.apps is None:
                    self.apps = Controller(manager)
            if self.monitor and request.get("action") == "status":
                return self.apps.status(cached=self.monitor.technical or {})
            return self.apps.dispatch(uid, request, self.authenticate)
        if operation == "storage.status":
            result = manager.status()
            try:
                result["disks"] = manager.host.scan()
            except (StorageError, ValueError, OSError, KeyError) as error:
                # The recovery journal must stay accessible even if a failed
                # disk prevents a complete topology scan.
                result["disks"] = []
                result["scan_error"] = str(error) if isinstance(error, StorageError) else (
                    "[AS-1904] Geräteübersicht unvollständig. Systemprotokoll prüfen.")
            return result
        if operation == "storage.plan":
            return manager.plan(owner, request.get("pools"))
        if operation == "storage.apply":
            require(request.get("confirmed") is True, "Datenverlust nicht bestätigt.", 1307)
            if uid != 0:
                self.authenticate(request.get("password"))
            return manager.apply(owner, request.get("token"))
        if operation in ("storage.resume", "storage.cancel"):
            checkpoint = request.get("checkpoint")
            if uid != 0:
                require(isinstance(checkpoint, str) and checkpoint,
                        "Auftragsstand fehlt. Bitte Status aktualisieren.", 1308)
                self.authenticate(request.get("password"))
            if operation == "storage.resume":
                return manager.resume(checkpoint)
            require(checkpoint and request.get("confirmed") is True,
                    "Abbruch des angezeigten Auftrags bestätigen.", 1309)
            return manager.cancel(checkpoint)
        raise StorageError("Unbekannte oder nicht erlaubte Operation.", 1312)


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
        self.lock = Lock()

    def get(self) -> dict:
        with self.lock:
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
            msg = self.rfile.readline(REQUEST_LIMIT + 1)
            try:
                if msg == REQUEST:
                    result = answer(uid, self.server.web_uid, msg, self.server.cache.get)
                elif len(msg) <= REQUEST_LIMIT and msg.endswith(b"\n"):
                    data = self.server.storage.dispatch(uid, self.server.web_uid, msg)
                    result = {"ok": True, "status": data}
                else:
                    result = {"error": "INVALID_REQUEST"}
                payload = json.dumps(result, allow_nan=False).encode() + b"\n"
                if len(payload) > LIMIT:
                    payload = b'{"error":"LIMIT"}\n'
            except StorageError as error:
                payload = json.dumps({"error": str(error)}).encode() + b"\n"
            except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
                payload = b'{"error":"INVENTORY_UNAVAILABLE"}\n'
            self.wfile.write(payload)
        except OSError:
            return


def status() -> dict:
    return exchange(REQUEST)


def storage_call(operation: str, **fields) -> dict:
    """Send only structured requests. No credentials in process arguments."""
    message = json.dumps(dict(op="storage." + operation, **fields)).encode() + b"\n"
    require(len(message) <= REQUEST_LIMIT, "Speicherplan zu groß.", 1310)
    return exchange(message)


def exchange(message: bytes) -> dict:
    """Verify the daemon identity and reject truncated or malformed responses."""
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(45)
        sock.connect(SOCKET)
        if peer_uid(sock) != 0:
            raise PermissionError("Daemon-Identität ungültig")
        sock.sendall(message)
        with sock.makefile("rb") as stream:
            raw = stream.readline(LIMIT)
    if not raw.endswith(b"\n"):
        raise ValueError("Unvollständige Antwort")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Status nicht verfügbar")
    if data.get("ok") is not True:
        if message != REQUEST:
            reason = data.get("error", "Speicherdienst nicht verfügbar.")
            if not isinstance(reason, str) or not reason.startswith("[AS-"):
                raise StorageError("Speicherdienst konnte die Anfrage nicht verarbeiten. "
                                   "Dienstprotokoll prüfen.", 1313)
            raise StorageError(reason)
        raise ValueError("Status nicht verfügbar")
    if not isinstance(data.get("status"), dict):
        raise ValueError("Status nicht verfügbar")
    return data["status"]


def main() -> None:
    """Replace a stale socket and grant access to the web service group."""
    import pwd
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        """Only Linux provides this server. Keep pure protocol tests portable."""
        daemon_threads = True

    path = Path(SOCKET)
    if path.is_socket():
        path.unlink()
    with Server(SOCKET, Handler) as server:
        server.web_uid = pwd.getpwnam("artimes-web").pw_uid
        server.cache = Cache()
        # A damaged journal must not take login and read-only inventory down.
        # Never substitute an empty pool list for unreadable ownership records.
        try:
            manager = Manager(linux_storage, linux_storage.STATE)
            if not manager.path.exists():
                require(b"# BEGIN ArtimesServer " not in linux_storage.FSTAB.read_bytes(),
                        "Speicherjournal fehlt bei vorhandenen Artimes-Mounts.", 1311)
        except (OSError, ValueError, StorageError) as error:
            logging.error("Speicherverwaltung gesperrt: %s", error)
            manager = None
        server.storage = StorageAPI(manager)
        os.chmod(path, 0o660)
        # Sampling must survive a broken package journal or unavailable pool.
        api = server.storage
        sampler = api.resources
        Thread(target=sampler.collect, daemon=True).start()
        writer = Thread(target=sampler.persist, daemon=True)
        writer.start()
        Thread(target=api.network.run, daemon=True).start()
        # No hardware access occurs until an administrator enables the LEDs.
        api.leds = n1_leds.Controller(server.cache, sampler.stop, manager)
        api.leds.start()
        if manager:
            try:
                api.apps = Controller(manager)
                api.apps.resources = sampler
                api.monitor = Monitor(api.apps)
                Thread(target=api.monitor.run, daemon=True).start()
            except Exception:
                logging.error("Anwendungsüberwachung nicht verfügbar. Paketjournal prüfen.")

        # SIGTERM is the normal systemd stop path. Do not deadlock by calling
        # shutdown() from the thread currently executing serve_forever().
        def terminate(*_):
            Thread(target=server.shutdown, daemon=True).start()
        signal.signal(signal.SIGTERM, terminate)
        try:
            server.serve_forever()
        finally:
            if api.monitor:
                api.monitor.stop.set()
            api.network.stop.set()
            sampler.stop.set()
            writer.join(timeout=8)


if __name__ == "__main__":
    main()
