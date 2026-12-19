# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Host-side streaming dumps with calendar retention. No backup container."""

from datetime import datetime, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import subprocess
import uuid
import time

from docker_host import check
import linux_storage as host
from packages_host import timestamp, write


def keep_names(rows: list) -> set:
    """One file may satisfy multiple buckets. Always retain the newest success."""
    successes = sorted((r for r in rows if r["status"] == "OK"), key=lambda r:r["time"], reverse=True)
    keep = {r["name"] for r in successes[:6]}
    for fmt, limit in (("%Y-%m-%d", 7), ("%G-%V", 4), ("%Y-%m", 6)):
        buckets = set()
        for row in successes:
            key = datetime.fromisoformat(row["time"]).strftime(fmt)
            if key not in buckets:
                keep.add(row["name"])
                buckets.add(key)
            if len(buckets) >= limit:
                break
    return keep


def list_dumps(pkg) -> list:
    folder = pkg.base / "backup/database"
    check(not (pkg.base / "backup").is_symlink() and not folder.is_symlink(),
          "[AS-2050] Verlinktes Sicherungsverzeichnis.")
    rows = []
    for path in sorted(folder.glob("*.sql.zst.json"), reverse=True):
        check(not path.is_symlink(), "[AS-2051] Verlinkte Sicherungsmetadaten.")
        row = json.loads(path.read_bytes())
        name = row["name"]
        check(name+".json" == path.name and re.fullmatch(r"[a-z0-9_]+_[0-9]{8}_[0-9]{6}_[a-f0-9]{12}\.sql\.zst", name),
              "[AS-2052] Ungültiger Sicherungsname.")
        data = folder / name
        if data.is_file() and not data.is_symlink() and data.stat().st_size == row["size"]:
            rows.append(row)
    return rows


def stream(command: list, target: Path, config: dict, metrics=None):
    """Check BOTH exit codes. A valid zstd stream may still contain truncated SQL."""
    if metrics is None:
        metrics = {}
    compress = ["ionice", "-c", "3", "nice", "-n", "15", "zstd", "-q",
                "-"+str(config["level"]), "-T"+str(config["threads"]), "-c"]
    with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as output:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=host.ENV) as sql:
            try:
                result = subprocess.run(compress, stdin=sql.stdout, stdout=output, env=host.ENV,
                                        stderr=subprocess.DEVNULL, timeout=7200)
                sql.stdout.close()
                metrics.update(sql_exit=sql.wait(timeout=60), compression_exit=result.returncode)
                check(metrics["sql_exit"] == 0 and result.returncode == 0,
                      "[AS-2053] Datenbankexport oder Kompression fehlgeschlagen.")
            finally:
                if sql.poll() is None:
                    sql.kill()
            output.flush()
            os.fsync(output.fileno())
    # Validate the entire stream and count bytes in a single pass. No
    # plaintext dump is written to disk or buffered in the daemon.
    with subprocess.Popen(["zstd", "-dc", "--", str(target)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env=host.ENV) as reader:
        try:
            count = subprocess.run(["wc", "-c"], stdin=reader.stdout, capture_output=True,
                                   timeout=7200, env=host.ENV)
            reader.stdout.close()
            metrics["archive_exit"] = reader.wait(timeout=60)
            check(metrics["archive_exit"] == 0 and count.returncode == 0 and int(count.stdout) > 0,
                  "[AS-2053] Komprimierter Datenbankexport unvollständig.")
            metrics.update(raw_bytes=int(count.stdout), compressed_bytes=target.stat().st_size)
        finally:
            if reader.poll() is None:
                reader.kill()


def dump(pkg) -> dict:
    started = time.monotonic()
    metrics = dict(database=pkg.spec["database"], published=False)
    pkg.record.update(attempt=timestamp(), dump_metrics=metrics)
    pkg.save()
    try:
        return export_dump(pkg, metrics)
    finally:
        metrics["duration_seconds"] = time.monotonic()-started
        pkg.save()


def export_dump(pkg, metrics):
    pkg.guard()
    pkg.step("SQL-Dump erstellen und prüfen")
    record = pkg.record
    db = pkg.spec["database"]
    check(re.fullmatch("[a-z0-9_]+", db), "[AS-2054] Datenbankname ungültig.")
    # Use the same credentials for the engine check and the export.
    options = "--defaults-extra-file=/run/secrets/client.cnf"
    query = ("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='"+db+
             "' AND TABLE_TYPE='BASE TABLE' AND ENGINE <> 'InnoDB'")
    def sql(statement):
        return pkg.compose("exec", "-T", "db", "mariadb", options, "-N", "-e", statement)
    check(sql(query) == "0", "[AS-2055] Nichttransaktionale Tabellen. Sicherung angehalten.")
    version = sql("SELECT VERSION()")
    command = [*pkg.compose_args(), "exec", "-T", "db", "mariadb-dump", options,
               "--single-transaction", "--quick", "--routines", "--events", "--triggers",
               "--default-character-set=utf8mb4", "--databases", db]
    previous = list_dumps(pkg)
    folder = pkg.base / "backup/database"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    name = f"{db}_{stamp}_{uuid.uuid4().hex[:12]}.sql.zst"
    partial = folder / (name+".partial")
    link = folder / (name+".link")
    latest = folder / "latest.sql.zst"
    check(not latest.exists() or latest.is_symlink(), "[AS-2056] Fremde Datei am Sicherungslink.")
    try:
        stream(command, partial, record["settings"], metrics)
        with partial.open("rb") as source:
            checksum = file_digest(source, "sha256").hexdigest()
        row = dict(name=name, time=timestamp(), database=db, mariadb=version,
                   application=record.get("version"), size=partial.stat().st_size,
                   sha256=checksum, status="OK")
        partial.replace(folder / name)
        write(folder / (name+".json"), row)
        link.symlink_to(name)
        link.replace(latest)
        metrics["published"] = True
        record["success"] = row["time"]
        record["dump_error"] = ""
        pkg.save()
    finally:
        partial.unlink(missing_ok=True)
        link.unlink(missing_ok=True)

    # A failed export never reaches pruning. Keep a pending rollback's dump.
    keep = keep_names([row, *previous])
    keep.add(record.get("protected_dump"))
    for old in previous:
        if old["name"] not in keep:
            (folder / old["name"]).unlink()
            (folder / (old["name"]+".json")).unlink()
    metrics["retained"] = len(keep - {None})
    return row
