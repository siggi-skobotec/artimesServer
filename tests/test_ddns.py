# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Offline DDNS tests. No DNS queries, updates or certificate requests."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import ddns
from storage import StorageError

probe = ddns.certificate


class Ddns(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT / "tests")))
        self.name = "cloud.example.org"
        self.fields = dict(domain=self.name, A=True, AAAA=True, interval="5", login="fixture",
                           token="private-fixture", password="other")
        self.config = ddns.save_config(self.name, self.fields, {})
        for name in ("CONFIG", "RESULT", "ROUTE"):
            self.enterContext(patch.object(ddns, name, self.temp/name))
        self.start = self.enterContext(patch("ddns.systemctl"))
        self.enterContext(patch("ddns.certificate", return_value={"trusted":False}))
        self.ip = {4:"8.8.8.8", 6:"2001:4860:4860::8888"}

    def test_five_minutes_and_read_only_preview(self):
        with patch("ddns.resolve",return_value=["8.8.4.4"]), patch("ddns.public_ip",return_value=self.ip[4]), patch("ddns.https",return_value="good") as send:
            result = ddns.preview(self.name,["A"])
            self.assertFalse(result["ready"])
            send.assert_not_called()
            result = ddns.poll(dict(self.config,families=["A"]),{})
            self.assertEqual(result["next"]-result["epoch"],300)
            send.assert_called_once()

    def test_missing_route_does_not_freeze_dns_or_show_old_match(self):
        path = self.temp / "packages.json"
        record = dict(installed=True,desired=True,domain=self.name)
        path.write_text(json.dumps(dict(nextcloud=record)))
        ddns.CONFIG.write_text(json.dumps(self.config))
        old = dict(revision=self.config["revision"],next=123,ready=True,
                   records={"A":dict(match=True,message="Stimmt überein")})
        ddns.RESULT.write_text(json.dumps(old))
        status = ddns.control(self.temp, dict(action="status"))
        self.assertTrue(status["active"])
        self.assertFalse(status["published"])
        self.assertFalse(status["result"]["ready"])
        self.assertFalse(status["result"]["records"]["A"]["match"])
        ddns.control(self.temp,dict(action="tick"))
        self.start.assert_called_once_with("start","--no-block",ddns.SERVICE)
        self.start.reset_mock()
        record["desired"]=False
        path.write_text(json.dumps(dict(nextcloud=record)))
        ddns.control(self.temp,dict(action="tick"))
        self.start.assert_not_called()
        unit=(ROOT/"systemd/artimes-ddns.service").read_text()
        self.assertNotIn("ConditionPathExists=/run/artimes-publish",unit)

    def test_lookup_is_dns_only_and_distinguishes_failure_from_absence(self):
        def answer(name, kind):
            if kind == "AAAA":
                raise OSError("timeout")
            return []
        with (patch("ddns.resolve", side_effect=answer), patch("ddns.public_ip") as ip,
              patch("ddns.https") as send):
            self.assertEqual(ddns.lookup(self.name), {"A": [], "AAAA": None})
            ip.assert_not_called()
            send.assert_not_called()

    def test_views_follow_pending_change_without_mutating_updater(self):
        from network import Network
        from threading import Lock
        from types import SimpleNamespace
        monitor = Network(SimpleNamespace(ddns_lock=Lock(), manager=SimpleNamespace(directory=self.temp)))
        (self.temp/"packages.json").write_text(json.dumps(dict(nextcloud=dict(
            installed=True, desired=True, domain=self.name))))
        ddns.CONFIG.write_text(json.dumps(dict(self.config, families=["A"])))
        with (patch("ddns.time.time", return_value=1000) as clock,
              patch("ddns.resolve", side_effect=lambda name,k: ["8.8.4.4"] if k=="A" else []),
              patch("ddns.public_ip", return_value=self.ip[4]), patch("ddns.https", return_value="good") as send,
              patch("network.query", return_value={"A":["8.8.4.4"],"AAAA":[]}) as query):
            original = json.dumps(ddns.poll(ddns.load(ddns.CONFIG), {}))
            ddns.RESULT.write_text(original)
            monitor.next_ddns = float("inf")
            for instant in (1015, 1030):
                clock.return_value = instant
                monitor.dns_tick(False)
            self.assertTrue(monitor.lookup(cached=True)["following"])
            self.assertEqual(query.call_count, 2)
            query.assert_called_with({"domain":self.name}, timeout=12, lookup=True)
            clock.return_value = 1300
            monitor.lookup(follow=True)
            self.assertEqual(query.call_count, 2)
            clock.return_value = 1045
            query.return_value = {"A":[self.ip[4]],"AAAA":[]}
            monitor.dns_tick(False)
            monitor.dns_tick(False)
            self.assertFalse(monitor.lookup(cached=True)["following"])
            self.assertEqual(query.call_count, 3)
            for _ in range(2):
                result = monitor.lookup()["result"]
                self.assertTrue(result["ready"])
                self.assertIn("dns_checked",result)
                self.assertEqual(result["records"]["A"]["confirmed"],1000)
            self.assertEqual(query.call_count, 5)
            self.assertEqual(ddns.RESULT.read_text(), original)
            send.assert_called_once()
            self.start.assert_not_called()
            query.side_effect = OSError("offline")
            self.assertFalse(monitor.lookup()["result"]["ready"])

    def test_strict_settings(self):
        for changed in (dict(domain="evil.example.org"), dict(A=False, AAAA=False),
                        dict(login="name:other"), dict(interval=0), dict(token="")):
            with self.assertRaises(StorageError):
                ddns.save_config(self.name, dict(self.fields, **changed), {})
        retained = ddns.save_config(self.name, dict(self.fields, token=""), self.config)
        self.assertEqual(retained["token"], self.fields["token"])
        with self.assertRaises(StorageError):
            ddns.save_config(self.name, dict(self.fields, token="", login="someone"), self.config)

    def test_dispatch_schedule_and_pause_on_domain_change(self):
        path = self.temp / "packages.json"
        path.write_text(json.dumps(dict(nextcloud=dict(installed=True, domain=self.name))))
        ddns.ROUTE.write_text("https://" + self.name + " {\n")
        ddns.control(self.temp, dict(self.fields, action="save"))
        self.start.assert_called_with("start", "--no-block", ddns.SERVICE)
        status = ddns.control(self.temp, dict(action="status"))
        self.assertTrue(status["active"])
        self.assertNotIn(self.fields["token"], json.dumps(status))
        self.start.reset_mock()
        config = ddns.load(ddns.CONFIG)
        with patch("ddns.time.time", return_value=config["created"] + 121):
            self.assertTrue(ddns.control(self.temp, dict(action="status"))["overdue"])
        ddns.RESULT.write_text(json.dumps(dict(revision=config["revision"], next=9999999999)))
        ddns.control(self.temp, dict(action="tick"))
        self.start.assert_not_called()
        path.write_text(json.dumps(dict(nextcloud=dict(installed=True, domain="different.example.org"))))
        ddns.control(self.temp, dict(action="tick"))
        self.start.assert_not_called()
        self.assertFalse(ddns.control(self.temp, dict(action="status"))["bound"])
        ddns.control(self.temp, dict(action="disable"))
        self.assertFalse(ddns.CONFIG.exists())

    def test_local_tls_probe_verifies_cloud_name_and_warns_before_expiry(self):
        with (patch("ddns.socket.create_connection") as connect,
              patch("ddns.ssl.create_default_context") as context,
              patch("ddns.time.time", return_value=0)):
            wrap = context.return_value.wrap_socket
            tls = wrap.return_value.__enter__.return_value
            tls.getpeercert.return_value = dict(notAfter="Jan  5 00:00:00 1970 GMT",
                                               issuer=((("organizationName", "Let's Encrypt"),),))
            result = probe(self.name)
            self.assertTrue(result["soon"])
            self.assertEqual(result["issuer"], "Let's Encrypt")
            self.assertEqual(wrap.call_args.kwargs["server_hostname"], self.name)
            connect.assert_called_with(("127.0.0.1", 443), timeout=5)
            wrap.side_effect = ddns.ssl.SSLCertVerificationError()
            self.assertFalse(probe(self.name)["trusted"])

    def test_http_basic_never_follows_redirects(self):
        with patch("ddns.HTTPSConnection") as factory:
            connection = factory.return_value
            connection.getresponse.return_value.status = 302
            with self.assertRaises(OSError):
                ddns.https("svc.joker.com", "/nic/update", self.config)
            connection.request.assert_called_once()
            self.assertTrue(connection.request.call_args.kwargs["headers"]["Authorization"].startswith("Basic "))
            self.assertNotIn("private-fixture", connection.request.call_args.args[1])
            connection.close.assert_called_once()

    def test_ipv4_ipv6_and_dual(self):
        for families in (["A"], ["AAAA"], ["A", "AAAA"]):
            config = dict(self.config, families=families)
            with (patch("ddns.resolve", return_value=[]) as dns,
                  patch("ddns.public_ip", side_effect=self.ip.get),
                  patch("ddns.https", return_value="good") as send):
                result = ddns.poll(config, {})
                self.assertFalse(result["ready"])
                self.assertEqual(send.call_count, len(families))
                self.assertNotIn("private-fixture", json.dumps(result))
                ddns.poll(config, result)
                self.assertEqual(send.call_count, len(families))
                dns.side_effect = lambda name,k: [self.ip[ddns.TYPES[k]]] if k in families else []
                self.assertTrue(ddns.poll(config, result)["ready"])
                self.assertEqual(send.call_count, len(families))

    def test_no_write_on_failed_dns_or_ambiguous_addresses(self):
        with (patch("ddns.resolve", side_effect=[OSError(), ["one", "two"]]),
              patch("ddns.public_ip", side_effect=self.ip.get), patch("ddns.https") as send):
            self.assertFalse(ddns.poll(self.config, {})["ready"])
            send.assert_not_called()

    def test_joker_auth_failure_and_stale_disabled_record(self):
        with (patch("ddns.resolve", return_value=["8.8.4.4"]),
              patch("ddns.public_ip", side_effect=self.ip.get), patch("ddns.https", return_value="badauth") as send):
            result = ddns.poll(dict(self.config, families=["A"]), {})
            self.assertIn("AS-2309", result["records"]["A"]["message"])
            self.assertIn("Joker", result["records"]["AAAA"]["message"])
            send.assert_called_once()

    def test_public_dns_ignores_local_resolver(self):
        answer = dict(Status=0, Answer=[dict(type=1, data=self.ip[4])])
        with patch("ddns.https", return_value=json.dumps(answer)) as query:
            self.assertEqual(ddns.resolve(self.name, "A"), [self.ip[4]])
            self.assertEqual(query.call_args.args[0], "dns.google")
            query.return_value = json.dumps(dict(Status=2))
            with self.assertRaises(ValueError):
                ddns.resolve(self.name, "AAAA")

    def test_no_temporary_private_or_ambiguous_ip(self):
        interface = dict(local=self.ip[6], prefixlen=64, temporary=True)
        with (patch("ddns.https", return_value="127.0.0.1") as detect,
              patch("ddns.subprocess.check_output") as ip):
            with self.assertRaises(ValueError):
                ddns.public_ip(4)
            detect.return_value = self.ip[6]
            stable = dict(local="2001:4860:4860::8844", prefixlen=64)
            ip.return_value = json.dumps([dict(addr_info=[interface,stable])])
            self.assertEqual(ddns.public_ip(6), stable["local"])
            ip.return_value = json.dumps([dict(addr_info=[interface])])
            with self.assertRaises(ValueError):
                ddns.public_ip(6)
