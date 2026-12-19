# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Shared infrastructure observations. Never couple public DNS to LAN recovery."""

from copy import deepcopy
import json
import logging
import os
import stat
from pathlib import Path
import ssl
import subprocess
import threading
import time

import ddns
import https_config as https
import proxy_config as proxy

INTERVALS = dict(network=15, local=30, public=ddns.POLL_SECONDS, renewal=300, cooldown=300)
CA = Path("/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt")
INTERFACES = Path("/etc/artimes/management-interfaces")
DNS_STATES = dict(current="Aktuell", pending="Aktualisierung läuft", warning="Verzögert",
                  error="Fehler", disabled="Nicht konfiguriert", unknown="Unbekannt")


def query(options, timeout=14, *, preview=False, lookup=False):
    # The daemon has no IP sockets. A disposable systemd user receives
    # only public information on stdin, never the CA directory or credentials.
    command = ["systemd-run", "--quiet", "--wait", "--pipe", "--collect",
               "-p", "DynamicUser=yes", "-p", "NoNewPrivileges=yes",
               "-p", "PrivateTmp=yes", "-p", "PrivateDevices=yes",
               "-p", "ProtectSystem=strict", "-p", "ProtectHome=yes",
               "-p", "CapabilityBoundingSet=", "-p", f"RuntimeMaxSec={timeout}s",
               "/usr/bin/python3"]
    if preview or lookup:
        mode = "--lookup" if lookup else "--preview"
        command.extend(["-EsB", str(Path(__file__).with_name("ddns.py")), mode])
    else:
        command.extend(["-IB", str(Path(__file__).with_name("network_probe.py"))])
    output = subprocess.run(command, input=json.dumps(options).encode(), timeout=timeout+3,
                            capture_output=True, check=True)
    return json.loads(output.stdout)


def local_probe(names, domain):
    _, port, management = https.render(names)
    try:
        # Re-encode just the public PEM block, excluding any appended content.
        fd = os.open(CA, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd,"rb") as source:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError()
            pem = source.read(65536).decode("ascii")
        ca = ssl.DER_cert_to_PEM_cert(ssl.PEM_cert_to_DER_cert(pem))
    except (OSError, ValueError):
        ca = ""
    return query(dict(names=names, domain=domain, port=port, management=management, ca=ca))["paths"]


def service():
    result = subprocess.run(["systemctl", "show", "caddy.service", "-p", "ActiveState",
                             "-p", "MainPID", "-p", "ActiveEnterTimestampMonotonic"],
                            capture_output=True, timeout=4, text=True, check=True)
    fields = dict(line.split("=",1) for line in result.stdout.splitlines())
    since = int(fields.get("ActiveEnterTimestampMonotonic") or 0)
    active = fields["ActiveState"] == "active" and int(fields["MainPID"]) > 0
    return dict(service=fields["ActiveState"], process=active,
                uptime=int(time.monotonic()-since/1e6) if active and since else None)


def renewal_error():
    # Keep raw journal messages (which may contain secrets) out of status.
    # This is recent evidence only, not a prediction of certificate expiry.
    try:
        log = subprocess.run(["journalctl","-u","caddy.service","--since","5 minutes ago",
                              "-n","250","--no-pager","-o","cat"], capture_output=True,
                             text=True,errors="replace",check=True,timeout=3)
    except (OSError,subprocess.SubprocessError):
        return None
    return any("tls.renew" in line and '"level":"error"' in line for line in log.stdout.splitlines())


def public_state(data, paths):
    # A working IPv6 connection cannot mask an IPv4 outage. Split DNS
    # remains visible in the separate local and recursive answer sets.
    families = data.get("families") or [k for k,v in data.get("answers",{}).items() if v]
    if not data.get("domain"):
        return "Nicht konfiguriert"
    if not data.get("published"):
        return "Veröffentlichung ausstehend"
    if "answers" not in data:
        return "Unbekannt"
    if not families:
        return "DNS fehlt"
    for kind in families:
        addresses = data["answers"].get(kind, [])
        if not addresses or not all(paths.get(kind+" "+ip,{}).get("ok") for ip in addresses):
            return "Gestört"
    return "Erreichbar"


def evaluate(data):
    """Report each failure in its own scope, separately from availability."""
    paths, warnings = data.get("paths", {}), []
    names = data.get("names", [])
    local = [paths.get(n,{}) for n in names]
    ready = bool(data.get("links") and local and all(r.get("ok") for r in local))
    def issue(level, code, message):
        warnings.append(dict(severity=level, code=code, message=message))

    if not data.get("links"):
        issue("warning","LAN","Keine nutzbare LAN-Adresse erkannt.")
    if data.get("scan_error"):
        issue("warning","SCAN","Adressabfrage fehlgeschlagen. Letzte Konfiguration bleibt erhalten.")
    if not data.get("admin"):
        issue("error","ADMIN","Caddy-Admin-Socket nicht erreichbar.")
    if data.get("sync_error"):
        issue("error","SYNC","HTTPS-Konfiguration konnte nicht bestätigt werden.")
    if data.get("probe_error"):
        issue("warning","PROBE","Lokale Prüfung nicht verfügbar.")
    if not data.get("process"):
        issue("fatal","SERVICE","Caddy läuft nicht.")
        ready = False
    for target, row in paths.items():
        if not row.get("ok"):
            issue("fatal" if target in names else "error", "HTTPS_"+target, target+" · "+row["error"])
        elif row.get("soon"):
            issue("warning","EXPIRY_"+target, target+" · Öffentliches Zertifikat läuft bald ab.")
    if data.get("probe_error") or data.get("scan_error"):
        ready = False
    data["ready"] = ready
    data["web"] = paths.get("127.0.0.1",{}).get("ok")
    data["tls"] = all(r.get("tls") for r in local) if local else None
    data["public"] = public_state(data,paths)
    if data.get("domain") and data["public"] in ("DNS fehlt","Veröffentlichung ausstehend"):
        issue("error","DOMAIN","Nextcloud über Domain · "+data["public"])
    if data["public"] == "Gestört":
        for kind in data.get("families",[]):
            if not data.get("answers",{}).get(kind):
                issue("error","NO_"+kind,kind+" · Keine lokale DNS-Antwort für Nextcloud.")
    if data.get("renewal_error"):
        issue("warning","RENEW","Caddy meldet eine fehlgeschlagene Zertifikatserneuerung. Journal prüfen.")
    if data.get("public_error"):
        issue("warning","RESOLVER","Domainprüfung nicht verfügbar.")
    if data.get("internal") == "not_ready":
        issue("error","INTERNAL","Nextcloud intern nicht erreichbar.")
    states = []
    for kind,row in data.get("records",{}).items():
        state = row.get("state","unknown")
        states.append(state)
        if state not in ("current","disabled"):
            level = {"pending":"info","error":"error"}.get(state,"warning")
            issue(level, "DNS_"+kind, kind+" · "+row["message"])
    state = next((k for k in ("error","warning","pending","unknown","current") if k in states),"disabled")
    if data.get("dns_stale"):
        state = "unknown"
        issue("warning","DDNS","Kein aktueller DynDNS-Prüfstand.")
    data["dns"] = DNS_STATES[state]
    data["diagnostics"] = warnings
    data["counts"] = {level:sum(r["severity"]==level for r in warnings) for level in ("warning","error","fatal")}
    data["external"] = "Nicht geprüft"


class Network:
    def __init__(self, api):
        self.api = api
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.data = dict(schema_version=1,paths={}, history=[], attempts=0)
        self.cached = {}
        self.previous = None
        self.good = None
        self.last_local = self.last_public = self.next_recovery = 0
        self.failures = 0
        self.public_worker = None
        self.public_result = None
        self.ddns_worker = None
        self.last_tick = None
        self.next_preview = 0
        self.next_ddns = 0
        self.observation = None
        self.last_renewal = None

    def snapshot(self):
        with self.lock:
            result = deepcopy(self.cached)
            if result and time.monotonic()-self.last_tick > 75:
                result.update(ready=False, stale=True, web=None, tls=None, public="Unbekannt", dns="Unbekannt")
            return result

    def event(self, message):
        self.data["history"] = ([dict(at=proxy.stamp(),message=message)] + self.data["history"])[:40]
        logging.info("Netzwerk · %s",message)

    def publish(self):
        self.data["checked_at"] = proxy.stamp()
        evaluate(self.data)
        old = {r["code"]:r for r in self.cached.get("diagnostics",[])}
        for issue in self.data["diagnostics"]:
            if old.pop(issue["code"],None) != issue:
                self.event(issue["message"])
        for code in old:
            self.event("Behoben · "+code)
        with self.lock:
            self.cached = deepcopy({k:v for k,v in self.data.items() if k not in ("local_paths","public_paths")})
            self.last_tick = time.monotonic()

    def recovery(self, now):
        # Wait for systemd and respect intentional stops. Never restart on
        # DNS, application, web backend or certificate issuance failures.
        self.failures += 1
        d = self.data
        if self.failures < 3 or now < self.next_recovery or d["attempts"] >= 2:
            return
        if d.get("service") not in ("failed","active"):
            return
        self.next_recovery = now + INTERVALS["cooldown"]
        d.update(attempts=d["attempts"]+1, recovery=proxy.stamp())
        self.event("Wiederherstellungsversuch für Caddy")
        with proxy.LOCK:
            subprocess.run(["systemctl","restart","--no-block","caddy.service"],
                           timeout=5, capture_output=True, check=True)

    def reconcile(self, now):
        d = self.data
        d.update(admin=False, process=False)
        d.update(service())
        try:
            current = proxy.admin()
        except Exception:
            previous = d.get("local_paths",{}).get("127.0.0.1",{})
            if d.get("service") == "failed" or previous.get("tls") is False or previous.get("tcp") is False:
                self.recovery(now)
            current = None
        else:
            d["admin"] = True
            self.failures = 0

        try:
            approved = INTERFACES.read_text().split() if INTERFACES.exists() else []
            links = https.discover(approved)
            names = https.names_for(links)
        except (SystemExit, OSError, ValueError):
            self.previous = None
            d["scan_error"] = True
            # Continue checking the last known endpoints during ip failures.
            if not d.get("names"):
                d["names"] = https.base_names()
            if now-self.last_local >= INTERVALS["local"] or not self.last_local:
                self.last_local = now
                d["local_paths"] = local_probe(d["names"],d["domain"])
            return
        d["scan_error"] = False
        # Requiring two equal observations debounces DHCP and IPv6 DAD.
        # Probe the first observation too, but do not mutate a running site.
        stable = self.previous == (links,names)
        self.previous = links,names
        if d.get("links") != links or d.get("names") != names:
            d.update(links=links,names=names,address_change=proxy.stamp())
            self.event("Management-Adressen ermittelt oder geändert")
            self.last_local = self.last_public = 0
        changed = False
        with proxy.LOCK:
            d["port"] = int((https.SETTINGS/"port").read_text())
            if current is not None and stable:
                try:
                    # Re-read inside the publication lock if another worker
                    # has changed a route since this scan began.
                    changed = proxy.sync(names)
                    d["sync_error"] = False
                    d["active_names"] = names
                except Exception:
                    d["sync_error"] = True
            if proxy.LAST != d.get("configuration",{}):
                d["configuration"] = proxy.LAST.copy()
                self.event(proxy.LAST["message"])
                self.last_local = self.last_public = 0
            if changed or not self.last_local or now-self.last_local >= INTERVALS["local"]-0.1:
                self.last_local = now
                try:
                    results = local_probe(names,d["domain"])
                    d["probe_error"] = False
                    d["local_paths"] = results
                    if stable and not d.get("sync_error") and all(results.get(n,{}).get("ok") for n in names):
                        self.good = names
                    elif changed and self.good and self.good != names:
                        # Keep a working listener while a new certificate
                        # becomes available. Always reuse the CURRENT route.
                        if not all(results.get(n,{}).get("ok") for n in names if n in self.good):
                            proxy.sync(self.good)
                            d.update(active_names=self.good, sync_error=True)
                            self.event("Vorherige Management-Adressen wiederhergestellt")
                except Exception:
                    d.update(probe_error=True,local_paths={})

    def remote(self, domain):
        try:
            result = query(dict(domain=domain,public=True), timeout=24)
        except Exception:
            result = None
        self.public_result = (domain,result)

    def application(self, now):
        d = self.data
        monitor = self.api.monitor
        record = monitor.records().get("nextcloud",{}) if monitor else {}
        name = ""
        if record.get("installed") and record.get("desired") and record.get("configured"):
            name = https.domain_name(record.get("domain",""))
        if name != d.get("domain"):
            self.last_local = self.last_public = 0
            d.pop("answers",None)
            d.update(public_paths={},local_paths={},public_error=False)
        d.update(domain=name, published=False, internal="unknown", records={}, families=[],dns_stale=False)
        if name:
            app = monitor.snapshot()["applications"].get("nextcloud",{})
            d["internal"] = app.get("components",{}).get("cloud",{}).get("state","unknown")
            if https.ROUTE.exists():
                d["published"] = https.ROUTE.read_text().startswith("https://"+name+" {")
        if d["published"] != self.cached.get("published"):
            self.last_local = self.last_public = 0
        if self.api.manager:
            status = ddns.control(self.api.manager.directory, {"action":"status"})
            if status["bound"]:
                self.use_observation(status)
                rows = status["result"].get("records",{})
                d.update(records=rows, families=status["families"],dns_stale=status["overdue"] or not rows or not status["active"],
                         dns_domain=status["domain"], dns_checked=status["result"].get("dns_checked") or status["result"].get("checked"))
                for kind,row in rows.items():
                    old = self.cached.get("records",{}).get(kind,{})
                    if row.get("attempt") and row["attempt"] != old.get("attempt"):
                        self.event(kind+" · "+row["message"])
                        self.last_public = 0
            else:
                d["dns_domain"] = ""
        if self.public_worker and self.public_worker.is_alive():
            return
        if self.public_result:
            host, result = self.public_result
            self.public_result = None
            if host == name:
                d.update(public_error=not result, public_paths=(result or {}).get("paths",{}))
                if result:
                    d["answers"] = result["answers"]
                else:
                    d.pop("answers",None)
        if name and (not self.last_public or now-self.last_public >= INTERVALS["public"]-0.1):
            self.last_public = now
            self.public_worker = threading.Thread(target=self.remote,args=(name,),daemon=True)
            self.public_worker.start()

    def use_observation(self, status):
        # Never apply a result from another domain or an older updater run.
        snapshot = self.observation
        if status["active"] and snapshot:
            key, answers, checked = snapshot
            if key == (status["domain"], status["result"].get("epoch")):
                ddns.show_dns(status, answers, checked)

    def lookup(self, follow=False, cached=False):
        """A page view always resolves DNS. The monitor only follows pending changes."""
        with self.api.ddns_lock:
            status = ddns.control(self.api.manager.directory, {"action":"status"})
        if not status["active"]:
            return status
        if follow or cached:
            self.use_observation(status)
            status["following"] = self.waiting(status)
            if cached or not status["following"]:
                return status

        # Do not hold the controller lock while waiting for the resolver.
        key = (status["domain"], status["result"].get("epoch"))
        try:
            answers = query(dict(domain=status["domain"]), timeout=12, lookup=True)
        except (OSError, ValueError, subprocess.SubprocessError):
            answers = {}
        checked = ddns.stamp()
        self.observation = (key, answers, checked)
        ddns.show_dns(status, answers, checked)
        status["following"] = self.waiting(status)
        return status

    @staticmethod
    def waiting(status):
        now = time.time()
        rows = status["result"].get("records", {}).values()
        return any(ddns.awaiting_dns(row, now) for row in rows)

    def recheck(self):
        """One admin action, no browser-provided destination or write authority."""
        from storage import StorageError
        with self.api.ddns_lock:
            status = ddns.control(self.api.manager.directory, {"action":"status"})
            if not status["active"]:
                raise StorageError("[AS-2301] Keine aktive DynDNS-Domain.")
            if time.monotonic() < self.next_preview:
                raise StorageError("[AS-2313] Bitte vor der nächsten Prüfung einige Sekunden warten.")
            self.next_preview = time.monotonic()+15
        try:
            options = dict(domain=status["domain"], families=status["families"])
            result = query(options,timeout=30,preview=True)
        except (OSError,ValueError,subprocess.SubprocessError):
            raise StorageError("[AS-2305] Manuelle DynDNS-Prüfung fehlgeschlagen.") from None
        # The next scheduled check and provider backoff are unaffected.
        self.last_public = 0
        status.update(result=result, overdue=False, preview=True)
        return status

    def dns_tick(self, force):
        # Only the existing systemd unit has provider credentials and IP
        # access. Schedule it separately from both disk work and local TLS.
        try:
            with self.api.ddns_lock:
                # Limit retries even if the worker crashes before persisting
                # its next deadline. Keep manual and address-change checks.
                now = time.monotonic()
                if force or now >= self.next_ddns:
                    action = "check" if force else "tick"
                    if ddns.control(self.api.manager.directory, {"action":action}).get("started"):
                        self.next_ddns = now + ddns.POLL_SECONDS
                        self.observation = None
                        return
            # Reuse the 15-second network clock, even with no browser open.
            self.lookup(follow=True)
        except Exception:
            logging.warning("DynDNS-Prüfung konnte nicht gestartet werden.")

    def tick(self):
        now = time.monotonic()
        try:
            self.application(now)
        except Exception:
            self.data.update(dns_stale=True, public_error=True)
            self.data.setdefault("domain","")
        try:
            self.reconcile(now)
        except Exception:
            self.data.update(sync_error=True,probe_error=True)
        if self.api.manager and (not self.ddns_worker or not self.ddns_worker.is_alive()):
            force = (self.data.get("address_change") != self.cached.get("address_change")
                     or self.data.get("published") and not self.cached.get("published"))
            self.ddns_worker = threading.Thread(target=self.dns_tick,args=(force,),daemon=True)
            self.ddns_worker.start()
        if self.last_renewal is None or now-self.last_renewal >= INTERVALS["renewal"]:
            self.data["renewal_error"] = renewal_error()
            self.last_renewal = now
        self.data["paths"] = {**self.data.get("local_paths",{}), **self.data.get("public_paths",{})}
        self.publish()

    def run(self):
        try:
            self.data["version"] = subprocess.check_output(["caddy","version"],timeout=4,text=True).strip()[:80]
        except Exception:
            self.data["version"] = "Unbekannt"
        while not self.stop.is_set():
            start = time.monotonic()
            try:
                self.tick()
            except Exception:
                logging.warning("Netzwerkprüfung unvollständig.")
            self.stop.wait(max(1, INTERVALS["network"] - (time.monotonic()-start)))
