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


# Only fixed labels may leave the daemon. Even a single line of Docker
# output can contain credentials, registry URLs or a full shell command.
SERVICES = {"db": "MariaDB", "redis": "Redis", "cloud": "Nextcloud",
            "cron": "Cron", "office": "Collabora", "harp": "HaRP"}


def docker_operation(args: tuple) -> str:
    """Describe our CLI calls without copying arbitrary argument values."""
    command = args[3:] if args[1:2] == ("--host",) else args[1:]
    if not command:
        return "Docker aufrufen"
    if command[0] != "compose":
        return {
            "pull": "Docker-Image laden", "image": "Docker-Image prüfen",
            "info": "Docker-Speicher prüfen", "ps": "Container auflisten",
            "network": "Docker-Netzwerk prüfen", "container": "Containerbesitz prüfen",
            "inspect": "Container prüfen", "stats": "Ressourcenverbrauch abrufen",
            "volume": "Docker-Volumes auflisten", "system": "Speicherverbrauch abrufen",
            "--version": "Docker-Version abrufen",
        }.get(command[0], "Docker aufrufen")

    # Skip the project, environment and file options from Package.compose_args.
    command = command[1:]
    while command and command[0] in ("--project-name", "--env-file", "--file"):
        command = command[2:]
    if not command:
        return "Docker Compose aufrufen"
    if command[0] == "up":
        names = [SERVICES[key] for key in command[1:] if key in SERVICES]
        return "Container starten und prüfen" + (" · " + ", ".join(names) if names else "")
    if command[0] == "exec":
        if "occ" in command:
            action = command[command.index("occ")+1:][:1]
            for name in ("status", "config:system:get", "config:system:set", "config:app:set",
                         "app:list", "app:install", "app:enable", "app:update", "background:cron",
                         "richdocuments:activate-config", "app_api:daemon:list", "maintenance:mode", "maintenance:repair", "upgrade"):
                if action == (name,):
                    return "Nextcloud · occ " + name
        if "mariadb" in command:
            if any("innodb_log_file_size" in arg for arg in command):
                return "MariaDB · InnoDB-Redo-Log konfigurieren"
            return "MariaDB für Sicherung prüfen"
        if "sh" in command:
            return "HaRP bei Nextcloud registrieren"
        if "php" in command:
            return "Collabora aus Nextcloud erreichen"
    return {
        "version": "Compose-Version abrufen", "config": "Compose-Konfiguration prüfen",
        "stop": "Container anhalten", "down": "Container entfernen", "rm": "Gestoppte Container entfernen",
        "ps": "Containerzustand abrufen", "logs": "Containerprotokoll lesen",
    }.get(command[0], "Docker Compose aufrufen")


def docker_reason(output: str) -> str:
    """Match known diagnostics on either stream. Never echo unmatched text."""
    text = output.lower()
    if "no space left on device" in text:
        return "[AS-2090] Kein Speicherplatz verfügbar. Freien Platz und Inodes im Docker-Pool prüfen."
    if "port is already allocated" in text or "address already in use" in text:
        return "[AS-2091] Docker meldet einen Adresskonflikt. Interne Container-IP und lokale Ports 19081 bis 19083 prüfen."
    if "cannot connect to the docker daemon" in text:
        return "[AS-2092] Docker-Dienst nicht erreichbar. Pool und systemctl status docker prüfen."
    if "unhealthy" in text or "is not running" in text or "exited (" in text:
        return "[AS-2093] Container gestoppt oder nicht bereit. Unter „Container und Ressourcen“ den Zustand prüfen."
    if "permission denied" in text or "access denied" in text:
        return "[AS-2094] Zugriff verweigert. Berechtigungen und Zugang zum betroffenen Dienst prüfen."
    if "connection refused" in text:
        return "[AS-2095] Verbindung abgewiesen. Prüfen, ob der benötigte Dienst bereits läuft."
    if "no such host" in text or "could not resolve host" in text or "getaddrinfo failed" in text:
        return "[AS-2096] Name konnte nicht aufgelöst werden. DNS und Docker-Netzwerk prüfen."
    if "manifest unknown" in text or "no matching manifest" in text:
        return "[AS-2097] Kein passendes Image gefunden. Version und Prozessorarchitektur prüfen."
    if "unknown flag" in text or "unknown option" in text:
        return "[AS-2098] Unbekannte Option. Installierte Docker-, Compose- und Anwendungsversion prüfen."
    if "nextcloud is not installed" in text:
        return "[AS-2099] Nextcloud meldet eine unvollständige Einrichtung. Status des Assistenten prüfen."
    return "[AS-2002] Ursache nicht eindeutig. Containerzustand und letzten Schritt im Protokoll prüfen."


def run(*args, stdin=None, timeout=120, include_stderr=False) -> str:
    """Never include argv, stdin or raw tool errors in the management API."""
    try:
        result = subprocess.run(args, input=stdin, text=True, capture_output=True,
                                errors="replace", timeout=timeout, env=host.ENV)
    except subprocess.TimeoutExpired:
        operation = docker_operation(args) if args[0] == "docker" else args[0]
        raise StorageError(f"[AS-2100] {operation} · Zeitlimit von {timeout} Sekunden erreicht.") from None
    except OSError:
        raise StorageError(f"[AS-2001] {args[0]} konnte nicht gestartet werden.") from None
    if result.returncode:
        if args[0] != "docker":
            raise StorageError(f"[AS-2101] {args[0]} fehlgeschlagen (Code {result.returncode}).")
        # OCC may write an exception to stdout. Only fixed service names
        # and the numeric exit code are safe to include in a diagnosis.
        output = (result.stderr or "") + "\n" + (result.stdout or "")
        reason = docker_reason(output)
        operation = docker_operation(args)
        for key, name in SERVICES.items():
            pattern = r"artimes-nextcloud-" + key + r"-\d+ (?:is )?(?:unhealthy|exited|not running)"
            if re.search(pattern, output, re.I):
                operation = operation.split(" · ")[0] + " · " + name
                break
        raise StorageError(f"{reason} Vorgang „{operation}“ (Docker-Code {result.returncode}).")
    # Only the private log classifier needs both streams on a successful
    # command. Keep diagnostics out of structured results such as JSON.
    if include_stderr:
        return result.stdout + "\n" + result.stderr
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
