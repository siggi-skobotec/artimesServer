# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Synthetic fixtures only. No listener, device, account or system changes."""
import copy
import io
import json
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path
import re
import secrets
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import auth
import cli
import daemon
import https_config
import inventory as inv
import web


def fixture():
    """Build fresh synthetic devices because classification annotates them in place."""
    lv = dict(type="lvm", name="vg-root", kname="dm-0", size=800, fstype="ext4",
              mountpoints=["/"], fssize=700, fsused=200, fsavail=450)
    part = dict(name="vda1", kname="vda1", type="part", size=850,
                fstype="LVM2_member", children=[lv])
    disk = dict(name="vda", kname="vda", type="disk", path="/dev/vda", size=1000,
                serial="ONLY-ADMIN", model="<script>bad()</script>", children=[part])
    nodes = [disk, dict(type="loop", kname="loop0")]
    for name in ("vdb", "vdc"):
        nodes.append(dict(type="disk", name=name, kname=name, path="/dev/"+name, size=1200,
                          fstype="btrfs", uuid="shared", fssize=2100, fsused=200,
                          fsavail=1900, mountpoints=["/data"]))
    disks, volumes = inv.classify(nodes, set(), lambda name: inv.health({}, 64 if name == "vdb" else -1))
    return dict(host="testbox", disks=disks, volumes=volumes, issues=[], os="fixture",
                kernel="test", arch="test", manufacturer=None, board=None, product=None,
                cpu=None, ram=None, timestamp="test", root={"size": 700, "used": 200, "free": 450},
                version="test", revision="fixture")


class Inventory(unittest.TestCase):
    """Check physical disks, shared volumes and unknown measurements independently."""

    def test_snapshot_without_linux_measurements(self):
        from types import SimpleNamespace
        root = SimpleNamespace(f_blocks=10, f_bavail=4, f_bfree=5, f_frsize=1024)
        with (patch("inventory.probe", return_value=({}, -1)),
              patch("inventory.read", return_value=""),
              patch.object(inv.platform, "freedesktop_os_release", side_effect=OSError, create=True),
              patch.object(inv.os, "statvfs", return_value=root, create=True)):
            report = inv.snapshot()
        self.assertIsNone(report["ram"])
        self.assertIsNone(report["cpu"])
        self.assertEqual(report["disks"], [])
        self.assertGreaterEqual(len(report["issues"]), 2)
        self.assertEqual(report["root"], {"size":10240, "free":4096, "used":5120})

    def test_connections(self):
        # An enclosure can translate USB into SCSI, whereas a native SCSI
        # controller must retain its own label.
        self.assertIn("SUBSYSTEMS", inv.COLUMNS.split(","))
        disk = dict(kname="sdb", tran="scsi", subsystems="block:scsi:usb:pci")
        self.assertEqual(inv.connection_label(disk), "USB")
        generic = dict(disk, subsystems="block:scsi:pci", model="SCSI")
        self.assertEqual(inv.connection_label(generic, "/sys/devices/pci/host0/"), "SCSI")

        # A USB enclosure wins over its internal SATA link even if lsblk
        # omits USB from the subsystem chain. Never inspect real devices.
        usb = "/sys/devices/pci/usb2/2-1/host1/block/sdb"
        self.assertEqual(inv.connection_label(dict(generic, tran="sata"), usb), "USB")
        with patch("inventory.Path.resolve", return_value=usb):
            self.assertEqual(inv.connection_label(generic), "USB")
        ata = "/sys/devices/pci/ata4/host3/block/sdb"
        with patch("inventory.read", return_value="6.0 Gbps") as speed:
            self.assertEqual(inv.connection_label(generic, ata), "SATA")
            speed.assert_called_once_with("/sys/class/ata_link/link4/sata_spd")
        with patch("inventory.read", return_value="<unknown>"):
            self.assertEqual(inv.connection_label(generic, ata), "SCSI")
        self.assertEqual(inv.connection_label(dict(generic, tran="sata"), ata), "SATA")
        self.assertEqual(inv.disk_caption(dict(generic, connection="USB")), "USB")
        self.assertEqual(generic["model"], "SCSI")
        with patch("inventory.read", side_effect=["MMC", "0", "SD", ""]):
            self.assertEqual(inv.connection_label(dict(kname="mmcblk0")), "eMMC")
            self.assertEqual(inv.connection_label(dict(kname="mmcblk1")), "SD")
            self.assertEqual(inv.connection_label(dict(kname="mmcblk2")), "MMC")

    def test_usage_boundaries(self):
        empty = dict(fssize=100, fsused=0, fsavail=100)
        self.assertEqual(web.filesystem_usage(empty)["widths"]["free"], 100)
        full = dict(empty, fsused=100, fsavail=0)
        self.assertEqual(web.filesystem_usage(full)["widths"]["used"], 100)
        for invalid in (dict(empty, fssize=0), dict(empty, fsavail=None),
                        dict(empty, fsused=1), dict(empty, fstype="btrfs")):
            self.assertIsNone(web.filesystem_usage(invalid))

    def test_graph(self):
        data = fixture()
        self.assertEqual(len(data["disks"]), 3)
        self.assertTrue(data["disks"][0]["system"])
        self.assertFalse(data["disks"][1]["system"])
        self.assertEqual(data["volumes"][1]["members"], ["vdb", "vdc"])
        self.assertEqual(data["volumes"][1]["state"], "WARNING")
        self.assertEqual(data["volumes"][1]["size"], 2100)

    def test_health(self):
        for info, code, expected in [
            ({}, -1, "UNKNOWN"), ({}, 0, "UNKNOWN"),
            ({"smart_status": {"passed": True}}, 0, "HEALTHY"),
            ({"smart_status": {"passed": True}}, 2, "UNKNOWN"),
            ({"smart_status": {"passed": False}}, 8, "FAILED"),
            ({"smart_support": {"available": False}}, 2, "SMART_UNAVAILABLE"),
            ({"smart_support": {"available": False}}, 8, "FAILED"),
            ({"smart_support": {"available": False}}, 64, "WARNING"),
            ({"smartctl": {"messages": [{"string": "Unknown USB bridge"}]}}, 2, "SMART_UNAVAILABLE"),
            ({"smartctl": {"messages": [{"string": "Permission denied"}]}}, 2, "UNKNOWN"),
            ({"nvme_smart_health_information_log": {"critical_warning": 1}}, 0, "CRITICAL"),
            ({"nvme_smart_health_information_log": {"media_errors": 4}}, 0, "WARNING"),
            ({"ata_smart_attributes":{"table":[{"id":197,"name":"pending","raw":{"value":1}}]}},0,"WARNING")
        ]:
            with self.subTest(state=expected):
                self.assertEqual(inv.health(info, code)["state"], expected)
        self.assertEqual(inv.health({}, -1, "0x0b 0x02")["state"], "CRITICAL")

    def test_display_identity(self):
        # A USB filesystem is a fallback when a device lacks a serial number.
        disk = dict(type="disk", name="sda", size=4096, children=[
            dict(type="part", uuid="usb-filesystem")])
        key = inv.display_key(disk)
        self.assertTrue(key)
        self.assertEqual(key, inv.display_key(dict(disk, name="sdc")))
        self.assertFalse(inv.display_key(dict(disk, children=[])))
        copies = web.display_disks({"disks": [disk, dict(disk, name="sdb")]})
        self.assertTrue(all(not d["display_key"] for d in copies))

    def test_missing(self):
        with patch("inventory.subprocess.run", side_effect=FileNotFoundError):
            self.assertEqual(inv.probe("unavailable"), ({}, -1))
        self.assertEqual(inv.classify([], set()), ([], []))
        self.assertEqual(web.size(None), "Unbekannt")

    def test_md_and_swap(self):
        nodes = [dict(name=name, kname=name, type="disk", path="/dev/"+name,
                      children=[dict(name="md0", kname="md0", type="raid1",
                                     path="/dev/md0", size=512)]) for name in ("sda","sdb")]
        disks, vols = inv.classify(nodes, {"/dev/md0"}, lambda _: inv.health({}, -1))
        self.assertTrue(all(d["system"] for d in disks))
        self.assertEqual(len(vols), 1)


class Local(unittest.TestCase):
    """Exercise the local protocol and account commands without running a service."""

    @unittest.skipUnless(sys.platform == "linux", "SO_PEERCRED requires Linux")
    def test_linux_peer_and_message(self):
        client, server = socket.socketpair()
        with client, server:
            self.assertEqual(daemon.peer_uid(server), os.getuid())
            self.roundtrip(client, server, os.getuid())

    def roundtrip(self, client, server, uid):
        from types import SimpleNamespace
        context = SimpleNamespace(web_uid=uid, cache=daemon.Cache())
        with patch("daemon.snapshot", side_effect=fixture):
            worker = threading.Thread(target=daemon.Handler, args=(server, None, context), daemon=True)
            worker.start()
            client.settimeout(4)
            client.sendall(daemon.REQUEST)
            with client.makefile("rb") as stream:
                data = json.loads(stream.readline(daemon.LIMIT))
            worker.join(timeout=4)
            self.assertFalse(worker.is_alive())
            self.assertEqual(data["status"]["host"], "testbox")

    def test_handler_framing(self):
        # Exercise the actual StreamRequestHandler against in-memory streams.
        from types import SimpleNamespace
        stream = io.BytesIO()
        handler = object.__new__(daemon.Handler)
        handler.request = None
        handler.server = SimpleNamespace(web_uid=100, cache=daemon.Cache())
        handler.wfile = stream
        for request in (daemon.REQUEST, b"x"*256, b'{"op":"restart"}\n'):
            stream.seek(0)
            stream.truncate()
            handler.rfile = io.BytesIO(request)
            with patch("daemon.peer_uid", return_value=100), patch("daemon.snapshot", side_effect=fixture):
                handler.handle()
            self.assertEqual(json.loads(stream.getvalue()).get("ok", False), request == daemon.REQUEST)

    def test_cli_json(self):
        output = io.StringIO()
        with (patch.object(cli.os, "geteuid", return_value=0, create=True),
              patch("cli.sys.argv", ["artimesctl","status"]), patch("cli.status", side_effect=fixture),
              patch("cli.sys.stdout", output)):
            self.assertEqual(cli.main(), 0)
        self.assertEqual(json.loads(output.getvalue())["host"], "testbox")

    def test_cli_denies_unprivileged_reset(self):
        with (patch.object(cli.os, "geteuid", return_value=500, create=True),
              patch("cli.sys.argv", ["artimesctl","password","reset","admin"]),
              patch("cli.sys.stderr", io.StringIO()), patch("auth.save") as save,
              self.assertRaises(SystemExit)):
            cli.main()
        save.assert_not_called()

    def test_only_status(self):
        for uid in (0, 100):
            self.assertTrue(daemon.answer(uid, 100, daemon.REQUEST, fixture)["ok"])
        self.assertIn("error", daemon.answer(101, 100, daemon.REQUEST, self.fail))
        for value in (b"", b"x"*2048, b'{"op":"delete"}\n', b'{"op":"status","op":"status"}\n',
                      b'{"op":"status","args":[]}\n'):
            self.assertIn("error", daemon.answer(0, 100, value, self.fail))

    def test_cache(self):
        cache = daemon.Cache()
        with patch("daemon.snapshot", side_effect=fixture) as fetch:
            cache.get()
            cache.get()
            self.assertEqual(fetch.call_count, 1)
            cache.expires = 0
            cache.get()
            self.assertEqual(fetch.call_count, 2)

    def test_repeated_init_does_not_replace_accounts(self):
        with (patch.object(cli.os, "geteuid", return_value=0, create=True),
              patch("cli.sys.argv", ["artimesctl","init"]),
              patch("auth.ACCOUNTS") as path, patch("auth.accounts") as load,
              patch("auth.save") as save, patch("cli.ask") as ask):
            path.exists.return_value = True
            self.assertEqual(cli.main(), 0)
            load.assert_called_once()
            save.assert_not_called()
            ask.assert_not_called()

    def test_password_limits(self):
        # Check both inclusive boundaries as well as the first invalid lengths.
        with self.assertRaisesRegex(ValueError, "zu kurz"):
            auth.password_record(secrets.token_hex(5)[:9])
        with self.assertRaisesRegex(ValueError, "zu lang"):
            auth.password_record(secrets.token_hex(129)[:257])
        for length in (10, 256):
            password = secrets.token_hex(length // 2)
            record = auth.password_record(password)
            self.assertTrue(auth.verify({"user": record}, "user", password))

    def test_retry_only_current_account(self):
        # The short input must not trigger a confirmation prompt. A later
        # mismatch for user must not discard the accepted admin password.
        admin = secrets.token_hex(5)
        user = secrets.token_hex(5)
        answers = [admin[:9], admin, admin, user, user + "x", user, user]
        with (patch("auth.ACCOUNTS") as path, patch("auth.save") as save,
              patch("cli.getpass.getpass", side_effect=answers) as prompt,
              patch("cli.sys.stderr", io.StringIO()) as output):
            path.exists.return_value = False
            cli.initialize_accounts()

        self.assertEqual(prompt.call_count, len(answers))
        save.assert_called_once()
        records = save.call_args.args[0]
        self.assertTrue(auth.verify(records, "admin", admin))
        self.assertTrue(auth.verify(records, "user", user))
        self.assertIn("Browser als admin", output.getvalue())
        self.assertIn("Seriennummern", output.getvalue())
        self.assertIn("Ubuntu", output.getvalue())
        self.assertIn("nur Lesezugriff", output.getvalue())
        self.assertIn("Browser als user", output.getvalue())
        self.assertIn("Speicherplatz und Laufwerkszustand", output.getvalue())
        self.assertEqual(output.getvalue().count("--- Webkonto user ---"), 1)
        self.assertIn("Mindestens 10 Zeichen", output.getvalue())
        self.assertIn("für user stimmen nicht überein", output.getvalue())
        self.assertNotIn(admin, output.getvalue())
        self.assertNotIn(user, output.getvalue())

    def test_interrupted_setup_saves_neither_account(self):
        password = secrets.token_hex(5)
        with (patch.object(cli.os, "geteuid", return_value=0, create=True),
              patch("cli.sys.argv", ["artimesctl", "init"]),
              patch("auth.ACCOUNTS") as path, patch("auth.save") as save,
              patch("cli.sys.stderr", io.StringIO()),
              patch("cli.getpass.getpass", side_effect=[password, password, EOFError()])):
            path.exists.return_value = False
            with self.assertRaisesRegex(SystemExit, "Passworteingabe vorzeitig beendet"):
                cli.run()
            save.assert_not_called()


class NetworkAddresses(unittest.TestCase):
    """Feed synthetic ip output to the discovery code shared by Caddy and WSGI."""

    def discover(self, interfaces):
        output = json.dumps(interfaces).encode()
        with (patch("https_config.socket.gethostname", return_value="artimes"),
              patch("https_config.subprocess.check_output", return_value=output)):
            return https_config.local_names()

    def test_incomplete_entries_do_not_hide_lan_addresses(self):
        # A peer belongs to another machine and must never become a login URL.
        names = self.discover([
            {"addr_info": [{"local": "192.168.1.50"}, {}, {"peer": "192.168.1.99"}]},
            {"addr_info": [{"local": None}, {"local": "invalid"}, {"local": 1},
                           {"local": "fd00::1", "tentative": True},
                           {"local": "fd00::2", "dadfailed": True},
                           {"local": "fd00::3"}, {"local": "192.168.1.50"}]},
        ])
        self.assertEqual(https_config.login_links(names, 8443), [
            "https://192.168.1.50:8443/login", "https://[fd00::3]:8443/login"])
        config = https_config.config(8443, names, "")
        self.assertIn("https://192.168.1.50:8443", config)
        self.assertIn("https://[fd00::3]:8443", config)
        self.assertNotIn("192.168.1.99", config)

    def test_no_usable_interface_keeps_local_health_check(self):
        names = self.discover([{}, {"addr_info": None}, {"addr_info": [None, {}]}])
        self.assertEqual(names, ["127.0.0.1", "[::1]", "localhost", "artimes"])
        self.assertEqual(https_config.login_links(names, 8443), [])

    def test_failed_query_is_reported(self):
        # A broken command must not be mistaken for a disconnected cable.
        with patch("https_config.subprocess.check_output", side_effect=FileNotFoundError("ip")):
            with self.assertRaisesRegex(SystemExit, "Netzwerkadressen"):
                https_config.local_names()
        with self.assertRaisesRegex(SystemExit, "Schnittstellenliste"):
            self.discover({})


class Browser(unittest.TestCase):
    """Send requests directly to WSGI and carry session cookies between calls."""

    @classmethod
    def setUpClass(cls):
        cls.password = secrets.token_urlsafe(24)
        cls.records = {role: auth.password_record(cls.password) for role in auth.ROLES}

    def setUp(self):
        self.data = copy.deepcopy(self.records)
        mock = patch("auth.accounts", return_value=self.data)
        self.addCleanup(mock.stop)
        mock.start()
        # Never consult or alter real server preferences during tests.
        sandbox = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(sandbox.cleanup)
        self.preferences = Path(sandbox.name) / "hidden-disks"
        # The admin page also requests managed pools. Keep the fixture
        # independent of the host's real management socket.
        self.storage = self.enterContext(patch("web.storage_call", return_value={"pools": [], "disks": []}))
        self.app = web.create_app(8443, fixture, preferences=self.preferences)
        self.cookie = ""
        self.origin = "https://127.0.0.1:8443"

    def call(self, path, form=None, host="127.0.0.1:8443", scheme="https"):
        env = {}
        setup_testing_defaults(env)
        env["wsgi.url_scheme"] = scheme
        env.update(PATH_INFO=path, HTTP_HOST=host, HTTP_COOKIE=self.cookie)
        if form is not None:
            payload = urlencode(form).encode()
            env.update(REQUEST_METHOD="POST", CONTENT_TYPE="application/x-www-form-urlencoded",
                       CONTENT_LENGTH=str(len(payload)), HTTP_ORIGIN=self.origin)
            env["wsgi.input"] = io.BytesIO(payload)

        # Capture the WSGI response just as an HTTP server would.
        def start(status, headers, exc_info=None):
            self.code = int(status[:3])
            self.headers = {k.lower(): v for k,v in headers}
            if "set-cookie" in self.headers:
                self.cookie = self.headers["set-cookie"].split(";")[0]
        self.payload = b"".join(self.app(env, start))
        self.body = "" if self.headers.get("content-type") == "image/png" else self.payload.decode()
        self.assertNotEqual(self.code, 500, env["wsgi.errors"].getvalue())
        return self.code

    def token(self):
        return re.search(r'name="csrf" value="([^"]+)"', self.body)[1]

    def login(self, role):
        self.assertEqual(self.call("/login"), 200)
        # A browser derives its POST Origin from the preceding HTML response.
        # Our in-memory client sets it explicitly, so also check the policy.
        self.assertEqual(self.headers["referrer-policy"], "same-origin")
        old = self.cookie
        self.assertIn("HttpOnly", self.headers["set-cookie"])
        self.assertIn("Secure", self.headers["set-cookie"])
        self.assertIn("__Host-artimes=", self.headers["set-cookie"])
        self.assertEqual(self.call("/login", dict(name=role, password=self.password, csrf=self.token())), 303)
        self.assertNotEqual(old, self.cookie)
        self.assertEqual(self.call("/"), 200)
        self.assertEqual(self.headers["referrer-policy"], "same-origin")

    def test_static_bundle_is_the_only_immutable_response(self):
        # Obtain the prefix from the real login template. A stale digest must
        # never serve new bytes or make an error page publicly cacheable.
        self.call("/login")
        self.assertEqual(self.headers["cache-control"], "no-store")
        prefix = re.search(r'href="(/assets/[a-f0-9]{64})/style.css"', self.body)[1]
        for name in ("style.css", "layout.js", "usage.js", "private.js", "artimes-icons.svg",
                     "warning.svg", "chevron-right.svg", "artimes-bibliothek.png"):
            self.assertEqual(self.call(prefix + "/" + name), 200)
            self.assertEqual(self.payload, (web.HERE / name).read_bytes())
            self.assertEqual(self.headers["cache-control"], "public, max-age=31536000, immutable")
            self.assertNotIn("set-cookie", self.headers)
        for path in (prefix + "/web.py", prefix + "0/style.css"):
            self.assertEqual(self.call(path), 404)
            self.assertEqual(self.headers["cache-control"], "no-store")
        self.assertEqual(self.call("/style.css"), 200)
        self.assertEqual(self.headers["cache-control"], "no-store")
        self.assertEqual(self.call(prefix + "/style.css", scheme="http"), 400)
        self.assertEqual(self.headers["cache-control"], "no-store")

        # Changing a transitive dependency must invalidate the CSS URL too.
        original = Path.read_bytes
        with patch.object(Path, "read_bytes", lambda p: original(p) + (b"!" if p.suffix == ".png" else b"")):
            self.app = web.create_app(8443, fixture, preferences=self.preferences)
        self.call("/login")
        self.assertNotIn(prefix, self.body)

    def test_linux_usage_fields(self):
        # Ignore guest time already included in user/nice and count reclaimable
        # memory as available rather than reporting all caches as occupied.
        import resources
        with (patch.object(Path, "open", return_value=io.StringIO("cpu 30 5 10 40 5 2 3 5 20 1\n")),
              patch.object(Path, "read_text", return_value="MemTotal: 1024 kB\nMemAvailable: 256 kB")):
            ticks, memory = resources.read_kernel()
            self.assertEqual((sum(ticks), sum(ticks[3:5])), (100, 45))
            values = resources.measure(None, ticks, memory)
            self.assertEqual((values["used"], values["total"]), (768*1024, 1024*1024))
            self.assertIsNone(resources.measure(None, ticks, {})["ram"])

    def test_live_usage(self):
        self.assertEqual(self.call("/usage"), 403)
        self.call("/login")
        self.assertNotIn("usage.js", self.body)
        self.assertEqual(self.call("/usage"), 403)
        # The login helper starts with a new browser session.
        self.cookie = ""
        self.login("user")
        self.assertIn("CPU-Auslastung", self.body)
        self.assertIn("RAM-Auslastung", self.body)
        self.assertIn("connect-src 'self'", self.headers["content-security-policy"])
        self.assertEqual(self.call("/usage.js"), 200)
        # Identical samples are shared across page loads without web-side polling of /proc.
        self.storage.return_value = dict(current=dict(cpu=None, ram=25), history={"15":[]})
        for _ in range(2):
            self.assertEqual(self.call("/usage"), 200)
            self.assertEqual(self.headers["cache-control"], "no-store")
            self.assertEqual(json.loads(self.body), self.storage.return_value)
            self.storage.assert_called_with("metrics", interval=15)

    def test_applications_are_admin_only(self):
        for path in ("/applications", "/applications/fragment", "/applications/office/config"):
            self.assertEqual(self.call(path), 403)
        self.login("user")
        self.assertEqual(self.call("/applications"), 403)
        self.storage.assert_not_called()
        self.cookie = ""
        self.login("admin")
        self.storage.return_value = dict(applications={},engine="unknown")
        self.assertEqual(self.call("/applications"), 200)
        self.assertIn("0 installiert", self.body)
        self.assertNotIn('type="password"', self.body)
        self.assertEqual(self.headers["cache-control"], "no-store")
        self.assertEqual(self.call("/applications/fragment"), 200)
        self.assertNotIn("<html", self.body)
        self.assertEqual(self.call("/applications/unknown"), 404)

    def test_user(self):
        self.assertIn(self.call("/"), (302,303))
        self.login("user")
        self.storage.assert_not_called()
        self.assertNotIn("ONLY-ADMIN", self.body)
        self.assertNotIn("testbox", self.body)
        self.assertEqual(self.call("/admin"), 403)
        self.assertIn("Zugriff verweigert", self.body)
        self.assertNotIn("ONLY-ADMIN", self.body)

    def test_admin(self):
        self.login("admin")
        self.assertEqual(self.call("/admin"), 200)
        for word in ("SYSTEM", "WARNING", "UNKNOWN", "ONLY-ADMIN", "vda1", "shared", "<progress", "<details"):
            self.assertIn(word, self.body)
        self.assertNotIn("<script>", self.body)
        self.assertEqual(self.headers["cache-control"], "no-store")
        self.assertNotIn(self.password, self.body)
        self.assertIn("parts unmeasured", self.body)

    def test_shared_pool_cards_and_automatic_visibility(self):
        # A managed Btrfs filesystem also appears in lsblk. Only its pool
        # card should remain, with the same sensor data on both admin pages.
        report = fixture()
        members = []
        for index, disk in enumerate(report["disks"][1:]):
            name = f"nvme{index}n1"
            disk.update(name=name, path="/dev/" + name, identity="id-" + name)
            disk["health"].update(state="WARNING" if index else "HEALTHY",
                                  temperature=None if index else 38)
            members.append(dict(key=name, identity=disk["identity"], path=disk["path"],
                                serial="serial-" + name, size=disk["size"], blocked=""))
        report["volumes"][1]["members"] = [m["key"] for m in members]
        pool = dict(name="main_disk", filesystem="btrfs", uuid="shared", state="READY",
                    mode="RAID0", members=members, devices=[m["key"] for m in members],
                    flags=["DATA", "DOCKER"], mounts={"DATA": "/srv/data/main_disk"},
                    gross=2400, net=2400, usage=dict(fssize=2100, fsused=200, fsavail=1900))
        self.storage.return_value = dict(pools=[pool], disks=members, maintenance=False, job=None)
        self.app = web.create_app(8443, lambda: report, preferences=self.preferences)
        self.login("admin")
        overview = self.body
        self.assertLess(overview.index("Speicherpools"), overview.index("Physische Datenträger"))
        self.assertNotIn("/dev/nvme", overview)
        self.assertIn("/dev/vda", overview)
        self.assertIn("1 Warnung", overview)
        self.assertEqual(overview.count("shared</"), 1)
        self.assertEqual(self.call("/storage"), 200)

        def card(html):
            return html.split('<section class="pool">')[1].split("</section>")[0]
        self.assertEqual(card(overview), card(self.body))
        visible, details = card(overview).split("<details>")
        for value in ("nvme0n1", "nvme1n1", "member HEALTHY", "member WARNING", "38 °C"):
            self.assertIn(value, visible)
        self.assertEqual(visible.count("°C"), 1)
        for value in ("serial-nvme0n1", "/srv/data/main_disk", "shared"):
            self.assertIn(value, details)
            self.assertNotIn(value, visible)

        # An old reading for a path reused by another disk must disappear.
        report["disks"][1]["identity"] = "replacement"
        self.assertEqual(self.call("/"), 200)
        self.assertNotIn("38 °C", card(self.body))
        self.assertIn("/dev/nvme0n1", self.body)
        self.assertFalse(self.preferences.exists())

    def test_system_admin_only(self):
        self.login("user")
        token = self.token()
        self.assertEqual(self.call("/system"), 403)
        self.assertEqual(self.call("/system", dict(action="reboot", csrf=token)), 403)
        self.storage.assert_not_called()
        self.call("/logout", {"csrf":token})
        self.login("admin")
        self.assertIn('href="/system"', self.body)
        order = ["sata1", "sata2", "m2_1", "m2_2", "m2_3", "m2_4"]
        self.storage.return_value = dict(revision="a"*40, job={}, busy=False,
            leds=dict(supported=True, order=order, mode="disabled", error="", usb="a"*64,
                      choices={"a"*64:dict(caption="USB", name="sda", size=2**41)}))
        self.assertEqual(self.call("/system"), 200)
        # Only the outer layout may reserve space for the navigation.
        self.assertEqual(self.body.count('class="stack"'), 1)
        self.assertEqual(self.body.count('<section class="surface">'), 2)
        for remote, label in (("a"*40, "ArtimesServer ist aktuell"),
                              ("b"*40, "Andere Version auf GitHub"), (None, "GitHub-Prüfung fehlgeschlagen")):
            self.storage.return_value["check"] = dict(remote=remote, checked="2026-12-20T01:02:00+00:00")
            self.assertEqual(self.call("/system"), 200)
            self.assertIn(label, self.body)
            self.assertIn("Zuletzt geprüft", self.body)
        self.assertIn("Alle gesteuerten", self.body)
        self.assertIn("USB · 2,0 TiB · /dev/sda", self.body)
        self.assertIn('value="' + 'a'*64 + '" selected', self.body)
        self.assertIn("Update starten", self.body)
        self.assertIn("Server neu starten", self.body)
        token = self.token()
        self.assertEqual(self.call("/system", dict(action="update", csrf="wrong")), 403)
        self.assertEqual(self.call("/system", dict(action="shell", csrf=token)), 400)
        for action in ("leds", "update", "reboot"):
            fields = dict(action=action, confirm="yes", password="fixture", csrf=token, mode="off", usb="a"*64)
            fields.update({"slot"+str(i):port for i,port in enumerate(order)})
            self.assertEqual(self.call("/system", fields), 303)
            self.storage.assert_called_with("system", action=action, password="fixture",
                                            confirmed=True, mode="off", usb="a"*64, order=order)

    def test_network_admin_only(self):
        self.login("user")
        token = self.token()
        self.assertEqual(self.call("/ddns"), 403)
        self.storage.assert_not_called()
        self.call("/logout", {"csrf": token})
        self.login("admin")
        self.assertIn('href="/ddns"', self.body)
        data = dict(domain="cloud.example.org", enabled=True, active=True, bound=True, overdue=False,
                    login="fixture", interval=5, intervals=[5], families=["AAAA"], result={})
        self.storage.return_value = data
        self.assertEqual(self.call("/ddns"), 200)
        self.assertIn('name="AAAA" value="yes" checked', self.body)
        self.storage.assert_called_with("ddns",action="lookup")
        self.assertIn("Erneut prüfen",self.body)
        self.assertEqual(self.call("/ddns",dict(action="recheck",csrf=self.token(),domain="ignored.example.org")),200)
        self.storage.assert_called_with("ddns",action="recheck")
        fields = dict(action="save", token="private-fixture", AAAA="yes", password="admin-fixture")
        self.assertEqual(self.call("/ddns", dict(fields, csrf="bad")), 403)
        self.call("/ddns")
        self.assertEqual(self.call("/ddns", dict(fields, csrf=self.token())), 303)
        self.assertFalse(self.storage.call_args.kwargs["A"])
        self.assertTrue(self.storage.call_args.kwargs["AAAA"])
        self.assertNotIn("private-fixture", self.body)

    def test_docker_admin_only_and_private_report(self):
        # A normal page never calls the secret endpoint. Even a logged-in
        # administrator must submit a CSRF-bound form and reauthenticate.
        self.login("user")
        token = self.token()
        self.assertEqual(self.call("/docker"), 403)
        self.storage.assert_not_called()
        self.call("/logout", {"csrf": token})
        self.login("admin")
        from applications import DEFAULT
        from packages_host import catalogue
        item = dict(spec=catalogue()["nextcloud"], config=DEFAULT,
                    record=dict(installed=True, retained=True, state="Betriebsbereit"))
        status = dict(active=True, installed=True, running=False, root="/sim", used=0, ram=0,
                      version="test", compose="test", packages=[item], error="")
        def fake(operation, **fields):
            self.assertEqual(operation, "apps")
            if fields["action"] == "status":
                return status
            if fields["password"] != "synthetic":
                raise web.StorageError("Admin-Passwort falsch")
            return {"marker": "demo-private"}
        self.storage.side_effect = fake
        self.assertEqual(self.call("/docker"), 200)
        self.assertNotIn("demo-private", self.body)
        form = dict(package="nextcloud", action="report", password="wrong", csrf=self.token())
        self.assertEqual(self.call("/docker", dict(form, csrf="invalid")), 403)
        self.call("/docker", form)
        self.assertNotIn("demo-private", self.body)
        self.assertIn("Admin-Passwort falsch", self.body)
        form["password"] = "synthetic"
        self.assertEqual(self.call("/docker", form), 200)
        self.assertIn("attachment", self.headers["content-disposition"])
        self.assertEqual(self.headers["cache-control"], "no-store")
        self.assertIn("demo-private", self.body)
        self.call("/docker", dict(form, action="reveal"))
        self.assertIn("private.js", self.body)
        self.assertIn("demo-private", self.body)
        self.call("/docker")
        self.assertNotIn("demo-private", self.body)

    def test_partition_bars_and_system_first(self):
        # Put a USB disk first in discovery order and give its filesystem
        # a different size from its partition to check the denominator.
        report = fixture()
        part = dict(name="sdb1", type="part", size=2000, fstype="ext4",
                    fssize=1000, fsused=600, fsavail=350)
        usb = dict(name="sdb", kname="sdb", path="/dev/sdb", type="disk",
                   size=2500, model="External", vendor="SCSI", tran="scsi",
                   subsystems="block:scsi:usb:pci", children=[part])
        disks, _ = inv.classify([usb], set(), lambda _: inv.health({}, -1))
        report["disks"].insert(0, disks[0])
        self.app = web.create_app(8443, lambda: report, preferences=self.preferences)
        self.login("admin")
        self.assertLess(self.body.index("/dev/vda"), self.body.index("/dev/sdb"))
        self.assertIn("External · USB", self.body)
        self.assertNotIn("SCSI", self.body)
        self.assertIn("Legende zur Speicherbelegung", self.body)
        self.assertIn("60 % belegt", self.body)
        self.assertIn('<rect class="used" x="0%" width="60.0%"', self.body)
        self.assertIn('<rect class="free" x="60.0%" width="35.0%"', self.body)
        self.assertIn('<rect class="other" x="95.0%" width="5.0%"', self.body)

    def test_hide_and_restore_usb(self):
        report = fixture()
        stick = dict(type="disk", name="sdd", kname="sdd", path="/dev/sdd",
                     size=4_000_000_000, model="USB Stick", serial="USB-SERIAL")
        drives, _ = inv.classify([stick], set(), lambda _: inv.health(
            {"smart_support": {"available": False}}, 2))
        report["disks"].extend(drives)
        self.app = web.create_app(8443, lambda: report, preferences=self.preferences)
        self.login("admin")
        self.assertIn("SMART UNAVAILABLE", self.body)
        self.assertIn("4 sichtbar", self.body)
        self.assertGreater(self.body.index("Unvollständige Messwerte"),
                           self.body.index("Logische Speicher"))

        key = inv.display_key(stick)
        self.assertIn(f'name="disk" value="{key}"', self.body)
        path = "/disks/visibility"
        form = dict(csrf=self.token(), action="hide", disk=key)
        self.assertEqual(self.call(path, dict(form, csrf="bad")), 403)
        self.assertEqual(self.call(path, dict(form, disk="stale")), 409)
        self.assertFalse(self.preferences.exists())
        self.assertEqual(self.call(path, form), 303)
        self.assertEqual(self.call("/"), 200)
        self.assertIn("3 sichtbar", self.body)
        self.assertNotIn("USB-SERIAL", self.body)
        self.assertNotIn("SMART UNAVAILABLE", self.body)
        self.assertIn("Ausgeblendete Datenträger (1)", self.body)
        self.assertEqual(len(report["disks"]), 4)

        # Restart the app, change the device path, and verify both roles.
        stick.update(name="sde", path="/dev/sde")
        self.app = web.create_app(8443, lambda: report, preferences=self.preferences)
        self.login("user")
        self.assertIn("3 sichtbar", self.body)
        self.assertNotIn(key, self.body)
        token = self.token()
        self.assertEqual(self.call(path, dict(form, csrf=token, action="show")), 403)
        self.assertEqual(self.call("/logout", {"csrf": token}), 303)
        self.login("admin")
        self.assertIn("/dev/sde", self.body)
        self.assertIn("Einblenden", self.body)
        self.assertEqual(self.call(path, dict(form, csrf=self.token(), action="show")), 303)
        self.assertEqual(self.call("/"), 200)
        self.assertIn("4 sichtbar", self.body)
        self.assertIn("USB-SERIAL", self.body)

    def test_hidden_member_keeps_alarm(self):
        report = fixture()
        report["disks"][1]["identity"] = "warning-device"
        key = inv.display_key(report["disks"][1])
        result = web.display_report(report, {key})
        self.assertEqual(result["hidden_alarms"], 1)
        self.assertEqual(result["volumes"][1]["members"], ["vdc"])
        self.assertEqual(result["volumes"][1]["state"], "WARNING")
        self.assertEqual(report["volumes"][1]["members"], ["vdb", "vdc"])

    def test_logout(self):
        self.login("user")
        old, token = self.cookie, self.token()
        self.assertEqual(self.call("/logout", {"csrf":"bad"}), 403)
        self.assertEqual(self.call("/logout", {"csrf":token}), 303)
        self.cookie = old
        self.assertIn(self.call("/"), (302,303))

    def test_unavailable(self):
        def offline():
            raise ConnectionRefusedError()
        self.app = web.create_app(8443, offline)
        self.call("/login")
        self.call("/login", dict(name="user", password=self.password, csrf=self.token()))
        self.assertEqual(self.call("/"), 503)
        self.assertIn("nicht verfügbar", self.body)

    def test_host_origin_csrf(self):
        self.assertEqual(self.call("/login", scheme="http"), 400)
        self.assertEqual(self.call("/login", host="untrusted.invalid"), 400)
        self.call("/login")
        token = self.token()
        self.assertEqual(self.call("/login", {"csrf":"bad"}), 403)
        self.assertIn("Formular nicht mehr gültig", self.body)
        self.origin = "https://untrusted.invalid"
        self.assertEqual(self.call("/login", {"csrf":token}), 403)

    def test_null_origin_stays_blocked(self):
        # Even with a valid token and password an opaque origin must fail
        # before account lookup. Offer a fresh navigation instead of a form.
        self.call("/login")
        form = dict(name="admin", password=self.password, csrf=self.token())
        self.origin = "null"
        with patch("auth.verify") as verify:
            self.assertEqual(self.call("/login", form), 403)
            verify.assert_not_called()
        self.assertIn("Herkunft der Anfrage", self.body)
        self.assertRegex(self.body, r'href="/assets/[a-f0-9]{64}/style[.]css"')
        self.assertIn('href="/login"', self.body)
        self.assertNotIn(self.password, self.body)
        self.assertNotIn(form["csrf"], self.body)
        self.assertEqual(self.headers["cache-control"], "no-store")

    def test_late_dhcp_while_daemon_has_no_verified_hosts(self):
        hosts = self.preferences.with_name("hosts.json")
        self.app = web.create_app(8443,fixture,host_file=hosts,preferences=self.preferences)
        address = "192.168.10.11:8443"
        with patch("web.local_names", return_value=["192.168.10.11"]) as scan:
            self.assertEqual(self.call("/login", host=address), 200)
            self.assertEqual(self.call("/login", dict(csrf=self.token()), host=address), 403)
            self.assertEqual(self.call("/login", host="unknown.example:8443"), 400)
            self.assertEqual(self.call("/login", host="192.168.10.11:9000"), 400)
            scan.assert_called_once()
            hosts.write_text(json.dumps(["127.0.0.1:8443"]))
            self.assertEqual(self.call("/login", host=address), 400)

    def test_dynamic_hosts_retain_origin_check(self):
        hosts = self.preferences.with_name("hosts.json")
        self.app = web.create_app(8443,fixture,host_file=hosts,preferences=self.preferences)
        old, new = "192.168.10.11:8443", "[fd01::5]:8443"
        hosts.write_text(json.dumps(["127.0.0.1:8443",old]))
        self.assertEqual(self.call("/healthz",host=old),200)
        self.assertFalse(self.cookie)
        self.assertEqual(self.call("/healthz",host=new),400)
        hosts.write_text(json.dumps(["127.0.0.1:8443",new]))
        self.assertEqual(self.call("/healthz",host=old),400)
        self.assertEqual(self.call("/login",host=new),200)
        self.assertEqual(self.call("/login",dict(csrf=self.token()),host=new),403)

    def test_network_status_fragments(self):
        from network import Network
        self.assertEqual(self.call("/network"),403)
        self.login("user")
        token=self.token()
        self.assertEqual(self.call("/network/summary"),403)
        self.assertEqual(self.call("/network"),403)
        self.call("/logout",dict(csrf=token))
        self.login("admin")
        monitor=Network(None)
        monitor.publish()
        self.storage.return_value=monitor.snapshot()
        for path in ("/network","/network/summary"):
            self.assertEqual(self.call(path),200)
            self.assertIn("Nicht geprüft",self.body)
            self.assertNotIn('type="password"',self.body)
            self.assertEqual(self.headers["cache-control"],"no-store")
        self.assertEqual(self.call("/network/test"),404)

    def test_https_network_hosts(self):
        names = ["192.168.10.11", "[2001:db8::1]", "server.example.org"]
        self.app = web.create_app(9443, fixture, names=names)
        for name in names:
            host = f"{name}:9443"
            self.assertEqual(self.call("/login", host=host), 200)
            self.assertIn(self.call("/admin", host=host), (302, 303))
            self.assertEqual(self.headers["location"], f"https://{host}/login")
        self.assertEqual(self.call("/login", host="server.example.org:8443"), 400)

    def test_installation_links(self):
        # A remote browser must never be directed back to its own loopback.
        names = ["127.0.0.1", "[::1]", "localhost", "artimes"]
        self.assertEqual(https_config.login_links(names, 8443), [])

        names.extend(["[fd00::42]", "192.168.1.50"])
        self.assertEqual(https_config.login_links(names, 9090), [
            "https://192.168.1.50:9090/login",
            "https://[fd00::42]:9090/login",
        ])

    def test_caddy_issuers(self):
        names = ["192.168.10.11", "[2001:db8::1]"]
        local = https_config.config(8443, names, "")
        self.assertIn("tls internal", local)
        self.assertNotIn("issuer acme", local)
        public = https_config.config(8443, names, "SERVER.example.org")
        self.assertTrue(public.startswith(local))
        self.assertIn("https://server.example.org:8443", public)
        self.assertIn("issuer acme https://acme-v02.api.letsencrypt.org/directory", public)
        for invalid in ("*.example.com", "127.0.0.1", "localhost", "a.example.org\nfoo", "a.local"):
            with self.assertRaises(ValueError):
                https_config.config(8443, names, invalid)

    def test_reset_revokes_session(self):
        self.login("admin")
        self.data["admin"] = self.data["user"]
        self.assertIn(self.call("/admin"), (302,303))

    def test_bad_password(self):
        self.call("/login")
        self.assertEqual(self.call("/login", dict(name="admin", password="", csrf=self.token())), 401)
        self.assertNotIn("ONLY-ADMIN", self.body)

    def test_expired_session(self):
        self.login("user")
        with patch("web.time.monotonic", return_value=10**14):
            self.assertIn(self.call("/"), (302, 303))

    def test_throttle(self):
        self.call("/login")
        form = dict(name="user", password="", csrf=self.token())
        with patch("auth.verify", return_value=False):
            for attempt in range(8):
                self.assertEqual(self.call("/login", form), 401)
            self.assertEqual(self.call("/login", form), 429)
