# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Bind Docker and containerd to the sole managed DOCKER subvolume."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import linux_storage as host
from storage import StorageError, atomic

CONFIG = Path("/etc/artimes/docker-pool.json")
UNITS = ("containerd.service", "docker.socket", "docker.service")
GIB = 1024 ** 3


def check(ok, text: str) -> None:
    if not ok:
        raise StorageError(text)


def run(*args, stdin=None, timeout=120) -> str:
    """Never include argv, stdin or raw tool errors in the management API."""
    try:
        result = subprocess.run(args, input=stdin, text=True, capture_output=True,
                                errors="replace", timeout=timeout, env=host.ENV)
    except (OSError, subprocess.TimeoutExpired):
        raise StorageError(f"[AS-2001] {args[0]} nicht verfügbar oder Zeitlimit erreicht.") from None
    check(not result.returncode, f"[AS-2002] {args[0]} fehlgeschlagen (Code {result.returncode}).")
    return result.stdout.strip()


def select(state: dict) -> dict:
    pools = [p for p in state["pools"] if "DOCKER" in p["flags"]]
    check(len(pools) == 1, "[AS-2003] Bitte genau einen Speicherpool mit DOCKER einrichten.")
    return pools[0]


def binding(pool: dict) -> dict:
    """Reject paths which could introduce systemd syntax or escape the pool."""
    path = pool["mounts"]["DOCKER"]
    check(re.fullmatch(r"/srv/docker/[A-Za-z0-9_-]+", path) and pool["uuid"],
          "[AS-2004] Ungültiger Docker-Mountpoint.")
    return dict(path=path, uuid=pool["uuid"])


def validate(pool: dict, minimum=GIB, write=False) -> Path:
    """Check all device identities, subvolumes and the exact mount before use."""
    expected = binding(pool)
    if CONFIG.exists():
        check(json.loads(CONFIG.read_bytes()) == expected,
              "[AS-2005] Docker-Pool geändert. Automatische Migration gesperrt.")
    host.verify(pool, write=write)
    root = Path(expected["path"])
    check(not root.is_symlink() and root.is_mount(), "[AS-2006] Docker-Mount fehlt.")
    for name in ("engine", "containerd", "applications"):
        child = root / name
        check(not child.is_symlink(), "[AS-2007] Verlinkter Docker-Speicherpfad.")
    check(not os.statvfs(root).f_flag & os.ST_RDONLY,
          "[AS-2008] Docker-Pool ist schreibgeschützt.")
    check(shutil.disk_usage(root).free >= minimum, "[AS-2009] Zu wenig freier Speicher im Docker-Pool.")
    return root


def boot_check() -> None:
    """Called directly by systemd, including starts initiated outside Artimes."""
    check(CONFIG.is_file() and not (host.STATE / "maintenance").exists(),
          "[AS-2010] Docker bleibt während der Speicherwartung gesperrt.")
    pool = select(json.loads((host.STATE / "storage.json").read_bytes()))
    root = validate(pool, write=True)
    for service in UNITS:
        check(dropin(service).read_text() == unit_text(service, root),
              "[AS-2011] Docker-Startkonfiguration weicht ab.")


def dropin(service: str) -> Path:
    return host.UNITS / (service + ".d") / "80-artimes-pool.conf"


def unit_text(service: str, root: Path) -> str:
    """The vendor unit retains its lifecycle settings. Override only data roots."""
    mount = run("systemd-escape", "--path", "--suffix=mount", str(root))
    content = f"""# ArtimesServer managed pool
[Unit]
BindsTo={mount}
After={mount}
ConditionPathIsMountPoint={root}
ConditionPathExists=!{host.STATE}/maintenance
"""
    if service != "docker.socket":
        content += "[Service]\n"
    if service == "docker.service":
        content += ("ExecStart=\nExecStart=/usr/bin/dockerd -H fd:// "
                    "--containerd=/run/containerd/containerd.sock "
                    f"--data-root={root}/engine --log-driver=local\n")
    if service == "containerd.service":
        content += f"ExecStart=\nExecStart=/usr/bin/containerd --root {root}/containerd\n"
    return content


def active(service: str) -> bool:
    return run("systemctl", "show", "-p", "ActiveState", "--value", service) == "active"


def activate(pool: dict) -> Path:
    """Publish the startup permit last. A partial first run cannot start a service."""
    root = validate(pool, write=True)
    check(Path("/etc/artimes/containerd-exclusive").is_file(), "[AS-2012] Docker nicht eingerichtet.")
    changed = False
    for service in UNITS:
        path = dropin(service)
        text = unit_text(service, root)
        check(not path.parent.is_symlink() and not path.is_symlink(),
              "[AS-2013] Unsichere Docker-Dienstkonfiguration.")
        if path.exists():
            check(path.read_text() == text, "[AS-2014] Fremde Docker-Dienstkonfiguration.")
        else:
            atomic(path, text.encode(), 0o644)
            changed = True
    if changed or not CONFIG.exists():
        run("systemctl", "daemon-reload")
        atomic(CONFIG, json.dumps(binding(pool)).encode())
        run("systemctl", "enable", *UNITS)
    if not active("docker.service"):
        run("systemctl", "start", *UNITS)
    # Check what actually started. Do not pull images into an unknown store.
    info = json.loads(run("docker", "info", "--format", "{{json .}}"))
    check(info["DockerRootDir"] == str(root / "engine") and info["Driver"] in ("overlayfs", "overlay2"),
          "[AS-2015] Unerwarteter Docker-Speicherpfad oder Treiber.")
    pid = int(run("systemctl", "show", "-p", "MainPID", "--value", "containerd.service"))
    args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    check(os.fsencode(root / "containerd") in args, "[AS-2016] containerd verwendet einen anderen Pfad.")
    return root


if __name__ == "__main__":
    try:
        boot_check()
    except (OSError, ValueError, StorageError, KeyError) as error:
        sys.exit(str(error))
