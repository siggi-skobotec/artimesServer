# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Small, fixed catalogue and privileged package execution environment."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import secrets

from docker_host import GIB, check, run, validate
from storage import StorageError, atomic

HERE = Path(__file__).resolve().parent
DOCKER = ("docker", "--host", "unix:///run/docker.sock")


def catalogue() -> dict:
    # Installed releases are flat. Only trusted, shipped manifests are read.
    path = HERE / "nextcloud.json"
    if not path.exists():
        path = HERE.parent / "packages/nextcloud/nextcloud.json"
    spec = json.loads(path.read_bytes())
    check(spec["id"] == "nextcloud" and spec["driver"] == "nextcloud",
          "[AS-2017] Unbekannte Paketdefinition.")
    return {spec["id"]: spec}


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def write(path: Path, data: dict) -> None:
    atomic(path, json.dumps(data, ensure_ascii=False, indent=2).encode())


def private(path: Path) -> None:
    """Never adopt an application directory writable by container users."""
    check(not path.is_symlink(), "[AS-2018] Verlinkter Paketpfad.")
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.stat()
    check(info.st_uid == os.geteuid() and not info.st_mode & 0o077,
          "[AS-2019] Paketpfad muss privat sein.")


def architecture() -> str:
    return {"aarch64": "arm64", "x86_64": "amd64"}.get(platform.machine().lower(), "")


def memory() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) * 1024
    return 0


def available_memory() -> int:
    """Include reclaimable cache in the kernel's estimate of usable RAM."""
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) * 1024
    return 0


def resolve_images(spec: dict) -> dict:
    """The local engine performs registry access. Inspect its selected platform."""
    arch = architecture()
    check(arch in spec["architectures"], "[AS-2020] Architektur nicht unterstützt.")
    images = {}
    for service, tag in spec["images"].items():
        check(":" in tag and not tag.endswith(":latest"), "[AS-2021] Image nicht freigegeben.")
        run(*DOCKER, "pull", "--platform", "linux/" + arch, tag, timeout=1800)
        info = json.loads(run(*DOCKER, "image", "inspect", tag))[0]
        check(info["Architecture"] == arch and info["Os"] == "linux",
              f"[AS-2022] Architektur von {service} ungeeignet.")
        repo = tag.rsplit(":", 1)[0]
        short = repo.removeprefix("docker.io/library/").removeprefix("docker.io/")
        digests = {item.split("@")[1] for item in info["RepoDigests"]
                   if item.split("@")[0] in (repo, short)}
        check(len(digests) == 1 and re.fullmatch(r"sha256:[0-9a-f]{64}", next(iter(digests))),
              f"[AS-2023] Kein eindeutiger Digest für {service}.")
        images[service] = repo + "@" + digests.pop()
    if "cloud" in images:
        images["cron"] = images["cloud"]
    return images


class Package:
    """Every package operation runs while holding the storage writer lease."""

    def __init__(self, spec: dict, pool: dict, root: Path, record: dict, save):
        self.spec = spec
        self.pool = pool
        self.root = root
        self.base = root / "applications" / spec["id"]
        self.state = self.base / "state"
        self.record = record
        self.save = save
        self.project = "artimes-" + spec["id"]

    def guard(self, minimum=GIB) -> None:
        check(validate(self.pool, minimum) == self.root, "[AS-2024] Docker-Pool gewechselt.")
        for path in (self.base.parent, self.base, self.state):
            check(not path.is_symlink(), "[AS-2018] Verlinkter Paketpfad.")

    def step(self, text: str) -> None:
        self.record["step"] = text
        self.record["events"] = (self.record.get("events", []) + [[timestamp(), text]])[-50:]
        self.save()

    def prepare(self) -> None:
        """Reserve a new path only after the owner nonce is durable on SYSTEM."""
        self.guard(self.spec["freeGiB"] * GIB)
        check(memory() >= self.spec["ramGiB"] * GIB, "[AS-2025] Zu wenig Arbeitsspeicher.")
        check(available_memory() >= 3 * GIB, "[AS-2084] Weniger als 3 GiB RAM verfügbar.")
        private(self.base.parent)
        if not self.record.get("owner"):
            check(not self.base.exists(), "[AS-2026] Fremdes Anwendungsverzeichnis.")
            self.record.update(owner=secrets.token_hex(24), pool=self.pool["uuid"], created=timestamp())
            self.save()
        private(self.base)
        marker = self.base / "owner"
        if not any(self.base.iterdir()):
            atomic(marker, self.record["owner"].encode())
        self.owned()
        if not self.state.exists():
            check(not self.record.get("state_uuid"), "[AS-2079] Vorhandener Anwendungsstand fehlt.")
            run("btrfs", "subvolume", "create", str(self.state))
            self.state.chmod(0o700)
        from checkpoints import identifier
        current = identifier(self.state)
        check(current == self.record.get("state_uuid", current), "[AS-2064] Paket-Subvolume geändert.")
        self.record["state_uuid"] = current
        self.save()
        for name in self.spec["persistent"]:
            path = self.state / name
            check(not path.is_symlink(), "[AS-2018] Verlinkter Paketpfad.")
            path.mkdir(mode=0o700, exist_ok=True)
        for name in ("snapshots", "backup", "backup/database"):
            private(self.base / name)

    def owned(self) -> None:
        marker = self.base / "owner"
        check(self.record.get("pool") == self.pool["uuid"] and not marker.is_symlink()
              and marker.is_file() and marker.read_text() == self.record.get("owner"),
              "[AS-2027] Paketbesitz unklar. Keine Änderungen.")
        if self.record.get("state_uuid"):
            from checkpoints import identifier
            check(identifier(self.state) == self.record["state_uuid"],
                  "[AS-2064] Paket-Subvolume geändert.")

    def check_inventory(self) -> set[str]:
        """Only the six catalogue services may persist on this appliance.

        Run under the package lease. Temporary Restic containers share that
        lease and are gone before this check. Do not trust container names
        or grant ownership based on the Compose project name alone.
        """
        fields = ('{{.ID}} {{.Label "artimes.owner"}} '
                  '{{.Label "com.docker.compose.project"}} '
                  '{{.Label "com.docker.compose.service"}}')
        listing = run(*DOCKER, "ps", "-a", "--no-trunc", "--format", fields)
        ids = set()
        services = set()
        error = ("[AS-2105] Nicht verwalteter oder doppelter Docker-Container. "
                 "Mit sudo docker ps -a prüfen. Fremde Container sind nicht zulässig.")
        for line in listing.splitlines():
            parts = line.split(" ")
            check(len(parts) == 4, error)
            cid, owner, project, service = parts
            check(owner and owner == self.record.get("owner") and project == self.project, error)
            check(service in self.spec["services"] and service not in services, error)
            ids.add(cid)
            services.add(service)
        return ids

    def check_project(self) -> None:
        """A project name alone is not proof of ownership of existing containers."""
        selector = "label=com.docker.compose.project=" + self.project
        for kind in ("container", "network"):
            # Compose can recreate stopped containers too.
            listing = "-aq" if kind == "container" else "-q"
            ids = run(*DOCKER, kind, "ls", listing, "--filter", selector).splitlines()
            for value in ids:
                field = ".Config.Labels" if kind == "container" else ".Labels"
                raw = run(*DOCKER, kind, "inspect", "--format", "{{json "+field+"}}", value)
                labels = json.loads(raw) or {}
                check(labels.get("artimes.owner") == self.record["owner"],
                      "[AS-2080] Fremdes Compose-Projekt gleichen Namens.")
        networks = run(*DOCKER, "network", "ls", "--format", "{{.Name}}").splitlines()
        for network in (self.spec["network"], self.project + "_backend"):
            if network not in networks:
                continue
            labels = json.loads(run(*DOCKER, "network", "inspect", "--format",
                                    "{{json .Labels}}", network)) or {}
            check(labels.get("artimes.owner") == self.record["owner"],
                  "[AS-2081] Docker-Netzwerk bereits belegt.")

    def compose_args(self) -> tuple:
        return (*DOCKER, "compose", "--project-name", self.project, "--env-file", "/dev/null",
                "--file", str(self.state / "compose.json"))

    def compose(self, *args, **kw) -> str:
        return run(*self.compose_args(), *args, **kw)

    def deployment(self) -> dict:
        return json.loads((self.state / "deployment.json").read_bytes())

    def containers(self) -> list:
        """Only return a small field allowlist, never inspect output or environment."""
        rows = []
        raw = self.compose("ps", "-a", "--no-trunc", "--format", "json")
        for line in raw.splitlines():
            item = json.loads(line)
            rows.append({k: item.get(k, "") for k in ("ID", "Service", "Image", "State", "Health")})
        return rows

    def external(self) -> list:
        # Never assume that unrecognised workloads are safe to stop or replace.
        ids = run(*DOCKER, "ps", "-aq", "--no-trunc").splitlines()
        ours = {c["ID"] for c in self.containers()}
        return sorted(set(ids) - ours)
