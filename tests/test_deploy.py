# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Exercise upgrades without touching the actual system directories or services."""
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import deploy


class Upgrade(unittest.TestCase):
    def test_repair_update_requires_matching_failed_job(self):
        # An interrupted storage deployment retains the boot interlock.
        marker = self.live / "maintenance"
        marker.write_text("pending")
        journal = self.live / "storage.json"
        for state, plan in [("FORMATTING", "pending"), ("ERROR", "other")]:
            journal.write_text(json.dumps(dict(job=dict(state=state, plan=plan))))
            with self.assertRaises(ValueError):
                deploy.check_maintenance(self.live)
        journal.write_text(json.dumps(dict(job=dict(state="ERROR", plan="pending"))))
        deploy.check_maintenance(self.live)
        self.assertEqual(marker.read_text(), "pending")

    def setUp(self):
        # Keep three independent copies, just as on an installed server.
        sandbox = tempfile.TemporaryDirectory(dir=ROOT / "tests")
        self.addCleanup(sandbox.cleanup)
        root = Path(sandbox.name)
        self.old = root / "previous"
        self.old.mkdir()
        self.live = root / "system"
        self.live.mkdir()
        self.unit = self.live / "artimes-web.service"
        self.proxy = self.live / "artimes-caddy.conf"
        self.new = root / self.unit.name
        self.new.write_bytes(b"new")

        targets = {name: self.live / name for name in deploy.TARGETS}
        self.enterContext(patch.object(deploy, "TARGETS", targets))
        self.systemctl = self.enterContext(patch.object(deploy.subprocess, "run"))
        if os.name == "nt":
            # Windows does not expose Unix ownership or mode bits.
            self.enterContext(patch.object(deploy, "check_permissions"))

        with (self.old / "MANIFEST").open("w") as manifest:
            for file in (self.unit, self.proxy):
                file.write_bytes(b"old")
                (self.old / file.name).write_bytes(b"old")
                print(sha256(b"old").hexdigest(), file.name, sep="  ", file=manifest)

    def test_preview_upgrade_and_repeat(self):
        # A future version no longer ships the proxy override. Only that
        # exact copy may disappear, even if other files share its directory.
        local = self.live / "custom.conf"
        local.write_bytes(b"local")
        changes = deploy.plan(self.old, [self.new])
        self.assertTrue(self.proxy.exists())
        self.assertEqual(self.unit.read_bytes(), b"old")

        deploy.apply_changes(changes)
        self.assertEqual(self.unit.read_bytes(), b"new")
        self.assertFalse(self.proxy.exists())
        self.assertEqual(local.read_bytes(), b"local")
        self.assertEqual((self.old / self.proxy.name).read_bytes(), b"old")
        self.assertEqual(deploy.plan(self.old, [self.new]), {})
        self.systemctl.assert_not_called()

    def test_edited_override_stops_entire_plan(self):
        self.proxy.write_bytes(b"custom")
        with self.assertRaisesRegex(ValueError, self.proxy.name):
            deploy.plan(self.old, [self.new])
        self.assertEqual(self.unit.read_bytes(), b"old")
        self.assertEqual(self.proxy.read_bytes(), b"custom")

    def test_unrecorded_file_is_never_retired(self):
        self.assertEqual(deploy.plan(None, []), {})
        with self.assertRaises(ValueError):
            deploy.plan(None, [self.new])

    def test_damaged_original_prevents_cleanup(self):
        (self.old / self.proxy.name).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            deploy.plan(self.old, [self.new])

    def test_missing_unit_is_restored(self):
        self.unit.unlink()
        deploy.apply_changes(deploy.plan(self.old, [self.new]))
        self.assertEqual(self.unit.read_bytes(), b"new")

    def test_edit_after_preview_is_preserved(self):
        changes = deploy.plan(self.old, [self.new])
        self.unit.write_bytes(b"edited")
        with self.assertRaises(ValueError):
            deploy.apply_changes(changes)
        self.assertEqual(self.unit.read_bytes(), b"edited")

    def test_linked_copy_is_rejected(self):
        # Model a second hard link even on filesystems that forbid creating one.
        info = SimpleNamespace(st_mode=self.unit.stat().st_mode, st_nlink=2)
        with patch.object(Path, "lstat", return_value=info):
            with self.assertRaises(ValueError):
                deploy.live_digest(self.unit)

    def test_failed_disable_keeps_unit(self):
        # A retired service must stop successfully before its unit is removed.
        self.systemctl.side_effect = subprocess.CalledProcessError(1, "systemctl")
        with self.assertRaises(subprocess.CalledProcessError):
            deploy.apply_changes(deploy.plan(self.old, []))
        self.systemctl.assert_called_once_with(
            ["systemctl", "disable", "--now", self.unit.name], check=True)
        self.assertTrue(self.unit.exists())
