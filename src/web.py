# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Management application behind the local Caddy HTTPS listener."""

from collections import deque
import hmac
import os
from pathlib import Path
import secrets
from threading import RLock
import time

from bottle import Bottle, HTTPError, SimpleTemplate, redirect, request, response
from waitress import serve

import auth
from daemon import status
from https_config import domain_name, local_names
from inventory import HERE, mounts, walk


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


def summary(report: dict) -> dict:
    """Select only fields that ordinary users may see before rendering HTML."""
    return {k: report[k] for k in ("version", "revision", "timestamp", "root")} | {
        "states": [d["health"]["state"] for d in report["disks"]],
        "incomplete": bool(report["issues"])}


def create_app(port: int, fetch=status, *, names=("127.0.0.1", "localhost")) -> Bottle:
    """Build an isolated app with shared session state for its worker threads."""
    app = Bottle()
    hosts = {f"{name}:{port}" for name in names}
    sessions = {}
    failures = deque()
    lock = RLock()
    page = SimpleTemplate(source=(HERE / "dashboard.tpl").read_text(encoding="utf-8"))

    def same_origin():
        """Require the exact HTTPS origin, including the management port."""
        host = request.environ.get("HTTP_HOST", "").lower()
        return request.get_header("Origin") == "https://" + host

    @app.hook("before_request")
    def guard():
        """Check the configured HTTPS host and restrict POSTs to small same-origin forms."""
        host = request.environ.get("HTTP_HOST", "").lower()
        if host not in hosts or request.environ.get("wsgi.url_scheme") != "https":
            raise HTTPError(400)
        if request.method == "POST":
            if not same_origin():
                raise HTTPError(403)
            if request.content_type.split(";")[0] != "application/x-www-form-urlencoded":
                raise HTTPError(415)
            if not 0 < request.content_length <= 4096:
                raise HTTPError(413)

    @app.hook("after_request")
    def headers():
        """Keep management data out of caches and restrict embedded content."""
        response.set_header("Cache-Control", "no-store")
        response.set_header("X-Content-Type-Options", "nosniff")
        # Browsers send Origin: null for form POSTs under no-referrer.
        # Keep the origin for our own login/logout forms so guard() can
        # verify it, while withholding the referrer from other sites.
        response.set_header("Referrer-Policy", "same-origin")
        response.set_header("Content-Security-Policy",
                            "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")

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
        return page.render(role=entry["role"], csrf=entry["csrf"], report=data, problem=None,
                           message=message, size=size, label=label, walk=walk, mounts=mounts)

    @app.get("/style.css")
    def stylesheet():
        """Serve the bundled stylesheet without accepting arbitrary file paths."""
        response.content_type = "text/css; charset=UTF-8"
        return (HERE / "style.css").read_bytes()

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
            report = fetch()
            return render(entry, report if entry["role"] == "admin" else summary(report))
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
        413: ("Eingabe zu lang", "Kürzen Sie die Eingabe und versuchen Sie es erneut."),
        415: ("Ungültiges Formular", "Öffnen Sie das Formular erneut im Browser."),
        429: ("Zu viele Anfragen", "Bitte warten Sie einige Minuten und versuchen Sie es erneut."),
        500: ("Interner Serverfehler", "Bitte versuchen Sie es später erneut. Prüfen Sie bei wiederholten Fehlern das Protokoll von artimes-web."),
    }

    def error_page(error):
        """Explain how to recover without weakening origin or session checks."""
        code = error.status_code
        title, message = problems[code]
        if code == 403 and request.method == "POST":
            title = "Formular nicht mehr gültig"
            message = "Laden Sie die Seite neu und erlauben Sie Cookies für diesen Server."
            if not same_origin():
                title = "Herkunft der Anfrage nicht bestätigt"
                message = "Öffnen Sie die HTTPS-Adresse direkt und senden Sie das Formular dort erneut ab."

        # Bottle applies its error response after running the response hook.
        headers()
        return page.render(role=None, problem=(code, title), message=message)

    for code in problems:
        app.error(code)(error_page)
    return app


if __name__ == "__main__":
    if os.geteuid() == 0:
        raise SystemExit("Webdienst darf nicht als Root laufen.")
    port = int(Path("/etc/artimes/port").read_text())
    if not 1024 <= port <= 65535:
        raise SystemExit("Port ungültig")
    names = local_names()
    domain = domain_name(Path("/etc/artimes/domain").read_text())
    if domain:
        names.append(domain)
    serve(create_app(port, names=names), unix_socket="/run/artimes-web/http.sock",
          unix_socket_perms="660", url_scheme="https", threads=4,
          max_request_body_size=4096, max_request_header_size=8192,
          expose_tracebacks=False)
