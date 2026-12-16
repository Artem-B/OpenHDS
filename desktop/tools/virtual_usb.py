#!/usr/bin/env python3
"""The simulated scope on a virtual USB bus: to Linux, and to the app, a real device that was plugged in. Linux only.

    sudo modprobe vhci_hcd
    sudo -E env PYTHONPATH=desktop <venv>/bin/python desktop/tools/virtual_usb.py [--build N] [--next-build N] [--delay-return S]

It tries the parts of the app that the simulator behind `--sim` never reaches: libusb, the device's access rights (the
udev rule), and a whole firmware update - the scope leaves the bus, comes back as a small FAT drive, Linux mounts it, the
app copies the package and lets go, and the scope restarts. No scope and no OWON file is needed; the update's package may
be any Scope.upp, it is only looked at.

How: the kernel's USB/IP client (vhci_hcd) takes a socket and treats what is at its other end as a device. Here that is a
socket pair, and this program answers the kernel's requests at its other end: as the scope (5345:1234, one interface of
class 5 with a bulk pair, as on the real one) it hands the packets to scopelink's SimScope; as the drive (28E9:0285) it
is a mass-storage device of 8 MB over a FAT image made with mkfs.vfat (needs dosfstools and mtools).

Ctrl+C takes the device off the bus. Lines on stdout say what happens.
"""
import argparse
import errno
import os
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

VHCI = "/sys/devices/platform/vhci_hcd.0"
FULL_SPEED = 2
CMD_SUBMIT, CMD_UNLINK, RET_SUBMIT, RET_UNLINK = 1, 2, 3, 4
SECTOR = 512
DRIVE_BYTES = 8 << 20


def say(text):
    print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)


def string_descriptor(text):
    data = text.encode("utf-16-le")
    return bytes([len(data) + 2, 3]) + data


class Device:
    """What a USB device answers on its control pipe; the two below add their bulk pipes."""
    vid = pid = 0
    interface = (0, 0, 0)                       # class, subclass, protocol
    out_ep, in_ep = 0x01, 0x81
    self_powered = False
    text = "oscilloscope"                       # all three strings of the real one

    def device_descriptor(self):
        return struct.pack("<BBHBBBBHHHBBBB", 18, 1, 0x0200, 0, 0, 0, 64, self.vid, self.pid, 0x0100, 1, 2, 3, 1)

    def config_descriptor(self):
        body = struct.pack("<BBBBBBBBB", 9, 4, 0, 0, 2, *self.interface, 0)
        for ep in (self.in_ep, self.out_ep):
            body += struct.pack("<BBBBHB", 7, 5, ep, 2, 64, 0)
        return struct.pack("<BBHBBBBB", 9, 2, 9 + len(body), 1, 1, 0, 0xC0 if self.self_powered else 0x80, 50) + body

    def control(self, setup, data):
        """The reply to a control request: bytes (b"" for one without data), or None = stall."""
        kind, request, value, index, length = struct.unpack("<BBHHH", setup)
        if kind == 0x80 and request == 6:
            what, which = value >> 8, value & 255
            if what == 1:
                return self.device_descriptor()[:length]
            if what == 2:
                return self.config_descriptor()[:length]
            if what == 3:
                return (struct.pack("<BBH", 4, 3, 0x0409) if which == 0 else string_descriptor(self.text))[:length]
            return None
        if kind & 0x80 and kind & 0x60 == 0 and request == 0:
            return b"\1\0"[:length]             # GET_STATUS
        if kind == 0x80 and request == 8:
            return b"\1"                        # GET_CONFIGURATION
        if kind == 0x81 and request == 10:
            return b"\0"                        # GET_INTERFACE
        if kind & 0x60 == 0 and request in (1, 3, 5, 9, 11):
            return b""                          # CLEAR / SET_FEATURE, SET_ADDRESS, SET_CONFIGURATION, SET_INTERFACE
        return self.class_control(kind, request, value, index, length)

    def class_control(self, kind, request, value, index, length):
        return None

    def bulk_out(self, data):
        raise NotImplementedError

    def bulk_in(self, length):
        """Bytes for one read, or None: nothing yet."""
        raise NotImplementedError


class ScopeDevice(Device):
    vid, pid, interface = 0x5345, 0x1234, (5, 0, 0)

    def __init__(self, sim):
        self.sim = sim

    def bulk_out(self, data):
        self.sim.feed(data)

    def bulk_in(self, length):
        return self.sim.read_chunk(length) or None


class DriveDevice(Device):
    """A disk over USB mass storage, bulk-only transport: the SCSI commands Linux sends to a small removable disk."""
    vid, pid, interface = 0x28E9, 0x0285, (8, 6, 0x50)
    out_ep, self_powered = 0x02, True

    def __init__(self, path):
        self.file = open(path, "r+b")
        self.sectors = os.path.getsize(path) // SECTOR
        self.queue = []                         # replies that wait for reads on the IN pipe
        self.write = None                       # [where, bytes still to come, tag] while data of a WRITE comes in
        self.sense = (0, 0)
        self.written = 0

    def class_control(self, kind, request, value, index, length):
        return b"\0" if (kind, request) == (0xA1, 0xFE) else b"" if (kind, request) == (0x21, 0xFF) else None

    def status(self, tag, left=0, failed=0):
        self.queue.append(struct.pack("<IIIB", 0x53425355, tag, left, failed))

    def bulk_out(self, data):
        if self.write is not None:
            where, left, tag = self.write
            self.file.seek(where)
            self.file.write(data[:left])
            self.written += len(data[:left])
            self.write = [where + len(data), left - len(data), tag] if left > len(data) else None
            if self.write is None:
                self.file.flush()
                self.status(tag)
            return
        if len(data) != 31 or data[:4] != b"USBC":
            return
        tag, want, flags, lun, size = struct.unpack("<IIBBB", data[4:15])
        cdb = data[15:15 + size]
        op = cdb[0]
        if op in (0x2A, 0x28):                  # WRITE(10), READ(10)
            at, count = struct.unpack(">xxIxH", cdb[:9])
            if at + count > self.sectors:
                return self.refuse(tag, want)
            if op == 0x2A:
                self.write = [at * SECTOR, count * SECTOR, tag]
                return None
            self.file.seek(at * SECTOR)
            self.queue.append(self.file.read(count * SECTOR))
            return self.status(tag)
        reply = {
            0x00: b"", 0x1B: b"", 0x1E: b"", 0x2F: b"", 0x35: b"",      # ready?, start / stop, lock, verify, flush
            0x03: bytes([0x70, 0, self.sense[0], 0, 0, 0, 0, 10, 0, 0, 0, 0, self.sense[1], 0, 0, 0, 0, 0]),
            0x12: bytes([0, 0x80, 2, 2, 31, 0, 0, 0]) + b"GD32    " + b"Internal flash  " + b"1.0 ",
            0x1A: bytes([3, 0, 0, 0]),
            0x23: bytes([0, 0, 0, 8]) + struct.pack(">II", self.sectors, 2 << 24 | SECTOR),
            0x25: struct.pack(">II", self.sectors - 1, SECTOR),
            0x5A: bytes([0, 6, 0, 0, 0, 0, 0, 0]),
        }.get(op)
        if reply is None or (op == 0x12 and cdb[1] & 1):                # (no vital product data pages)
            return self.refuse(tag, want)
        self.sense = (0, 0)
        reply = reply[:want]
        if want:
            self.queue.append(reply)
        return self.status(tag, want - len(reply))

    def refuse(self, tag, want):
        self.sense = (5, 0x20)                  # illegal request, no such command
        if want:
            self.queue.append(b"")              # a short packet in place of the data
        self.status(tag, want, 1)

    def bulk_in(self, length):
        if not self.queue:
            return None
        data = self.queue.pop(0)
        if len(data) > length:
            self.queue.insert(0, data[length:])
        return data[:length]


class Plugged(threading.Thread):
    """A Device on a free port of the virtual bus, until pull()."""

    def __init__(self, device):
        super().__init__(daemon=True)
        self.device, self.lock = device, threading.Lock()
        self.waiting = []                       # reads on the IN pipe without data yet: [sequence number, length]
        with open(f"{VHCI}/status") as f:
            free = [line.split() for line in f.read().splitlines()[1:]]
        self.port = next(int(p[1]) for p in free if p[0] == "hs" and p[2] == "004")
        self.sock, kernel = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        with open(f"{VHCI}/attach", "w") as f:
            f.write(f"{self.port} {kernel.fileno()} {0x10000 + self.port} {FULL_SPEED}")
        kernel.close()
        self.start()

    def pull(self):
        try:
            with open(f"{VHCI}/detach", "w") as f:
                f.write(str(self.port))
        except OSError:
            pass
        self.join(3)
        self.sock.close()

    def _read(self, size):
        data = b""
        while len(data) < size:
            part = self.sock.recv(size - len(data))
            if not part:
                raise EOFError
            data += part
        return data

    def _answer(self, sequence, data=b"", length=None, status=0):
        self.sock.sendall(struct.pack(">IIIII iIIII 8x", RET_SUBMIT, sequence, 0, 0, 0, status,
                                      len(data) if length is None else length, 0, 0, 0) + data)

    def _serve_reads(self):
        while self.waiting:
            data = self.device.bulk_in(self.waiting[0][1])
            if data is None:
                return
            self._answer(self.waiting.pop(0)[0], data)

    def run(self):
        try:
            while True:
                if not select.select([self.sock], [], [], 0.001 if self.waiting else 0.05)[0]:
                    self._serve_reads()
                    continue
                head = self._read(48)
                command, sequence, _, direction, ep = struct.unpack(">IIIII", head[:20])
                if command == CMD_UNLINK:
                    victim = struct.unpack(">I", head[20:24])[0]
                    there = [w for w in self.waiting if w[0] == victim]
                    self.waiting = [w for w in self.waiting if w[0] != victim]
                    self.sock.sendall(struct.pack(">IIIII i 24x", RET_UNLINK, sequence, 0, 0, 0, -errno.ECONNRESET if there else 0))
                    continue
                length = struct.unpack(">I", head[24:28])[0]
                data = b"" if direction else self._read(length)
                if ep == 0:
                    reply = self.device.control(head[40:48], data)
                    if reply is None:
                        self._answer(sequence, status=-errno.EPIPE)
                    else:
                        self._answer(sequence, reply, None if direction else length)
                elif direction:
                    self.waiting.append([sequence, length])
                else:
                    self.device.bulk_out(data)
                    self._answer(sequence, length=length)
                self._serve_reads()
        except (EOFError, OSError):
            pass


def make_image(path):
    """An empty FAT drive with the `system` directory, as the scope's."""
    with open(path, "wb") as f:
        f.truncate(DRIVE_BYTES)
    subprocess.run(["mkfs.vfat", "-n", "SCOPE", path], check=True, capture_output=True)
    subprocess.run(["mmd", "-i", path, "::system"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build", type=int, help="the build the scope runs (default: the simulator's current one)")
    parser.add_argument("--reboot-seconds", type=float, default=6.0, help="how long a restart takes (default 6)")
    parser.add_argument("--seconds", type=float, help="stop after this long")
    args = parser.parse_args()
    if not os.path.isdir(VHCI):
        sys.exit("no virtual USB bus: sudo modprobe vhci_hcd")
    if os.geteuid():
        sys.exit("needs root (it plugs a device in)")
    from scopeapp import simbench, simdrive
    sim = simbench.BenchSim(realistic=True, build=args.build or simbench.CURRENT_BUILD)
    sim.reboot_seconds = args.reboot_seconds
    folder = tempfile.mkdtemp(prefix="virtual_usb_")
    image = os.path.join(folder, "drive.img")
    make_image(image)
    drives = simdrive.SimDrives(sim, folder=os.path.join(folder, "found"))
    bootloader = sim.on_restart

    def restart(scope, updating):
        """What the bootloader finds on the drive: the file as it is in the image, not as anybody says it is."""
        target = os.path.join(drives.folder, "Scope.upp")
        got = subprocess.run(["mcopy", "-o", "-i", image, "::Scope.upp", target], capture_output=True)
        size = os.path.getsize(target) if got.returncode == 0 else 0
        before = scope.build
        bootloader(scope, updating)
        say(f"restart: Scope.upp on the drive: {size or 'none'} bytes; build {before} -> {scope.build}, "
            f"{'installed' if drives.installed else 'nothing installed'}, {drives.rejected} refused")
        subprocess.run(["mdel", "-i", image, "::Scope.upp"], capture_output=True)
    sim.on_restart = restart
    plugged, state, end = None, None, time.time() + args.seconds if args.seconds else None
    try:
        while end is None or time.time() < end:
            now = "scope" if not sim.gone else "drive" if sim.drive_mode else "away"
            if now != state:
                if plugged:
                    plugged.pull()
                    plugged = None
                if now == "scope":
                    plugged = Plugged(ScopeDevice(sim))
                elif now == "drive":
                    plugged = Plugged(DriveDevice(image))
                say(f"on the bus: {now}" + (f" (port {plugged.port})" if plugged else ""))
                state = now
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        if plugged:
            plugged.pull()
        shutil.rmtree(folder, ignore_errors=True)
        say("pulled")


if __name__ == "__main__":
    main()
