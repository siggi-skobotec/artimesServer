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

class Catalogue(unittest.TestCase):
    def test_digest_platform_and_shared_cron(self):
        import packages_host as packages
        spec = packages.catalogue()["nextcloud"]
        def engine(*args, **kw):
            if "pull" in args:
                return ""
            repo = args[-1].rsplit(":", 1)[0]
            return json.dumps([dict(Architecture="amd64", Os="linux",
                                    RepoDigests=[repo + "@sha256:" + "a"*64])])
        with patch.object(packages, "architecture", return_value="amd64"), patch.object(packages, "run", side_effect=engine):
            images = packages.resolve_images(spec)
            self.assertEqual(images["cron"], images["cloud"])
            self.assertEqual(set(images), set(spec["services"]))
            self.assertTrue(all("@sha256:" in ref for ref in images.values()))
        with patch.object(packages, "architecture", return_value="arm64"), patch.object(packages, "run", side_effect=engine):
            with self.assertRaises(StorageError):
                packages.resolve_images(spec)

class Access(unittest.TestCase):
    def test_schedule_and_auth(self):
        import applications as apps
        self.assertEqual(apps.settings(apps.DEFAULT), apps.DEFAULT)
        with self.assertRaises(StorageError):
            apps.settings(dict(apps.DEFAULT, hour=24))
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            controller = apps.Controller(SimpleNamespace(directory=Path(tmp)))
            def deny(password):
                raise StorageError("denied")
            for action in ("report", "reveal", "purge", "tick", "install", "bogus"):
                with self.assertRaises(StorageError):
                    controller.dispatch(50, dict(action=action, package="nextcloud"), deny)

    def test_template(self):
        from bottle import SimpleTemplate
        from packages_host import catalogue
        from applications import DEFAULT
        item = dict(spec=catalogue()["nextcloud"], record={}, config=DEFAULT)
        data = dict(active=False, installed=True, packages=[item], ram=0, error="Kein Pool",
                    version="", compose="", running=False)
        page = SimpleTemplate(name="docker.tpl", lookup=[str(ROOT / "src")])
        html = page.render(data=data, csrf="token", message="", confidential="", size=str)
        self.assertIn("Kein Pool", html)
        self.assertNotIn("Installation bestätigen", html)
        data["root"] = "/sim"
        data["used"] = 0
        self.assertIn("Installation bestätigen", page.render(data=data, csrf="token", message="", confidential="", size=str))

class Compose(unittest.TestCase):
    def test_isolation_and_wizard(self):
        from nextcloud import compose_config
        from packages_host import catalogue
        spec = catalogue()["nextcloud"]
        images = {k:k for k in spec["services"]}
        services = compose_config(spec, Path("/sim"), images, "cloud.home.arpa")["services"]
        for name, service in services.items():
            for port in service.get("ports", []):
                self.assertTrue(port.startswith("127.0.0.1:"))
            if name in ("redis", "db", "cron"):
                self.assertNotIn("ports", service)
            self.assertEqual(service["restart"], "no")
            self.assertEqual("docker.sock" in str(service), name == "harp")
            self.assertNotIn("NEXTCLOUD_ADMIN_", str(service))
        self.assertIn("MYSQL_DATABASE_FILE", services["cloud"]["environment"])

    def test_setup_route_and_public_routes(self):
        from nextcloud import site
        from packages_host import catalogue
        ports = catalogue()["nextcloud"]["ports"]
        setup = site("cloud.home.arpa", ports, "hash")
        self.assertIn("tls internal", setup)
        self.assertIn("basic_auth", setup)
        self.assertNotIn("/exapps/", setup)
        public = site("cloud.example.org", ports)
        self.assertIn("/exapps/", public)
        self.assertNotIn("8782", public)
        with self.assertRaises(StorageError):
            site("host.example.org {\n}", ports)

    def test_secrets_survive_retry(self):
        from nextcloud import Nextcloud
        from packages_host import catalogue
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            package = Nextcloud(catalogue()["nextcloud"], {}, Path(tmp), {}, lambda: None)
            for name in ("secrets", "database"):
                (package.state / name).mkdir(parents=True)
            package.credentials()
            original = package.secret("mysql")
            package.credentials()
            self.assertEqual(original, package.secret("mysql"))
            self.assertNotEqual(original, package.secret("root"))
            self.assertNotIn(original, str(package.record))
            (package.state / "deployment.json").write_text("{}")
            path = package.state / "secrets/mysql"
            path.chmod(0o600)
            path.unlink()
            with self.assertRaises(StorageError):
                package.credentials()

class Dumps(unittest.TestCase):
    def test_calendar_retention(self):
        from backups import keep_names
        from datetime import datetime, timedelta
        rows = [dict(name=i, time=(datetime(2026,12,12)-timedelta(hours=4*i)).isoformat(),
                     status="OK") for i in range(1600)]
        keep = keep_names(rows)
        self.assertTrue(set(range(6)) <= keep)
        self.assertLessEqual(len(keep), 23)
        self.assertEqual(keep_names([rows[1],dict(rows[0],status="ERROR")]), {1})

    def test_truncated_sql_is_rejected(self):
        from backups import stream
        from unittest.mock import MagicMock
        process = MagicMock()
        process.wait.return_value = 1
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            with (patch("backups.subprocess.Popen") as popen, patch("backups.subprocess.run") as compress,
                  patch("backups.run") as verify, self.assertRaises(StorageError)):
                popen.return_value.__enter__.return_value = process
                compress.return_value.returncode = 0
                stream([], Path(tmp)/"test", dict(level=15, threads=2))
            verify.assert_not_called()

class Snapshots(unittest.TestCase):
    def test_nested_or_replaced_tree_rejected(self):
        import checkpoints
        with (patch("checkpoints.identifier", return_value="sim"),
              patch("checkpoints.run", return_value="nested"), self.assertRaises(StorageError)):
            checkpoints.verify_tree(Path("sim"))
        with (patch("checkpoints.location", return_value=Path("sim")),
              patch("checkpoints.verify_tree", return_value="other"), self.assertRaises(StorageError)):
            checkpoints.verified(None, dict(uuid="sim"))

class Updates(unittest.TestCase):
    def package(self):
        from applications import DEFAULT
        from packages_host import catalogue
        from nextcloud import Nextcloud
        return Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"),
                         dict(settings=DEFAULT.copy(), installed=True, configured=True, desired=True,
                              state="Betriebsbereit", boot="sim"), lambda: None)

    def test_calendar_skips_stopped_and_late(self):
        from datetime import datetime
        pkg = self.package()
        with (patch("nextcloud.boot_id", return_value="sim"), patch.object(Path, "exists", return_value=True),
              patch.object(pkg, "containers", return_value=[dict(State="running")])):
            self.assertEqual(pkg.due(datetime(2026,1,1,3)), "update")
            self.assertIsNone(pkg.due(datetime(2026,1,1,3,1)))
            self.assertEqual(pkg.due(datetime(2026,1,1,4)), "dump")
            pkg.record["desired"] = False
            self.assertIsNone(pkg.due(datetime(2026,1,2,3)))

    def test_reject_major_skip(self):
        from nextcloud import verify_versions
        def image(*args):
            version = "34.0.1" if args[-1] == "old" else "36.0.1"
            return json.dumps([dict(Config=dict(Env=["NEXTCLOUD_VERSION="+version]))])
        with patch("nextcloud.run", side_effect=image), self.assertRaises(StorageError):
            verify_versions(dict(cloud="old"), dict(cloud="new"))

    def test_changed_digest_rolls_back_before_reopening(self):
        pkg = self.package()
        for name in ("step", "guard", "publish", "compose", "occ", "deploy", "reopen"):
            self.enterContext(patch.object(pkg, name, return_value=""))
        self.enterContext(patch.object(pkg, "external", return_value=[]))
        self.enterContext(patch.object(pkg, "deployment", return_value={"images": {"cloud":"old"}}))
        self.enterContext(patch("nextcloud.verify_versions"))
        with patch("nextcloud.resolve_images", return_value={"cloud":"old"}):
            pkg.update(False)
            pkg.publish.assert_not_called()
        def checkpoint(package):
            package.record["pending"] = {"id":"point"}
            return package.record["pending"]
        with (patch("nextcloud.resolve_images", return_value={"cloud":"new"}),
              patch.object(pkg, "backup", return_value={"name":"dump"}),
              patch("checkpoints.create", side_effect=checkpoint),
              patch.object(pkg, "up", side_effect=StorageError("migration")),
              patch("checkpoints.rollback") as restore):
            pkg.update(False)
            restore.assert_called_once_with(pkg)
            self.assertFalse(pkg.record["settings"]["automatic"])
            pkg.reopen.assert_not_called()

    def test_interrupted_update_blocks_restart(self):
        pkg = self.package()
        pkg.record["interrupted"] = "update"
        with self.assertRaises(StorageError):
            pkg.allowed("start")
