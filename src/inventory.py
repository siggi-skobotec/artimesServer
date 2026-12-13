# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Read-only inventory. Missing observations remain unknown."""

from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
from datetime import datetime, timezone

HERE = Path(__file__).resolve().parent
VERSION = "0.1"
COLUMNS = ("NAME,KNAME,PATH,TYPE,SIZE,MODEL,VENDOR,SERIAL,WWN,TRAN,SUBSYSTEMS,FSTYPE,"
           "LABEL,UUID,MOUNTPOINTS,FSSIZE,FSUSED,FSAVAIL,START,LOG-SEC,RO")


def read(path: str | Path) -> str:
    """Treat unavailable kernel attributes as missing measurements."""
    try:
        return Path(path).read_text(errors="replace").strip("\0 \n")
    except OSError:
        return ""


def probe(*args: str) -> tuple[dict, int]:
    """Collect JSON and the exit code separately because SMART returns a bit mask."""
    try:
        result = subprocess.run(args, timeout=4, capture_output=True, check=False,
                                env={"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
        data = json.loads(result.stdout)
        if isinstance(data, dict):
            return data, result.returncode
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return {}, -1


def smart_unavailable(data: dict) -> bool:
    """Distinguish unavailable SMART from timeouts and failed measurements."""
    support = data.get("smart_support") or {}
    if support.get("available") is False:
        return True

    # Some USB bridges prevent smartctl from identifying the drive at all.
    # A generic failure to open a device is not evidence of missing support.
    messages = (data.get("smartctl") or {}).get("messages") or []
    for item in messages:
        text = item.get("string", "").lower()
        if "unknown usb bridge" in text or "smart support is: unavailable" in text:
            return True
    return False


def health(data: dict, code: int, life: str = "", eol: str = "") -> dict:
    """Combine device-specific evidence without treating missing data as success."""
    nvme = data.get("nvme_smart_health_information_log") or {}
    passed = (data.get("smart_status") or {}).get("passed")
    temp = (data.get("temperature") or {}).get("current", nvme.get("temperature"))
    errors = nvme.get("media_errors")
    wear = nvme.get("percentage_used")
    warning = nvme.get("critical_warning")
    attrs = (data.get("ata_smart_attributes") or {}).get("table", [])
    sectors = {a.get("name"): a.get("raw", {}).get("value") for a in attrs
               if a.get("id") in (5, 197, 198)}
    flags = max(0, code)
    levels = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]+)", life)]
    if passed is False or flags & 8:
        state = "FAILED"
    elif warning or flags & 16 or eol == "0x03" or max(levels, default=0) >= 11:
        state = "CRITICAL"
    elif (flags & 224 or errors or any(sectors.values()) or eol == "0x02"
          or max(levels, default=0) >= 10 or (isinstance(wear, int) and wear >= 100)):
        state = "WARNING"
    elif smart_unavailable(data):
        state = "SMART_UNAVAILABLE"
    elif passed is True and code == 0:
        state = "HEALTHY"
    else:
        state = "UNKNOWN"
    return dict(state=state, temperature=temp, media_errors=errors, wear=wear,
                critical_warning=warning, sectors=sectors, lifetime=life, pre_eol=eol,
                smart_exit=code if code >= 0 else None)


def inspect_disk(name: str) -> dict:
    """Read health information for one kernel device without changing its settings."""
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", name):
        return health({}, -1)
    data, code = probe("/usr/sbin/smartctl", "-a", "-j", "/dev/" + name)
    dev = Path("/sys/class/block") / name / "device"
    return health(data, code, read(dev / "life_time"), read(dev / "pre_eol_info"))


def walk(node: dict):
    """Visit the entire device tree, including nested logical volumes."""
    yield node
    for child in node.get("children", []):
        yield from walk(child)


def mounts(node: dict) -> list:
    """Normalize mount information before checking system paths or rendering rows."""
    return [p for p in node.get("mountpoints") or [] if p]


# A volume containing any of these paths protects all its backing devices.
SYSTEM_PATHS = {
    "/", "/boot", "/boot/efi", "/efi", "/usr", "/var", "/opt", "/etc",
    "/opt/artimes", "/var/lib", "/var/lib/artimes", "[SWAP]",
}


def connection_label(disk: dict, bus: str = "") -> str:
    """Describe the physical connection without changing the raw transport or identity."""
    transport = (disk.get("tran") or "").strip().lower()
    subsystems = (disk.get("subsystems") or "").lower().split(":")

    # USB enclosures may report the protocol of the enclosed SATA drive.
    # Check the outward-facing connection before interpreting that protocol.
    if "usb" in subsystems or transport == "usb":
        return "USB"

    # The storage scanner already resolves this path for identity checks.
    # Dashboard snapshots only have lsblk data, so resolve the link here.
    name = disk["kname"]
    if not bus and re.fullmatch(r"sd[a-z]+|hd[a-z]+", name):
        try:
            bus = str((Path("/sys/class/block") / name).resolve(strict=True))
        except (OSError, RuntimeError):
            # Hot removal should not invalidate the entire dashboard.
            bus = ""
    if re.search(r"/usb[0-9]+/", bus):
        return "USB"

    if transport == "sata" or "sata" in subsystems:
        return "SATA"

    # ATA ports can also carry parallel ATA. Only infer SATA from a
    # negotiated serial link speed, never from an sdX name alone.
    port = re.search(r"/ata([0-9]+)/", bus)
    if port and transport in ("", "ata", "scsi"):
        speed = read(f"/sys/class/ata_link/link{port[1]}/sata_spd")
        if re.match(r"[1-9]", speed):
            return "SATA"

    # MMC and SD cards share the mmcblk naming scheme. Only claim embedded
    # MMC when the kernel confirms a non-removable MMC device.
    if re.fullmatch(r"mmcblk\d+", name):
        device = Path("/sys/class/block") / name
        kind = read(device / "device/type")
        if kind == "SD":
            return "SD"
        if kind == "MMC" and read(device / "removable") == "0":
            return "eMMC"
        return "MMC"

    if transport == "nvme":
        return "NVMe"
    return transport.upper()


def classify(nodes: list, swaps: set, inspect=inspect_disk) -> tuple[list, list]:
    """Track shared volumes by identity so every backing system disk is marked."""
    disks = []
    volumes = {}
    system_ids = set()
    for disk in nodes:
        if disk.get("type") != "disk" or re.match(r"^(ram|zram|loop|fd|mmcblk\d+boot)", disk["kname"]):
            continue
        disk["connection"] = connection_label(disk)
        disk["health"] = inspect(disk["kname"])
        disk["identity"] = disk.get("wwn") or disk.get("serial")
        disk["system"] = False
        disks.append(disk)
        for node in walk(disk):
            key = node.get("uuid") or node.get("kname")
            for field in ("size", "fssize", "fsused", "fsavail", "start"):
                if isinstance(node.get(field), str):
                    node[field] = int(node[field]) if node[field].isdigit() else None
            # Swap may be listed only in /proc/swaps. Check it independently.
            is_swap = node.get("path") in swaps
            system_mount = any(path in SYSTEM_PATHS for path in mounts(node))
            if is_swap or system_mount:
                disk["system"] = True
                system_ids.add(key)
            fs = node.get("fstype")
            pooled = fs in ("btrfs", "linux_raid_member", "zfs_member", "LVM2_member")
            logical = node["type"] not in ("disk", "part")
            if pooled or logical:
                if fs == "LVM2_member" and node.get("children"):
                    continue  # LVs are reported by lsblk as children.
                if fs == "linux_raid_member" and node.get("children"):
                    continue
                group = (fs or node["type"], key)
                vol = volumes.setdefault(group, dict(name=node.get("label") or node["name"],
                    kind=node["type"] if node["type"] not in ("part", "disk") else fs,
                    uuid=node.get("uuid"), members=[], mounts=[], size=None, used=None, free=None))
                if disk["name"] not in vol["members"]:
                    vol["members"].append(disk["name"])
                for mount in mounts(node):
                    if mount not in vol["mounts"]:
                        vol["mounts"].append(mount)
                if node.get("fssize") is not None:
                    vol.update(size=node["fssize"], used=node.get("fsused"), free=node.get("fsavail"))
                elif node["type"] not in ("disk", "part") and vol["size"] is None:
                    vol["size"] = node.get("size")

    # A later member can reveal a system mount shared with an earlier disk.
    for disk in disks:
        if any((n.get("uuid") or n.get("kname")) in system_ids for n in walk(disk)):
            disk["system"] = True
        disk["pools"] = [v["name"] for v in volumes.values() if disk["name"] in v["members"]]
        disk["alias"] = None
        disk["registered"] = None

    # Report the worst member state, including incomplete health data.
    priority = ["HEALTHY", "SMART_UNAVAILABLE", "UNKNOWN", "WARNING", "CRITICAL", "FAILED"]
    for vol in volumes.values():
        vol["state"] = max((d["health"]["state"] for d in disks if d["name"] in vol["members"]),
                           key=priority.index)
    return disks, list(volumes.values())


def disk_caption(disk: dict) -> str:
    """Keep useful model names alongside the external connection."""
    model = (disk.get("model") or "").strip()
    connection = disk.get("connection") or ""
    # Bridges sometimes supply only the protocol as the model. Never
    # rewrite the original field used by preferences and storage checks.
    if model.upper() in ("SCSI", "ATA", connection.upper()):
        return connection or model or "Laufwerk"
    return " · ".join(filter(None, (model, connection))) or "Laufwerk"


def display_key(disk: dict) -> str:
    """Identify a display preference only. Never use this for storage operations."""
    # Some USB sticks have no hardware serial. Their filesystem UUIDs can
    # identify the medium across reboots, even when its Linux name changes.
    if disk.get("identity"):
        identity = ["device", disk["identity"]]
    else:
        uuids = sorted(node["uuid"] for node in walk(disk)
                       if node["type"] in ("disk", "part") and node.get("uuid"))
        if not uuids:
            return ""
        identity = ["filesystem", uuids]

    # Store only a digest in the display settings and send it in admin forms.
    identity.extend([disk.get("model"), disk.get("size")])
    return sha256(json.dumps(identity).encode()).hexdigest()


def snapshot() -> dict:
    """Combine device observations with host data and report gaps explicitly."""
    raw, result = probe("/usr/bin/lsblk", "--json", "--bytes", "--tree", "--output", COLUMNS)
    swaps = {line.split()[0] for line in read("/proc/swaps").splitlines()[1:] if line.strip()}
    disks, volumes = classify(raw.get("blockdevices", []), swaps)
    issues = []
    if result or not disks:
        issues.append("Datenträgerinventar fehlt oder ist unvollständig.")
    if not any("/" in mounts(n) for d in disks for n in walk(d)):
        issues.append("Root-Dateisystem keinem physischen Gerät sicher zugeordnet.")
    if any(not d["identity"] for d in disks):
        issues.append("Stabile Gerätekennung teilweise nicht verfügbar.")
    ids = [d["identity"] for d in disks if d["identity"]]
    if len(set(ids)) != len(ids):
        issues.append("Mehrdeutige Gerätekennungen erkannt.")
    memory = re.search(r"MemTotal:\s+(\d+)", read("/proc/meminfo"))
    cpu = re.search(r"^(?:model name|Hardware)\s*:\s*(.+)$", read("/proc/cpuinfo"), re.M)
    dmi = Path("/sys/class/dmi/id")
    try:
        system = platform.freedesktop_os_release().get("PRETTY_NAME")
    except OSError:
        system = None
    root = os.statvfs("/")
    return dict(version=VERSION, revision=read(HERE / "REVISION") or "lokal",
                timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                host=platform.node(), os=system, kernel=platform.release(),
                arch=platform.machine(), cpu=cpu[1] if cpu else None,
                ram=int(memory[1])*1024 if memory else None,
                manufacturer=read(dmi / "sys_vendor"), product=read(dmi / "product_name"),
                board=read(dmi / "board_name") or read("/proc/device-tree/model"),
                root=dict(size=root.f_blocks*root.f_frsize, free=root.f_bavail*root.f_frsize,
                          used=(root.f_blocks-root.f_bfree)*root.f_frsize),
                disks=disks, volumes=volumes, issues=issues)
