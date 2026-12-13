# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Single writer for catalogue packages, driven by the existing local daemon."""

from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
import logging
from pathlib import Path
import shutil
from threading import RLock, Thread

import docker_host as runtime
from docker_host import check, run
import linux_storage as host
from packages_host import available_memory, catalogue, memory, timestamp, write
from storage import StorageError

ACTIONS = ("install", "start", "stop", "restart", "check", "update", "dump",
           "remove", "purge", "configure", "recover")
PRIVATE = ("report", "reveal")


def settings(fields: dict) -> dict:
    """The host timer uses local clock time. Never accept unit fragments."""
    result = {}
    for key, low, high in (("hour", 0, 23), ("interval", 1, 24), ("level", 1, 19),
                           ("threads", 1, 8), ("keep", 1, 20)):
        value = fields.get(key)
        check(str(value).isascii() and str(value).isdigit() and low <= int(value) <= high,
              "[AS-2028] Ungültiger Zeitplan oder Kompressionswert.")
        result[key] = int(value)
    result["automatic"] = fields.get("automatic") is True
    result["scheduled"] = fields.get("scheduled") is True
    return result


DEFAULT = dict(hour=3, interval=4, level=15, threads=2, keep=3, automatic=True, scheduled=True)


class Controller:
    """One local worker survives browser disconnects. No parallel storage actions."""

    def __init__(self, manager):
        self.manager = manager
        self.lock = RLock()
        self.path = manager.directory / "packages.json"
        self.catalog = catalogue()
        self.running = False
        self.records = json.loads(self.path.read_bytes()) if self.path.exists() else {}
        for record in self.records.values():
            if record.get("operation"):
                record.update(state="Fehler", error="[AS-2029] Vorgang unterbrochen. Zustand prüfen.",
                              interrupted=record["operation"], operation="")

    def save(self):
        with self.lock:
            write(self.path, self.records)

    def package(self, spec, pool, root, record):
        # Only installed drivers are selectable, never import a browser-supplied path.
        from nextcloud import Nextcloud
        return {"nextcloud": Nextcloud}[spec["driver"]](spec, pool, root, record, self.save)

    def status(self) -> dict:
        with self.lock:
            records = deepcopy(self.records)
        result = dict(installed=bool(shutil.which("docker")), active=False, error="",
                      version="", compose="", running=self.running, packages=[], ram=memory(),
                      available=available_memory())
        for spec in self.catalog.values():
            record = records.get(spec["id"], {})
            # Templates need to know whether retained data exist, never the
            # private ownership nonce or internal recovery identifiers.
            if record.get("owner"):
                record["retained"] = True
                record["instance"] = sha256(record["owner"].encode()).hexdigest()
            result["packages"].append(dict(spec=spec, record=record, config=record.get("settings", DEFAULT)))
        try:
            if result["installed"]:
                result.update(version=run("docker", "--version"), compose=run("docker", "compose", "version"),
                              active=runtime.active("docker.service"))
            pool = runtime.select(self.manager.state)
            root = runtime.validate(pool, 0)
            usage = shutil.disk_usage(root)
            result.update(pool=pool["name"], root=str(root), free=usage.free, used=usage.used)
            if result["active"]:
                result["count"] = len(run("docker", "ps", "-q").splitlines())
                # The engine reports image/container/cache usage separately
                # from application bind mounts. Shared layers are not additive.
                result["storage"] = run("docker", "system", "df", "--format", "{{.Type}} · {{.Size}}")
                for item in result["packages"]:
                    record = item["record"]
                    if record.get("owner") and not self.running:
                        pkg = self.package(item["spec"], pool, root, record)
                        pkg.owned()
                        item.update(pkg.details())
        except (StorageError, ValueError, OSError, KeyError) as error:
            result["error"] = str(error) if isinstance(error, StorageError) else "[AS-2030] Paketstatus nicht lesbar."
        for item in result["packages"]:
            item["record"].pop("owner", None)
            if "root" not in result and item["record"].get("installed"):
                item["record"]["state"] = "Storage nicht verfügbar"
        return result

    def dispatch(self, uid, request, authenticate):
        action = request.get("action")
        if action == "status":
            return self.status()
        if action == "tick":
            check(uid == 0, "[AS-2031] Nur der lokale Zeitgeber darf diese Aktion starten.")
        else:
            check(action in ACTIONS + PRIVATE, "[AS-2032] Unbekannte Paketaktion.")
            if uid != 0:
                authenticate(request.get("password"))
        key = request.get("package")
        check(isinstance(key, str) and key in self.catalog, "[AS-2033] Unbekanntes Serverpaket.")
        if action == "purge":
            check(request.get("confirm") == "LÖSCHEN " + key, "[AS-2034] Löschbestätigung fehlt.")
        with self.lock:
            check(not self.running and not self.manager.busy(), "[AS-2035] Wartung oder Paketauftrag läuft.")
            if action == "tick" and not any("DOCKER" in p["flags"] for p in self.manager.state["pools"]):
                return {}
            lease = host.acquire()
            try:
                pool = runtime.select(self.manager.state)
                record = self.records.setdefault(key, dict(state="Nicht installiert", settings=DEFAULT.copy()))
                spec = self.catalog[key]
                if action == "purge":
                    check(record.get("owner") and request.get("instance") ==
                          sha256(record["owner"].encode()).hexdigest(),
                          "[AS-2086] Paket inzwischen geändert. Löschung gesperrt.")
                if action in PRIVATE:
                    root = runtime.validate(pool, 0)
                    pkg = self.package(spec, pool, root, record)
                    pkg.owned()
                    logging.info("Vertraulicher Zugriff %s %s UID %s", key, action, uid)
                    return pkg.report()
                if action == "configure":
                    record["settings"] = settings(request)
                    self.save()
                    return {}
                # Do not keep the password or other request fields in a worker.
                domain = request.get("domain", "")
                check(isinstance(domain, str), "[AS-2036] Domain ungültig.")
                self.running = True
                try:
                    Thread(target=self.execute, args=(lease, spec, pool, record, action, domain),
                           daemon=False).start()
                except Exception:
                    self.running = False
                    raise
                lease = None
                return dict(accepted=True)
            finally:
                if lease is not None:
                    lease.close()

    def execute(self, lease, spec, pool, record, action, domain):
        previous = record["state"]
        try:
            root = runtime.activate(pool)
            pkg = self.package(spec, pool, root, record)
            # Only activate the runtime for an empty catalogue entry. Even
            # read-only Compose queries must use a verified project.
            if action == "tick" and not record.get("installed"):
                return
            if action != "install":
                pkg.guard()
                pkg.owned()
                pkg.check_project()
            if action == "tick":
                action = pkg.due(datetime.now())
                if not action:
                    return
            pkg.allowed(action)
            record.update(operation=action, step="", error="", started=timestamp())
            self.save()
            pkg.perform(action, domain)
            record.update(operation="", interrupted="", step="", error="")
            self.save()
        except Exception as error:
            # Do not log subprocess arguments, tracebacks or generated secrets.
            message = str(error) if isinstance(error, StorageError) else "[AS-2037] Paketvorgang fehlgeschlagen."
            logging.error("Paket %s · %s · %s", spec["id"], action, message)
            if action in ("dump", "check") or (action == "update" and not record.get("updating")):
                record["state"] = previous
            elif record.get("operation"):
                # Retrying an initial setup must not turn a normal startup
                # failure into an interrupted database rollback.
                interrupted = action
                if action == "recover" and not record.get("pending"):
                    interrupted = record.get("interrupted") or action
                record.update(state="Fehler", interrupted=interrupted)
            if record.get("error") != message or record.get("operation"):
                record["events"] = (record.get("events", []) + [[timestamp(), message]])[-50:]
                record.update(operation="", error=message)
                self.save()
        finally:
            with self.lock:
                lease.close()
                self.running = False
