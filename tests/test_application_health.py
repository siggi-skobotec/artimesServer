# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Only synthetic measurements, responses and storage identities."""
from datetime import datetime
import json
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

SRC = Path(__file__).resolve().parents[1]/"src"
sys.path.insert(0,str(SRC))
from bottle import SimpleTemplate
import cli
import backup_health
import data_backup
import health
import probes
from resources import Resources, aggregate, measure


def sample():
    controller = Mock(records={"nextcloud":dict(installed=True, desired=True, configured=True),
                               "restic":dict(installed=True, repository="sim",schedule=dict(start="02:15",interval=1))},
                      lock=threading.RLock(), backup_started=None)
    controller.manager.state={"pools":[]}
    controller.manager.busy.return_value = False
    monitor = health.Monitor(controller)
    for k in health.MESSAGES:
        monitor.cache.observe(k, {}, 123)
    monitor.cache.rows["db_size"]["metrics"] = dict(estimated_bytes=987654321)
    monitor.cache.rows["size"]["metrics"] = dict(physical_bytes=1024**4)
    monitor.cache.rows["logs"]["metrics"] = dict(errors_24h=0)
    monitor.cache.rows["capacity"]["metrics"] = dict(used_bytes=62*10**9, total_bytes=100*10**9,free_bytes=38*10**9)
    record = controller.records["restic"]
    record.update(success="2026-12-19T15:00:00Z",bytes=1024**4,history=[dict(status="success",
        started="2026-12-19T14:12:00Z",duration_seconds=2880,interval_seconds=3600,data_added_packed=10**8)])
    monitor.cache.diagnose("duration","warning","Zeitbudget zu 80 % genutzt.","backupserver")
    return monitor


class Model(unittest.TestCase):
    def test_independent_states(self):
        monitor = sample()
        for level in ("warning","error"):
            monitor.cache.diagnose("test",level,"test","nextcloud")
            self.assertEqual(monitor.snapshot()["applications"]["nextcloud"]["operational_state"],"ready")
        for key in ("db","redis","office"):
            for count in (1,2):
                monitor.cache.observe(key, {}, 3, probes.Fault("Timeout"))
                state = monitor.snapshot()["applications"]
                app = "office" if key=="office" else "nextcloud"
                self.assertEqual(state[app]["operational_state"],"unknown" if count==1 else "not_ready")
                if key=="office":
                    self.assertEqual(state["nextcloud"]["operational_state"],"ready")
            monitor.cache.observe(key, {}, 1)
            self.assertFalse(monitor.cache.events[key]["active"])
            self.assertTrue(monitor.cache.events[key]["resolved_at"])
            self.assertEqual(monitor.cache.app(app)["operational_state"],"ready")

    def test_office_explains_inherited_status_and_database_keeps_own_state(self):
        monitor = sample()
        for _ in range(2):
            monitor.cache.observe("redis", {}, 5, probes.Fault("Redis-Test fehlgeschlagen"))
        data = monitor.snapshot()
        office = data["applications"]["office"]
        self.assertEqual(office["operational_state"],"not_ready")
        self.assertEqual(office["dependency"]["components"],["redis"])
        self.assertEqual(office["components"]["office"]["state"],"ready")
        self.assertEqual(office["counts"]["fatal"],0)
        template = SimpleTemplate(name="applications.tpl", lookup=[str(SRC)])
        def render(view):
            return template.render(assets="/static",csrf="test",view=view,apps=data["applications"],
                                   engine=data["engine"],size=str)
        for view in ("overview","fragment","office"):
            self.assertIn("Office benötigt",render(view))
            self.assertIn("fehlgeschlagen · Redis",render(view))
        self.assertNotIn("Redis-Test fehlgeschlagen",render("mariadb"))
        self.assertIn("✓ Betriebsbereit",render("mariadb"))
        self.assertIn("Redis-Test fehlgeschlagen",render("redis"))
        monitor.cache.observe("redis", {"pong":True}, 1)
        self.assertNotIn("dependency",monitor.snapshot()["applications"]["office"])

    def test_lifecycle_and_stale(self):
        monitor = sample()
        nc = monitor.controller.records["nextcloud"]
        for operation,expected in [("update","maintenance"),("install","initializing")]:
            nc.update(operation=operation)
            self.assertEqual(monitor.snapshot()["applications"]["nextcloud"]["operational_state"],expected)
        nc.update(operation="",desired=False)
        self.assertEqual(monitor.snapshot()["applications"]["nextcloud"]["operational_state"],"disabled")
        monitor.cache.rows["db"]["tick"] -= 3600
        self.assertEqual(monitor.cache.app("nextcloud")["operational_state"],"unknown")

    def test_exception_isolation(self):
        monitor = sample()
        with patch.object(monitor,"probe",side_effect=RuntimeError("secret")):
            monitor.worker("office",{},None,None,{})
        result = monitor.snapshot()
        self.assertNotIn("secret",json.dumps(result))
        self.assertEqual(result["applications"]["nextcloud"]["operational_state"],"ready")

    def test_overview_and_details(self):
        template = SimpleTemplate(name="applications.tpl", lookup=[str(SRC)])
        monitor = sample()
        monitor.cache.diagnose("test","error","<script>test</script>","office")
        data = monitor.snapshot()
        def render(view):
            return template.render(assets="/static",csrf="test",view=view,apps=data["applications"],
                                   engine=data["engine"],size=str)
        html = render("overview")
        for forbidden in ('type="password"', "987654321", "123 ms","<script>test", "3 von 3"):
            self.assertNotIn(forbidden,html)
        self.assertIn("3 betriebsbereit",html)
        self.assertIn("1 Warnung",html)
        for page in ("office","mariadb","nextcloud","redis","history","dumps","backupserver","catalog"):
            self.assertIn("<h1>",render(page))
        self.assertIn("987.654",render("mariadb"))
        self.assertNotIn("987.654",render("nextcloud"))


class Providers(unittest.TestCase):
    def test_status(self):
        body=dict(installed=True,maintenance=False,needsDbUpgrade=False,version="35")
        self.assertEqual(probes.status(json.dumps(body))["version"],"35")
        for raw in ("<html>","bad","{}",'{"installed":"true"}'):
            with self.assertRaises((ValueError, KeyError)):
                probes.status(raw)
        for field,level in (("installed","info"),("maintenance","error"),("needsDbUpgrade","fatal")):
            with self.assertRaises(probes.Fault) as caught:
                probes.status(json.dumps(dict(body,**{field:not body[field]})))
            self.assertEqual(caught.exception.severity,level)

    def test_status_http_tls_failures(self):
        cloud = probes.Cloud()
        for reply in (dict(code=500),dict(code=0,tls=True)):
            with patch.object(cloud,"call",return_value=reply), self.assertRaises((ValueError,probes.Fault)):
                cloud.http("fixture","https://cloud.example.org/status.php")

    def test_stats(self):
        prev = dict(up=1,x=5)
        for now in (dict(up=0,x=9),dict(up=2,x=3),dict(up=2)):
            self.assertFalse(probes.deltas(now,prev,"up",["x"]))
        self.assertEqual(probes.deltas(dict(up=2,x=7),prev,"up",["x"]),{"x":2})

    def test_redis_image_host_formats_offline(self):
        # Exercise the actual PHP entrypoint without extensions, network or
        # production configuration. The fake accepts only a bare service name.
        php = os.environ.get("TEST_PHP") or shutil.which("php")
        if not php:
            self.skipTest("PHP CLI unavailable")
        fixture = """<?php
        $CONFIG = ["redis"=>["host"=>getenv("TEST_HOST"),"password"=>"fixture"]];
        class Redis {
            const OPT_READ_TIMEOUT=1;
            function connect($host,$port,$timeout) {
                if ($host!=="redis" || $port!==6379) throw new Exception();
            }
            function setOption(...$args) {}
            function auth($pw) {return $pw==="fixture";}
            function ping() {return true;}
            function info() {return ["connected_clients"=>2];}
            function set($key,$value,$opts) {$this->value=$value;return true;}
            public $value;
            function get($key) {return $this->value;}
            function eval($script,$args,$keys) {return 1;}
        }
        """
        with TemporaryDirectory(dir=SRC.parent/"tests") as root:
            config = Path(root)/"config"
            config.mkdir()
            (config/"config.php").write_text(fixture,encoding="utf-8")
            for host in ("redis","tcp://redis","tcp://redis.invalid","redis@other",""):
                for mode,field in (("redis","pong"),("redis_write","verified"),("redis_stats","connected_clients")):
                    with self.subTest(host=host,mode=mode):
                        env=dict(os.environ,TEST_HOST=host,ARTIMES_PROBE=mode,ARTIMES_URL="")
                        raw=subprocess.check_output([php,"-n",str(SRC/"health.php")],cwd=root,env=env,timeout=5)
                        result=json.loads(raw)
                        if host in ("redis","tcp://redis"):
                            self.assertTrue(result[field])
                        else:
                            self.assertEqual(result,{"configuration_error":True})

    def test_unmanaged_redis_host_has_specific_diagnosis(self):
        c = probes.Cloud()
        for key in ("redis","redis_write","redis_stats"):
            with patch.object(c,"call",return_value={"configuration_error":True}), self.assertRaises(probes.Fault) as caught:
                c.check(key,dict(domain="cloud.example.org",owner="test"),{},{"cloud":("test","running")})
            self.assertIn("tcp://redis",caught.exception.message)

    def test_redis_and_sql_reject_negative_result(self):
        c = probes.Cloud()
        for key in ("redis","redis_write","db","data"):
            with patch.object(c,"call",return_value={}), self.assertRaises(ValueError):
                c.check(key,dict(domain="cloud.example.org",owner="test"),{},{"cloud":("test","running")})

    def test_office_checks_the_return_path_without_opening_a_document(self):
        cloud = probes.Cloud()
        result = dict(enabled=True, internal=True, public=True, callback=True, allowlist=True)
        args = ("integration", dict(domain="cloud.example.org", owner="test"), {}, {"cloud":("test","running")})
        with patch.object(cloud, "call", return_value=result) as call:
            self.assertEqual(cloud.check(*args), result)
            self.assertEqual(call.call_args.kwargs["CALLBACK"], "http://cloud")
            self.assertEqual(call.call_args.kwargs["OFFICE_IP"], "172.30.221.3")
            call.return_value = dict(result, internal_http=False)
            with self.assertRaises(probes.Fault) as caught:
                cloud.check(*args)
            self.assertIn("overwritecondaddr", caught.exception.message)
            for key, message in (("callback", "Rückrufadresse"), ("allowlist", "Freigabeliste")):
                call.return_value = dict(result, **{key:False})
                cache = health.Observations()
                cache.observe("integration", cloud.check(*args), 15)
                event = cache.events["office_"+key]
                self.assertIn(message, event["message"])
                self.assertEqual(event["severity"], "warning")
                cache.observe("integration", result, 15)
                self.assertFalse(event["active"])

    def test_office(self):
        xml = '<wopi-discovery><action urlsrc="https://office/browser/"/></wopi-discovery>'
        caps = '{"productVersion":"test"}'
        self.assertEqual(probes.office("collabora",xml,caps,["office"])["version"],"test")
        for body,details in ((xml,"{}"),(xml,"html"),("<!DOCTYPE a>"+xml,caps),("<other/>",caps)):
            with self.assertRaises(ValueError):
                probes.office("collabora",body,details,["office"])
        self.assertTrue(probes.office("eurooffice","true"))
        with self.assertRaises(ValueError):
            probes.office("eurooffice","false")
        self.assertIsNone(probes.euro_integration(None,False))
        for code in (0,1):
            self.assertEqual(probes.euro_integration(lambda *_:code,True),code==0)


class Backup(unittest.TestCase):
    def test_budget(self):
        for seconds,expected in [(0,None),(2699,None),(2700,"warning"),(2880,"warning"),
                                 (3600,"warning"),(3601,"error")]:
            self.assertEqual(backup_health.duration_level(seconds,3600),expected)
            monitor = sample()
            row = monitor.controller.records["restic"]
            row["history"][0]["duration_seconds"]=seconds
            monitor.budget(row,{})
            self.assertEqual(monitor.cache.app("backupserver")["operational_state"],"ready")

    def test_interruption_partial_and_rates(self):
        for interrupted in (True,False):
            record = {}
            backup_health.start(record,"backup_now",{},datetime.now())
            record["current_run"].update(total_bytes_processed=3000000,data_added_packed=1000000,exit_code=3)
            record.update(error="failed")
            backup_health.finish(record,2,interrupted=interrupted)
            result=record["history"][0]
            self.assertEqual(result["status"],"interrupted" if interrupted else "partial")
            self.assertEqual(result["packed_MB_s"],.5)
            self.assertEqual(result["logical_MB_s"],1.5)

    def test_missing_disk_is_immediately_fatal(self):
        monitor = sample()
        with patch("backup_health.capacity",side_effect=FileNotFoundError()):
            monitor.worker("capacity",{},None,None,{})
        self.assertEqual(monitor.cache.app("backupserver")["operational_state"],"not_ready")
        self.assertFalse(monitor.cache.rows["capacity"]["metrics"])


class History(unittest.TestCase):
    def test_counters_and_independent_medians(self):
        values=measure((0,)*8,(20,0,20,40,10,5,0,5),dict(MemTotal=100,MemAvailable=29))
        self.assertEqual((values["cpu"],values["ram"],values["iowait"]),(50,71,10))
        self.assertIsNone(measure(None,(0,)*8,{})["cpu"])
        tracker=Resources(None)
        for second in range(300):
            # A median of short medians would be zero here.
            used = 0 if second<165 and second%15<8 else 100
            tracker.sample(second,second,(0,)*8,dict(MemTotal=100,MemAvailable=100-used))
        self.assertEqual(tracker.history[300][-1]["ram"]["median"],100)
        self.assertEqual(tracker.history[15][0]["ram"]["median"],0)
        self.assertEqual(len(tracker.history[15]),20)

    def test_full_rings_gaps_and_clock_step(self):
        tracker=Resources(None)
        for second in range(86700):
            tracker.sample(second,100000-second,(second,)*8,dict(MemTotal=100,MemAvailable=75))
        self.assertEqual([len(tracker.raw),len(tracker.history[15]),len(tracker.history[300])],[300,240,288])
        tracker.sample(86714,200000,(86714,)*8,dict(MemTotal=100,MemAvailable=75))
        self.assertEqual(tracker.history[15][-1]["ram"]["count"],1)
        self.assertNotIn("cpu",tracker.history[15][-1])
        with patch("resources.time.monotonic",return_value=86719):
            self.assertFalse(tracker.snapshot()["current"])

    def test_persistence_restart_and_foreign_file(self):
        with TemporaryDirectory() as work:
            path = Path(work)/"history.json"
            tracker = Resources(None)
            end = int(time.monotonic())//15*15-1
            tracker.sample(end,time.time()-30,(0,)*8,dict(MemTotal=100,MemAvailable=80))
            tracker.store_file(path,False)
            new = Resources(None)
            new.store_file(path,True)
            self.assertEqual(new.history[15][0]["ram"]["median"],20)
            self.assertFalse(new.snapshot()["current"])
            path.write_text("{}")
            with self.assertRaises(ValueError):
                new.store_file(path,False)
            self.assertEqual(path.read_text(),"{}")


class Monitoring(unittest.TestCase):
    def test_backup_failed_target_and_recovery(self):
        monitor = sample()
        for error in (PermissionError(),dict(free_bytes=0)):
            with patch("backup_health.capacity",side_effect=[error,dict(free_bytes=123)]):
                monitor.worker("capacity",{},None,None,{})
                self.assertEqual(monitor.cache.app("backupserver")["counts"]["fatal"],1)
                monitor.worker("capacity",{},None,None,{})
                self.assertEqual(monitor.cache.app("backupserver")["operational_state"],"ready")

    def test_running_budget_and_io(self):
        monitor=sample()
        monitor.controller.backup_started=time.monotonic()-3610
        record=monitor.controller.records["restic"]
        record["current_run"]=dict(interval_seconds=3600,action="backup_now")
        monitor.budget(record,{})
        app=monitor.snapshot()["applications"]["backupserver"]
        self.assertGreater(app["metrics"]["interval_utilization_percent"],100)
        self.assertEqual(app["operational_state"],"ready")
        self.assertEqual(monitor.cache.events["backup_duration"]["severity"],"error")
        changes={("read","a"):4000000,("write","b"):8000000}
        self.assertEqual(backup_health.io_rates(dict.fromkeys(changes,0),changes,2),dict(read_MB_s=2,write_MB_s=4))
        self.assertFalse(backup_health.io_rates(changes,{},2))

    def test_size_unavailable_cannot_block_recovery(self):
        monitor = sample()
        with patch.object(monitor,"probe",side_effect=probes.Fault("Cloud unavailable")):
            for _ in range(2):
                monitor.worker("size",{},None,None,{})
        app = monitor.snapshot()["applications"]["nextcloud"]
        self.assertEqual(app["operational_state"],"ready")
        self.assertEqual(app["counts"]["warning"],1)

    def test_engine_does_not_activate_docker(self):
        monitor=sample()
        with patch("docker_host.active",return_value=False),patch("probes.containers") as containers:
            monitor.worker("engine",{},None,None,{})
            containers.assert_not_called()

    def test_incomplete_statistics_and_cron(self):
        monitor=sample()
        monitor.cache.observe("redis_stats",dict(maxmemory=12,used_memory=None),0)
        monitor.cache.observe("cron",dict(delayed=True,lastcron=None),1)
        self.assertEqual(monitor.cache.app("nextcloud")["counts"]["warning"],1)
        monitor.cache.observe("cron",dict(delayed=False),1)
        self.assertFalse(monitor.cache.events["cron_delay"]["active"])

    def test_cli_json(self):
        report=sample().snapshot()
        for args in (["applications","list"],["applications","status","office"],["system","metrics"]):
            with patch.object(cli.os,"geteuid",return_value=0,create=True), patch.object(sys,"argv",["ctl",*args]), patch("cli.storage_call",return_value=report), patch("builtins.print") as output:
                self.assertEqual(cli.main(),0)
                data=json.loads(output.call_args.args[0])
                self.assertTrue(data)
