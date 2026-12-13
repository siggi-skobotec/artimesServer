# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Exercise package controls with temporary files and synthetic devices only."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import docker_host as runtime
from storage import StorageError


class Runtime(unittest.TestCase):
    def test_pool_selection(self):
        pool = dict(flags=["DOCKER"], mounts={"DOCKER": "/srv/docker/main_disk"}, uuid="test")
        for pools in ([], [pool, pool]):
            with self.assertRaises(StorageError):
                runtime.select(dict(pools=pools))
        self.assertEqual(runtime.binding(pool)["uuid"], "test")
        with self.assertRaises(StorageError):
            runtime.binding(dict(pool, mounts={"DOCKER": "/srv/docker/../root"}))

    def test_wrong_mount_stops_before_start(self):
        pool = dict(mounts={"DOCKER": "/srv/docker/main_disk"}, uuid="test")
        with (patch.object(runtime.host, "verify", side_effect=StorageError("missing")),
              patch.object(runtime, "run") as command, patch.object(runtime.CONFIG.__class__, "exists", return_value=False)):
            with self.assertRaises(StorageError):
                runtime.activate(pool)
            command.assert_not_called()
