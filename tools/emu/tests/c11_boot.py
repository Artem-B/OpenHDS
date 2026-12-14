"""OWON's stock V11.0.0 for the HDS242S_1 (program C11, the 1 MB / 96 KB board) in the emulator: it starts from its reset
vector, reaches its main loop, draws its screen, answers *IDN? over the emulated USB, takes panel keys in all three modes,
runs OWON's own FFT and Wave Calc, and a package of the patch's layout (the whole slot) loads as the same program.

    python tools/emu/tests/c11_boot.py [--package fw/build_c11/stock/Scope.upp]
                                       [--out analysis/firmware_compare/c11_emu] [--no-cache]

PC only. The package is the stock program cut from one owner's dump (tools/build_patch.py --target c11 writes it as
fw/build_c11/stock/Scope.upp); nothing of it is written anywhere but the pictures of its screen. The factory block and the
parameter page are the emulator's made-up ones (tools/emu/firmware.py made_up_flash: model HDS242S_1 / HDS242S, version
V11.0.0, serial 00000000, calibration 0), not the unit's. What each check stands for: analysis/firmware_compare/c11_port.md.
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

PACKAGE = os.path.join(ROOT, "fw", "build_c11", "stock", "Scope.upp")
OUT = os.path.join(ROOT, "analysis", "firmware_compare", "c11_emu")
IDN = "OWON,HDS242S,00000000,V11.0.0\n"
FACTORY_COPY = 0x20001FC0                 # settings + 0x208 (tools/targets/c11.py: the factory copy, 0x678 bytes)
FFT_ON, WCALC_ON = 0x1E8, 0x15A           # settings offsets (tools/targets/c11.py STOCK_FFT_ON / STOCK_WCALC_ON)
MENU_VARIANT2 = 0x2000C90E                # 0x2000C908 + 3 x menu 2: the Measure menu's variant (1 cursor, 2 FFT, 3 Wave Calc)
# (picture name, panel keys): each from the booted state with the language byte set to English
WALK = [("01_trigger", [17]), ("02_ch", [6]), ("03_hori", [7]), ("04_measure", [15]), ("05_save", [10]),
        ("06_system", [9]), ("07_auto", [16]), ("08_run_stop", [18]), ("09_mode_multimeter", [5]),
        ("10_mode_generator", [5, 5]), ("11_mode_back_to_scope", [5, 5, 5]),
        ("12_stock_fft_on", [15, 3, 1]), ("13_stock_wave_calc_on", [15, 4, 3, 3])]
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'ok    ' if ok else 'FAILED'} {name}" + (f": {detail}" if detail else ""), flush=True)


def ui_pixels(pic, y0, y1):
    return sum(1 for i in pic.indices[y0 * 320:y1 * 320] if i)


def boot_checks(img, cache):
    m = Machine(img, cache=cache)
    b = m.board
    check("the package's program is C11 on the 1 MB / 96 KB board",
          img.target is F.C11 and img.base == 0x0800D000 and b is F.NEW_BOARD and img.package_version == "V11.0.0"
          and len(img.data) == F.C11.APP_LEN,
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
    fac = m.rd(FACTORY_COPY, F.C11.FACTORY_LEN)
    check("the program copied the made-up factory block (0x678 bytes at 0x080FD000) to its copy at settings + 0x208",
          fac[:0x118] == m.rd(b.FACTORY, 0x118) and fac[0x3C:0x46] == b"HDS242S_1\0" and fac[0x85] == fac[0x86] == 1,
          f"model {fac[0x3C:0x50].split(b'\0')[0].decode()}, version {fac[0x14:0x28].split(b'\0')[0].decode()}, "
          f"FFT / Wave Calc key bytes +0x85 / +0x86 = {fac[0x85]} / {fac[0x86]}")
    param = struct.unpack_from("<3I", m.rd(b.PARAM_PAGE, 12))
    check("the factory init wrote the parameter page (bank 1, 4 KB page erase and program)",
          param[0] != 0xFFFFFFFF and param[1:] == (0, 0), "words " + " ".join(f"{w:#010x}" for w in param))
    reply = m.scpi("*IDN?")
    check("*IDN? over the emulated USB", reply == IDN, repr(reply))
    for cmd, want in ((":CH1:SCALe?", "1e+00\n"), (":HORizontal:SCALe?", "1e-03\n"), (":TRIGger:STATus?", "AUTo\n")):
        got = m.scpi(cmd)
        check(f"{cmd} over the emulated USB", got == want, repr(got))
    return m


class Counter:
    """Stands in for Fpga.sample (the flat line both FIFO registers 0x4B / 0x4C return): counts the reads."""

    def __init__(self, value=0):
        self.value, self.n = value, 0

    def __and__(self, mask):
        self.n += 1
        return self.value & mask


def fifo_reads(m, ms):
    """FIFO register reads (0x4B / 0x4C) while the main loop runs for ms of firmware time."""
    old, m.fpga.sample = m.fpga.sample, Counter()
    try:
        m.wait_ms(ms)
        return m.fpga.sample.n
    finally:
        m.fpga.sample = old


def walk(m):
    """Panel keys through the emulated key matrix, from the booted state, menus in English (settings +8 = 1, as
    tools/emu/tests/a08_shots.py does: the first start after an install is in Chinese on every program)."""
    m.wr(m.t.SETTINGS + 8, b"\x01")
    m.wait_ms(500)
    snap = m.snapshot()
    base = m.screenshot()
    base.save(os.path.join(OUT, "00_boot_english.png"))
    idle_reads = fifo_reads(m, 1000)
    m.restore(snap)
    modes, deepest = {}, 0
    for name, keys in WALK:
        m.restore(snap)
        try:
            m.paint_stack()
            for k in keys:
                m.key(k)
                m.wait_ms(1500 if k in (1, 3, 5, 16) else 400)
            pic = m.screenshot()
            pic.save(os.path.join(OUT, name + ".png"))
            differ = sum(a != b for a, b in zip(pic.indices, base.indices))
            modes[name] = m.mode
            used = m.stack_used()
            deepest = max(deepest, used)
            check(f"key walk {name}", differ > 0 or name.startswith("11"),
                  f"mode {m.mode}, {differ} pixels differ from the booted screen, stack {used} of 1024 bytes")
            if name.startswith("12"):
                st = m.t.SETTINGS
                reads = fifo_reads(m, 1000)
                check("stock FFT: Measure, F3, F1 switch OWON's FFT on (settings +0x1E8 = 1, reg 0x75 = 1: only R1 shown), "
                      "and its task reads the sample FIFOs on every pass",
                      m.rd8(st + FFT_ON) == 1 and m.fpga.w[0x75] == 1 and m.rd8(MENU_VARIANT2) == 2 and reads > 10 * idle_reads + 8000,
                      f"+0x1E8 {m.rd8(st + FFT_ON)}, reg 0x75 {m.fpga.w[0x75]}, menu 2 variant {m.rd8(MENU_VARIANT2)}, "
                      f"FIFO reads in 1 s: {reads} (idle scope: {idle_reads})")
            if name.startswith("13"):
                st = m.t.SETTINGS
                reads = fifo_reads(m, 1000)
                check("stock Wave Calc: Measure, F4, F3, F3 switch it on (settings +0x15A = the calc type, not 0; reg 0x75 = 1), "
                      "and it reads the FIFOs", m.rd8(st + WCALC_ON) != 0 and m.fpga.w[0x75] == 1 and reads > idle_reads,
                      f"+0x15A {m.rd8(st + WCALC_ON)}, reg 0x75 {m.fpga.w[0x75]}, menu 2 variant {m.rd8(MENU_VARIANT2)}, "
                      f"FIFO reads in 1 s: {reads} (idle scope: {idle_reads})")
        except FirmwareFault as e:
            check(f"key walk {name}", False, e.report)
    check("Mode takes the program through multimeter, generator and back to the scope",
          (modes.get("09_mode_multimeter"), modes.get("10_mode_generator"), modes.get("11_mode_back_to_scope")) == (2, 1, 0),
          str(modes))
    print(f"       the deepest stack of the stock program in this walk: {deepest} of 1024 bytes")
    return deepest


def flush_shortcut(img):
    """The flush shortcut (FLUSH_SHA256 of C11) against the emulated bus writes: the same state after 3 s."""
    a = Machine(img, boot=False, fast_flush=True)
    a.boot(3000, cache=False)
    b = Machine(img, boot=False, fast_flush=False)
    b.boot(3000, cache=False)
    check("flush shortcut on and off: the same RAM and the same picture after 3 s",
          a.fast_flush and not b.fast_flush and a.rd(F.RAM_LO, a.board.RAM_SIZE) == b.rd(F.RAM_LO, b.board.RAM_SIZE)
          and a.fpga.frame == b.fpga.frame, f"{a.fpga.frames} / {b.fpga.frames} pictures")


def slot_package(img, package):
    """A package of the patch's layout for this board: app-only (slot 4), the program padded with the build's fill
    (0xDE) to the whole slot 0x0800D000..0x080ED000, as tools/upp_tool.py packs it. It loads as C11 and boots."""
    data = img.data + b"\xde" * (F.NEW_BOARD.SLOT_LEN - len(img.data))
    plain = bytearray(F.decode_upp(open(package, "rb").read())[:0xC8])
    struct.pack_into("<IIII", plain, 0x60, 1, 0xC8, len(data), zlib.crc32(data))
    plain += data
    struct.pack_into("<I", plain, 0, zlib.crc32(bytes(plain[4:])))
    enc = bytes((x + F.UPP_KEY[i % 8]) & 0xFF for i, x in enumerate(plain))
    folder = tempfile.mkdtemp(prefix="c11_slot_")          # (OWON's program padded: never kept, never in the project)
    path = os.path.join(folder, "Scope.upp")
    with open(path, "wb") as f:
        f.write(enc)
    try:
        big = F.load_image(path)
        m = Machine(big, cache=False)
        reply = m.scpi("*IDN?")
        check("a whole-slot package (0xE0000 bytes, the patch's layout) loads as C11, boots and answers",
              big.target is F.C11 and len(big.data) == F.NEW_BOARD.SLOT_LEN and m.booted and reply == IDN,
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
        slot_package(img, a.package)
    except FirmwareFault as e:
        check("no firmware fault", False, e.report)
    bad = results.count(False)
    print("all as expected" if not bad else f"{bad} checks FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
