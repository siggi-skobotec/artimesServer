#!/bin/bash
# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
# Only run trusted local sources on designated Ubuntu lab systems.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C
umask 022
fail() { printf 'Fehler: %s\n' "$*" >&2; exit 1; }
mode=--check
port=''
while (($#)); do
    case "$1" in
        --check|--install|--update|--fetch|--download)
            [[ -z ${chosen:-} ]] || fail "Nur einen Modus auswählen"
            chosen=yes
            mode=$1 ;;
        --port) shift; (($#)) || fail "Port fehlt"; port=$1 ;;
        *) fail "Aufruf: bash install.sh [--check|--install|--update|--fetch|--download] [--port ZAHL]" ;;
    esac
    shift
done
cd -P -- "$(dirname -- "$0")"
if [[ $mode == --download ]]; then
    ((EUID != 0)) || fail "Download ohne sudo ausführen"
    [[ -z $port ]] || fail "Port erst bei der Installation angeben"
    [[ ! -e artimesServer && ! -L artimesServer && ! -e .git ]] || fail "Bitte ein neues Downloadverzeichnis verwenden"
    command -v git >/dev/null || fail "Für den Download Git installieren"
    git clone --single-branch --branch main -- https://github.com/siggi-skobotec/artimesServer.git artimesServer
    cmp -s -- "${0##*/}" artimesServer/install.sh || fail "Der Installer auf main weicht vom Download ab. Vor der Installation beide Stände prüfen."
    echo "Quelle in artimesServer prüfen, dann dort sudo bash install.sh --check ausführen."
    exit 0
fi
if [[ $mode == --fetch ]]; then
    ((EUID != 0)) || fail "Git-Abruf nur als Eigentümer des Arbeitsbaums ohne sudo"
    [[ -e .git && $(git branch --show-current) == main ]] || fail "Lokaler Git-Branch main erforderlich"
    changes=$(git status --porcelain) || fail "Git-Status nicht lesbar"
    [[ -z $changes ]] || fail "Lokale Änderungen zuerst sichern"
    url=$(git remote get-url origin) || fail "Kein Remote konfiguriert"
    [[ $url == https://* && $url != *@* && $url != *'?'* ]] || fail "HTTPS-Remote ohne eingebettete Zugangsdaten erforderlich"
    git -c protocol.allow=never -c protocol.https.allow=always fetch --no-tags origin refs/heads/main
    git merge --ff-only FETCH_HEAD
    echo "Quelle prüfen, dann bewusst mit --update installieren."
    exit 0
fi
base=/opt/artimes
etc=/etc/artimes
units=/etc/systemd/system
services=(artimes-rctrl.service artimes-web.service)
files=(LICENSE NOTICE docs/THIRD_PARTY_NOTICES.md install.sh
       src/requirements.txt src/cli.py src/auth.py src/inventory.py src/daemon.py
       src/web.py src/dashboard.tpl src/style.css src/artimesctl
       systemd/artimes-rctrl.service systemd/artimes-web.service)
# Keep the installed layout stable for existing systemd units and recovery.
release_files=("${files[@]##*/}")
installed() { [[ $(dpkg-query -W -f='${db:Status-Status}' "$1" 2>/dev/null) == installed ]]; }
safe_dir() {
    [[ -d $1 && ! -L $1 && $(stat -c %u "$1") == 0 ]] || fail "Fremder Pfad: $1"
    (( (8#$(stat -c %a "$1") & 022) == 0 )) || fail "Unsichere Rechte: $1"
}
check_release() {
    (cd "$1" && sha256sum --status -c MANIFEST) || fail "Lokale Änderungen oder beschädigter Stand: $1"
}
[[ -r /etc/os-release ]] || fail "Ubuntu Server 26.04.x erforderlich"
grep -Eq '^ID="?ubuntu"?$' /etc/os-release && grep -Eq '^VERSION_ID="?26\.04(\.[0-9]+)?"?$' /etc/os-release || fail "Nur Ubuntu Server 26.04.x"
((EUID == 0)) || fail "Administrative Rechte erforderlich (sudo)"
for cmd in dpkg-query apt-get systemctl getent ss sha256sum flock stat useradd cmp install cut id readlink; do
    command -v "$cmd" >/dev/null || fail "Systemwerkzeug fehlt: $cmd"
done
[[ -d /run/systemd/system ]] || fail "systemd ist nicht aktiv"
installed ubuntu-server || installed ubuntu-server-minimal || fail "Serverprofil nicht eindeutig"
for pkg in ubuntu-desktop ubuntu-desktop-minimal kubuntu-desktop xubuntu-desktop; do
    if installed "$pkg"; then fail "Desktopprofil erkannt: $pkg"; fi
done
for file in "${files[@]}"; do
    [[ -s $file && -f $file && ! -L $file ]] || fail "Quelldatei fehlt oder unsicher: $file. Bei Einzel-Download zuerst bash install.sh --download ohne sudo ausführen."
done
if [[ $mode != --check ]]; then
    exec 9</opt
    flock -n 9 || fail "Andere Installation aktiv"
fi
existing=no
if [[ -e $base || -L $base ]]; then
    safe_dir "$base"
    [[ -f $base/.artimes-v1 && ! -L $base/.artimes-v1 ]] || fail "Fremde Installation unter $base"
    existing=yes
    echo "Vorhandene ArtimesServer-Installation erkannt."
    if [[ -e $base/current || -L $base/current ]]; then
        [[ -L $base/current && $(readlink -f "$base/current") == "$base"/releases/* ]] || fail "Ungültiges Releaseziel"
        check_release "$base/current"
        [[ -s $etc/port && -s $etc/accounts.json ]] || fail "Bestehende Konfiguration unvollständig. Sicherung prüfen."
        getent passwd artimes-web >/dev/null || fail "Bestehendes Dienstkonto fehlt"
    fi
else
    echo "Keine ArtimesServer-Installation erkannt."
    if getent passwd artimes-web >/dev/null || getent group artimes-web >/dev/null; then fail "Fremdes Dienstkonto"; fi
    for name in "${services[@]}"; do
        if systemctl cat "$name" >/dev/null 2>&1; then fail "Fremde Unit: $name"; fi
    done
    [[ $mode != --update ]] || fail "Zuerst installieren"
fi
for path in "$etc" /run/artimes /usr/local/bin/artimesctl "$units/artimes-web.service" "$units/artimes-rctrl.service"; do
    [[ ! -L $path ]] || fail "Unerwarteter Link: $path"
    if [[ -e $path && $existing == no ]]; then fail "Fremdbestand: $path"; fi
done
if [[ -d $etc ]]; then safe_dir "$etc"; fi
for name in "${services[@]}"; do
    [[ ! -e $units/$name.d ]] || fail "Lokale Unit-Ergänzungen prüfen: $name"
done
for file in "$etc/port" "$etc/accounts.json"; do
    [[ ! -L $file ]] || fail "Unsichere Konfiguration: $file"
    if [[ -e $file ]]; then
        [[ -f $file && $(stat -c %u "$file") == 0 ]] || fail "Unbekannter Eigentümer oder Dateityp: $file"
        (( (8#$(stat -c %a "$file") & 022) == 0 )) || fail "Unsichere Schreibrechte: $file"
    fi
done
if [[ -f $etc/accounts.json ]]; then
    [[ $(stat -c '%a:%G' "$etc/accounts.json") == 640:artimes-web ]] || fail "Kontodatei muss root:artimes-web 0640 gehören"
fi
if [[ -f $etc/port ]]; then
    saved=$(cat "$etc/port")
    [[ -z $port || $port == "$saved" ]] || fail "Konfigurierter Port bleibt erhalten"
    port=$saved
fi
port=${port:-8443}
[[ $port =~ ^[1-9][0-9]{3,4}$ ]] && ((port>=1024 && port<=65535)) || fail "Ungültiger Port"
listeners=$(ss -H -ltnp "sport = :$port") || fail "Portprüfung fehlgeschlagen"
if [[ -n $listeners ]]; then
    pid=$(systemctl show -p MainPID --value artimes-web.service 2>/dev/null || true)
    [[ $existing == yes && $pid =~ ^[1-9][0-9]*$ && $listeners == *"pid=$pid,"* && $listeners != *$'\n'* ]] || fail "Port $port belegt"
fi
missing=()
for pkg in python3 python3-venv git ca-certificates util-linux smartmontools; do
    if ! installed "$pkg"; then missing+=("$pkg"); fi
done
if ((${#missing[@]})); then echo "Nachzuinstallieren: ${missing[*]}"; fi
for file in "${services[@]}" artimesctl; do
    dest="$units/$file"
    source_file="systemd/$file"
    if [[ $file == artimesctl ]]; then dest=/usr/local/bin/artimesctl; source_file=src/artimesctl; fi
    if [[ -e $dest ]] && ! cmp -s "$source_file" "$dest"; then
        [[ $mode == --update && -f $base/current/$file ]] && cmp -s "$base/current/$file" "$dest" || fail "Lokale Änderung: $dest"
    fi
done
revision=lokal
if [[ -e .git ]]; then
    command -v git >/dev/null || fail "Für lokale Git-Arbeitsbäume vorab Git installieren"
    # Inspect only the explicitly selected checkout, never change its files.
    git_read() { git --no-optional-locks -c safe.directory="$PWD" -c core.fsmonitor=false "$@"; }
    revision=$(git_read rev-parse --verify HEAD) || fail "Keine Git-Revision"
    if [[ $mode == --update ]]; then
        [[ $(git_read branch --show-current) == main ]] || fail "Nur Entwicklungsbranch main"
        changes=$(git_read status --porcelain) || fail "Git-Status nicht lesbar"
        [[ -z $changes ]] || fail "Lokale Git-Änderungen zuerst sichern"
    fi
fi
file_digest() { sha256sum "$@" | cut -d' ' -f1 | sha256sum | cut -d' ' -f1; }
digest=$(file_digest "${files[@]}")
release="$base/releases/$digest-$revision"
if [[ $mode == --install && -L $base/current && $(readlink -f "$base/current") != "$release" ]]; then
    fail "Abweichender Stand. Nach Prüfung gezielt --update verwenden."
fi
echo "Vorprüfung abgeschlossen: Ubuntu Server, lokale Quelle, Management 127.0.0.1:$port"
if [[ $mode == --check ]]; then exit 0; fi

if ((${#missing[@]})); then
    apt-get update
    apt-get install -y --no-install-recommends "${missing[@]}"
fi
if [[ $existing == no ]]; then
    install -d -m 755 "$base"
    touch "$base/.artimes-v1"
fi
if ! getent passwd artimes-web >/dev/null; then
    useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin artimes-web
fi
[[ $(id -u artimes-web) != 0 && $(id -Gn artimes-web) == artimes-web && $(getent passwd artimes-web) == *:/usr/sbin/nologin ]] || fail "Unsicheres Dienstkonto"
if [[ ! -d $etc ]]; then install -d -m 750 -g artimes-web "$etc"; fi
if [[ ! -f $etc/port ]]; then printf '%s\n' "$port" > "$etc/port"; fi
if [[ ! -e $base/releases ]]; then mkdir "$base/releases"; fi
safe_dir "$base/releases"
if [[ ! -e $release ]]; then mkdir "$release"; fi
safe_dir "$release"
if [[ ! -e $release/MANIFEST ]]; then
    install -m 644 "${files[@]}" "$release/"
    printf '%s\n' "$revision" > "$release/REVISION"
    (cd "$release" && sha256sum "${release_files[@]}" REVISION > MANIFEST)
fi
check_release "$release"
[[ $(cd "$release" && file_digest "${release_files[@]}") == "$digest" ]] || fail "Quelle während Installation verändert"
python="$release/.venv/bin/python"
if [[ ! -f $release/.ready ]]; then
    python3 -I -m venv "$release/.venv"
    source_args=()
    if [[ -d wheels ]]; then source_args=(--no-index --find-links "$PWD/wheels"); fi
    "$python" -I -m pip --isolated --disable-pip-version-check install --only-binary=:all: --require-hashes "${source_args[@]}" -r "$release/requirements.txt"
    "$python" -I -c 'import bottle, waitress'
    touch "$release/.ready"
fi
"$python" -I -c 'import bottle, waitress'
"$python" -EsB "$release/cli.py" init
changed=no
if [[ ! -L $base/current || $(readlink -f "$base/current") != "$release" ]]; then
    ln -s "$release" "$base/next.$$"
    mv -Tf "$base/next.$$" "$base/current"
    changed=yes
fi
install -D -m 755 "$release/artimesctl" /usr/local/bin/artimesctl
for name in "${services[@]}"; do install -m 644 "$release/$name" "$units/"; done
systemctl daemon-reload
systemctl enable "${services[@]}"
if [[ $changed == yes ]]; then systemctl restart "${services[@]}"; else systemctl start "${services[@]}"; fi
for attempt in {1..15}; do
    if systemctl is-active --quiet artimes-web && systemctl is-active --quiet artimes-rctrl &&
        /usr/local/bin/artimesctl status >/dev/null 2>&1 &&
        "$python" -I -c 'import http.client,sys; c=http.client.HTTPConnection("127.0.0.1",int(sys.argv[1]),timeout=3); c.request("GET","/login"); sys.exit(c.getresponse().status!=200)' "$port"; then
        echo "Bereit über SSH-Tunnel: http://127.0.0.1:$port"
        exit 0
    fi
    sleep 1
done
fail "Dienstprüfung fehlgeschlagen. Journal und manuellen Wiederherstellungsweg prüfen."
