# SPDX-FileCopyrightText: 2026 Siegurt Skoda (SkoBoTec UG)
# SPDX-License-Identifier: GPL-3.0-or-later
# See NOTICE for attribution and LICENSE for the license terms.
"""Synthetic device paths and register traces. Never open a real SMBus."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import n1_leds as leds


ORDER = ["sata1", "sata2", "m2_1", "m2_2", "m2_3", "m2_4"]


class Indicators(unittest.TestCase):
    def test_pci_paths_survive_renumbering(self):
        base = "/sys/devices/pci0000:00/0000:00:"
        for number in range(1, 5):
            path = base + f"1c.{number+3}/0000:02:00.0/nvme/nvme9/nvme9n1"
            self.assertEqual(leds.port(path), f"m2_{number}")
        for number in (1, 2):
            self.assertEqual(leds.port(base + f"17.0/ata{number}/host0/block/sda"), f"sata{number}")
        for suffix in ("14.0/usb1/host0/block/sda", "1a.0/mmc_host/mmc0", "1c.0/net"):
            self.assertIsNone(leds.port(base + suffix))

    def test_drive_only_masks_and_no_redundant_writes(self):
        trace = []
        previous = {}
        def send(reg, mask):
            trace.append((reg, mask))

        states = dict.fromkeys(ORDER, False)
        leds.display(send, ORDER, states, previous, True)
        self.assertEqual([r for r, m in trace if m == 0], [0x52,0x54,0x58,0x5a,0x5c,0x5e,0x56])
        self.assertEqual([m for r, m in trace if r == 0xa0], [4,16])
        self.assertEqual([m for r, m in trace if r == 0xb0], [8,32,128,64])
        self.assertEqual([m for r, m in trace if r == 0xa1], [1,4,16,64])
        trace.clear()
        leds.display(send, ORDER, states, previous, False)
        self.assertEqual(trace, [])

    def test_populated_slots_one_and_three_only_blink_fault(self):
        previous = {}
        send = Mock()
        states = {"m2_1":False, "m2_3":True}
        leds.display(send, ORDER, states, previous, True)
        self.assertEqual({name for name, on in previous.items() if on}, set(states))
        send.reset_mock()
        for phase in (False, True, False, True):
            leds.display(send, ORDER, states, previous, phase)
        self.assertEqual([c.args for c in send.call_args_list], [(0xb1,16),(0xa1,16)] * 2)

    def test_usb_selection_survives_device_renumbering(self):
        drive = dict(kname="sda", connection="USB", identity="backup", size=2**41)
        stick = dict(kname="sdb", connection="USB", identity="flash", size=2**32)
        key = leds.display_key(drive)
        disks = [dict(stick, kname="sda"), dict(drive, kname="sdb")]
        self.assertEqual(leds.usb_drives(disks)[key]["kname"], "sdb")
        self.assertNotIn(key, leds.usb_drives([drive, drive]))
        for changes in (dict(system=True), dict(connection="SATA"), dict(identity=None)):
            self.assertFalse(leds.usb_drives([dict(drive, **changes)]))

    def test_backup_assignment_ignores_flash_and_tracks_removal(self):
        drive = dict(identity="backup", size=2**41, connection="USB", health={"state":"HEALTHY"})
        stick = dict(drive, identity="flash", size=2**32)
        pools = [dict(flags=["BACKUP"], members=[drive.copy()])]
        self.assertFalse(leds.backup_state(pools, leds.usb_drives([drive, stick])))
        self.assertTrue(leds.backup_state(pools, leds.usb_drives([stick])))
        drive["health"]["state"] = "FAILED"
        self.assertTrue(leds.backup_state(pools, leds.usb_drives([drive])))
        self.assertIsNone(leds.backup_state([], {}))
        self.assertIsNone(leds.backup_state(pools * 2, {}))

    def test_seventh_channel_and_white_blink(self):
        send = Mock()
        previous = dict.fromkeys(ORDER, False)
        leds.display(send, ORDER, {"usb":False}, previous, False)
        self.assertEqual([c.args for c in send.call_args_list], [(0x56,0), (0xb0,128), (0xa0,64)])
        send.reset_mock()
        for phase in (False, True, False, True):
            leds.display(send, ORDER, {"usb":True}, previous, phase)
        self.assertEqual([c.args for c in send.call_args_list], [(0xb0,64),(0xa0,64)] * 2)
        leds.display(send, ORDER, {}, previous, True)
        send.assert_called_with(0xb0,64)

    def test_no_access_without_confirmation(self):
        with patch.object(leds, "configuration", return_value=None), patch.object(leds, "adapter") as bus:
            leds.Controller(Mock(), Mock()).start()
            bus.assert_not_called()
