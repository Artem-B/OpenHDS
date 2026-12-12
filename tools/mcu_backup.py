#!/usr/bin/env python3
"""Read-only backup of the scope's main chip (GD32F303) over SWD. docs/RECOVERY.md says how to wire the probe and
what to do with the backup.

    python tools/mcu_backup.py jlink [outdir]          SEGGER J-Link, through SEGGER's J-Link Commander
    python tools/mcu_backup.py stlink [outdir]         ST-Link, through OpenOCD
    python tools/mcu_backup.py cmsis-dap [outdir]      a CMSIS-DAP probe (a Raspberry Pi Pico with debugprobe, ...),
                                                       through OpenOCD
    ... --size 1024                                    read this many KB, whatever the chip says (256 .. 3072)

It never halts, resets, erases or writes the chip. It first asks the chip how much flash it has (the scopes come
with 512 KB or 1 MB, by hardware version), then reads all of it twice (OWON's bootloader, the program, the settings
and the factory calibration), checks that both reads are the same and not blank, and writes outdir/flash.bin,
outdir/device_info.bin, outdir/option_bytes.bin, outdir/summary.txt and outdir/probe.log (default outdir:
backups/mcu_<date>_<time>, which git ignores). Exit code 0 = BACKUP OK.

Until 2026-12-12 this tool read 512 KB whatever the chip had. On a scope with 1 MB that backup is NOT whole: the
factory calibration and part of the program are in the second half. A flash.bin of 524,288 bytes from such a scope
cannot restore it: take the backup again with this version. summary.txt says what the chip reports.

The J-Link connects as a generic "Cortex-M4" on purpose: a chip-specific profile may offer to "unlock" or
"unsecure" a chip it cannot read, which erases it. Never accept such an offer.

Where the programs are: J-Link Commander from the JLINK environment variable, else JLinkExe / JLink on the PATH,
else the newest C:\\Program Files\\SEGGER\\JLink*\\JLink.exe; OpenOCD from the OPENOCD environment variable, else
openocd on the PATH.

Tried on one HDS2202S (512 KB) with a J-Link, and by a user with an ST-Link, both with the version that read a fixed
512 KB. Asking the chip for its size first has been tried in the tool's test only (tools/test_mcu_backup.py), not on
a scope.
"""
import datetime
import glob
import os
import shutil
import struct
import subprocess
import sys
import zlib

WS = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FLASH_BASE = 0x08000000
INFO = (0x1FFFF7E0, 0x20)                         # flash KB (16 bits), RAM KB (16 bits), ..., the chip's unique ID
OPTION = (0x1FFFF800, 0x10)                       # the option bytes
SIZES_KB = (256, 512, 768, 1024, 2048, 3072)      # what a chip of this family can report
FALLBACK_KB = 512                                 # read when the chip's answer cannot be read
APP_BASES = (0x0800C800, 0x0800D000)              # the program, by hardware version; below it OWON's bootloader
OPENOCD_PROBES = {
    "stlink": ["source [find interface/stlink.cfg]", "transport select swd"],
    "cmsis-dap": ["source [find interface/cmsis-dap.cfg]", "transport select swd"],
}


def program(env, names, windows_glob=None):
    if os.environ.get(env):
        return os.environ[env]
    for n in names:
        if shutil.which(n):
            return shutil.which(n)
    found = sorted(glob.glob(windows_glob)) if windows_glob else []
    if found:
        return found[-1]
    sys.exit(f"{names[0]} not found: set the {env} environment variable to the program")


def run_openocd(probe, reads):
    """reads: (file, address, bytes) in order. One connection, nothing but reads."""
    tcl = lambda p: "{" + p.replace("\\", "/") + "}"
    cmds = OPENOCD_PROBES[probe] + [
        "adapter speed 1000",
        "set CPUTAPID 0",                         # the GD32F303 is a Cortex-M4: skip the STM32F1 (M3) ID check
        "source [find target/stm32f1x.cfg]",
        "reset_config none",                      # never a reset: the scope would switch off
        "init",
    ] + [f"dump_image {tcl(f)} {a:#x} {n:#x}" for f, a, n in reads] + ["shutdown"]
    args = [program("OPENOCD", ["openocd"])]
    for c in cmds:
        args += ["-c", c]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    return p.stdout + p.stderr


def run_segger(out, reads):
    script = os.path.join(out, "backup.jlink")
    with open(script, "w") as f:
        f.write("\n".join(["connect"] + [f"savebin {p}, {a:08X}, {n:X}" for p, a, n in reads] + ["exit"]) + "\n")
    exe = program("JLINK", ["JLinkExe", "JLink"], r"C:\Program Files\SEGGER\JLink*\JLink.exe")
    args = [exe, "-NoGui", "1", "-ExitOnError", "1", "-device", "CORTEX-M4", "-if", "SWD",
            "-speed", "1000", "-CommandFile", script]
    p = subprocess.run(args, capture_output=True, text=True, timeout=900)
    return p.stdout + p.stderr


def run(probe, out, reads):
    return run_segger(out, reads) if probe == "jlink" else run_openocd(probe, reads)


def reported_kb(path):
    """The flash size the chip reports, in KB; None if the file is not there or the number is not one a chip of
    this family has."""
    try:
        data = open(path, "rb").read()
    except OSError:
        return None
    if len(data) < 2:
        return None
    kb = struct.unpack_from("<H", data)[0]
    return kb if kb in SIZES_KB else None


def vectors_ok(blob, off, lo, hi):
    if off + 8 > len(blob):
        return False
    sp, reset = struct.unpack_from("<II", blob, off)
    return bool(0x20000000 < sp <= 0x20020000 and lo <= reset < hi and reset & 1)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    forced = None
    if "--size" in argv:
        i = argv.index("--size")
        try:
            forced = int(argv[i + 1])
        except (IndexError, ValueError):
            sys.exit("--size needs a number of KB, for example --size 1024")
        if not 256 <= forced <= 3072:
            sys.exit("--size: 256 to 3072 (KB)")
        del argv[i:i + 2]
    if not argv or argv[0] not in ("jlink", *OPENOCD_PROBES):
        sys.exit(__doc__)
    probe = argv[0]
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out = os.path.abspath(argv[1] if len(argv) > 1 else os.path.join(WS, "backups", f"mcu_{stamp}"))
    os.makedirs(out, exist_ok=True)
    f1, f2 = os.path.join(out, "flash.bin"), os.path.join(out, "flash_read2.bin")
    di, ob = os.path.join(out, "device_info.bin"), os.path.join(out, "option_bytes.bin")

    print(f"asking the chip for its flash size with {probe} (read-only) ...")
    log = run(probe, out, [(di, *INFO), (ob, *OPTION)])
    chip_kb = reported_kb(di)
    kb = forced or chip_kb or FALLBACK_KB
    size = kb * 1024
    print(f"reading {kb} KB of flash twice (read-only) ...")
    log += "\n" + run(probe, out, [(f1, FLASH_BASE, size), (f2, FLASH_BASE, size)])
    with open(os.path.join(out, "probe.log"), "w") as f:
        f.write(log)

    report = [f"the chip reports {chip_kb} KB of flash" if chip_kb else
              "the chip's flash size could not be read (device_info.bin)"]
    if forced:
        report.append(f"read {forced} KB as asked with --size")
    whole = bool(forced or chip_kb)
    read = os.path.exists(f1) and os.path.getsize(f1) == size
    ok = read
    if read:
        a = open(f1, "rb").read()
        b = open(f2, "rb").read() if os.path.exists(f2) else b""
        blank = a.count(0) == len(a) or a.count(0xFF) == len(a)
        boot = vectors_ok(a, 0, FLASH_BASE, APP_BASES[0])
        app = next((base for base in APP_BASES if vectors_ok(a, base - FLASH_BASE, base, FLASH_BASE + size)), None)
        report += [f"flash read: {len(a)} bytes, crc32 {zlib.crc32(a):#010x}",
                   f"second read the same: {a == b}",
                   f"blank: {blank}",
                   f"bootloader looks like one: {boot}",
                   f"program found at: {f'{app:#x}' if app else 'nowhere it is known to be'}"]
        ok = a == b and not blank and boot and whole
        if blank:
            report.append("A blank read: stop here. Do not let any tool unlock, unsecure or erase the chip.")
        if not whole:
            report.append(f"NOT KNOWN TO BE WHOLE: {FALLBACK_KB} KB were read because the chip did not say how much it "
                          "has. A scope with 1 MB keeps its calibration in the second half. Run it again; if the size "
                          "still cannot be read, try --size 1024 (a read past the end of a smaller chip fails "
                          "and changes nothing).")
        if a == b and os.path.exists(f2):
            os.remove(f2)                         # (the same bytes as flash.bin)
    else:
        report.append("the flash was not read: see probe.log")
        report += [l for l in log.splitlines() if any(w in l.lower() for w in ("error", "fail", "could not", "cannot"))][:15]

    summary = "\n".join(report)
    with open(os.path.join(out, "summary.txt"), "w") as f:
        f.write(summary + "\n")
    print(summary)
    print(f"\n{'BACKUP OK' if ok else 'BACKUP NOT COMPLETE'} -> {out}")
    if read:
        print("Keep it private: it is OWON's firmware, your scope's own calibration, its serial number and the "
              "chip's unique ID.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
