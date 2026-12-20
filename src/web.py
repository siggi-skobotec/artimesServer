# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Management application behind the local Caddy HTTPS listener."""

from collections import Counter, deque
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import secrets
from threading import RLock
import time

from bottle import Bottle, HTTPError, SimpleTemplate, redirect, request, response
from waitress import serve

import auth
from daemon import status, storage_call
from storage import FLAGS, PROFILES, StorageError, require
from https_config import base_names, domain_name, local_names
from proxy_config import HOSTS
from inventory import HERE, disk_caption, display_key, mounts, walk


def size(value: int | None) -> str:
    """Format byte counts for display while preserving unknown measurements."""
    if value is None:
        return "Unbekannt"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if value < 1024:
            break
        value /= 1024
    return f"{value:.1f} {unit}".replace(".", ",")


def label(value) -> str:
    """Distinguish unavailable fields from valid zero readings."""
    return "Unbekannt" if value is None or value == "" else str(value)


def filesystem_usage(node: dict) -> dict | None:
    """Return measured byte counts and bar widths for one filesystem."""
    # Shared volumes can span several partitions. Their totals belong in the
    # volume section and must not be attributed to each individual member.
    if node.get("fstype") in ("btrfs", "linux_raid_member", "zfs_member", "LVM2_member"):
        return None

    total = node.get("fssize")
    used = node.get("fsused")
    free = node.get("fsavail")
    if not all(isinstance(value, int) for value in (total, used, free)):
        return None
    if total <= 0 or used < 0 or free < 0 or used + free > total:
        return None

    # Some filesystems reserve blocks. Never present those bytes as available.
    other = total - used - free
    widths = {"used": 100 * used / total, "free": 100 * free / total,
              "other": 100 * other / total}
    return dict(used=used, free=free, other=other, widths=widths)


def summary(report: dict) -> dict:
    """Select only fields that ordinary users may see before rendering HTML."""
    return {k: report[k] for k in ("version", "revision", "timestamp", "root")} | {
        "states": [d["health"]["state"] for d in report["disks"]],
        "incomplete": bool(report["issues"])}


def display_disks(report: dict) -> list[dict]:
    """Annotate copies, leaving the daemon's full inventory unchanged."""
    keys = [display_key(disk) for disk in report["disks"]]
    counts = Counter(keys)
    disks = []
    for disk, key in zip(report["disks"], keys):
        # A cloned USB stick may have the same serial or filesystem UUID.
        # Show both instead of applying one preference to multiple devices.
        if counts[key] > 1:
            key = ""
        disks.append(dict(disk, display_key=key))
    return disks


def display_report(report: dict, hidden: set[str]) -> dict:
    """Filter device cards and totals, preserving alarms and shared volume health."""
    visible = []
    excluded = []
    for disk in display_disks(report):
        if disk["display_key"] and disk["display_key"] in hidden:
            excluded.append(disk)
        else:
            visible.append(disk)

    # Preserve discovery order within each group. All physical members of a
    # system volume have already been marked by the inventory daemon.
    visible.sort(key=lambda disk: not disk["system"])

    # Pools with visible members still need their complete health assessment.
    # Do not expose hidden member names in the visible list.
    visible_names = {disk["name"] for disk in visible}
    volumes = []
    for volume in report["volumes"]:
        members = [name for name in volume["members"] if name in visible_names]
        if members:
            volumes.append(dict(volume, members=members))

    alarms = sum(d["health"]["state"] in ("WARNING", "CRITICAL", "FAILED") for d in excluded)
    return dict(report, disks=visible, hidden=excluded, hidden_alarms=alarms, volumes=volumes)


def pool_cards(storage: dict, disks: list) -> list:
    """Join the current storage scan to cached SMART readings for display only."""
    cards = []
    for pool in storage["pools"]:
        members = []
        for saved in pool["members"]:
            # Device names can change on reboot or be reused after hotplug.
            # Require a unique live identity before attaching a sensor value.
            matches = [d for d in storage["disks"] if d["key"] == saved["key"]]
            member = dict(saved, name="Laufwerk " + str(len(members) + 1),
                          health={"state": "UNKNOWN"})
            if len(matches) == 1:
                live = matches[0]
                member["name"] = Path(live["path"]).name
                member["connection"] = live.get("connection")
                readings = [d for d in disks if d["identity"] and
                            d["identity"].strip() == saved["identity"]]
                if len(readings) == 1:
                    disk = readings[0]
                    if disk["path"] == live["path"] and disk["size"] == saved["size"]:
                        member["health"] = disk["health"]
                        member["observed"] = disk["name"]
            elif not matches and not storage.get("scan_error"):
                member["health"] = {"state": "DISCONNECTED"}
            members.append(member)
        cards.append(dict(pool, members=members))
    return cards


def create_app(port: int, fetch=status, *, names=("127.0.0.1", "localhost"),
               host_file=None, preferences=Path("/var/lib/artimes-web/hidden-disks")) -> Bottle:
    """Build an isolated app with shared session state for its worker threads."""
    app = Bottle()
    hosts = {f"{name}:{port}" for name in names}
    # DHCP can finish after the web process starts. Until the daemon has
    # published its first verified list, refresh local interfaces at most
    # once per monitor interval. Never take names from request headers.
    fallback_hosts = hosts
    fallback_until = 0.0
    sessions = {}
    failures = deque()
    lock = RLock()
    # Resolve the shared pool fragment only inside the installed release.
    page = SimpleTemplate(name="dashboard.tpl", lookup=[str(HERE)])

    def hidden_keys() -> set[str]:
        """A new installation starts with every drive visible."""
        try:
            return set(preferences.read_text(encoding="ascii").splitlines())
        except FileNotFoundError:
            return set()

    @app.post("/disks/visibility")
    def visibility():
        """Only authenticated administrators can change the shared display filter."""
        entry = csrf()
        if entry["role"] != "admin":
            raise HTTPError(403)

        key = request.forms.getunicode("disk", "")
        action = request.forms.getunicode("action", "")
        if action not in ("hide", "show"):
            raise HTTPError(409)
        try:
            # Recheck the latest inventory instead of accepting arbitrary keys.
            disks = display_disks(fetch())
            if not key or not any(d["display_key"] == key for d in disks):
                raise HTTPError(409)

            # Serialize concurrent browser changes. Rename within the private
            # state directory so readers only see complete preference files.
            with lock:
                hidden = hidden_keys()
                if action == "hide":
                    hidden.add(key)
                else:
                    hidden.discard(key)
                temporary = preferences.with_suffix(".tmp")
                temporary.write_text("\n".join(sorted(hidden)), encoding="ascii")
                temporary.replace(preferences)
        except (OSError, ValueError):
            raise HTTPError(503)
        redirect("/#disks", 303)

    def same_origin():
        """Require the exact HTTPS origin, including the management port."""
        host = request.environ.get("HTTP_HOST", "").lower()
        return request.get_header("Origin") == "https://" + host

    @app.hook("before_request")
    def guard():
        """Check the configured HTTPS host and restrict POSTs to small same-origin forms."""
        host = request.environ.get("HTTP_HOST", "").lower()
        # Read the atomically replaced, root-owned allowlist. Never derive
        # trust from the request or from forwarded client headers.
        nonlocal fallback_hosts, fallback_until
        allowed = hosts
        if host_file is not None:
            try:
                saved = set(json.loads(host_file.read_bytes()))
                if f"127.0.0.1:{port}" in saved:
                    allowed = saved
            except FileNotFoundError:
                # A published list always wins. Only recover a missing boot
                # list, never override an explicit rejection or unreadable file.
                with lock:
                    now = time.monotonic()
                    if now >= fallback_until:
                        fallback_until = now + 15
                        try:
                            fallback_hosts = hosts | {f"{name}:{port}" for name in local_names()}
                        except (SystemExit, OSError, ValueError):
                            fallback_hosts = hosts
                    allowed = fallback_hosts
            except (OSError,ValueError,TypeError):
                pass
        if host not in allowed or request.environ.get("wsgi.url_scheme") != "https":
            raise HTTPError(400)
        if request.method == "POST":
            if not same_origin():
                raise HTTPError(403)
            if request.content_type.split(";")[0] != "application/x-www-form-urlencoded":
                raise HTTPError(415)
            limit = 65536 if request.path == "/storage" else 4096
            if not 0 < request.content_length <= limit:
                raise HTTPError(413)

    @app.hook("after_request")
    def headers():
        """Keep management data out of caches and restrict embedded content."""
        policy = "no-store"
        if request.environ.get("artimes.immutable") and response.status_code == 200:
            policy = "public, max-age=31536000, immutable"
        response.set_header("Cache-Control", policy)
        response.set_header("X-Content-Type-Options", "nosniff")
        # Browsers send Origin: null for form POSTs under no-referrer.
        # Keep the origin for our own login/logout forms so guard() can
        # verify it, while withholding the referrer from other sites.
        response.set_header("Referrer-Policy", "same-origin")
        response.set_header("Content-Security-Policy",
                            "default-src 'none'; img-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; "
                            "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")

    def current():
        """Expire sessions on timeout or when a password reset changes the stored salt."""
        key = request.get_cookie("__Host-artimes")
        with lock:
            entry = sessions.get(key)
            if not entry:
                return None
            if entry["expires"] <= time.monotonic():
                sessions.pop(key, None)
                return None
            if entry["role"]:
                account = auth.accounts()[entry["role"]]
                if account["salt"] != entry["stamp"]:
                    sessions.pop(key, None)
                    return None
            return entry

    def issue(role=None, stamp=None):
        """Rotate the session and CSRF tokens, limiting anonymous and logged-in sessions."""
        token = secrets.token_urlsafe(32)
        now = time.monotonic()
        entry = dict(role=role, stamp=stamp, csrf=secrets.token_urlsafe(32),
                     expires=now + (1800 if role else 300))
        with lock:
            sessions.pop(request.get_cookie("__Host-artimes"), None)
            for key in list(sessions):
                if sessions[key]["expires"] <= now:
                    del sessions[key]
            if len(sessions) >= 128:
                raise HTTPError(429)
            sessions[token] = entry
        response.set_cookie("__Host-artimes", token, secure=True, httponly=True, samesite="strict", path="/")
        return entry

    def csrf():
        """Bind each form submission to the session that received the form."""
        entry = current()
        value = request.forms.getunicode("csrf", "")
        if not entry:
            raise HTTPError(403)
        if not hmac.compare_digest(entry["csrf"].encode(), value.encode()):
            raise HTTPError(403)
        return entry

    def render(entry, data=None, message=""):
        """Expose only the chosen report and display helpers to the shared template."""
        return page.render(assets=assets, role=entry["role"], csrf=entry["csrf"], report=data, problem=None,
                           message=message, size=size, label=label, walk=walk, mounts=mounts,
                           filesystem_usage=filesystem_usage, disk_caption=disk_caption, flags=FLAGS)

    storage_page = SimpleTemplate(name="storage.tpl", lookup=[str(HERE)])
    docker_page = SimpleTemplate(name="docker.tpl", lookup=[str(HERE)])
    system_page = SimpleTemplate(name="system.tpl", lookup=[str(HERE)])
    network_page = SimpleTemplate(name="ddns.tpl", lookup=[str(HERE)])

    connectivity = SimpleTemplate(name="network.tpl", lookup=[str(HERE)])

    def network_report():
        # A rolling upgrade may briefly supply no data or an older schema.
        # This must not prevent administrators from opening the dashboard.
        try:
            data = storage_call("network")
            if data.get("schema_version") == 1:
                return data
        except (OSError, StorageError, ValueError):
            pass
        return {}

    @app.get("/network")
    @app.get("/network/<view>")
    def connectivity_view(view="details"):
        entry = current()
        if not entry or entry["role"] != "admin":
            raise HTTPError(403)
        if view not in ("summary","details"):
            raise HTTPError(404)
        return connectivity.render(assets=assets, csrf=entry["csrf"], net=network_report(), view=view)

    @app.route("/system", method=["GET", "POST"])
    def system_view():
        """Require an admin session, CSRF and fresh credentials for changes."""
        submitted = request.method == "POST"
        entry = csrf() if submitted else current()
        if not entry or entry["role"] != "admin":
            raise HTTPError(403)
        data = None
        message = ""
        accepted = request.query.get("accepted", "")
        try:
            if submitted:
                action = request.forms.get("action")
                if action not in ("update", "reboot", "leds"):
                    raise HTTPError(400)
                storage_call("system", action=action, password=request.forms.getunicode("password", ""),
                             confirmed=request.forms.get("confirm") == "yes", mode=request.forms.get("mode"),
                             usb=request.forms.get("usb"), order=[request.forms.get("slot" + str(i)) for i in range(6)])
                redirect("/system?accepted=" + action, 303)
            data = storage_call("system", action="status")
        except StorageError as problem:
            message = str(problem)
        except (OSError, ValueError, KeyError):
            message = "[AS-1315] Systemverwaltung nicht erreichbar. Dienst prüfen."
        return system_page.render(assets=assets, csrf=entry["csrf"], data=data,
                                  message=message, accepted=accepted, size=size)

    @app.route("/ddns", method=["GET", "POST"])
    def network_view():
        """Only the fixed cloud host may be managed. Never echo submitted secrets."""
        submitted = request.method == "POST"
        entry = csrf() if submitted else current()
        if not entry or entry["role"] != "admin":
            raise HTTPError(403)
        message = ""
        data = None
        try:
            if submitted and request.forms.get("action") == "recheck":
                data = storage_call("ddns", action="recheck")
            elif submitted:
                fields = {k: request.forms.getunicode(k, "") for k in
                          ("action", "domain", "interval", "login", "token", "password")}
                for kind in ("A", "AAAA"):
                    fields[kind] = request.forms.get(kind) == "yes"
                storage_call("ddns", **fields)
                redirect("/ddns", 303)
            elif request.query.get("observation") == "1":
                # Only the open status card polls the monitor's latest answer.
                data = storage_call("ddns", action="observation")
            else:
                data = storage_call("ddns", action="lookup")
        except StorageError as error:
            message = str(error)
        except (OSError, ValueError, KeyError):
            message = "[AS-2312] DDNS-Einstellungen nicht verfügbar. Verwaltungsdienst prüfen."
        return network_page.render(assets=assets, data=data, csrf=entry["csrf"], message=message)

    # Reading a view must never trigger Docker, SQL or a new sample. The
    # daemon owns the clocks and shares the same snapshot with the CLI.
    @app.get("/usage")
    def usage_data() -> dict:
        entry = current()
        if not entry or not entry["role"]:
            raise HTTPError(403)
        interval = 300 if request.query.get("range") == "24h" else 15
        try:
            return storage_call("metrics", interval=interval)
        except (StorageError, ValueError, OSError):
            raise HTTPError(503)

    applications_page = SimpleTemplate(name="applications.tpl", lookup=[str(HERE)])

    @app.get("/applications")
    @app.get("/applications/<view>")
    def application_view(view="overview"):
        entry = current()
        if not entry or entry["role"] != "admin":
            raise HTTPError(403)
        if view not in ("overview", "fragment", "catalog", "nextcloud", "office",
                        "backupserver", "mariadb", "redis", "history", "dumps"):
            raise HTTPError(404)
        try:
            data = storage_call("health")
            apps = data["applications"]
        except (StorageError, ValueError, KeyError, OSError):
            raise HTTPError(503)
        return applications_page.render(assets=assets, csrf=entry["csrf"], view=view,
                                        apps=apps, engine=data["engine"], size=size)

    @app.get("/applications/<section>/config")
    @app.route("/docker", method=["GET", "POST"])
    def docker_view(section="technical"):
        """Only authenticated administrators can reach the package protocol."""
        submitted = request.method == "POST"
        entry = csrf() if submitted else current()
        if not entry or entry["role"] != "admin":
            raise HTTPError(403)
        message = ""
        if section not in ("technical","nextcloud","office","backupserver"):
            raise HTTPError(404)
        confidential = ""
        data = None
        try:
            if submitted:
                fields = {k: request.forms.getunicode(k, "") for k in (
                    "package", "action", "password", "confirm", "instance", "domain", "hour", "interval",
                    "threads", "level", "keep", "target", "start", "passphrase", "repeat")}
                for key in ("automatic", "scheduled"):
                    fields[key] = request.forms.get(key) == "yes"
                section = "backupserver" if fields["package"] == "restic" else "nextcloud"
                result = storage_call("apps", **fields)
                if fields["action"] in ("report", "reveal"):
                    import json
                    confidential = json.dumps(result, indent=2, ensure_ascii=False)
                    if fields["action"] == "report":
                        response.content_type = "application/json"
                        response.set_header("Content-Disposition", 'attachment; filename="Artimes-vertraulich.json"')
                        return confidential
                else:
                    redirect("/applications/" + section + "/config", 303)
            data = storage_call("apps", action="status")
        except StorageError as error:
            message = str(error)
        except (OSError, ValueError):
            message = "[AS-2038] Paketdienst nicht erreichbar. Status erneut prüfen."
        return docker_page.render(section=section, assets=assets, data=data, csrf=entry["csrf"], message=message,
                                  confidential=confidential, size=size)

    @app.route("/storage", method=["GET", "POST"])
    def storage_view():
        """Drafts are session-local. The final form contains no editable plan."""
        submitted = request.method == "POST"
        entry = csrf() if submitted else current()
        if not entry or entry["role"] != "admin":
            raise HTTPError(403)

        message = ""
        preview = None
        data = None
        draft = entry.get("draft", [{}])
        try:
            if submitted:
                action = request.forms.getunicode("action", "")
                # Any edit, cancellation or confirmation consumes the local
                # preview. A stale browser tab cannot submit a newer draft.
                token = entry.pop("plan", None)
                if action in ("resume", "cancel"):
                    # The daemon compares the rendered checkpoint with its
                    # durable job. No paths or modified plans are accepted.
                    storage_call(action, checkpoint=request.forms.get("checkpoint", ""),
                                 confirmed=request.forms.get("cancel_confirm") == "yes",
                                 password=request.forms.getunicode("password", ""))
                    entry.pop("draft", None)
                    redirect("/storage", 303)
                elif action == "apply":
                    require(token and token == request.forms.get("token"), "Plan erneut prüfen.", 1401)
                    require(request.forms.get("loss") == "yes", "Bestätigung fehlt.", 1402)
                    storage_call("apply", confirmed=True, token=token,
                                 password=request.forms.getunicode("password", ""))
                    entry.pop("draft", None)
                    redirect("/storage", 303)
                elif action != "back":
                    count = int(request.forms.get("count", "0"))
                    require(1 <= count <= 64, "Ungültige Anzahl Verbünde.", 1403)
                    draft = []
                    for index in range(count):
                        if action == f"remove-{index}":
                            continue
                        row = dict(name=request.forms.getunicode(f"name-{index}", ""),
                                   flags=request.forms.getall(f"flags-{index}"),
                                   devices=request.forms.getall(f"devices-{index}"))
                        mode = request.forms.get(f"mode-{index}")
                        if mode:
                            row["mode"] = mode
                        draft.append(row)
                    if action == "add" and len(draft) < 64:
                        draft.append({})
                    entry["draft"] = draft or [{}]
                    draft = entry["draft"]
                    if action == "preview":
                        preview = storage_call("plan", pools=draft)
                        if preview["pools"]:
                            entry["plan"] = preview["token"]
                        else:
                            message = "Keine Änderungen erforderlich."
                            preview = None
        except StorageError as error:
            message = str(error)
        except (OSError, ValueError):
            message = "[AS-1902] Antwort fehlt. Auftragsstatus prüfen. Keine automatische Wiederholung."

        try:
            data = storage_call("status")
        except (StorageError, OSError, ValueError) as error:
            message = f"[AS-1903] Speicherstatus nicht verfügbar. {error}"
        cards = []
        if data and data["pools"] and not preview:
            try:
                disks = fetch()["disks"]
            except (OSError, ValueError, KeyError):
                # Missing SMART data must not disable maintenance controls.
                disks = []
            cards = pool_cards(data, disks)
        return storage_page.render(assets=assets, csrf=entry["csrf"], data=data, draft=draft, preview=preview, cards=cards,
                                   message=message, size=size, flags=FLAGS, modes=PROFILES,
                                   disk_caption=disk_caption, filesystem_usage=filesystem_usage,
                                   editing=submitted or "draft" in entry)

    # Fingerprint the entire bundle so relative CSS references always resolve
    # to the matching images. Freeze the bytes served under this prefix.
    types = {"ddns.js": "text/javascript", "applications.js": "text/javascript", "artimes-bibliothek.png": "image/png", "style.css": "text/css; charset=UTF-8",
             "layout.js": "text/javascript", "usage.js": "application/javascript",
             "private.js": "application/javascript", "artimes-icons.svg": "image/svg+xml",
             "warning.svg": "image/svg+xml", "chevron-right.svg": "image/svg+xml"}
    bundle = {name: (HERE / name).read_bytes() for name in types}
    digest = sha256()
    for name, content in bundle.items():
        digest.update(name.encode("ascii"))
        digest.update(sha256(content).digest())
    assets = "/assets/" + digest.hexdigest()

    def register_asset(name: str) -> None:
        # Keep old unversioned paths usable, but never mark them immutable.
        @app.get("/" + name)
        @app.get(assets + "/" + name)
        def desktop_asset():
            response.content_type = types[name]
            if request.path == assets + "/" + name:
                request.environ["artimes.immutable"] = True
            return bundle[name]

    for name in bundle:
        register_asset(name)

    @app.get("/healthz")
    def health_marker():
        # Check the real proxy path without allocating anonymous sessions.
        response.content_type = "text/plain"
        return "ArtimesServer-Web"

    @app.get("/login")
    def login_page():
        """Give each anonymous visitor a short-lived session for the login form."""
        entry = current()
        if entry and entry["role"]:
            redirect("/")
        return render(entry or issue())

    @app.post("/login")
    def login():
        """Throttle repeated failures and rotate the session on successful login."""
        entry = csrf()
        if entry["role"]:
            raise HTTPError(403)
        name = request.forms.getunicode("name", "").strip().lower()
        password = request.forms.getunicode("password", "")
        with lock:
            now = time.monotonic()
            while failures and failures[0] <= now - 60:
                failures.popleft()
            if len(failures) >= 8:
                response.status = 429
                return render(entry, message="Zu viele Versuche. Bitte eine Minute warten.")
            records = auth.accounts()
            if not auth.verify(records, name, password):
                failures.append(now)
                response.status = 401
                return render(entry, message="Anmeldung fehlgeschlagen.")
            issue(name, records[name]["salt"])
        redirect("/", 303)

    @app.post("/logout")
    def logout():
        """Require a valid form token before discarding the active session."""
        csrf()
        with lock:
            sessions.pop(request.get_cookie("__Host-artimes"), None)
        response.delete_cookie("__Host-artimes", secure=True, path="/")
        redirect("/login", 303)

    @app.get("/")
    @app.get("/admin")
    def overview():
        """Check privileges before querying inventory and selecting the report."""
        entry = current()
        if not entry or not entry["role"]:
            redirect("/login")
        if request.path == "/admin" and entry["role"] != "admin":
            raise HTTPError(403)
        try:
            report = display_report(fetch(), hidden_keys())
            if entry["role"] != "admin":
                overview_data = summary(report)
                overview_data["hidden_alarms"] = report["hidden_alarms"]
                return render(entry, overview_data)
            # Keep all disks in the warning totals. Suppress only duplicate
            # physical cards, without persisting an automatic hide preference.
            try:
                storage = storage_call("status")
                cards = pool_cards(storage, report["disks"])
            except (StorageError, OSError, ValueError, KeyError):
                cards = []
                report["issues"] = [*report["issues"], "Speicherpoolstatus nicht verfügbar."]
            assigned = {m.get("observed") for pool in cards for m in pool["members"]}
            report["physical"] = [d for d in report["disks"] if d["system"] or d["name"] not in assigned]
            managed = {pool["uuid"] for pool in cards if pool["uuid"]}
            report["volumes"] = [v for v in report["volumes"]
                                 if v["kind"] != "btrfs" or v["uuid"] not in managed]
            report["network"] = network_report()
            report["cards"] = cards
            return render(entry, report)
        except (OSError, ValueError, KeyError, TypeError):
            response.status = 503
            return render(entry, message="Inventar nicht verfügbar. Verwaltungsdienst prüfen.")

    # Render errors without loading accounts or inventory. Only display fixed
    # messages so request data and internal exceptions stay out of the page.
    problems = {
        400: ("Ungültige Serveradresse", "Öffnen Sie die HTTPS-Adresse aus der Installation."),
        403: ("Zugriff verweigert", "Für diese Seite benötigen Sie das Webkonto admin."),
        404: ("Seite nicht gefunden", "Prüfen Sie die Adresse oder kehren Sie zur Anmeldung zurück."),
        405: ("Anfrage nicht unterstützt", "Öffnen Sie die Seite erneut über die Anmeldung."),
        409: ("Datenträger nicht eindeutig", "Aktualisieren Sie die Übersicht und prüfen Sie die Gerätekennung."),
        413: ("Eingabe zu lang", "Kürzen Sie die Eingabe und versuchen Sie es erneut."),
        415: ("Ungültiges Formular", "Öffnen Sie das Formular erneut im Browser."),
        429: ("Zu viele Anfragen", "Bitte warten Sie einige Minuten und versuchen Sie es erneut."),
        500: ("Interner Serverfehler", "Bitte versuchen Sie es später erneut. Prüfen Sie bei wiederholten Fehlern das Protokoll von artimes-web."),
        503: ("Ansicht nicht gespeichert", "Prüfen Sie den Inventardienst und die Schreibrechte für die Anzeigeeinstellungen."),
    }

    def error_page(error):
        """Explain how to recover without weakening origin or session checks."""
        code = error.status_code
        title, message = problems[code]
        if code == 503 and request.path.startswith(("/applications", "/usage")):
            title = "Überwachung nicht verfügbar"
            message = "Den Dienst artimes-rctrl und das Anwendungsjournal prüfen."
        if code == 403 and request.method == "POST":
            title = "Formular nicht mehr gültig"
            message = "Laden Sie die Seite neu und erlauben Sie Cookies für diesen Server."
            if not same_origin():
                title = "Herkunft der Anfrage nicht bestätigt"
                message = "Öffnen Sie die HTTPS-Adresse direkt und senden Sie das Formular dort erneut ab."

        # Bottle applies its error response after running the response hook.
        headers()
        return page.render(assets=assets, role=None, problem=(code, title), message=message)

    for code in problems:
        app.error(code)(error_page)
    return app


if __name__ == "__main__":
    if os.geteuid() == 0:
        raise SystemExit("Webdienst darf nicht als Root laufen.")
    port = int(Path("/etc/artimes/port").read_text())
    if not 1024 <= port <= 65535:
        raise SystemExit("Port ungültig")
    try:
        names = local_names()
    except SystemExit:
        names = base_names()
    domain = domain_name(Path("/etc/artimes/domain").read_text())
    if domain:
        names.append(domain)
    serve(create_app(port, names=names, host_file=HOSTS), unix_socket="/run/artimes-web/http.sock",
          unix_socket_perms="660", url_scheme="https", threads=4,
          max_request_body_size=65536, max_request_header_size=8192,
          expose_tracebacks=False)
