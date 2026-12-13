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


def site(domain: str, ports: dict, password_hash="") -> str:
    """Only explicit DNS hosts. Never expose the engine, agent, FRP or SQL."""
    name = domain_name(domain)
    lines = ["https://" + name + " {"]
    if name.endswith((".home.arpa", ".internal")):
        lines.append("    tls internal")
    if password_hash:
        lines.extend(["    basic_auth {", "        setup " + password_hash,
                      "    }", "    request_header -Authorization"])
    else:
        lines.extend(["    @office path /browser/* /hosting/* /cool/* /cool /lool/*",
                      f"    reverse_proxy @office 127.0.0.1:{ports['office']}",
                      f"    reverse_proxy /exapps/* 127.0.0.1:{ports['harp']}"])
    lines.extend([f"    reverse_proxy 127.0.0.1:{ports['cloud']}", "}", ""])
    return "\n".join(lines)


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

    def publish(self, mode: str):
        """Close all public routes during migration. The installer requires a
        separate random setup password, including on a routable domain."""
        import grp
        ROUTE.parent.mkdir(mode=0o755, exist_ok=True)
        ROUTE.parent.chmod(0o755)
        content = ""
        if mode != "off":
            password_hash = ""
            if mode == "setup":
                password_hash = run("caddy", "hash-password", stdin=self.secret("setup")+"\n")
            content = site(self.record["domain"], self.spec["ports"], password_hash)
        if not content and not ROUTE.exists():
            return
        if content:
            atomic(ROUTE, content.encode(), 0o640)
            os.chown(ROUTE, 0, grp.getgrnam("caddy").gr_gid)
        else:
            ROUTE.unlink()
        try:
            run("python3", "-IB", str(Path(__file__).with_name("https_config.py")), "--check")
            run("systemctl", "restart", "caddy.service")
        except Exception:
            # Drop the application fragment and recover the management site.
            ROUTE.unlink(missing_ok=True)
            run("systemctl", "restart", "caddy.service")
            raise StorageError("[AS-2040] HTTPS-Konfiguration fehlgeschlagen. Domain und Port 443 prüfen.") from None

    def configure(self):
        self.record["state"] = "Konfiguration läuft"
        self.step("Datenbank und Redis prüfen")
        check(self.occ("config:system:get", "dbtype") == "mysql",
              "[AS-2041] Nextcloud verwendet nicht MariaDB.")
        check("Redis" in self.occ("config:system:get", "memcache.locking"),
              "[AS-2042] Redis-Sperren fehlen.")
        self.occ("background:cron")
        self.step("Nextcloud Office und AppAPI einrichten")
        self.up("office", "harp")
        apps = json.loads(self.occ("app:list", "--output=json"))
        for name in ("richdocuments", "app_api"):
            if name in apps["disabled"]:
                self.occ("app:enable", name)
            elif name not in apps["enabled"]:
                self.occ("app:install", name, timeout=600)
        # Keep server-side WOPI traffic on the isolated network. Browsers
        # only see the public HTTPS address supplied by Caddy.
        self.occ("config:system:set", "trusted_domains", "1", "--value=cloud")
        self.occ("config:system:set", "allow_local_remote_servers", "--type=boolean", "--value=true")
        self.occ("richdocuments:activate-config", "--wopi-url=http://office:9980",
                 "--callback-url=http://cloud")
        for key, value in (("public_wopi_url", self.record["url"]), ("wopi_allowlist", NETWORK+"3")):
            self.occ("config:app:set", "richdocuments", key, "--value="+value)

        self.step("HaRP registrieren")
        if "artimes_harp" not in self.occ("app_api:daemon:list"):
            # OCC expects a command argument. Expand it inside the container
            # from stdin, never in the Docker client or the host journal.
            self.compose("exec", "-T", "-u", "www-data", "cloud", "sh", "-ec",
                         'read -r key; exec php occ app_api:daemon:register artimes_harp '
                         '"Artimes HaRP" docker-install http harp:8780 http://cloud '
                         '--net artimes-nextcloud --harp --harp_frp_address harp:8782 '
                         '--harp_shared_key "$key" --set-default',
                         stdin=self.secret("harp")+"\n")
        self.up("cron")
        self.health()
        self.publish("ready")
        self.record.update(state=READY, configured=True, desired=True)

    def health(self):
        """Container liveness alone is insufficient to reopen the proxy."""
        rows = self.containers()
        good = {c["Service"] for c in rows if c["State"] == "running"
                and c["Health"] in ("healthy", "", None)}
        check(good == set(self.spec["services"]), "[AS-2043] Container fehlen oder sind nicht gesund.")
        status = json.loads(self.occ("status", "--output=json"))
        check(status.get("installed") and not status.get("maintenance") and not status.get("needsDbUpgrade"),
              "[AS-2044] Nextcloud ist nicht bereit.")
        check("artimes_harp" in self.occ("app_api:daemon:list"),
              "[AS-2045] HaRP-Registrierung fehlt.")
        self.compose("exec", "-T", "-u", "www-data", "cloud", "php", "-r",
                     'exit(str_contains((string)file_get_contents("http://office:9980/hosting/discovery"),'
                     '"wopi-discovery") ? 0 : 1);')
        self.record["version"] = status.get("versionstring", "")

    def secret(self, name: str) -> str:
        # Only internal, constant names reach this method.
        folder = self.state / "secrets"
        path = folder / name
        check(not folder.is_symlink() and not path.is_symlink() and path.is_file()
              and path.stat().st_nlink == 1, "[AS-2046] Secret fehlt oder ist verlinkt.")
        return path.read_text().strip()

    def credentials(self):
        """Generate exactly once. Never reset a password for an existing DB."""
        folder = self.state / "secrets"
        initialized = (self.state / "deployment.json").exists() or any((self.state / "database").iterdir())
        for name in ("mysql", "root", "redis", "harp", "setup"):
            path = folder / name
            if not path.exists():
                check(not initialized, "[AS-2047] Zugangsdaten fehlen. Sicherung erforderlich.")
                # Only individual files cross into containers. Host access is
                # restricted by the enclosing root-only 0700 directories.
                atomic(path, secrets.token_hex(32).encode(), 0o400 if name in ("setup", "harp") else 0o444)
            check(re.fullmatch("[0-9a-f]{64}", self.secret(name)), "[AS-2048] Ungültiges Secret.")
        # Read-only files avoid passwords in process arguments and Compose.
        config = {"database": self.spec["database"],
                  "client.cnf": "[client]\nuser=root\npassword="+self.secret("root")+"\n",
                  "redis.conf": 'save ""\nappendonly no\nrequirepass '+self.secret("redis")+"\n"}
        for name, value in config.items():
            path = folder / name
            if not path.exists():
                atomic(path, value.encode(), 0o400 if name == "client.cnf" else 0o444)
            check(self.secret(name) == value.strip(), "[AS-2049] Secret-Konfiguration weicht ab.")

    def report(self) -> dict:
        """Generate on demand after daemon authentication. Never persist a copy."""
        return dict(package=self.spec["name"], installed=self.record["created"],
                    deployment=self.deployment(), url=self.record["url"], path=str(self.base),
                    database=self.spec["database"], user=self.spec["database"],
                    passwords={n:self.secret(n) for n in ("root", "mysql", "redis", "harp", "setup")},
                    warning="Vertraulich. Verschlüsselt aufbewahren. Zugang zur Einrichtung mit setup.",
                    recovery="Gesamtes state-Subvolume und Datenbank sichern. Images per Digest laden.")
