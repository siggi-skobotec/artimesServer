#!/bin/bash
# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
#
# Run only from a reviewed ArtimesServer source tree on an Ubuntu lab server.
# The workflow at the bottom separates the read-only checks from installation.
# All paths below refer to SYSTEM. Never enumerate or modify customer disks.

set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
umask 022

base=/opt/artimes
etc=/etc/artimes
units=/etc/systemd/system
proxy_unit="$units/caddy.service.d/artimes-caddy.conf"
ca=/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt
services=(artimes-rctrl.service artimes-web.service)

# Keep the release flat so old launchers and the documented recovery procedure
# work across source tree reorganizations. Each basename must be unique.
files=(
    LICENSE NOTICE docs/THIRD_PARTY_NOTICES.md
    install.sh src/requirements.txt src/deploy.py src/artimesctl
    src/cli.py src/auth.py src/inventory.py src/daemon.py src/n1_leds.py src/system_admin.py src/system.tpl
    src/packages_host.py packages/nextcloud/nextcloud.json src/applications.py
    systemd/artimes-packages.timer systemd/artimes-packages.service
    src/network.py src/network_probe.py src/proxy_config.py src/network.tpl
    src/ddns.py src/ddns.tpl src/ddns.js systemd/artimes-ddns.service
    src/docker.tpl src/private.js
    src/nextcloud.py
    src/resources.py src/health.py src/health.php src/probes.py src/backup_health.py
    src/applications.tpl src/applications.js
    src/backups.py src/data_backup.py packages/restic/restic.json
    src/checkpoints.py
    src/docker_host.py
    src/storage.py src/linux_storage.py src/storage.tpl src/pools.tpl
    src/https_config.py src/web.py src/dashboard.tpl src/layout.tpl src/layout.js
    src/artimes-bibliothek.png src/artimes-icons.svg src/warning.svg src/chevron-right.svg
    src/style.css src/usage.js
    systemd/artimes-rctrl.service systemd/artimes-web.service
    systemd/artimes-caddy.conf
)
release_files=("${files[@]##*/}")

# A missing mode always means inspection, even on an already installed host.
mode=--check
port=''
previous=-
revision=lokal
missing=()
proxy_added=no


heading() {
    # Check the actual destination so redirected output and error logs stay
    # readable. Separators and labels also work on monochrome terminals.
    local title=$1
    local style=${2:-36}
    local line='------------------------------------------------------------'

    printf '\n%s\n' "$line"
    if [[ -t 1 && ${TERM:-dumb} != dumb && -z ${NO_COLOR:-} ]]; then
        printf '\033[1;%sm%s\033[0m\n' "$style" "$title"
    else
        printf '%s\n' "$title"
    fi
    printf '%s\n\n' "$line"
}


fail() {
    printf 'Fehler: %s\n' "$*" >&2
    exit 1
}


report_failure() {
    # Preserve the original error above this summary. Never print the failed
    # command or its arguments, which may contain sensitive information.
    local code=$1
    if ((code == 0)); then
        return
    fi

    {
        heading "ARTIMESSERVER – INSTALLATION ABGEBROCHEN" 31
        echo "Fehlgeschlagener Schritt: $step (Fehlercode $code)"
        echo "Bitte die Fehlermeldung oben prüfen und die Ursache beheben."
        echo "Danach erneut im Projektordner ausführen:"
        echo "  sudo bash install.sh $mode"
    } >&2
}


parse_arguments() {
    local chosen=no

    while (($#)); do
        case "$1" in
            --check|--install|--update|--fetch|--download)
                if [[ $chosen == yes ]]; then
                    fail "Nur einen Modus auswählen"
                fi
                chosen=yes
                mode=$1
                ;;
            --port)
                shift
                if (($# == 0)); then
                    fail "Port fehlt"
                fi
                port=$1
                ;;
            *)
                fail "Aufruf: bash install.sh [--check|--install|--update|--fetch|--download] [--port ZAHL]"
                ;;
        esac
        shift
    done
}


# Git writes belong to the checkout owner. Neither command executes the newly
# downloaded installer or changes the live installation.
download_source() {
    if ((EUID == 0)); then
        fail "Download ohne sudo ausführen"
    fi
    if [[ -n $port ]]; then
        fail "Port erst bei der Installation angeben"
    fi
    if [[ -e artimesServer || -L artimesServer || -e .git ]]; then
        fail "Bitte ein neues Downloadverzeichnis verwenden"
    fi

    command -v git >/dev/null || fail "Für den Download Git installieren"
    git clone --single-branch --branch main -- \
        https://github.com/siggi-skobotec/artimesServer.git artimesServer

    if ! cmp -s -- "${0##*/}" artimesServer/install.sh; then
        fail "Der Installer auf main weicht vom Download ab. Beide Stände prüfen."
    fi
    echo "Quelle in artimesServer prüfen, dann dort sudo bash install.sh --check ausführen."
}


fetch_source() {
    local url changes

    if ((EUID == 0)); then
        fail "Git-Abruf als Eigentümer des Arbeitsbaums ohne sudo ausführen"
    fi
    [[ -e .git ]] || fail "Git-Arbeitsbaum fehlt"
    [[ $(git branch --show-current) == main ]] || fail "Branch main erforderlich"

    changes=$(git status --porcelain)
    [[ -z $changes ]] || fail "Lokale Änderungen zuerst sichern"

    url=$(git remote get-url origin) || fail "Kein Remote konfiguriert"
    case "$url" in
        *@*|*'?'*) fail "Keine Zugangsdaten in der Remote-URL verwenden" ;;
        https://*) ;;
        *) fail "HTTPS-Remote erforderlich" ;;
    esac

    git -c protocol.allow=never -c protocol.https.allow=always \
        fetch --no-tags origin refs/heads/main
    git merge --ff-only FETCH_HEAD
    echo "Quelle prüfen und sudo bash install.sh --check ausführen."
}


# ---- Read-only checks ------------------------------------------------------

installed() {
    local state
    state=$(dpkg-query -W -f='${db:Status-Status}' "$1" 2>/dev/null) || return 1
    [[ $state == installed ]]
}


check_platform() {
    local cmd pkg
    local tools=(dpkg-query apt-get systemctl getent ss sha256sum flock stat
                 useradd groupadd cmp install cut id readlink ip)

    [[ -r /etc/os-release ]] || fail "Ubuntu Server 26.04.x erforderlich"
    grep -Eq '^ID="?ubuntu"?$' /etc/os-release || fail "Nur Ubuntu Server 26.04.x"
    grep -Eq '^VERSION_ID="?26\.04(\.[0-9]+)?"?$' /etc/os-release ||
        fail "Nur Ubuntu Server 26.04.x"

    ((EUID == 0)) || fail "Administrative Rechte erforderlich (sudo)"
    for cmd in "${tools[@]}"; do
        command -v "$cmd" >/dev/null || fail "Systemwerkzeug fehlt: $cmd"
    done
    [[ -d /run/systemd/system ]] || fail "systemd ist nicht aktiv"

    # Version alone cannot distinguish the server and desktop editions.
    if ! installed ubuntu-server; then
        installed ubuntu-server-minimal || fail "Serverprofil nicht eindeutig"
    fi
    for pkg in ubuntu-desktop ubuntu-desktop-minimal kubuntu-desktop xubuntu-desktop; do
        if installed "$pkg"; then
            fail "Desktopprofil erkannt: $pkg"
        fi
    done
}


check_source() {
    local file
    for file in "${files[@]}"; do
        if [[ ! -s $file || ! -f $file || -L $file ]]; then
            fail "Quelldatei fehlt oder unsicher: $file. Bei Einzel-Download zuerst bash install.sh --download ohne sudo ausführen."
        fi
    done
}


# Even a broken symlink is a conflict. Checking just -e would follow the link
# and incorrectly treat a missing target as a safe new path.
reject_link() {
    if [[ -L $1 ]]; then
        fail "Unerwarteter Link: $1"
    fi
}


check_owner() {
    local permissions
    [[ $(stat -c %u "$1") == 0 ]] || fail "Fremder Eigentümer: $1"
    permissions=$(stat -c %a "$1")
    if (( (8#$permissions & 022) != 0 )); then
        fail "Unsichere Schreibrechte: $1"
    fi
}


safe_dir() {
    reject_link "$1"
    [[ -d $1 ]] || fail "Kein Verzeichnis: $1"
    check_owner "$1"
}


check_release() {
    # Old installers already recorded SHA-256 sums in this format.
    safe_dir "$1"
    reject_link "$1/MANIFEST"
    [[ -f $1/MANIFEST ]] || fail "Manifest fehlt: $1"
    check_owner "$1/MANIFEST"
    (cd "$1" && sha256sum --status -c MANIFEST) ||
        fail "Lokale Änderungen oder beschädigter Stand: $1"
}


find_installation() {
    local name
    reject_link "$base"

    if [[ ! -e $base ]]; then
        echo "Keine ArtimesServer-Installation erkannt."
        [[ $mode != --update ]] || fail "Zuerst installieren"

        if getent passwd artimes-web >/dev/null || getent group artimes-web >/dev/null; then
            fail "Fremdes Dienstkonto"
        fi
        for name in "${services[@]}"; do
            if systemctl cat "$name" >/dev/null 2>&1; then
                fail "Fremde Unit: $name"
            fi
        done
        return
    fi

    safe_dir "$base"
    reject_link "$base/.artimes-v1"
    [[ -f $base/.artimes-v1 ]] || fail "Fremde Installation unter $base"
    check_owner "$base/.artimes-v1"

    # An interrupted initial installation can have a marker but no current
    # symlink. Never infer ownership of other files from the marker alone.
    if [[ ! -L $base/current ]]; then
        [[ ! -e $base/current ]] || fail "Ungültiges Releaseziel"
        [[ $mode != --update ]] || fail "Erstinstallation mit --install abschließen"
        echo "Unvollständige Erstinstallation erkannt."
        return
    fi

    safe_dir "$base/releases"
    previous=$(readlink -f "$base/current") || fail "Ungültiges Releaseziel"
    [[ ${previous%/*} == "$base/releases" ]] || fail "Release außerhalb von $base/releases"
    check_release "$previous"

    for name in port accounts.json; do
        [[ -s $etc/$name ]] || fail "Konfiguration fehlt: $etc/$name. Sicherung prüfen."
    done
    getent passwd artimes-web >/dev/null || fail "Bestehendes Dienstkonto fehlt"
    echo "Aktiver Stand: ${previous##*/}"
}


check_settings() {
    local file
    reject_link "$etc"
    if [[ -e $etc ]]; then
        [[ -d $base ]] || fail "Fremdbestand: $etc"
        safe_dir "$etc"
    fi

    # These are persistent operator settings. They have no release defaults
    # to overwrite, and the cleanup step must never treat them as obsolete.
    for file in "$etc/port" "$etc/accounts.json" "$etc/domain"; do
        reject_link "$file"
        if [[ -e $file ]]; then
            [[ -f $file ]] || fail "Unbekannter Dateityp: $file"
            check_owner "$file"
        fi
    done

    if [[ -f $etc/accounts.json ]]; then
        if [[ $(stat -c '%a:%G' "$etc/accounts.json") != 640:artimes-web ]]; then
            fail "Kontodatei muss root:artimes-web 0640 gehören"
        fi
    fi
}


# A stub left by a failed upgrade does not identify the active port owner.
previous_has_proxy() {
    if [[ $previous == - ]]; then
        return 1
    fi
    grep -Eq '^[0-9a-f]{64}  artimes-caddy\.conf$' "$previous/MANIFEST"
}


check_service_paths() {
    local path name
    local paths=(/run/artimes /run/artimes-web /run/artimes-https
                 /usr/local/bin/artimesctl "$units/artimes-web.service"
                 "$units/artimes-rctrl.service" "$units/caddy.service.d" "$proxy_unit")

    for path in "${paths[@]}"; do
        reject_link "$path"
        if [[ -e $path && ! -d $base ]]; then
            fail "Fremdbestand: $path"
        fi
    done

    # systemd creates the private state directory for display preferences.
    # Refuse unrelated directories before systemd can change their ownership.
    local state=/var/lib/artimes-web
    reject_link "$state"
    if [[ -e $state ]]; then
        [[ -d $base && -d $state ]] || fail "Fremdbestand: $state"
        [[ $(stat -c '%U:%G:%a' "$state") == artimes-web:artimes-http:700 ]] ||
            fail "Eigentümer und Rechte des Anzeigeverzeichnisses prüfen: $state"
    fi

    # A failed job may need a new release to recover. Only an explicit
    # update may proceed, holding the same /opt lock as the storage worker.
    # Never remove the boot interlock or resume work during installation.
    local journal=/var/lib/artimes-storage
    reject_link "$journal"
    if [[ -e $journal ]]; then
        [[ -d $base ]] || fail "Fremdbestand: $journal"
        safe_dir "$journal"
        [[ $(stat -c %a "$journal") == 700 ]] || fail "Journalrechte prüfen: $journal"
        reject_link "$journal/maintenance"
        if [[ -e $journal/maintenance ]]; then
            if [[ $mode == --install ]]; then
                fail "Speicherwartung aktiv. Für einen angehaltenen Auftrag --update verwenden."
            fi
            reject_link "$journal/storage.json"
            python3 -IB src/deploy.py check-maintenance "$journal"
            echo "Speicherauftrag angehalten. Die Wartung bleibt nach dem Update aktiv."
            echo "Anschließend unter Speicherverwaltung den Auftrag prüfen und fortsetzen."
        fi
    fi

    for name in "${services[@]}"; do
        reject_link "$units/$name.d"
        [[ ! -e $units/$name.d ]] || fail "Lokale Unit-Ergänzungen prüfen: $name"
    done

    # A missing override is repairable only if the active release recorded it.
    # Inspect any remaining directory for local extensions before proceeding.
    if [[ -e $units/caddy.service.d ]]; then
        safe_dir "$units/caddy.service.d"
        for path in "$units/caddy.service.d/"*.conf; do
            if [[ ! -e $path && ! -L $path ]]; then
                continue  # Bash leaves an unmatched glob unchanged.
            fi
            [[ $path == "$proxy_unit" ]] || fail "Lokale Caddy-Ergänzung prüfen: $path"
        done
    fi

    if [[ -f $proxy_unit ]]; then
        return
    fi
    if previous_has_proxy; then
        return
    fi

    # A previous SSH-only release has no proxy. Do not silently take over a
    # Caddy instance that was independently installed for another application.
    if installed caddy || systemctl cat caddy.service >/dev/null 2>&1; then
        fail "Vorhandene Caddy-Installation. Keine automatische Übernahme."
    fi
    if getent group artimes-http >/dev/null; then
        fail "Fremde Gruppe artimes-http"
    fi
    for path in /etc/caddy /var/lib/caddy "$units/caddy.service.d"; do
        [[ ! -e $path ]] || fail "Fremde Caddy-Konfiguration: $path"
    done
}


check_port() {
    local saved listeners owner pid line
    if [[ -f $etc/port ]]; then
        saved=$(cat "$etc/port")
        if [[ -n $port && $port != "$saved" ]]; then
            fail "Konfigurierter Port bleibt erhalten"
        fi
        [[ -n $saved ]] || fail "Leere Portdatei"
        port=$saved
    fi

    port=${port:-8443}
    [[ $port =~ ^[1-9][0-9]{3,4}$ ]] || fail "Ungültiger Port"
    ((port >= 1024 && port <= 65535)) || fail "Ungültiger Port"

    listeners=$(ss -H -ltnp "sport = :$port") || fail "Portprüfung fehlgeschlagen"
    if [[ -z $listeners ]]; then
        return
    fi

    # During migration the old web process may still own the port even if
    # a failed upgrade has already staged a Caddy drop-in.
    [[ $previous != - ]] || fail "Port $port belegt"
    owner=artimes-web.service
    if previous_has_proxy; then
        owner=caddy.service
    fi
    pid=$(systemctl show -p MainPID --value "$owner") || fail "Port $port belegt"
    [[ $pid =~ ^[1-9][0-9]*$ ]] || fail "Port $port belegt"
    while IFS= read -r line; do
        [[ $line == *"pid=$pid,"* ]] || fail "Port $port belegt"
    done <<< "$listeners"
}


# Read only the chosen checkout. Avoid writing Git's index as root.
git_read() {
    git --no-optional-locks -c safe.directory="$PWD" -c core.fsmonitor=false "$@"
}


file_digest() {
    # Compare content in a fixed order, regardless of the source directory.
    sha256sum "$@" | cut -d' ' -f1 | sha256sum | cut -d' ' -f1
}


select_release() {
    local changes old_revision
    if [[ -e .git ]]; then
        command -v git >/dev/null || fail "Für Git-Arbeitsbäume vorab Git installieren"
        revision=$(git_read rev-parse --verify HEAD) || fail "Keine Git-Revision"
    fi

    digest=$(file_digest "${files[@]}")
    release="$base/releases/$digest-$revision"
    if [[ $previous == - || $previous == "$release" ]]; then
        return
    fi

    echo "Abweichender Quellstand erkannt."

    # A rerun of --install may advance a clean main branch. If the order of
    # two source archives cannot be proven, require an explicit --update.
    if [[ $revision != lokal ]]; then
        [[ $(git_read branch --show-current) == main ]] || fail "Branch main erforderlich"
        changes=$(git_read status --porcelain)
        [[ -z $changes ]] || fail "Lokale Git-Änderungen zuerst sichern"

        old_revision=$(cat "$previous/REVISION")
        if [[ $old_revision =~ ^[0-9a-f]{40,64}$ && $old_revision != "$revision" ]]; then
            if git_read merge-base --is-ancestor "$old_revision" "$revision"; then
                echo "Neuerer Stand auf main erkannt."
                return
            fi
            if git_read merge-base --is-ancestor "$revision" "$old_revision"; then
                fail "Älterer Git-Stand. Kein automatisches Downgrade."
            fi
        fi
    fi

    if [[ $mode == --check ]]; then
        echo "Reihenfolge der Stände unklar. Nach Prüfung ist --update erforderlich."
        return
    fi
    if [[ $mode != --update ]]; then
        fail "Reihenfolge der Stände unklar. Quelle prüfen und --update verwenden."
    fi
}


# Do not convert an existing runtime into an appliance. A failed first
# installation can resume only after the ownership check was recorded.
check_docker() {
    local package path unit
    for package in docker.io docker-compose docker-compose-v2 podman-docker containerd runc; do
        if installed "$package"; then
            fail "Paketkonflikt mit $package. Bestehende Installation bleibt unverändert."
        fi
    done

    for path in "$base/.docker-owned" "$etc/containerd-exclusive" "$etc/docker-pool.json"; do
        reject_link "$path"
    done
    if [[ -f $base/.docker-owned ]]; then
        check_owner "$base/.docker-owned"
        # A local data-root or runtime override can conflict with the pool
        # arguments even on a previously managed installation.
        [[ ! -e /etc/docker/daemon.json ]] || fail "Lokale daemon.json prüfen. Keine automatische Übernahme."
        return
    fi
    for package in docker-ce docker-ce-cli containerd.io docker-compose-plugin; do
        if installed "$package"; then
            fail "Bestehende Docker-Installation erkannt: $package"
        fi
    done
    for path in /var/lib/docker /var/lib/containerd /etc/docker /etc/containerd \
                /etc/apt/sources.list.d/*docker* /etc/apt/keyrings/artimes-docker.asc \
                /run/docker.sock /run/containerd/containerd.sock "$etc/docker-pool.json"; do
        reject_link "$path"
        [[ ! -e $path ]] || fail "Fremder Docker-Bestand: $path"
    done
    for unit in docker.service docker.socket containerd.service; do
        reject_link "$units/$unit.d"
        [[ ! -e $units/$unit.d ]] || fail "Bestehende Docker-Diensterweiterungen prüfen: $unit"
        if systemctl cat "$unit" >/dev/null 2>&1; then
            fail "Bestehende Unit: $unit"
        fi
    done
}


prepare_docker() {
    local unit section folder guard package arch key source fingerprint
    local packages=(docker-ce docker-ce-cli containerd.io docker-compose-plugin)
    local missing_docker=()
    arch=$(dpkg --print-architecture)
    [[ $arch == amd64 || $arch == arm64 ]] || fail "Docker-Architektur nicht unterstützt"

    # Install persistent deny-by-default conditions BEFORE apt unpacks
    # either runtime. They cover socket activation and future package updates.
    touch "$base/.docker-owned"
    for unit in docker.service docker.socket containerd.service; do
        folder="$units/$unit.d"
        reject_link "$folder"
        if [[ -d $folder ]]; then
            safe_dir "$folder"
        else
            install -d -m 755 "$folder"
        fi
        guard="$folder/10-artimes-runtime.conf"
        reject_link "$guard"
        section=Service
        if [[ $unit == docker.socket ]]; then
            section=Socket
        fi
        local text="[Unit]
ConditionPathExists=/etc/artimes/docker-pool.json
ConditionPathExists=!/var/lib/artimes-storage/maintenance
[$section]
ExecStartPre=/opt/artimes/current/.venv/bin/python -EsB /opt/artimes/current/docker_host.py"
        if [[ -e $guard ]]; then
            [[ $(cat "$guard") == "$text" ]] || fail "Geänderte Startsperre: $guard"
        else
            printf '%s\n' "$text" > "$guard"
            chmod 644 "$guard"
        fi
    done
    systemctl daemon-reload

    for package in "${packages[@]}"; do
        if ! installed "$package"; then
            missing_docker+=("$package")
        fi
    done
    if ((${#missing_docker[@]} > 0)); then
        install -d -m 755 /etc/apt/keyrings
        key=/etc/apt/keyrings/artimes-docker.asc
        source=/etc/apt/sources.list.d/artimes-docker.sources
        reject_link "$key"
        reject_link "$key.tmp"
        reject_link "$source"
        if [[ ! -s $key ]]; then
            curl -fsS --proto '=https' https://download.docker.com/linux/ubuntu/gpg -o "$key.tmp"
            fingerprint=$(gpg --batch --show-keys --with-colons "$key.tmp" | awk -F: '$1=="fpr" && !seen++ {print $10}')
            [[ $fingerprint == 9DC858229FC7DD38854AE2D88D81803C0EBFCD88 ]] || fail "Ungültiger Docker-Schlüssel"
            mv -T "$key.tmp" "$key"
        fi
        fingerprint=$(gpg --batch --show-keys --with-colons "$key" | awk -F: '$1=="fpr" && !seen++ {print $10}')
        [[ $fingerprint == 9DC858229FC7DD38854AE2D88D81803C0EBFCD88 ]] || fail "Docker-Signaturschlüssel prüfen"
        chmod 644 "$key"
        local repository="Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: resolute
Components: stable
Architectures: $arch
Signed-By: $key"
        if [[ -e $source ]]; then
            [[ $(cat "$source") == "$repository" ]] || fail "Docker-Paketquelle geändert"
        else
            printf '%s\n' "$repository" > "$source"
            chmod 644 "$source"
        fi
        apt-get update
        apt-get install -y --no-install-recommends "${missing_docker[@]}"
    fi
    touch "$etc/containerd-exclusive"
    local compose_version
    compose_version=$(docker compose version --short) || fail "Docker Compose Plugin fehlt"
    # Compose 5 retains the modern plugin interface. Require gw_priority.
    compose_version=${compose_version#v}
    dpkg --compare-versions "$compose_version" ge 2.33.1 || fail "Docker Compose mindestens 2.33.1 erforderlich"
    if [[ ! -e $etc/docker-pool.json ]]; then
        systemctl disable docker.service docker.socket containerd.service
    fi
}


check_packages() {
    local pkg
    for pkg in python3 python3-venv git ca-certificates util-linux smartmontools caddy openssl \
               btrfs-progs fdisk e2fsprogs udev mount curl gnupg zstd; do
        if ! installed "$pkg"; then
            missing+=("$pkg")
        fi
    done

    if ((${#missing[@]} > 0)); then
        echo "Nachzuinstallieren: ${missing[*]}"
    fi
}


preflight() {
    check_platform
    check_source

    # A directory lock avoids creating a lock file during inspection.
    # Only an actual installation needs to exclude another writer.
    if [[ $mode != --check ]]; then
        exec 9</opt
        flock -n 9 || fail "Installation oder Speicherauftrag läuft. Bitte Abschluss abwarten."
    fi

    find_installation
    check_settings
    check_service_paths
    check_port
    select_release
    check_packages
    check_docker

    # A new machine may still lack Python. The path checks above already
    # ruled out pre-existing service files in that case.
    if [[ -d $base ]]; then
        if ! command -v python3 >/dev/null; then
            if [[ $previous != - ]]; then
                fail "Python 3 für die Prüfung der bestehenden Installation erforderlich"
            fi
            echo "Dateiabgleich nach Installation von Python 3."
        else
            python3 -IB src/deploy.py check "$previous" "${files[@]}"
        fi
    fi

    echo "Vorprüfung abgeschlossen: HTTPS auf allen Netzwerkschnittstellen, TCP $port"
}


# ---- Installation and upgrades --------------------------------------------

prepare_host() {
    if [[ ! -d $base ]]; then
        install -d -m 755 "$base"
        touch "$base/.artimes-v1"
    fi

    # Block the distribution's default website before apt starts Caddy.
    # Existing drop-ins are reconciled later, after the new code is ready.
    if [[ ! -f $proxy_unit ]]; then
        install -D -m 644 systemd/artimes-caddy.conf "$proxy_unit"
        proxy_added=yes
        systemctl daemon-reload
    fi

    if ! getent group artimes-http >/dev/null; then
        groupadd --system artimes-http
    fi

    if ((${#missing[@]} > 0)); then
        apt-get update
        apt-get install -y --no-install-recommends "${missing[@]}"
    fi
}


prepare_account() {
    if ! getent passwd artimes-web >/dev/null; then
        useradd --system --user-group --no-create-home \
            --home-dir /nonexistent --shell /usr/sbin/nologin artimes-web
    fi

    # The unit, not the persistent account, supplies the proxy socket group.
    [[ $(id -u artimes-web) != 0 ]] || fail "Webkonto darf nicht Root sein"
    [[ $(id -Gn artimes-web) == artimes-web ]] || fail "Unerwartete Gruppen für artimes-web"
    [[ $(getent passwd artimes-web) == *:/usr/sbin/nologin ]] || fail "Webkonto hat eine Login-Shell"

    if [[ ! -d $etc ]]; then
        install -d -m 750 -g artimes-web "$etc"
    fi
    if [[ ! -f $etc/port ]]; then
        printf '%s\n' "$port" > "$etc/port"
    fi
    if [[ ! -f $etc/domain ]]; then
        touch "$etc/domain"
    fi
}


run_with_status() {
    # Keep the actual installer command in the foreground. Its output stays
    # visible and Ctrl+C still reaches it. Only the timer runs in the background.
    local owner=$BASHPID
    local timer
    local code=0
    local started=$SECONDS

    echo "  → $step …"
    (
        local next=$((started + 10))
        while sleep 1; do
            kill -0 "$owner" 2>/dev/null || break
            if ((SECONDS >= next)); then
                echo "    $step läuft seit $((SECONDS - started)) Sekunden …"
                next=$((SECONDS + 10))
            fi
        done
    ) &
    timer=$!

    # Stop the timer on both success and failure. Return the original
    # command status so the global EXIT handler reports the right step.
    "$@" || code=$?
    kill "$timer" 2>/dev/null || true
    wait "$timer" 2>/dev/null || true
    return "$code"
}


prepare_release() {
    # Do not move an existing venv. Its generated launchers contain absolute
    # paths, so every release is prepared at its final location from the start.
    if [[ ! -e $base/releases ]]; then
        mkdir "$base/releases"
    fi
    safe_dir "$base/releases"

    # Never fill an existing, unidentified directory with new files. A failed
    # copy without a manifest needs inspection before it can be reused.
    reject_link "$release"
    if [[ ! -e $release ]]; then
        mkdir "$release"
        install -m 644 "${files[@]}" "$release/"
        printf '%s\n' "$revision" > "$release/REVISION"
        (
            cd "$release"
            sha256sum "${release_files[@]}" REVISION > MANIFEST
        )
    fi

    echo "  → Programmdateien und Prüfsummen kontrollieren …"
    check_release "$release"
    if [[ $(cd "$release" && file_digest "${release_files[@]}") != "$digest" ]]; then
        fail "Quelle während Installation verändert"
    fi
}


prepare_runtime() {
    local source_args=()
    python="$release/.venv/bin/python"

    # A completed release must remain usable without network access.
    if [[ ! -f $release/.ready ]]; then
        step="Python-Umgebung erstellen"
        run_with_status python3 -I -m venv "$release/.venv"

        step="Python-Pakete herunterladen und installieren"
        if [[ -d wheels ]]; then
            step="Python-Pakete aus lokalem Verzeichnis installieren"
            source_args=(--no-index --find-links "$PWD/wheels")
        fi
        run_with_status "$python" -I -m pip --isolated --disable-pip-version-check install \
            --only-binary=:all: --require-hashes "${source_args[@]}" \
            -r "$release/requirements.txt"
    else
        echo "  → Vorhandene Python-Umgebung wird weiterverwendet."
    fi

    # Only mark a newly installed runtime ready after both imports succeed.
    step="Python-Pakete prüfen"
    run_with_status "$python" -I -c 'import bottle, waitress'
    if [[ ! -f $release/.ready ]]; then
        touch "$release/.ready"
    fi
    echo "  ✓ ArtimesServer und Python-Pakete sind bereit."
}


activate_release() {
    local name actions
    local candidates=()
    for name in "${release_files[@]}"; do
        candidates+=("$release/$name")
    done

    # Compare every destination again under the lock. Replace only proven
    # installer copies. Keep the old release (including its MANIFEST) intact.
    actions=$("$python" -IB "$release/deploy.py" apply "$previous" "${candidates[@]}")
    if [[ -n $actions ]]; then
        printf '%s\n' "$actions"
    fi

    if [[ $previous != "$release" ]]; then
        ln -s "$release" "$base/next.$$"
        mv -Tf "$base/next.$$" "$base/current"
    fi

    systemctl daemon-reload
    systemctl enable "${services[@]}" caddy.service

    # Repairing a missing unit also requires a restart. An unchanged rerun
    # merely starts stopped services and leaves current browser sessions alone.
    if [[ $previous != "$release" || -n $actions || $proxy_added == yes ]]; then
        systemctl restart "${services[@]}" caddy.service
    else
        systemctl start "${services[@]}" caddy.service
    fi
    # The first tick runs after the installer releases the shared writer lock.
    systemctl enable --now artimes-packages.timer
}


ready() {
    # Explicit returns matter here: Bash does not apply errexit to a function
    # used in an if condition. A failed check must not fall through to success.
    local service
    for service in "${services[@]}" caddy.service; do
        systemctl is-active --quiet "$service" || return 1
    done

    [[ -s $ca ]] || return 1
    /usr/local/bin/artimesctl status >/dev/null 2>&1 || return 1

    # Verify the full path from TLS to the login page without sending secrets.
    "$python" -I - "$port" "$ca" 2>/dev/null <<'PY'
import http.client
import ssl
import sys

port = int(sys.argv[1])
context = ssl.create_default_context(cafile=sys.argv[2])
connection = http.client.HTTPSConnection("127.0.0.1", port, context=context, timeout=3)
connection.request("GET", "/login")
sys.exit(connection.getresponse().status != 200)
PY
}


verify_installation() {
    # Allow a short startup window for Caddy to issue the local certificate.
    local attempt
    for attempt in {1..15}; do
        if ready; then
            echo "Lokales Caddy-Stammzertifikat: $ca"
            openssl x509 -in "$ca" -noout -fingerprint -sha256
            return
        fi
        sleep 1
    done

    fail "Dienstprüfung fehlgeschlagen. Journal und manuellen Wiederherstellungsweg prüfen."
}


show_completion() {
    # Keep the next step at the bottom of the terminal, after the certificate
    # fingerprint. Only a verified installation reaches this point.
    local links domain
    links=$("$python" -IB "$release/https_config.py" --addresses)
    domain=$(cat "$etc/domain")
    if [[ -n $domain ]]; then
        echo "Nach erfolgreicher Domainprüfung: https://$domain:$port/login"
    fi

    heading "ArtimesServer wurde erfolgreich installiert." 32
    if [[ -z $links ]]; then
        # A local health check can succeed even without an active LAN adapter.
        echo "Keine LAN-Adresse gefunden. Prüfe die Netzwerkverbindung des Servers."
        return
    fi

    echo "Weiter geht’s im Browser. Öffne den Link für dein LAN und melde dich an."
    echo
    printf '%s\n' "$links"
}


# ---- Main workflow ---------------------------------------------------------

parse_arguments "$@"
cd -P -- "$(dirname -- "$0")"

case "$mode" in
    --download)
        download_source
        exit 0
        ;;
    --fetch)
        fetch_source
        exit 0
        ;;
esac

# Only installation modes need a recovery message. The EXIT trap also
# catches unexpected failures from external commands under set -e.
if [[ $mode == --install || $mode == --update ]]; then
    step="Vorprüfung"
    trap 'report_failure "$?"' EXIT
    heading "[1/6] ArtimesServer – Voraussetzungen prüfen"
else
    heading "ArtimesServer – Vorprüfung ohne Installation"
fi

preflight
if [[ $mode == --check ]]; then
    exit 0
fi

heading "[2/6] Ubuntu und Systempakete vorbereiten"
step="Systempakete installieren"
prepare_host

step="Dienstkonto und Einstellungen vorbereiten"
prepare_account

step="Docker mit Speicherprüfung bereitstellen"
prepare_docker

heading "[3/6] ArtimesServer und Python-Pakete einrichten"
step="Programmdateien bereitstellen"
echo "  → $step …"
prepare_release

step="Python-Umgebung einrichten"
prepare_runtime

# Keep interactive prompts separate from package manager output. On updates
# the same command validates the existing accounts without changing them.
heading "[4/6] Anmeldung an der Weboberfläche einrichten"
step="Webkonten einrichten oder prüfen"
"$python" -EsB "$release/cli.py" init

heading "[5/6] HTTPS einrichten und Dienste starten"
step="Caddy-Konfiguration prüfen"
"$python" -IB "$release/https_config.py" --check

step="Neue Version aktivieren und Dienste starten"
activate_release

heading "[6/6] Dienste und HTTPS-Anmeldung prüfen"
step="Dienste und HTTPS-Anmeldung prüfen"
verify_installation

step="LAN-Adressen ermitteln"
show_completion
