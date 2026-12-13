# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Official Nextcloud Apache package. All persistent state lives in one subvolume."""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import secrets
import time

from docker_host import check, run, GIB
from https_config import valid_name
from packages_host import Package, DOCKER, resolve_images, timestamp, write
from storage import StorageError, atomic

PENDING = "Erstinstallation ausstehend"
READY = "Betriebsbereit"
NETWORK = "172.30.221."
ROUTE = Path("/run/artimes-publish/nextcloud.caddy")


def domain_name(value: str) -> str:
    name = value.strip().lower()
    check(valid_name(name) and "." in name and name.split(".")[-1].isalpha()
          and not name.endswith((".localhost", ".local")),
          "[AS-2039] DNS-Namen wie cloud.home.arpa verwenden.")
    return name


def bind(source, target, readonly=False):
    """Missing bind sources must never be created automatically by Docker."""
    return dict(type="bind", source=str(source), target=target, read_only=readonly,
                bind=dict(create_host_path=False))


def compose_config(spec: dict, state: Path, images: dict, domain: str) -> dict:
    ports = spec["ports"]
    def service(name, networks, volumes, **options):
        config = dict(image=images[name], restart="no", networks=networks, volumes=volumes,
                      logging=dict(driver="local", options={"max-size": "10m", "max-file": "3"}))
        if name in ports:
            target = {"cloud": 80, "office": 9980, "harp": 8780}[name]
            config["ports"] = [f"127.0.0.1:{ports[name]}:{target}"]
        return dict(config, **options)

    def secret(name):
        return bind(state / "secrets" / name, "/run/secrets/" + name, True)

    def probe(*args):
        return dict(test=["CMD", *args], interval="30s", timeout="10s", retries=5, start_period="60s")

    services = {}
    db = spec["database"]
    services["db"] = service("db", ["backend"], [
        bind(state / "database", "/var/lib/mysql"), secret("root"), secret("mysql"), secret("client.cnf")],
        environment=dict(MARIADB_DATABASE=db, MARIADB_USER=db,
                         MARIADB_ROOT_PASSWORD_FILE="/run/secrets/root",
                         MARIADB_PASSWORD_FILE="/run/secrets/mysql"),
        command=["--transaction-isolation=READ-COMMITTED", "--binlog-format=ROW",
                 "--innodb-buffer-pool-size=512M", "--max-connections=100"],
        healthcheck=probe("healthcheck.sh", "--connect", "--innodb_initialized"))
    services["redis"] = service("redis", ["backend"], [secret("redis.conf"), secret("redis")],
        command=["redis-server", "/run/secrets/redis.conf"], tmpfs=["/data"],
        healthcheck=probe("sh", "-ec", 'REDISCLI_AUTH="$(cat /run/secrets/redis)" redis-cli ping | grep -q PONG'))

    # The official autoconfig.php requires the complete file-based trio.
    # No Nextcloud administrator variables are supplied, even during retries.
    env = dict(MYSQL_HOST="db", MYSQL_USER_FILE="/run/secrets/database",
               MYSQL_DATABASE_FILE="/run/secrets/database", MYSQL_PASSWORD_FILE="/run/secrets/mysql",
               REDIS_HOST="redis", REDIS_HOST_PASSWORD_FILE="/run/secrets/redis",
               PHP_MEMORY_LIMIT="768M", PHP_UPLOAD_LIMIT="16G", APACHE_BODY_LIMIT="0",
               APACHE_DISABLE_REWRITE_IP="1", TRUSTED_PROXIES=NETWORK+"1",
               NEXTCLOUD_TRUSTED_DOMAINS=domain+" cloud", OVERWRITECLIURL="https://"+domain,
               OVERWRITEPROTOCOL="https", NEXTCLOUD_INIT_HTACCESS="true")
    shared = [bind(state / "html", "/var/www/html"), secret("mysql"), secret("database"), secret("redis")]
    services["cloud"] = service("cloud", {"front": {"ipv4_address": NETWORK+"2", "gw_priority": 1},
                                         "backend": {}}, shared, environment=env,
        healthcheck=probe("php", "-r", "exit(is_file('/var/www/html/status.php') ? 0 : 1);"))
    services["cron"] = service("cron", ["front", "backend"], shared, environment=env,
                               entrypoint="/cron.sh")
    services["office"] = service("office", {"front": {"ipv4_address": NETWORK+"3"}}, [],
        environment={"aliasgroup1": "https://"+domain+":443", "aliasgroup2": "http://cloud:80",
                     "extra_params": "--o:ssl.enable=false --o:ssl.termination=true --o:server_name="+domain},
        cap_add=["MKNOD"])
    # Only HaRP receives the engine socket. No host networking or privileged mode.
    services["harp"] = service("harp", ["front"], [
        bind("/var/run/docker.sock", "/var/run/docker.sock"),
        bind(state / "harp-certs", "/certs"), secret("harp")],
        environment=dict(HP_SHARED_KEY_FILE="/run/secrets/harp", NC_INSTANCE_URL="http://cloud",
                         HP_TRUSTED_PROXY_IPS=NETWORK+"1", HP_EXAPP_BIND_MOUNTS_DISABLED="true",
                         HP_EXAPP_BIND_MOUNTS_ENFORCE_ALL="true"))
    return dict(services=services, networks=dict(backend=dict(internal=True),
                front=dict(name=spec["network"], ipam=dict(config=[dict(subnet=NETWORK+"0/24")]))))


class Nextcloud(Package):
    def occ(self, *args, **kw):
        return self.compose("exec", "-T", "-u", "www-data", "cloud", "php", "occ", *args, **kw)

    def up(self, *names):
        self.guard()
        self.compose("up", "-d", "--no-build", "--pull", "never", "--wait",
                     "--wait-timeout", "600", *names, timeout=660)

    def installed(self) -> bool:
        result = json.loads(self.occ("status", "--output=json"))
        return result.get("installed") is True

    def install(self, domain):
        self.step("Voraussetzungen und Speicher prüfen")
        name = domain_name(self.record.get("domain") or domain)
        self.record.update(domain=name, state="Installation läuft", url="https://"+name)
        self.prepare()
        self.step("Technische Zugangsdaten prüfen")
        self.credentials()
        if not (self.state / "deployment.json").exists():
            self.step("Images für die Serverarchitektur laden")
            self.deploy(resolve_images(self.spec))
        else:
            self.guard()
            self.ensure_images()
        self.step("MariaDB und Redis initialisieren")
        self.up("db", "redis")
        self.step("Nextcloud vorbereiten")
        self.up("cloud")
        self.record.update(installed=True, desired=True)
        if self.installed():
            self.configure()
        else:
            self.publish("setup")
            self.record["state"] = PENDING

    def ensure_images(self):
        for ref in set(self.deployment()["images"].values()):
            try:
                run(*DOCKER, "image", "inspect", ref, "--format", "{{.Id}}")
            except StorageError:
                run(*DOCKER, "pull", ref, timeout=1800)

    def deploy(self, images: dict):
        config = compose_config(self.spec, self.state, images, self.record["domain"])
        write(self.state / "compose.json", config)
        write(self.state / "manifest.json", self.spec)
        self.compose("config", "--quiet")
        write(self.state / "deployment.json", dict(images=images, domain=self.record["domain"],
              version=self.spec["version"], created=timestamp()))
