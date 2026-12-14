"""OWON's stock V6.1.0 for the HDS2202SE_LSc (program C06, the 1 MB / 96 KB board) in the emulator: it starts from its
reset vector, reaches its main loop, draws its screen, answers *IDN? over the emulated USB, takes panel keys in all
three modes, and a package of the patch's layout (the whole slot) loads as the same program.

    python tools/emu/tests/c06_boot.py [--package owon_firmwares/Scope_HDS200_V6.1.0/Scope.upp]
                                       [--out analysis/firmware_compare/c06_emu] [--no-cache]

PC only. OWON's package is read; nothing of it is written anywhere but the pictures of its screen. The factory block and
the parameter page are the emulator's made-up ones (tools/emu/firmware.py made_up_flash: model HDS2202SE_LSc, version
V6.1.0, serial 00000000), not a unit's. What each check stands for: analysis/firmware_compare/c06_tools_port.md.
Exit code 0 when every check holds ("all as expected"), 1 otherwise.
"""
import argparse
import os
import struct
import sys
import tempfile
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)
from tools.emu import Machine, firmware as F  # noqa: E402
from tools.emu.machine import FirmwareFault  # noqa: E402

PACKAGE = os.path.join(ROOT, "owon_firmwares", "Scope_HDS200_V6.1.0", "Scope.upp")
OUT = os.path.join(ROOT, "analysis", "firmware_compare", "c06_emu")
IDN = "OWON,HDS320S,00000000,V6.1.0\n"
# (picture name, panel keys): each from the booted state with the language byte set to English
WALK = [("01_trigger", [17]), ("02_ch", [6]), ("03_hori", [7]), ("04_measure", [15]), ("05_save", [10]),
        ("06_system", [9]), ("07_auto", [16]), ("08_run_stop", [18]), ("09_mode_multimeter", [5]),
        ("10_mode_generator", [5, 5]), ("11_mode_back_to_scope", [5, 5, 5])]
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'ok    ' if ok else 'FAILED'} {name}" + (f": {detail}" if detail else ""))


def ui_pixels(pic, y0, y1):
    return sum(1 for i in pic.indices[y0 * 320:y1 * 320] if i)


def boot_checks(img, cache):
    m = Machine(img, cache=cache)
    b = m.board
    check("the package's program is C06 on the 1 MB / 96 KB board",
          img.target is F.C06 and img.base == 0x0800D000 and b is F.NEW_BOARD and img.package_version == "V6.1.0",
          f"{img.target.name}, base {img.base:#x}, {len(img.data)} bytes, package version {img.package_version}")
    check("start-up reached the main loop and ran it for the boot time",
          m.booted and m.pc == m.t.MAIN_LOOP and m.passes > 100,
          f"{m.ms} ms of firmware time, {m.passes} passes, pc {m.pc:#x}, {'from the cache' if m.from_cache else 'from reset'} "
          f"in {m.boot_seconds:.1f} s")
    check("the program pushed pictures to the FPGA, all whole ones", m.fpga.frames > 100 and m.fpga.partial == 0,
          f"{m.fpga.frames} pictures, {m.fpga.partial} partial")
    check("no FPGA register outside the model was touched", not m.fpga.unknown, str(sorted(m.fpga.unknown)))
    check("no note of the emulator (no wait on the tick, no missing input)", not m.notes, "; ".join(m.notes))
    pic = m.screenshot()
    pic.save(os.path.join(OUT, "00_boot_as_started.png"))
    check("the scope screen is drawn: status bar and channel bar", ui_pixels(pic, 0, 18) > 2000 and ui_pixels(pic, 222, 240) > 2000,
          f"{ui_pixels(pic, 0, 18)} UI pixels in rows 0..17, {ui_pixels(pic, 222, 240)} in rows 222..239")
    fac = m.rd(0x20001F68, 0x698)
    check("the program copied the made-up factory block (0x698 bytes at 0x080FD000) to RAM 0x20001F68, as V6 0x0801DF18 does",
          fac[:0x118] == m.rd(b.FACTORY, 0x118) and fac[0x3C:0x49] == b"HDS2202SE_LSc",
          f"model {fac[0x3C:0x50].split(b'\0')[0].decode()}, version {fac[0x14:0x28].split(b'\0')[0].decode()}")
    param = struct.unpack_from("<3I", m.rd(b.PARAM_PAGE, 12))
    check("the factory init wrote the parameter page (bank 1, 4 KB page erase and program)",
          param[0] != 0xFFFFFFFF and param[1:] == (0, 0), "words " + " ".join(f"{w:#010x}" for w in param))
    reply = m.scpi("*IDN?")
    check("*IDN? over the emulated USB", reply == IDN, repr(reply))
    for cmd, want in ((":CH1:SCALe?", "1e+00\n"), (":HORizontal:SCALe?", "1e-03\n"), (":TRIGger:STATus?", "AUTo\n")):
        got = m.scpi(cmd)
        check(f"{cmd} over the emulated USB", got == want, repr(got))
    return m


def walk(m):
    """Panel keys through the emulated key matrix, from the booted state, menus in English (settings +8 = 1, as
    tools/emu/tests/a08_shots.py does: the first start after an install is in Chinese on every program)."""
    m.wr(m.t.SETTINGS + 8, b"\x01")
    m.wait_ms(500)
    snap = m.snapshot()
    base = m.screenshot()
    base.save(os.path.join(OUT, "00_boot_english.png"))
    modes = {}
    for name, keys in WALK:
        m.restore(snap)
        try:
            m.paint_stack()
            for k in keys:
                m.key(k)
                m.wait_ms(1500)
            pic = m.screenshot()
            pic.save(os.path.join(OUT, name + ".png"))
            differ = sum(a != b for a, b in zip(pic.indices, base.indices))
            modes[name] = m.mode
            check(f"key walk {name}", differ > 0 or name.startswith("11"),
                  f"mode {m.mode}, {differ} pixels differ from the booted screen, stack {m.stack_used()} of 1024 bytes")
        except FirmwareFault as e:
            check(f"key walk {name}", False, e.report)
    check("Mode takes the program through multimeter, generator and back to the scope",
          (modes.get("09_mode_multimeter"), modes.get("10_mode_generator"), modes.get("11_mode_back_to_scope")) == (2, 1, 0),
          str(modes))


def flush_shortcut(img):
    """The flush shortcut (FLUSH_SHA256 of C06) against the emulated bus writes: the same state after 3 s."""
    a = Machine(img, boot=False, fast_flush=True)
    a.boot(3000, cache=False)
    b = Machine(img, boot=False, fast_flush=False)
    b.boot(3000, cache=False)
    check("flush shortcut on and off: the same RAM and the same picture after 3 s",
          a.fast_flush and not b.fast_flush and a.rd(F.RAM_LO, a.board.RAM_SIZE) == b.rd(F.RAM_LO, b.board.RAM_SIZE)
          and a.fpga.frame == b.fpga.frame, f"{a.fpga.frames} / {b.fpga.frames} pictures")


def slot_package(img):
    """A package of the patch's layout for this board: app-only (slot 4), the program padded with the build's fill
    (0xDE) to the whole slot 0x0800D000..0x080ED000, as tools/upp_tool.py packs it. It loads as C06 and boots."""
    data = img.data + b"\xde" * (F.NEW_BOARD.SLOT_LEN - len(img.data))
    plain = bytearray(open(PACKAGE, "rb").read())
    plain = bytearray(F.decode_upp(bytes(plain))[:0xC8])
    struct.pack_into("<IIII", plain, 0x60, 1, 0xC8, len(data), zlib.crc32(data))
    plain += data
    struct.pack_into("<I", plain, 0, zlib.crc32(bytes(plain[4:])))
    enc = bytes((x + F.UPP_KEY[i % 8]) & 0xFF for i, x in enumerate(plain))
    folder = tempfile.mkdtemp(prefix="c06_slot_")          # (OWON's program padded: never kept, never in the project)
    path = os.path.join(folder, "Scope.upp")
    with open(path, "wb") as f:
        f.write(enc)
    try:
        big = F.load_image(path)
        m = Machine(big, cache=False)
        reply = m.scpi("*IDN?")
        check("a whole-slot package (0xE0000 bytes, the patch's layout) loads as C06, boots and answers",
              big.target is F.C06 and len(big.data) == F.NEW_BOARD.SLOT_LEN and m.booted and reply == IDN,
              f"{len(big.data)} bytes, {m.ms} ms, {reply!r}")
    finally:
        os.remove(path)
        os.rmdir(folder)


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", default=PACKAGE)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    OUT = a.out
    os.makedirs(OUT, exist_ok=True)
    img = F.load_image(a.package)
    try:
        m = boot_checks(img, not a.no_cache)
        walk(m)
        flush_shortcut(img)
        slot_package(img)
    except FirmwareFault as e:
        check("no firmware fault", False, e.report)
    bad = results.count(False)
    print("all as expected" if not bad else f"{bad} checks FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
