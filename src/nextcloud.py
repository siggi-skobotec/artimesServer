# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Official Nextcloud Apache package. All persistent state lives in one subvolume."""

from datetime import datetime, timedelta
from ipaddress import ip_interface, ip_network
import json
import os
from pathlib import Path
import re
import secrets
import proxy_config

from docker_host import check, run, GIB, SERVICES
from https_config import valid_name
from packages_host import Package, DOCKER, resolve_images, timestamp, write
from storage import StorageError, atomic

# MariaDB accepts binary units on the command line and bytes in SET GLOBAL.
REDO_MIB = 256
REDO_OPTION = f"--innodb-log-file-size={REDO_MIB}M"

PENDING = "Erstinstallation ausstehend"
READY = "Betriebsbereit"
NETWORK = "172.30.221."
# Docker can allocate a static address to another container while its owner
# is stopped. Keep the entire lower half outside the dynamic allocator.
FRONT = dict(subnet=NETWORK+"0/24", gateway=NETWORK+"1", ip_range=NETWORK+"128/25")
STATIC = {"cloud": NETWORK+"2", "office": NETWORK+"3"}
NETWORK_ERROR = "[AS-2103] Unerwartetes Nextcloud-Netz. Besitz, Subnetz, Gateway und Adressbereich prüfen."
ADDRESS_ERROR = "[AS-2104] Docker-Adressen weichen vom Nextcloud-Netzplan ab. Netzwerkzuordnung prüfen."
ROUTE = Path("/run/artimes-publish/nextcloud.caddy")

# Avoid easily confused characters (0/O/o and 1/I/l). The punctuation
# must survive Redis session URLs and unquoted database option files.
PASSWORD_GROUPS = ("ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnpqrstuvwxyz", "23456789", "-._")
PASSWORD_ALPHABET = "".join(PASSWORD_GROUPS)
PASSWORD_LENGTH = 24


def valid_credential(name: str, value: str) -> bool:
    """Keep existing installations and the machine-only HaRP key compatible."""
    if re.fullmatch("[0-9a-f]{64}", value):
        return True
    if name == "harp" or len(value) != PASSWORD_LENGTH:
        return False
    if not all(char in PASSWORD_ALPHABET for char in value):
        return False
    return all(any(char in group for char in value) for group in PASSWORD_GROUPS)


def new_credential(name: str) -> str:
    """Draw fresh candidates until all four groups occur in random positions."""
    if name == "harp":
        return secrets.token_hex(32)
    while True:
        value = "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(PASSWORD_LENGTH))
        if valid_credential(name, value):
            return value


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
                 "--innodb-buffer-pool-size=512M", "--max-connections=100", REDO_OPTION],
        healthcheck=probe("healthcheck.sh", "--connect", "--innodb_initialized"))
    services["redis"] = service("redis", ["backend"], [secret("redis.conf"), secret("redis")],
        command=["redis-server", "/run/secrets/redis.conf"], tmpfs=["/data"],
        healthcheck=probe("sh", "-ec", 'REDISCLI_AUTH="$$(cat /run/secrets/redis)" redis-cli ping | grep -q PONG'))

    # The official autoconfig.php requires the complete file-based trio.
    # No Nextcloud administrator variables are supplied, even during retries.
    env = dict(MYSQL_HOST="db", MYSQL_USER_FILE="/run/secrets/database",
               MYSQL_DATABASE_FILE="/run/secrets/database", MYSQL_PASSWORD_FILE="/run/secrets/mysql",
               REDIS_HOST="redis", REDIS_HOST_PASSWORD_FILE="/run/secrets/redis",
               PHP_MEMORY_LIMIT="768M", PHP_UPLOAD_LIMIT="16G", APACHE_BODY_LIMIT="0",
               APACHE_DISABLE_REWRITE_IP="1", TRUSTED_PROXIES=NETWORK+"1",
               NEXTCLOUD_TRUSTED_DOMAINS=domain+" cloud", OVERWRITECLIURL="https://"+domain,
               OVERWRITEPROTOCOL="https")
    shared = [bind(state / "html", "/var/www/html"), secret("mysql"), secret("database"), secret("redis")]
    services["cloud"] = service("cloud", {"front": {"ipv4_address": STATIC["cloud"], "gw_priority": 1},
                                         "backend": {}}, shared, environment=env,
        healthcheck=probe("php", "-r", "exit(is_file('/var/www/html/status.php') ? 0 : 1);"))
    services["cron"] = service("cron", ["front", "backend"], shared, environment=env,
                               entrypoint="/cron.sh")
    services["office"] = service("office", {"front": {"ipv4_address": STATIC["office"]}}, [],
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
                front=dict(name=spec["network"], ipam=dict(config=[FRONT.copy()]))))


def site(domain: str, ports: dict, password_hash="") -> str:
    """Only explicit DNS hosts. Never expose the engine, agent, FRP or SQL."""
    name = domain_name(domain)
    lines = ["https://" + name + " {"]
    if name.endswith((".home.arpa", ".internal")):
        lines.append("    tls internal")
        # A local DNS name alone is not an access boundary. Enforce LAN
        # source addresses even if a router forwards the HTTPS listener.
        lines.extend(["    @outside not remote_ip private_ranges", "    respond @outside 403"])
    else:
        # Keep the final host name even before the router forwards TCP 443.
        # Caddy tries the issuers in order, including on certificate renewal.
        # Restrict ACME to TLS-ALPN so no HTTP listener is needed on port 80.
        lines.extend(["    tls {",
                      "        issuer acme https://acme-v02.api.letsencrypt.org/directory {",
                      "            disable_http_challenge",
                      "        }",
                      "        issuer internal",
                      "    }"])
        # Only the finished public site should establish browser HTTPS policy.
        # Leave sibling hosts, the wizard and private certificates out of it.
        if not password_hash:
            lines.append('    header Strict-Transport-Security "max-age=15552000"')
    if password_hash:
        # Caddy 2.6.2 only knows the original spelling. Newer versions
        # still accept it as an alias. Strip credentials after authentication.
        lines.extend(["    basicauth {", "        setup " + password_hash,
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
        self.step("Start und Zustandsprüfung · " + ", ".join(SERVICES[name] for name in names))
        self.guard()
        # All paths, including checkpoint recovery, start the database pair
        # first. Validate the real network before attaching any front service.
        if "db" in names:
            self.prepare_network()

        self.compose("up", "-d", "--no-build", "--pull", "never", "--wait",
                     "--wait-timeout", "600", *names, timeout=660)
        # Compose may defer bridge creation until the first client joins.
        if "cloud" in names:
            self.verify_addresses({"cloud"})

    def front_network(self, migrate=False):
        """Recognize only our original bridge or the exact new address plan."""
        name = self.spec["network"]
        if migrate:
            names = run(*DOCKER, "network", "ls", "--format", "{{.Name}}").splitlines()
            if name not in names:
                return None

        net = json.loads(run(*DOCKER, "network", "inspect", "--format", "{{json .}}", name))
        labels = net.get("Labels") or {}
        check(net.get("Name") == name and net.get("Driver") == "bridge"
              and labels.get("artimes.owner") == self.record["owner"]
              and labels.get("com.docker.compose.project") == self.project
              and labels.get("com.docker.compose.network") == "front", NETWORK_ERROR)
        ipam = net.get("IPAM", {})
        configs = ipam.get("Config") or []
        check(ipam.get("Driver") == "default" and len(configs) == 1, NETWORK_ERROR)
        config = configs[0]
        check(config.get("Subnet") == FRONT["subnet"] and config.get("Gateway") == FRONT["gateway"]
              and not config.get("AuxiliaryAddresses"), NETWORK_ERROR)
        dynamic = config.get("IPRange")
        if migrate and not dynamic:
            check(not net.get("Options") and not net.get("Internal")
                  and not net.get("EnableIPv6") and not net.get("Attachable"), NETWORK_ERROR)
            return net
        check(dynamic == FRONT["ip_range"], NETWORK_ERROR)
        return None if migrate else net

    def prepare_network(self) -> None:
        """Migrate a managed bridge once. Never remove storage or other projects."""
        self.check_inventory()
        path = self.state / "compose.json"
        check(not path.is_symlink(), "[AS-2018] Verlinkter Paketpfad.")
        config = json.loads(path.read_bytes())
        front = config["networks"]["front"]
        check(front.get("name") == self.spec["network"]
              and front.get("labels", {}).get("artimes.owner") == self.record["owner"], NETWORK_ERROR)
        old = {"config": [{"subnet": FRONT["subnet"]}]}
        target = {"config": [FRONT.copy()]}
        check(front.get("ipam") in (old, target), NETWORK_ERROR)
        legacy = self.front_network(migrate=True)
        # Validate a candidate before interrupting the old deployment. Both
        # files and the live bridge are checked independently after a crash.
        services = config["services"]
        check(set(services) == set(self.spec["services"]), NETWORK_ERROR)
        for service in services.values():
            check(service.get("labels", {}).get("artimes.owner") == self.record["owner"], NETWORK_ERROR)
        for name, address in STATIC.items():
            check(services[name]["networks"]["front"]["ipv4_address"] == address, NETWORK_ERROR)
        # Older deployments have no redo log option. Add it before the
        # next managed database start, using the same validated Compose
        # candidate as the bridge migration. Respect explicit local options.
        command = services["db"]["command"]
        has_size = any(arg.replace("_", "-").split("=")[0] == "--innodb-log-file-size"
                       for arg in command)
        if not has_size:
            command.append(REDO_OPTION)
        if front["ipam"] == target and legacy is None and has_size:
            return

        front["ipam"] = target
        # Replace the final --file argument with stdin for a dry run.
        run(*self.compose_args()[:-1], "-", "config", "--quiet", stdin=json.dumps(config))
        if legacy:
            self.check_project()
            ids = self.check_inventory()
            check(set(legacy.get("Containers") or {}) <= ids, NETWORK_ERROR)
            bridge = legacy.get("Id", "")
            check(re.fullmatch("[0-9a-f]{64}", bridge), NETWORK_ERROR)
            self.step("Nextcloud-Netz auf getrennte Adressbereiche umstellen")
            self.publish("off")
            # Leave MariaDB and Redis on their private backend. Only remove
            # stopped front containers, never volumes or application files.
            clients = ("cron", "harp", "office", "cloud")
            self.compose("stop", "--timeout", "120", *clients, timeout=600)
            self.compose("rm", "-f", *clients, timeout=300)
            run(*DOCKER, "network", "rm", bridge)
        write(path, config)

    def verify_addresses(self, required: set) -> None:
        """Check live endpoints, including the actual prefix, before publication."""
        net = self.front_network()
        endpoints = net.get("Containers") or {}
        seen = set()
        for row in self.containers():
            name = row["Service"]
            if row["ID"] not in endpoints:
                continue
            check(name in ("cloud", "office", "harp", "cron"), ADDRESS_ERROR)
            try:
                address = ip_interface(endpoints[row["ID"]]["IPv4Address"])
            except (ValueError, KeyError):
                raise StorageError(ADDRESS_ERROR) from None
            check(address.network == ip_network(FRONT["subnet"]), ADDRESS_ERROR)
            if name in STATIC:
                check(str(address.ip) == STATIC[name], ADDRESS_ERROR)
            else:
                check(address.ip in ip_network(FRONT["ip_range"]), ADDRESS_ERROR)
            seen.add(name)
        check(required <= seen and len(seen) == len(endpoints), ADDRESS_ERROR)

    def installed(self) -> bool:
        result = json.loads(self.occ("status", "--output=json"))
        return result.get("installed") is True

    def prepare_cloud(self):
        """Use identical, visible startup stages on first setup and retry."""
        self.migrate_setup()
        self.up("db", "redis")
        self.up("cloud")
        self.step("Einrichtungsstatus von Nextcloud prüfen")

    def setup_diagnostic(self, started: str) -> str:
        """Recognize the failed entrypoint even on servers with an old AS-2002.

        Restrict the search to this container start. Only return a fixed
        diagnosis, never the log lines or any credentials they could contain.
        """
        try:
            log = self.compose("logs", "--no-color", "--since", started, "--tail", "40", "cloud",
                               include_stderr=True)
        except StorageError:
            return ""
        if ("Nextcloud is not installed" in log
                and 'no commands defined in the "maintenance:update" namespace' in log):
            return ("[AS-2102] Nextcloud wurde vor Abschluss der Einrichtung neu gestartet. "
                    "Der Wartungsbefehl für .htaccess ist noch nicht verfügbar. "
                    "Die Einrichtung mit „Wiederherstellung prüfen“ fortsetzen.")
        return ""

    def migrate_setup(self):
        """Repair only the legacy startup flag in a managed, unfinished setup.

        The image sees version.php on the second boot even when the browser
        wizard has never run. The optional htaccess command then calls OCC
        too early. The entrypoint checks presence, so 'false' would not help.
        """
        if self.record.get("configured"):
            return
        path = self.state / "compose.json"
        check(not path.is_symlink(), "[AS-2018] Verlinkter Paketpfad.")
        config = json.loads(path.read_bytes())
        changed = False
        for name in ("cloud", "cron"):
            service = config["services"][name]
            env = service["environment"]
            if env.get("NEXTCLOUD_INIT_HTACCESS") != "true":
                continue
            check(service.get("labels", {}).get("artimes.owner") == self.record["owner"],
                  "[AS-2080] Fremdes Compose-Projekt gleichen Namens.")
            del env["NEXTCLOUD_INIT_HTACCESS"]
            changed = True
        if changed:
            self.step("Start vor Abschluss des Nextcloud-Assistenten korrigieren")
            write(path, config)

    def install(self, domain):
        self.step("Voraussetzungen und Speicher prüfen")
        name = domain_name(self.record.get("domain") or domain)
        management = Path("/etc/artimes/domain")
        if management.is_file():
            check(name != management.read_text().strip().lower(),
                  "[AS-2085] Separaten DNS-Namen für Nextcloud verwenden.")
        self.record.update(domain=name, state="Installation läuft", url="https://"+name)
        self.prepare()
        self.check_project()
        # A partial removal must not be mistaken for a fresh installation.
        if self.record.get("configured"):
            check((self.state / "html/config/config.php").is_file()
                  and (self.state / "database/mysql").is_dir(),
                  "[AS-2082] Bestehende Datenbank oder Nextcloud-Konfiguration fehlt.")
        self.step("Technische Zugangsdaten prüfen")
        self.credentials()
        if not (self.state / "deployment.json").exists():
            self.step("Images für die Serverarchitektur laden")
            self.deploy(resolve_images(self.spec))
        else:
            self.guard()
            self.ensure_images()
        self.prepare_cloud()
        self.record.update(installed=True, desired=True)
        if self.record.get("configured"):
            # Reinstalling retained files must preserve user configuration.
            self.reopen()
        elif self.installed():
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
        for resource in [*config["services"].values(), *config["networks"].values()]:
            resource["labels"] = {"artimes.owner": self.record["owner"]}
        write(self.state / "compose.json", config)
        write(self.state / "manifest.json", self.spec)
        self.compose("config", "--quiet")
        versions = {}
        for service, image in images.items():
            env = json.loads(run(*DOCKER, "image", "inspect", image))[0]["Config"].get("Env", [])
            versions[service] = [v for v in env if v.split("=")[0] in
                                 ("NEXTCLOUD_VERSION", "MARIADB_VERSION", "REDIS_VERSION")]
        write(self.state / "deployment.json", dict(images=images, versions=versions,
              tags=self.spec["images"], domain=self.record["domain"],
              version=self.spec["version"], created=timestamp()))

    def publish(self, mode: str):
        """Close all public routes during migration. The installer requires a
        separate random setup password, including on a routable domain."""
        with proxy_config.LOCK:
            self.publish_locked(mode)

    def publish_locked(self, mode):
        import grp
        ROUTE.parent.mkdir(mode=0o755, exist_ok=True)
        ROUTE.parent.chmod(0o755)
        content = ""
        if mode != "off":
            self.step("HTTPS für Nextcloud einrichten")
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
        self.apply_route()

    def apply_route(self):
        """Report which boundary failed without exposing the setup hash."""
        try:
            proxy_config.sync(proxy_config.current_names())
        except StorageError as problem:
            failure = str(problem)
            # Always close the old application route, even when the candidate
            # failed validation during a transition into maintenance mode.
            ROUTE.unlink(missing_ok=True)
            try:
                # A rejected application route normally leaves the existing
                # management listener intact. Verify it before considering restart.
                proxy_config.sync(proxy_config.current_names())
            except StorageError:
                try:
                    proxy_config.emergency_close(run)
                except StorageError:
                    raise StorageError("[AS-2089] Verwaltung ohne Nextcloud nicht bestätigt. "
                                       "Am Server journalctl -u caddy prüfen.") from None
            raise StorageError(failure) from None

    def scope_https(self):
        """Keep Collabora's internal preset downloads on HTTP."""
        # Nextcloud generates absolute URLs while answering WOPI requests.
        # Only Caddy terminates TLS. The Office container talks directly to
        # Apache on port 80 and cannot fetch https://cloud/... on port 443.
        # Store the condition via OCC so existing deployments need no rebuild.
        current = self.occ("config:system:get", "overwritecondaddr", "--default-value=unset")
        if current in ("unset", ""):
            condition = "^" + re.escape(FRONT["gateway"]) + "$"
            self.occ("config:system:set", "overwritecondaddr", "--value=" + condition)

    def configure(self):
        self.record["state"] = "Konfiguration läuft"
        self.step("Datenbank und Redis prüfen")
        check(self.occ("config:system:get", "dbtype") == "mysql",
              "[AS-2041] Nextcloud verwendet nicht MariaDB.")
        check("Redis" in self.occ("config:system:get", "memcache.locking"),
              "[AS-2042] Redis-Sperren fehlen.")
        self.occ("background:cron")
        self.step("Nextcloud Office und AppAPI einrichten")
        self.up("office")
        self.up("harp")
        apps = json.loads(self.occ("app:list", "--output=json"))
        for name in ("richdocuments", "app_api"):
            if name in apps["disabled"]:
                self.occ("app:enable", name)
            elif name not in apps["enabled"]:
                self.occ("app:install", name, timeout=600)
        # Keep server-side WOPI traffic on the isolated network. Browsers
        # only see the public HTTPS address supplied by Caddy.
        # Preserve the administrator's original domain and custom entries.
        domains = self.occ("config:system:get", "trusted_domains").splitlines()
        for value in (self.record["domain"], "cloud"):
            if value not in domains:
                self.occ("config:system:set", "trusted_domains", str(len(domains)), "--value="+value)
                domains.append(value)
        self.occ("config:system:set", "allow_local_remote_servers", "--type=boolean", "--value=true")
        self.scope_https()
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
        self.record.update(state=READY, configured=True, desired=True)
        self.save()
        self.publish("ready")

    def health(self):
        """Container liveness alone is insufficient to reopen the proxy."""
        rows = self.containers()
        good = {c["Service"] for c in rows if c["State"] == "running"
                and c["Health"] in ("healthy", "", None)}
        check(good == set(self.spec["services"]), "[AS-2043] Container fehlen oder sind nicht gesund.")
        self.verify_addresses({"cloud", "office", "harp", "cron"})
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
                atomic(path, new_credential(name).encode(), 0o400 if name in ("setup", "harp") else 0o444)
            check(valid_credential(name, self.secret(name)), "[AS-2048] Ungültiges Secret.")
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

    def allowed(self, action):
        """Refuse implicit restarts and retries of an unfinished migration."""
        r = self.record
        if r.get("interrupted") == "purge":
            raise StorageError("[AS-2083] Löschung unterbrochen. Verbliebene Daten am Server prüfen.")
        if r.get("pending") or r.get("interrupted") in ("update", "recover"):
            check(action == "recover", "[AS-2068] Wiederherstellung vor weiteren Aktionen prüfen.")
        elif action == "recover":
            check(r.get("interrupted"), "[AS-2087] Kein unterbrochener Auftrag zur Wiederherstellung.")
        elif action == "install":
            check(not r.get("installed"), "[AS-2069] Bereits installiert.")
        elif action in ("dump", "check", "update", "defaults", "repair"):
            check(r.get("desired") and r.get("configured") and r["state"] == READY,
                  "[AS-2070] Paket ist nicht betriebsbereit.")
        elif action in ("start", "restart", "stop", "monitor"):
            check(r.get("installed"), "[AS-2071] Paket nicht installiert.")

    def due(self, now):
        """The timer only acts in the current local slot. No daytime update catch-up."""
        r = self.record
        if not r.get("installed") or not r.get("desired"):
            return None
        if r.get("pending") or r.get("updating") or r.get("operation"):
            return None
        if r.get("interrupted"):
            # Earlier versions marked a failed boot as permanently interrupted.
            # Only the known pre-migration conflict may enter the normal guarded
            # start path. Never clear a marker or trigger checkpoint recovery here.
            legacy_conflict = (r["interrupted"] == "start" and r.get("configured")
                               and not r.get("front_range")
                               and r.get("error", "").startswith("[AS-2091]"))
            if not legacy_conflict:
                return None
        # A running legacy installation also needs one controlled start.
        # Mark completion only after a successful launch, never on a stop.
        if r.get("front_range") != FRONT["ip_range"]:
            return "start"
        if r.get("boot") != boot_id() or not ROUTE.exists():
            return "start"
        # A global storage job may have stopped and restarted the engine.
        # No Docker restart policy may bypass the persisted desired state.
        running = {c["Service"] for c in self.containers() if c["State"] == "running"}
        required = set(self.spec["services"]) if r.get("configured") else {"db", "redis", "cloud"}
        if not required <= running:
            return "start"
        if not r.get("configured"):
            return "monitor" if self.installed() else None
        cfg = r["settings"]
        if now.minute == 0:
            today = now.date().isoformat()
            if cfg["automatic"] and now.hour == cfg["hour"] and r.get("update_slot") != today:
                r["update_slot"] = today
                return "update"
            slot = now.strftime("%Y%m%d%H")
            if cfg["scheduled"] and now.hour % cfg["interval"] == 0 and r.get("dump_slot") != slot:
                r["dump_slot"] = slot
                return "dump"
        if now.minute % 5 == 0:
            try:
                self.health()
                if r.get("error", "").startswith(("[AS-2103]", "[AS-2104]")):
                    r["error"] = ""
                    self.save()
                current = READY
            except StorageError as problem:
                if str(problem).startswith(("[AS-2103]", "[AS-2104]")):
                    raise
                current = "Eingeschränkter Betrieb"
            if r["state"] != current:
                r["state"] = current
                self.save()

            # Use a freshly verified version. Scheduled exports and updates
            # retain priority at the top of the hour.
            version = r.get("version")
            if current == READY and version:
                # Include the policy revision so a running site also receives
                # new defaults when its Nextcloud version stays unchanged.
                if r.get("defaults_version") != version or r.get("redo_policy_mib") != REDO_MIB:
                    return "defaults"
                if now.hour == cfg["hour"] and r.get("repair_attempt") != version:
                    return "repair"
        return None

    def tune_redo_log(self):
        """Resize small redo logs online without stopping active clients."""
        self.step("MariaDB · Größe des InnoDB-Redo-Logs prüfen")
        # Use the existing private client file. No password reaches argv.
        client = ("exec", "-T", "db", "mariadb", "--defaults-extra-file=/run/secrets/client.cnf",
                  "--batch", "--skip-column-names", "--execute")
        query = "SELECT @@GLOBAL.innodb_log_file_size"
        current = self.compose(*client, query)
        target = REDO_MIB * 1024 * 1024
        error = "[AS-2106] InnoDB-Redo-Log nicht bestätigt. Größe und freien Platz im Docker-Pool prüfen."
        check(current.isdecimal(), error)
        if int(current) >= 128 * 1024 * 1024:
            return

        # MariaDB 11.4 supports dynamic resizing. Leave room for a temporary
        # replacement file and never delete or edit ib_logfile0 ourselves.
        self.guard(GIB + target)
        self.step(f"MariaDB · InnoDB-Redo-Log auf {REDO_MIB} MiB vergrößern")
        self.compose(*client, f"SET GLOBAL innodb_log_file_size = {target}", timeout=300)
        check(self.compose(*client, query) == str(target), error)

    def apply_defaults(self):
        """Upgrade existing installations without overwriting local choices."""
        self.step("Nextcloud · HTTPS auf den Caddy-Proxy begrenzen")
        self.scope_https()
        self.step("Nextcloud · Wartungsfenster, Telefonregion und Server-ID prüfen")
        # Nextcloud uses UTC for its four-hour cron window. Artimes has one
        # PHP web server. Its stable numeric ID is unrelated to instanceid.
        for key, kind, value in (("maintenance_window_start", "integer", "0"),
                                 ("default_phone_region", "string", "DE"),
                                 ("serverid", "integer", "1")):
            current = self.occ("config:system:get", key, "--default-value=unset")
            if current in ("unset", "") or (key == "serverid" and current == "-1"):
                self.occ("config:system:set", key, "--type=" + kind, "--value=" + value)

        # A running installation can still have the previous Caddy route
        # after an Artimes update. Reapply it before recording success.
        with proxy_config.LOCK:
            expected = site(self.record["domain"], self.spec["ports"])
            if ROUTE.read_text(encoding="utf-8") != expected:
                self.publish_locked("ready")
        self.tune_redo_log()
        self.record.update(defaults_version=self.record["version"], redo_policy_mib=REDO_MIB)

    def repair_mimetypes(self):
        """Run the full expensive OCC repair once per Nextcloud release."""
        r = self.record
        # A lost Docker client does not prove that PHP stopped. Persist the
        # attempt before exec and never start another copy on the next tick.
        r["repair_attempt"] = r["version"]
        r["repair_warning"] = "Abschluss der Nextcloud-Reparatur unbestätigt. Protokoll und MIME-Migrationen prüfen."
        self.step("Nextcloud · Aufwendige Reparaturen einschließlich MIME-Migrationen")
        self.occ("maintenance:repair", "--include-expensive", "--no-interaction", timeout=14400)
        r.pop("repair_warning", None)
        self.step("Nextcloud · Reparaturen abgeschlossen")

    def perform(self, action, domain):
        import checkpoints
        r = self.record
        if action == "install":
            self.install(domain)
        elif action == "defaults":
            self.apply_defaults()
        elif action == "repair":
            self.repair_mimetypes()
        elif action == "monitor":
            self.configure()
        elif action in ("start", "restart"):
            if action == "restart":
                self.publish("off")
                self.compose("stop", timeout=300)
            self.step("Gespeicherte Docker-Images prüfen")
            self.ensure_images()
            if r.get("configured"):
                self.reopen()
            else:
                self.prepare_cloud()
                if self.installed():
                    self.configure()
                else:
                    self.publish("setup")
                    r.update(state=PENDING, desired=True)
        elif action in ("stop", "remove", "purge"):
            r["desired"] = False
            self.save()
            self.publish("off")
            if action == "stop":
                self.compose("stop", timeout=300)
                r["state"] = "Gestoppt"
            else:
                check(not self.external(), "[AS-2062] ExApps oder weitere Container vorhanden.")
                self.compose("down", timeout=600)
                r.update(installed=False, state="Entfernt · Daten erhalten")
                if action == "purge":
                    self.purge()
        elif action == "dump":
            self.backup()
        elif action in ("check", "update"):
            self.update(action == "check")
        elif action == "recover":
            if r.get("pending"):
                self.restore()
            elif (r.get("interrupted") == "recover" and r.get("installed") and r.get("desired")
                  and not r.get("configured") and not r.get("updating")):
                # Older releases recorded a failed wizard retry as "recover".
                # This narrow case has no migration or checkpoint to restore.
                self.perform("start", "")
            else:
                check(r.get("interrupted") not in ("update", "recover", "purge"),
                      "[AS-2072] Kein sicherer Rücksetzpunkt. Manuelle Prüfung erforderlich.")
                if not r.get("installed"):
                    self.install(r.get("domain", ""))
                else:
                    self.perform("start" if r.get("desired") else "stop", "")
        if action in ("install", "start", "restart") and r.get("desired"):
            r["front_range"] = FRONT["ip_range"]
        r["boot"] = boot_id()

    def backup(self):
        from backups import dump
        try:
            return dump(self)
        except Exception:
            self.record["dump_error"] = "Datenbanksicherung fehlgeschlagen. Letzten Erfolg prüfen."
            self.save()
            raise

    def reopen(self, publish=True):
        # The proxy stays closed until migrations and functional checks pass.
        self.up("db", "redis")
        # Reserve both fixed addresses before starting dynamic clients.
        self.up("cloud", "office")
        self.up("harp")
        result = json.loads(self.occ("status", "--output=json"))
        check(result["installed"] and not result["needsDbUpgrade"],
              "[AS-2073] Datenbankmigration ausstehend.")
        if result["maintenance"]:
            self.occ("maintenance:mode", "--off")
        self.up("cron")
        self.health()
        if publish:
            self.publish("ready")
        self.record.update(desired=True, state=READY)

    def update(self, only_check):
        import checkpoints
        r = self.record
        self.step("Freigegebene Images und App-Versionen prüfen")
        old = self.deployment()["images"]
        check(not self.external(), "[AS-2062] ExApps oder fremde Container. Update zurückgestellt.")
        self.guard(5 * GIB)
        new = resolve_images(self.spec)
        verify_versions(old, new)
        apps = self.occ("app:update", "--showonly", timeout=300)
        changed = new != old or bool(re.search(r"\bnew version available\b", apps, re.I))
        r.update(update=changed, checked=timestamp())
        if only_check or not changed:
            return
        self.step("Schreibzugriffe und Cron anhalten")
        r.update(state="Update läuft", updating=True)
        self.save()
        self.publish("off")
        self.compose("stop", "cron", timeout=180)
        self.occ("maintenance:mode", "--on")
        r["protected_dump"] = self.backup()["name"]
        self.step("Konsistenten Wiederherstellungspunkt erzeugen")
        self.compose("stop", timeout=600)
        point = checkpoints.create(self)
        try:
            self.step("Container ersetzen und Migration prüfen")
            self.guard(5 * GIB)
            self.deploy(new)
            self.up("db", "redis")
            self.up("cloud")
            if json.loads(self.occ("status", "--output=json")).get("needsDbUpgrade"):
                self.occ("upgrade", "--no-interaction", timeout=1800)
            self.occ("maintenance:mode", "--off")
            if apps:
                self.occ("app:update", "--all", timeout=1200)
            self.reopen(publish=False)
        except Exception:
            self.restore()
            return
        r.setdefault("points", []).append(point)
        r.update(pending=None, protected_dump=None, update=False, interrupted="", operation="", updating=False)
        self.save()
        # Only expose new writes after committing the successful checkpoint.
        self.publish("ready")
        checkpoints.prune(self)

    def restore(self):
        import checkpoints
        self.record["state"] = "Wiederherstellung läuft"
        self.step("Vollständigen vorherigen Paketstand wiederherstellen")
        self.publish("off")
        checkpoints.rollback(self)
        self.record.setdefault("points", []).append(self.record["pending"])
        self.record.update(pending=None, update=True, updating=False)
        self.record["settings"]["automatic"] = False
        self.record["warning"] = "Update fehlgeschlagen. Vorherigen Stand wiederhergestellt. Automatik pausiert."
        self.record.update(interrupted="", operation="")
        self.save()
        self.publish("ready")

    def details(self):
        from backups import list_dumps
        dumps = list_dumps(self)
        now = datetime.now().astimezone()
        config = self.record["settings"]
        result = dict(dumps=dumps, bytes=sum(d["size"] for d in dumps), containers=[], logs=[],
                      backup_paths=[str(self.base / name) for name in self.spec["backup"]])
        if not self.record.get("installed") or not (self.state / "compose.json").exists():
            return result
        if config["scheduled"] and self.record.get("desired"):
            for ahead in range(1, 25):
                when = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=ahead)
                if when.hour % config["interval"] == 0:
                    result["next"] = when.strftime("%d.%m.%Y %H:%M")
                    break
        result.update(containers=self.containers(), external=self.external())
        # ExApps are observational only. A matching name is a hint, never a
        # grant of ownership for an update, stop or delete operation.
        result["exapps"] = []
        for cid in result["external"]:
            name = run(*DOCKER, "inspect", "--format", "{{.Name}}", cid).lstrip("/")
            if name.startswith("nc_app_"):
                result["exapps"].append(name)
        result["external_volumes"] = [v for v in run(*DOCKER, "volume", "ls", "-q").splitlines()
                                      if v.startswith("nc_app_")]
        result["deployment"] = self.deployment()
        # Use the actual runtime status, not just the presence of a container.
        for row in result["containers"]:
            # Query only safe scalar fields. Full inspect output includes
            # environment variables, mount paths and other private data.
            fields = "{{.RestartCount}} {{.State.ExitCode}} {{.State.OOMKilled}} {{.State.StartedAt}} {{.State.FinishedAt}}"
            restarts, code, oom, started, finished = run(*DOCKER, "inspect", "--format", fields, row["ID"]).split()
            row["restarts"] = int(restarts)
            if row["State"] == "exited":
                row.update(exit_code=int(code), oom=oom == "true", finished=finished)
                if row["Service"] == "cloud" and code == "1" and not self.record.get("configured"):
                    result["setup_error"] = self.setup_diagnostic(started)
        result["snapshot_bytes"] = int(run("du", "-s", "-B1", str(self.base / "snapshots")).split()[0])
        ids = [row["ID"] for row in result["containers"] if row["State"] == "running"]
        if ids:
            stats = run(*DOCKER, "stats", "--no-stream", "--no-trunc", "--format", "{{json .}}", *ids)
            by_id = {row["ID"]: row for row in map(json.loads, stats.splitlines())}
            for row in result["containers"]:
                values = by_id.get(row["ID"])
                if values:
                    row["resources"] = values["CPUPerc"]+" CPU · "+values["MemUsage"]+" RAM"
        # Expose only known event classes. Free-form log text can contain
        # HTTP credentials, query strings, user names and database errors.
        for line in self.compose("logs", "--no-color", "--tail", "20").splitlines():
            source, _, text = line.partition("|")
            level = re.search(r"\b(error|fatal|warning|critical|notice|info)\b", text, re.I)
            if level and re.fullmatch(r"[a-z0-9._ -]+", source):
                result["logs"].append(source.strip()+" · "+level[1].upper())
        return result

    def purge(self):
        """Delete only the recorded package subvolumes and identified dump files."""
        import checkpoints
        from backups import list_dumps
        self.guard()
        self.owned()
        check(not self.record.get("failed_tree") and not self.record.get("pending"),
              "[AS-2074] Wiederherstellungsdaten erfordern manuelle Prüfung.")
        check(checkpoints.verify_tree(self.state) == self.record["state_uuid"],
              "[AS-2064] Paket-Subvolume geändert.")
        snapshots = [checkpoints.verified(self, point) for point in self.record.get("points", [])]
        dumps = list_dumps(self)
        folder = self.base / "backup/database"
        allowed = {d["name"] for d in dumps}
        allowed |= {d["name"] + ".json" for d in dumps}
        latest = folder / "latest.sql.zst"
        if latest.is_symlink():
            allowed.add(latest.name)
        check({p.name for p in folder.iterdir()} == allowed and
              set((self.base / "snapshots").iterdir()) == set(snapshots) and
              {p.name for p in self.base.iterdir()} == {"owner","snapshots","backup","state"} and
              list(folder.parent.iterdir()) == [folder], "[AS-2075] Fremde Paketdateien. Löschen gesperrt.")
        for path in [*snapshots, self.state]:
            run("btrfs", "subvolume", "delete", str(path))
        for name in allowed:
            (folder / name).unlink()
        folder.rmdir()
        folder.parent.rmdir()
        (self.base / "snapshots").rmdir()
        (self.base / "owner").unlink()
        self.base.rmdir()
        self.record.clear()
        from applications import DEFAULT
        self.record.update(state="Nicht installiert", settings=DEFAULT.copy())


def boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def verify_versions(old: dict, new: dict):
    """Only the catalogue can advance a major. Reject skips and database jumps."""
    for service, key in (("cloud", "NEXTCLOUD_VERSION"), ("db", "MARIADB_VERSION")):
        if old[service] == new[service]:
            continue
        def version(ref):
            env = json.loads(run(*DOCKER, "image", "inspect", ref))[0]["Config"]["Env"]
            value = next((v.split("=", 1)[1] for v in env if v.startswith(key+"=")), "")
            match = re.search(r"(\d+)\.(\d+)\.(\d+)", value)
            check(match, "[AS-2076] Image-Version nicht eindeutig.")
            return tuple(map(int, match.groups()))
        before, after = version(old[service]), version(new[service])
        check(after >= before and after[0] <= before[0]+1, "[AS-2077] Versionssprung gesperrt.")
        if service == "db":
            check(before[:2] == after[:2], "[AS-2078] MariaDB-Reihenwechsel gesperrt.")
