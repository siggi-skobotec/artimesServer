# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Opt-in LincStation N1 drive indicators. See docs/n1-leds.md before enabling."""

import ctypes
import json
import logging
import os
from pathlib import Path
import re
import stat
from threading import Event, Lock, Thread
from inventory import display_key, disk_caption
from storage import StorageError, atomic
import time

# The installer never creates this file. Require local confirmation of both
# the hardware and the physical port order before touching the controller.
CONFIG = Path("/etc/artimes/n1-leds.json")
DMI = Path("/sys/class/dmi/id")
I2C = Path("/sys/bus/i2c/devices")
BOARD = {"sys_vendor": "LincPlus", "product_name": "LincStation N1",
         "board_name": "LincStation N1"}
PORTS = ["sata1", "sata2", "m2_1", "m2_2", "m2_3", "m2_4"]
FAULTS = {"WARNING", "CRITICAL", "FAILED"}


def configuration(path=CONFIG):
    """Only allow permutations of drive LEDs, never a bus or register override."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError("Untrusted configuration")
    data = json.loads(path.read_bytes())
    if data.get("enabled") is not True:
        return None
    ports = data["led_order"]
    if not isinstance(ports, list) or len(ports) != 6 or set(ports) != set(PORTS):
        raise ValueError("Invalid port order")
    if any((DMI / key).read_text().strip() != value for key, value in BOARD.items()):
        raise ValueError("Not a LincStation N1")
    if (DMI / "bios_version").read_text().strip() != data["confirmed_bios"]:
        raise ValueError("Firmware changed")
    mode = data.get("mode", "auto")
    if mode not in ("auto", "off"):
        raise ValueError("Invalid LED mode")
    usb = data.get("usb", "backup")
    if usb not in ("backup", "off") and not re.fullmatch("[0-9a-f]{64}", usb):
        raise ValueError("Invalid USB key")
    return ports, mode, usb


def adapter():
    # Bus numbers can change across boots. Match only the Intel SMBus at
    # the observed PCI function. Never scan display buses or probe addresses.
    matches = []
    for path in I2C.glob("i2c-*"):
        if path.resolve().parent.name != "0000:00:1f.4":
            continue
        if (path / "name").read_text().strip() == "SMBus I801 adapter at 0000:00:1f.4":
            matches.append(path)
    if len(matches) != 1 or (I2C / (matches[0].name[4:] + "-0026")).exists():
        raise ValueError("Missing or occupied SMBus")
    return Path("/dev") / matches[0].name


def port(path):
    """Use physical PCI roots and ATA ports, independent of discovery order."""
    nvme = re.match(r"^/sys/devices/pci0000:00/0000:00:1c\.([4-7])/[^/]+/nvme/", path)
    if nvme:
        return "m2_" + str(int(nvme[1]) - 3)
    sata = re.match(r"^/sys/devices/pci0000:00/0000:00:17\.0/ata([12])/", path)
    if sata:
        return "sata" + sata[1]
    return None


def usb_drives(disks):
    """Offer only unique, stable USB identities. Never fall back to sdX."""
    candidates = {}
    for disk in disks:
        if disk.get("connection") != "USB" or disk.get("system") or not disk.get("identity"):
            continue
        key = display_key(disk)
        if key in candidates:
            candidates[key] = None
        else:
            candidates[key] = disk
    return {key: disk for key, disk in candidates.items() if disk}


def backup_state(pools, drives):
    """Follow a single managed USB backup member, even if it is unplugged."""
    members = [member for pool in pools if "BACKUP" in pool["flags"]
               for member in pool["members"]
               if member.get("connection") == "USB" or "/usb" in member.get("bus", "")]
    if len(members) != 1:
        return None
    member = members[0]
    matches = [disk for disk in drives.values()
               if disk["identity"].strip() == member["identity"] and disk["size"] == member["size"]]
    if len(matches) != 1:
        return True
    return matches[0]["health"]["state"] in FAULTS


def read_states(disks):
    # Reuse the normal SMART inventory. Multiple namespaces on one physical
    # drive share an LED, so the worst reported state wins.
    states = {}
    for disk in disks:
        location = port(str((Path("/sys/class/block") / disk["kname"]).resolve()))
        if location:
            failed = disk["health"]["state"] in FAULTS
            states[location] = states.get(location, False) or failed
    return states


class Transaction(ctypes.Structure):
    """Linux i2c-dev ABI for SMBus byte-data writes."""
    _fields_ = [("read_write", ctypes.c_uint8), ("command", ctypes.c_uint8),
                ("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def writer(fd):
    import fcntl

    # I2C_SLAVE respects kernel ownership. Never use I2C_SLAVE_FORCE.
    fcntl.ioctl(fd, 0x0703, 0x26)

    # Require an acknowledgement at the documented address before writing.
    # A response alone cannot identify the chip. Manual opt-in is still required.
    data = ctypes.create_string_buffer(34)
    fcntl.ioctl(fd, 0x0720, Transaction(1, 0, 1, ctypes.addressof(data)))
    time.sleep(0.012)

    def send(register, mask):
        # The kernel copies one data byte for I2C_SMBUS_BYTE_DATA.
        # Keep the referenced storage alive until ioctl has returned.
        value = ctypes.c_uint8(mask)
        request = Transaction(0, register, 2, ctypes.addressof(value))
        fcntl.ioctl(fd, 0x0720, request)
        time.sleep(0.012)

    return send


def display(send, order, states, previous, phase):
    """Channel 3 is the optional front network indicator, separate from the NIC."""
    # The N1 has paired white and amber outputs. SATA starts at bit 2
    # in bank zero. NVMe starts at bit 0 in bank one. Use the steady mode
    # and time the fault signal ourselves because firmware blink rates vary.
    channels = [1, 2, 4, 5, 6, 7, 3]
    order = order + ["usb"]
    for channel, name in zip(channels, order):
        lit = name in states and (not states[name] or phase)
        if previous.get(name) == lit:
            continue
        bank, bit = divmod(2 * channel, 8)
        if name not in previous:
            send(0x50 + 2 * channel, 0)
            send(0xB0 + bank, 2 << bit)
        send((0xA0 if lit else 0xB0) + bank, 1 << bit)
        previous[name] = lit


class Controller:
    """One writer for startup, live mode changes and fault blinking."""

    def __init__(self, cache, stop, manager=None):
        self.manager = manager
        self.cache = cache
        self.stop = stop
        self.lock = Lock()
        self.changed = Event()
        self.mode = "disabled"
        self.order = PORTS
        self.usb = "backup"
        self.usb_states = {}
        self.error = ""
        self.states = {}
        self.worker = None

    def snapshot(self):
        try:
            supported = all((DMI / key).read_text().strip() == value for key, value in BOARD.items())
            if supported:
                adapter()
        except OSError:
            supported = False
        except ValueError:
            supported = False
        choices = {}
        if supported:
            for key, disk in usb_drives(self.cache.get()["disks"]).items():
                choices[key] = dict(name=disk["kname"], caption=disk_caption(disk), size=disk["size"])
        with self.lock:
            return dict(usb=self.usb, choices=choices, supported=supported, mode=self.mode, order=self.order,
                        error=self.error, states=self.states)

    def start(self):
        if not CONFIG.exists():
            return
        try:
            settings = configuration(CONFIG)
            if settings:
                with self.lock:
                    self.activate(*settings)
        except Exception:
            self.error = "LED-Konfiguration, BIOS und SMBus prüfen."
            logging.error(self.error)

    def save(self, mode, order, usb=None):
        # The browser can select only a mode and the order within each
        # connector family. Never accept firmware values or register numbers.
        if (mode not in ("auto", "off") or not isinstance(order, list)
                or not all(isinstance(item, str) for item in order)
                or sorted(order[:2]) != PORTS[:2] or sorted(order[2:]) != PORTS[2:]):
            raise StorageError("[AS-2401] Jeden Anschluss genau einmal zuordnen.")
        status = self.snapshot()
        if not status["supported"]:
            raise StorageError("[AS-2402] LincStation N1 oder SMBus nicht verfügbar.")
        with self.lock:
            # An old browser form must preserve an existing assignment.
            if usb is None:
                usb = self.usb
            if not isinstance(usb, str) or (usb not in ("backup", "off", self.usb) and usb not in status["choices"]):
                raise StorageError("[AS-2407] USB-Laufwerk fehlt oder ist nicht eindeutig. Status aktualisieren.")
            if CONFIG.is_symlink():
                raise StorageError("[AS-2403] LED-Konfigurationspfad unsicher.")
            data = dict(enabled=True, mode=mode, led_order=order, usb=usb,
                        confirmed_bios=(DMI / "bios_version").read_text().strip())
            atomic(CONFIG, json.dumps(data).encode())
            self.activate(order, mode, usb)

    def activate(self, order, mode, usb):
        self.usb = usb
        self.mode, self.order = mode, order
        self.error = ""
        self.changed.set()
        if self.worker is None:
            self.worker = Thread(target=self.run, name="n1-leds", daemon=True)
            self.worker.start()

    def refresh(self, finished):
        # SMART can block for seconds. Never delay the 250 ms half-cycle.
        while not finished.is_set():
            try:
                disks = self.cache.get()["disks"]
                current = read_states(disks)
                drives = usb_drives(disks)
                usb_states = {key: disk["health"]["state"] in FAULTS for key, disk in drives.items()}
                pools = self.manager.state["pools"] if self.manager else []
                usb_states["backup"] = backup_state(pools, drives)
                with self.lock:
                    self.usb_states = usb_states
                    self.states = {**dict.fromkeys(self.states, True), **current}
            except Exception:
                logging.warning("N1-LEDs · Inventar fehlt, letzte Anzeige bleibt erhalten.")
            finished.wait(30)

    def run(self):
        finished = Event()
        try:
            with open(adapter(), "r+b", buffering=0) as bus:
                send = writer(bus.fileno())
                Thread(target=self.refresh, args=(finished,), daemon=True, name="n1-inventory").start()
                previous = {}
                while not self.stop.is_set():
                    with self.lock:
                        if self.changed.is_set():
                            previous.clear()
                            self.changed.clear()
                        order = self.order
                        usb = self.usb
                        states = {}
                        if self.mode == "auto":
                            states = self.states.copy()
                            # Keep the light dark until the first inventory is ready.
                            if usb != "off" and self.usb_states:
                                fault = self.usb_states.get(usb, True)
                                if fault is not None:
                                    states["usb"] = fault
                    tick = int(time.monotonic() * 4)
                    display(send, order, states, previous, tick % 2 == 0)
                    self.changed.wait(max(0, (tick + 1) / 4 - time.monotonic()))
        except Exception:
            with self.lock:
                self.error = "LED-Zugriff fehlgeschlagen. Controller und SMBus prüfen."
                self.worker = None
                logging.error(self.error)
        finally:
            finished.set()
