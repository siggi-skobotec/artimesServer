# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Fixed local system actions. The privileged daemon accepts no command lines."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Lock
import time

import linux_storage as host
from storage import StorageError, atomic

REMOTE = "https://github.com/siggi-skobotec/artimesServer.git"
BASE = Path("/opt/artimes")
UNIT = "artimes-system-job.service"
REPORT = host.STATE / "system-job.json"


def revision():
    return (BASE / "current/REVISION").read_text().strip()


class UpdateCheck:
    """Share one read-only GitHub observation across all admin sessions."""

    def __init__(self):
        self.lock = Lock()
        self.expires = 0
        self.result = None

    def get(self):
        # Serialize cache misses, including concurrent refreshes from other
        # browsers. Failed attempts get the same cooldown as successful ones.
        with self.lock:
            if self.result is None or time.monotonic() >= self.expires:
                try:
                    remote = self.remote_revision()
                except (OSError, subprocess.SubprocessError, ValueError):
                    remote = None
                self.result = dict(remote=remote, checked=datetime.now(timezone.utc).isoformat(timespec="seconds"))
                self.expires = time.monotonic() + 120
            return self.result.copy()

    @staticmethod
    def remote_revision():
        # The daemon has no Internet sockets. Run a fixed, unprivileged Git
        # query outside it, without a working copy or access to user secrets.
        command = ["systemd-run", "--quiet", "--wait", "--pipe", "--collect",
                   "-p", "DynamicUser=yes", "-p", "NoNewPrivileges=yes",
                   "-p", "PrivateDevices=yes", "-p", "ProtectHome=yes",
                   "-p", "ProtectSystem=strict", "-p", "CapabilityBoundingSet=",
                   "-p", "RuntimeMaxSec=8s", "--setenv=GIT_TERMINAL_PROMPT=0",
                   "--setenv=GIT_CONFIG_NOSYSTEM=1", "/usr/bin/git", "ls-remote",
                   "--exit-code", "--refs", REMOTE, "refs/heads/main"]
        output = subprocess.run(command, env=host.ENV, stdin=subprocess.DEVNULL,
                                capture_output=True, check=True, timeout=10, text=True).stdout
        match = re.fullmatch(r"([0-9a-f]{40}|[0-9a-f]{64})\trefs/heads/main", output.strip())
        if not match:
            raise ValueError("Unexpected Git reference")
        return match[1]


def report(stage, running):
    # A service restart during install must not lose the progress message.
    data = dict(stage=stage, running=running, time=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    atomic(REPORT, json.dumps(data).encode())


def status():
    job = json.loads(REPORT.read_bytes()) if REPORT.exists() else {}
    active = subprocess.run(["systemctl", "is-active", UNIT], capture_output=True,
                            timeout=5, text=True, env=host.ENV).stdout.strip()
    busy = active in ("active", "activating", "deactivating", "reloading")
    if job.get("running") and not busy:
        job["stage"] = "Auftrag unterbrochen. Systemprotokoll prüfen."
    return dict(revision=revision(), busy=busy, job=job)


def launch(action, manager):
    # systemd serializes the two operations under one transient unit name.
    # This process must survive the installer restarting both Artimes services.
    if action not in ("update", "reboot") or manager.busy():
        raise StorageError("[AS-2404] Systemaktion nicht möglich. Wartungszustand prüfen.")
    with host.acquire():
        if status()["busy"]:
            raise StorageError("[AS-2405] Ein Systemauftrag läuft bereits.")
    try:
        subprocess.run(["systemd-run", "--quiet", "--collect", "--unit=" + UNIT,
                        "--property=Type=exec", "/usr/bin/python3", "-EsB",
                        str(Path(__file__).resolve()), action], env=host.ENV, check=True,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        raise StorageError("[AS-2406] Systemauftrag konnte nicht gestartet werden.") from None


def update():
    # Build a fresh private checkout. User worktrees, local Git hooks and
    # credentials must never determine what the privileged installer runs.
    env = dict(host.ENV, HOME="/root", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_TERMINAL_PROMPT="0", DEBIAN_FRONTEND="noninteractive")
    with tempfile.TemporaryDirectory(prefix="update-", dir=BASE) as folder:
        def execute(*args):
            subprocess.run(args, cwd=folder, env=env, stdin=subprocess.DEVNULL, check=True)

        report("GitHub · main abrufen", True)
        execute("git", "init", "--quiet", "--initial-branch=main")
        execute("git", "-c", "protocol.allow=never", "-c", "protocol.https.allow=always",
                "pull", "--ff-only", "--no-tags", REMOTE, "main")
        # Never deploy a rewritten branch or downgrade a running server.
        current = revision()
        if not re.fullmatch("[0-9a-f]{40,64}", current):
            raise ValueError("Missing installed Git revision")
        execute("git", "merge-base", "--is-ancestor", current, "HEAD")
        installer = Path(folder) / "install.sh"
        if installer.is_symlink() or not installer.is_file():
            raise ValueError("Invalid installer")
        if (host.STATE / "maintenance").exists():
            raise ValueError("Storage maintenance")
        report("Installation läuft. Die Weboberfläche kann kurz ausfallen.", True)
        # install.sh acquires the shared /opt lock itself before changing files.
        execute("/bin/bash", "install.sh", "--update")
        report("Update abgeschlossen · " + revision()[:12], False)


def worker(action):
    try:
        if action == "update":
            update()
        elif action == "reboot":
            with host.acquire():
                if (host.STATE / "maintenance").exists():
                    raise ValueError("Storage maintenance")
                report("Neustart angefordert", False)
                subprocess.run(["systemctl", "reboot", "--no-block"], check=True, env=host.ENV)
        else:
            raise ValueError("Unknown task")
    except Exception:
        report("Auftrag fehlgeschlagen. Protokoll mit journalctl -u artimes-system-job prüfen.", False)
        raise


if __name__ == "__main__":
    worker(sys.argv[1])
