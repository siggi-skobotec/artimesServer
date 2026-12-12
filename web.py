# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Loopback management application, intended only for verified SSH forwarding."""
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
from inventory import HERE, mounts, walk


def size(value: int | None) -> str:
    if value is None:
        return "Unbekannt"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if value < 1024:
            break
        value /= 1024
    return f"{value:.1f} {unit}".replace(".", ",")


def label(value) -> str:
    return "Unbekannt" if value is None or value == "" else str(value)


def summary(report: dict) -> dict:
    return {k: report[k] for k in ("version", "revision", "timestamp", "root")} | {
        "states": [d["health"]["state"] for d in report["disks"]],
        "incomplete": bool(report["issues"])}


def create_app(port: int, fetch=status) -> Bottle:
    app = Bottle()
    host = f"127.0.0.1:{port}"
    sessions = {}
    failures = deque()
    lock = RLock()
    page = SimpleTemplate(source=(HERE / "dashboard.tpl").read_text(encoding="utf-8"))

    @app.hook("before_request")
    def guard():
        if request.environ.get("HTTP_HOST") != host:
            raise HTTPError(400)
        if request.method == "POST":
            if request.get_header("Origin") != "http://" + host:
                raise HTTPError(403)
            if request.content_type.split(";")[0] != "application/x-www-form-urlencoded":
                raise HTTPError(415)
            if not 0 < request.content_length <= 4096:
                raise HTTPError(413)

    @app.hook("after_request")
    def headers():
        response.set_header("Cache-Control", "no-store")
        response.set_header("X-Content-Type-Options", "nosniff")
        response.set_header("Referrer-Policy", "no-referrer")
        response.set_header("Content-Security-Policy",
                            "default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")

    def current():
        key = request.get_cookie("artimes")
        with lock:
            entry = sessions.get(key)
            if not entry:
                return None
            if entry["expires"] <= time.monotonic():
                sessions.pop(key, None)
                return None
            if entry["role"] and auth.accounts()[entry["role"]]["salt"] != entry["stamp"]:
                sessions.pop(key, None)
                return None
            return entry

    def issue(role=None, stamp=None):
        token = secrets.token_urlsafe(32)
        now = time.monotonic()
        entry = dict(role=role, stamp=stamp, csrf=secrets.token_urlsafe(32),
                     expires=now + (1800 if role else 300))
        with lock:
            sessions.pop(request.get_cookie("artimes"), None)
            for key in list(sessions):
                if sessions[key]["expires"] <= now:
                    del sessions[key]
            if len(sessions) >= 128:
                raise HTTPError(429)
            sessions[token] = entry
        response.set_cookie("artimes", token, httponly=True, samesite="strict", path="/")
        return entry

    def csrf():
        entry = current()
        value = request.forms.getunicode("csrf", "")
        if not entry or not hmac.compare_digest(entry["csrf"].encode(), value.encode()):
            raise HTTPError(403)
        return entry

    def render(entry, data=None, message=""):
        return page.render(role=entry["role"], csrf=entry["csrf"], report=data,
                           message=message, size=size, label=label, walk=walk, mounts=mounts)

    @app.get("/style.css")
    def stylesheet():
        response.content_type = "text/css; charset=UTF-8"
        return (HERE / "style.css").read_bytes()

    @app.get("/login")
    def login_page():
        entry = current()
        if entry and entry["role"]:
            redirect("/")
        return render(entry or issue())

    @app.post("/login")
    def login():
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
        csrf()
        with lock:
            sessions.pop(request.get_cookie("artimes"), None)
        response.delete_cookie("artimes", path="/")
        redirect("/login", 303)

    @app.get("/")
    @app.get("/admin")
    def overview():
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

    for code in (400, 403, 404, 405, 413, 415, 429, 500):
        app.error(code)(lambda error: "Anfrage abgelehnt oder Dienst nicht verfügbar.")
    return app


if __name__ == "__main__":
    if os.geteuid() == 0:
        raise SystemExit("Webdienst darf nicht als Root laufen.")
    port = int(Path("/etc/artimes/port").read_text())
    if not 1024 <= port <= 65535:
        raise SystemExit("Port ungültig")
    serve(create_app(port), host="127.0.0.1", port=port, threads=4,
          max_request_body_size=4096, max_request_header_size=8192,
          expose_tracebacks=False)
