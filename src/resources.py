# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""One sampler per daemon. All consumers share immutable completed buckets."""

from collections import deque
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
from statistics import median
import threading
import time

import docker_host
from storage import atomic

KEYS = ("cpu", "ram", "iowait", "swap")
WINDOWS = {15: 240, 300: 288}


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds")


def read_kernel() -> tuple:
    # Linux already includes guest ticks in user and nice. Steal consumes
    # available capacity, while iowait is tracked separately from busy time.
    with Path("/proc/stat").open() as counters:
        ticks = tuple(map(int, counters.readline().split()[1:9]))
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, _, value = line.partition(":")
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            memory[key] = int(value.split()[0]) * 1024
    return ticks, memory


def measure(previous, ticks, memory) -> dict:
    values = dict.fromkeys(KEYS)
    if previous and len(previous) == len(ticks) == 8:
        delta = [a-b for a, b in zip(ticks, previous)]
        total = sum(delta)
        if min(delta) >= 0 and total:
            values.update(cpu=round(100*(total-delta[3]-delta[4])/total, 2),
                          iowait=round(100*delta[4]/total, 2))
    for key, capacity, free in (("ram", "MemTotal", "MemAvailable"), ("swap", "SwapTotal", "SwapFree")):
        size = memory.get(capacity)
        if size and 0 <= memory.get(free, -1) <= size:
            values[key] = round(100*(size-memory[free])/size, 2)
            if key == "ram":
                values.update(total=size, used=size-memory[free])
    return values


def aggregate(rows: list) -> dict:
    result = {}
    for key in KEYS:
        values = [r[key] for r in rows if r.get(key) is not None]
        if values:
            result[key] = dict(min=min(values), median=median(values), max=max(values), count=len(values))
    return result


class Resources:
    def __init__(self, manager):
        self.manager = manager
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.raw = deque(maxlen=300)
        self.history = {n: deque(maxlen=count) for n, count in WINDOWS.items()}
        self.previous = self.last = None
        self.current = {}
        self.job = None
        self.persistence = "RAM"
        self.restored = False

    def begin_job(self):
        with self.lock:
            self.job = {}

    def finish_job(self):
        with self.lock:
            job, self.job = self.job, None
            return {k: dict(mean=round(total/count, 2), max=peak, count=count)
                    for k, (total, peak, count) in (job or {}).items()}

    def sample(self, second: int, wall: float, ticks, memory):
        with self.lock:
            # Work in monotonic seconds, including across NTP changes. Missing
            # slots stay empty. Even a long suspend takes at most 300 iterations.
            if self.last is not None and second <= self.last:
                return
            if self.last is not None and second > self.last + 1:
                self.previous = None
                for gap in range(max(self.last+1, second-300), second):
                    self.raw.append((gap, {}))
            values = measure(self.previous, ticks, memory)
            self.previous, self.last = ticks, second
            self.raw.append((second, values))
            self.current = dict(values, checked_at=iso(wall))
            if self.job is not None:
                for k in KEYS:
                    if values[k] is not None:
                        total, peak, count = self.job.get(k, (0, 0, 0))
                        self.job[k] = (total+values[k], max(peak, values[k]), count+1)
            for interval, ring in self.history.items():
                if (second+1) % interval == 0:
                    rows = [r for t, r in self.raw if t > second-interval]
                    ring.append(dict(at=iso(wall), tick=second, **aggregate(rows)))

    def snapshot(self, interval=None) -> dict:
        with self.lock:
            now = int(time.monotonic())
            data = dict(schema_version=1, current=self.current if self.last is not None and now-self.last < 4 else {},
                        recent=aggregate([r for t, r in self.raw if now-15 < t <= now]),
                        persistence=self.persistence, history={})
            for seconds, ring in self.history.items():
                if interval and interval != seconds:
                    continue
                data["history"][str(seconds)] = [
                    dict(row, age=now-row["tick"]) for row in ring
                    if 0 <= now-row["tick"] < seconds*ring.maxlen]
            return data

    def store(self, restore=False):
        # This runs outside the sampler. Never create a directory on SYSTEM
        # when the verified DOCKER subvolume isn't mounted.
        try:
            if not self.manager or self.manager.busy():
                return
            pool = docker_host.select(self.manager.state)
            root = docker_host.validate(pool, 0)
            # Pin the verified directory while saving so a detached drive
            # cannot redirect the write into the underlying system directory.
            fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                if not docker_host.host.mounted(str(root), pool["uuid"], "@docker"):
                    return
                if os.stat(root).st_dev != os.fstat(fd).st_dev:
                    return
                path = Path("/proc/self/fd") / str(fd) / ".artimes-metrics-v1.json"
                # A pool can become available after boot. Read its history
                # before the first write, even on a delayed mount.
                if not self.restored:
                    self.store_file(path, True)
                    self.restored = True
                if not restore:
                    self.store_file(path, False)
            finally:
                os.close(fd)
            self.persistence = "DOCKER"
        except Exception:
            self.persistence = "RAM"
            logging.debug("Messhistorie nur im RAM verfügbar.")

    def store_file(self, path: Path, restore: bool):
        """Refuse foreign files. Only data produced by this service are eligible."""
        if path.is_symlink():
            raise ValueError()
        if path.exists():
            st = path.stat()
            if not path.is_file() or st.st_size > 1048576 or st.st_nlink != 1:
                raise ValueError()
            if os.name == "posix" and (st.st_uid != os.geteuid() or st.st_mode & 0o077):
                raise ValueError()
            data = json.loads(path.read_bytes())
            if data.get("schema_version") != 1 or data.get("source") != "artimes-metrics":
                raise ValueError()
            if restore:
                for n, ring in self.history.items():
                    older = []
                    for row in data["history"][str(n)]:
                        age = int(time.time()-datetime.fromisoformat(row["at"]).timestamp())
                        if 0 <= age < n*ring.maxlen:
                            older.append(dict(row, tick=int(time.monotonic())-age))
                    with self.lock:
                        free = ring.maxlen-len(ring)
                        if free:
                            ring.extendleft(reversed(older[-free:]))
        if not restore:
            data = dict(self.snapshot(), source="artimes-metrics")
            atomic(path, json.dumps(data, allow_nan=False).encode())

    def collect(self):
        while not self.stop.is_set():
            second = int(time.monotonic())
            try:
                self.sample(second, time.time(), *read_kernel())
            except (OSError, ValueError, IndexError):
                self.sample(second, time.time(), (), {})
            self.stop.wait(max(.01, second+1-time.monotonic()))

    def persist(self):
        self.store(restore=True)
        while not self.stop.wait(300):
            self.store()
        self.store()
