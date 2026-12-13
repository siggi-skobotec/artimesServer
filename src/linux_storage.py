# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Linux-only block topology and fixed, non-interactive provisioning commands."""

from collections import Counter, defaultdict
from contextlib import ExitStack
import json
import logging
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import tempfile
import uuid

from inventory import connection_label
from storage import PROFILES, StorageError, atomic, digest, require


FSTAB = Path("/etc/fstab")
UNITS = Path("/etc/systemd/system")
STATE = Path("/var/lib/artimes-storage")
LINUX_DATA = "0fc63daf-8483-4772-8e79-3d69d8477de4"
FIELDS = "NAME,KNAME,MAJ:MIN,TYPE,WWN,SERIAL,MODEL,SIZE,RO,TRAN,SUBSYSTEMS,START,PARTUUID,LOG-SEC"
ENV = {"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"}


def acquire():
    """Share install.sh's exclusive directory lock for the entire async job."""
    import fcntl
    lease = ExitStack()
    fd = os.open("/opt", os.O_DIRECTORY)
    lease.callback(os.close, fd)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lease.close()
        raise StorageError("Installation oder Speicherauftrag läuft bereits.", 1101) from None
    return lease


def run(*args, text="", timeout=90, fds=()) -> str:
    """Only internal call sites choose executables and argument positions."""
    # Identify the actual systemd operation and unit even for silent failures.
    # Other tools may take device paths or labels, so keep their arguments private.
    operation = args[0]
    if operation == "systemctl":
        operation = " ".join(args)
    # Journal each modifying command without its stdin or any credentials.
    # The durable operation record holds the enclosing step and its result.
    if args[0] in ("mount", "umount", "mkfs.btrfs", "chattr", "systemctl", "btrfs", "sfdisk"):
        if args[1] not in ("--json", "show", "list-unit-files", "filesystem", "is-active"):
            logging.info("Speicherwerkzeug %s", " ".join(args))
    try:
        result = subprocess.run(args, input=text, capture_output=True, text=True,
                                errors="replace", timeout=timeout, env=ENV, pass_fds=fds)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise StorageError(f"{operation} nicht ausführbar oder Zeitlimit erreicht: {error}", 1102) from None
    if result.returncode:
        reason = result.stderr.strip() or result.stdout.strip()
        if not reason:
            reason = "Das Programm hat keine Fehlerdetails ausgegeben."
        message = f"{operation} (Code {result.returncode}): {reason[:600]}"
        logging.error("%s", message)
        raise StorageError(message, 1103)
    return result.stdout.strip()


def number(value: int) -> str:
    return f"{os.major(value)}:{os.minor(value)}"


def device_number(path) -> str:
    info = os.stat(path)
    require(stat.S_ISBLK(info.st_mode), f"Kein Blockgerät: {path}", 1104)
    return number(info.st_rdev)


def topology(nodes: list) -> tuple[dict, dict]:
    """Collect every parent, including repeated md and mapper nodes in lsblk."""
    devices = {}
    parents = defaultdict(set)

    def visit(node, parent=None):
        key = node["maj:min"]
        devices[key] = node
        if parent:
            parents[key].add(parent)
        for child in node.get("children", []):
            visit(child, key)

    for node in nodes:
        visit(node)
    return devices, parents


def physical(key, devices, parents, seen=()) -> set:
    """A missing leg or cycle invalidates the entire system mapping."""
    require(key in devices and key not in seen, f"Unklare Geräteabhängigkeit: {key}", 1105)
    if devices[key]["type"] == "disk":
        require(not parents.get(key), "Physischer Träger hat weitere Abhängigkeiten.", 1106)
        return {key}
    require(parents.get(key), f"Kein physischer Träger für {key}.", 1107)
    result = set()
    for parent in parents[key]:
        result.update(physical(parent, devices, parents, (*seen, key)))
    return result


def unescape(value: str) -> str:
    """Decode mountinfo's octal escapes without interpreting shell syntax."""
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def mounts() -> dict:
    entries = {}
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        before, after = line.split(" - ", 1)
        fields = before.split()
        kind, source = after.split()[:2]
        target = unescape(fields[4])
        entries.setdefault(target, []).append((fields[2], kind, unescape(source)))
    return entries


def usage(devices, parents, table) -> tuple[set, dict, dict]:
    """Protect host paths, swap and all live multi-device filesystems."""
    protected = set()
    removable = defaultdict(list)
    active_btrfs = defaultdict(list)
    require(len(table.get("/", [])) == 1, "Root-Mount nicht eindeutig.", 1108)

    # Btrfs uses anonymous mount device numbers. Consult the live kernel
    # membership rather than inferring membership from stale on-disk labels.
    btrfs = {}
    for directory in Path("/sys/fs/btrfs").glob("*/devices"):
        members = {device_number("/dev/" + link.resolve(strict=True).name)
                   for link in directory.iterdir()}
        require(members, "Leerer Btrfs-Gerätegraph.", 1109)
        for member in members:
            btrfs[member] = members

    for target, entries in table.items():
        for key, kind, source in entries:
            if kind == "btrfs":
                key = device_number(source)
                require(key in btrfs, "Btrfs-Mitglieder nicht eindeutig ermittelt.", 1110)
                for member in btrfs[key]:
                    backing = physical(member, devices, parents)
                    for disk in backing:
                        active_btrfs[disk].append(target)
                    if not target.startswith(("/srv/data/", "/srv/docker/", "/srv/backup/")):
                        protected.update(backing)
                continue

            # Never guess the host's root from a label or a device name.
            if key not in devices:
                require(target not in ("/", "/boot", "/boot/efi", "/efi", "/usr", "/var", "/opt"),
                        f"Systempfad nicht auflösbar: {target}", 1111)
                require(key.startswith("0:") and kind != "zfs" and not source.startswith("/dev/"),
                        f"Unbekannter Datenträger unter {target}", 1112)
                continue
            node = devices[key]
            if node["type"] == "loop" and target.startswith("/snap/"):
                continue
            backing = physical(key, devices, parents)
            if (target.startswith(("/media/", "/mnt/", "/srv/")) and len(entries) == 1
                    and node["type"] in ("disk", "part")):
                for disk in backing:
                    removable[disk].append(target)
            else:
                protected.update(backing)

    # A separate EFI or boot partition may temporarily be unmounted. Resolve
    # host entries from fstab as well, including inactive configured swap.
    for line in FSTAB.read_text().splitlines():
        fields = line.partition("#")[0].split()
        if len(fields) < 3:
            continue
        source, target, kind = fields[:3]
        if target in table or target.startswith(("/media/", "/mnt/", "/srv/")):
            continue
        if kind != "swap" and not target.startswith("/"):
            continue
        if source.startswith(("UUID=", "PARTUUID=", "LABEL=", "PARTLABEL=")):
            source = run("findfs", source)
        if source.startswith("/dev/"):
            protected.update(physical(device_number(unescape(source)), devices, parents))

    for line in Path("/proc/swaps").read_text().splitlines()[1:]:
        path, kind = line.split()[:2]
        path = unescape(path)
        if path.startswith("/dev/zram"):
            continue
        if kind == "file":
            key = number(os.stat(path).st_dev)
            if key.startswith("0:"):
                # Swapfiles on Btrfs have an anonymous device number.
                require(run("findmnt", "-n", "-o", "FSTYPE", "-T", path) == "btrfs",
                        "Swapdatei nicht auflösbar.", 1113)
                continue
        else:
            key = device_number(path)
        protected.update(physical(key, devices, parents))
    require(protected, "Keine Systemträger ermittelt.", 1114)
    return protected, removable, active_btrfs


def scan() -> list:
    """Fresh, independent safety inventory. Never rely on cached dashboard data."""
    require(os.geteuid() == 0, "Speicherprüfung benötigt den Management-Daemon.", 1115)
    tree = json.loads(run("lsblk", "--json", "--tree", "--bytes", "-o", FIELDS))
    devices, parents = topology(tree["blockdevices"])
    for key, node in devices.items():
        # Verify all kernel slave links, even when lsblk abbreviates a tree.
        sysdev = Path("/sys/dev/block") / key
        require(sysdev.exists(), "Gerätewechsel während der Prüfung.", 1116)
        if node["type"] != "part":
            for slave in (sysdev / "slaves").glob("*"):
                require((slave / "dev").read_text().strip() in parents[key],
                        f"Unvollständige Abhängigkeit bei {key}.", 1117)

    protected, removable, active_btrfs = usage(devices, parents, mounts())
    result = []
    for key, node in devices.items():
        if node["type"] != "disk":
            continue
        name = node["kname"]
        if not re.fullmatch(r"(?:sd[a-z]+|vd[a-z]+|xvd[a-z]+|nvme\d+n\d+|mmcblk\d+|hd[a-z]+)", name):
            continue
        root = Path("/sys/class/block") / name
        path = "/dev/" + name
        require(device_number(path) == key, "Gerätepfad nicht eindeutig.", 1118)
        identity = (node.get("wwn") or node.get("serial") or "").strip()
        blocked = ""
        if key in protected:
            blocked = "SYSTEM"
        elif active_btrfs[key]:
            blocked = "Aktiv eingebundenes Btrfs"
        elif not identity or not identity.strip("0 -"):
            blocked = "Keine stabile Kennung"
        elif node["ro"] or not node["size"]:
            blocked = "Schreibgeschützt oder kein Medium"
        parts = []
        for child in node.get("children", []):
            if child["type"] != "part" or child.get("children"):
                blocked = "Aktiver Verbund oder Geräteabhängigkeit"
                continue
            parts.append({column: child.get(column) for column in
                          ("kname", "maj:min", "partuuid", "size", "start")})
        for item in [node, *parts]:
            holders = Path("/sys/dev/block") / item["maj:min"] / "holders"
            if any(holders.iterdir()):
                blocked = "Aktive Geräteabhängigkeit"
        # Keep the original model and resolved path for revalidation.
        # The friendly connection label is only used for presentation.
        bus = str(root.resolve(strict=True))
        result.append(dict(key=digest(identity), identity=identity, serial=node.get("serial"),
                           model=node.get("model"), path=path, dev=key, size=int(node["size"]),
                           sector=int(node["log-sec"]), bus=bus, connection=connection_label(node, bus),
                           sequence=int((root / "diskseq").read_text()), parts=parts,
                           system=key in protected, mounts=sorted(removable[key]),
                           active=sorted(active_btrfs[key]), blocked=blocked))
    counts = Counter(d["key"] for d in result)
    for disk in result:
        if counts[disk["key"]] != 1:
            disk["blocked"] = "Doppelte Gerätekennung"
    return result


def current(member: dict, *, original=False, mounted=False) -> dict:
    """Re-resolve the physical attachment at every destructive boundary."""
    from storage import available
    found = available(scan(), member["key"])
    for key in ("identity", "model", "serial", "size", "sector", "bus", "path", "dev", "sequence"):
        require(found[key] == member[key], f"Gerätewechsel: {member['path']} ({key})", 1119)
    if original:
        require(found["parts"] == member["parts"], "Partitionierung seit Planung verändert.", 1120)
    if not mounted:
        require(not found["mounts"], "Datenträger ist noch eingehängt.", 1121)
    return found


def pinned(stack, path: str, dev: str, sequence: int) -> int:
    """Hold the checked kernel device open while an external tool operates."""
    import fcntl
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    stack.callback(os.close, fd)
    info = os.fstat(fd)
    require(stat.S_ISBLK(info.st_mode) and number(info.st_rdev) == dev, "Gerätepfad gewechselt.", 1122)
    # Linux BLKGETDISKSEQ on amd64 and arm64. Reused major/minor numbers alone
    # must never authorize writes after a USB detach and reconnect.
    actual = struct.unpack("Q", fcntl.ioctl(fd, 0x80081280, bytes(8)))[0]
    require(actual == sequence, "Datenträger wurde neu angeschlossen.", 1123)
    return fd


def partition_info(disk: dict, expected: str) -> dict:
    """Compare the on-disk GPT with the single partition seen by the kernel."""
    table = json.loads(run("sfdisk", "--json", disk["path"]))["partitiontable"]
    require(table["label"] == "gpt" and len(table["partitions"]) == 1, "GPT nicht eindeutig.", 1124)
    part = table["partitions"][0]
    require(part["type"].lower() == LINUX_DATA and part["uuid"].lower() == expected,
            "Unerwartete GPT-Partition.", 1125)
    sector = disk["sector"]
    require(part["start"] * sector % (1024**2) == 0, "Partition nicht MiB-ausgerichtet.", 1126)
    require(0 <= table["lastlba"] + 1 - part["start"] - part["size"] < 1024**2 // sector,
            "Partition nutzt nicht die gesamte Kapazität.", 1127)
    require(len(disk["parts"]) == 1, "Kernel hat die GPT nicht übernommen.", 1128)
    child = disk["parts"][0]
    require(child["partuuid"] == expected and part["node"] == "/dev/" + child["kname"]
            and child["size"] == part["size"] * sector, "Kernel und GPT widersprechen sich.", 1129)
    require(device_number(part["node"]) == child["maj:min"], "Partition gewechselt.", 1130)
    return dict(uuid=expected, path=part["node"], dev=child["maj:min"])


def partition(member: dict) -> dict:
    """Replace the table in a single non-interactive sfdisk invocation."""
    part_id = str(uuid.uuid4())
    script = f"label: gpt\ngrain: 1048576\n\ntype={LINUX_DATA}, uuid={part_id}\n"
    with ExitStack() as stack:
        fd = pinned(stack, member["path"], member["dev"], member["sequence"])
        current(member, original=True)
        run("sfdisk", "--lock=yes", "--wipe", "never", "--wipe-partitions", "never",
            f"/proc/self/fd/{fd}", text=script, fds=(fd,))
    # sfdisk issues BLKRRPART. Settle the resulting udev events before use.
    run("udevadm", "settle", "--timeout=30")
    return partition_info(current(member), part_id)


def format_pool(pool: dict) -> str:
    """Use one native Btrfs filesystem. Disable mkfs's default whole-device trim."""
    _, data, metadata = PROFILES[pool["mode"]]
    fsid = pool["expected_uuid"]
    with ExitStack() as stack:
        fds = []
        for member in pool["members"]:
            part = member["partition"]
            fd = pinned(stack, part["path"], part["dev"], member["sequence"])
            fds.append(fd)
        for member in pool["members"]:
            part = member["partition"]
            require(partition_info(current(member), part["uuid"]) == part, "Partition geändert.", 1131)
        paths = [f"/proc/self/fd/{fd}" for fd in fds]
        run("mkfs.btrfs", "-f", "-K", "-U", fsid, "-d", data, "-m", metadata,
            "-L", pool["name"], *paths, fds=tuple(fds), timeout=600)
    run("udevadm", "settle", "--timeout=30")
    return fsid


def safe_directory(path: Path, create=False) -> None:
    """Reject symlinks, writable parents and occupied destinations."""
    for parent in reversed([path, *path.parents]):
        require(not parent.is_symlink(), f"Verlinkter Mountpfad: {parent}", 1132)
        if not parent.exists():
            if not create:
                continue
            parent.mkdir(mode=0o755)
            parent.chmod(0o755)
        info = parent.stat()
        require(parent.is_dir() and info.st_uid == 0 and not info.st_mode & 0o022,
                f"Unsicherer Mountpfad: {parent}", 1133)
    if path.exists():
        require(str(path) not in mounts() and not any(path.iterdir()),
                f"Mountpoint belegt: {path}", 1134)


def entries(pool: dict) -> list[str]:
    """Never use a kernel device name in a boot dependency."""
    lines = []
    for flag, target in pool["mounts"].items():
        options = f"subvol=@{flag.lower()},nofail,x-systemd.device-timeout=10s"
        lines.append(f"UUID={pool['uuid']} {target} btrfs {options} 0 0")
    return lines


def check_fstab(pool: dict, publish=False, verify=False, unpublished=False) -> None:
    """Append one tagged block. Preserve all unrelated bytes, even comments."""
    info = FSTAB.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022,
            "Unsichere /etc/fstab.", 1135)
    old = FSTAB.read_bytes()
    begin = f"# BEGIN ArtimesServer {pool['id']}"
    end = f"# END ArtimesServer {pool['id']}"
    block = ("\n".join([begin, *entries(pool), end]) + "\n").encode()
    present = block in old
    require(not unpublished or not present,
            "Verbund bereits in /etc/fstab eingetragen. Bitte fortsetzen.", 1136)
    require(not verify or present, "Mountkonfiguration fehlt oder weicht ab.", 1137)
    other = old.replace(block, b"", 1) if present else old
    require(begin.encode() not in other and end.encode() not in other, "Beschädigter fstab-Block.", 1138)
    for raw in other.decode(errors="surrogateescape").splitlines():
        fields = raw.partition("#")[0].split()
        if len(fields) >= 2:
            require(os.path.normpath(unescape(fields[1])) not in pool["mounts"].values(),
                    "Mountpoint bereits in /etc/fstab vergeben.", 1139)
    if publish and not present:
        require(FSTAB.read_bytes() == old, "fstab wurde gleichzeitig geändert.", 1140)
        prefix = b"\n" if old and not old.endswith(b"\n") else b""
        atomic(FSTAB, old + prefix + block, info.st_mode & 0o777)


def identity_map(pool: dict) -> list[str]:
    """Check all partitions again, allowing kernel names to change after boot."""
    disks = scan()
    paths = []
    for expected in pool["members"]:
        matches = [d for d in disks if d["key"] == expected["key"]]
        require(len(matches) == 1, "Mitglied fehlt oder ist mehrdeutig.", 1141)
        disk = matches[0]
        # A reboot may have turned a previously selected device into a host
        # dependency. Recovery must not adopt a system or foreign mount.
        require(not disk["system"] and not disk["mounts"], "Mitglied wird anderweitig verwendet.", 1142)
        require(set(disk["active"]) <= set(pool["mounts"].values()), "Unerwarteter Btrfs-Mount.", 1143)
        require(disk["blocked"] in ("", "Aktiv eingebundenes Btrfs"), "Mitglied ist gesperrt.", 1144)
        for field in ("model", "size", "serial", "identity"):
            require(disk[field] == expected[field], "Geräteidentität weicht ab.", 1145)
        part = partition_info(disk, expected["partition"]["uuid"])
        path = part["path"]
        fields = run("blkid", "-p", "-o", "export", path).splitlines()
        require("TYPE=btrfs" in fields and "UUID=" + pool["uuid"] in fields,
                f"Dateisystem oder UUID abweichend: {path}", 1146)
        paths.append(path)
    require(len(set(paths)) == len(pool["devices"]), "Mehrdeutige Btrfs-Mitglieder.", 1147)
    # A cloned filesystem on a third disk must not satisfy the UUID mount.
    observed = run("blkid", "-c", "/dev/null", "-t", "UUID=" + pool["uuid"], "-o", "device")
    require({device_number(p) for p in observed.splitlines()} == {device_number(p) for p in paths},
            "Btrfs-UUID fehlt oder erscheint auf einem fremden Gerät.", 1148)
    return paths


def mounted(target: str, fsid: str, subvolume: str) -> bool:
    """Match the exact mount, never the containing root filesystem."""
    records = mounts().get(target, [])
    if len(records) != 1 or records[0][1] != "btrfs":
        return False
    actual = run("findmnt", "-rn", "-M", target, "-o", "UUID,FSROOT").split()
    return actual == [fsid, "/" + subvolume]


def check_members(pool: dict, target: str, paths: list) -> None:
    """Check actual mounted kernel membership including missing device slots."""
    directory = Path("/sys/fs/btrfs") / pool["uuid"]
    present = {link.resolve(strict=True).name for link in (directory / "devices").iterdir()}
    require(present == {Path(p).name for p in paths}, "Btrfs-Mitglieder stimmen nicht überein.", 1149)
    require(len(list((directory / "devinfo").iterdir())) == len(paths), "Btrfs-Mitglied fehlt.", 1150)
    output = run("btrfs", "filesystem", "df", "--raw", target)
    _, data, metadata = PROFILES[pool["mode"]]
    # mkfs consumes lower-case names, while filesystem df prints e.g.
    # RAID0 and DUP. Still reject missing, mixed and unexpected profiles.
    for category, expected in (("Data", data), ("Metadata", metadata)):
        profiles = re.findall(r"^[ \t]*" + category + r",[ \t]*([^:\r\n]+):", output, re.M)
        actual = [name.strip().lower() for name in profiles]
        found = ", ".join(actual) or "nicht erkannt"
        kind = "Daten" if category == "Data" else "Metadaten"
        require(actual == [expected],
                f"Btrfs-Profil für {kind} weicht ab. Erwartet {expected.upper()}, "
                f"erkannt {found.upper()}. Mitgliedschaft und Profile am Server prüfen. "
                "Keine automatische Konvertierung oder Neuformatierung.",
                1801 if category == "Data" else 1802)


def protect_targets(pool: dict) -> None:
    """Prove the host can prevent fallback writes before sacrificing any data."""
    for flag, target in pool["mounts"].items():
        if target in mounts():
            require(pool["uuid"] and mounted(target, pool["uuid"], "@" + flag.lower()),
                    f"Fremdmount: {target}", 1151)
            continue
        safe_directory(Path(target), create=True)
        # Prevent fallback writes into the host root filesystem, including
        # writes by privileged applications after an unexpected disconnect.
        run("chattr", "+i", target)
        attributes = run("lsattr", "-d", target).split()
        require(attributes and "i" in attributes[0], f"Mountschutz fehlt: {target}", 1152)


def mount_pool(pool: dict) -> None:
    paths = identity_map(pool)
    # Scan only the selected partitions. Do not mount another device solely
    # because it has the same label or a copied filesystem UUID.
    run("btrfs", "device", "scan", *paths)
    protect_targets(pool)

    top = Path(tempfile.mkdtemp(prefix="top-", dir=STATE))
    try:
        run("mount", "-t", "btrfs", "-o", "subvolid=5", paths[0], str(top))
        try:
            require(mounted(str(top), pool["uuid"], ""), "Falsches Top-Level-Dateisystem.", 1153)
            check_members(pool, str(top), paths)
            for flag in pool["flags"]:
                volume = top / ("@" + flag.lower())
                require(not volume.is_symlink(), "Verlinktes Subvolume.", 1154)
                if not volume.exists():
                    run("btrfs", "subvolume", "create", str(volume))
                run("btrfs", "subvolume", "show", str(volume))
                if flag == "DOCKER":
                    for name in ("engine", "containerd"):
                        folder = volume / name
                        require(not folder.is_symlink(), "Verlinkter Docker-Pfad.", 1155)
                        folder.mkdir(exist_ok=True)
        finally:
            run("umount", str(top))
    finally:
        if str(top) not in mounts():
            top.rmdir()

    check_fstab(pool, publish=True)
    run("systemctl", "daemon-reload")
    for flag, target in pool["mounts"].items():
        if target not in mounts():
            safe_directory(Path(target))
            run("mount", target)
        require(mounted(target, pool["uuid"], "@" + flag.lower()), f"Falscher Mount: {target}", 1156)


def verify(pool: dict, write=True) -> None:
    paths = identity_map(pool)
    check_fstab(pool, verify=True)
    for flag, target in pool["mounts"].items():
        require(mounted(target, pool["uuid"], "@" + flag.lower()), f"Mount nicht verfügbar: {target}", 1157)
        check_members(pool, target, paths)
        run("btrfs", "subvolume", "show", target)
        if flag == "DOCKER":
            for name in ("engine", "containerd"):
                require((Path(target) / name).is_dir(), f"Docker-Verzeichnis fehlt: {name}", 1158)
        # A pinned directory keeps the write test on this filesystem even if
        # the mount is detached after the final check. No probe on status reads.
        if write:
            fd = os.open(target, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                require(mounted(target, pool["uuid"], "@" + flag.lower()), "Mount verschwunden.", 1159)
                with tempfile.TemporaryFile(dir=f"/proc/self/fd/{fd}") as probe:
                    probe.write(b"ArtimesServer")
                    probe.flush()
                    os.fsync(probe.fileno())
            finally:
                os.close(fd)


def pool_usage(pool: dict) -> dict:
    """Measure one verified subvolume. All purposes share its Btrfs space."""
    flag, target = next(iter(pool["mounts"].items()))
    try:
        # Ask for identity and counts in the same row. An absent mount must
        # never make the dashboard display free space on the system disk.
        row = run("findmnt", "-brn", "-M", target, "-o", "UUID,FSROOT,SIZE,USED,AVAIL")
        fsid, root, total, used, free = row.split()
        if fsid == pool["uuid"] and root == "/@" + flag.lower():
            return dict(fssize=int(total), fsused=int(used), fsavail=int(free))
    except (StorageError, ValueError, OSError):
        # Missing measurements do not invalidate a successful health check.
        pass
    return {}


def condition(pool: dict) -> str:
    """Status is observational. Missing media never trigger creation or repair."""
    try:
        keys = {d["key"] for d in scan()}
        if not keys.intersection(pool["devices"]):
            return "MISSING"
        verify(pool, write=False)
        return "READY"
    except (OSError, StorageError, ValueError, KeyError):
        return "DEGRADED"


def preflight(pools: list) -> None:
    """Resolve conflicts before stopping services or changing partition tables."""
    import shutil
    for tool in ("sfdisk", "mkfs.btrfs", "btrfs", "blkid", "findmnt", "mount",
                 "umount", "systemctl", "udevadm", "chattr", "lsattr", "systemd-escape", "findfs"):
        require(shutil.which(tool, path=ENV["PATH"]), f"Werkzeug fehlt: {tool}", 1160)
    for pool in pools:
        check_fstab(pool)
        for target in pool["mounts"].values():
            safe_directory(Path(target))


def release(pools: list) -> None:
    """Only unmount the exact paths reviewed by the operator. Never force."""
    members = [m for pool in pools for m in pool["members"]]
    targets = []
    for member in members:
        found = current(member, original=True, mounted=True)
        require(set(found["mounts"]) <= set(member["mounts"]), "Neuer Mount seit Planung.", 1161)
        targets.extend((path, member) for path in found["mounts"])
    for path, member in sorted(targets, key=lambda pair: -len(pair[0])):
        require(path in current(member, original=True, mounted=True)["mounts"], "Mount geändert.", 1162)
        run("umount", "--", path)
    for member in members:
        current(member, original=True)
        # A kernel-exclusive open catches busy devices in other mount namespaces.
        fd = os.open(member["path"], os.O_RDONLY | os.O_EXCL | os.O_NOFOLLOW)
        os.close(fd)


def consumers() -> list:
    """Only manage explicitly supported units. Never stop shared containerd."""
    # systemctl reports an error when none of the requested patterns matches.
    # Query the complete inventory, then filter locally. A fresh server with
    # no optional consumers is valid, a failed inventory must still abort.
    units = run("systemctl", "list-unit-files", "--no-legend", "--no-pager", "--full", "--plain")
    require(units, "systemctl list-unit-files hat keine Systemdienste aufgelistet.", 1163)
    names = []
    for line in units.splitlines():
        if not line.strip():
            continue
        unit = line.split()[0]
        if re.fullmatch(r"artimes-app-[A-Za-z0-9_-]+\.service|artimes-backup\.(service|timer)|docker\.(socket|service)", unit):
            names.append(unit)
        if unit == "containerd.service" and Path("/etc/artimes/containerd-exclusive").is_file():
            names.append(unit)
    order = {"artimes-backup.timer": 0, "artimes-backup.service": 1,
             "docker.socket": 3, "docker.service": 4, "containerd.service": 5}
    services = []
    for unit in sorted(names, key=lambda name: order.get(name, 2)):
        active = run("systemctl", "show", "-p", "ActiveState", "--value", unit)
        require(active in ("active", "inactive", "failed"), f"Dienst im Übergang: {unit}", 1164)
        services.append(dict(unit=unit, active=active == "active"))
    return services


def binding_text(pool: dict, unit: str) -> str:
    """Use exactly the same bytes for installation and ownership checks."""
    required = []
    for flag, target in pool["mounts"].items():
        if flag == "BACKUP" and not unit.startswith("artimes-backup."):
            continue
        mount_unit = run("systemd-escape", "--path", "--suffix=mount", target)
        required.extend([f"BindsTo={mount_unit}", f"After={mount_unit}",
                         f"ConditionPathIsMountPoint={target}"])
    if not required:
        return ""
    return "[Unit]\n" + "\n".join(required) + "\n"


def cancel_unpublished(pools: list, services: list) -> None:
    """Only retire unused service bindings. Never unmount or edit fstab."""
    table = mounts()
    for pool in pools:
        check_fstab(pool, unpublished=True)
        for target in pool["mounts"].values():
            require(target not in table, f"{target} bereits eingebunden. Bitte fortsetzen.", 1165)
        # Also catch a temporary top-level mount left behind after a crash.
        directory = Path("/sys/fs/btrfs") / pool["expected_uuid"]
        require(not directory.exists(), "Btrfs ist noch aktiv. Mounts am Server prüfen.", 1166)

    # Validate all files before removing any. Keep the shared maintenance
    # condition, prior pool dependencies and immutable mountpoints intact.
    owned = []
    for service in services:
        unit = service["unit"]
        folder = UNITS / (unit + ".d")
        require(not folder.is_symlink(), f"Verlinktes Unit-Verzeichnis: {folder}", 1167)
        for pool in pools:
            binding = folder / f"91-artimes-{pool['id']}.conf"
            require(not binding.is_symlink(), f"Verlinkte Dienstabhängigkeit: {binding}", 1168)
            if binding.exists():
                expected = binding_text(pool, unit)
                require(expected and binding.read_bytes() == expected.encode(),
                        f"Geänderte Dienstabhängigkeit bleibt erhalten. Bitte prüfen: {binding}", 1169)
                owned.append(binding)
    for binding in owned:
        binding.unlink()
    if services:
        run("systemctl", "daemon-reload")


def guard(pools: list, marker: Path, services: list) -> None:
    """Persist all boot interlocks before stopping the managed consumers."""
    if not services:
        return
    for service in services:
        unit = service["unit"]
        folder = UNITS / (unit + ".d")
        require(not folder.is_symlink(), f"Unsicheres Unit-Verzeichnis: {folder}", 1170)
        folder.mkdir(exist_ok=True)
        path = folder / "90-artimes-maintenance.conf"
        content = f"# ArtimesServer maintenance interlock\n[Unit]\nConditionPathExists=!{marker}\n"
        require(not path.is_symlink(), f"Verlinkte Unit-Ergänzung: {path}", 1171)
        if path.exists():
            require(path.read_text() == content, f"Fremde Unit-Ergänzung: {path}", 1172)
        else:
            atomic(path, content.encode(), 0o644)
        # A persistent mount dependency is also needed after maintenance,
        # including a cold boot with a missing drive. Each pool owns one
        # immutable drop-in so future additions cannot erase earlier guards.
        for pool in pools:
            text = binding_text(pool, unit)
            if text:
                binding = folder / f"91-artimes-{pool['id']}.conf"
                require(not binding.is_symlink(), "Verlinkte Mount-Abhängigkeit.", 1173)
                if binding.exists():
                    require(binding.read_text() == text, f"Mount-Abhängigkeit geändert: {binding}", 1174)
                else:
                    atomic(binding, text.encode(), 0o644)
    run("systemctl", "daemon-reload")


def stop(services: list) -> None:
    for service in services:
        unit = service["unit"]
        run("systemctl", "stop", unit, timeout=180)
        require(run("systemctl", "show", "-p", "ActiveState", "--value", unit) == "inactive",
                f"Dienst nicht gestoppt: {unit}", 1175)


def dependencies(services: list, pools: list) -> None:
    if any(s["active"] for s in services):
        for pool in pools:
            if pool["flags"] == ["BACKUP"]:
                backup_ready = condition(pool) == "READY"
                if not backup_ready:
                    for service in services:
                        if service["unit"].startswith("artimes-backup."):
                            service["active"] = False
                continue
            verify(pool, write=False)


def restart(services: list) -> None:
    for service in reversed(services):
        if service["active"]:
            run("systemctl", "start", service["unit"], timeout=180)
            # Keep systemd's state text for the operator if activation failed.
            run("systemctl", "is-active", service["unit"])
