#!/usr/bin/env python3
"""The patch built for OWON's V6.1.0 program of the HDS2202SE_LSc ("C06", the HDS320S of the 1 MB board;
tools/build_patch.py --target c06) in the emulator, against stock C06 (OWON's own package) and against the patch on its own
program ("A05") built from the same sources with the same build id. PC only; not a unittest; nothing is sent to a scope.
Adapted from c11_patched.py (2026-12-14); the C06-only sections are meter (the multimeter is OWON's alone on this
target: fw/meter.c) and tail (what runs from the end of the slot, whose erase by the unknown bootloader is not known).

    python tools/emu/tests/c06_patched.py [section ...] [--out analysis/firmware_compare/c06_emu/patched] [--steps N]

    --p6  fw/build_c06/usb/Scope.upp            the patched C06 package
    --p5  analysis/firmware_compare/c06_emu/port_ref/ref_a05/usb/Scope.upp
                                                the patched A05 package of the same sources and build id
    --s6  owon_firmwares/Scope_HDS200_V6.1.0/Scope.upp     stock C06 (OWON's app-only package)
    --no-cache                                  boot every machine from the reset vector

All machines are an HDS320S (factory block HDS2202SE_LSc / HDS320S, version text V6.1.0, serial 00000000, language
English): A05 is the program OWON ships for the HDS2202SE_LS (HDS3202S) on the 512 KB board, and neither program looks at
the "c" (v6_hds200_v6.1.0.md 3), so the same model runs both. C06's factory block and parameter page are the emulator's
made-up ones (tools/emu/firmware.py made_up_flash) with +0x85 / +0x86 = 1 here (OWON's FFT and Wave Calc keys shown, as on
the V11 unit: what an HDS320S holds there is not known; with both 0 the keys are hidden and only a recalled setup can turn
the FFT on); A05's the flash backup of the owner's HDS2202S with the model texts written over. Sections (all by default):

  boot       patched C06 starts, sets itself up, and with nothing pressed draws stock C06's picture
  safe       switched on with Back held: safe mode; 72 keys, every picture stock C06's; the same FPGA registers
  walk       the lists and screens of scope mode and the generator, patched A05 beside patched C06: every picture
             compared (a difference confined to the one list row that differs by design - Measure's Multimeter, System's
             Meter screen - is expected), rows over USB compared
  stockmenus Menus = Stock: the stock soft-key menus with our Decode menu, against patched A05 and against stock C06
  fuzz       random keys (panel and `:DECode KEY`), strips off and on, scope mode (no Mode, System or Measure key: their
             multimeter rows differ by design): every picture compared with patched A05; and all keys on C06 alone
  strips     patched C06 with strips on beside itself with strips off
  probe      the probe ratio rows against the stock program's own answer (V6 has A08's tables: 20X, 0.05 V/A)
  keys       `:DECode KEY` arrows with no list open; a key that arrives while a stock confirmation waits
  files      wave file with strips on and off; setup save / recall
  keep       the first start after an install: settings kept (keepset), against stock C06's reset
  decode     plog_shots / details_shots / pulse_shots / lane_shots / key_frames (recorded captures fed to the emulated
             sample FIFOs and decoded by the ARM code) on both packages: the same pictures and reports?
  update     `:DECode REBOOT` and `:DECode UPDATE`: armed, then the jump into the bootloader, where the emulator ends (the
             bootloader's vector words are V11's: ASSUMED, firmware.C06 BOOT_VECTORS)
  stack      how deep the stock stack goes: idle, Auto, lists, a decode of a capture, the FFT and Bode screens, OWON's FFT
  fftclash   OWON's own FFT and Wave Calc against the patch (as c11_fft.md 6; V6 has V11's): the plot row refuses and the
             plot screen and hunts stand down while either is on; a recalled setup that turns it on; the leftover Measure
             variant
  ram2       write watchpoints: stock code (pc outside the patch) writing RAM2 0x20000E3C..0x20001A84 or the 56 bytes above
             the stack, from the reset vector through modes, menus, OWON's FFT / Wave Calc, files, a decode; and with
             strips on, stock code writing the freed area of the framebuffer while the patch owns it
  meter      multimeter mode, patched C06 beside stock C06: every picture equal but for our System list; a fuzz there; the
             rows and commands that are off on c06; which routines of ours run in that mode
  tail       the code in the end of the slot (FLASH10): never run in safe mode, nor before the patch has set itself up; and
             with the tail erased, as an unknown bootloader might leave it, safe mode and the way back still work

Writes <out>/summary.txt and a picture pair for every step that differs (<out>/diff_<section>_<n>.png).
Exit code 0 = no fault and no difference that is not on the expected list, 1 otherwise.
"""
import argparse
import os
import random
import re
import struct
import subprocess
import sys
import time
import zlib

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.dont_write_bytecode = True

from PIL import Image, ImageDraw                              # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE           # noqa: E402
from unicorn import arm_const as A                            # noqa: E402
from tools.emu import Machine, FirmwareFault, load_image      # noqa: E402
from tools.emu import firmware as F                           # noqa: E402
from tools.emu.tests.bode_shots import Circuit                # noqa: E402
from tools.emu.tests.plog_shots import Record, CAPTURES       # noqa: E402
import targets                                                # noqa: E402

MODEL, VERSION, SERIAL = ("HDS2202SE_LSc", "HDS320S"), "V6.1.0", "00000000"
T = targets.load("c06")
F.C06.FACTORY_FLAGS = (0x85, 0x86)       # OWON's FFT and Wave Calc keys shown (the docstring; c06_model_run.py does the same)
MAGIC_SAFE = 0x5AFE5AFE
CRC_SPAN = 0x70800                       # what the patched flash CRC reads of the program (75 x 0x1800, tools/targets CRC_BYTES)
CFG_FLASH_LEN = 0x177000                 # ... and of the FPGA's configuration flash (0xFF here)
FFT_ON, WCALC_ON = T.STOCK_FFT_ON, T.STOCK_WCALC_ON
MENU_VARIANT2 = T.STOCK_MEASURE_KEY0     # 0x2000C8DC + 3 x menu 2: the Measure menu's variant (1 cursor, 2 FFT, 3 Wave Calc)
STRIP_HASH = T.FW_RAM[0x20005154]        # the freed area's head: FB + 9600 (the framebuffer is word-aligned on V6)
LOG = open(os.devnull, "w")
START = time.time()
OUT, LINES, FAILS = None, [], []
CACHE = True


def say(text=""):
    print(text, flush=True)
    LINES.append(text)


def fail(text):
    FAILS.append(text)
    say("  ** " + text)


def addr(m, a05):
    """An address the sources name as a05 has it, in this machine's program (tools/targets/c06.py)."""
    if m.t.name == "A05":
        return a05
    for table in (T.FW_RAM, T.FW_ROUTINES, T.FW_FLASH, T.FW_EXTRA):
        if a05 in table:
            return table[a05]
    raise KeyError(hex(a05))


def mk(path, boot=True, cache=True):
    m = Machine(load_image(path), model=MODEL, version=VERSION, serial=SERIAL, log=LOG, boot=boot, cache=cache and CACHE)
    if boot:
        english(m)
    return m


def english(m):
    m.wr(m.t.SETTINGS + 8, b"\x01")      # the language byte: an install leaves 0, with which the stock program draws Chinese


def power_on(m, hold=(), hold_ms=4000, until=14000, seed=7):
    """Switch off and on: noise in all of the RAM, the start from the reset vector, these keys held for the first hold_ms."""
    m.wr(F.RAM_LO, random.Random(seed).randbytes(m.board.RAM_SIZE))
    m.reset()
    hold = tuple(hold)
    for k in hold:
        m.gpio.keys.add(k)
    m._skip = None
    if m._run() != m.t.MAIN_LOOP:
        raise RuntimeError("start-up did not reach the main loop")
    m.booted = True
    while m.ms < until:
        if hold and m.ms >= hold_ms:
            for k in hold:
                m.gpio.keys.discard(k)
            hold = ()
        m.run_pass()
    for k in hold:
        m.gpio.keys.discard(k)


def differ(a, b):
    pa, pb = a.screenshot(), b.screenshot()
    n = sum(1 for x, y in zip(pa.indices, pb.indices) if x != y)
    return n, pa, pb, pa.palette565 == pb.palette565


def save_pair(name, label, pa, pb, names):
    w, h = 640, 480
    img = Image.new("RGB", (2 * w + 30, h + 240 + 70), "white")
    d = ImageDraw.Draw(img)
    d.text((10, 6), label, fill="black")
    for j, (pic, title) in enumerate(zip((pa, pb), names)):
        d.text((10 + j * (w + 10), 22), title, fill="black")
        img.paste(pic.image().convert("RGB").resize((w, h)), (10 + j * (w + 10), 38))
    diff = bytes(255 if x != y else 0 for x, y in zip(pa.indices, pb.indices))
    d.text((10, h + 46), f"UI layer: {sum(1 for v in diff if v)} of 76800 pixels differ (white below)", fill="black")
    img.paste(Image.frombytes("L", (320, 240), diff).convert("RGB"), (10, h + 62))
    img.save(os.path.join(OUT, name))


def shot(m, name):
    m.screenshot().save(os.path.join(OUT, name))


def one_row(pa, pb):
    """(first, last) picture row of the pixels that differ, if they all lie within one row of a side list (the list engine's
    rows are 18 pixels apart: fw/menu.c; the side list stands right of x 140), else None."""
    d = [i for i, (x, y) in enumerate(zip(pa.indices, pb.indices)) if x != y]
    ys = [i // 320 for i in d]
    return (min(ys), max(ys)) if d and max(ys) - min(ys) < 18 and min(i % 320 for i in d) >= 140 else None


class Pair:
    """Two machines taking the same steps; every picture compared. row_ok: a difference confined to one list row is the
    one by design (c06: the Measure list's Multimeter row, the System list's Meter screen row) and is counted apart."""

    def __init__(self, section, a, b, names, expected=None, row_ok=False):
        self.section, self.a, self.b, self.names = section, a, b, names
        self.steps = self.bad = self.saved = self.transient = self.rowdiff = 0
        self.expected = expected or (lambda label: False)
        self.row_ok = row_ok
        self.worst = []

    def do(self, fn, label, compare=True):
        for m in (self.a, self.b):
            fn(m)
        if compare:
            self.compare(label)

    def key(self, k, label=None, settle=None, compare=True):
        settle = settle or (250 if k in (5, 16) else 120)
        self.do(lambda m: m.key(k, settle_ms=settle), label or f"key {k}", compare)

    def inject(self, k, label=None, compare=True):
        self.do(lambda m: m.inject_key(k), label or f":DECode KEY {k}", compare)

    def scpi(self, text, compare=True):
        ra, rb = self.a.scpi(text), self.b.scpi(text)
        if compare:
            self.compare(text)
        return ra, rb

    def wait(self, ms, label=None, compare=True):
        self.do(lambda m: m.wait_ms(ms), label or f"wait {ms} ms", compare)

    def compare(self, label):
        self.steps += 1
        n, pa, pb, pal = differ(self.a, self.b)
        if n or not pal:
            exp = self.expected(label)
            rows_ = one_row(pa, pb) if self.row_ok and pal and not exp else None
            if rows_:                     # one list row, the one that differs by design (its rows over USB say which)
                self.rowdiff += 1
                if self.rowdiff <= 3:
                    name = f"diff_{self.section}_{self.steps:03d}_row.png"
                    save_pair(name, f"{self.section} step {self.steps}: {label} (one row: y {rows_[0]}..{rows_[1]})", pa, pb, self.names)
                    say(f"    step {self.steps:3} {label}: {n} pixels differ, all in one list row (y {rows_[0]}..{rows_[1]}): "
                        f"by design -> {name}")
                return n
            if not exp:                   # the same picture 1.5 s later, from this very state? Then the two only differ in when
                sa, sb = self.a.snapshot(), self.b.snapshot()
                for m in (self.a, self.b):
                    m.wait_ms(1500)
                later = differ(self.a, self.b)
                self.a.restore(sa)
                self.b.restore(sb)
                if not later[0] and later[3]:
                    exp = "transient"
                    self.transient += 1
            if not exp:
                self.bad += 1
                self.worst.append((n, label))
            if self.saved < 12:
                self.saved += 1
                name = f"diff_{self.section}_{self.steps:03d}.png"
                save_pair(name, f"{self.section} step {self.steps}: {label}", pa, pb, self.names)
                say(f"    step {self.steps:3} {label}: {n} pixels differ{'' if pal else ', palettes differ'}"
                    f"{' (gone 1.5 s later: a matter of when)' if exp == 'transient' else ' (expected)' if exp else ''} -> {name}")
            elif not exp:
                say(f"    step {self.steps:3} {label}: {n} pixels differ")
        return n

    def done(self, what):
        say(f"  {what}: {self.steps} pictures compared, {self.bad} differ" + (" unexpectedly" if self.bad else "") +
            (f"; {self.rowdiff} differ only in one list row (by design)" if self.rowdiff else "") +
            (f"; {self.transient} more differed for a moment (equal again 1.5 s later from the same state)" if self.transient else ""))
        if self.bad:
            fail(f"{self.section}: {self.bad} of {self.steps} pictures differ ({what})")


def rows(m, name):
    return [l for l in m.scpi(f":DECode? R {name}").splitlines() if not l.startswith("#")]


def stock_plot(m):
    return m.rd8(FFT_ON), m.rd8(WCALC_ON)


def menus(m, value):
    """Menus = List (0) or Stock (1): the settings byte FW_SET_MENUS (fw_api.h a05 0x20001E4E)."""
    m.wr(addr(m, 0x20001E4E), bytes([value]))
    m.wait_ms(300)


def list_key(m, key):
    """A menu key whose list is wanted, whatever the arrows have: with Menu keys = List first (FW_SET_STYLE bit 1, step 68)."""
    m.wr(addr(m, 0x20001E4D), bytes([2]))
    m.key(key, settle_ms=300)


def stock_fft(m, on=True):
    """OWON's FFT on (or off) the stock way: Menus = Stock, Measure, F3 (the FFT page), F1 (on / off); then Back and the
    menus the machine had."""
    was = m.rd8(addr(m, 0x20001E4E))
    menus(m, 1)
    for k in (15, 3):
        m.key(k, settle_ms=300)
    if bool(m.rd8(FFT_ON)) != on:
        m.key(1, settle_ms=800)
    m.key(8, settle_ms=300)
    m.key(8, settle_ms=300)
    menus(m, was)


def stock_wcalc(m):
    """Wave Calc on the stock way: Menus = Stock, Measure, F4, F3 twice (Calc Type off -> the second type)."""
    was = m.rd8(addr(m, 0x20001E4E))
    menus(m, 1)
    for k in (15, 4, 3, 3):
        m.key(k, settle_ms=400)
    m.key(8, settle_ms=300)
    m.key(8, settle_ms=300)
    menus(m, was)


# ---- sections ------------------------------------------------------------------------------------------------------

def sec_boot(a):
    say("boot: patched C06 from the reset vector")
    p, s = mk(a.p6), mk(a.s6)
    say(f"  image {os.path.relpath(a.p6, ROOT)}: {len(p.image.data)} bytes, crc32 {p.image.crc32:#010x}, build {p.image.build_id()}, "
        f"program {p.image.target.name}, patched {p.image.patched}, :DECode node {p.image.has_decode_node}")
    say(f"  booted {p.booted}, patch set up {p.patch_ready} (state block at {p.t.PATCH_STATE:#x}: {p.rd32(p.t.PATCH_STATE):#010x}), "
        f"emulator notes {p.notes or 'none'}, FPGA registers outside the model {sorted(p.fpga.unknown) or 'none'}")
    if not (p.booted and p.patch_ready and p.image.patched and p.image.has_decode_node) or p.notes or p.fpga.unknown:
        fail("boot: patched C06 did not come up clean")
    say(f"  ms / passes / frames: patched {p.ms} / {p.passes} / {p.fpga.frames}, stock {s.ms} / {s.passes} / {s.fpga.frames}")
    say(f"  *IDN? {p.scpi('*IDN?').strip()!r} (stock {s.scpi('*IDN?').strip()!r})")
    say(f"  :DECode? {p.scpi(':DECode?').splitlines()[0]}")
    for m in (p, s):
        m.wait_ms(600)
    n, pa, pb, pal = differ(s, p)
    say(f"  nothing pressed: {n} pixels differ from stock C06, palettes {'equal' if pal else 'DIFFER'}")
    if n or not pal:
        save_pair("diff_boot.png", "booted, nothing pressed", pa, pb, ["stock C06", "patched C06"])
        fail("boot: the idle picture is not stock C06's")
    w8, ws = list(p.fpga.w), list(s.fpga.w)
    d = [r for r in range(len(w8)) if w8[r] != ws[r]]
    say(f"  FPGA registers whose last written value differs from stock C06's: {[hex(r) for r in d] or 'none'}")
    shot(p, "boot_patched.png")


def sec_safe(a):
    say("safe: switched on with Back held for 4 s (the same RAM noise, an empty drive: a first start)")
    p, s = mk(a.p6, boot=False, cache=False), mk(a.s6, boot=False, cache=False)
    for m in (p, s):
        power_on(m, hold=(8,), hold_ms=4000, until=14000)
        english(m)
    magic = p.rd32(p.t.PATCH_STATE)
    reply = p.scpi(":DECode?")
    say(f"  state block {magic:#010x} ({'MAGIC_SAFE' if magic == MAGIC_SAFE else 'NOT safe mode'}); :DECode? -> {reply.splitlines()[0]!r}")
    if magic != MAGIC_SAFE or not reply.startswith("# safe mode"):
        fail("safe: not in safe mode")
    s.wait_ms(p.ms - s.ms)
    for cmd in ("*IDN?", ":CH1:DISPlay?", ":HORizontal:SCALe?", ":TRIGger:STATus?", ":MEASurement:CH1:MAX?", ":RUNNing?", ":CH1:PROBe?"):
        x, y = p.scpi(cmd), s.scpi(cmd)
        if x != y or not x:
            fail(f"safe: {cmd} -> {x!r}, stock {y!r}")
    p.scpi(":DECode X 1")                 # not accepted in safe mode
    s.scpi(":NOSUCH 1")
    pr = Pair("safe", s, p, ["stock C06", "patched C06, safe mode"])
    rng = random.Random(5)
    for step in range(72):
        k = 5 if step % 9 == 0 else rng.choice([17, 6, 7, 15, 10, 1, 2, 3, 4, 11, 12, 13, 14, 8, 18, 16]) if step < 68 else (9, 8, 9, 8)[step - 68]
        if step == 68:
            while p.mode != 0:
                pr.key(5, compare=False)
        pr.key(k, f"key {k} ({F.KEY_NAMES[k]})")
        if p.rd32(p.t.PATCH_STATE) != MAGIC_SAFE:
            fail(f"safe: left safe mode at step {step}")
            break
    pr.done("safe mode, every key, against stock C06")
    w8, ws = list(p.fpga.w), list(s.fpga.w)
    d = [r for r in range(len(w8)) if w8[r] != ws[r]]
    say(f"  FPGA registers whose last written value differs from stock C06's after the walk: {[hex(r) for r in d] or 'none'}")
    if d:
        fail("safe: FPGA register values differ from stock C06's")
    p.reset()
    p._skip = None
    p._run()
    p.booted = True
    while p.ms < 14000:
        p.run_pass()
    say(f"  after a restart without power-off and without Back: state block {p.rd32(p.t.PATCH_STATE):#010x} "
        f"(on c06, as on a08, the block is in RAM2, which the start-up zeroes: safe mode does not outlive a restart)")


# The c11 walk without what leads into the patch's multimeter on A05: the Measure list's first row (Multimeter: on A05 its
# right opens the MULTIMETER list, on C06 the row is greyed and refuses: section meter) is passed over, and multimeter mode
# is crossed without a comparison (OWON's own screen on C06, meter.c's on A05: section meter compares it with stock C06).
WALK = [
    ("Trigger list", [17]), ("down", [12]), ("down", [12]), ("Source: right", [14]), ("Source: left", [13]), ("down", [12]),
    ("Slope: right", [14]), ("down", [12]), ("Sweep: right", [14]), ("Sweep: right", [14]), ("Sweep: right", [14]), ("up x4", [11] * 4),
    ("Level: right", [14]), ("Level: left", [13]), ("Back", [8]),
    ("CH list", [6]), ("V/div: right", [14]), ("V/div: left", [13]), ("down", [12]), ("Position: right", [14]), ("down", [12]),
    ("Zero: right", [14]), ("down", [12]), ("Coupling: right", [14]), ("Coupling: left", [13]), ("down x4", [12] * 4),
    ("down x2", [12] * 2), ("right", [14]), ("left", [13]), ("Back", [8]),
    ("CH again (CH2)", [6, 6]), ("Back", [8]),
    ("Hori list", [7]), ("Time base: right", [14]), ("Time base: left", [13]), ("down", [12]), ("Position: right", [14]),
    ("down x2", [12] * 2), ("right", [14]), ("left", [13]), ("down x2", [12] * 2), ("right", [14]), ("left", [13]), ("Back", [8]),
    ("Measure list (row 0: Multimeter)", [15]), ("down", [12]), ("Measurements: right", [14]), ("down", [12]),
    ("Items CH1: right", [14]), ("down", [12]), ("an item: right", [14]), ("Back", [8]), ("down x3", [12] * 3), ("right", [14]),
    ("Back", [8]), ("Back", [8]),
    ("Save list", [10]), ("down", [12]), ("down", [12]), ("right", [14]), ("down x3", [12] * 3), ("Back", [8]),
    ("System list", [9]), ("down x3", [12] * 3), ("Brightness: left", [13]), ("Brightness: right", [14]), ("down x3", [12] * 3),
    ("down x4 (Meter screen)", [12] * 4), ("Back", [8]),
    ("F1 (stock soft key bar?)", [1]), ("Back", [8]), ("F4", [4]), ("Back", [8]),
    ("Run/Stop", [18]), ("Run/Stop", [18]),
    ("arrows, no list: right", [14]), ("left", [13]), ("up", [11]), ("down", [12]),
    ("Mode: multimeter (not compared)", [5]),
    ("Mode: generator", [5]), ("generator: F1", [1]), ("generator: right", [14]), ("generator: F4", [4]), ("Back", [8]),
    ("Mode: scope", [5]),
    ("Auto", [16]),
]
ROWS_BY_DESIGN = {"MEASURE": {"0|Multimeter"}, "SYSTEM": {"11|Meter screen"}, "METER": None,   # (None: the whole list)
                  "ABOUT": {"3|Checksum"}}                                                      # (another program: another CRC)


def walk(pr, steps=WALK):
    for label, keys in steps:
        for k in keys[:-1]:
            pr.key(k, compare=False)
        pr.key(keys[-1], label, compare="not compared" not in label)


def rows_compare(pr, names):
    """The rows of these lists over USB (`:DECode? R`), A05 against C06: only the rows of ROWS_BY_DESIGN may differ."""
    for name in names:
        ra, rb = pr.scpi(f":DECode? R {name}", compare=False)
        if ra == rb:
            say(f"    {name}: {len(ra.splitlines()) - 1} lines, equal")
            continue
        la, lb = ra.splitlines(), rb.splitlines()
        d = [(x, y) for x, y in zip(la, lb) if x != y] + [(x, "") for x in la[len(lb):]] + [("", y) for y in lb[len(la):]]
        ok = ROWS_BY_DESIGN.get(name, set())
        bad = [(x, y) for x, y in d if ok is not None and "|".join(y.split("|")[:2]) not in ok and not x.startswith("# rows")]
        say(f"    {name}: {len(d)} lines differ{' (by design)' if not bad else ''}: " + "; ".join(f"{x!r} / {y!r}" for x, y in d[:4]))
        if bad:
            fail(f"walk: list {name}: rows differ that should not: {bad[:3]}")


def sec_walk(a):
    say("walk: the lists and screens, patched A05 beside patched C06 (same sources, same build id)")
    p5, p6 = mk(a.p5), mk(a.p6)
    pr = Pair("walk", p5, p6, ["patched A05", "patched C06"], row_ok=True)
    pr.compare("booted")
    walk(pr)
    pr.done("lists, generator, Auto")
    pr2 = Pair("about", p5, p6, ["patched A05", "patched C06"], expected=lambda label: label.startswith("About"), row_ok=True)
    about = next(i for i, l in enumerate(rows(p6, "SYSTEM")) if l.split("|")[1] == "About")
    for label, keys in [("System list", [9]), ("down to About", [12] * about), ("About (right)", [14]), ("About: down", [12]), ("Back", [8]), ("Back", [8])]:
        for k in keys[:-1]:
            pr2.key(k, compare=False)
        pr2.key(keys[-1], label)
    say(f"  rows of the lists read over USB (`:DECode? R`), A05 against C06:")
    rows_compare(pr2, ("TRIGGER", "CH", "HORIZONTAL", "MEASURE", "SAVE", "REFERENCES", "SYSTEM", "ABOUT", "DECODE", "METER"))
    pr2.done("System list and About (the About picture may differ: the checksum line)")
    pr3 = Pair("decode", p5, p6, ["patched A05", "patched C06"])
    pr3.scpi(":DECode THEme 1")
    pr3.wait(300)
    for label, keys in [("Save, F4: Decode", [10]), ("stock Save bar?", [8])]:
        for k in keys:
            pr3.key(k, label)
    for cmd in (":DECode MENU 1", ":DECode RUN", ":DECode MENU 0", ":DECode THEme 0"):
        pr3.scpi(cmd)
    pr3.wait(600)
    ra, rb = pr3.scpi(":DECode?", compare=False)
    strip = lambda r: re.sub(r" up=\d+", "", r)
    say(f"  :DECode? after it: {'equal but for up=' if strip(ra) == strip(rb) else 'DIFFERS: ' + ra.splitlines()[0] + ' / ' + rb.splitlines()[0]}")
    if strip(ra) != strip(rb):
        fail("walk: :DECode? differs after the decode")
    pr3.done("theme, Decode menu, a decode with no signal")


def sec_stockmenus(a):
    say("stockmenus: Menus = Stock (the settings byte 1): the stock soft-key menus with our Decode menu in them, A05 beside C06")
    p5, p6 = mk(a.p5), mk(a.p6)
    # (V6's Measure menu has F3 FFT and F4 Wave Calc where A05 has none: those two steps differ by design)
    pr = Pair("stockmenus", p5, p6, ["patched A05, Menus = Stock", "patched C06, Menus = Stock"],
              expected=lambda label: label.startswith("Measure menu"))
    pr.do(lambda m: m.wr(addr(m, 0x20001E4E), bytes([1])), "Menus = Stock", compare=False)
    pr.wait(500, "Menus = Stock")
    for label, keys in [("Save: the stock Save menu, F4 = Decode", [10]), ("F4: the Decode menu (title and four soft keys of ours)", [4]),
                        ("F1", [1]), ("F1 again", [1]), ("F2", [2]), ("F3", [3]), ("F4", [4]), ("down", [12]), ("right", [14]), ("Back", [8]),
                        ("Back", [8]), ("Trigger menu", [17]), ("F1", [1]), ("F2", [2]), ("F4", [4]), ("Back", [8]), ("CH menu", [6]),
                        ("F1", [1]), ("F2", [2]), ("F3", [3]), ("F4", [4]), ("RATIO", [2]), ("Back", [8]), ("Back", [8]), ("Hori menu", [7]),
                        ("F1", [1]), ("F4", [4]), ("Back", [8]), ("Measure menu", [15]), ("Measure menu: F1", [1]), ("Measure menu: F2", [2]),
                        ("Measure menu: Back to its page 0 (V6: FFT and Wave Calc keys)", [8]), ("Back", [8]), ("arrows: up", [11]), ("right", [14]), ("left", [13]),
                        ("System menu (looked at only)", [9]), ("Back", [8])]:
        if label == "RATIO":
            pr.key(2, compare=False)
            n, pa, pb, _ = differ(p5, p6)
            ra, rb = pr.scpi(":CH2:PROBe?", compare=False)
            say(f"    the stock ratio key: A05 {ra.strip()}, C06 {rb.strip()} ({n} pixels differ: the stock programs' own tables); both set back to 10X")
            pr.scpi(":CH2:PROBe 10X", compare=False)
            pr.wait(300, "ratio back to 10X on both")
            continue
        for k in keys[:-1]:
            pr.key(k, compare=False)
        pr.key(keys[-1], label)
    stock = mk(a.s6)
    seq = [10, 8, 17, 1, 8, 6, 2, 8, 8, 7, 8, 15, 8]
    ps = Pair("stockmenus_s6", stock, mk(a.p6), ["stock C06", "patched C06, Menus = Stock"], expected=lambda label: "Save" in label)
    ps.b.wr(addr(ps.b, 0x20001E4E), bytes([1]))
    ps.wait(500, "Menus = Stock")
    for k in seq:
        ps.key(k, f"key {k} ({F.KEY_NAMES[k]}){' : the Save menu has our Decode key' if k == 10 else ''}")
    # OWON's FFT and Wave Calc through the stock menus, stock beside patched (Menus = Stock)
    for label, keys in [("Measure, F3: the FFT page", [15, 3]), ("F1: OWON's FFT on", [1]), ("2 s of it", []), ("F1: off", [1]),
                        ("Back", [8]), ("Back", [8]), ("Measure, F4: Wave Calc", [15, 4]), ("F3: Calc Type", [3]), ("F3 again: on", [3]),
                        ("Back", [8]), ("Back", [8])]:
        for k in keys[:-1]:
            ps.key(k, compare=False)
        if keys:
            ps.key(keys[-1], label, settle=600)
        else:
            ps.wait(2000, label)
    pr.done("stock menus and the Decode menu in the stock bar, A05 against C06")
    ps.done("patched C06 with Menus = Stock against stock C06 (the Save menu differs by design: F4 is Decode)")


def sec_fuzz(a):
    say(f"fuzz: {a.steps} random keys each, patched A05 beside patched C06 (scope mode: c11's keys without Mode and Measure, whose")
    say("  multimeter mode and Multimeter row differ by design; section meter)")
    keys = [17, 6, 7, 10, 1, 2, 3, 4, 11, 12, 13, 14, 8, 18]
    for tag, name, setup, seed in (("strips_off", "strips off", [], 11), ("strips_on", "strips on", [":DECode X 1"], 12),
                                   ("strips_on_theme2", "strips on, stock menus byte untouched, theme 2",
                                    [":DECode X 1", ":DECode THEme 2"], 13)):
        p5, p6 = mk(a.p5), mk(a.p6)
        pr = Pair("fuzz_" + tag, p5, p6, ["patched A05", "patched C06"])
        for cmd in setup:
            pr.scpi(cmd, compare=False)
        pr.wait(900, "set up")
        rng = random.Random(seed)
        for step in range(a.steps):
            k = rng.choice(keys)
            r = rng.random()
            if r < 0.2 and k != 5:
                pr.inject(k, f"step {step}: :DECode KEY {k} ({F.KEY_NAMES[k]})")
            elif r < 0.3 and 11 <= k <= 14:
                pr.do(lambda m: m.key(k, hold_ms=700, settle_ms=200), f"step {step}: key {k} held 0.7 s")
            else:
                pr.key(k, f"step {step}: key {k} ({F.KEY_NAMES[k]})")
            if step % 25 == 24:
                pr.wait(3200, f"step {step}: 3.2 s without a key")
        ra, rb = pr.scpi(":DECode?", compare=False)
        st = lambda r: re.search(r" st=(\S+)", r).group(1)
        say(f"  {name}: st= (strips / generation / frames / ms / passes) A05 {st(ra)}, C06 {st(rb)}; modes {p5.mode} / {p6.mode}; "
            f"OWON's FFT / Wave Calc on C06: {stock_plot(p6)}")
        pr.done(name)
    # every key, C06 alone: no fault, the patch stays set up and answers (nothing to compare with: multimeter mode is OWON's
    # here, meter.c's on A05)
    allkeys = [17, 6, 7, 15, 10, 1, 2, 3, 4, 11, 12, 13, 14, 8, 18, 5, 9, 16]
    for seed, setup in ((21, []), (22, [":DECode X 1"])):
        m = mk(a.p6)
        for cmd in setup:
            m.scpi(cmd)
        rng = random.Random(seed)
        modes = set()
        for step in range(a.steps):
            k = rng.choice(allkeys)
            if rng.random() < 0.2 and k not in (5, 9):
                m.inject_key(k)
            else:
                m.key(k, settle_ms=250 if k in (5, 16) else 120)
            modes.add(m.mode)
            if step % 25 == 24:
                m.wait_ms(3200)
        rep = m.scpi(":DECode?").splitlines()[0]
        ok = m.patch_ready and rep.startswith("# proto=") and not m.notes
        say(f"  C06 alone, every key{' (strips on)' if setup else ''}, seed {seed}: modes seen {sorted(modes)}, patch set up {m.patch_ready}, "
            f":DECode? {rep[:60]!r}..., emulator notes {m.notes or 'none'}")
        if not ok:
            fail(f"fuzz: C06 alone, seed {seed}: the patch is not set up / does not answer")


def sec_strips(a):
    say("strips: patched C06 with Screen memory = Strips (`:DECode X 1`) beside itself without: the same pictures?")
    off, on = mk(a.p6), mk(a.p6)
    on.scpi(":DECode X 1")
    off.scpi(":DECode X 0")
    pr = Pair("strips", off, on, ["patched C06, strips off", "patched C06, strips on"])
    pr.wait(1500, "set up")
    steps = [s for s in WALK if not s[0].startswith(("Mode", "meter", "generator", "Auto", "down x", "Run"))][:60]
    for label, keys in steps:
        for k in keys[:-1]:
            pr.key(k, compare=False)
        pr.key(keys[-1], label, compare=False)
        pr.wait(700, label)
    st = re.search(r" st=(\S+)", on.scpi(":DECode?")).group(1)
    say(f"  strips on: st= {st} (1 = strips draw / generation of the freed area / frames sent / ms of the last frame / display passes)")
    if not st.startswith("1/"):
        fail("strips: strips did not draw")
    pr.done("lists in scope mode, strips off against on")
    # OWON's FFT with strips on and off: the same pictures?
    off, on = mk(a.p6), mk(a.p6)
    on.scpi(":DECode X 1")
    off.scpi(":DECode X 0")
    pr2 = Pair("strips_fft", off, on, ["patched C06, strips off, OWON's FFT", "patched C06, strips on, OWON's FFT"])
    pr2.wait(1500, "set up")
    pr2.do(stock_fft, "OWON's FFT on", compare=False)
    pr2.wait(1500, "OWON's FFT on")
    for label, keys in [("Trigger list", [17]), ("down", [12]), ("Back", [8]), ("Hori list", [7]), ("Back", [8])]:
        for k in keys:
            pr2.key(k, compare=False)
        pr2.wait(700, label)
    pr2.do(lambda m: stock_fft(m, False), "OWON's FFT off", compare=False)
    pr2.wait(1500, "OWON's FFT off")
    st = re.search(r" st=(\S+)", on.scpi(":DECode?")).group(1)
    say(f"  strips on with OWON's FFT: st= {st}")
    pr2.done("OWON's FFT, strips off against on")


def sec_probe(a):
    say("probe: the Ratio row of the CH list against the stock program's own answer (`:CH1:PROBe?`)")
    for path, label in ((a.p5, "patched A05"), (a.p6, "patched C06")):
        m = mk(path)
        list_key(m, 6)
        m.wait_ms(300)
        before = rows(m, "CH")
        ratio = next(i for i, l in enumerate(before) if l.split("|")[1] == "Probe ratio")
        for _ in range(ratio):
            m.key(12)
        seen = []
        for _ in range(7):
            ours = rows(m, "CH")[ratio]
            seen.append((ours.strip(), m.scpi(":CH1:PROBe?").strip(), m.rd8(addr(m, 0x20001C80))))
            m.key(14)
            m.wait_ms(200)
        say(f"  {label}: row / stock reply / index: " + ", ".join(f"{o.split('|')[-1]} / {s} / {i}" for o, s, i in seen))
        bad = [x for x in seen if x[0].split("|")[-1] != x[1]]
        if bad:
            fail(f"probe: {label}: the row and the stock reply disagree: {bad}")
        n = len({i for _, _, i in seen})
        if n != (6 if m.t.name == "C06" else 5):
            fail(f"probe: {label}: {n} ratios reached")
        unit = next(i for i, l in enumerate(before) if l.split("|")[1].startswith(("Unit", "Probe unit")))
        for _ in range(ratio - unit):
            m.key(11)
        m.key(14)
        m.wait_ms(200)
        for _ in range(ratio - unit):
            m.key(12)
        amps = []
        for _ in range(5):
            amps.append((rows(m, "CH")[ratio].split("|")[-1], m.rd8(addr(m, 0x20001C98)), struct.unpack("<f", m.rd(addr(m, 0x20001C70) + 0x14, 4))[0]))
            m.key(14)
            m.wait_ms(200)
        say(f"  {label}: current: row / index / the stock factor (V/A): " + ", ".join(f"{r} / {i} / {f:g}" for r, i, f in amps))
        for r, i, f in amps:
            if abs(float(r.replace("V/A", "")) - f) > 1e-6:
                fail(f"probe: {label}: row {r} with factor {f:g}")


def state(m):
    """(time base index, horizontal position, CH1 position, trigger source, selected channel, focus, menu, key latch, remote)"""
    return (m.rd8(addr(m, 0x20001D20)), struct.unpack("<i", m.rd(addr(m, 0x20001D10), 4))[0],
            struct.unpack("<h", m.rd(addr(m, 0x20001C74), 2))[0], m.rd8(addr(m, 0x20001CD0)), m.rd8(addr(m, 0x200001CA)),
            m.rd8(addr(m, 0x20000501)), m.rd8(addr(m, 0x2000C76C)), m.rd8(addr(m, 0x2000050A)), m.rd8(addr(m, 0x20000500)))


def sec_keys(a):
    say("keys: remote keys (`:DECode KEY n`), patched A05 beside patched C06")
    p5, p6 = mk(a.p5), mk(a.p6)
    pr = Pair("keys", p5, p6, ["patched A05", "patched C06"])
    say("  state = (time base, horizontal position, CH1 position, trigger source, selected channel, focus, menu, key latch, remote key)")
    for label, fn in [("as booted", lambda m: None),
                      ("KEY 14 (right), no list open", lambda m: m.inject_key(14)), ("KEY 13 (left)", lambda m: m.inject_key(13)),
                      ("KEY 11 (up)", lambda m: m.inject_key(11)), ("KEY 12 (down)", lambda m: m.inject_key(12)),
                      ("KEY 14 x3", lambda m: [m.inject_key(14) for _ in range(3)]),
                      ("panel right arrow", lambda m: m.key(14)), ("panel left arrow x2", lambda m: [m.key(13) for _ in range(2)]),
                      ("stock :PRACTISE:KEYSET 14", lambda m: (m.scpi(":PRACTISE:KEYSET 14"), m.wait_ms(200))),
                      ("KEY 7 (Hori list), KEY 12, KEY 14, KEY 8", lambda m: [m.inject_key(k) for k in (7, 12, 14, 8)]),
                      ("KEY 14 after it", lambda m: m.inject_key(14))]:
        pr.do(fn, label)
        sa, sb = state(p5), state(p6)
        say(f"    {label:44} A05 {sa}  C06 {sb}{'' if sa == sb else '   <-- differ'}")
        if sa != sb:
            fail(f"keys: {label}: states differ")
    pr.done("remote and panel arrows")
    say("  a stock confirmation (Service > Default setting, first press) and a stray remote key:")
    for path, label in ((a.p5, "patched A05"), (a.p6, "patched C06")):
        m = mk(path)
        confirm, remote = addr(m, 0x200004F2), addr(m, 0x20000500)
        m.key(9)
        m.wait_ms(300)
        sysrows = rows(m, "SYSTEM")
        svc = next((i for i, l in enumerate(sysrows) if "ervice" in l), None)
        for _ in range(svc if svc is not None else 0):
            m.key(12)
        m.key(14)
        m.wait_ms(300)
        m.key(14)
        m.wait_ms(1200)
        m.key(14)
        m.wait_ms(500)
        c0 = m.rd8(confirm)
        m.scpi(":DECode KEY 6")
        seq = []
        for _ in range(4):
            m.wait_ms(120)
            seq.append((m.rd8(confirm), m.rd8(remote)))
        m.key(8)
        m.wait_ms(300)
        c1, r1, menu = m.rd8(confirm), m.rd8(remote), m.rd8(addr(m, 0x2000C76C))
        say(f"    {label}: confirmation byte {c0:#04x} after the second press; after `:DECode KEY 6` (confirmation, remote byte) per 120 ms: {seq}; "
            f"after the panel's Back: confirmation {c1:#04x}, remote byte {r1}, menu {menu}")
        if c0 & 1 and (c1 & 1 or r1):
            fail(f"keys: {label}: the panel's Back did not cancel the confirmation")
        m.scpi(":DECode KEY 8")
        m.wait_ms(400)
        say(f"      then `:DECode KEY 8`: confirmation {m.rd8(confirm):#04x}, remote byte {m.rd8(remote)}, menu {m.rd8(addr(m, 0x2000C76C))}")


def save_row(m, prefix):
    names = rows(m, "SAVE")
    return next(i for i, l in enumerate(names) if l.split("|")[1].lower().startswith(prefix)), names


def sec_files(a):
    say("files: the wave file (Save list, Save file), strips off (the stock routine) and on (fw/wave_csv.c), per program")
    for path, label in ((a.p5, "patched A05"), (a.p6, "patched C06")):
        disks, texts = {}, {}
        for strips in (0, 1):
            m = mk(path)
            m.scpi(":HORizontal:SCALe 200us")
            m.scpi(":CH1:SCALe 2V")
            if strips:
                m.scpi(":DECode X 1")
                m.wait_ms(800)
            m.key(18)
            m.key(10)
            for _ in range(4):
                m.key(12, settle_ms=60)
            m.key(14, settle_ms=300)
            m.wait_ms(2500)
            d = bytes(m.disk)
            i = d.find(b"index,")
            texts[strips] = d[d.rfind(b"\xff", 0, i) + 1:i + 200] if i >= 0 else b""
            disks[strips] = d
            if b"WAVE1   CSV" not in d:
                fail(f"files: {label}, strips {strips}: no wave1.csv on the drive")
        same = disks[0] == disks[1]
        head = texts[1].decode("latin-1", "replace")
        say(f"  {label}: the whole drive after the save is {'the same' if same else 'NOT the same'} with strips off and on; "
            f"sample interval line and first rows: {re.findall(r'[^,]*uS', head)[:1]} {head[head.find('index'):][:60]!r}")
        if not same:
            n = sum(1 for x, y in zip(disks[0], disks[1]) if x != y)
            fail(f"files: {label}: the drives differ in {n} bytes")
    say("  setup save and recall (Save list), patched A05 beside patched C06:")
    p5, p6 = mk(a.p5), mk(a.p6)
    pr = Pair("files", p5, p6, ["patched A05", "patched C06"])
    pr.scpi(":HORizontal:SCALe 200us")
    pr.key(10, "Save list")
    srow, names = save_row(p6, "save setup")
    rrow = next(i for i, l in enumerate(names) if "ecall" in l)
    say(f"    rows: {[r.split('|')[1] for r in names]}")
    for _ in range(srow):
        pr.key(12, compare=False)
    pr.key(14, "Save setup: right", settle=600)
    pr.wait(800, "after the save")
    pr.scpi(":HORizontal:SCALe 1ms")
    pr.key(10, "Save list again (the save closed it)")
    for _ in range(rrow):
        pr.key(12, compare=False)
    pr.key(14, "Recall setup: right", settle=600)
    pr.wait(800, "after the recall")
    ra, rb = pr.scpi(":HORizontal:SCALe?", compare=False)
    say(f"    time base after the recall: A05 {ra.strip()}, C06 {rb.strip()} (saved at 2e-04, changed to 1e-03 before the recall)")
    if ra != rb or "2e-04" not in rb:
        fail("files: the recall did not bring the saved time base back")
    files = [n for n in (b"S1      BIN", b"WAVE1   CSV") if n in bytes(p6.disk)]
    say(f"    on C06's drive: {files}")
    pr.key(8, "Back")
    pr.wait(3500, "3.5 s later (the popup line is gone)")
    pr.done("setup save, recall")


def model_crc(m):
    return zlib.crc32(b"\xff" * CFG_FLASH_LEN, zlib.crc32(bytes(m.rd(m.board.BASE, CRC_SPAN))))


def keepset_address(build):
    for line in open(os.path.join(build, "patch.map"), encoding="utf-8", errors="replace"):
        mo = re.match(r"\s+0x([0-9a-f]{8,16})\s+keepset\s*$", line)
        if mo:
            return int(mo.group(1), 16)
    raise AssertionError("keepset is not in the map")


def start(path, disk, flag, names, hold=()):
    m = mk(path, boot=False, cache=False)
    if disk is not None:
        m.disk[:] = disk
    if flag:                              # the parameter page as the bootloader leaves it after an install
        slot = bytes(m.rd(m.board.BASE, CRC_SPAN))
        m.wr(m.board.PARAM_PAGE, struct.pack("<4I", zlib.crc32(slot), 1, 0, 0xFFFFFFFF) + bytes((7 * i + 1) & 0xFF for i in range(0x7F0)))
    seq = []
    for at, name in names.items():
        m.uc.hook_add(UC_HOOK_CODE, lambda uc, x, s, n: seq.append(n), name, begin=at, end=at)
    power_on(m, hold=hold)
    return m, seq


def sec_keep(a):
    say("keep: the first start after an install (the bootloader's mark in the parameter page)")
    build = os.path.dirname(os.path.dirname(os.path.abspath(a.p6)))
    r = T.FW_ROUTINES
    names = {T.KEEP_STOCK[1][0]: "load", T.KEEP_STOCK[5][0]: "RESET", T.FW_FLASH[0x0801C860]: "spi1",
             T.FW_FLASH[0x0802FEA4]: "crc", T.FW_FLASH[0x0804075C]: "save"}
    m = mk(a.p6)
    for cmd in (":HORizontal:SCALe 200us", ":CH1:SCALe 2V", ":CH2:DISPlay OFF", ":DECode THEme 2", ":ACQuire:DEPMem 8K"):
        m.scpi(cmd)
    m.irq(r[0x08047480])                  # fw_settings_save: 1:/system/table.bin
    disk = bytes(m.disk)
    saved = bytes(m.rd(m.t.SETTINGS, T.SETTINGS_N - 4))
    say(f"  drive made by patched C06's own power-off save: table.bin {'there' if b'TABLE   BIN' in disk else 'MISSING'}, "
        f"the {T.SETTINGS_N - 4:#x} settings bytes {'found in it' if saved in disk else 'NOT found'}")
    namesk = dict(names)
    namesk[keepset_address(build) & ~1] = "keepset"
    k, seq = start(a.p6, disk, True, namesk)
    q = [k.scpi(c).strip() for c in (":HORizontal:SCALe?", ":CH1:SCALe?", ":CH2:DISPlay?", ":ACQuire:DEPMem?")]
    param = struct.unpack("<3I", k.rd(k.board.PARAM_PAGE, 12))
    say(f"  patched C06, install mark set, that drive: start-up calls {seq}; settings {q}; theme {re.search(r'theme=(.)', k.scpi(':DECode?')).group(1)}; "
        f"parameter page crc {param[0]:#010x} (the firmware's own checksum would be {model_crc(k):#010x}), upgraded {param[1]}; "
        f"drive {'untouched' if bytes(k.disk) == disk else 'WRITTEN'}; USB byte {k.rd8(k.t.SETTINGS + k.t.USB_MODE_OFF)}")
    if seq != ["load", "keepset", "save", "spi1", "crc", "save"] or q != ["2e-04", "2e+00", "OFF", "8K"] or param[:2] != (model_crc(k), 0) or \
            bytes(k.disk) != disk:
        fail("keep: the settings were not kept as on a05")
    s, seq = start(a.s6, disk, True, names)
    q = [s.scpi(c).strip() for c in (":HORizontal:SCALe?", ":CH1:SCALe?", ":CH2:DISPlay?", ":ACQuire:DEPMem?")]
    say(f"  stock C06, the same mark and drive: start-up calls {seq}; settings {q} (the stock reset: defaults, the drive formatted: "
        f"table.bin {'still there' if b'TABLE   BIN' in bytes(s.disk) else 'gone'})")
    o, seq = start(a.p6, disk, False, namesk)
    q = [o.scpi(c).strip() for c in (":HORizontal:SCALe?", ":CH1:SCALe?")]
    say(f"  patched C06, no mark (an ordinary start), that drive: start-up calls {seq}; settings {q}")
    if "RESET" in seq or q != ["2e-04", "2e+00"]:
        fail("keep: an ordinary start did not keep the settings")
    c, seq = start(a.p6, disk, True, namesk, hold=(8,))
    say(f"  ... with Back held as well: start-up calls {seq}; state block {c.rd32(c.t.PATCH_STATE):#010x} (safe mode keeps the settings like any start)")
    m5 = mk(a.p5)
    m5.scpi(":HORizontal:SCALe 200us")
    m5.irq(0x08047480)
    x, seq = start(a.p6, bytes(m5.disk), True, namesk)
    say(f"  patched C06, install mark, a drive whose table.bin patched A05 saved: start-up calls {seq}; time base {x.scpi(':HORizontal:SCALe?').strip()} "
        f"(the stock load refuses the file (0x868 bytes, V6 loads 0x8A4): the stock reset)")
    if "RESET" not in seq or "keepset" in seq:
        fail("keep: a settings file of the other program was not refused by the stock load")


def sec_decode(a):
    say("decode: the scripts of this folder that lend recorded captures to the emulated sample FIFOs (so that the ARM code reads")
    say("  and decodes real records), run unchanged on both packages; their pictures compared, and what they print")
    here = os.path.dirname(os.path.abspath(__file__))
    for script in ("plog_shots.py", "details_shots.py", "pulse_shots.py", "lane_shots.py", "key_frames.py"):
        res = {}
        t_script = time.time() - 1
        for tag, package in (("a05", a.p5), ("c06", a.p6)):
            out = os.path.join(OUT, "decode_" + tag)
            os.makedirs(out, exist_ok=True)
            # (through c06_model_run.py: both programs as an HDS320S, so that a model's own ranges cannot differ)
            cmd = [sys.executable, "-B", os.path.join(here, "c06_model_run.py"), os.path.join(here, script), "--package", package] + \
                ([] if script == "key_frames.py" else ["--out", out])
            r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
            text = "\n".join(l for l in r.stdout.splitlines() if not l.startswith("wrote") and out not in l)
            res[tag] = (r.returncode, text, out, r.stderr[-300:] if r.returncode else "")
        (c5, t5, o5, e5), (c06, t11, o11, e11) = res["a05"], res["c06"]
        mine = sorted(f for f in os.listdir(o11) if f.endswith(".png") and os.path.exists(os.path.join(o5, f)) and
                      os.path.getmtime(os.path.join(o11, f)) > t_script)
        diff = []
        for f in mine:
            x, y = Image.open(os.path.join(o5, f)).convert("RGB"), Image.open(os.path.join(o11, f)).convert("RGB")
            w, h = x.size
            if x.size != y.size or x.crop((0, 0, w, h - 26)).tobytes() != y.crop((0, 0, w, h - 26)).tobytes():
                diff.append(f)
        up = lambda t: re.sub(r" up=\d+", " up=", t)     # (the uptime in ms: the two programs boot a few ms apart)
        l5, l11 = up(t5).splitlines(), up(t11).splitlines()
        tdiff = [(p, q) for p, q in zip(l5, l11) if p != q]
        say(f"  {script}: exit code a05 {c5}, c06 {c06}; {len(mine)} pictures, {len(diff)} differ {diff or ''}; "
            f"{len(l11)} lines printed, {len(tdiff)} differ" + (f" (lines: {len(l5)} / {len(l11)})" if len(l5) != len(l11) else ""))
        for p, q in tdiff[:4]:
            say(f"      a05: {p[:150]}")
            say(f"      c06: {q[:150]}")
        if e11:
            say(f"      c06 stderr: {e11}")
        if c06 != c5 or c06 or diff or tdiff:
            fail(f"decode: {script}: c06 is not a05's result")


def sec_update(a):
    say("update: `:DECode REBOOT` and `:DECode UPDATE 10` as far as the emulator goes (the bootloader is not emulated)")
    for path, label in ((a.p5, "patched A05"), (a.p6, "patched C06")):
        m = mk(path)
        try:
            m.scpi(":DECode REBOOT")
            m.wait_ms(1500)
            got = "no restart within 1.5 s"
        except FirmwareFault as e:
            got = f"{e.kind} (pc {e.pc:#x})"
        m = mk(path)
        param = m.board.PARAM_PAGE
        before = struct.unpack("<3I", m.rd(param, 12))
        mid, r = None, ""
        try:
            r = m.scpi(":DECode UPDATE 10")
            m.wait_ms(3000)
            mid = (struct.unpack("<3I", m.rd(param, 12)), m.rd8(m.t.SETTINGS + m.t.USB_MODE_OFF), b"TABLE   BIN" in bytes(m.disk))
            m.wait_ms(12000)
            end = "no restart within 15 s"
        except FirmwareFault as e:
            end = f"{e.kind} (pc {e.pc:#x}) at {m.ms} ms"
        say(f"  {label}: REBOOT -> {got}; UPDATE 10 -> reply {r.strip()[:60]!r}; 3 s later the parameter page is "
            f"{mid and tuple(hex(v) for v in mid[0])} (before: {tuple(hex(v) for v in before)}), USB byte {mid and mid[1]}, table.bin on the drive "
            f"{mid and mid[2]}; then {end}")
        if not got.startswith("bootloader") or not end.startswith("bootloader") or not mid or mid[0][2] != 1 or mid[1] != 0 or not mid[2]:
            fail(f"update: {label}: not armed / not restarted as expected")


class CircuitC06(Circuit):
    """bode_shots.Circuit with the sample rate index and the V/div read where C06 keeps them (tools/targets/c06.py
    FW_RAM: a05 0x20001BE8 -> 0x20001CE8, a05 0x20001C88 -> 0x20001D88: the channel records 0x100 higher)."""

    def make(self):
        m = self.m
        if m.t.name == "A05":
            return Circuit.make(self)
        real = m.rd

        def rd(at, n):
            return real({0x20001BE8: 0x20001CE8}.get(at, at if not 0x20001C88 <= at < 0x20001CF0 else at + 0x100), n)
        m.rd = rd
        try:
            Circuit.make(self)
        finally:
            del m.rd


def sec_stack(a):
    say("stack: how deep the stock stack goes in the emulator (paint, act, look), bytes below the initial stack pointer")
    say("  (the emulator delivers interrupts between passes and inside delay() only: on the scope they come on top anywhere)")
    rec = os.path.join(CAPTURES, "bus_rdm_1M_1.bin")

    def decode_capture(m):
        m.scpi(":ACQuire:DEPMem 8K")
        m.key(18, settle_ms=300)
        m.fpga.sample = Record(m.fpga, open(rec, "rb").read())
        m.scpi(":DECode RUN", settle_ms=400)
        m.fpga.sample = 0
        m.key(18, settle_ms=300)

    def hori_row(m, row):                 # the Horizontal list's "XY / FFT / Bode" row: right until it reads `row`
        list_key(m, 7)
        at = hori_value(m)[0]
        for _ in range(at):
            m.key(12, settle_ms=80)
        for _ in range(4):
            if hori_value(m)[1] == row:
                break
            m.key(14, settle_ms=300)
        m.key(8, settle_ms=400)

    def fft_screen(m):
        m.scpi(":CH2:DISPlay ON")
        hori_row(m, "FFT")
        m.wait_ms(1500)
        m.key(1, settle_ms=600)
        m.wait_ms(3000)
        m.key(1, settle_ms=600)
        m.key(2, settle_ms=400)
        m.key(3, settle_ms=500)
        m.key(3, settle_ms=400)
        m.key(8, settle_ms=500)

    def bode_screen(m):
        m.scpi(":CH2:DISPlay ON")
        hori_row(m, "Bode")
        m.wait_ms(1500)
        m.scpi(":DECode OPT 1 6 12")
        m.fpga.sample = CircuitC06(m)
        m.key(1, settle_ms=400)
        m.key(1, settle_ms=400)
        for _ in range(400):
            m.wait_ms(250)
            if "hunt=off" in m.scpi(":DECode?").splitlines()[0]:
                break
        m.fpga.sample = 0
        m.key(2, settle_ms=400)
        m.key(14, settle_ms=400)
        m.key(3, settle_ms=600)
        m.key(3, settle_ms=400)
        m.key(8, settle_ms=500)

    acts = [("idle, 2 s", lambda m: m.wait_ms(2000)),
            ("Auto key", lambda m: (m.key(16, settle_ms=250), m.wait_ms(3000))),
            ("Trigger list, arrows", lambda m: [m.key(k) for k in (17, 12, 14, 12, 14, 8)]),
            ("Save list: image (stopped)", lambda m: ([m.key(k) for k in (18, 10)], [m.key(12, settle_ms=60) for _ in range(3)], m.key(14, settle_ms=300), m.wait_ms(2500), m.key(8), m.key(18))),
            ("Save list: wave file", lambda m: ([m.key(k) for k in (18, 10)], [m.key(12, settle_ms=60) for _ in range(4)], m.key(14, settle_ms=300), m.wait_ms(2500), m.key(8), m.key(18))),
            (":DECode RUN (no signal)", lambda m: (m.scpi(":DECode RUN"), m.wait_ms(800))),
            (":DECode RUN, an RDM capture", decode_capture),
            ("multimeter and back", lambda m: [m.key(5, settle_ms=400) for _ in range(3)]),
            ("System list to About", lambda m: ([m.key(9)], [m.key(12) for _ in range(12)], m.key(14), m.wait_ms(500), m.key(8), m.key(8))),
            ("FFT screen, live, marker, Details", fft_screen),
            ("Bode screen, a sweep (made-up circuit)", bode_screen),
            ("OWON's FFT on, 2 s, off", lambda m: (stock_fft(m), m.wait_ms(2000), stock_fft(m, False))),
            ("OWON's Wave Calc on, 2 s", lambda m: (stock_wcalc(m), m.wait_ms(2000)))]
    cols = [("stock C06", a.s6, []), ("patched C06", a.p6, []), ("patched C06, strips", a.p6, [":DECode X 1"]),
            ("patched A05", a.p5, []), ("patched A05, strips", a.p5, [":DECode X 1"])]
    table = {}
    for name, path, setup in cols:
        m = mk(path)
        for cmd in setup:
            m.scpi(cmd)
        m.wait_ms(900)
        size = m.t.STACK_TOP - m.t.STACK_LO
        for label, fn in acts:
            if name == "stock C06" and label.startswith((":DECode", "Save list", "Trigger list", "System list", "FFT screen", "Bode")):
                continue                  # (our lists and commands: the stock program has other screens behind these keys)
            if name.startswith("patched A05") and label.startswith("OWON's"):
                continue
            snap = m.snapshot()
            m.paint_stack()
            try:
                fn(m)
                table[(label, name)] = m.stack_used()
            except FirmwareFault as e:
                table[(label, name)] = "FAULT"
                fail(f"stack: {name}, {label}: {e}")
            m.restore(snap)
        table[("size", name)] = size
    say(f"  {'':40}" + "".join(f"{n:>21}" for n, _, _ in cols))
    for label, _ in acts:
        say(f"  {label:40}" + "".join(f"{str(table.get((label, n), '-')):>21}" for n, _, _ in cols))
    worst = max(v for (l, n), v in table.items() if l != "size" and isinstance(v, int) and n.startswith("patched C06"))
    stock = max((v for (l, n), v in table.items() if l != "size" and isinstance(v, int) and n == "stock C06"), default=0)
    say(f"  the stack is taken as {table[('size', 'patched C06')]} bytes below {T.STACK_TOP:#x} (INFERRED, tools/targets/c06.py STACK_SIZE); "
        f"deepest seen: patched C06 {worst}, stock C06 {stock} -> margin {table[('size', 'patched C06')] - worst} bytes")
    if worst >= table[("size", "patched C06")]:
        fail("stack: the patched C06 reached the end of the stack")


def hori_value(m):
    """The Horizontal list's XY / plot row as `:DECode? R HORIZONTAL` gives it (index, value, the whole line)."""
    names = rows(m, "HORIZONTAL")
    for i, l in enumerate(names):
        f = l.split("|")                  # index | name | value [| grey]
        if len(f) >= 3 and f[1].startswith("XY"):
            return i, f[2].strip(), l
    return None, None, None


def sec_fftclash(a):
    say("fftclash: OWON's FFT / Wave Calc (settings +0x1E8 / +0x15A) against the patch's plot screen, plot row and hunts")
    m = mk(a.p6)
    m.scpi(":CH2:DISPlay ON")
    shot(m, "clash_00_booted.png")
    # 1. OWON's FFT first, then our row: refused
    stock_fft(m)
    m.wait_ms(1500)
    fft, wc = stock_plot(m)
    list_key(m, 7)
    at, v, line = hori_value(m)
    for _ in range(at):
        m.key(12, settle_ms=80)
    shot(m, "clash_01_stock_fft_hori_row.png")
    m.key(14, settle_ms=300)
    at2, v2, line2 = hori_value(m)
    shot(m, "clash_02_row_right_refused.png")
    m.key(8, settle_ms=400)
    say(f"  1. OWON's FFT on (+0x1E8 {fft}, +0x15A {wc}, reg 0x75 {m.fpga.w[0x75]}); the Horizontal list's row reads {line!r}; "
        f"right on it: {line2!r}")
    if fft != 1 or v != "Stock FFT" or v2 != "Stock FFT" or "FFT" == v2:
        fail("fftclash 1: the plot row did not say 'Stock FFT' and refuse while OWON's FFT is on")
    # 2. a hunt refused: `:DECode RUN` on a running scope starts a hunt; with OWON's FFT on it does not
    m.scpi(":DECode PROTO DMX")
    m.scpi(":DECode RUN", settle_ms=600)
    first = m.scpi(":DECode?").splitlines()[0]
    say(f"  2. `:DECode RUN` while OWON's FFT runs: {re.search(r' hunt=\S+', first).group(0).strip()}")
    if "hunt=off" not in first:
        fail("fftclash 2: a hunt started while OWON's FFT is on")
    # 3. OWON's FFT off: our FFT plot screen on, its live FFT running
    stock_fft(m, False)
    m.wait_ms(800)
    list_key(m, 7)
    at, v, line = hori_value(m)
    for _ in range(at):
        m.key(12, settle_ms=80)
    while hori_value(m)[1] != "FFT":
        m.key(14, settle_ms=300)
    m.key(8, settle_ms=500)
    m.wait_ms(1500)
    m.key(1, settle_ms=600)              # the plot's Run: the FFT of every capture until Stop
    m.wait_ms(2000)
    first = m.scpi(":DECode?").splitlines()[0]
    shot(m, "clash_03_our_fft_screen.png")
    say(f"  3. OWON's FFT off ({stock_plot(m)}); our FFT screen on and Run: {re.search(r' hunt=\S+', first).group(0).strip()}, "
        f"row {hori_value(m)[2]!r}")
    if "hunt=on" not in first:
        fail("fftclash 3: our FFT screen's Run did not start")
    # 4. a setup with OWON's FFT on recalled while our FFT screen runs: our screen and hunt stand down
    #    (the setup: saved on a second machine with OWON's FFT on, its drive copied over)
    w = mk(a.p6)
    stock_fft(w)
    w.key(10, settle_ms=300)
    srow, names = save_row(w, "save setup")
    for _ in range(srow):
        w.key(12, settle_ms=80)
    w.key(14, settle_ms=800)
    w.wait_ms(800)
    m.disk[:] = w.disk
    m._disk_copy = None
    m.key(10, settle_ms=300)              # the Save list over the FFT screen
    rrow = next(i for i, l in enumerate(rows(m, "SAVE")) if "ecall" in l)
    for _ in range(rrow):
        m.key(12, settle_ms=80)
    m.key(14, settle_ms=800)
    m.wait_ms(1500)
    first = m.scpi(":DECode?").splitlines()[0]
    shot(m, "clash_04_recalled_stock_fft.png")
    reads = []
    old = m.fpga.sample

    class Count:
        n = 0

        def __and__(self, mask):
            Count.n += 1
            return 0
    m.fpga.sample = Count()
    m.wait_ms(1000)
    m.fpga.sample = old
    say(f"  4. recalled a setup saved with OWON's FFT on, over our running FFT screen: +0x1E8 {m.rd8(FFT_ON)}, "
        f"{re.search(r' hunt=\S+', first).group(0).strip()}, row {hori_value(m)[1]!r}, FIFO reads in 1 s {Count.n} (OWON's task)")
    if m.rd8(FFT_ON) != 1 or "hunt=off" not in first or hori_value(m)[1] != "Stock FFT":
        fail("fftclash 4: our FFT screen / hunt did not stand down when a recalled setup turned OWON's FFT on")
    # 5. OWON's FFT off again with its own key (Menus = Stock, Measure, F3, F1): our screen comes back at once (its mode
    #    was kept, as after XY); looked at before any other key (the next Back is our screen's: it closes it)
    menus(m, 1)
    for k in (15, 3):
        m.key(k, settle_ms=300)
    m.key(1, settle_ms=800)
    m.wait_ms(1500)
    first = m.scpi(":DECode?").splitlines()[0]
    shot(m, "clash_05_stock_fft_off_ours_back.png")
    say(f"  5. OWON's FFT off again with its F1: +0x1E8 {m.rd8(FFT_ON)}, row {hori_value(m)[1]!r}, reg 0x75 {m.fpga.w[0x75]}, "
        f"{re.search(r' hunt=\S+', first).group(0).strip()} (the hunt that stood down stays off: Run starts it again)")
    if m.rd8(FFT_ON) or hori_value(m)[1] != "FFT":
        fail("fftclash 5: our FFT screen is not back after OWON's FFT went off")
    m.key(8, settle_ms=500)               # Back: our plot off
    menus(m, 0)
    # 6. Wave Calc: the same refusal (a machine of its own: the one above has the stock Measure menu on the FFT page)
    m = mk(a.p6)
    stock_wcalc(m)
    m.wait_ms(1000)
    m.scpi(":DECode RUN", settle_ms=600)
    first = m.scpi(":DECode?").splitlines()[0]
    say(f"  6. Wave Calc on (+0x15A {m.rd8(WCALC_ON)}): row {hori_value(m)[1]!r}, `:DECode RUN` -> {re.search(r' hunt=\S+', first).group(0).strip()}")
    shot(m, "clash_06_wave_calc.png")
    if not m.rd8(WCALC_ON) or hori_value(m)[1] != "Wave Calc" or "hunt=off" not in first:
        fail("fftclash 6: Wave Calc on: the row or the hunt did not stand down")
    # 7. the leftover Measure variant: OWON's FFT page left as menu 2's variant, then our Measure list's cursor rows and arrows
    for path, label in ((a.s6, "stock C06"), (a.p6, "patched C06")):
        c = mk(path)
        menus(c, 1)
        c.key(15, settle_ms=300)
        c.key(3, settle_ms=400)           # the FFT page: variant 2 (OWON's FFT stays off)
        c.key(8, settle_ms=300)
        c.key(8, settle_ms=300)
        var = c.rd8(MENU_VARIANT2)
        if path == a.p6:
            menus(c, 0)
            c.key(15, settle_ms=300)      # our Measure list: Cursor type -> Time (the row's right steps the type)
            lines = rows(c, "MEASURE")
            ctype = next(i for i, l in enumerate(lines) if l.split("|")[1] == "Cursor")
            for _ in range(ctype):
                c.key(12, settle_ms=80)
            for _ in range(4):
                if rows(c, "MEASURE")[ctype].split("|")[2] == "Time":
                    break
                c.key(14, settle_ms=200)
            c.key(8, settle_ms=300)
        else:
            c.key(15, settle_ms=300)
            c.key(2, settle_ms=300)       # stock: the Cursor key
            c.key(8, settle_ms=300)
        before = (c.rd(addr(c, 0x20002520), 16), c.rd(FFT_ON + 4, 0x14), c.fpga.w[0x75])
        for k in (14, 14, 13, 11):
            c.key(k, settle_ms=200)
        after = (c.rd(addr(c, 0x20002520), 16), c.rd(FFT_ON + 4, 0x14), c.fpga.w[0x75])
        shot(c, f"clash_07_variant_{label.split()[0]}.png")
        say(f"  7. {label}: menu 2 variant {var} (2 = OWON's FFT page) then cursors on, arrows: cursor times "
            f"{'moved' if before[0] != after[0] else 'NOT moved'}, OWON's FFT parameters (+0x1EC..+0x1FF) "
            f"{'changed' if before[1] != after[1] else 'unchanged'}, reg 0x75 {before[2]} -> {after[2]}, variant now {c.rd8(MENU_VARIANT2)}")
        if before[0] == after[0]:
            fail(f"fftclash 7: {label}: the cursors did not move after a visit to OWON's FFT page")


def patch_ranges(path):
    """The code regions of the patch in this build (tools/targets/c06.py REGIONS)."""
    return [(lo, hi) for _, _, lo, hi in T.REGIONS]


def symbols(build):
    """{name: (address, size)} of the patch's RAM objects (patch.elf, nm -S)."""
    import build_patch
    out = {}
    for line in subprocess.run([build_patch.tool("nm"), "-S", os.path.join(build, "patch.elf")], capture_output=True, text=True).stdout.splitlines():
        f = line.split()
        if len(f) == 4 and f[2] in "bBdD":
            out[f[3]] = (int(f[0], 16), int(f[1], 16))
    return out


class Watch:
    """Write watchpoints on [lo, hi) ranges: every write whose pc is outside the patch's code, with the context (inside
    an interrupt the emulator delivers, before main, a return address of the patch's code on the stack)."""

    def __init__(self, m, ranges, code, own=None):
        self.m, self.code, self.own = m, code, own
        self.hits, self.n, self.irq_depth, self.in_main = {}, 0, 0, False
        self.hooks = [m.uc.hook_add(UC_HOOK_MEM_WRITE, self.on_write, begin=lo, end=hi - 1) for lo, hi in ranges]
        self.hooks.append(m.uc.hook_add(UC_HOOK_CODE, self.on_main, begin=m.t.MAIN_LOOP, end=m.t.MAIN_LOOP))
        orig_irq, orig_ticks = m.irq, m._ticks

        def irq(handler, args=()):
            self.irq_depth += 1
            try:
                return orig_irq(handler, args)
            finally:
                self.irq_depth -= 1

        def ticks(n):
            self.irq_depth += 1
            try:
                return orig_ticks(n)
            finally:
                self.irq_depth -= 1
        m.irq, m._ticks = irq, ticks
        m.uc.ctl_flush_tb()

    def on_main(self, uc, address, size, _):
        self.in_main = True

    def in_code(self, a):
        return any(lo <= a < hi for lo, hi in self.code)

    def on_write(self, uc, access, address, size, value, _):
        pc = uc.reg_read(A.UC_ARM_REG_PC)
        if self.in_code(pc):
            return
        if self.own is not None and not self.own():
            return
        self.n += 1
        key = (pc, "irq" if self.irq_depth else "main loop" if self.in_main else "before main")
        h = self.hits.setdefault(key, {"n": 0, "lo": address, "hi": address + size, "patch_on_stack": None, "lr": uc.reg_read(A.UC_ARM_REG_LR)})
        h["n"] += 1
        h["lo"], h["hi"] = min(h["lo"], address), max(h["hi"], address + size)
        if h["patch_on_stack"] is None:
            h["patch_on_stack"] = [hex(ra) for _, ra in self.m.backtrace(24) if self.in_code(ra)][:3]

    def close(self):
        for h in self.hooks:
            self.m.uc.hook_del(h)
        del self.m.irq, self.m._ticks
        self.m.uc.ctl_flush_tb()


def sec_ram2(a):
    say(f"ram2: write watchpoints on RAM2 + SCPI_SPARE {T.RAM2[2]:#x}..{T.SCPI_SPARE[1]:#x} and the {T.RAM[3] - T.RAM[2]} bytes above the "
        f"stack, for code outside")
    say("  the patch (stock code), from the reset vector on; then with strips on, the freed area of the framebuffer while ours")
    build = os.path.dirname(os.path.dirname(os.path.abspath(a.p6)))
    syms = symbols(build)
    code = patch_ranges(a.p6)
    lo, hi = T.RAM2[2], T.SCPI_SPARE[1]
    m = mk(a.p6, boot=False, cache=False)
    w = Watch(m, [(lo, hi), (T.RAM[2], T.RAM[3])], code)
    m.boot(12000, cache=False)
    english(m)
    steps = []

    def step(label, fn):
        n0 = w.n
        try:
            fn()
        except FirmwareFault as e:
            fail(f"ram2: {label}: {e}")
        steps.append((label, w.n - n0))

    keys = lambda *ks: (lambda: [m.key(k, settle_ms=300) for k in ks])
    step("boot to 12 s", lambda: None)
    step("lists: Trigger, CH, Hori, Measure, Save, System (open, arrows, Back)", keys(17, 12, 14, 8, 6, 12, 14, 8, 7, 12, 14, 8, 15, 12, 14, 8, 8, 10, 12, 8, 9, 12, 12, 8))
    step("Menus = Stock: Save, F4 (Decode menu), Back; Trigger F1; CH F2; Measure F1 F2", lambda: (menus(m, 1), keys(10, 4, 8, 8, 17, 1, 8, 6, 2, 8, 8, 15, 1, 2, 8, 8)(), menus(m, 0)))
    step("OWON's FFT on, 3 s, off", lambda: (stock_fft(m), m.wait_ms(3000), stock_fft(m, False)))
    step("Wave Calc on, 3 s", lambda: (stock_wcalc(m), m.wait_ms(3000)))
    step("Save list: save setup, recall setup", lambda: (m.key(10, settle_ms=300), [m.key(12, settle_ms=80) for _ in range(save_row(m, "save setup")[0])],
                                                        m.key(14, settle_ms=800), m.wait_ms(800), m.key(10, settle_ms=300),
                                                        [m.key(12, settle_ms=80) for _ in range(next(i for i, l in enumerate(rows(m, "SAVE")) if "ecall" in l))],
                                                        m.key(14, settle_ms=800), m.wait_ms(800), m.key(8)))
    step("Save list: image, wave file (stopped)", lambda: (m.key(18), m.key(10), [m.key(12, settle_ms=60) for _ in range(3)], m.key(14, settle_ms=300), m.wait_ms(2500),
                                                          m.key(10), [m.key(12, settle_ms=60) for _ in range(4)], m.key(14, settle_ms=300), m.wait_ms(2500), m.key(8), m.key(18)))
    step("a decode of an RDM capture, :DECode?, :MEMory?, :SNAP?", lambda: (m.key(18, settle_ms=300), setattr(m.fpga, "sample", Record(m.fpga, open(os.path.join(CAPTURES, "bus_rdm_1M_1.bin"), "rb").read())),
                                                                          m.scpi(":DECode RUN", settle_ms=400), setattr(m.fpga, "sample", 0), m.scpi(":DECode?"),
                                                                          m.scpi(":MEMory?"), m.scpi(":SNAP?"), m.key(18, settle_ms=300)))
    step("*IDN? and stock queries", lambda: [m.scpi(c) for c in ("*IDN?", ":CH1:SCALe?", ":HORizontal:SCALe?", ":TRIGger:STATus?", ":MEASurement:CH1:MAX?")])
    step("Auto", lambda: (m.key(16, settle_ms=300), m.wait_ms(3000)))
    step("multimeter: keys; generator: keys; scope", keys(5, 12, 14, 1, 2, 3, 4, 8, 5, 1, 14, 4, 8, 5))
    step("FFT screen (ours), Run 2 s, Back", lambda: (m.scpi(":DECode MENU 0"), list_key(m, 7),
                                                     [m.key(12, settle_ms=80) for _ in range(hori_value(m)[0])],
                                                     [m.key(14, settle_ms=300) for _ in range(2) if hori_value(m)[1] != "FFT"],
                                                     m.key(8, settle_ms=400), m.key(1, settle_ms=500), m.wait_ms(2000), m.key(1, settle_ms=400), m.key(8, settle_ms=400)))
    w.close()
    say(f"  {m.ms} ms of firmware time, {m.passes} passes; writes by code outside the patch per step:")
    for label, n in steps:
        say(f"    {n:7}  {label}")
    owner = lambda a_: next((f"{n}+{a_ - s:#x}" for n, (s, z) in syms.items() if s <= a_ < s + max(z, 1)), "?")
    say(f"  every place (pc) that wrote, with the context:")
    bad = []
    for (pc, ctx), h in sorted(w.hits.items(), key=lambda kv: kv[0]):
        why = "the C library's zero fill before main" if ctx == "before main" else ""
        if ctx == "main loop" and h["patch_on_stack"]:
            why = "called by the patch (a return address of its code on the stack)"
        say(f"    pc {pc:#010x} ({ctx}): {h['n']} writes {h['lo']:#x}..{h['hi']:#x} into {owner(h['lo'])} .. {owner(h['hi'] - 1)}; "
            f"lr {h['lr']:#x}; patch frames {h['patch_on_stack'] or '-'}  {why}")
        if not why:
            bad.append(pc)
    if bad:
        fail(f"ram2: stock code wrote RAM2 / above the stack on its own: pcs {[hex(p) for p in bad]}")
    else:
        say("  no write by stock code on its own (only the zero fill before main, and stock routines the patch called with its own buffers)")
    # the freed area while strips own it
    say(f"  strips on: the freed area FB + 9600 .. FB + 38400 ({STRIP_HASH:#x}..{T.FW_RAM[0x20002BD2] + 38400:#x}) while the patch "
        f"owns it (strip_st & 1)")
    m = mk(a.p6)
    st_at = syms["strip_st"][0]
    fb = m.t.FB
    w = Watch(m, [(STRIP_HASH, fb + 38400)], code, own=lambda: m.rd8(st_at) & 1)
    steps = []
    step("strips on (`:DECode X 1`), 3 s", lambda: (m.scpi(":DECode X 1"), m.wait_ms(3000)))
    step("lists: Trigger, CH, Hori, Measure, Save, System", keys(17, 12, 14, 8, 6, 12, 14, 8, 7, 12, 14, 8, 15, 12, 14, 8, 8, 10, 12, 8, 9, 12, 12, 8))
    step("OWON's FFT on, 3 s, Trigger list, off", lambda: (stock_fft(m), m.wait_ms(3000), keys(17, 12, 8)(), stock_fft(m, False), m.wait_ms(1000)))
    step("Wave Calc on, 3 s", lambda: (stock_wcalc(m), m.wait_ms(3000)))
    step("Save list: save setup, recall setup", lambda: (m.key(10, settle_ms=300), [m.key(12, settle_ms=80) for _ in range(save_row(m, "save setup")[0])],
                                                        m.key(14, settle_ms=800), m.wait_ms(800), m.key(10, settle_ms=300),
                                                        [m.key(12, settle_ms=80) for _ in range(next(i for i, l in enumerate(rows(m, "SAVE")) if "ecall" in l))],
                                                        m.key(14, settle_ms=800), m.wait_ms(800), m.key(8)))
    step("Save list: image, wave file (stopped)", lambda: (m.key(18), m.key(10), [m.key(12, settle_ms=60) for _ in range(3)], m.key(14, settle_ms=300), m.wait_ms(2500),
                                                          m.key(10), [m.key(12, settle_ms=60) for _ in range(4)], m.key(14, settle_ms=300), m.wait_ms(2500), m.key(8), m.key(18)))
    step("Auto, 3 s", lambda: (m.key(16, settle_ms=300), m.wait_ms(3000)))
    w.close()
    st = re.search(r" st=(\S+)", m.scpi(":DECode?")).group(1)
    say(f"  strips: st= {st}; writes by code outside the patch while the area was ours, per step:")
    for label, n in steps:
        say(f"    {n:7}  {label}")
    for (pc, ctx), h in sorted(w.hits.items(), key=lambda kv: kv[0]):
        say(f"    pc {pc:#010x} ({ctx}): {h['n']} writes {h['lo']:#x}..{h['hi']:#x}; lr {h['lr']:#x}; patch frames {h['patch_on_stack'] or '-'}")
    if w.hits:
        fail(f"ram2: stock code wrote the freed area while strips owned it: {[hex(p) for p, _ in w.hits]}")


def code_symbols(build):
    """[(address, size, name)] of the patch's functions (patch.elf, nm -S), by address."""
    import build_patch
    out = []
    for line in subprocess.run([build_patch.tool("nm"), "-S", "-n", os.path.join(build, "patch.elf")], capture_output=True, text=True).stdout.splitlines():
        f = line.split()
        if len(f) == 4 and f[2] in "tT":
            out.append((int(f[0], 16) & ~1, int(f[1], 16), f[3]))
    return out


def fn_at(syms, a):
    for lo, n, name in syms:
        if lo <= a < lo + max(n, 2):
            return name
    return f"?{a:#x}"


def disk_files(m):
    """The 8.3 names in the emulated drive's directory entries (a byte scan of the image: names only)."""
    d = bytes(m.disk)
    return {d[i:i + 11].decode("latin-1") for i in range(0, len(d) - 32, 32)
            if 0x20 < d[i] < 0x7F and d[i + 11] in (0x20, 0x21, 0x01) and all(0x20 <= c < 0x7F for c in d[i:i + 11])}


def to_meter(m):
    while m.mode != 2:
        m.key(5, settle_ms=800)


def sec_meter(a):
    say("meter: on c06 multimeter mode is OWON's alone (fw/meter.c, sensor.c, keypad.c are not built for it): patched C06 beside")
    say("  stock C06. (The emulator has no model of V6's meter chip: the screen shows its labels and no reading; c06_tools_port.md 3.7)")
    build = os.path.dirname(os.path.dirname(os.path.abspath(a.p6)))
    s6, p6 = mk(a.s6), mk(a.p6)
    pr = Pair("meter", s6, p6, ["stock C06", "patched C06"])
    pr.do(to_meter, "Mode: multimeter")
    for label, k in [("down", 12), ("right", 14), ("up", 11), ("left", 13), ("F1", 1), ("F1 again", 1), ("F2", 2), ("F2 again", 2),
                     ("F3", 3), ("F3 again", 3), ("F4", 4), ("F4 again", 4), ("Save (short)", 10), ("Run/Stop", 18), ("Run/Stop", 18),
                     ("Trigger", 17), ("Measure", 15), ("CH", 6), ("Hori", 7), ("Auto", 16), ("Back", 8), ("Back", 8)]:
        pr.key(k, f"meter: {label}", settle=300)
    pr.wait(3000, "meter: 3 s")
    pr.do(lambda m: m.scpi(":PRACTISE:KEYSET 1"), "meter: :PRACTISE:KEYSET 1 (a remote F1)")
    pr.done("multimeter mode, every key but System and Mode, against stock C06")
    # System: OWON's System menu on stock C06; our System list over OWON's screen on patched C06 (as on A05 with Meter
    # screen = Stock). Pictures kept, not compared; then Back on both: OWON's meter menu again, compared.
    ps = Pair("meter_system", s6, p6, ["stock C06: OWON's System menu", "patched C06: our System list"], expected=lambda label: "System" in label)
    ps.key(9, "System (differs by design)", settle=500)
    sysrows = rows(p6, "SYSTEM")
    meter_row = next(l for l in sysrows if l.split("|")[1] == "Meter screen")
    svc = next(i for i, l in enumerate(sysrows) if l.split("|")[1] == "Service")
    say(f"    our System list in multimeter mode: {len(sysrows)} rows; Meter screen row {meter_row!r}")
    if meter_row.split("|")[2:] != ["Stock", "grey"]:
        fail(f"meter: the Meter screen row is not 'Stock', greyed: {meter_row!r}")
    set_meter = addr(p6, 0x20001E4F)
    before = p6.rd8(set_meter)
    for _ in range(next(i for i, l in enumerate(sysrows) if l.split("|")[1] == "Meter screen")):
        p6.key(12, settle_ms=80)
    p6.key(14, settle_ms=300)
    p6.key(13, settle_ms=300)
    say(f"    right and left on it: our spare settings byte +0x207 (FW_SET_METER) {before:#04x} -> {p6.rd8(set_meter):#04x} (unchanged expected)")
    if p6.rd8(set_meter) != before:
        fail("meter: the Meter screen row changed FW_SET_METER on c06")
    shot(p6, "meter_system_list.png")
    for _ in range(10 - svc):
        p6.key(11, settle_ms=80)
    p6.key(14, settle_ms=300)
    shot(p6, "meter_system_service.png")
    say("    Service: right -> the SERVICE list, every row greyed in multimeter mode (scope mode only, as on A05; `:DECode? R` does "
        "not offer that list: picture meter_system_service.png); Back -> the System list again")
    p6.key(8, settle_ms=300)
    ps.key(8, "Back: OWON's meter menu again", settle=500)
    ps.wait(1500, "1.5 s later")
    menu_cur = addr(p6, 0x2000C76C)
    say(f"    after Back: current menu stock {s6.rd8(menu_cur)}, patched {p6.rd8(menu_cur)} (7 = the multimeter's)")
    # the list's Menu time: our list closes and OWON's meter menu comes back (decode_task: fw_dmm_key(KEY_BACK))
    p6.key(9, settle_ms=500)
    t_open = p6.ms
    p6.wait_ms(14000)
    shot(p6, "meter_system_timed_out.png")
    say(f"    our System list left open 14 s (Menu time 10 s): current menu {p6.rd8(menu_cur)}, mode {p6.mode}, patch set up {p6.patch_ready}")
    if p6.rd8(menu_cur) != 7 or p6.mode != 2:
        fail("meter: after its Menu time our System list did not give the multimeter's menu back")
    ps.done("System in multimeter mode")
    # a fuzz in multimeter mode, patched against stock: every panel key but Mode and System (Mode leaves the mode; System is
    # ours). No remote keys here: one that arrives while a stock confirmation waits is the next check's.
    s6, p6 = mk(a.s6), mk(a.p6)
    pf = Pair("meter_fuzz", s6, p6, ["stock C06", "patched C06"])
    pf.do(to_meter, "Mode: multimeter", compare=False)
    rng = random.Random(31)
    keys = [1, 2, 3, 4, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16, 17, 18]
    for step in range(a.steps):
        k = rng.choice(keys)
        pf.key(k, f"step {step}: key {k} ({F.KEY_NAMES[k]})", settle=200)
        if step % 25 == 24:
            pf.wait(3200, f"step {step}: 3.2 s without a key")
    say(f"  fuzz: modes stock {s6.mode} / patched {p6.mode}")
    pf.done(f"{a.steps} random panel keys in multimeter mode, against stock C06")
    # A remote key (`:PRACTISE:KEYSET`) while a stock confirmation waits (the meter's "Press <F2> to execute"): the stock key
    # task leaves it in its byte, and from then on it takes the place of every panel key, which the confirmation drops
    # (V6's key task is a08's); the patch takes a remote key that has outlived a key-task pass out (decode_ui.c key_turn, in
    # every mode, as a05's key task does with every remote key). By design, the one difference of multimeter mode.
    res = {}
    for name, path in (("stock C06", a.s6), ("patched C06", a.p6)):
        c = mk(path)
        to_meter(c)
        c.key(1, settle_ms=300)
        c.key(2, settle_ms=400)                   # Current: "Please make sure to connect correctly / Press <F2> to execute"
        conf = c.rd8(addr(c, 0x200004F2))
        c.inject_key(6, via="keyset")
        c.wait_ms(400)
        remote = c.rd8(T.FW_RAM[0x20000500])
        c.key(2, settle_ms=600)                   # the panel's F2: confirms?
        res[name] = (conf, remote, c.rd8(addr(c, 0x200004F2)), c.rd8(T.FW_RAM[0x20000500]))
        shot(c, f"meter_confirm_remote_{name.split()[0]}.png")
        say(f"  {name}: F2 Current -> confirmation byte {conf:#04x}; `:PRACTISE:KEYSET 6` -> remote byte {remote} 0.4 s later; then the "
            f"panel's F2: confirmation {res[name][2]:#04x}, remote byte {res[name][3]} (picture meter_confirm_remote_{name.split()[0]}.png)")
    if not (res["stock C06"][2] & 1 and res["patched C06"][2] == 0 and res["patched C06"][1] == 0):
        fail("meter: a remote key during a stock confirmation: not stock's lock-up / the patch's way out as expected")
    # what of ours runs in multimeter mode: every basic block in the patch's regions, by function
    m = mk(a.p6)
    m.scpi(":DECode LOG ON")
    to_meter(m)
    syms = code_symbols(build)
    blocks = {}

    def on_block(uc, address, size, _):           # (counted by address here, named afterwards: set_pixel's copy runs per pixel)
        blocks[address] = blocks.get(address, 0) + 1
    hooks = [m.uc.hook_add(__import__("unicorn").UC_HOOK_BLOCK, on_block, begin=lo, end=hi - 1) for lo, hi in patch_ranges(a.p6)]
    m.uc.ctl_flush_tb()
    for k in (12, 14, 1, 2, 3, 4, 10, 18, 18, 8):
        m.key(k, settle_ms=300)
    m.inject_key(1, via="keyset")
    rep_m = m.scpi(":DECode? M").strip()
    m.wait_ms(5000)
    for h in hooks:
        m.uc.hook_del(h)
    m.uc.ctl_flush_tb()
    seen = {}
    for at, n in blocks.items():
        name = fn_at(syms, at)
        seen[name] = seen.get(name, 0) + n
    say(f"  routines of ours that ran in 8 s of multimeter mode (keys, a remote key, :DECode? M, Log on): {len(seen)} (basic blocks run)")
    say("    " + ", ".join(f"{n} {c}" for n, c in sorted(seen.items(), key=lambda kv: -kv[1])))
    files = disk_files(m)
    say(f"  :DECode? M there: {rep_m!r}; files on the drive after it: {sorted(f.strip() for f in files)}")
    if "DMM     TXT" in files or "log=" in rep_m or rep_m.splitlines()[0] != "# dmm off mode=2 meter=stock":
        fail("meter: a log of the multimeter was written, or :DECode? M is not 'off mode=2 meter=stock'")
    # the commands and rows that are off on c06
    m = mk(a.p6)
    out = {c: m.scpi(c).strip() for c in (":DECode? M", ":DECode? C", ":DECode? S")}
    m.scpi(":DECode SENsor KIND TC")
    m.scpi(":DECode SENsor SCOPE ON")
    m.wait_ms(6000)
    files = disk_files(m)
    say(f"  :DECode? M in scope mode: {out[':DECode? M']!r}")
    say(f"  :DECode? C: {out[':DECode? C'].splitlines()[0]!r}")
    say(f"  :DECode? S: {out[':DECode? S'].splitlines()[0][:70]!r}... (no sensor line on c06: the decode report)")
    say(f"  :DECode SENsor KIND TC / SCOPE ON, 6 s later: files on the drive {sorted(f.strip() for f in files)} (no METER.TXT expected)")
    if "METER   TXT" in files or "sensors" in out[":DECode? C"] or "meter," in out[":DECode? C"] or out[":DECode? S"].startswith("# sensor"):
        fail("meter: a sensor / meter feature answered on c06")
    m.key(15, settle_ms=400)
    before = m.screenshot().indices
    mrows = rows(m, "MEASURE")
    m.key(14, settle_ms=400)
    after = m.screenshot().indices
    shot(m, "meter_measure_row_refused.png")
    say(f"  Measure list row 0 {mrows[0]!r}; right on it: the picture {'unchanged' if before == after else 'CHANGED'} (refused: no MULTIMETER list)")
    if before != after or mrows[0] != "0|Multimeter|n/a|grey":
        fail("meter: the Multimeter row is not greyed n/a, or its right did something")
    m.key(8, settle_ms=300)


def sec_tail(a):
    lo, hi = next((x, y) for n, _, x, y in T.REGIONS if n == T.TAIL)
    say(f"tail: the end of the slot {lo:#x}..{hi:#x} ({T.TAIL}; its erase by the HDS320S bootloader is not known: tools/targets/c06.py SLOT_END)")
    build = os.path.dirname(os.path.dirname(os.path.abspath(a.p6)))
    syms = code_symbols(build)
    in_tail = sorted({n for x, z, n in syms if lo <= x < hi})
    say(f"  functions of ours in it ({len(in_tail)}): {', '.join(in_tail)}")

    class Seen:
        def __init__(self, m):
            self.m, self.n, self.first, self.names = m, 0, None, {}
            self.h = m.uc.hook_add(UC_HOOK_CODE, self.on, begin=lo, end=hi - 1)
            m.uc.ctl_flush_tb()

        def on(self, uc, address, size, _):
            self.n += 1
            if self.first is None:
                self.first = (self.m.ms, self.m.rd32(self.m.t.PATCH_STATE), fn_at(syms, address))

    # 1. an ordinary start from the reset vector: nothing of the tail before the patch has set itself up (10 s)
    m = mk(a.p6, boot=False, cache=False)
    sn = Seen(m)
    power_on(m, until=16000)
    english(m)
    say(f"  1. an ordinary start, 16 s: first instruction in the tail at {sn.first and sn.first[0]} ms, the state block then "
        f"{sn.first and hex(sn.first[1])}, in {sn.first and sn.first[2]}; {sn.n} instructions there in all")
    if sn.first is None or sn.first[0] < 500 or sn.first[1] != 0xDEC0DE09:      # (500 ms: decode_ui.c SAFE_MIN_MS; 10 s until step 65)
        fail("tail: an instruction in the tail ran before the patch had set itself up")
    # 2. safe mode: Back held at power-on, then 72 keys, commands, the safe-mode update: nothing of the tail at all
    m = mk(a.p6, boot=False, cache=False)
    sn = Seen(m)
    power_on(m, hold=(8,), hold_ms=4000, until=14000)
    english(m)
    rng = random.Random(5)
    for step in range(72):
        k = 5 if step % 9 == 0 else rng.choice([17, 6, 7, 15, 10, 1, 2, 3, 4, 11, 12, 13, 14, 8, 18, 16, 9])
        m.key(k, settle_ms=250 if k in (5, 16) else 120)
    while m.mode != 0:
        m.key(5, settle_ms=400)
    replies = [m.scpi(c).strip()[:40] for c in ("*IDN?", ":DECode?")]
    end = "no restart"
    try:
        m.scpi(":DECode UPDATE 3")               # (at least 10 s: decode_ui.c update_delay)
        m.wait_ms(14000)
    except FirmwareFault as e:
        end = f"{e.kind} at {m.ms} ms"
    say(f"  2. safe mode (Back held): 72 keys, {replies}, `:DECode UPDATE 3` -> {end}; instructions in the tail: {sn.n}")
    if sn.n or not end.startswith("bootloader"):
        fail("tail: tail code ran in safe mode, or the safe-mode update did not reach the bootloader")
    # 3. the tail as an unknown bootloader might leave it (erased: 0xFF; or old bytes: a pattern), safe mode and normal start
    base = load_image(a.p6)
    for what, fill in (("erased (0xFF)", lambda n: b"\xff" * n), ("other bytes (a pattern)", lambda n: random.Random(3).randbytes(n))):
        data = bytearray(base.data)
        data[lo - base.base:hi - base.base] = fill(hi - lo)
        img = F.Image(bytes(data), "tail " + what)
        img.check()
        m = Machine(img, model=MODEL, version=VERSION, serial=SERIAL, log=LOG, boot=False, cache=False)
        power_on(m, hold=(8,), hold_ms=4000, until=14000)
        english(m)
        ok_safe = m.rd32(m.t.PATCH_STATE) == MAGIC_SAFE and m.scpi("*IDN?").strip() == "OWON,HDS320S,00000000,V6.1.0"
        for k in (17, 6, 7, 15, 10, 9, 8, 5, 5, 5, 16):
            m.key(k, settle_ms=250)
        try:
            m.scpi(":DECode UPDATE 3")           # (at least 10 s: decode_ui.c update_delay)
            m.wait_ms(14000)
            end = "no restart"
        except FirmwareFault as e:
            end = f"{e.kind}"
        say(f"  3. tail {what}: switched on with Back held: safe mode {ok_safe}, 11 keys, `:DECode UPDATE 3` -> {end}")
        if not ok_safe or not end.startswith("bootloader"):
            fail(f"tail: with the tail {what}, safe mode or its update did not work")
        m = Machine(img, model=MODEL, version=VERSION, serial=SERIAL, log=LOG, boot=False, cache=False)
        try:
            power_on(m, until=12000)
            m.wait_ms(4000)
            got = f"no fault in 16 s; patch set up {m.patch_ready}"
        except (FirmwareFault, RuntimeError) as e:
            got = f"{getattr(e, 'kind', type(e).__name__)} at {m.ms} ms (pc {getattr(e, 'pc', 0):#x})"
        say(f"     the same, switched on without Back: {got} (expected: a fault once the patch sets itself up at 10 s; then Back "
            f"held at power-on is the way back)")


SECTIONS = {"boot": sec_boot, "safe": sec_safe, "walk": sec_walk, "stockmenus": sec_stockmenus, "fuzz": sec_fuzz, "strips": sec_strips,
            "probe": sec_probe, "keys": sec_keys, "files": sec_files, "keep": sec_keep, "decode": sec_decode, "update": sec_update,
            "stack": sec_stack, "fftclash": sec_fftclash, "ram2": sec_ram2, "meter": sec_meter, "tail": sec_tail}


def main():
    global OUT, CACHE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sections", nargs="*", help="which sections (default: all): " + " ".join(SECTIONS))
    ap.add_argument("--p6", default=os.path.join(ROOT, "fw", "build_c06", "usb", "Scope.upp"))
    ap.add_argument("--p5", default=os.path.join(ROOT, "analysis", "firmware_compare", "c06_emu", "port_ref", "ref_a05", "usb", "Scope.upp"))
    ap.add_argument("--s6", default=os.path.join(ROOT, "owon_firmwares", "Scope_HDS200_V6.1.0", "Scope.upp"))
    ap.add_argument("--out", default=os.path.join(ROOT, "analysis", "firmware_compare", "c06_emu", "patched"))
    ap.add_argument("--steps", type=int, default=150, help="keys per fuzz run")
    ap.add_argument("--no-cache", action="store_true", help="boot every machine from the reset vector")
    a = ap.parse_args()
    CACHE = not a.no_cache
    OUT = a.out
    os.makedirs(OUT, exist_ok=True)
    say(f"packages ({'no boot cache' if a.no_cache else 'booted states from tools/emu/.cache where there is one'}):")
    ids = {}
    for flag, path in (("--p5", a.p5), ("--p6", a.p6), ("--s6", a.s6)):
        im = load_image(path)
        ids[flag] = im.build_id()
        say(f"  {flag} {os.path.relpath(path, ROOT)}: build {ids[flag]}, sha256 {im.sha256[:16]}, program {im.target.name}")
    if ids["--p5"] != ids["--p6"]:
        fail(f"packages: --p5 is build {ids['--p5']}, --p6 build {ids['--p6']}: not built from the same sources")
    say()
    for name in a.sections or list(SECTIONS):
        t0 = time.time()
        try:
            SECTIONS[name](a)
        except FirmwareFault as e:
            fail(f"{name}: firmware fault: {e}\n{e.report}")
        except Exception as e:            # (a harness error is a failure of the run, said with its section)
            import traceback
            fail(f"{name}: harness error {type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}")
        say(f"  ({name}: {time.time() - t0:.0f} s)")
        say()
    say(f"{len(FAILS)} failures" + "".join("\n  " + f for f in FAILS))
    mode = "w" if not a.sections else "a"
    with open(os.path.join(OUT, "summary.txt"), mode, encoding="utf-8", newline="\n") as f:
        f.write("\n".join(LINES) + "\n")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
