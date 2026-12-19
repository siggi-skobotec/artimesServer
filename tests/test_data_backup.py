# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Synthetic DATA mounts and a fake Docker client. Never touch real devices."""
from contextlib import ExitStack
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import data_backup as backup
from applications import Controller
from storage import StorageError

REF = "docker.io/restic/restic@sha256:" + "a" * 64


def pool(name, flags):
    return dict(name=name, uuid=name, devices=[name], flags=flags,
                mounts={role: "/srv/"+role.lower()+"/"+name for role in flags})


class Backup(unittest.TestCase):
    def setUp(self):
        self.pools = [pool("main", ["DATA", "DOCKER"]), pool("more", ["DATA"]),
                      pool("archive", ["BACKUP"])]
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT / "tests")))
        self.record = dict(target="archive", name="archive", image=REF, installed=True,
                           repository="example", schedule=backup.DEFAULT, path=str(self.root / backup.REPO))
        self.manager = SimpleNamespace(directory=self.root, state=dict(pools=self.pools), busy=lambda:False)

    def test_schedule(self):
        self.record["schedule"] = backup.settings(dict(interval="6", start="02:15"))
        self.record["last_slot"] = "2026-12-12T20:15"
        self.assertFalse(backup.due(self.record, datetime(2026,12,13,2,14)))
        self.assertTrue(backup.due(self.record, datetime(2026,12,13,2,16)))
        self.record["interrupted"] = "backup_now"
        self.assertFalse(backup.due(self.record, datetime(2026,12,13,2,16)))
        self.record.pop("interrupted")
        self.record["schedule"]["interval"] = 0
        self.assertFalse(backup.due(self.record, datetime(2026,12,13,2,16)))
        for start in ("24:01", "12:60", "00:00;echo"):
            with self.assertRaises(StorageError):
                backup.settings(dict(interval=1, start=start))

    def test_select_all_sources_and_protect_foreign_mounts(self):
        sources, target = backup.select(self.pools, "archive")
        self.assertEqual([s["name"] for s in sources], ["main", "more"])
        with self.assertRaises(StorageError):
            backup.select(self.pools, "main")
        with self.assertRaises(StorageError):
            backup.select(self.pools, "/tmp")
        target["devices"] = ["main"]
        with self.assertRaisesRegex(StorageError, "2204"):
            backup.select(self.pools, "archive")
        with patch.object(backup.host, "mounted", return_value=False), self.assertRaisesRegex(StorageError, "2205"):
            backup.mount(target, "BACKUP")

    def test_read_only_offline_backup(self):
        result = subprocess.CompletedProcess([], 0, "ok", "")
        with patch("data_backup.subprocess.run", return_value=result) as process:
            backup.container(REF, Path("/key"), Path("/backup"), [Path("/srv/data/main")], "backup",
                             exports={"/databases/nextcloud.sql.zst": Path("/export.sql.zst")})
            args = process.call_args.args[0]
            self.assertIn("--network=none", args)
            self.assertIn("type=bind,src=/srv/data/main,dst=/data/main,readonly,bind-recursive=disabled",
                          [str(a).replace(chr(92), "/") for a in args])
            self.assertNotIn("docker.sock,", str(args))
            self.assertIn("type=bind,src=/export.sql.zst,dst=/databases/nextcloud.sql.zst,readonly",
                          [str(a).replace(chr(92), "/") for a in args])
            self.assertIn("/databases/nextcloud.sql.zst", args)
            result.returncode = 3
            result.stderr = "private filename"
            with self.assertRaisesRegex(StorageError, "2209") as error:
                backup.container(REF, Path("/key"), Path("/backup"), [], "backup")
            self.assertNotIn("private", str(error.exception))

    def test_template_and_auth(self):
        from bottle import SimpleTemplate
        page = SimpleTemplate(name="docker.tpl", lookup=[str(ROOT / "src")])
        data = dict(root="/sim", packages=[], installed=True, active=True, running=False,
                    error="", used=0, ram=0, version="", compose="", backup=backup.view(self.pools, {}))
        def render():
            return page.render(assets="/assets/test", data=data, csrf="test", message="", confidential="", size=str)
        self.assertIn("main, more", render())
        self.assertIn("backup_init", render())
        data["backup"] = backup.view(self.pools, self.record)
        self.record.update(databases=[dict(name="nextcloud", size=123, time="today")],
                           versions=[dict(time="today", id="a", sql=True), dict(time="yesterday", id="b")])
        self.assertIn("DATA + SQL-Dump", render())
        self.assertIn("Nur DATA", render())
        self.assertIn("Letzter gesicherter SQL-Dump · nextcloud", render())
        self.assertIn("backup_now", render())
        self.assertNotIn('name="passphrase"', render())
        ctrl = Controller(self.manager)
        for action in backup.ACTIONS:
            def deny(value):
                raise StorageError("denied")
            with self.assertRaisesRegex(StorageError, "denied"):
                ctrl.dispatch(50, dict(action=action, package="restic"), deny)
        with patch("applications.host.acquire", return_value=ExitStack()):
            with self.assertRaisesRegex(StorageError, "2216"):
                ctrl.dispatch(0, dict(action="backup_init", package="restic", target="archive",
                                      passphrase="a"*20, repeat="b"*20), None)

    def test_timer_and_concurrent_operations(self):
        ctrl = Controller(self.manager)
        ctrl.records["restic"] = self.record
        with (patch("applications.host.acquire", return_value=ExitStack()),
              patch("applications.datetime") as clock, patch("applications.Thread") as thread):
            clock.now.return_value = datetime(2026,12,13,2,15)
            ctrl.dispatch(0, dict(action="tick",package="nextcloud"), None)
            self.assertEqual(thread.call_args.kwargs["target"], ctrl.execute_backup)
            with self.assertRaisesRegex(StorageError, "2035"):
                ctrl.dispatch(0, dict(action="backup_now",package="restic"), None)

    def test_setup_reserves_only_new_repository_and_keeps_secret_out_of_status(self):
        state = {}
        secret = "laboratory-passphrase"
        def reserve(root, target):
            self.assertEqual(target["uuid"], "archive")
            (root / backup.REPO).mkdir()
        def init(ref, key, repo, sources, command, *args):
            self.assertEqual(command, "init")
            self.assertEqual(key.read_text(), secret)
            (repo / "config").write_bytes(b"fixture")
        with (patch.object(backup.host, "verify"), patch("data_backup.mount", return_value=self.root),
              patch("data_backup.image", return_value=REF), patch("data_backup.create_directory", side_effect=reserve),
              patch("data_backup.container", side_effect=init) as client):
            def setup():
                options = dict(target="archive", passphrase=secret, schedule=backup.DEFAULT)
                backup.execute(state, self.pools, self.root, "backup_init", options, lambda:None)
            # Stop after committing setup. Windows has no POSIX root modes.
            with patch("data_backup.run", side_effect=StorageError("stop")), self.assertRaises(StorageError):
                setup()
            self.assertTrue(state["installed"])
            self.assertNotIn(secret, json.dumps(state))
            state.clear()
            with self.assertRaisesRegex(StorageError, "2212"):
                setup()
            client.assert_called_once()

    def test_controller_includes_installed_database_even_when_local_timer_off(self):
        ctrl = Controller(self.manager)
        ctrl.records["nextcloud"] = dict(installed=True, settings=dict(scheduled=False))
        with (patch("applications.runtime.activate", return_value=self.root),
              patch("data_backup.execute") as execute):
            for action in ("backup_init", "backup_now", "backup_check"):
                ctrl.execute_backup(ExitStack(), self.pools[0], self.record, action, {})
                databases = execute.call_args.kwargs["databases"]
                expected = [] if action == "backup_check" else ["nextcloud"]
                self.assertEqual([pkg.spec["database"] for pkg in databases], expected)

    def test_database_export_validates_fresh_pair(self):
        pkg = Mock(base=self.root, record=dict(installed=True, step="old"))
        pkg.spec = dict(database="nextcloud", id="nextcloud")
        pkg.containers.return_value = [dict(Service="db", State="running", Health="healthy")]
        folder = self.root / "backup/database"
        folder.mkdir(parents=True)
        path = folder / "nextcloud_20261213_021500_abcdef123456.sql.zst"
        path.write_bytes(b"fixture")
        row = dict(name=path.name, database="nextcloud", status="OK", time="today",
                   size=7, sha256=sha256(b"fixture").hexdigest())
        pkg.backup.return_value = row
        meta = folder / (path.name+".json")
        meta.write_text(json.dumps(row))
        files, info = backup.database_export(pkg)
        self.assertEqual(set(files.values()), {path, meta})
        self.assertEqual(info["name"], "nextcloud")
        pkg.backup.assert_called_once()
        path.write_bytes(b"changed")
        with self.assertRaisesRegex(StorageError, "2224"):
            backup.database_export(pkg)
        meta.unlink()
        with self.assertRaisesRegex(StorageError, "2223"):
            backup.database_export(pkg)
        pkg.containers.return_value = []
        with self.assertRaisesRegex(StorageError, "2221"):
            backup.database_export(pkg)
        pkg.record["pending"] = {"id":"pending"}
        with self.assertRaisesRegex(StorageError, "2220"):
            backup.database_export(pkg)

    def test_full_flow_and_failed_runs_do_not_prune(self):
        for failure in ("mount", "identity", "dump", "backup", "check", "missing_sql", None):
            with self.subTest(failure=failure), ExitStack() as stack:
                commands = []
                files = {"/databases/nextcloud.sql.zst": Path("/sql"),
                         "/databases/nextcloud.sql.zst.json": Path("/meta")}
                def fake(ref, key, repo, sources, command, *args, exports=None):
                    commands.append(command)
                    if failure == command:
                        raise StorageError("simulated failure")
                    if command == "backup":
                        self.assertEqual(exports, files)
                        self.assertEqual([p.name for p in sources], ["main","more"])
                        return json.dumps(dict(message_type="summary", snapshot_id="a"*64,
                                               total_files_processed=3, total_bytes_processed=99))
                    if command == "snapshots":
                        if args[-1] == "a"*64:
                            return json.dumps([dict(id="a"*64, paths=[] if failure=="missing_sql" else list(files))])
                        return json.dumps([dict(id="b"*64, original="a"*64, time="2026-12-13", paths=list(files))])
                    if command == "forget":
                        self.assertIn("--prune", args)
                        self.assertIn("--keep-monthly", args)
                    return ""
                stack.enter_context(patch("data_backup.container", side_effect=fake))
                export = stack.enter_context(patch("data_backup.database_export", return_value=(files, {"name":"nextcloud"})))
                if failure == "dump":
                    export.side_effect = StorageError("dump failed")
                stack.enter_context(patch("data_backup.run"))
                stack.enter_context(patch.object(backup.host, "verify"))
                stack.enter_context(patch("data_backup.mount", side_effect=lambda p, role:
                    self.root if role=="BACKUP" else self.root/p["name"]))
                stack.enter_context(patch("data_backup.fingerprint", return_value="other" if failure=="identity" else "example"))
                stack.enter_context(patch.object(Path, "stat", return_value=SimpleNamespace(st_mode=0o100600,st_nlink=1,st_uid=0)))
                stack.enter_context(patch.object(Path, "is_symlink", return_value=False))
                if failure=="mount":
                    backup.host.verify.side_effect = StorageError("missing")
                def execute():
                    backup.execute(self.record, self.pools, self.root, "backup_now", {}, lambda:None,
                                   databases=[SimpleNamespace(spec={"name":"Nextcloud"})])
                if failure:
                    with self.assertRaises(StorageError):
                        execute()
                    self.assertNotIn("forget", commands)
                    self.assertNotIn("tag", commands)
                else:
                    execute()
                    self.assertLess(commands.index("check"), commands.index("forget"))
                    self.assertEqual(self.record["files"],3)
                    self.assertTrue(self.record["versions"][0]["sql"])
