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
        html = page.render(assets="/assets/test", data=data, csrf="token", message="", confidential="", size=str)
        self.assertIn("Kein Pool", html)
        self.assertNotIn("Installation bestätigen", html)
        data["root"] = "/sim"
        data["used"] = 0
        html = page.render(assets="/assets/test", data=data, csrf="token", message="", confidential="", size=str)
        self.assertLess(html.index("Benutzernamen <strong>setup"), html.index("Installation bestätigen"))
        item["record"].update(state="Erstinstallation ausstehend", installed=True, retained=True,
                              url="https://cloud.example.org")
        html = page.render(assets="/assets/test", data=data, csrf="token", message="", confidential="", size=str)
        self.assertLess(html.index("Benutzernamen <strong>setup"), html.index("Nextcloud-Einrichtung starten"))
        self.assertIn("<details open><summary>Technische Zugangsdaten", html)
        self.assertNotIn('id="private"', html)
        item["record"]["state"] = "Betriebsbereit"
        html = page.render(assets="/assets/test", data=data, csrf="token", message="", confidential="", size=str)
        self.assertNotIn("setup-guide", html)
        self.assertIn("Anwendung öffnen", html)
        item["record"].update(error="AS-2093", step="Nextcloud starten", retained=True)
        item["containers"] = [dict(Service="cloud", State="exited", Health="", Image="test",
                                   exit_code=137, oom=True, finished="2026-12-13T04:05:06Z")]
        html = page.render(assets="/assets/test", data=data, csrf="token", message="", confidential="", size=str)
        self.assertIn("Letzter Schritt · Nextcloud starten", html)
        self.assertIn("Container-Exit-Code 137", html)
        self.assertIn("Arbeitsspeichermangel", html)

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
        self.assertIn("basicauth {", setup)
        self.assertNotIn("issuer acme", setup)
        self.assertIn("request_header -Authorization", setup)
        self.assertNotIn("/exapps/", setup)
        public = site("cloud.example.org", ports)
        self.assertIn('header Strict-Transport-Security "max-age=15552000"', public)
        self.assertNotIn("Strict-Transport-Security", site("cloud.example.org", ports, "hash"))
        self.assertNotIn("Strict-Transport-Security", site("cloud.home.arpa", ports))
        for route in (public, site("cloud.example.org", ports, "hash")):
            self.assertLess(route.index("issuer acme"), route.index("issuer internal"))
            self.assertIn("disable_http_challenge", route)
        self.assertNotIn("basicauth", public)
        self.assertIn("/exapps/", public)
        self.assertNotIn("8782", public)
        with self.assertRaises(StorageError):
            site("host.example.org {\n}", ports)

    def test_https_failures_distinguish_validation_restart_and_fallback(self):
        from nextcloud import Nextcloud
        from packages_host import catalogue
        pkg = Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"), {}, lambda: None)
        for code in ("2040","2088","2089"):
            failure = StorageError("[AS-"+("2040" if code=="2040" else "2088")+"] Test")
            with self.subTest(code=code), patch("nextcloud.ROUTE") as route, \
                    patch("proxy_config.current_names",return_value=[]), patch("proxy_config._emergencies",[]), \
                    patch("proxy_config.sync",side_effect=failure), patch("nextcloud.run") as run:
                if code=="2089":
                    run.side_effect = StorageError("synthetic private output")
                with self.assertRaisesRegex(StorageError, "AS-" + code) as raised:
                    pkg.apply_route()
                self.assertNotIn("private", str(raised.exception))
                route.unlink.assert_called_once_with(missing_ok=True)
                run.assert_called_with("systemctl", "restart", "caddy.service",timeout=45)

    def test_typable_passwords_and_legacy_secrets(self):
        from nextcloud import new_credential, valid_credential
        for name in ("setup", "root", "mysql", "redis"):
            self.assertTrue(valid_credential(name, "ab" * 32))
            value = new_credential(name)
            self.assertEqual(len(value), 24)
            for pattern in ("[A-Z]", "[a-z]", "[2-9]", "[-._]"):
                self.assertRegex(value, pattern)
            self.assertNotRegex(value, "[0Oo1Il]")
            self.assertFalse(valid_credential(name, "a" * 24))
            self.assertFalse(valid_credential(name, "Ab2-" * 5 + "Ab2#"))
        self.assertRegex(new_credential("harp"), "^[0-9a-f]{64}$")
        self.assertFalse(valid_credential("harp", "Ab2-" * 6))

    def test_secrets_survive_retry(self):
        from nextcloud import Nextcloud
        from packages_host import catalogue
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            package = Nextcloud(catalogue()["nextcloud"], {}, Path(tmp), {}, lambda: None)
            for name in ("secrets", "database"):
                (package.state / name).mkdir(parents=True)
            # Simulate a partially initialized package from an older release.
            (package.state / "secrets/setup").write_text("ab" * 32)
            package.credentials()
            original = package.secret("mysql")
            package.credentials()
            self.assertEqual(package.secret("setup"), "ab" * 32)
            self.assertEqual(len(original), 24)
            self.assertIn("password=" + package.secret("root"), package.secret("client.cnf"))
            self.assertIn("requirepass " + package.secret("redis"), package.secret("redis.conf"))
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
                  self.assertRaises(StorageError)):
                popen.return_value.__enter__.return_value = process
                compress.return_value.returncode = 0
                stream([], Path(tmp)/"test", dict(level=15, threads=2))
            popen.assert_called_once()

    def test_archive_byte_count_requires_valid_zstd(self):
        from backups import stream
        from unittest.mock import MagicMock
        for code in (0,1):
            with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
                with patch("backups.subprocess.Popen") as popen, patch("backups.subprocess.run") as execute:
                    process = popen.return_value.__enter__.return_value
                    process.wait.side_effect = [0,code]
                    execute.return_value = MagicMock(returncode=0,stdout=b"2056")
                    metrics = {}
                    args = ([], Path(tmp)/"test", dict(level=15,threads=1), metrics)
                    if code:
                        with self.assertRaises(StorageError):
                            stream(*args)
                        self.assertNotIn("raw_bytes",metrics)
                    else:
                        stream(*args)
                        self.assertEqual(metrics["raw_bytes"],2056)
                    self.assertEqual(metrics["archive_exit"],code)

class Snapshots(unittest.TestCase):
    def test_nested_or_replaced_tree_rejected(self):
        import checkpoints
        with (patch("checkpoints.identifier", return_value="sim"),
              patch("checkpoints.run", return_value="nested"), self.assertRaises(StorageError)):
            checkpoints.verify_tree(Path("sim"))
        with (patch("checkpoints.location", return_value=Path("sim")),
              patch("checkpoints.verify_tree", return_value="other"), self.assertRaises(StorageError)):
            checkpoints.verified(None, dict(uuid="sim"))

class FrontNetwork(unittest.TestCase):
    """Use a private Compose file and simulated Docker responses only."""

    def setUp(self):
        from nextcloud import Nextcloud, compose_config
        from packages_host import catalogue, write
        spec = catalogue()["nextcloud"]
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT / "tests")))
        self.pkg = Nextcloud(spec, {}, root, dict(owner="ours"), lambda: None)
        self.pkg.state.mkdir(parents=True)
        self.path = self.pkg.state / "compose.json"
        self.cfg = compose_config(spec, self.pkg.state, {n:n for n in spec["services"]}, "cloud.home.arpa")
        for resource in [*self.cfg["networks"].values(), *self.cfg["services"].values()]:
            resource["labels"] = {"artimes.owner":"ours"}
        write(self.path, self.cfg)
        self.ipam = dict(Subnet="172.30.221.0/24", Gateway="172.30.221.1", IPRange="172.30.221.128/25")
        self.net = dict(Id="a"*64, Name=spec["network"], Driver="bridge",
                        Labels={"artimes.owner":"ours", "com.docker.compose.project":self.pkg.project,
                                "com.docker.compose.network":"front"},
                        IPAM=dict(Driver="default", Config=[self.ipam]), Containers={})
        self.run = self.enterContext(patch("nextcloud.run", side_effect=self.docker))
        self.inventory = self.enterContext(patch("packages_host.run", return_value=""))
        self.enterContext(patch.object(self.pkg, "check_project"))
        self.compose = self.enterContext(patch.object(self.pkg, "compose"))
        self.publish = self.enterContext(patch.object(self.pkg, "publish"))

    def docker(self, *args, **kwargs):
        if "ls" in args:
            return self.net["Name"] if self.net else ""
        if "inspect" in args:
            return json.dumps(self.net)
        if "config" in args:
            candidate = json.loads(kwargs["stdin"])
            self.assertEqual(candidate["networks"]["front"]["ipam"]["config"][0]["ip_range"],
                             "172.30.221.128/25")
            return ""
        if "rm" in args:
            self.assertEqual(args[-1], self.net["Id"])
            self.net = None
            return ""
        self.fail("Unexpected Docker operation")

    def legacy(self):
        from packages_host import write
        self.cfg["networks"]["front"]["ipam"]["config"] = [dict(subnet="172.30.221.0/24")]
        del self.ipam["IPRange"]
        write(self.path, self.cfg)

    def test_migrate_and_repeat_without_disrupting_database(self):
        original = self.path.read_bytes()
        self.legacy()
        self.pkg.prepare_network()
        self.assertEqual(self.path.read_bytes(), original)
        self.publish.assert_called_once_with("off")
        self.assertEqual([c.args[0] for c in self.compose.call_args_list], ["stop", "rm"])
        for call in self.compose.call_args_list:
            self.assertFalse({"db", "redis", "-v", "--volumes"} & set(call.args))
        self.pkg.prepare_network()
        self.assertEqual(self.compose.call_count, 2)

    def test_resume_after_old_network_removed_before_write(self):
        original = self.path.read_bytes()
        self.legacy()
        self.net = None
        self.pkg.prepare_network()
        self.assertEqual(self.path.read_bytes(), original)
        self.compose.assert_not_called()

    def test_redo_option_migrates_once_without_stopping_services(self):
        from packages_host import write
        command = self.cfg["services"]["db"]["command"]
        self.assertIn("--innodb-log-file-size=256M", command)
        command.remove("--innodb-log-file-size=256M")
        write(self.path, self.cfg)
        self.pkg.prepare_network()
        self.pkg.prepare_network()
        saved = json.loads(self.path.read_bytes())["services"]["db"]["command"]
        self.assertEqual(saved, command + ["--innodb-log-file-size=256M"])
        self.compose.assert_not_called()
        self.publish.assert_not_called()
        command.append("--innodb_log_file_size=512M")
        write(self.path, self.cfg)
        self.pkg.prepare_network()
        self.assertEqual(json.loads(self.path.read_bytes()), self.cfg)

    def test_valid_plan_retains_running_network(self):
        self.pkg.prepare_network()
        self.publish.assert_not_called()
        self.compose.assert_not_called()

    def test_foreign_or_unexpected_network_blocks_before_stop(self):
        for key in ("Gateway", "Subnet", "IPRange"):
            with patch.dict(self.ipam, {key:"unexpected"}), self.assertRaisesRegex(StorageError, "AS-2103"):
                self.pkg.prepare_network()
        self.legacy()
        self.net["Containers"]["unknown"] = {}
        with self.assertRaisesRegex(StorageError, "AS-2103"):
            self.pkg.prepare_network()
        self.net["Labels"]["artimes.owner"] = "another"
        with self.assertRaisesRegex(StorageError, "AS-2103"):
            self.pkg.prepare_network()
        self.publish.assert_not_called()
        self.compose.assert_not_called()

    def test_unmanaged_and_duplicate_containers_block_migration(self):
        self.legacy()
        valid = "id ours artimes-nextcloud cloud"
        self.inventory.return_value = valid
        self.assertEqual(self.pkg.check_inventory(), {"id"})
        for row in ("id   ", "id other artimes-nextcloud cloud", "id ours artimes-nextcloud unknown",
                    "id ours wrong cloud", valid + chr(10) + valid):
            self.inventory.return_value = row
            with self.assertRaisesRegex(StorageError, "AS-2105"):
                self.pkg.prepare_network()
        self.publish.assert_not_called()
        self.compose.assert_not_called()

    def test_invalid_candidate_leaves_old_network_available(self):
        self.legacy()
        before = self.path.read_bytes()
        docker = self.docker
        def fail_config(*args, **kwargs):
            if "config" in args:
                raise StorageError("validation failed")
            return docker(*args, **kwargs)
        self.run.side_effect = fail_config
        with self.assertRaisesRegex(StorageError, "validation failed"):
            self.pkg.prepare_network()
        self.assertEqual(self.path.read_bytes(), before)
        self.publish.assert_not_called()
        self.compose.assert_not_called()

    def test_endpoint_checks(self):
        leases = dict(cloud=2, office=3, harp=128, cron=254)
        rows = [dict(Service=n, ID=n) for n in leases]
        for name, suffix in leases.items():
            self.net["Containers"][name] = dict(IPv4Address=f"172.30.221.{suffix}/24")
        with patch.object(self.pkg, "containers", return_value=rows):
            self.pkg.verify_addresses(set(leases))
            for name in leases:
                with patch.dict(self.net["Containers"][name], IPv4Address="172.30.221.4/24"):
                    with self.assertRaisesRegex(StorageError, "AS-2104"):
                        self.pkg.verify_addresses(set(leases))


class Updates(unittest.TestCase):
    def package(self):
        from applications import DEFAULT
        from packages_host import catalogue
        from nextcloud import Nextcloud
        return Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"),
                         dict(settings=DEFAULT.copy(), installed=True, configured=True, desired=True,
                              state="Betriebsbereit", boot="sim"), lambda: None)

    def test_legacy_and_partial_starts_but_not_explicit_stop(self):
        from datetime import datetime
        from nextcloud import FRONT
        pkg = self.package()
        now = datetime(2026, 1, 1, 3, 1)
        with (patch("nextcloud.boot_id", return_value="sim"), patch.object(Path, "exists", return_value=True),
              patch.object(pkg, "containers") as rows):
            self.assertEqual(pkg.due(now), "start")
            pkg.record["front_range"] = FRONT["ip_range"]
            for missing in pkg.spec["services"]:
                rows.return_value = [dict(Service=n, State="running") for n in pkg.spec["services"] if n != missing]
                self.assertEqual(pkg.due(now), "start")
            pkg.record["desired"] = False
            self.assertIsNone(pkg.due(now))

    def test_legacy_conflict_retries_only_the_known_interrupted_start(self):
        from datetime import datetime
        pkg = self.package()
        pkg.record.update(interrupted="start", error="[AS-2091] Ein lokaler Port ist belegt.")
        now = datetime(2026, 12, 19, 22, 45)
        self.assertEqual(pkg.due(now), "start")
        self.assertEqual(pkg.record["interrupted"], "start")
        for blocked in (dict(interrupted="update"), dict(interrupted="recover"),
                        dict(error="[AS-2029] Vorgang unterbrochen."), dict(configured=False),
                        dict(front_range="172.30.221.128/25"), dict(pending={"id":"rollback"}),
                        dict(updating=True), dict(operation="stop"), dict(desired=False)):
            with self.subTest(blocked=blocked), patch.dict(pkg.record, blocked):
                self.assertIsNone(pkg.due(now))

    def test_scope_https_only_for_caddy(self):
        import re
        pkg = self.package()
        with patch.object(pkg, "occ", side_effect=["unset", ""]) as occ:
            pkg.scope_https()
            command, key, value = occ.call_args.args
            self.assertEqual((command, key), ("config:system:set", "overwritecondaddr"))
            pattern = value.removeprefix("--value=")
            self.assertRegex("172.30.221.1", pattern)
            for other in ("172.30.221.3", "172.30.221.10", "172x30x221x1", "1172.30.221.1"):
                self.assertIsNone(re.search(pattern, other))
        with patch.object(pkg, "occ", return_value="custom") as occ:
            pkg.scope_https()
            occ.assert_called_once_with("config:system:get", "overwritecondaddr", "--default-value=unset")

    def test_online_redo_resize_and_readback(self):
        pkg = self.package()
        with (patch.object(pkg, "guard") as guard,
              patch.object(pkg, "compose", side_effect=["100663296", "", "268435456"]) as db):
            pkg.tune_redo_log()
            guard.assert_called_once()
            self.assertEqual([call.args[-1] for call in db.call_args_list], [
                "SELECT @@GLOBAL.innodb_log_file_size", "SET GLOBAL innodb_log_file_size = 268435456",
                "SELECT @@GLOBAL.innodb_log_file_size"])
        for size in ("134217728", "268435456", "536870912"):
            with patch.object(pkg, "compose", return_value=size) as db:
                pkg.tune_redo_log()
                self.assertEqual(db.call_count, 1)
        for replies in (["invalid"], ["100663296", "", "100663296"]):
            with (patch.object(pkg, "guard"), patch.object(pkg, "compose", side_effect=replies),
                  self.assertRaisesRegex(StorageError, "AS-2106")):
                pkg.tune_redo_log()

    def test_defaults_preserve_zero_and_custom_settings(self):
        from nextcloud import site
        pkg = self.package()
        pkg.record.update(domain="cloud.example.org", version="35.0.4")
        self.enterContext(patch.object(pkg, "compose", return_value="268435456"))
        expected = site(pkg.record["domain"], pkg.spec["ports"])
        with (patch("nextcloud.ROUTE") as route, patch.object(pkg, "publish_locked") as publish,
              patch.object(pkg, "occ", side_effect=["custom", "0", "AT", "0"]) as occ):
            route.read_text.return_value = expected
            pkg.apply_defaults()
            self.assertEqual(occ.call_count, 4)
            publish.assert_not_called()
        with (patch("nextcloud.ROUTE") as route, patch.object(pkg, "publish_locked") as publish,
              patch.object(pkg, "occ", side_effect=["unset", "", "unset", "", "", "", "-1", ""]) as occ):
            route.read_text.return_value = "old route"
            pkg.apply_defaults()
            publish.assert_called_once_with("ready")
            for key, kind, value in (("maintenance_window_start", "integer", "0"),
                                     ("default_phone_region", "string", "DE"),
                                     ("serverid", "integer", "1")):
                occ.assert_any_call("config:system:set", key, "--type=" + kind, "--value=" + value)

    def test_expensive_repair_once_per_version_in_local_slot(self):
        from datetime import datetime
        from nextcloud import FRONT
        pkg = self.package()
        pkg.record.update(front_range=FRONT["ip_range"], version="35.0.4")
        pkg.record["settings"].update(hour=2, automatic=False)
        slot = datetime(2026, 1, 1, 2, 5)
        with (patch("nextcloud.boot_id", return_value="sim"), patch.object(Path, "exists", return_value=True),
              patch.object(pkg, "health"), patch.object(pkg, "occ") as occ,
              patch.object(pkg, "containers", return_value=[dict(Service=n, State="running")
                                                             for n in pkg.spec["services"]])):
            self.assertEqual(pkg.due(slot), "defaults")
            pkg.record["defaults_version"] = "35.0.4"
            self.assertEqual(pkg.due(slot), "defaults")
            pkg.record["redo_policy_mib"] = 256
            self.assertIsNone(pkg.due(slot.replace(hour=13)))
            self.assertEqual(pkg.due(slot), "repair")
            pkg.perform("repair", "")
            occ.assert_called_once_with("maintenance:repair", "--include-expensive", "--no-interaction", timeout=14400)
            self.assertIsNone(pkg.due(slot.replace(day=2)))
            pkg.record.update(version="35.0.5", defaults_version="35.0.5")
            self.assertEqual(pkg.due(slot), "repair")
            occ.side_effect = StorageError("timeout")
            with self.assertRaises(StorageError):
                pkg.perform("repair", "")
            self.assertTrue(pkg.record["repair_warning"])
            self.assertIsNone(pkg.due(slot.replace(minute=10)))

    def test_calendar_skips_stopped_and_late(self):
        from datetime import datetime
        pkg = self.package()
        from nextcloud import FRONT
        pkg.record["front_range"] = FRONT["ip_range"]
        with (patch("nextcloud.boot_id", return_value="sim"), patch.object(Path, "exists", return_value=True),
              patch.object(pkg, "containers", return_value=[dict(Service=n, State="running") for n in pkg.spec["services"]])):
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
        with self.assertRaisesRegex(StorageError, "AS-2087"):
            pkg.allowed("recover")
        pkg.record["interrupted"] = "update"
        pkg.allowed("recover")
        with self.assertRaises(StorageError):
            pkg.allowed("start")

class FailurePaths(unittest.TestCase):
    def test_pool_full_readonly_and_changed(self):
        from types import SimpleNamespace
        pool = dict(mounts={"DOCKER":"/srv/docker/demo"}, uuid="test")
        with (patch.object(runtime.host, "verify"), patch.object(Path, "is_mount", return_value=True),
              patch.object(Path, "exists", return_value=False), patch.object(Path, "is_symlink", return_value=False),
              patch("docker_host.os.statvfs", create=True) as flags,
              patch("docker_host.os.ST_RDONLY", 1, create=True),
              patch("docker_host.shutil.disk_usage", return_value=SimpleNamespace(free=0))):
            flags.return_value = SimpleNamespace(f_flag=1)
            with self.assertRaisesRegex(StorageError, "AS-2008"):
                runtime.validate(pool)
            flags.return_value = SimpleNamespace(f_flag=0)
            with self.assertRaisesRegex(StorageError, "AS-2009"):
                runtime.validate(pool)
            with patch.object(Path, "exists", return_value=True), patch.object(Path, "read_bytes", return_value=b"{}"):
                with self.assertRaisesRegex(StorageError, "AS-2005"):
                    runtime.validate(pool)

    def test_foreign_compose_resources_stop_remove(self):
        from packages_host import Package, catalogue
        pkg = Package(catalogue()["nextcloud"], {}, Path("/sim"), dict(owner="ours"), None)
        with patch("packages_host.run", side_effect=["other", "{}"]), self.assertRaisesRegex(StorageError, "AS-2080"):
            pkg.check_project()

    def test_interrupted_worker_and_global_lock(self):
        from applications import Controller
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            journal = Path(tmp)/"packages.json"
            journal.write_text(json.dumps(dict(nextcloud=dict(operation="update"))))
            manager = SimpleNamespace(directory=Path(tmp), busy=lambda: True)
            control = Controller(manager)
            self.assertEqual(control.records["nextcloud"]["interrupted"], "update")
            with patch("applications.host.acquire") as lease, self.assertRaisesRegex(StorageError, "AS-2035"):
                control.dispatch(0, dict(action="install", package="nextcloud"), None)
            lease.assert_not_called()

    def test_no_pool_never_contacts_engine(self):
        from applications import Controller
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            manager = SimpleNamespace(directory=Path(tmp), busy=lambda: False, state=dict(pools=[]))
            control = Controller(manager)
            with patch("applications.runtime.activate") as engine:
                self.assertEqual(control.dispatch(0, dict(action="tick",package="nextcloud"), None), {})
                engine.assert_not_called()

    def test_password_never_in_failed_command(self):
        import subprocess
        sample = "test-fixture-not-a-credential"
        failure = subprocess.CompletedProcess(["docker"], 1, sample, sample)
        with patch("docker_host.subprocess.run", return_value=failure), self.assertRaises(StorageError) as error:
            runtime.run("docker", sample, stdin=sample)
        self.assertNotIn(sample, str(error.exception))

    def test_registry_unavailable(self):
        from packages_host import catalogue, resolve_images
        with (patch("packages_host.architecture", return_value="amd64"),
              patch("packages_host.run", side_effect=StorageError("offline")), self.assertRaises(StorageError)):
            resolve_images(catalogue()["nextcloud"])

    def test_compose_failure_reports_service_and_safe_reason(self):
        import subprocess
        from nextcloud import Nextcloud
        from packages_host import catalogue
        pkg = Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"), {}, lambda: None)
        failure = subprocess.CompletedProcess([], 1, "", "container artimes-nextcloud-cloud-1 exited (1) secret")
        with patch("docker_host.subprocess.run", return_value=failure):
            with self.assertRaisesRegex(StorageError, "AS-2093") as error:
                pkg.compose("up", "--wait", "cloud")
            self.assertIn("Nextcloud", str(error.exception))
            self.assertNotIn("secret", str(error.exception))
            failure.stderr = "secret"
            failure.stdout = "SQLSTATE: Access denied for user secret"
            with self.assertRaisesRegex(StorageError, "AS-2094") as error:
                pkg.occ("status", "--output=json")
            self.assertIn("occ status", str(error.exception))
            self.assertNotIn("secret", str(error.exception))

    def test_static_addresses_before_harp_and_partial_start_recovery(self):
        from nextcloud import Nextcloud
        from packages_host import catalogue
        pkg = Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"), {}, lambda: None)
        for method in ("step", "guard", "health", "publish"):
            self.enterContext(patch.object(pkg, method))
        with (patch.object(pkg, "prepare_network") as prepare,
              patch.object(pkg, "verify_addresses") as verify,
              patch.object(pkg, "compose") as compose,
              patch.object(pkg, "occ", return_value=json.dumps(
                  dict(installed=True, needsDbUpgrade=False, maintenance=False)))):
            pkg.reopen()
            prepare.assert_called_once()
            verify.assert_called_once_with({"cloud"})
            calls = [call.args for call in compose.call_args_list]
            self.assertEqual([args[-1] for args in calls], ["redis", "office", "harp", "cron"])
            self.assertEqual(calls[1][-2:], ("cloud", "office"))

    def test_retry_legacy_wizard_preserves_images_and_secrets(self):
        from nextcloud import Nextcloud, compose_config
        from packages_host import catalogue, write
        spec = catalogue()["nextcloud"]
        record = dict(owner="fixture", installed=True, desired=True, interrupted="recover")
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            pkg = Nextcloud(spec, {}, Path(tmp), record, lambda: None)
            pkg.state.mkdir(parents=True)
            images = dict(spec["images"], cron=spec["images"]["cloud"])
            config = compose_config(spec, pkg.state, images, "cloud.example.org")
            for name in ("cloud", "cron"):
                service = config["services"][name]
                self.assertNotIn("NEXTCLOUD_INIT_HTACCESS", service["environment"])
                service["labels"] = {"artimes.owner": "fixture"}
            expected = json.loads(json.dumps(config))
            for name in ("cloud", "cron"):
                config["services"][name]["environment"]["NEXTCLOUD_INIT_HTACCESS"] = "true"
            path = pkg.state / "compose.json"
            write(path, config)
            with (patch.object(pkg, "ensure_images"), patch.object(pkg, "up"),
                  patch.object(pkg, "installed", return_value=False), patch("nextcloud.boot_id"),
                  patch.object(pkg, "publish") as publish):
                pkg.perform("recover", "")
                publish.assert_called_once_with("setup")
            self.assertEqual(json.loads(path.read_bytes()), expected)
            with patch("nextcloud.write") as save:
                pkg.migrate_setup()
                save.assert_not_called()

    def test_setup_error_requires_both_signatures_from_current_boot(self):
        from nextcloud import Nextcloud
        from packages_host import catalogue
        pkg = Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"), {}, lambda: None)
        expected = 'There are no commands defined in the "maintenance:update" namespace.'
        with patch.object(pkg, "compose", return_value=expected) as logs:
            self.assertEqual(pkg.setup_diagnostic("start"), "")
            logs.return_value = "Nextcloud is not installed\nprivate-data\n" + expected
            message = pkg.setup_diagnostic("start")
            self.assertIn("AS-2102", message)
            self.assertNotIn("private-data", message)
            logs.assert_called_with("logs", "--no-color", "--since", "start", "--tail", "40", "cloud",
                                    include_stderr=True)

    def test_setup_only_after_database_and_redis(self):
        from nextcloud import Nextcloud
        from packages_host import catalogue
        pkg = Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"), {}, lambda: None)
        for method in ("prepare", "check_project", "credentials", "deploy", "step", "migrate_setup"):
            self.enterContext(patch.object(pkg, method))
        with (patch("nextcloud.resolve_images", return_value={}), patch.object(Path, "exists", return_value=False),
              patch.object(pkg, "up", side_effect=StorageError("db unavailable")),
              patch.object(pkg, "publish") as publish, self.assertRaises(StorageError)):
            pkg.install("cloud.home.arpa")
        publish.assert_not_called()

    def test_no_unapproved_restore(self):
        from nextcloud import Nextcloud
        from packages_host import catalogue
        pkg = Nextcloud(catalogue()["nextcloud"], {}, Path("/sim"), dict(interrupted="update"), None)
        with self.assertRaisesRegex(StorageError, "AS-2072"):
            pkg.perform("recover", "")

    def test_purge_rejects_replaced_instance(self):
        from applications import Controller
        from types import SimpleNamespace
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            pool = {"flags":["DOCKER"]}
            manager = SimpleNamespace(directory=Path(tmp), busy=lambda: False, state=dict(pools=[pool]))
            controller = Controller(manager)
            controller.records["nextcloud"] = dict(owner="new", state="Gestoppt")
            request = dict(action="purge", package="nextcloud", confirm="LÖSCHEN nextcloud", instance="old")
            with patch("applications.host.acquire", return_value=ExitStack()), self.assertRaisesRegex(StorageError, "AS-2086"):
                controller.dispatch(50, request, lambda password: None)
            self.assertFalse(controller.running)
