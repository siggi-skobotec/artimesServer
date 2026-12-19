# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Version every managed DATA tree in a dedicated encrypted Restic repository."""

from datetime import datetime, timedelta
from hashlib import file_digest, sha256
import json
from contextvars import ContextVar
import os
from pathlib import Path
import re
import subprocess

from docker_host import check, run
import linux_storage as host
from packages_host import DOCKER, HERE, resolve_images, timestamp
from storage import StorageError, atomic

# Per-worker bookkeeping covers partial results without sharing passwords
# or filenames with the application status API.
attempt = ContextVar("restic_attempt", default=None)
ACTIONS = ("backup_init", "backup_now", "backup_config", "backup_check")
INTERVALS = (0, 1, 2, 4, 6, 8, 12, 24)
DEFAULT = dict(interval=24, start="02:15")
REPO = "artimes-data"
RETENTION = ("--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "12")


def settings(fields: dict) -> dict:
    """Anchor a repeating interval to a local wall clock time."""
    start = fields.get("start")
    interval = str(fields.get("interval"))
    check(interval in {str(n) for n in INTERVALS} and isinstance(start, str)
          and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", start),
          "[AS-2201] Ungültiges Sicherungsintervall oder ungültige Startzeit.")
    return dict(interval=int(interval), start=start)


def slot(record: dict, now: datetime) -> str:
    """Allow a delayed tick within this interval, never replay a failed job."""
    cfg = record.get("schedule", {})
    if not record.get("repository") or record.get("interrupted") or not cfg.get("interval"):
        return ""
    hour, minute = map(int, cfg["start"].split(":"))
    anchor = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    period = timedelta(hours=cfg["interval"])
    latest = anchor + ((now - anchor) // period) * period
    return latest.isoformat(timespec="minutes")


def due(record: dict, now: datetime) -> bool:
    current = slot(record, now)
    return bool(current and current > record.get("last_slot", ""))


def view(pools: list, record: dict) -> dict:
    """Only trusted storage records supply targets. Never offer a free-form path."""
    return dict(record=record, schedule=record.get("schedule", DEFAULT), intervals=INTERVALS,
                sources=[p["name"] for p in pools if "DATA" in p["flags"]],
                targets=[(p["uuid"], p["name"]) for p in pools if p["flags"] == ["BACKUP"]])


def select(pools: list, uuid: str) -> tuple[list, dict]:
    sources = sorted((p for p in pools if "DATA" in p["flags"]), key=lambda p: p["name"])
    targets = [p for p in pools if p["flags"] == ["BACKUP"] and p["uuid"] == uuid and uuid]
    check(sources, "[AS-2202] Kein DATA-Pool eingerichtet.")
    check(len(targets) == 1, "[AS-2203] Genau ein separates BACKUP-Ziel auswählen und einbinden.")
    target = targets[0]
    for pool in pools:
        if pool is target:
            continue
        check(pool["uuid"] != uuid and not set(pool["devices"]).intersection(target["devices"]),
              "[AS-2204] Das Sicherungsziel teilt Datenträger mit einem anderen Pool.")
    return sources, target


def mount(pool: dict, flag: str) -> Path:
    """Refuse fallback directories and nested mounts, including foreign bind mounts."""
    path = Path(pool["mounts"][flag])
    check(re.fullmatch(r"[a-zA-Z0-9_-]+", pool["name"])
          and path == Path("/srv") / flag.lower() / pool["name"] and path.resolve() == path
          and host.mounted(str(path), pool["uuid"], "@" + flag.lower()),
          "[AS-2205] DATA- oder BACKUP-Einhängung fehlt oder wurde ersetzt.")
    check(not any(item.startswith(str(path) + "/") for item in host.mounts()),
          "[AS-2206] Zusätzliche Einhängung unter DATA oder BACKUP. Sicherung angehalten.")
    return path


def fingerprint(repo: Path) -> str:
    """Pin Restic's encrypted config before allowing any retention operation."""
    config = repo / "config"
    check(not repo.is_symlink() and repo.is_dir() and not config.is_symlink()
          and config.is_file() and 0 < config.stat().st_size <= 65536,
          "[AS-2207] Restic-Repository fehlt oder ist unvollständig. Keine automatische Neuanlage.")
    return sha256(config.read_bytes()).hexdigest()


def image() -> str:
    manifest = HERE / "restic.json"
    if not manifest.exists():
        manifest = HERE.parent / "packages/restic/restic.json"
    return resolve_images(json.loads(manifest.read_bytes()))["restic"]


def create_directory(root: Path, target: dict) -> None:
    """Pin the verified BACKUP mount so a disconnect cannot redirect mkdir."""
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        mount(target, "BACKUP")
        # A fresh mount at the same path must not validate an old descriptor.
        check(os.path.samestat(os.fstat(fd), root.stat()),
              "[AS-2205] BACKUP-Einhängung wurde während der Einrichtung ersetzt.")
        os.mkdir(REPO, 0o700, dir_fd=fd)
    finally:
        os.close(fd)


def database_export(pkg) -> tuple[dict, dict]:
    """Create a fresh transactional export under the existing package lock.

    Never read the live MariaDB files or fall back to yesterday's export.
    A stopped package must not be started behind the administrator's back.
    """
    record = pkg.record
    check(record.get("installed") and not record.get("pending") and not record.get("updating")
          and not record.get("interrupted"),
          "[AS-2220] Datenbankpaket nicht einsatzbereit. Einrichtung oder Wiederherstellung abschließen.")
    pkg.guard()
    pkg.owned()
    pkg.check_project()
    check(any(c["Service"] == "db" and c["State"] == "running" and c["Health"] == "healthy"
              for c in pkg.containers()),
          "[AS-2221] MariaDB ist gestoppt oder nicht bereit. Paket starten und Sicherung erneut ausführen.")
    previous_step = record.get("step", "")
    try:
        row = pkg.backup()
    finally:
        record["step"] = previous_step

    # Use stable archive paths for Restic's host/paths retention groups.
    # Only the two exact files from this run may enter the container.
    folder = pkg.base / "backup/database"
    name = row["name"]
    check(row["status"] == "OK" and row["database"] == pkg.spec["database"]
          and re.fullmatch(r"[a-z0-9_]+_[0-9]{8}_[0-9]{6}_[a-f0-9]{12}\.sql\.zst", name),
          "[AS-2222] SQL-Dump gehört nicht zur erwarteten Datenbank.")
    sql = folder / name
    metadata = folder / (name + ".json")
    for path in (sql, metadata):
        check(path.is_file() and not path.is_symlink() and path.stat().st_nlink == 1,
              "[AS-2223] SQL-Dump oder Prüfdatei fehlt oder wurde ersetzt.")
    with sql.open("rb") as stream:
        check(sql.stat().st_size == row["size"] > 0 and file_digest(stream, "sha256").hexdigest() == row["sha256"]
              and json.loads(metadata.read_bytes()) == row,
              "[AS-2224] Prüfsumme, Größe oder Metadaten des SQL-Dumps stimmen nicht überein.")
    dest = "/databases/" + pkg.spec["id"] + ".sql.zst"
    return {dest: sql, dest + ".json": metadata}, dict(name=row["database"], time=row["time"], size=row["size"])


def container(ref: str, key: Path, repo: Path, sources: list, *args: str, exports=None, monitor=False) -> str:
    """Run a single offline job without Docker socket or persistent container logs."""
    check(re.fullmatch(r"docker.io/restic/restic@sha256:[0-9a-f]{64}", ref),
          "[AS-2208] Restic-Image nicht eindeutig verifiziert.")
    command = [*DOCKER, "run", "--rm", "--name", "artimes-repo-check" if monitor else "artimes-data-backup", "--pull=never",
               "--network=none", "--read-only", "--log-driver=none", "--cap-drop=ALL",
               "--security-opt=no-new-privileges", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec",
               "--entrypoint", "/usr/bin/restic",
               "--mount", f"type=bind,src={key},dst=/key,readonly",
               "--mount", f"type=bind,src={repo},dst=/repo" + (",readonly" if monitor else "")]
    paths = []
    if sources:
        # Grant read access to private DATA files only during the backup.
        command.append("--cap-add=DAC_READ_SEARCH")
        for path in sources:
            dest = "/data/" + path.name
            paths.append(dest)
            command.extend(["--mount", f"type=bind,src={path},dst={dest},readonly,bind-recursive=disabled"])
    for dest, path in (exports or {}).items():
        paths.append(dest)
        command.extend(["--mount", f"type=bind,src={path},dst={dest},readonly"])
    command.extend([ref, "--no-cache", "--password-file", "/key", "-r", "/repo", *args, *paths])
    # Do not log filenames or raw stderr. In particular exit 3 can mean
    # a snapshot exists but some files could not be read. Never rotate it.
    result = subprocess.run(command, env=host.ENV, capture_output=True, text=True, errors="replace",
                            timeout=30 if monitor else None)
    row = attempt.get()
    if row is not None:
        row["last_command"] = args[0]
        row["last_exit_code"] = result.returncode
        if args[0] == "backup":
            row["exit_code"] = result.returncode
            for line in result.stdout.splitlines():
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if item.get("message_type") != "summary":
                    continue
                for field in ("snapshot_id", "total_bytes_processed", "data_added", "data_added_packed",
                              "total_files_processed", "files_new", "files_changed", "files_unmodified",
                              "total_duration", "backup_start", "backup_end"):
                    if field in item:
                        row[field] = item[field]
    check(result.returncode != 3, "[AS-2209] Sicherung unvollständig. Dateien nicht lesbar. Keine Rotation.")
    check(result.returncode != 125, "[AS-2210] Restic-Container startet nicht. Image, Mounts und laufende Aufträge prüfen.")
    check(result.returncode == 0, f"[AS-2211] Restic fehlgeschlagen (Code {result.returncode}). Ziel, Platz und Schlüssel prüfen.")
    return result.stdout


def verify_repository(record, repo, key):
    check(not key.is_symlink() and key.is_file() and key.stat().st_nlink == 1
          and key.stat().st_uid == 0 and not key.stat().st_mode & 0o077,
          "[AS-2213] Lokaler Sicherungsschlüssel fehlt oder ist nicht geschützt.")
    check(record["repository"] == fingerprint(repo) and str(repo) == record["path"],
          "[AS-2214] Sicherungsziel oder Repository wurde ausgetauscht.")


def execute(record: dict, pools: list, directory: Path, action: str, options: dict, save, *, databases=()) -> None:
    """The caller holds the shared storage lease for this entire transaction."""
    def step(text: str):
        record.update(step=text)
        save()

    step("Quellen und Sicherungsziel prüfen")
    sources, target = select(pools, record.get("target") or options.get("target"))
    for source in sources:
        host.verify(source, write=False)
        mount(source, "DATA")
    host.verify(target, write=False)
    root = mount(target, "BACKUP")
    repo = root / REPO
    key = directory / "restic.key"

    if action == "backup_init":
        check(not record.get("repository") and not key.exists() and not key.is_symlink()
              and not repo.exists() and not repo.is_symlink(),
              "[AS-2212] Repository oder Schlüssel bereits vorhanden. Bestand vor Einrichtung prüfen.")
        step("Restic-Image laden")
        ref = image()
        create_directory(root, target)
        atomic(key, options.pop("passphrase").encode("utf-8"))
        record.update(target=target["uuid"], name=target["name"], image=ref,
                      schedule=options["schedule"], path=str(repo))
        step("Verschlüsseltes Repository anlegen")
        mount(target, "BACKUP")
        container(ref, key, repo, [], "init")
        record.update(repository=fingerprint(repo), installed=True)
        record["last_slot"] = slot(record, datetime.now())
        save()

    def verify():
        mount(target, "BACKUP")
        verify_repository(record, repo, key)

    verify()
    ref = record["image"]
    try:
        run(*DOCKER, "image", "inspect", ref, "--format", "{{.Id}}")
    except StorageError:
        run(*DOCKER, "pull", ref, timeout=1800)

    if action == "backup_check":
        step("Repository und alle gespeicherten Daten lesen und prüfen")
        verify()
        container(ref, key, repo, [], "check", "--read-data", "--quiet")
        record["checked"] = timestamp()
        return

    exports = {}
    included = []
    for pkg in databases:
        step(f"{pkg.spec['name']} · MariaDB exportieren und SQL-Dump prüfen")
        files, info = database_export(pkg)
        exports.update(files)
        included.append(info)

    step("DATA und SQL-Dumps versionieren" if exports else "Alle DATA-Verzeichnisse versionieren")
    verify()
    paths = [mount(source, "DATA") for source in sources]
    # Restic can commit a partial snapshot before reporting a read error.
    # Only promote complete snapshots, so an incomplete day can never
    # displace the last good version during a subsequent retention run.
    output = container(ref, key, repo, paths, "backup", "--host", "artimes", "--tag", "candidate",
                       "--quiet", "--json", exports=exports)
    summary = json.loads(output.strip().splitlines()[-1])
    check(summary.get("message_type") == "summary" and re.fullmatch("[0-9a-f]{64}", summary.get("snapshot_id", "")),
          "[AS-2215] Neuer Sicherungsstand nicht bestätigt. Keine Rotation.")
    verify()
    for source in sources:
        mount(source, "DATA")
    step("Repository vor der Rotation prüfen")
    container(ref, key, repo, [], "check", "--quiet")
    if exports:
        # A previous DATA-only snapshot cannot serve as proof of DB coverage.
        candidate = json.loads(container(ref, key, repo, [], "snapshots", "--json", summary["snapshot_id"]))
        check(len(candidate) == 1 and candidate[0]["id"] == summary["snapshot_id"]
              and set(exports).issubset(candidate[0]["paths"]),
              "[AS-2225] SQL-Dump im neuen Restic-Stand nicht bestätigt. Keine Rotation.")
    verify()
    container(ref, key, repo, [], "tag", "--set", "data", summary["snapshot_id"])
    rows = json.loads(container(ref, key, repo, [], "snapshots", "--json", "--host", "artimes", "--tag", "data"))
    confirmed = [row for row in rows if row.get("original") == summary["snapshot_id"]]
    check(len(confirmed) == 1, "[AS-2215] Neuer Sicherungsstand nicht bestätigt. Keine Rotation.")
    # Retagging changes the snapshot ID. Preserve both identifiers for recovery.
    if attempt.get() is not None:
        attempt.get().update(candidate_id=summary["snapshot_id"], snapshot_id=confirmed[0]["id"])
    record.update(snapshot=confirmed[0]["id"], databases=included, files=summary["total_files_processed"],
                  bytes=summary["total_bytes_processed"], success=timestamp())
    step("Ältere Stände nach Tages-, Wochen- und Monatsregeln aufräumen")
    verify()
    container(ref, key, repo, [], "forget", "--quiet", "--host", "artimes", "--tag", "data",
              "--group-by", "host,paths", *RETENTION, "--prune")
    verify()
    rows = json.loads(container(ref, key, repo, [], "snapshots", "--json", "--host", "artimes", "--tag", "data"))
    record["versions"] = [dict(id=row["id"][:12], time=row["time"],
                               sql=any(p.startswith("/databases/") and p.endswith(".sql.zst")
                                       for p in row["paths"])) for row in rows]
