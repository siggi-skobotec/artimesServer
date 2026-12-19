# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Observe the existing Restic transaction. Never schedule a second backup."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import uuid

import data_backup
from packages_host import timestamp
from storage import StorageError


def duration_level(seconds, budget):
    if seconds is None or seconds < 0 or not budget:
        return None
    if seconds > budget:
        return "error"
    if seconds >= budget * .75:
        return "warning"
    return None


def schedule(record: dict, now: datetime) -> dict:
    # slot() uses local wall time. Attach the host's zone separately to each
    # endpoint, so a DST transition changes the actual available seconds.
    latest = data_backup.slot(record, now)
    if not latest:
        return dict(interval_seconds=0)
    begin = datetime.fromisoformat(latest)
    end = begin + timedelta(hours=record["schedule"]["interval"])
    return dict(planned=begin.astimezone(timezone.utc).isoformat(),
                next=end.astimezone(timezone.utc).isoformat(),
                interval_seconds=end.timestamp()-begin.timestamp())


def start(record, action, options, now):
    if action == "backup_init":
        plan = schedule(dict(repository=True, schedule=options.get("schedule", {})), now)
    else:
        plan = schedule(record, now)
    record["current_run"] = dict(id=uuid.uuid4().hex, action=action, started=timestamp(),
                                 status="running", **plan)


def finish(record, elapsed, resources=None, interrupted=False):
    row = record.pop("current_run", None)
    if not row:
        return
    row.update(ended=timestamp(), duration_seconds=elapsed, resources=resources)
    error = record.get("error")
    if interrupted:
        row.update(status="interrupted", reason="Dienst unterbrochen", ended=None)
    elif error:
        row.update(status="partial" if row.get("exit_code") == 3 else "failed", reason=error)
    else:
        row.update(status="success")
    if row["action"] == "backup_check":
        record["integrity"] = row
        return
    if elapsed and elapsed > 0:
        for src, dst in (("total_bytes_processed","logical_MB_s"), ("data_added_packed","packed_MB_s")):
            if row.get(src) is not None:
                row[dst] = row[src] / elapsed / 1_000_000
    if row.get("next") and row["ended"] and row["next"] <= row["ended"]:
        row["missed"] = True
        # Coalesce elapsed slots. The timer resumes at the next future slot.
        record["last_slot"] = data_backup.slot(record, datetime.now())
    record["history"] = (record.get("history", []) + [row])[-40:]


def capacity(pools, record):
    _, target = data_backup.select(pools, record["target"])
    path = data_backup.mount(target, "BACKUP")
    stat = os.statvfs(path)
    if stat.f_flag & os.ST_RDONLY or not os.access(path, os.W_OK):
        raise PermissionError()
    return dict(total_bytes=stat.f_blocks * stat.f_frsize,
                used_bytes=(stat.f_blocks-stat.f_bfree)*stat.f_frsize,
                free_bytes=stat.f_bavail * stat.f_frsize)


def repository(controller, record):
    # A short, read-only metadata check shares the storage lease. Never
    # remove a lock, initialize a repository or pull an image from a probe.
    lease = data_backup.host.acquire()
    try:
        _, target = data_backup.select(controller.manager.state["pools"], record["target"])
        repo = data_backup.mount(target, "BACKUP") / data_backup.REPO
        key = controller.manager.directory / "restic.key"
        data_backup.verify_repository(record, repo, key)
        output = data_backup.container(record["image"], key, repo, [], "snapshots", "--json",
                                       "--latest", "1", "--no-lock", monitor=True)
        snapshots = json.loads(output)
        if not isinstance(snapshots, list):
            raise ValueError()
        return dict(has_snapshots=bool(snapshots))
    finally:
        lease.close()

def io_counters(pools, target):
    """Use only the Btrfs member level, never add parent disks again."""
    counters = {}
    try:
        sources, destination = data_backup.select(pools, target)
        for pool in [*sources, destination]:
            devices = Path("/sys/fs/btrfs") / pool["uuid"] / "devices"
            for link in devices.iterdir():
                device = link.resolve(strict=True)
                stats = (device / "stat").read_text().split()
                # Linux block stat sectors are always 512 bytes.
                direction = "write" if pool is destination else "read"
                counters[direction, str(device)] = 512 * int(stats[6 if direction=="write" else 2])
    except (OSError, StorageError, ValueError, IndexError, KeyError):
        return {}
    return counters


def io_rates(start, end, seconds):
    if start.keys() != end.keys() or not seconds or seconds <= 0:
        return {}
    rates = {}
    for direction in ("read", "write"):
        changes = [end[k]-v for k,v in start.items() if k[0] == direction]
        if changes and min(changes) >= 0:
            rates[direction+"_MB_s"] = sum(changes) / seconds / 1_000_000
    return rates
