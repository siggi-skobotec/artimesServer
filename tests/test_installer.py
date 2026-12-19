# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Exercise the check-only path against synthetic OS and package observations."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASH = os.environ.get("TEST_BASH") or shutil.which("bash")
SCRIPT = (ROOT / "install.sh").read_text(encoding="utf-8")
# Never execute installation steps, even if a test accidentally selects a write mode.
CHECK, boundary, _ = SCRIPT.partition("\nprepare_host\n")
if not boundary:
    raise RuntimeError("Installer boundary changed; review the test harness.")
# Truncate before installation, redirect absolute paths, and mock OS utilities.
CHECK = (CHECK.replace("EUID", "TEST_UID")
         .replace("[[ -r /etc/os-release ]]", "[[ -r install.sh ]]")
         .replace("[[ -d /run/systemd/system ]]", "[[ -d tests ]]")
         .replace("/opt/artimes", "tests/absent-base")
         .replace("/etc/artimes", "tests/absent-conf")
         .replace("/etc/docker", "tests/absent-docker")
         .replace("/etc/containerd", "tests/absent-runtime")
         .replace("/var/lib/docker", "tests/absent-images")
         .replace("/var/lib/containerd", "tests/absent-layers")
         .replace("/run/docker.sock", "tests/absent-docker-socket")
         .replace("/run/containerd", "tests/absent-runtime-socket")
         .replace("/etc/apt", "tests/absent-apt")
         .replace("/var/lib/artimes-web", "tests/absent-web-state")
         .replace("/var/lib/artimes-storage", "tests/absent-storage")
         .replace("/etc/caddy", "tests/absent-caddy")
         .replace("/var/lib/caddy", "tests/absent-caddy-data")
         .replace("/etc/systemd/system", "tests/absent-units")
         .replace("/run/artimes", "tests/absent-run")
         .replace("/usr/local/bin/artimesctl", "tests/absent-cli")
         .replace("[[ -e .git ]]", "[[ -e tests/absent-git ]]")
         .replace("|| -e .git ]]", "|| -e tests/absent-git ]]")
         .replace("${0##*/}", "install.sh"))
MOCK = r"""
dirname() { echo .; }
grep() { [[ $TEST_OS == ubuntu ]]; }
dpkg-query() { if [[ $3 == ubuntu-server && $TEST_OS == ubuntu ]]; then echo installed; fi; }
systemctl() { return 1; }
ss() { echo "$LISTENER"; }
getent() { return 2; }
sha256sum() { echo fixture; }
cut() { echo fixture; }
apt-get() { exit 99; }
flock() { exit 99; }
stat() { exit 99; }
useradd() { exit 99; }
groupadd() { exit 99; }
ip() { exit 99; }
git() { [[ $* == 'clone --single-branch --branch main -- https://github.com/siggi-skobotec/artimesServer.git artimesServer' ]]; }
cmp() { [[ $* == '-s -- install.sh artimesServer/install.sh' ]]; }
install() { exit 99; }
id() { exit 99; }
readlink() { exit 99; }
"""


@unittest.skipUnless(BASH, "Bash required")
class Installer(unittest.TestCase):
    """Run Bash against shell functions standing in for privileged host tools."""

    def run_check(self, *args, uid="0", system="ubuntu", listener=""):
        return subprocess.run([BASH, "--noprofile", "--norc", "-s", "--", *args],
                              input=MOCK + CHECK,
                              cwd=ROOT, env=dict(os.environ, TEST_UID=uid, TEST_OS=system,
                                                 LISTENER=listener), encoding="utf-8",
                              errors="replace", timeout=15, capture_output=True)

    def test_syntax(self):
        for file in ("install.sh", "src/artimesctl", "tests/lab.sh", "tests/restore-lab.sh"):
            subprocess.run([BASH, "-n", file], cwd=ROOT, check=True)

    def test_step_three_progress_preserves_exit_code(self):
        # Exercise only the timer with a harmless synthetic foreground job.
        helper = SCRIPT.split("run_with_status() {",1)[1].split("prepare_release() {",1)[0]
        body = "run_with_status() {" + helper.replace("started + 10","started + 1")
        body += """
step="Testschritt"
slow_job() { sleep 2; return 37; }
run_with_status slow_job
"""
        result = subprocess.run([BASH,"--noprofile","--norc","-s"],input=body,cwd=ROOT,
                                encoding="utf-8",capture_output=True,timeout=10)
        self.assertEqual(result.returncode,37,result.stderr)
        self.assertIn("Testschritt läuft seit",result.stdout)

    def test_default_only_checks(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("HTTPS auf allen Netzwerkschnittstellen, TCP 8443", result.stdout)
        self.assertIn("Nachzuinstallieren", result.stdout)
        self.assertNotIn("erfolgreich installiert", result.stdout)
        self.assertIn("Vorprüfung ohne Installation", result.stdout)
        self.assertNotIn("[1/6]", result.stdout)
        self.assertNotIn("\x1b", result.stdout)

    def test_runtime_interlocks_precede_apt(self):
        # Stop exactly at the simulated Docker package installation. All
        # destinations are temporary, including repository and key files.
        definitions = SCRIPT.split('\nparse_arguments "$@"', 1)[0]
        definitions = definitions.replace("/etc/apt", "$lab/apt")
        scenario = r"""
lab="$LAB"
units="$lab/units"
base="$lab/base"
etc="$lab/etc"
mkdir -p "$base" "$etc" "$units" "$lab/apt/sources.list.d"
dpkg() { echo amd64; }
install() { mkdir -p "$4"; }
chmod() { return 0; }
installed() { return 1; }
systemctl() { [[ $1 == daemon-reload ]]; }
curl() { touch "$6"; }
gpg() { echo "fpr:::::::::9DC858229FC7DD38854AE2D88D81803C0EBFCD88:"; }
apt-get() {
    for service in docker.socket docker.service containerd.service; do
        file="$units/$service.d/10-artimes-runtime.conf"
        grep -q '^ConditionPathExists=/etc/artimes/docker-pool.json' "$file"
        grep -q '^ExecStartPre=.*docker_host.py' "$file"
    done
    [[ ! -e $etc/docker-pool.json ]]
    if [[ $1 == install ]]; then
        echo "startup blocked before Docker install"
        exit 0
    fi
}
prepare_docker
"""
        with tempfile.TemporaryDirectory(dir=ROOT / "tests") as tmp:
            result = subprocess.run([BASH, "--noprofile", "--norc", "-s"], cwd=ROOT,
                                    input=definitions+scenario, encoding="utf-8", capture_output=True,
                                    timeout=15, env=dict(os.environ, LAB=Path(tmp).relative_to(ROOT).as_posix()))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("startup blocked", result.stdout)

    def test_failed_account_setup(self):
        # Use the actual EXIT trap with a simulated account failure. The
        # installation workflow is cut off before any host changes can run.
        definitions, marker, workflow = CHECK.partition('\nparse_arguments "$@"')
        self.assertTrue(marker)
        scenario = """
preflight() { return 0; }
dirname() { echo .; }
"""
        failure = """
step="Webkonten einrichten oder prüfen"
exit 7
"""
        result = subprocess.run(
            [BASH, "--noprofile", "--norc", "-s", "--", "--install"],
            input=definitions + scenario + '\nparse_arguments "$@"' + workflow + failure,
            cwd=ROOT, timeout=15, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, 7)
        self.assertIn("INSTALLATION ABGEBROCHEN", result.stderr)
        self.assertIn("Webkonten", result.stderr)
        self.assertNotIn("\x1b", result.stderr)
        self.assertIn("sudo bash install.sh --install", result.stderr)
        self.assertNotIn("erfolgreich installiert", result.stdout)

    def test_completion(self):
        # Exercise only the final message. Supply the domain and login links
        # locally so no configuration file or network interface is needed.
        definitions, marker, _ = SCRIPT.partition('\nparse_arguments "$@"')
        self.assertTrue(marker)
        scenario = r"""
python=mock_addresses
release=tests
cat() { echo ""; }
mock_addresses() { echo "$LINK"; }
show_completion
"""
        link = "https://192.168.1.50:8443/login"
        for address in (link, ""):
            result = subprocess.run(
                [BASH, "--noprofile", "--norc", "-s"],
                input=definitions + scenario, cwd=ROOT, timeout=15,
                env=dict(os.environ, LINK=address), encoding="utf-8",
                capture_output=True, check=True)
            self.assertIn("erfolgreich installiert", result.stdout)
            self.assertNotIn("\x1b", result.stdout)
            if address:
                self.assertIn("Browser", result.stdout)
                self.assertTrue(result.stdout.rstrip().endswith(link))
            else:
                self.assertIn("Keine LAN-Adresse", result.stdout)
                self.assertNotIn("https://", result.stdout)

    def test_download_without_privileges(self):
        # The mock accepts only the expected clone command and local comparison.
        self.assertNotEqual(self.run_check("--download").returncode, 0)
        result = self.run_check("--download", uid="1000")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sudo bash install.sh --check", result.stdout)
        self.assertNotIn("Nachzuinstallieren", result.stdout)

    def test_release_paths(self):
        # The installed tree is flat. Detect collisions before two source files
        # can silently overwrite each other in a release directory.
        names = SCRIPT.split("\nfiles=(", 1)[1].split(")", 1)[0].split()
        self.assertTrue(all((ROOT / path).is_file() for path in names))
        flat = {Path(path).name for path in names}
        self.assertEqual(len(names), len(flat))
        self.assertTrue({"artimesctl", "cli.py", "daemon.py", "web.py", "dashboard.tpl",
                         "style.css", "deploy.py", "storage.py", "linux_storage.py", "storage.tpl", "pools.tpl",
                         "applications.py", "packages_host.py", "docker_host.py", "nextcloud.py", "nextcloud.json",
                         "docker.tpl", "private.js", "artimes-packages.timer", "artimes-packages.service",
                         "backups.py", "checkpoints.py", "requirements.txt", "artimes-rctrl.service", "artimes-caddy.conf", "https_config.py",
                         "artimes-web.service", "LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"} <= flat)

    def compare_revisions(self, relation, mode="--install"):
        # Only load function definitions. All Git answers and both commit IDs
        # are synthetic so this works without fetching or editing a checkout.
        definitions, marker, _ = SCRIPT.partition('\nparse_arguments "$@"')
        self.assertTrue(marker)
        definitions = definitions.replace("[[ -e .git ]]", "[[ -d tests ]]")
        scenario = r"""
previous=tests/previous
mode=$1
relation=$2
old=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
new=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
cat() { echo "$old"; }
file_digest() { echo fixture; }
git_read() {
    case "$1" in
        rev-parse) echo "$new" ;;
        branch) echo main ;;
        status) if [[ $relation == dirty ]]; then echo modified; fi ;;
        merge-base)
            if [[ $relation == newer ]]; then
                [[ $3 == "$old" && $4 == "$new" ]]
            elif [[ $relation == older ]]; then
                [[ $3 == "$new" && $4 == "$old" ]]
            else
                return 1
            fi
            ;;
        *) exit 99 ;;
    esac
}
select_release
"""
        return subprocess.run(
            [BASH, "--noprofile", "--norc", "-s", "--", mode, relation],
            input=MOCK + definitions + scenario, cwd=ROOT, timeout=15,
            capture_output=True, encoding="utf-8", errors="replace")

    def test_repeat_install_advances_only_clean_main(self):
        result = self.compare_revisions("newer")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Neuerer Stand", result.stdout)
        self.assertIn("Downgrade", self.compare_revisions("older", "--update").stderr)
        self.assertIn("Lokale Git-", self.compare_revisions("dirty").stderr)

    def test_unknown_order_requires_explicit_update(self):
        self.assertNotEqual(self.compare_revisions("unknown").returncode, 0)
        preview = self.compare_revisions("unknown", "--check")
        self.assertIn("--update", preview.stdout)
        self.assertEqual(self.compare_revisions("unknown", "--update").returncode, 0)

    def test_port(self):
        result = self.run_check("--check", "--port", "9090")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TCP 9090", result.stdout)
        self.assertIn("belegt", self.run_check(listener="occupied").stderr)
        self.assertNotEqual(self.run_check("--port", "0").returncode, 0)

    def test_unsupported(self):
        self.assertIn("Ubuntu Server", self.run_check(system="other").stderr)
        self.assertIn("sudo", self.run_check(uid="1").stderr)
        self.assertNotEqual(self.run_check("--install", "--check").returncode, 0)
