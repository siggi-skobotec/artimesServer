# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Exercise system actions without a real service manager, bus or network."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import daemon
import n1_leds
import system_admin as admin
from storage import StorageError


class SystemActions(unittest.TestCase):
    def test_concurrent_refreshes_share_two_minute_window(self):
        from concurrent.futures import ThreadPoolExecutor
        check = admin.UpdateCheck()
        with (patch.object(admin.time, "monotonic", return_value=20) as clock,
              patch.object(check, "remote_revision", return_value="a"*40) as lookup):
            with ThreadPoolExecutor(max_workers=8) as workers:
                results = list(workers.map(lambda _: check.get(), range(16)))
            self.assertTrue(all(result == results[0] for result in results))
            clock.return_value = 139.99
            self.assertEqual(check.get()["remote"], "a"*40)
            lookup.assert_called_once()
            clock.return_value = 140
            lookup.return_value = "b"*40
            self.assertEqual(check.get()["remote"], "b"*40)
            self.assertEqual(lookup.call_count, 2)

    def test_github_errors_are_cached_and_only_main_is_accepted(self):
        check = admin.UpdateCheck()
        with (patch.object(admin.time, "monotonic", return_value=0) as clock,
              patch.object(admin.subprocess, "run") as run):
            run.side_effect = admin.subprocess.TimeoutExpired("git", 10)
            self.assertIsNone(check.get()["remote"])
            self.assertIsNone(check.get()["remote"])
            run.assert_called_once()
            run.side_effect = None
            clock.return_value = 120
            run.return_value.stdout = "a"*40 + "\trefs/heads/other\n"
            self.assertIsNone(check.get()["remote"])
            clock.return_value = 240
            run.return_value.stdout = "b"*40 + "\trefs/heads/main\n"
            self.assertEqual(check.get()["remote"], "b"*40)
            self.assertEqual(run.call_args.args[0][-2:], [admin.REMOTE, "refs/heads/main"])

    def test_password_confirmation_and_action_whitelist(self):
        api = daemon.StorageAPI(Mock())
        api.authenticate = Mock(side_effect=StorageError("denied"))
        with patch.object(admin, "launch") as launch:
            for action, confirmed in (("update",False), ("shell",True), ("reboot",True), ("leds",True)):
                data = dict(op="storage.system", action=action, confirmed=confirmed)
                with self.assertRaises(StorageError):
                    api.dispatch(100, 100, json.dumps(data).encode())
            launch.assert_not_called()
            self.assertEqual(api.authenticate.call_count, 2)

    def test_update_checkout_and_installer(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root = Path(tmp)
            def simulate(args, **kw):
                if "pull" in args:
                    (Path(kw["cwd"])/"install.sh").write_text("# fixture")
            with (patch.object(admin, "BASE", root), patch.object(admin.host, "STATE", root),
                  patch.object(admin, "revision", return_value="b"*40), patch.object(admin,"report"),
                  patch.object(admin.subprocess, "run", side_effect=simulate) as run):
                admin.update()
                commands = [call.args[0] for call in run.call_args_list]
                self.assertEqual(commands[1][-4:], ("--ff-only", "--no-tags", admin.REMOTE, "main"))
                self.assertEqual(commands[2][-3:], ("--is-ancestor", "b"*40, "HEAD"))
                self.assertEqual(commands[-1], ("/bin/bash","install.sh","--update"))
                self.assertFalse(any(root.iterdir()))

    def test_job_locks(self):
        manager = Mock()
        manager.busy.return_value = True
        with (patch.object(admin.host,"acquire",return_value=nullcontext()),
              patch.object(admin,"status",return_value=dict(busy=True)) as status,
              patch.object(admin.subprocess,"run") as run):
            with self.assertRaisesRegex(StorageError, "2404"):
                admin.launch("reboot",manager)
            manager.busy.return_value = False
            with self.assertRaisesRegex(StorageError, "2405"):
                admin.launch("update",manager)
            run.assert_not_called()
            status.return_value = dict(busy=False)
            admin.launch("reboot",manager)
            self.assertEqual(run.call_args.args[0][-1], "reboot")

    def test_led_mode_and_slot_validation(self):
        controller = n1_leds.Controller(Mock(),Mock())
        with (patch.object(controller,"snapshot",return_value={"supported":True}),
              patch.object(controller,"activate") as activate, patch.object(n1_leds,"atomic") as write,
              patch.object(n1_leds,"DMI",MagicMock()), patch.object(n1_leds,"CONFIG",Mock())):
            n1_leds.CONFIG.is_symlink.return_value = False
            (n1_leds.DMI / "bios_version").read_text.return_value = "test"
            for mode, order in (("on",n1_leds.PORTS),("auto",["sata1"]*6)):
                with self.assertRaises(StorageError):
                    controller.save(mode,order)
            write.assert_not_called()
            controller.save("off",n1_leds.PORTS)
            self.assertEqual(json.loads(write.call_args.args[1])["mode"],"off")
            activate.assert_called_once_with(n1_leds.PORTS, "off", "backup")
            controller.snapshot.return_value["choices"] = {"a"*64: {}}
            with self.assertRaisesRegex(StorageError, "2407"):
                controller.save("auto", n1_leds.PORTS, "b"*64)
            controller.save("auto", n1_leds.PORTS, "a"*64)
            self.assertEqual(json.loads(write.call_args.args[1])["usb"], "a"*64)
