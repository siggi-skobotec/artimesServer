# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Reconcile copies installed outside /opt/artimes. Invoked only by install.sh."""

from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


# This is an allowlist, not a directory scan. Keep historical destinations here
# after removing a file from install.sh. That lets an upgrade retire the old copy.
# Customer settings, certificates and data directories must never be added.
TARGETS = {
    "artimes-ddns.service": Path("/etc/systemd/system/artimes-ddns.service"),
    "artimes-packages.timer": Path("/etc/systemd/system/artimes-packages.timer"),
    "artimes-packages.service": Path("/etc/systemd/system/artimes-packages.service"),
    "artimesctl": Path("/usr/local/bin/artimesctl"),
    "artimes-rctrl.service": Path("/etc/systemd/system/artimes-rctrl.service"),
    "artimes-web.service": Path("/etc/systemd/system/artimes-web.service"),
    "artimes-caddy.conf": Path("/etc/systemd/system/caddy.service.d/artimes-caddy.conf"),
}


def recorded_files(previous: Path | None) -> dict[str, str]:
    """Read the sha256sum format used since the first installer.

    The caller verifies the old release. Recheck each managed original here:
    we need that exact copy to remain available for manual recovery.
    """
    if previous is None:
        return {}

    recorded = {}
    manifest = previous / "MANIFEST"
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if name not in TARGETS:
            continue

        original = previous / name
        if original.is_symlink() or not original.is_file():
            raise ValueError(f"Originaldatei fehlt oder ist verlinkt: {original}")

        if sha256(original.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Prüfsumme der Originaldatei stimmt nicht: {original}")

        recorded[name] = digest

    return recorded


def check_permissions(target: Path, info: os.stat_result) -> None:
    """Only trust files owned by the installer and protected from other writers."""
    if info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError(f"Unsichere Dateirechte: {target}")


def live_digest(target: Path) -> str | None:
    """Return None only for a missing file. Never follow links or read devices."""
    for parent in target.parents:
        if parent.is_symlink():
            raise ValueError(f"Verlinktes Zielverzeichnis: {parent}")

    try:
        info = target.lstat()
    except FileNotFoundError:
        return None

    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"Unsicherer Dateityp oder verlinkte Datei: {target}")

    check_permissions(target, info)

    return sha256(target.read_bytes()).hexdigest()


def plan(previous: Path | None, sources: list[Path]) -> dict:
    """Check all destinations before changing any of them.

    A matching new file may already be present after an interrupted upgrade.
    A different file is replaceable only if the previous release owns its bytes.
    """
    old = recorded_files(previous)
    new = {path.name: path for path in sources}
    changes = {}

    for name, target in TARGETS.items():
        source = new.get(name)
        if source is None and name not in old:
            continue

        before = live_digest(target)
        content = None
        if source is not None:
            content = source.read_bytes()
            if before == sha256(content).hexdigest():
                continue
        elif before is None:
            # A retired file that is already absent needs no work.
            continue

        if before is not None and before != old.get(name):
            raise ValueError(f"Lokale Änderung oder Fremddatei bleibt erhalten: {target}")

        changes[target] = (before, content)

    return changes


def check_unchanged(target: Path, expected: str | None) -> None:
    """Reject edits made between the initial comparison and activation."""
    if live_digest(target) != expected:
        raise ValueError(f"Datei wurde während der Installation verändert: {target}")


def apply_changes(changes: dict) -> None:
    """Publish one complete file at a time, retaining the old release on disk."""
    for target, (before, content) in changes.items():
        check_unchanged(target, before)

        if content is None:
            # Only retire a unit owned by Artimes. A Caddy drop-in is not a
            # service and removing it must never disable the distribution unit.
            if target.suffix == ".service":
                subprocess.run(["systemctl", "disable", "--now", target.name], check=True)

            check_unchanged(target, before)
            target.unlink()
            continue

        # A temporary file in the same directory makes os.replace atomic.
        # Avoid partially written units even if the filesystem fills up.
        target.parent.mkdir(parents=True, exist_ok=True)
        mode = 0o755 if target.name == "artimesctl" else 0o644
        output = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
        temporary = Path(output.name)
        try:
            with output:
                output.write(content)
                output.flush()
                temporary.chmod(mode)
                os.fsync(output.fileno())

            check_unchanged(target, before)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def check_maintenance(directory: Path) -> None:
    """Only allow a repair update for a recorded failure with its own marker."""
    state = json.loads((directory / "storage.json").read_bytes())
    job = state.get("job") if isinstance(state, dict) else None
    if not isinstance(job, dict) or job.get("state") != "ERROR":
        raise ValueError("Kein fehlgeschlagener Auftrag. sudo artimesctl storage status prüfen.")
    marker = (directory / "maintenance").read_text(encoding="ascii")
    if not marker or marker != job.get("plan"):
        raise ValueError("Wartungssperre passt nicht zum Speicherauftrag.")


def main() -> None:
    # Only the installer chooses the previous release and the candidate files.
    # No installation path comes from a manifest or a caller-supplied filename.
    action, previous, *paths = sys.argv[1:]
    if action == "check-maintenance":
        check_maintenance(Path(previous))
        return
    if action not in ("check", "apply") or not paths:
        raise ValueError("Ungültiger Installationsauftrag")

    active = None if previous == "-" else Path(previous)
    changes = plan(active, [Path(path) for path in paths])
    for target, (before, content) in changes.items():
        if content is None:
            print(f"Veraltete Datei entfernen: {target}")
        elif before is None:
            print(f"Datei einrichten: {target}")
        else:
            print(f"Veraltete Datei ersetzen: {target}")

    if action == "apply":
        apply_changes(changes)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Fehler beim Konfigurationsabgleich: {error}")
