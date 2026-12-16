"""What the app does differently on Linux: the scope's drive during a firmware update (scopeapp.drive.LinuxDrives), the
device's access rights (scopelink.transport), the fonts it brings. A made-up /sys, mount table and udisksctl stand in, so
most of it runs everywhere; desktop/tools/virtual_usb.py tries the real thing."""
import hashlib
import os
import sys
import tempfile
import unittest
from unittest import mock

import app_helpers as ah
from test_transport import FakeCore, FakeDevice, FakeUSBError, FakeUtil

from PySide6 import QtGui

from scopeapp import drive, links, theme
from scopeapp.views import results
from scopelink.errors import TransportError
from scopelink.transport import UsbTransport

MOUNTS = """23 28 0:21 / /proc rw,nosuid shared:13 - proc proc rw
29 1 8:2 / / rw,relatime shared:1 - ext4 /dev/sda2 rw
"""


def put(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Pc:
    """A PC's /sys/block and mount table in a temp folder, and a udisksctl that mounts what it is told."""

    def __init__(self, folder):
        self.folder, self.block = folder, os.path.join(folder, "block")
        self.mounts = os.path.join(folder, "mountinfo")
        put(self.mounts, MOUNTS)
        self.disk("sda", "8:0", removable=0, parts={"sda2": "8:2"})
        self.disk("loop0", "7:0", removable=1)
        self.calls, self.refuse, self.now = [], None, 100.0
        self.drives = drive.LinuxDrives(block=self.block, mounts=self.mounts, run=self.run, clock=lambda: self.now)

    def disk(self, name, number, removable=1, parts=None):
        put(os.path.join(self.block, name, "dev"), number + "\n")
        put(os.path.join(self.block, name, "removable"), f"{removable}\n")
        os.makedirs(os.path.join(self.block, name, "queue"), exist_ok=True)
        for part, part_number in (parts or {}).items():
            put(os.path.join(self.block, name, part, "dev"), part_number + "\n")
            put(os.path.join(self.block, name, part, "partition"), "1\n")

    def mount(self, number, at):
        with open(self.mounts, "a", encoding="utf-8") as f:
            f.write(f"99 29 {number} / {at} rw,nosuid,nodev,relatime shared:200 - vfat /dev/x rw,uid=1000\n")

    def run(self, *command):
        self.calls.append(command)
        if self.refuse:
            return 1, self.refuse
        if command[1] == "mount":
            self.mount("8:16", "/media/me/SCOPE")
            return 0, "Mounted /dev/sdb at /media/me/SCOPE"
        put(self.mounts, MOUNTS)
        return 0, "Unmounted /dev/sdb."


class TheDrive(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pc = Pc(folder.name)
        self.drives = self.pc.drives
        self.drives.prepare()

    def test_only_removable_disks_count_and_a_partition_stands_for_its_disk(self):
        self.assertEqual(self.drives.letters(), set())                     # not the PC's own disk, no loop device
        self.pc.disk("sdb", "8:16")
        self.pc.disk("sdc", "8:32", parts={"sdc1": "8:33"})
        self.assertEqual(self.drives.letters(), {"sdb", "sdc1"})
        self.assertEqual(drive.label(self.drives, "sdb"), "/dev/sdb")

    def test_a_drive_the_desktop_has_mounted(self):
        self.pc.disk("sdb", "8:16")
        self.pc.mount("8:16", r"/media/me/NO\040NAME")                     # a blank in a mount point is \040 there
        self.assertEqual(self.drives.root("sdb"), "/media/me/NO NAME/")
        self.assertEqual(self.pc.calls, [])                                # nothing to mount

    def test_a_drive_nobody_mounts_is_mounted_after_a_moment(self):
        self.pc.disk("sdb", "8:16")
        with self.assertRaisesRegex(OSError, "not mounted"):
            self.drives.root("sdb")                                        # the desktop gets its chance first
        self.pc.now += drive.MOUNT_GRACE - 0.1
        self.assertRaises(OSError, self.drives.root, "sdb")
        self.assertEqual(self.pc.calls, [])
        self.pc.now += 0.2
        self.assertEqual(self.drives.root("sdb"), "/media/me/SCOPE/")
        self.assertEqual(self.pc.calls, [("udisksctl", "mount", "-b", "/dev/sdb", "--no-user-interaction")])

    def test_a_refused_mount_is_tried_again_now_and_then_and_says_why(self):
        self.pc.disk("sdb", "8:16")
        self.pc.refuse = "Error mounting /dev/sdb: Not authorized to perform operation"
        self.assertRaises(OSError, self.drives.root, "sdb")
        for _ in range(50):
            self.pc.now += 0.1
            try:
                self.drives.root("sdb")
            except OSError as e:
                why = str(e)
        self.assertIn("Not authorized", why)
        self.assertTrue(1 <= len(self.pc.calls) <= 3, self.pc.calls)

    def test_find_drive_says_what_is_missing(self):
        self.assertEqual(drive.find_drive(self.drives, set()), (None, "no new removable drive"))
        self.pc.disk("sdb", "8:16")
        letter, why = drive.find_drive(self.drives, set())
        self.assertIsNone(letter)
        self.assertRegex(why, "/dev/sdb: not mounted")
        self.assertEqual(drive.find_drive(self.drives, {"sdb"}), (None, "no new removable drive"))     # it was there before

    def test_letting_go(self):
        self.pc.disk("sdb", "8:16")
        self.pc.mount("8:16", "/media/me/SCOPE")
        root = self.drives.root("sdb")
        self.assertEqual(self.drives.release("sdb"), (True, "/dev/sdb: written out and unmounted"))
        self.assertEqual(self.pc.calls, [("udisksctl", "unmount", "-b", "/dev/sdb", "--no-user-interaction")])
        self.pc.now += 60
        self.assertEqual(self.drives.root("sdb"), root)                    # still named in the log, and not mounted again
        self.assertEqual(len(self.pc.calls), 1)
        self.drives.prepare()                                              # the next update starts afresh
        self.assertRaises(OSError, self.drives.root, "sdb")

    def test_letting_go_refused(self):
        self.pc.disk("sdb", "8:16")
        self.pc.mount("8:16", "/media/me/SCOPE")
        self.drives.root("sdb")
        self.pc.refuse = "target is busy"
        released, text = self.drives.release("sdb")
        self.assertFalse(released)
        self.assertIn("target is busy", text)
        self.assertIn("no harm", text)

    def test_which_side_this_pc_has(self):
        with mock.patch.object(sys, "platform", "linux"):
            self.assertIsInstance(drive.for_this_pc(), drive.LinuxDrives)
            self.assertTrue(drive.for_this_pc().supported())
        with mock.patch.object(sys, "platform", "win32"):
            self.assertIsInstance(drive.for_this_pc(), drive.WindowsDrives)
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertIn("needs Windows or Linux", drive.for_this_pc().why_not())

    @unittest.skipUnless(sys.platform.startswith("linux"), "the read past the cache is a Linux call")
    def test_sha256_as_the_disk_returns_it(self):
        with tempfile.TemporaryDirectory(dir=os.path.expanduser("~")) as folder:       # (a disk: /tmp may be memory)
            for size in (0, 1, 4096, 65536, 65537, 461000):
                data, path = os.urandom(size), os.path.join(folder, f"f{size}")
                drive.write_synced(data, path)
                seen = []
                self.assertEqual(self.drives.digest(path, lambda done, total: seen.append((done, total))),
                                 hashlib.sha256(data).hexdigest(), size)
                self.assertEqual(seen[-1:], [(size, size)] if size else [])
            self.assertRaises(OSError, self.drives.digest, os.path.join(folder, "missing"))


class AccessRights(unittest.TestCase):
    def open(self, device):
        return UsbTransport(usb_core=FakeCore(device), usb_util=FakeUtil(), backend=object())

    def device(self, number, text):
        device = FakeDevice()

        def refuse():
            error = FakeUSBError(text)
            error.errno = number
            raise error
        device.get_active_configuration = device.set_configuration = refuse
        return device

    def test_not_allowed_names_the_rule(self):
        with mock.patch.object(sys, "platform", "linux"):
            with self.assertRaisesRegex(TransportError, "(?s)not allowed.*udev rule.*unplug"):
                self.open(self.device(13, "[Errno 13] Access denied (insufficient permissions)"))

    def test_held_by_another_program(self):
        with self.assertRaisesRegex(TransportError, "another program"):
            self.open(self.device(16, "[Errno 16] Resource busy"))

    def test_any_other_refusal_is_a_transport_error_too(self):
        with self.assertRaisesRegex(TransportError, "could not be opened.*something"):
            self.open(self.device(5, "something"))

    def test_a_kernel_driver_lets_go_first(self):
        device = FakeDevice()
        device.asked = []
        device.is_kernel_driver_active = lambda n: device.asked.append(("active", n)) or True
        device.detach_kernel_driver = lambda n: device.asked.append(("detach", n))
        with mock.patch.object(sys, "platform", "linux"):
            self.open(device)
        self.assertEqual(device.asked, [("active", 0), ("detach", 0)])

    def test_not_found_names_the_windows_driver_only_on_windows(self):
        for platform, named in (("win32", True), ("linux", False)):
            with mock.patch.object(sys, "platform", platform):
                with self.assertRaisesRegex(TransportError, "not found") as caught:
                    self.open(None)
            self.assertEqual("WinUSB" in str(caught.exception), named)

    def test_the_device_page_names_the_way_in(self):
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(links.usb_name(), "USB 5345:1234 · libusb")
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(links.usb_name(), "USB 5345:1234 · WinUSB")


class TheRule(unittest.TestCase):
    def test_the_udev_rule_covers_the_scope_and_is_the_one_the_app_names(self):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "linux", "70-openhds.rules")
        with open(path, encoding="ascii") as f:
            rule = [line for line in f.read().splitlines() if line and not line.startswith("#")]
        self.assertEqual(len(rule), 1)
        for part in ('ATTRS{idVendor}=="5345"', 'ATTRS{idProduct}=="1234"', 'TAG+="uaccess"'):
            self.assertIn(part, rule[0])


class Fonts(unittest.TestCase):
    def test_a_caption_that_just_misses_gets_smaller_before_it_is_cut(self):
        """Fonts differ in width from system to system: the line beside the tabs stands whole if a point less does it."""
        ah.qapp()
        caption = results._Caption()
        caption.show()                                                     # (a hidden widget is told its size when it is shown)
        self.addCleanup(caption.close)
        text = "capture 3 · 125.5 Hz a bin"
        caption.setText(text)
        wide = QtGui.QFontMetrics(theme.mono_font(12)).horizontalAdvance(text)
        less, least = (QtGui.QFontMetrics(theme.mono_font(size)).horizontalAdvance(text) for size in (11, 10))
        steps = [(wide + 2, 12, True), (less + 1, 11, True), (least + 1, 10, True), (least - 20, 12, False), (wide + 2, 12, True)]
        if least + 1 >= less:                                              # (a font that is as wide at 10 as at 11 pixels)
            del steps[2]
        for width, size, whole in steps:
            caption.resize(width, 20)
            self.assertEqual((caption.font().pixelSize(), caption.shown() == text), (size, whole), width)
            self.assertEqual(caption.toolTip(), "" if whole else text)

    def test_the_fonts_are_there_with_their_licences(self):
        names = set(os.listdir(theme.FONT_DIR))
        self.assertEqual({n for n in names if n.endswith(".ttf")},
                         {f"{f}-{w}.ttf" for f in ("Inter", "JetBrainsMonoNL") for w in ("Regular", "Medium", "SemiBold")})
        self.assertLessEqual({"Inter-LICENSE.txt", "JetBrainsMono-LICENSE.txt"}, names)

    @unittest.skipIf(os.name == "nt", "Windows has the fonts the app is laid out for")
    def test_they_are_the_ones_in_use(self):
        ah.qapp()
        self.assertEqual(theme.ui_family(), "Inter")
        self.assertIn(theme.mono_family(), ("JetBrains Mono", "JetBrains Mono NL"))


if __name__ == "__main__":
    unittest.main()
