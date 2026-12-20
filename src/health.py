# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Shared, bounded application checks. Requests only read snapshots."""

from copy import deepcopy
from datetime import datetime
import subprocess
import threading
import time

import backup_health
import docker_host
import probes
from packages_host import timestamp
from storage import StorageError

INTERVALS = dict(engine=15, cloud=30, public=300, db=30, redis=30, cron=60, data=60,
                 redis_write=300, db_stats=300, redis_stats=300, size=3600, db_size=3600,
                 logs=60, db_logs=60, office=60, office_public=300, integration=300,
                 capacity=60, repository=21600, technical=300)
NAMES = dict(nextcloud="Nextcloud", office="Collabora Online", backupserver="BackupServer")
REQUIRED = dict(nextcloud=("engine","cloud","db","redis","redis_write","cron","data"),
                office=("engine","office","integration"), backupserver=("engine","capacity","repository"))
EXTRA = dict(nextcloud=("public","size","db_size","db_stats","redis_stats","logs","db_logs"),
             office=("office_public",), backupserver=())
MESSAGES = dict(engine="Docker-Dienst nicht erreichbar.", cloud="Nextcloud antwortet nicht mit einem gültigen Status.",
                public="Öffentlicher HTTPS-Zugriff aus dem Servernetz fehlgeschlagen.",
                db="MariaDB-Anmeldung oder Zugriff auf die Anwendungstabelle fehlgeschlagen.",
                redis="Redis-Anmeldung oder PING fehlgeschlagen.", redis_write="Redis-Schreib- und Lesetest fehlgeschlagen.",
                cron="Hintergrundaufgaben nicht prüfbar.", data="Nextcloud-Datenverzeichnis nicht beschreibbar.",
                office="Discovery oder Capabilities fehlerhaft.", office_public="Öffentlicher Office-Zugriff fehlgeschlagen.",
                integration="Office-Anbindung nicht prüfbar.", capacity="Backupdatenträger nicht verfügbar.",
                repository="Repository oder Schlüssel nicht lesbar.", size="Datenbestand nicht messbar.",
                db_size="Datenbankgröße nicht messbar.", db_stats="MariaDB-Statistik fehlt.",
                redis_stats="Redis-Statistik fehlt.", logs="Nextcloud-Protokoll nicht verfügbar.",
                db_logs="MariaDB-Protokoll nicht verfügbar.")


class Observations:
    def __init__(self):
        self.rows = {}
        self.events = {}
        self.failures = {}

    def diagnose(self, key, level=None, message="", component=None):
        # Keep a bounded entry per code. A continuing fault is one incident.
        old = self.events.get(key)
        if level:
            now = timestamp()
            if not old or not old["active"]:
                old = dict(code=key.upper(), component=component or key, first_seen=now, occurrences=0)
                self.events[key] = old
            old.update(severity=level, active=True, last_seen=now, occurrences=old["occurrences"]+1,
                       message=message, resolved_at=None)
        elif old and old["active"]:
            old.update(active=False, resolved_at=timestamp())

    def observe(self, key, metrics, latency, fault=None):
        row = dict(checked_at=timestamp(), tick=time.monotonic(), latency_ms=round(latency, 1),
                   metrics=metrics, state="ready")
        self.rows[key] = row
        if fault:
            self.failures[key] = self.failures.get(key, 0)+1
            row["state"] = "unknown"
            if not fault.immediate and self.failures[key] < 2:
                return
            self.diagnose(key, fault.severity, fault.message)
            if fault.severity == "fatal" or key == "cloud" and fault.severity == "error":
                row["state"] = "not_ready"
            elif key == "cron" and fault.severity == "warning" and fault.immediate:
                row["state"] = "ready"
            elif key == "cloud" and fault.severity == "info":
                row["state"] = "initializing"
            return
        self.failures[key] = 0
        self.diagnose(key)
        if key == "integration":
            # Custom routes or CIDR entries may work. Report deviations from
            # the managed defaults without claiming a document failed to open.
            self.diagnose("office_callback", "warning" if metrics.get("callback") is False else None,
                          "WOPI-Rückrufadresse weicht von http://cloud ab.", key)
            self.diagnose("office_allowlist", "warning" if metrics.get("allowlist") is False else None,
                          "Die feste Collabora-IP fehlt als Einzeleintrag in der WOPI-Freigabeliste.", key)
        if key == "cron" and "delayed" in metrics:
            self.diagnose("cron_delay", "warning" if metrics["delayed"] else None,
                          "Kein aktueller Cron-Nachweis seit 15 Minuten.", key)
        if key in ("redis_stats","db_stats"):
            for field, text in (("evicted_keys","Redis hat Schlüssel verdrängt."),
                                ("Slow_queries","MariaDB meldet langsame Abfragen."),
                                ("Innodb_deadlocks","MariaDB meldet Deadlocks.")):
                if field in metrics.get("delta", {}):
                    self.diagnose(field, "warning" if metrics["delta"][field] else None, text, key)
            if key == "redis_stats" and metrics.get("maxmemory") and metrics.get("used_memory") is not None:
                full = int(metrics["used_memory"]) >= int(metrics["maxmemory"])
                self.diagnose("redis_limit", "warning" if full else None, "Redis-Speicherlimit erreicht.", key)

    def app(self, name, override=None):
        keys = REQUIRED[name] + EXTRA[name]
        rows = {}
        for key in keys:
            row = self.rows.get(key, dict(state="unknown", metrics={})).copy()
            if time.monotonic()-row.pop("tick", 0) > INTERVALS[key]*2+15:
                row.update(state="unknown", stale=True)
            rows[key] = row
        states = [rows[k]["state"] for k in REQUIRED[name]]
        state = next((s for s in ("not_ready","initializing","unknown") if s in states), "ready")
        events = [v for v in self.events.values() if v["component"] in keys or v["component"] == name]
        if override:
            events = [v for v in events if not v["active"]]
        active = [v for v in events if v["active"]]
        if any(v["severity"] == "fatal" for v in active):
            state = "not_ready"
        return dict(application_id=name, display_name=NAMES[name], operational_state=override or state,
                    checked_at=max((r.get("checked_at","") for r in rows.values()), default=""),
                    diagnostics=events, components=rows, metrics={},
                    counts={s:sum(v["severity"]==s for v in active) for s in ("warning","error","fatal")})


class Monitor:
    def __init__(self, controller):
        self.controller = controller
        self.stop = threading.Event()
        self.lock = threading.RLock()
        self.cache = Observations()
        self.cloud = probes.Cloud()
        self.services = {}
        self.busy = set()
        self.due = {}
        self.generation = None
        self.technical = None
        self.success = {}
        self.last_attempt = None
        self.storage_identity = None

    def records(self):
        with self.controller.lock:
            return deepcopy(self.controller.records)

    def snapshot(self):
        records = self.records()
        nc, backup = records.get("nextcloud", {}), records.get("restic", {})
        maintenance = self.controller.manager.busy()
        apps = {}
        with self.lock:
            for name in NAMES:
                record = backup if name == "backupserver" else nc
                if not record.get("installed"):
                    continue
                override = None
                if maintenance or record.get("operation") in ("update","recover","restart","stop","remove","purge"):
                    override = "maintenance"
                elif name != "backupserver":
                    if record.get("desired") is False:
                        override = "disabled"
                    elif record.get("operation") in ("install","start") or not record.get("configured"):
                        override = "initializing"
                app = self.cache.app(name, override)
                # Keep the native Office checks intact. Explain inherited
                # readiness without counting a Nextcloud failure twice.
                if name == "office" and not override and app["operational_state"] != "not_ready":
                    cloud = apps["nextcloud"]
                    if cloud["operational_state"] != "ready":
                        app["operational_state"] = cloud["operational_state"]
                        app["dependency"] = dict(
                            name="nextcloud",
                            components=[k for k in REQUIRED["nextcloud"]
                                        if cloud["components"][k]["state"] != "ready"])

                app["last_success"] = self.success.get(name)
                apps[name] = app
            if "backupserver" in apps:
                plan = backup_health.schedule(backup, datetime.now())
                m = apps["backupserver"]["metrics"]
                m.update(plan, **{k:backup.get(k) for k in ("success","bytes","files","history","checked",
                         "current_run","databases","integrity","versions")})
                m.update(dump_metrics=nc.get("dump_metrics"), dump_success=nc.get("success"), dump_attempt=nc.get("attempt"),
                         dump_failed=bool(nc.get("dump_error")))
                if backup.get("success"):
                    m["age_seconds"] = max(0, int(time.time()-datetime.fromisoformat(backup["success"]).timestamp()))
                if m.get("current_run") and self.controller.backup_started is not None:
                    m["current_run"]["duration_seconds"] = time.monotonic()-self.controller.backup_started
                latest = m.get("current_run") or (m.get("history") or [{}])[-1]
                if latest.get("interval_seconds") and latest.get("duration_seconds") is not None:
                    m["interval_utilization_percent"] = 100 * latest["duration_seconds"] / latest["interval_seconds"]
            engine = self.cache.app("nextcloud")["components"]["engine"]["state"]
            return deepcopy(dict(schema_version=1, applications=apps, engine=engine))

    def budget(self, backup, nc):
        row = backup.get("current_run") or (backup.get("history") or [{}])[-1]
        seconds = row.get("duration_seconds")
        if backup.get("current_run") and self.controller.backup_started is not None:
            seconds = time.monotonic()-self.controller.backup_started
        if row.get("action") != "backup_check":
            severity = backup_health.duration_level(seconds, row.get("interval_seconds"))
            text = "Sicherungsintervall überschritten. Zeitplan und Durchsatz prüfen." if severity=="error" else "Mindestens 75 % des Sicherungsintervalls benötigt."
            self.cache.diagnose("backup_duration", severity, text, "backupserver")
        history = backup.get("history") or [{}]
        last = history[-1]
        failed = last.get("status") in ("failed","partial","interrupted")
        self.cache.diagnose("backup_attempt", "error" if failed else None, "Letzte Sicherung unvollständig oder fehlgeschlagen.", "backupserver")
        check = backup.get("integrity", {}).get("status")
        self.cache.diagnose("integrity", "error" if check and check!="success" else None, "Integritätsprüfung fehlgeschlagen.", "backupserver")
        self.cache.diagnose("dump", "error" if nc.get("dump_error") else None, "Datenbankexport fehlgeschlagen.", "backupserver")
        plan = backup_health.schedule(backup, datetime.now())
        stale = False
        if plan.get("planned") and not backup.get("operation"):
            due = datetime.fromisoformat(plan["planned"]).timestamp()
            last_time = backup.get("success") or backup.get("attempt")
            stale = due < time.time()-120 and (not last_time or datetime.fromisoformat(last_time).timestamp() < due)
        self.cache.diagnose("missed", "error" if stale or last.get("missed") else None,
                            "Sicherungstermin verpasst oder Sicherungsstand veraltet.", "backupserver")

    def probe(self, key, record, cloud, services):
        if key == "engine":
            # Query systemd first. A socket connection must never start a stopped engine.
            if not docker_host.active("docker.service"):
                raise probes.Fault("Docker-Dienst ist nicht aktiv.")
            result = probes.containers(record.get("owner"))
            return dict(running=[k for k,v in result.items() if v[1]=="running"]), result
        if key == "data":
            pool = docker_host.select(self.controller.manager.state)
            mount = docker_host.binding(pool)
            if pool["uuid"] != record.get("pool") or not docker_host.host.mounted(mount["path"],pool["uuid"],"@docker"):
                raise probes.Fault("Nextcloud-Datenträger nicht eingehängt.", immediate=True)
        if key == "capacity":
            try:
                result = backup_health.capacity(self.controller.manager.state["pools"], record)
            except PermissionError:
                raise probes.Fault("Backupdatenträger schreibgeschützt.", immediate=True)
            except (OSError, StorageError):
                raise probes.Fault(MESSAGES[key], immediate=True)
            if not result["free_bytes"]:
                raise probes.Fault("Backupdatenträger vollständig belegt.", immediate=True)
            return result, None
        if key == "repository":
            if not docker_host.active("docker.service"):
                raise probes.Fault("Repository ohne Docker nicht prüfbar.", "warning")
            info = backup_health.repository(self.controller, record)
            if not info["has_snapshots"] and record.get("success"):
                raise probes.Fault("Keine Sicherungsstände im Repository.", "error")
            return info, None
        if key == "technical":
            return self.controller.status(), None
        return cloud.check(key, record, self.controller.catalog["nextcloud"], services), None

    def worker(self, key, record, generation, cloud, services):
        start = time.monotonic()
        result, found, fault = {}, None, None
        essential = any(key in keys for keys in REQUIRED.values())
        try:
            try:
                result, found = self.probe(key, record, cloud, services)
            except probes.Fault as problem:
                fault = problem
                if key in ("public", "office_public"):
                    fault = probes.Fault(problem.message, "error")
                elif not essential and problem.severity == "fatal":
                    # A failed optional probe must not block recovery of the
                    # application until the next hourly size measurement.
                    fault = probes.Fault(MESSAGES[key], "warning")
            except (OSError, StorageError, ValueError, KeyError, subprocess.TimeoutExpired, probes.ElementTree.ParseError) as problem:
                # The exclusive lease belongs to a job or installer. A busy
                # lease gives no evidence that the repository failed.
                if key == "repository" and str(problem).startswith("[AS-1101]"):
                    with self.lock:
                        self.due[key] = time.monotonic()+60
                    return
                fault = probes.Fault(MESSAGES.get(key,"Technische Daten fehlen."), "fatal" if essential else "warning")
            except Exception:
                fault = probes.Fault("Interner Prüffehler.", "warning", True)
            with self.lock:
                if generation != self.generation:
                    return
                if key == "technical":
                    self.technical = result or None
                    return
                if key == "engine":
                    self.services = found or {}
                self.cache.observe(key, result, (time.monotonic()-start)*1000, fault)
                if fault and INTERVALS[key] > 60:
                    self.due[key] = time.monotonic()+60
        finally:
            with self.lock:
                self.busy.discard(key)

    def tick(self):
        records = self.records()
        nc, backup = records.get("nextcloud", {}), records.get("restic", {})
        active = nc.get("installed") and nc.get("desired") and nc.get("configured")
        generation = (nc.get("owner"), nc.get("domain"), bool(active), nc.get("operation") in ("install","update","recover","stop","restart","purge","remove"),
                      backup.get("repository"))
        now = time.monotonic()
        if self.controller.manager.busy():
            return
        with self.lock:
            identity = tuple(p["uuid"] for p in self.controller.manager.state["pools"] if "DOCKER" in p["flags"])
            if identity != self.storage_identity:
                self.storage_identity = identity
                self.due["technical"] = 0
                self.technical = None
            if generation != self.generation:
                self.generation = generation
                self.cache, self.cloud = Observations(), probes.Cloud()
                self.due, self.success, self.services = {}, {}, {}
                self.technical = None
            if backup.get("installed") and now >= self.due.get("budget", 0):
                self.budget(backup, nc)
                self.due["budget"] = now+10
            if backup.get("attempt") != self.last_attempt and not self.controller.running:
                self.last_attempt = backup.get("attempt")
                self.due["repository"] = self.due["capacity"] = 0
            for key, period in INTERVALS.items():
                if key in self.busy or now < self.due.get(key,0):
                    continue
                if key in ("capacity","repository"):
                    if not backup.get("installed") or key == "repository" and self.controller.running:
                        continue
                elif key == "technical":
                    if self.controller.running:
                        continue
                elif key != "engine":
                    if not active or nc.get("operation") in ("update","recover","restart","stop","remove","purge"):
                        continue
                    if self.cache.rows.get("engine", {}).get("state") != "ready":
                        continue
                    # Stagger heavy initial work after the basic function checks.
                    if len(self.busy - {"technical","size","repository"}) >= 4:
                        continue
                self.busy.add(key)
                self.due[key] = now+period
                record = backup if key in ("capacity","repository") else nc
                threading.Thread(target=self.worker, args=(key, record, generation, self.cloud, self.services),
                                 name="health-"+key, daemon=True).start()
        for name, app in self.snapshot()["applications"].items():
            if app["operational_state"] == "ready":
                with self.lock:
                    self.success[name] = max(app["components"][k]["checked_at"] for k in REQUIRED[name])

    def run(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception:
                import logging
                logging.warning("Anwendungsprüfung unterbrochen. Statusdaten prüfen.")
            self.stop.wait(1)
