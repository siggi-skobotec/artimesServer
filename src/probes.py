# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Fixed service probes. Only allowlisted observations leave the daemon."""

from collections import Counter
from datetime import datetime, timezone
import json
import re
import time
from urllib.parse import urlsplit
from xml.etree import ElementTree

from docker_host import run
from https_config import domain_name
from packages_host import DOCKER, HERE


class Fault(Exception):
    """Only constant user-facing messages are allowed in diagnostics."""

    def __init__(self, message, severity="fatal", immediate=False):
        self.message, self.severity, self.immediate = message, severity, immediate


def status(body):
    data = json.loads(body)
    for key in ("installed", "maintenance", "needsDbUpgrade"):
        if type(data[key]) is not bool:
            raise ValueError()
    if not data["installed"]:
        raise Fault("Einrichtung noch nicht abgeschlossen.", "info", True)
    if data["maintenance"]:
        raise Fault("Unerwarteter Wartungsmodus.", "error", True)
    if data["needsDbUpgrade"]:
        raise Fault("Datenbankupgrade erforderlich.", immediate=True)
    if not isinstance(data.get("version"), str) or not data["version"]:
        raise ValueError()
    return dict(version=data["version"][:48])


def office(product, body, capabilities=None, hosts=()):
    if product == "eurooffice":
        if body.strip() != "true":
            raise ValueError()
        return dict(product="EuroOffice")
    # Reject DTDs/entities before parsing. Never load external resources.
    if len(body) > 1048576 or "<!" in re.sub(r"<!--.*?-->", "", body, flags=re.S):
        raise ValueError()
    root = ElementTree.fromstring(body)
    if root.tag != "wopi-discovery":
        raise ValueError()
    urls = [urlsplit(a.get("urlsrc", "")) for a in root.iter("action") if a.get("urlsrc")]
    if not urls or any(u.scheme not in ("http", "https") or u.hostname not in hosts for u in urls):
        raise ValueError()
    data = json.loads(capabilities)
    if not isinstance(data, dict) or not any(k in data for k in ("productName", "productVersion", "convert-to", "hasMobileSupport")):
        raise ValueError()
    return dict(product="Collabora Online", version=str(data.get("productVersion") or "–")[:48])


def euro_integration(check, supported):
    # Test adapter only. Enable against a live package only after the command
    # has been verified as read-only for that specific version.
    if not supported:
        return None
    return check("eurooffice:documentserver", "--check") == 0


def deltas(current, previous, uptime, keys):
    if current.get(uptime) is None or previous.get(uptime) is None or int(current[uptime]) < int(previous[uptime]):
        return {}
    result = {}
    for key in keys:
        if previous.get(key) is not None and current.get(key) is not None:
            difference = int(current[key])-int(previous[key])
            if difference >= 0:
                result[key] = difference
    return result


def containers(owner):
    # Filter by both project and ownership nonce. Execute only by full immutable
    # container ID, never by an untrusted name or a browser-provided argument.
    raw = run(*DOCKER, "ps", "-a", "--no-trunc", "--filter", "label=com.docker.compose.project=artimes-nextcloud",
              "--format", '{{.ID}} {{.Label "com.docker.compose.service"}} {{.Label "artimes.owner"}} {{.State}}', timeout=6)
    result = {}
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) != 4 or fields[2] != owner or not re.fullmatch("[a-f0-9]{64}", fields[0]):
            continue
        if fields[1] in result:
            raise ValueError()
        result[fields[1]] = (fields[0], fields[3])
    return result


class Cloud:
    def __init__(self):
        self.counters = {}
        self.log_cursor = {}
        self.events = Counter()
        self.partial = False
        self.db_cursor = {}
        self.db_events = Counter()

    def call(self, identity, mode, url="", **settings):
        args = [*DOCKER, "exec", "-i", "-u", "www-data", "-w", "/var/www/html"]
        for key, value in dict(PROBE=mode, URL=url, **settings).items():
            args.extend(["-e", "ARTIMES_"+key+"="+str(value)])
        raw = run(*args, identity, "php", stdin=(HERE/"health.php").read_text(),
                  timeout=200 if mode == "size" else 10)
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError()
        return value

    def http(self, identity, url):
        response = self.call(identity, "http", url)
        if response.get("tls"):
            raise Fault("TLS-Zertifikat oder Hostname ungültig.", "error")
        if response["code"] != 200:
            raise ValueError()
        return response["body"]

    def db_logs(self, identity):
        # Log drivers can rotate; retain the timestamp cursor per container.
        # Count categories only, never expose raw SQL, addresses or log lines.
        since = self.db_cursor.get(identity, "24h")
        logs = run(*DOCKER, "logs", "--timestamps", "--since", since, "--tail", "2000",
                   identity, timeout=8, include_stderr=True)
        for line in sorted(logs.splitlines()):
            stamp, _, message = line.partition(" ")
            if not stamp.endswith("Z") or (since != "24h" and stamp <= since):
                continue
            self.db_cursor = {identity: stamp}
            if re.search(r"\[(ERROR|Warning|FATAL)\]", message, re.I):
                self.db_events[int(datetime.fromisoformat(stamp).timestamp())] += 1
        self.db_events = Counter({k:v for k,v in self.db_events.items() if k >= time.time()-86400})
        return dict(events_24h=sum(self.db_events.values()), limited=len(logs.splitlines()) >= 2000)

    def check(self, key, record, spec, services):
        name = domain_name(record["domain"])
        if not name or not record.get("owner"):
            raise ValueError()
        if key == "db_logs":
            return self.db_logs(services["db"][0])
        identity, state = services["cloud"]
        if state != "running":
            raise Fault("Nextcloud-Dienst läuft nicht.")
        public = "https://" + name
        internal = "http://cloud"
        office_url = "http://office:9980"
        if key in ("cloud","public"):
            base = public if key == "public" else internal
            return status(self.http(identity, base+"/status.php"))
        if key in ("office","office_public"):
            product = spec["images"]["office"].split(":")[0]
            if product != "docker.io/collabora/code":
                raise Fault("Office-Variante nicht unterstützt.", "info")
            base = public if key == "office_public" else office_url
            return office("collabora", self.http(identity, base+"/hosting/discovery"),
                          self.http(identity, base+"/hosting/capabilities"), (name,"office"))
        if key == "integration":
            from nextcloud import STATIC
            result = self.call(identity, key, OFFICE=office_url, PUBLIC=public,
                               CALLBACK=internal, OFFICE_IP=STATIC["office"])
            if result.get("callback") and result.get("internal_http") is False:
                raise Fault("Nextcloud erzwingt HTTPS für interne Office-Einstellungen. overwritecondaddr prüfen.")
            if not all(result.get(field) is True for field in ("internal","public","enabled")):
                raise Fault("Office-App oder WOPI-Adressen prüfen.")
            return result
        if key == "logs":
            data = self.call(identity, key, **self.log_cursor)
            self.log_cursor = dict(OFFSET=data["offset"], INODE=data["inode"])
            self.partial |= data["partial"]
            self.events.update(data["events"])
            self.events = Counter({k:v for k,v in self.events.items() if k >= time.time()-86400})
            return dict(errors_24h=sum(self.events.values()), limited=self.partial)
        result = self.call(identity, key)
        if key.startswith("redis") and result.get("configuration_error"):
            raise Fault("Redis-Prüfung gesperrt. Als Host wird redis oder tcp://redis erwartet.")
        expected = {"db":"sql","redis":"pong","redis_write":"verified","data":"writable"}
        if key in expected and result.get(expected[key]) is not True:
            raise ValueError()
        if key == "cron":
            if services.get("cron", ("",""))[1] != "running":
                raise Fault("Cron-Dienst läuft nicht.")
            result["delayed"] = not result.get("lastcron") or time.time()-result["lastcron"] > 900
            if result.get("lastcron"):
                result["lastcron"] = datetime.fromtimestamp(result["lastcron"],timezone.utc).isoformat()
        if key in ("db_stats","redis_stats"):
            uptime = "Uptime" if key == "db_stats" else "uptime_in_seconds"
            counts = ("Slow_queries","Innodb_deadlocks","Aborted_connects","Questions","Connections",
                      "Innodb_buffer_pool_reads","Innodb_buffer_pool_read_requests",
                      "evicted_keys","rejected_connections","keyspace_hits","keyspace_misses")
            changes = deltas(result, self.counters.get(key, {}), uptime, counts)
            self.counters[key] = result.copy()
            result["delta"] = changes
            reads = changes.get("Innodb_buffer_pool_read_requests")
            if reads and "Innodb_buffer_pool_reads" in changes:
                result["hit_percent"] = 100*(1-changes["Innodb_buffer_pool_reads"]/reads)
        return result
