# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Synthetic interfaces, admin sockets and TLS peers only. No live changes."""

import json
from pathlib import Path
import ssl
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import cli
import ddns
import https_config as https
import network
import network_probe as probe
import proxy_config as proxy
from storage import StorageError


def response(ok=True):
    return dict(ok=ok,tls=ok,error="" if ok else "SSL_ERROR_INTERNAL_ERROR_ALERT")


class Addresses(unittest.TestCase):
    def test_expired_link_local_dad_and_privacy(self):
        rows = [dict(local="fe80::2"),dict(local="169.254.1.1"),dict(local="::1"),
                dict(local="fd12::1"),dict(local="2001:db8::8"),dict(local="192.168.1.1")]
        for flag in ("tentative","dadfailed","temporary","deprecated"):
            rows.append(dict(local="2001:db8::99",**{flag:True}))
        rows.append(dict(local="fd12::2",valid_life_time=0))
        self.assertEqual(https.interface_hosts(dict(addr_info=rows)),["[fd12::1]","[2001:db8::8]","192.168.1.1"])

    def test_virtual_and_approved_interfaces(self):
        for name in ("docker0","veth24","br-0123456789ab"):
            self.assertFalse(https.eligible(dict(ifname=name),[name]))
        for kind in ("vlan","bridge","bond","wireguard"):
            link = dict(ifname="mgmt",linkinfo=dict(info_kind=kind))
            self.assertTrue(https.eligible(link, ["mgmt"]))
        self.assertFalse(https.eligible(link))

    def test_order_does_not_change_config(self):
        one = {"a":["10.0.0.1","[fd12::1]"],"b":["10.0.0.2"]}
        two = {"b":["10.0.0.2"],"a":list(reversed(one["a"]))}
        self.assertEqual(https.names_for(one),https.names_for(two))


class Reconciliation(unittest.TestCase):
    def setUp(self):
        self.monitor = network.Network(Mock(manager=None, monitor=None))
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT/"tests")))
        (self.temp/"port").write_text("8443")
        self.enterContext(patch("https_config.SETTINGS",self.temp))
        self.enterContext(patch("network.INTERFACES",self.temp/"interfaces"))
        self.enterContext(patch("network.service",return_value=dict(service="active",process=True)))
        self.admin = self.enterContext(patch("proxy_config.admin",return_value={}))
        self.sync = self.enterContext(patch("proxy_config.sync",return_value=True))
        self.discover = self.enterContext(patch("https_config.discover",return_value={}))
        self.paths = self.enterContext(patch("network.local_probe",side_effect=lambda names,_:{n:response() for n in names}))
        self.enterContext(patch("network.renewal_error",return_value=False))
        self.restart = self.enterContext(patch("network.subprocess.run"))

    def test_ssl_error_internal_error_alert_late_dhcp(self):
        self.monitor.tick()
        self.assertFalse(self.monitor.snapshot()["ready"])
        ip = "192.168.1.9"
        self.discover.return_value = {"eth0":[ip]}
        self.paths.side_effect = lambda names,_:{n:response(n!=ip) for n in names}
        self.monitor.tick()
        result = self.monitor.snapshot()
        self.assertTrue(result["web"])
        self.assertFalse(result["ready"])
        self.assertTrue(any("SSL_ERROR_INTERNAL_ERROR_ALERT" in r["message"] for r in result["diagnostics"]))
        self.sync.assert_not_called()
        self.paths.side_effect = lambda names,_:{n:response() for n in names}
        self.monitor.tick()
        self.assertIn(ip,self.sync.call_args.args[0])
        self.assertTrue(self.monitor.snapshot()["ready"])
        self.restart.assert_not_called()

    def test_dhcp_prefix_interface_switch_and_failed_scan(self):
        for link,addresses in [("eth0",["10.0.0.2","[fd00::2]"]),("eth0",["10.0.0.3"]),
                               ("bond0",["10.0.0.3","[fd01::2]"])]:
            self.discover.return_value = {link:addresses}
            self.monitor.tick()
            self.monitor.tick()
            self.assertEqual(self.monitor.snapshot()["active_names"],https.names_for({link:addresses}))
        self.discover.side_effect = SystemExit()
        self.sync.reset_mock()
        self.monitor.tick()
        self.sync.assert_not_called()
        self.assertTrue(self.monitor.snapshot()["scan_error"])

    def test_failed_validation_and_rollback(self):
        self.discover.return_value = {"eth0":["10.0.0.3"]}
        self.monitor.tick()
        self.monitor.tick()
        good = self.monitor.good
        self.discover.return_value = {"eth0":["10.0.0.3","[fd00::1]"]}
        self.paths.side_effect = lambda names,_:{n:response(False) for n in names}
        self.monitor.tick()
        self.monitor.tick()
        self.sync.assert_called_with(good)
        self.sync.side_effect = StorageError("hidden")
        self.monitor.tick()
        self.assertTrue(self.monitor.snapshot()["sync_error"])
        self.assertNotIn("hidden",json.dumps(self.monitor.snapshot()))

    def test_systemd_recovery_limited_and_stopped_respected(self):
        self.admin.side_effect = OSError()
        self.monitor.data["service"]="inactive"
        for n in range(10):
            self.monitor.recovery(n*15)
        self.restart.assert_not_called()
        self.monitor.data["service"]="failed"
        for n in range(100):
            self.monitor.recovery(n*15)
        self.assertEqual(self.restart.call_count,2)
        self.assertEqual(self.monitor.data["attempts"],2)

    def test_no_reload_for_equivalent_live_config(self):
        names = https.base_names()
        with patch("proxy_config.HOSTS",self.temp/"run/hosts.json"), patch("https_config.render",return_value=("content",8443,"")), patch("proxy_config.adapt",return_value={"id":1}), patch("proxy_config.runtime_matches",return_value=True):
            self.assertFalse(real_sync(names,{"id":1}))
            self.admin.assert_not_called()
            self.admin.side_effect = [None,{"id":1}]
            with patch("proxy_config.write_runtime"):
                self.assertTrue(real_sync(names,{"id":0}))
                self.admin.assert_any_call({"id":1})


real_sync = proxy.sync


class Connections(unittest.TestCase):
    def test_adapter_runs_as_caddy_with_private_staging_file(self):
        import subprocess
        groups = Mock()
        groups.getgrnam.return_value.gr_gid = 100
        expected = {"admin":{"listen":https.ADMIN}, "apps":{"http":{"servers":{"srv0":{}}}}}
        with (tempfile.TemporaryDirectory(dir=ROOT/"tests") as tmp,
              patch.dict(sys.modules, {"grp":groups}), patch.object(proxy, "_cached", None),
              patch.object(proxy, "HOSTS", Path(tmp)/"hosts.json"),
              patch.object(proxy.os, "chown", create=True),
              patch.object(proxy.subprocess, "run") as run):
            run.return_value.stdout = json.dumps(expected)
            self.assertEqual(proxy.adapt("private fixture"),expected)
            args = run.call_args.args[0]
            self.assertEqual(args[0], "systemd-run")
            self.assertIn("User=caddy",args)
            self.assertIn("RestrictAddressFamilies=AF_UNIX AF_NETLINK",args)
            self.assertNotIn("private fixture",str(args))
            self.assertFalse(Path(args[-1]).exists())
            run.side_effect = subprocess.CalledProcessError(203,args,stderr=b"private fixture")
            with patch("https_config.render",return_value=("other",8443,"")):
                with self.assertRaisesRegex(StorageError,"AS-2040.*203") as error:
                    real_sync(https.base_names())
            self.assertNotIn("private fixture", str(error.exception))
            self.assertFalse(Path(args[-1]).exists())

    def test_admin_private_and_no_tcp_fallback(self):
        text = https.config(8443,https.base_names(),"")
        self.assertIn("admin unix//run/artimes-https/admin.sock",text)
        self.assertNotIn("2019",text)
        unit = (ROOT/"systemd/artimes-caddy.conf").read_text()
        for value in ("RuntimeDirectoryMode=0700","UMask=0077","User=caddy","XDG_DATA_HOME=/var/lib/caddy/.local/share"):
            self.assertIn(value,unit)

    def test_status_requires_nextcloud(self):
        base = dict(productname="Nextcloud",installed=True,maintenance=False,needsDbUpgrade=False)
        for extra in ({},{"installed":False},{"maintenance":True},{"needsDbUpgrade":True}):
            out = {"ok":False}
            probe.check_cloud(json.dumps({**base,**extra}),out)
            self.assertEqual(out["ok"],not extra)
        for body in ("<html>router</html>","{}",json.dumps(dict(base,productname="Router"))):
            with self.assertRaises(ValueError):
                probe.check_cloud(body,{})

    def test_loopback_sni_and_verification(self):
        with patch("network_probe.socket.create_connection") as connect, patch("network_probe.ssl.create_default_context") as factory:
            context = factory.return_value
            for code in (10,62,64):
                problem=ssl.SSLCertVerificationError()
                problem.verify_code=code
                context.wrap_socket.side_effect=problem
                r=probe.check(("cloud.example.org","127.0.0.1",443,False,True),"")
                self.assertFalse(r["tls"])
                self.assertFalse(r["ok"])
                self.assertEqual(context.wrap_socket.call_args.kwargs["server_hostname"],"cloud.example.org")
                connect.assert_called_with(("127.0.0.1",443),timeout=3)
            probe.check(("localhost","127.0.0.1",8443,True,False),"CA")
            factory.assert_called_with(cadata="CA")

    def test_split_dns_ipv4_failure_not_hidden(self):
        data = dict(domain="cloud.example.org",published=True,families=["A","AAAA"],
                    answers={"A":["192.0.2.1"],"AAAA":["2001:db8::1"]},process=True,admin=True,
                    links={"en":["10.0.0.1"]}, names=["10.0.0.1"],
                    paths={"10.0.0.1":response(),"A 192.0.2.1":response(False),"AAAA 2001:db8::1":response()})
        network.evaluate(data)
        self.assertTrue(data["ready"])
        self.assertEqual(data["public"],"Gestört")
        self.assertEqual(data["external"],"Nicht geprüft")
        data["paths"]["A 192.0.2.1"]=response()
        network.evaluate(data)
        self.assertEqual(data["public"],"Erreichbar")

    def test_cli_json_only_reads_snapshot(self):
        with patch.object(cli.os,"geteuid",return_value=0,create=True), patch("cli.storage_call",return_value={"attempts":2}) as call, patch("builtins.print") as out:
            for cmd in ("status","dns","https"):
                with patch.object(sys,"argv",["ctl","network",cmd,"--json"]):
                    self.assertEqual(cli.main(),0)
                    self.assertIsInstance(json.loads(out.call_args.args[0]),dict)
                    call.assert_called_with("network")

    def test_dns_ttl_propagation_and_backoff(self):
        cfg = dict(domain="cloud.example.org", families=["A"],interval=5)
        answer = ddns.Addresses(["8.8.8.8"])
        answer.ttl=600
        with patch("ddns.resolve",return_value=answer) as dns,patch("ddns.public_ip",return_value="8.8.4.4"),patch("ddns.https",return_value="good") as send:
            row = ddns.inspect_record(cfg,"A",{},100)
            self.assertEqual(row["state"],"pending")
            self.assertEqual(row["ttl"],600)
            ddns.inspect_record(cfg,"A",row,500)
            send.assert_called_once()
            dns.return_value=["8.8.4.4"]
            matched=ddns.inspect_record(cfg,"A",row,520)
            self.assertEqual(matched["matched"],520)
            self.assertEqual(matched["confirmed"],100)
            self.assertEqual(matched["state"],"current")


class BootPublication(unittest.TestCase):
    def test_only_desired_configured_instance_reopens_after_boot(self):
        from datetime import datetime
        from packages_host import catalogue
        from nextcloud import Nextcloud
        record=dict(desired=True,installed=True,configured=True,boot="old")
        package=Nextcloud(catalogue()["nextcloud"],{},Path("/sim"),record,lambda:None)
        with patch("nextcloud.boot_id",return_value="new"):
            for key, value in (("desired",False),("interrupted","update"),("pending",True),("installed",False)):
                with patch.dict(record,{key:value}):
                    self.assertIsNone(package.due(datetime.now()))
            self.assertEqual(package.due(datetime.now()),"start")
            with patch.object(package,"ensure_images"), patch.object(package,"up"), patch.object(package,"health") as health, patch.object(package,"publish") as publish, patch.object(package,"occ",return_value=json.dumps(dict(installed=True,needsDbUpgrade=False,maintenance=False))):
                health.side_effect=StorageError("not ready")
                with self.assertRaises(StorageError):
                    package.perform("start","")
                publish.assert_not_called()
                health.side_effect=None
                package.perform("start","")
                publish.assert_called_once_with("ready")
                self.assertEqual(record["boot"],"new")

    def test_rejected_load_preserves_web_allowlist(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"tests") as tmp:
            hosts=Path(tmp)/"run"/"hosts.json"
            hosts.parent.mkdir()
            hosts.write_text('["127.0.0.1:8443"]')
            with patch("proxy_config.HOSTS",hosts), patch("https_config.render",return_value=("new",8443,"")), patch("proxy_config.adapt",return_value={"id":1}), patch("proxy_config.admin",side_effect=OSError()):
                with self.assertRaises(StorageError):
                    proxy.sync(["10.0.0.5"],{"id":0})
                self.assertEqual(json.loads(hosts.read_bytes()),["127.0.0.1:8443"])
