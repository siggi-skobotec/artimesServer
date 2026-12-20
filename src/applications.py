# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Single writer for catalogue packages, driven by the existing local daemon."""

from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
import logging
import time
import backup_health
from pathlib import Path
import shutil
from threading import RLock, Thread

import docker_host as runtime
import data_backup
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
        self.resources = None
        self.backup_started = None
        self.running = False
        self.records = json.loads(self.path.read_bytes()) if self.path.exists() else {}
        for record in self.records.values():
            # These timer tasks have no rollback checkpoint. Keep the saved
            # repair attempt and allow the normal guarded boot to proceed.
            if record.get("operation") in ("defaults", "repair"):
                record.update(operation="", step="", error="[AS-2029] Nextcloud-Wartung unterbrochen.")
                self.save()
                continue
            if record.get("operation"):
                record.update(state="Fehler", error="[AS-2029] Vorgang unterbrochen. Zustand prüfen.",
                              interrupted=record["operation"], operation="")
                backup_health.finish(record, None, interrupted=True)
                if record.get("interrupted") in data_backup.ACTIONS:
                    # Make the interrupted attempt durable before a second restart.
                    self.save()

    def save(self):
        with self.lock:
            write(self.path, self.records)

    def package(self, spec, pool, root, record):
        # Only installed drivers are selectable, never import a browser-supplied path.
        from nextcloud import Nextcloud
        return {"nextcloud": Nextcloud}[spec["driver"]](spec, pool, root, record, self.save)

    def status(self, cached=None) -> dict:
        with self.lock:
            records = deepcopy(self.records)
        result = dict(installed=bool(shutil.which("docker")), active=False, error="",
                      version="", compose="", running=self.running, packages=[], ram=memory(),
                      available=available_memory())
        result["backup"] = data_backup.view(self.manager.state["pools"], records.get("restic", {}))
        for spec in self.catalog.values():
            record = records.get(spec["id"], {})
            # Templates need to know whether retained data exist, never the
            # private ownership nonce or internal recovery identifiers.
            if record.get("owner"):
                record["retained"] = True
                record["instance"] = sha256(record["owner"].encode()).hexdigest()
            result["packages"].append(dict(spec=spec, record=record, config=record.get("settings", DEFAULT)))
        if cached is not None:
            # Forms always use current settings and ownership tokens. Heavy
            # Docker inventory is refreshed by the monitor, never by a GET.
            for k, value in cached.items():
                if k not in ("backup", "packages", "running", "ram", "available"):
                    result[k] = value
            if not cached:
                result["error"] = "Technische Übersicht wird ermittelt. Bitte Status aktualisieren."
            for item in result["packages"]:
                item["record"].pop("owner", None)
                for previous in cached.get("packages", []):
                    if previous["spec"]["id"] == item["spec"]["id"]:
                        item.update({k:v for k,v in previous.items() if k not in ("record","config","spec")})
            return result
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
            check(action in ACTIONS + PRIVATE + data_backup.ACTIONS, "[AS-2032] Unbekannte Paketaktion.")
            if uid != 0:
                authenticate(request.get("password"))
        key = request.get("package")
        if action in data_backup.ACTIONS:
            check(key == "restic", "[AS-2033] Unbekanntes Serverpaket.")
        else:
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
                # Leave minute zero to the existing Nextcloud time slots.
                # A deferred backup stays due until the shared worker is free.
                now = datetime.now()
                if action == "tick" and now.minute and data_backup.due(self.records.get("restic", {}), now):
                    action = "backup_now"
                if action in data_backup.ACTIONS:
                    accepted = self.start_backup(lease, pool, action, request, now)
                    if accepted:
                        lease = None
                    return dict(accepted=accepted)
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
                    if uid == 0 and action == "reveal":
                        return {"setup": pkg.secret("setup")}
                    # Reports requested through the web never contain secrets.
                    return dict(package=spec["name"], url=record.get("url"),
                                setup="Am Server mit sudo artimesctl applications setup abrufen.")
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

    def start_backup(self, lease, pool, action, request, now):
        """Validate all web input before handing the exclusive lease to a worker."""
        record = self.records.setdefault("restic", {})
        options = {}
        if action == "backup_init":
            check(not record.get("repository"), "[AS-2212] Repository bereits eingerichtet.")
            target = request.get("target")
            data_backup.select(self.manager.state["pools"], target)
            password = request.get("passphrase")
            check(isinstance(password, str) and 16 <= len(password) <= 128 and password.isprintable()
                  and password == password.strip() and password == request.get("repeat")
                  and password != request.get("password"),
                  "[AS-2216] Eigenes Backup-Passwort mit 16–128 Zeichen wählen und identisch wiederholen.")
            options.update(target=target, passphrase=password, schedule=data_backup.settings(request))
        else:
            check(record.get("repository"), "[AS-2217] DATA-Sicherung zuerst einrichten.")
            if action == "backup_config":
                record["schedule"] = data_backup.settings(request)
                record["last_slot"] = data_backup.slot(record, now)
                self.save()
                return False

        self.running = True
        try:
            Thread(target=self.execute_backup, args=(lease, pool, record, action, options),
                   daemon=False).start()
        except Exception:
            self.running = False
            raise
        return True

    def execute_backup(self, lease, pool, record, action, options):
        """Keep errors in the backup card, independent of Nextcloud's lifecycle."""
        self.backup_started = time.monotonic()
        token = None
        io_start = {}
        try:
            backup_health.start(record, action, options, datetime.now())
            token = data_backup.attempt.set(record["current_run"])
            if self.resources:
                self.resources.begin_job()
            record.update(operation=action, state="Läuft", error="", step="Docker prüfen")
            if action != "backup_check":
                record["attempt"] = timestamp()
            if action == "backup_now":
                record["last_slot"] = data_backup.slot(record, datetime.now())
            self.save()
            io_start = backup_health.io_counters(self.manager.state["pools"], record.get("target") or options.get("target"))
            root = runtime.activate(pool)
            # Use the same verified pool and exclusive lease for the export
            # and the subsequent Restic snapshot, including the first run.
            databases = []
            if action != "backup_check":
                for key, spec in self.catalog.items():
                    if not spec.get("database"):
                        continue
                    package_record = self.records.get(key, {})
                    if package_record.get("installed") or package_record.get("owner"):
                        databases.append(self.package(spec, pool, root, package_record))
                    else:
                        # A missing journal must never silently omit an existing DB.
                        check(not (root / "applications" / key / "state/database").exists(),
                              "[AS-2219] Datenbank ohne Paketzuordnung gefunden. Paketstatus prüfen.")
            data_backup.execute(record, self.manager.state["pools"], self.manager.directory,
                                action, options, self.save, databases=databases)
            record.update(state="Bereit", operation="", step="", interrupted="")
        except Exception as error:
            message = str(error) if isinstance(error, StorageError) else "[AS-2218] Sicherungsauftrag fehlgeschlagen. Ziel und Speicherplatz prüfen."
            record.update(state="Fehler", operation="", error=message)
            logging.error("DATA-Sicherung · %s", message)
        finally:
            if token is not None:
                data_backup.attempt.reset(token)
            with self.lock:
                try:
                    metrics = self.resources.finish_job() if self.resources else None
                    elapsed = time.monotonic()-self.backup_started
                    if io_start and record.get("current_run"):
                        io_end = backup_health.io_counters(self.manager.state["pools"], record.get("target"))
                        record["current_run"].update(backup_health.io_rates(io_start,io_end,elapsed))
                    backup_health.finish(record, elapsed, metrics)
                    self.backup_started = None
                    self.save()
                finally:
                    lease.close()
                    self.running = False

    def execute(self, lease, spec, pool, record, action, domain):
        previous = record["state"]
        automatic = action == "tick"
        try:
            root = runtime.activate(pool)
            pkg = self.package(spec, pool, root, record)
            # Check even an empty catalogue: a foreign workload must never
            # be treated as ours. Allow explicit stop and database exports.
            if action not in ("stop", "dump"):
                pkg.check_inventory()
                # Clear only our own resolved inventory alarm. Keep the
                # history and any unrelated interrupted job intact.
                if automatic and record.get("error", "").startswith("[AS-2105]"):
                    record["error"] = ""
                    self.save()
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
            if automatic and action == "start" and record.get("configured") and not record.get("pending"):
                # The next timer tick may retry a transient boot failure.
                # Never turn an update or explicit stop into an automatic start.
                record.update(state="Start ausstehend", interrupted="")
            elif action in ("dump", "check", "defaults", "repair") or (action == "update" and not record.get("updating")):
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
