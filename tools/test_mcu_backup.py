#!/usr/bin/env python3
"""Self-test of tools/mcu_backup.py without a probe or a scope: python tools/test_mcu_backup.py

subprocess.run is replaced by a made-up probe program that understands the commands the tool gives OpenOCD
(`dump_image {file} address size`) and J-Link Commander (`savebin file, address, size` in a command file), and
serves a made-up chip: 512 KB or 1 MB of flash, the size word at 0x1FFFF7E0, a read past the end of the flash fails.
Checks: the whole flash is read whatever its size (the 1 MB chip's second half too), a size the chip does not give
ends as NOT COMPLETE, --size, a blank chip, two reads that differ, and that nothing but reads is ever asked for.
"""
import os
import re
import struct
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mcu_backup as mb  # noqa: E402

failures = 0


def check(cond, what):
    global failures
    if not cond:
        failures += 1
        print("FAIL", what)


class Chip:
    def __init__(self, kb, app_base=0x0800C800, info_kb=None, blank=False, flaky=False):
        self.kb, self.blank, self.flaky, self.reads, self.asked = kb, blank, flaky, 0, []
        flash = bytearray(os.urandom(kb * 1024))
        struct.pack_into("<II", flash, 0, 0x2000FA68, 0x08000145)
        struct.pack_into("<II", flash, app_base - 0x08000000, 0x20017FF8 if kb > 512 else 0x2000FDE8, app_base + 0x205)
        self.flash = bytes(b"\xff" * len(flash)) if blank else bytes(flash)
        self.info = struct.pack("<HH", kb if info_kb is None else info_kb, 64) + bytes(28)

    def read(self, addr, n):
        self.asked.append((addr, n))
        if addr == 0x1FFFF7E0:
            return self.info[:n]
        if addr == 0x1FFFF800:
            return bytes([0xA5, 0x5A]) + bytes(n - 2)
        off = addr - 0x08000000
        if off < 0 or off + n > len(self.flash):
            return None                           # past the end: the probe reports an error, writes nothing
        self.reads += 1
        data = self.flash[off:off + n]
        if self.flaky and self.reads == 2:
            data = data[:100] + bytes([data[100] ^ 1]) + data[101:]
        return data


def fake_run(chip, seen):
    def run(args, **kw):
        text = " ".join(args)
        seen.append(text)
        reads = [(m.group(1), int(m.group(2), 16), int(m.group(3), 16))
                 for m in re.finditer(r"dump_image \{([^}]*)\} (0x[0-9a-f]+) (0x[0-9a-f]+)", text)]
        if "-CommandFile" in args:
            script = open(args[args.index("-CommandFile") + 1]).read()
            seen.append(script)
            reads = [(m.group(1), int(m.group(2), 16), int(m.group(3), 16))
                     for m in re.finditer(r"savebin (.*), ([0-9A-F]+), ([0-9A-F]+)", script)]
        out = []
        for path, addr, n in reads:
            data = chip.read(addr, n)
            if data is None:
                out.append("Error: failed to read memory")
                continue
            with open(path, "wb") as f:
                f.write(data)
            out.append(f"dumped {n} bytes")
        return types.SimpleNamespace(stdout="\n".join(out), stderr="", returncode=0)
    return run


def backup(chip, probe="stlink", extra=()):
    seen = []
    mb.subprocess.run = fake_run(chip, seen)
    os.environ["OPENOCD"] = os.environ["JLINK"] = "fake-probe"
    out = tempfile.mkdtemp(prefix="mcu_backup_test_")
    sys.stdout = open(os.devnull, "w")
    try:
        code = mb.main([probe, out, *extra])
    finally:
        sys.stdout.close()
        sys.stdout = sys.__stdout__
    path = os.path.join(out, "flash.bin")
    flash = open(path, "rb").read() if os.path.exists(path) else b""
    return code, flash, open(os.path.join(out, "summary.txt")).read(), " ".join(seen)


for probe in ("stlink", "cmsis-dap", "jlink"):
    # the scope the tool was written on: 512 KB
    chip = Chip(512)
    code, flash, summary, seen = backup(chip, probe)
    check(code == 0 and flash == chip.flash, f"{probe}: 512 KB chip: exit {code}, {len(flash)} bytes")
    check("the chip reports 512 KB" in summary and "program found at: 0x800c800" in summary, f"{probe}: 512 KB summary: {summary}")
    # 1 MB, the program at 0x0800D000: the second half is in the backup
    chip = Chip(1024, app_base=0x0800D000)
    code, flash, summary, seen = backup(chip, probe)
    check(code == 0 and len(flash) == 1024 * 1024 and flash == chip.flash, f"{probe}: 1 MB chip: exit {code}, {len(flash)} bytes")
    check("the chip reports 1024 KB" in summary and "program found at: 0x800d000" in summary, f"{probe}: 1 MB summary: {summary}")
    check(chip.asked[0][0] == 0x1FFFF7E0, f"{probe}: the size is asked first: {chip.asked[:1]}")
    # nothing but reads: every command is one of the few the tool may give
    low = re.sub(r"\{[^}]*\}|savebin [^,]*,", "FILE", seen.lower())
    check(not any(w in low for w in ("erase", "write", "loadbin", "loadfile", "unlock", "unsecure", "halt", "mww", "mwb",
                                     "mwh", "w1 ", "w4 ", "reset run", "reset init")), f"{probe}: not only reads: {low[:300]}")
    check(probe == "jlink" or "reset_config none" in low, f"{probe}: reset_config none is missing")

# the chip does not say (an unreadable or unknown size word): 512 KB are read, and it is not called whole
chip = Chip(1024, app_base=0x0800D000, info_kb=0xFFFF)
code, flash, summary, seen = backup(chip)
check(code == 1 and len(flash) == 512 * 1024 and "NOT KNOWN TO BE WHOLE" in summary, f"no size: exit {code}, {summary}")
# ... --size 1024 reads it all
code, flash, summary, seen = backup(chip, extra=("--size", "1024"))
check(code == 0 and flash == chip.flash and "read 1024 KB as asked" in summary, f"--size 1024: exit {code}, {summary}")
# --size past the end of a 512 KB chip: the read fails, nothing is called a backup
chip = Chip(512, info_kb=0xFFFF)
code, flash, summary, seen = backup(chip, extra=("--size", "1024"))
check(code == 1 and flash == b"" and "the flash was not read" in summary, f"--size past the end: exit {code}, {summary}")
# a blank read, and two reads that differ
code, flash, summary, seen = backup(Chip(512, blank=True))
check(code == 1 and "blank: True" in summary and "Do not let any tool unlock" in summary, f"blank: exit {code}, {summary}")
code, flash, summary, seen = backup(Chip(512, flaky=True))
check(code == 1 and "second read the same: False" in summary, f"two reads differ: exit {code}, {summary}")
# bad arguments
for bad in (["stlink", "x", "--size"], ["stlink", "--size", "12"], ["usb"]):
    try:
        sys.stderr = open(os.devnull, "w")
        mb.main(list(bad))
        check(False, f"accepted {bad}")
    except SystemExit as e:
        check(e.code not in (0, None), f"{bad}: exit {e.code}")
    finally:
        sys.stderr = sys.__stderr__

print("all passed" if not failures else f"{failures} FAILURES")
sys.exit(1 if failures else 0)
