# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Single-subvolume checkpoints. The runtime store is never snapshotted."""

import json
from pathlib import Path
import re
import uuid

from docker_host import check, run
from packages_host import timestamp
from storage import StorageError


def identifier(path: Path) -> str:
    check(not path.is_symlink() and path.is_dir(), "[AS-2057] Subvolume fehlt oder ist verlinkt.")
    info = run("btrfs", "subvolume", "show", str(path))
    match = re.search(r"^\s*UUID:\s*([a-f0-9-]{36})\s*$", info, re.M)
    check(match, "[AS-2058] Subvolume-UUID fehlt.")
    return match[1]


def verify_tree(path: Path) -> str:
    # Btrfs does not recurse into nested subvolumes. Reject them rather than
    # publishing an incomplete checkpoint or deleting unrelated volumes.
    identity = identifier(path)
    check(not run("btrfs", "subvolume", "list", "-o", str(path)),
          "[AS-2059] Verschachteltes Subvolume im Paket. Wiederherstellung nicht eindeutig.")
    return identity


def location(pkg, point):
    folder = pkg.base / "snapshots"
    check(not folder.is_symlink() and re.fullmatch("[a-f0-9]{32}", point["id"]),
          "[AS-2060] Ungültiger Snapshot-Pfad.")
    return folder / point["id"]


def verified(pkg, point):
    target = location(pkg, point)
    check(verify_tree(target) == point["uuid"] and run("btrfs", "property", "get", str(target), "ro") == "ro=true",
          "[AS-2061] Wiederherstellungspunkt verändert.")
    return target


def create(pkg) -> dict:
    pkg.guard()
    check(not pkg.external(), "[AS-2062] ExApps oder weitere Container vorhanden. Update zurückgestellt.")
    check(not any(c["State"] == "running" for c in pkg.containers()), "[AS-2063] Paket läuft noch.")
    original = verify_tree(pkg.state)
    check(original == pkg.record["state_uuid"], "[AS-2064] Paket-Subvolume geändert.")
    point = dict(id=uuid.uuid4().hex, time=timestamp(), original=original)
    path = location(pkg, point)
    check(not path.exists() and not path.is_symlink(), "[AS-2065] Snapshot-Ziel belegt.")
    run("btrfs", "subvolume", "snapshot", "-r", str(pkg.state), str(path))
    point["uuid"] = identifier(path)
    verified(pkg, point)
    pkg.record["pending"] = point
    pkg.save()
    return point


def rollback(pkg):
    """Preserve the failed tree until a human can review it. Never re-run mkfs."""
    pkg.guard()
    pkg.owned()
    point = pkg.record["pending"]
    source = verified(pkg, point)
    check(not pkg.external(), "[AS-2062] Weitere Container vorhanden. Rollback gesperrt.")
    pkg.compose("down", timeout=600)
    check(verify_tree(pkg.state) == point["original"], "[AS-2064] Paket-Subvolume geändert.")
    failed = pkg.base / ("failed-" + point["id"])
    replacement = pkg.base / ("restore-" + point["id"])
    for path in (failed, replacement):
        check(not path.exists() and not path.is_symlink(), "[AS-2066] Wiederherstellung bereits begonnen.")
    run("btrfs", "subvolume", "snapshot", str(source), str(replacement))
    check((replacement / "deployment.json").read_bytes() == (source / "deployment.json").read_bytes(),
          "[AS-2067] Wiederherstellung unvollständig.")
    pkg.state.rename(failed)
    try:
        replacement.rename(pkg.state)
    except OSError:
        failed.rename(pkg.state)
        raise
    pkg.record.update(state_uuid=identifier(pkg.state), failed_tree=identifier(failed))
    pkg.save()
    pkg.ensure_images()
    pkg.reopen()


def prune(pkg):
    points = pkg.record.get("points", [])
    while len(points) > pkg.record["settings"]["keep"]:
        oldest = points[0]
        if oldest == pkg.record.get("pending"):
            return
        path = verified(pkg, oldest)
        run("btrfs", "subvolume", "delete", str(path))
        points.pop(0)
        pkg.save()
