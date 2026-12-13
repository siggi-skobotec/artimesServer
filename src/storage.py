# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Phase 2. Pure plan validation and the daemon's single storage writer."""

from copy import deepcopy
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import re
import secrets
from threading import RLock, Thread
import time
import uuid


# The mode determines both profiles. No caller can supply tool arguments.
PROFILES = {
    "SINGLE": (1, "single", "dup"),
    "RAID1": (2, "raid1", "raid1"),
    "RAID1C3": (3, "raid1c3", "raid1c3"),
    "RAID0": (2, "raid0", "raid1"),
}
FLAGS = ("DATA", "DOCKER", "BACKUP")
WARNING = """ACHTUNG – VOLLSTÄNDIGER DATENVERLUST

Alle vorhandenen Partitionen, Dateisysteme und Daten auf den nachfolgend aufgeführten Datenträgern werden gelöscht.
Dies betrifft auch bisher nicht erkannte oder nicht unterstützte Dateisysteme sowie vorhandene RAID- und LVM-Konfigurationen.
Die Operation kann nicht rückgängig gemacht werden.
Der Systemdatenträger und alle nicht ausgewählten Datenträger bleiben unverändert."""


class StorageError(Exception):
    """Only operator-facing diagnostics may cross the daemon boundary."""

    def __init__(self, message: str, code: int = 0):
        # A daemon response already contains the original public identifier.
        # Never derive IDs from translated text, device names or line numbers.
        super().__init__(f"[AS-{code}] {message}" if code else message)


def require(condition, message: str, code: int) -> None:
    if not condition:
        raise StorageError(message, code)


def digest(value) -> str:
    """Bind all configuration fields, including physical attachment evidence."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def capacity(mode: str, sizes: list[int]) -> int:
    """Estimate usable bytes before GPT, metadata, chunk and reserve overhead."""
    if mode == "SINGLE":
        return sizes[0]
    if mode == "RAID0":
        # Conservative full-width stripe estimate for unequal devices.
        return min(sizes) * len(sizes)

    # Every byte needs independent copies. Excluding the k largest devices
    # leaves at least (copies - k) copies that must fit on the remaining ones.
    copies = PROFILES[mode][0]
    ordered = sorted(sizes, reverse=True)
    return min(sum(ordered[k:]) // (copies - k) for k in range(copies))


def specification(item: dict) -> dict:
    """Normalize order so equivalent drafts are true no-ops."""
    require(isinstance(item, dict), "Ungültiger Verbund.", 1001)
    require(set(item) <= {"name", "devices", "mode", "flags"}, "Unbekanntes Planfeld.", 1002)
    name = item.get("name")
    require(isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,255}", name),
            "Name ungültig. Erlaubt sind A–Z, a–z, 0–9, - und _.", 1003)
    devices = item.get("devices")
    flags = item.get("flags")
    for values in (devices, flags):
        require(isinstance(values, list) and values and all(isinstance(s, str) for s in values),
                "Mindestens einen Datenträger und einen Zweck auswählen.", 1004)
        require(len(set(values)) == len(values), "Doppelte Zuordnung im Verbund.", 1005)
    require(set(flags) <= set(FLAGS), "Unbekannter Verwendungszweck.", 1006)
    mode = item.get("mode", "SINGLE" if len(devices) == 1 else "RAID1")
    require(isinstance(mode, str) and mode in PROFILES, "Ungültiger RAID-Modus.", 1007)
    count = PROFILES[mode][0]
    require(len(devices) >= count, f"{mode} benötigt mindestens {count} Datenträger.", 1008)
    if mode == "SINGLE":
        require(len(devices) == 1, "SINGLE benötigt genau einen Datenträger.", 1009)
    return dict(name=name, devices=sorted(devices), mode=mode, flags=sorted(flags))


def spec_of(pool: dict) -> dict:
    return {key: pool[key] for key in ("name", "devices", "mode", "flags")}


def available(disks: list[dict], key: str) -> dict:
    matches = [disk for disk in disks if disk["key"] == key]
    require(key and len(matches) == 1, "Datenträger fehlt oder Kennung ist mehrdeutig.", 1010)
    disk = matches[0]
    require(disk["system"] is False, "Systemdatenträger sind immer gesperrt.", 1011)
    require(not disk["blocked"], f"{disk['path']} gesperrt: {disk['blocked']}", 1012)
    return disk


def build_plan(items: list, disks: list, existing: list) -> list:
    """Only add pools. Omission never deletes a live pool or releases its members."""
    require(isinstance(items, list) and len(items) <= 64, "Ungültige Verbundliste.", 1013)
    live = {p["name"].casefold(): p for p in existing}
    taken = {key for p in existing for key in p["devices"]}
    docker = any("DOCKER" in p["flags"] for p in existing)
    names = set()
    result = []
    for item in items:
        spec = specification(item)
        name = spec["name"]
        folded = name.casefold()
        require(folded not in names, "Verbundname mehrfach vergeben.", 1014)
        names.add(folded)
        if folded in live:
            require(spec == spec_of(live[folded]), "Änderung bestehender Verbünde nicht unterstützt.", 1015)
            continue

        require(not taken.intersection(spec["devices"]), "Datenträger bereits zugeordnet.", 1016)
        taken.update(spec["devices"])
        if "DOCKER" in spec["flags"]:
            require(not docker, "Nur ein DOCKER-Verbund ist zulässig.", 1017)
            docker = True

        members = [deepcopy(available(disks, key)) for key in spec["devices"]]
        sizes = [member["size"] for member in members]
        mounts = {flag: f"/srv/{flag.lower()}/{name}" for flag in spec["flags"]}
        result.append(dict(**spec, id=str(uuid.uuid4()), filesystem="btrfs", uuid=None,
                           expected_uuid=str(uuid.uuid4()),
                           members=members, mounts=mounts, gross=sum(sizes),
                           net=capacity(spec["mode"], sizes), state="PLANNED"))
    return result


def atomic(path: Path, content: bytes, mode: int = 0o600) -> None:
    """Commit a complete file and its directory entry before the next step."""
    import tempfile
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(stream.name)
    try:
        with stream:
            if os.name == "posix" and path.exists():
                info = path.stat()
                os.fchown(stream.fileno(), info.st_uid, info.st_gid)
            tmp.chmod(mode)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
        if os.name == "posix":
            fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        tmp.unlink(missing_ok=True)


class Manager:
    """One daemon owns the plans, maintenance marker and durable operation log."""

    def __init__(self, host, directory: Path):
        self.host = host
        self.directory = directory
        self.path = directory / "storage.json"
        self.marker = directory / "maintenance"
        self.lock = RLock()
        self.pending = {}
        self.running = False
        self.lease = None
        self.state = dict(pools=[], job=None)
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
            require(isinstance(self.state, dict) and set(self.state) == {"pools", "job"},
                    "Unbekanntes Speicherjournal.", 1018)
            require(isinstance(self.state["pools"], list), "Ungültige Verbundliste.", 1019)
        elif self.marker.exists() or any(directory.glob("job-*.json")):
            raise StorageError("Speicherjournal fehlt trotz früherer Vorgänge.", 1020)

    def save(self) -> None:
        atomic(self.path, json.dumps(self.state, ensure_ascii=False, indent=2).encode())

    def busy(self) -> bool:
        if self.running or self.marker.exists():
            return True
        job = self.state["job"]
        return job is not None and job["state"] not in ("READY", "CANCELLED")

    def status(self) -> dict:
        with self.lock:
            data = deepcopy(self.state)
            data.update(maintenance=self.busy(), running=self.running)
            job = data["job"]
            if job and data["maintenance"] and not self.running:
                # Bind browser actions to this exact failure, even after
                # another retry of the same job from a second browser tab.
                data["checkpoint"] = digest(job)
                # Old releases stored only the expected profile. Keep the
                # historical log intact and never invent an observed value.
                if re.fullmatch(r"(Data|Metadata)-Profil muss [a-z0-9]+ sein\.", job["error"]):
                    job["error"] = (
                        "[AS-1900] " + job["error"] +
                        " Die frühere Version hat den Messwert nicht gespeichert und "
                        "konnte Großschreibung als Abweichung werten. Bitte fortsetzen, "
                        "um das vorhandene Dateisystem erneut zu prüfen.")
        # Read-only checks never attempt to repair or format missing media.
        for pool in data["pools"]:
            pool["state"] = self.host.condition(pool)
            # Capacity is a live observation, never part of a stored plan.
            if pool["state"] == "READY":
                pool["usage"] = self.host.pool_usage(pool)
        return data

    def plan(self, owner: str, items: list) -> dict:
        with self.lock:
            require(not self.busy(), "Wartungsmodus aktiv. Vorgang prüfen.", 1021)
            self.pending.pop(owner, None)
            pools = build_plan(items, self.host.scan(), self.state["pools"])
            if not pools:
                return dict(pools=[], token="", warning="")
            self.host.preflight(pools)
            token = secrets.token_hex(24)
            self.pending[owner] = (time.monotonic() + 600, token, digest(pools), pools)
            return dict(pools=deepcopy(pools), token=token, warning=WARNING)

    def apply(self, owner: str, token: str) -> dict:
        """Consume the exact preview once. No new configuration is accepted here."""
        with self.lock:
            require(not self.busy(), "Wartungsmodus aktiv.", 1022)
            pending = self.pending.pop(owner, None)
            require(pending and pending[0] > time.monotonic(), "Plan abgelaufen. Neu prüfen.", 1023)
            _, expected, fingerprint, pools = pending
            require(isinstance(token, str) and token == expected and digest(pools) == fingerprint,
                    "Bestätigung passt nicht zum Plan.", 1024)
            live = self.host.scan()
            for pool in pools:
                for member in pool["members"]:
                    require(available(live, member["key"]) == member,
                            "Identität oder Topologie geändert. Neu planen.", 1025)
            self.host.preflight(pools)
            self.pending.clear()

            # Capture prior activity before installing any unit dependencies.
            # No device changes until the journal and boot interlocks are durable.
            self.lease = self.host.acquire()
            try:
                previous = self.state["job"]
                if previous:
                    history = self.directory / ("job-" + previous["id"] + ".json")
                    atomic(history, json.dumps(previous).encode())
                try:
                    services = self.host.consumers()
                except StorageError as error:
                    # This diagnostic is only valid before the job is created.
                    # Later failures may already have changed partition tables.
                    raise StorageError(
                        f"Dienstprüfung fehlgeschlagen. Keine Datenträger geändert. {error} "
                        "Serverprotokoll mit „sudo journalctl -u artimes-rctrl -n 50“ ansehen.", 1026
                    ) from None
                self.state["job"] = dict(id=str(uuid.uuid4()), plan=fingerprint, pools=pools,
                                         services=services, state="PREPARING", log=[], last="", error="")
                self.save()
                atomic(self.marker, fingerprint.encode())
                return self.start(False)
            except Exception:
                self.lease.close()
                raise

    def start(self, recovery: bool) -> dict:
        self.running = True
        worker = Thread(target=self.execute, args=(recovery,), daemon=False)
        try:
            worker.start()
        except RuntimeError:
            self.running = False
            raise StorageError("Speicherauftrag konnte nicht gestartet werden.", 1027) from None
        return {"job": self.state["job"]["id"]}

    def interrupted(self, checkpoint: str | None) -> dict:
        """Caller holds the manager lock. Only local root can omit a checkpoint."""
        job = self.state["job"]
        require(job and self.busy() and not self.running, "Kein unterbrochener Vorgang.", 1028)
        require(checkpoint is None or checkpoint == digest(job),
                "Auftrag inzwischen geändert. Bitte den Status aktualisieren.", 1029)
        if self.marker.exists():
            require(self.marker.read_text(encoding="ascii") == job["plan"],
                    "Wartungssperre gehört zu einem anderen Auftrag. Journal prüfen.", 1030)
        return job

    def cancel(self, checkpoint: str) -> dict:
        """Retire an unpublished job without modifying any disk or mount."""
        with self.lock, self.host.acquire():
            job = self.interrupted(checkpoint)
            committed = {p["id"] for p in self.state["pools"]}
            require(not any(p["id"] in committed for p in job["pools"]),
                    "Verbund bereits übernommen. Bitte die Prüfung fortsetzen.", 1031)
            # Keep the marker until cleanup and its terminal state are durable.
            # A crash before unlink can safely repeat this exact cleanup.
            for pool in self.state["pools"]:
                if pool["flags"] != ["BACKUP"]:
                    require(self.host.condition(pool) == "READY",
                            f"Bestehender Verbund {pool['name']} nicht bereit. Mounts prüfen.", 1034)
            self.host.cancel_unpublished(job["pools"], job["services"])
            self.pending.clear()
            updated = deepcopy(job)
            note = "Abgebrochen. Bisherige Änderungen bleiben bestehen. Dienste nicht neu gestartet."
            updated.update(state="CANCELLED", last=note, error="")
            updated["log"].append([int(time.time()), "CANCELLED", note])
            self.state["job"] = updated
            try:
                self.save()
            except Exception:
                self.state["job"] = job
                raise
            self.marker.unlink(missing_ok=True)
            return {"job": updated["id"]}

    def resume(self, checkpoint: str | None = None) -> dict:
        """Never replay a partition or format command."""
        with self.lock:
            job = self.interrupted(checkpoint)
            require(job["state"] != "CANCELLED", "Abbruch abschließen. Auftrag nicht fortsetzbar.", 1032)
            # A crash can occur after mkfs returns but before recording its
            # result. Only adopt the precommitted UUID on the exact new GPTs.
            for pool in job["pools"]:
                if not pool["uuid"]:
                    require(all("partition" in m for m in pool["members"]),
                            "Partitionierung unvollständig. Manuelle Prüfung erforderlich.", 1033)
                    candidate = dict(pool, uuid=pool["expected_uuid"])
                    self.host.identity_map(candidate)
            self.lease = self.host.acquire()
            try:
                for pool in job["pools"]:
                    if not pool["uuid"]:
                        pool["uuid"] = pool["expected_uuid"]
                atomic(self.marker, job["plan"].encode())
                return self.start(True)
            except Exception:
                self.lease.close()
                raise

    def step(self, pool, phase, label, action, *args):
        """Checkpoints distinguish a command in progress from a completed one."""
        with self.lock:
            job = self.state["job"]
            job["state"] = phase
            if pool:
                pool["state"] = phase
                label = pool["name"] + " · " + label
            job["log"].append([int(time.time()), phase, label])
            self.save()
        result = action(*args)
        with self.lock:
            job["last"] = label
            self.save()
        return result

    def execute(self, recovery: bool) -> None:
        job = self.state["job"]
        pool = None
        try:
            complete = {p["id"]: p for p in self.state["pools"] + job["pools"]}
            self.step(None, "PREPARING", "Startsperren einrichten", self.host.guard,
                      list(complete.values()), self.marker, job["services"])
            self.step(None, "PREPARING", "Dienste anhalten", self.host.stop, job["services"])
            if not recovery:
                self.step(None, "PREPARING", "Geräte freigeben", self.host.release, job["pools"])
                # Check the final host paths after unmounting selected media,
                # before changing the first partition table.
                for pool in job["pools"]:
                    self.step(pool, "PREPARING", "Mountschutz prüfen", self.host.protect_targets, pool)
                for pool in job["pools"]:
                    for member in pool["members"]:
                        member["partition"] = self.step(
                            pool, "PARTITIONING", "GPT " + member["path"], self.host.partition, member)
                    fsid = self.step(pool, "FORMATTING", "Btrfs", self.host.format_pool, pool)
                    with self.lock:
                        pool["uuid"] = fsid
                        self.save()

            for pool in job["pools"]:
                self.step(pool, "MOUNTING", "Subvolumes und Mounts", self.host.mount_pool, pool)
                self.step(pool, "VERIFYING", "Speicher prüfen", self.host.verify, pool)

            with self.lock:
                # A crash during final activation may already have saved the pools.
                complete = {p["id"]: p for p in self.state["pools"]}
                for pool in job["pools"]:
                    pool["state"] = "READY"
                    complete[pool["id"]] = deepcopy(pool)
                self.state["pools"] = list(complete.values())
                self.save()

            self.step(None, "VERIFYING", "Dienstabhängigkeiten prüfen", self.host.dependencies,
                      job["services"], self.state["pools"])
            # Install every mount dependency before releasing the boot guard.
            self.marker.unlink()
            self.step(None, "VERIFYING", "Dienste starten und prüfen", self.host.restart,
                      job["services"])
            with self.lock:
                job.update(state="READY", error="", last="Dienste freigegeben")
                job["log"].append([int(time.time()), "READY", job["last"]])
                self.save()
        except Exception as error:
            # A failed job is deliberately sticky across daemon and host restarts.
            with self.lock:
                if pool:
                    pool["state"] = "ERROR"
                detail = str(error)[:1000]
                if not isinstance(error, StorageError):
                    logging.exception("Storage job %s failed", job["id"])
                    detail = "[AS-1901] Unerwarteter Fehler. Serverprotokoll mit Auftrags-ID prüfen."
                logging.error("Speicherauftrag %s · %s · %s", job["id"], job["state"], detail)
                job.update(state="ERROR", error=detail)
                job["log"].append([int(time.time()), "ERROR", job["error"]])
                atomic(self.marker, job["plan"].encode())
                self.save()
            try:
                self.host.stop(job["services"])
            except (OSError, StorageError) as stop_error:
                with self.lock:
                    job["log"].append([int(time.time()), "ERROR", str(stop_error)[:1000]])
                    self.save()
        finally:
            with self.lock:
                self.lease.close()
                self.running = False
