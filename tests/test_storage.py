# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Isolated simulation only. No test opens real devices or starts system tools."""
from copy import deepcopy
import io
import json
import subprocess
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import cli
import daemon
import linux_storage as linux
import storage
from storage import StorageError
import web


def draft(devices=("a",), flags=("DATA",), name="disk1", **extra):
    return dict(name=name, devices=list(devices), flags=list(flags), **extra)


class SimulatedHost:
    """Stand in for all Linux interactions. Keep unrelated bytes observable."""

    def __init__(self):
        self.disks = []
        self.media = {}
        self.events = []
        self.fail = ""
        for index, key in enumerate(("a", "b", "c", "usb", "os")):
            self.disks.append(dict(key=key, model="simulated", path="/sim/" + key,
                                   serial=key, identity=key, size=(index+1)*1024**3,
                                   blocked="SYSTEM" if key == "os" else "", system=key == "os",
                                   sequence=index, mounts=[], parts=[]))
            self.media[key] = dict(table="MBR" if key == "a" else "GPT", fs="old")

    def scan(self):
        return deepcopy(self.disks)

    def acquire(self):
        return io.BytesIO()

    def preflight(self, pools):
        pass

    def consumers(self):
        return [dict(unit="simulated", active=True)]

    def guard(self, pools, marker, services):
        self.events.append("guard")

    def cancel_unpublished(self, pools, services):
        self.events.append("cancel")

    def stop(self, services):
        self.events.append("stop")

    def protect_targets(self, pool):
        if self.fail == "guard-" + pool["name"]:
            raise StorageError("Mountschutz fehlt")
        self.events.append("protect")

    def release(self, pools):
        self.events.append("release")

    def partition(self, member):
        key = member["key"]
        if self.fail == key:
            raise StorageError("Gerät ausgefallen")
        self.events.append("gpt-" + key)
        self.media[key] = dict(table="GPT", partitions=1)
        return {"uuid": "partition-" + key}

    def format_pool(self, pool):
        self.events.append("format")
        for key in pool["devices"]:
            self.media[key]["fs"] = "btrfs"
        return "uuid-" + pool["name"]

    def mount_pool(self, pool):
        if self.fail == "mount":
            raise StorageError("Mount fehlt")
        self.events.extend(pool["mounts"].values())

    def verify(self, pool):
        self.events.append("verify")

    def pool_usage(self, pool):
        # Both subvolumes share one set of filesystem counters.
        return dict(fssize=1000, fsused=250, fsavail=700)

    def condition(self, pool):
        if not set(pool["devices"]).intersection(d["key"] for d in self.disks):
            return "MISSING"
        return "READY"

    def dependencies(self, services, pools):
        self.events.append("dependencies")

    def restart(self, services):
        self.events.append("restart")


class Isolated(unittest.TestCase):
    def setUp(self):
        # Even an accidental call into the production adapter cannot spawn tools.
        self.enterContext(patch("linux_storage.subprocess.run", side_effect=AssertionError))
        directory = self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent))
        self.base = Path(directory)
        self.host = SimulatedHost()
        self.manager = storage.Manager(self.host, self.base)

    def finish(self):
        deadline = time.monotonic() + 8
        while self.manager.running:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
        return self.manager.status()

    def apply(self, specs):
        plan = self.manager.plan("root", specs)
        self.manager.apply("root", plan["token"])
        return self.finish()


class Planning(Isolated):
    def test_missing_journal_never_resets_ownership(self):
        self.manager.marker.write_text("pending")
        with self.assertRaises(StorageError):
            storage.Manager(self.host, self.base)
        with self.assertRaises(StorageError):
            daemon.StorageAPI(None).dispatch(0, 100, b'{"op":"storage.plan","pools":[]}')

    def test_invalid_assignments(self):
        invalid = [
            [draft(["os"])], [draft(["a", "a"])], [draft(), draft(name="other")],
            [draft(), draft(["b"], name="DISK1")], [draft(flags=[])],
            [draft(name="../root")], [draft(flags=["OTHER"])],
            [draft(mode="RAID5")], [draft(mode="RAID1")],
            [draft(["a", "b"], mode="SINGLE")], [draft(["a", "b"], mode="RAID1C3")],
            [draft(flags=["DOCKER"]), draft(["b"], ["DOCKER"], "other")],
        ]
        for specs in invalid:
            with self.subTest(specs=specs), self.assertRaises(StorageError):
                self.manager.plan("root", specs)
        self.assertEqual(self.host.events, [])
        self.assertFalse(self.manager.path.exists())

    def test_graph(self):
        # Both parents of a repeated RAID mapping must be protected through
        # a crypt layer and an LV, even though the LV appears twice.
        def node(key, kind, *children):
            return {"maj:min": key, "type": kind, "children": list(children)}
        raid = node("md", "raid1", node("crypt", "crypt", node("lv", "lvm")))
        devices, parents = linux.topology([node("a", "disk", node("a1", "part", raid)),
                                           node("b", "disk", raid)])
        self.assertEqual(linux.physical("lv", devices, parents), {"a", "b"})
        with self.assertRaises(StorageError):
            linux.physical("unknown", devices, parents)
        parents["md"].add("lv")
        with self.assertRaises(StorageError):
            linux.physical("lv", devices, parents)

    def test_unequal_capacity(self):
        self.assertEqual(storage.capacity("RAID1", [10, 4, 2]), 6)
        self.assertEqual(storage.capacity("RAID1C3", [8, 8, 2, 1]), 3)
        self.assertEqual(storage.capacity("RAID0", [8, 2]), 4)

    def test_stale_confirmation(self):
        first = self.manager.plan("root", [draft()])
        self.manager.plan("root", [draft(["b"])])
        with self.assertRaises(StorageError):
            self.manager.apply("root", first["token"])
        self.assertFalse(self.host.events)

    def test_changed_identity_or_system(self):
        for field in ("serial", "sequence", "blocked", "parts"):
            with self.subTest(field=field):
                plan = self.manager.plan("root", [draft()])
                with patch.dict(self.host.disks[0], {field: "changed"}):
                    with self.assertRaises(StorageError):
                        self.manager.apply("root", plan["token"])
        self.assertEqual(self.host.events, [])

    def test_daemon_authorization(self):
        api = daemon.StorageAPI(self.manager)
        for uid, body in [(999, dict(op="storage.status")),
                          (100, dict(op="storage.resume")),
                          (100, dict(op="storage.apply", confirmed=False))]:
            with self.assertRaises(StorageError):
                api.dispatch(uid, 100, json.dumps(body).encode())
        token = self.manager.plan("web", [draft()])["token"]
        packet = json.dumps(dict(op="storage.apply", token=token, confirmed=True, password="invalid"))
        with patch("daemon.auth.accounts", return_value={}), patch("daemon.auth.verify", return_value=False):
            with self.assertRaises(StorageError):
                api.dispatch(100, 100, packet.encode())
        self.assertFalse(self.host.events)


class Provision(Isolated):
    def test_all_mount_guards_precede_first_write(self):
        self.host.fail = "guard-two"
        original = deepcopy(self.host.media)
        result = self.apply([draft(), draft(["b"], name="two")])
        self.assertIn("Mountschutz", result["job"]["error"])
        self.assertTrue(result["maintenance"])
        self.assertEqual(self.host.media, original)
        self.assertNotIn("gpt-a", self.host.events)

    def test_single_docker_and_repeat(self):
        spec = draft(flags=["DATA", "DOCKER"])
        before = deepcopy(self.host.media)
        result = self.apply([spec])
        self.assertFalse(result["maintenance"])
        self.assertEqual(result["pools"][0]["mode"], "SINGLE")
        self.assertIn("/srv/data/disk1", self.host.events)
        self.assertIn("/srv/docker/disk1", self.host.events)
        self.assertEqual(self.host.media["a"], dict(table="GPT", partitions=1, fs="btrfs"))
        for key in ("b", "c", "usb", "os"):
            self.assertEqual(self.host.media[key], before[key])
        restarted = storage.Manager(self.host, self.base)
        self.assertFalse(restarted.plan("root", [spec])["pools"])
        self.assertEqual(self.host.events.count("format"), 1)
        for change in (draft(flags=["BACKUP"]), draft(["b"], ["DOCKER"], "duplicate"),
                       draft(name="replacement")):
            with self.assertRaises(StorageError):
                restarted.plan("root", [change])

    def test_raid_and_usb(self):
        result = self.apply([draft(["a", "b"]), draft(["usb"], ["BACKUP"], "usb_backup")])
        self.assertEqual(result["pools"][0]["mode"], "RAID1")
        self.assertEqual(self.host.events.count("format"), 2)
        self.assertEqual(self.host.media["b"]["partitions"], 1)
        self.assertIn("/srv/backup/usb_backup", self.host.events)
        self.host.disks = [d for d in self.host.disks if d["key"] != "usb"]
        restart = storage.Manager(self.host, self.base)
        missing = restart.status()["pools"][1]
        self.assertEqual(missing["state"], "MISSING")
        self.assertNotIn("usage", missing)
        self.assertNotIn("usage", restart.state["pools"][0])
        self.assertEqual(self.host.events.count("format"), 2)

    def test_interruption_locks_across_restart(self):
        self.host.fail = "b"
        result = self.apply([draft(), draft(["b"], name="two")])
        self.assertTrue(result["maintenance"])
        self.assertEqual(result["job"]["state"], "ERROR")
        self.assertIn("ausgefallen", result["job"]["error"])
        self.assertEqual(self.host.media["a"]["fs"], "btrfs")
        self.assertNotIn("restart", self.host.events)
        restart = storage.Manager(self.host, self.base)
        with self.assertRaises(StorageError):
            restart.plan("root", [draft()])
        with self.assertRaises(StorageError):
            restart.resume()
        self.assertEqual(self.host.events.count("format"), 1)

    def test_resume_only_mounts_and_verifies(self):
        self.host.fail = "mount"
        self.assertTrue(self.apply([draft()])["maintenance"])
        self.host.fail = ""
        self.manager = storage.Manager(self.host, self.base)
        self.manager.resume()
        self.assertFalse(self.finish()["maintenance"])
        self.assertEqual(self.host.events.count("format"), 1)

    def test_cancel_after_restart_never_replays_writes(self):
        self.host.fail = "mount"
        failed = self.apply([draft(["a", "b"], mode="RAID0")])
        before = deepcopy(self.host.media)
        self.manager = storage.Manager(self.host, self.base)
        with self.assertRaisesRegex(StorageError, "AS-1029"):
            self.manager.cancel("stale")
        self.manager.cancel(failed["checkpoint"])
        restored = storage.Manager(self.host, self.base)
        self.assertFalse(restored.busy())
        self.assertEqual(restored.status()["job"]["state"], "CANCELLED")
        with self.assertRaises(StorageError):
            restored.resume()
        self.assertTrue(restored.plan("root", [draft()])["token"])
        self.assertEqual(self.host.media, before)
        self.assertNotIn("restart", self.host.events)
        self.assertEqual(self.host.events.count("format"), 1)

    def test_committed_pool_cannot_be_cancelled(self):
        with patch.object(self.host, "restart", side_effect=StorageError("offline")):
            result = self.apply([draft()])
        with self.assertRaisesRegex(StorageError, "AS-1031"):
            self.manager.cancel(result["checkpoint"])
        self.assertTrue(self.manager.marker.exists())
        self.assertNotIn("cancel", self.host.events)

    def test_concurrent_writer(self):
        entered = threading.Event()
        release = threading.Event()
        def pause(*args):
            entered.set()
            release.wait(5)
        self.host.release = pause
        plan = self.manager.plan("root", [draft()])
        self.manager.apply("root", plan["token"])
        try:
            self.assertTrue(entered.wait(5))
            with self.assertRaises(StorageError):
                self.manager.plan("root", [draft()])
            with self.assertRaises(StorageError):
                self.manager.cancel("stale")
            with self.assertRaises(StorageError):
                self.manager.resume()
            self.assertTrue(self.manager.status()["maintenance"])
        finally:
            release.set()
            self.finish()


class Adapter(Isolated):
    def test_pool_usage_reads_one_matching_mount_only(self):
        pool = dict(uuid="sim", mounts={"DATA": "/sim/data", "DOCKER": "/sim/docker"})
        with patch("linux_storage.run", return_value="sim /@data 1000 250 700") as query:
            self.assertEqual(linux.pool_usage(pool), self.host.pool_usage(pool))
            query.assert_called_once()
            for row in ("system / 1000 250 700", "sim /@other 1000 250 700", "sim /@data - - -"):
                query.return_value = row
                self.assertEqual(linux.pool_usage(pool), {})
            query.side_effect = StorageError("unavailable")
            self.assertEqual(linux.pool_usage(pool), {})

    def test_fresh_server_without_optional_services(self):
        # A filtered query with no matching units can return 1 and no text.
        # A healthy base installation still lists the management daemon.
        def systemctl(args, **kwargs):
            self.assertEqual(args[:2], ("systemctl", "list-unit-files"))
            if any(not arg.startswith("-") for arg in args[2:]):
                return subprocess.CompletedProcess(args, 1, "", "")
            return subprocess.CompletedProcess(args, 0, "artimes-rctrl.service enabled\n"
                                               "ssh.service enabled\n\ncaddy.service enabled\n", "")

        self.host.consumers = linux.consumers
        with patch("linux_storage.subprocess.run", side_effect=systemctl):
            result = self.apply([draft(["a", "b"], ["DATA", "DOCKER"], "main_disk", mode="RAID0")])
        self.assertEqual(result["job"]["services"], [])
        self.assertEqual(result["job"]["state"], "READY")
        self.assertEqual(self.host.events.count("format"), 1)

    def test_systemd_failure_before_maintenance(self):
        # A real systemd failure must not be interpreted as an empty list.
        self.host.consumers = linux.consumers
        for reason in ("", "Failed to connect to bus"):
            result = subprocess.CompletedProcess([], 1, "", reason)
            with (patch("linux_storage.subprocess.run", return_value=result),
                  self.assertLogs(level="ERROR") as journal):
                with self.assertRaises(StorageError) as caught:
                    self.apply([draft()])
            self.assertIn("systemctl list-unit-files", journal.output[0])
            self.assertIn("systemctl list-unit-files", str(caught.exception))
            self.assertIn(reason or "keine Fehlerdetails", str(caught.exception))
            self.assertIn("Keine Datenträger geändert", str(caught.exception))
            self.assertFalse(self.manager.busy())
            self.assertFalse(self.host.events)
            self.assertIsNone(self.manager.state["job"])

    def test_service_state_failure_identifies_unit(self):
        # Discovery succeeded, but the service state could not be verified.
        responses = [subprocess.CompletedProcess([], 0, "docker.socket enabled", ""),
                     subprocess.CompletedProcess([], 1, "", "")]
        with (patch("linux_storage.subprocess.run", side_effect=responses),
              self.assertLogs(level="ERROR"), self.assertRaises(StorageError) as error):
            linux.consumers()
        self.assertIn("systemctl show", str(error.exception))
        self.assertIn("docker.socket", str(error.exception))

    def test_root_swap_and_indirect_boot_members(self):
        # All files and mount observations below are synthetic, including
        # the simulated swap partition and an unmounted EFI partition.
        nodes = [{"maj:min": key, "type": "disk"} for key in ("a", "b", "c", "d")]
        nodes[0]["children"] = [{"maj:min": "lv", "type": "lvm"}]
        devices, parents = linux.topology(nodes)
        table = {"/": [("lv", "ext4", "/dev/root")],
                 "/mnt/data": [("d", "ext4", "/dev/test")]}
        def contents(path):
            if path.name == "swaps":
                return "Filename Type\n/dev/swap partition\n"
            return "/dev/efi /boot/efi vfat defaults 0 0\n"
        with (patch.object(Path, "glob", return_value=[]),
              patch.object(Path, "read_text", contents),
              patch("linux_storage.device_number", side_effect={"/dev/efi":"b", "/dev/swap":"c"}.__getitem__)):
            protected, removable, _ = linux.usage(devices, parents, table)
            self.assertEqual(protected, {"a", "b", "c"})
            self.assertEqual(removable["d"], ["/mnt/data"])
            with self.assertRaises(StorageError):
                linux.usage(devices, parents, {})
            with self.assertRaises(StorageError):
                linux.usage(devices, parents, {"/": [("unresolved", "ext4", "/dev/root")]})

    def test_active_dependency_after_confirmation_prevents_gpt(self):
        member = dict(self.host.disks[0], dev="1:0")
        for field in ("blocked", "sequence", "parts", "mounts"):
            observed = dict(member)
            observed.update(bus="fake", sector=512)
            planned = dict(observed)
            observed[field] = "changed"
            with (patch("linux_storage.scan", return_value=[observed]),
                  patch("linux_storage.pinned", return_value=123),
                  patch("linux_storage.run") as command, self.assertRaises(StorageError)):
                linux.partition(planned)
            command.assert_not_called()

    def test_systemd_guards_and_optional_backup(self):
        # A missing backup disk must not gate Docker or management services.
        def fake(*args, **kwargs):
            if args[1] == "list-unit-files":
                return "docker.service enabled\nartimes-backup.service enabled\ncontainerd.service enabled"
            if args[0] == "systemd-escape":
                return args[-1].strip("/").replace("/", "-") + ".mount"
            return "active"
        pools = storage.build_plan([draft(), draft(["usb"], ["BACKUP"], "copy")],
                                   self.host.scan(), [])
        with (patch("linux_storage.UNITS", self.base),
              patch("linux_storage.run", side_effect=fake),
              patch("linux_storage.Path.is_file", return_value=False)):
            services = linux.consumers()
            linux.guard(pools, self.base / "maintenance", services)
            self.assertEqual(len(services), 2)
            files = list((self.base / "docker.service.d").glob("*.conf"))
            content = "".join(p.read_text() for p in files)
            self.assertIn("ConditionPathExists=!", content)
            self.assertIn("BindsTo=srv-data-disk1.mount", content)
            self.assertNotIn("srv-backup", content)

    def test_invalid_profiles_stop_verification(self):
        with (patch("linux_storage.Path.iterdir", return_value=[Path("fake")]),
              patch("linux_storage.Path.resolve", return_value=Path("fake")),
              patch("linux_storage.run", return_value="Data, raid0: total=1\nMetadata, raid1: total=1"),
              self.assertRaises(StorageError)):
            linux.check_members(dict(uuid="fixture", mode="RAID1"), "/fake", ["/sim/fake"])

    def test_realistic_df_profile_spelling_and_mixed_profiles(self):
        # A two-member filesystem must verify both kernel slots and both
        # profile classes. System and GlobalReserve are independent rows.
        paths = [Path("nvme0n1p1"), Path("nvme1n1p1")]
        pool = dict(uuid="sim", mode="RAID0")
        output = "Data, RAID0: total=1\nSystem, RAID1: total=2\nMetadata, RAID1: total=3"
        with (patch("linux_storage.Path.iterdir", return_value=paths),
              patch("linux_storage.Path.resolve", lambda path, **kw: path),
              patch("linux_storage.run", return_value=output) as probe):
            linux.check_members(pool, "/fake", paths)
            for value, code in [(output + "\nData, single: total=4", 1801),
                                (output.replace("Metadata, RAID1", "Metadata, DUP"), 1802),
                                ("", 1801)]:
                probe.return_value = value
                with self.assertRaisesRegex(StorageError, f"AS-{code}.*erkannt"):
                    linux.check_members(pool, "/fake", paths)

    def test_cancel_only_removes_exact_unpublished_bindings(self):
        pools = storage.build_plan([draft()], self.host.scan(), [])
        services = self.host.consumers()
        with (patch("linux_storage.UNITS", self.base),
              patch("linux_storage.run", return_value="sim.mount"),
              patch("linux_storage.check_fstab"),
              patch("linux_storage.mounts", return_value={"/srv/data/disk1": []}) as mounts):
            linux.guard(pools, self.manager.marker, services)
            binding = next(self.base.glob("*.d/91-*.conf"))
            original = binding.read_bytes()
            with self.assertRaises(StorageError):
                linux.cancel_unpublished(pools, services)
            mounts.return_value = {}
            binding.write_bytes(b"foreign")
            with self.assertRaises(StorageError):
                linux.cancel_unpublished(pools, services)
            self.assertEqual(binding.read_bytes(), b"foreign")
            binding.write_bytes(original)
            linux.cancel_unpublished(pools, services)
            self.assertFalse(binding.exists())
            self.assertTrue(list(self.base.glob("*.d/90-*.conf")))

    def test_no_write_without_exact_mount(self):
        pool = dict(uuid="sim", mounts={"DATA": "/sim/data"})
        with (patch("linux_storage.identity_map", return_value=[]),
              patch("linux_storage.check_fstab"), patch("linux_storage.mounted", return_value=False),
              patch("linux_storage.os.open") as opened, self.assertRaises(StorageError)):
            linux.verify(pool)
        opened.assert_not_called()

    def test_fstab_preserves_foreign_bytes(self):
        target = self.base / "fstab"
        original = b"# existing\nUUID=x /other ext4 defaults 0 0\n"
        target.write_bytes(original)
        pool = dict(id="test", uuid="fs", mounts={"BACKUP": "/srv/backup/test"})
        from types import SimpleNamespace
        info = SimpleNamespace(st_uid=0, st_mode=0o100644)
        with (patch("linux_storage.FSTAB", target), patch.object(Path, "lstat", return_value=info)):
            linux.check_fstab(pool, publish=True)
            linux.check_fstab(pool, publish=True)
            linux.check_fstab(pool, verify=True)
            with self.assertRaises(StorageError):
                linux.check_fstab(pool, unpublished=True)
            result = target.read_bytes()
            self.assertTrue(result.startswith(original))
            self.assertEqual(result.count(b"UUID=fs"), 1)
            self.assertIn(b"subvol=@backup,nofail", result)
            target.write_bytes(result.replace(b"nofail", b"changed"))
            with self.assertRaises(StorageError):
                linux.check_fstab(pool, publish=True)

    def test_single_table_command_and_no_trim(self):
        # Test argument generation only. Neither paths nor fds reference real media.
        member = dict(path="/sim", dev="1:1", sequence=4, partition=dict(
            path="/sim1", dev="1:2", uuid="part"))
        with (patch("linux_storage.pinned", return_value=123),
              patch("linux_storage.current"), patch("linux_storage.partition_info",
              return_value=member["partition"]), patch("linux_storage.run") as run):
            linux.partition(member)
            self.assertEqual(run.call_args_list[0].args[0], "sfdisk")
            self.assertIn("label: gpt", run.call_args_list[0].kwargs["text"])
            for mode, (_, data, meta) in storage.PROFILES.items():
                linux.format_pool(dict(name="sim", expected_uuid="fixture", mode=mode, members=[member]))
                args = run.call_args_list[-2].args
                self.assertEqual(args[:3], ("mkfs.btrfs", "-f", "-K"))
                self.assertEqual(args[args.index("-d")+1], data)
                self.assertEqual(args[args.index("-m")+1], meta)
            self.assertNotIn("wipefs", [c.args[0] for c in run.call_args_list])


class Interfaces(Isolated):
    def test_error_numbers_match_public_catalog(self):
        # A wiki article must continue to refer to one error only. Collect
        # explicit identifiers, including the two branches of profile checks.
        import ast
        import re
        root = Path(__file__).resolve().parents[1]
        codes = []
        for module in ("storage", "linux_storage", "daemon", "web", "cli"):
            source = (root / "src" / (module + ".py")).read_text(encoding="utf-8")
            codes.extend(re.findall(r"\[AS-(\d+)\]", source))
            for call in ast.walk(ast.parse(source)):
                if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                    continue
                if call.func.id in ("require", "StorageError"):
                    for item in ast.walk(call.args[-1]):
                        if isinstance(item, ast.Constant) and type(item.value) is int:
                            codes.append(str(item.value))
        catalog = (root / "docs/fehlernummern.md").read_text(encoding="utf-8")
        self.assertEqual(len(codes), len(set(codes)))
        # A package failure may be checked at several boundaries (restore,
        # update, uninstall). Reuse its stable identifier across those paths.
        package_codes = set()
        for module in ("applications", "docker_host", "packages_host", "nextcloud", "backups", "checkpoints", "data_backup", "ddns", "proxy_config", "network", "n1_leds", "system_admin"):
            source = (root / "src" / (module + ".py")).read_text(encoding="utf-8")
            package_codes.update(re.findall(r"\[AS-(\d+)\]", source))
        self.assertCountEqual(codes + sorted(package_codes), re.findall(r"^\| AS-(\d+)", catalog, re.M))

    def test_terminal_cancel_needs_explicit_confirmation(self):
        self.host.fail = "mount"
        result = self.apply([draft()])
        api = daemon.StorageAPI(self.manager)

        def request(operation, **fields):
            payload = json.dumps(dict(op="storage." + operation, **fields)).encode()
            return api.dispatch(0, 100, payload)

        with (patch("cli.storage_call", side_effect=request), patch("sys.stdout", io.StringIO()),
              patch("sys.stdin.isatty", return_value=True),
              patch("builtins.input", side_effect=["", "ABBRECHEN"])):
            with self.assertRaisesRegex(StorageError, "AS-1505"):
                cli.storage_command(["cancel"])
            self.assertEqual(self.manager.status()["checkpoint"], result["checkpoint"])
            cli.storage_command(["cancel"])
        self.assertFalse(self.manager.busy())
        self.assertEqual(self.host.events.count("format"), 1)

    def test_cli_no_confirmation(self):
        plan = self.base / "input.json"
        plan.write_text(json.dumps([draft()]))
        def call(operation, **fields):
            self.assertEqual(operation, "plan")
            return self.manager.plan("root", fields["pools"])
        with (patch("cli.storage_call", side_effect=call),
              patch("cli.sys.stdout", io.StringIO()) as output,
              patch("cli.sys.stdin.isatty", return_value=True),
              patch("builtins.input", return_value="no")):
            self.assertEqual(cli.storage_command(["plan", str(plan)]), 0)
            self.assertIn("VOLLSTÄNDIGER DATENVERLUST", output.getvalue())
            with self.assertRaises(StorageError):
                cli.storage_command(["apply", str(plan)])
        self.assertFalse(self.host.events)

    def test_web_draft_preview_and_apply(self):
        # Exercise the actual template, CSRF check, role boundary and JSON
        # protocol. Only credential validation and the storage adapter are fake.
        import re
        api = daemon.StorageAPI(self.manager)
        def request(operation, **fields):
            payload = json.dumps(dict(op="storage." + operation, **fields)).encode()
            return api.dispatch(100, 100, payload)
        self.enterContext(patch("web.storage_call", side_effect=request))
        self.enterContext(patch("web.auth.accounts", return_value={
            "admin": {"salt": "a"}, "user": {"salt": "b"}}))
        self.enterContext(patch("web.auth.verify", return_value=True))
        app = web.create_app(8443, lambda: {"disks": []})
        cookie = ""
        def visit(path, form=None, expected=200):
            nonlocal cookie
            env = {}
            setup_testing_defaults(env)
            env.update(PATH_INFO=path, HTTP_HOST="localhost:8443", HTTP_COOKIE=cookie)
            env["wsgi.url_scheme"] = "https"
            if form is not None:
                payload = urlencode(form, doseq=True).encode()
                env.update(REQUEST_METHOD="POST", HTTP_ORIGIN="https://localhost:8443",
                           CONTENT_TYPE="application/x-www-form-urlencoded",
                           CONTENT_LENGTH=str(len(payload)))
                env["wsgi.input"] = io.BytesIO(payload)
            result = []
            def start(status, headers, exc_info=None):
                nonlocal cookie
                result.append(int(status[:3]))
                for key, value in headers:
                    if key.lower() == "set-cookie":
                        cookie = value.split(";")[0]
            text = b"".join(app(env, start)).decode()
            self.assertEqual(result, [expected], env["wsgi.errors"].getvalue())
            return text

        def token(page, field="csrf"):
            return re.search(f'name="{field}" value="([^"]+)"', page)[1]

        for role in ("user", "admin"):
            cookie = ""
            visit("/login", dict(csrf=token(visit("/login")), name=role, password="test"), 303)
            if role == "user":
                visit("/storage", expected=403)
        # Both drives report a generic SCSI model over different buses.
        self.host.disks[0].update(model="SCSI", connection="USB")
        self.host.disks[1].update(model="SCSI", connection="SATA")
        html = visit("/storage")
        self.assertIn("/sim/a · USB", html)
        self.assertIn("/sim/b · SATA", html)
        self.assertNotIn("SCSI", html)
        self.assertIn("SYSTEM · geschützt", html)
        self.assertIn("disabled", html)
        csrf = token(html)
        visit("/storage", {"csrf": "bad"}, 403)
        form = {"csrf": csrf, "count": "1", "name-0": "media", "flags-0": ["DOCKER", "DATA"],
                "devices-0": ["a", "b"], "mode-0": "RAID0", "action": "preview"}
        self.assertIn("Verbund 2", visit("/storage", dict(form, action="add")))
        preview = visit("/storage", form)
        self.assertIn("/sim/a · USB", preview)
        self.assertIn("/sim/b · SATA", preview)
        self.assertIn(storage.WARNING, preview)
        self.assertIn("/srv/docker/media", preview)
        self.assertIn("RAID0", preview)
        self.assertFalse(self.host.events)
        confirmation = dict(csrf=csrf, token=token(preview, "token"), loss="yes",
                            action="apply", password="test")
        # Reproduce the old saved message, then recover through the actual
        # password-protected browser flow without issuing another mkfs.
        with patch.object(self.host, "mount_pool", side_effect=StorageError("Data-Profil muss raid0 sein.")):
            visit("/storage", confirmation, 303)
            self.assertTrue(self.finish()["maintenance"])
        stopped = visit("/storage")
        self.assertIn("AS-1900", stopped)
        self.assertIn("Prüfen und fortsetzen", stopped)
        recovery = dict(csrf=csrf, checkpoint=token(stopped, "checkpoint"), password="test")
        with patch("daemon.auth.verify", return_value=False):
            self.assertIn("Admin-Passwort falsch", visit("/storage", dict(recovery, action="resume")))
        self.assertIn("Abbruch des angezeigten", visit("/storage", dict(recovery, action="cancel")))
        visit("/storage", dict(recovery, action="resume"), 303)
        self.assertFalse(self.finish()["maintenance"])
        ready = visit("/storage")
        self.assertNotIn("Letzter Auftrag", ready)
        self.assertNotIn("Protokoll ·", ready)
        self.assertNotIn(storage.WARNING, ready)
        self.assertIn("Bereit", ready)
        self.assertIn("25 % belegt", ready)
        self.assertEqual(ready.count('aria-label="Speicherbelegung media"'), 1)
        self.assertIn("disabled checked> DATA", ready)
        self.assertIn("disabled checked> DOCKER", ready)
        self.assertIn("disabled > BACKUP", ready)
        self.assertNotIn('<details class="planner" open>', ready)
        overview, technical = ready.split("<summary>Technische Details</summary>")
        for field in ("Seriennummer · a", "Seriennummer · b", "uuid-media", "/srv/data/media"):
            self.assertNotIn(field, overview)
            self.assertIn(field, technical)
        with patch.object(self.host, "pool_usage", return_value={}):
            self.assertIn("Belegung nicht verfügbar", visit("/storage"))
        visit("/storage", confirmation)
        self.assertEqual(self.host.events.count("format"), 1)

        # A destructive confirmation must identify only the newly selected
        # device, without placing the existing pool next to the warning.
        backup = {"csrf": csrf, "count": "1", "name-0": "backup1", "flags-0": ["BACKUP"],
                  "devices-0": ["usb"], "action": "preview"}
        review = visit("/storage", backup)
        self.assertIn(storage.WARNING, review)
        self.assertIn("backup1", review)
        self.assertNotIn('class="pool"', review)
        self.assertNotIn("uuid-media", review)

        # A second failed job can be abandoned, leaving the first pool
        # registered and exposing the planner again after the redirect.
        self.host.fail = "mount"
        self.apply([draft(["c"], name="extra")])
        halted = visit("/storage")
        cancel = dict(recovery, action="cancel", cancel_confirm="yes")
        self.assertIn("AS-1029", visit("/storage", cancel))
        cancel["checkpoint"] = token(halted, "checkpoint")
        visit("/storage", cancel, 303)
        restored = visit("/storage")
        self.assertIn("Neue Verbünde planen", restored)
        self.assertNotIn("CANCELLED", restored)
        self.assertEqual([p["name"] for p in self.manager.status()["pools"]], ["media"])
