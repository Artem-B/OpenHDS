#!/usr/bin/env python3
"""The Bode plot screen in the emulated firmware, as pictures (PC only; not a unittest).

    python tools/emu/tests/bode_screen_shots.py [--package fw/build/usb/Scope.upp] [--out analysis/bode_dev] [--strips]

The screen is chosen as a user does: Hori twice (the arrows, then the list), down to the "XY / FFT / Bode" row, right three
times (Off, XY, FFT, Bode), Back. Then the plot's own soft keys: Run (a sweep of the made-up RC low-pass of bode_shots.py), Marker and the arrows, Settings,
Details, and Back to the scope screen. Writes plot_*.png and prints the colour runs of each frame (the display chip
takes about 8192). Exit code 0 = the checks hold.
"""
import argparse
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)

from tools.emu import Machine                              # noqa: E402
from tools.emu.tests.bode_shots import Circuit             # noqa: E402


def runs(pic):
    idx, n, prev = pic.indices, 0, None
    for v in (idx if isinstance(idx, (bytes, bytearray, list)) else list(idx)):
        if v != prev:
            n += 1
            prev = v
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", default=os.path.join(ROOT, "fw", "build", "usb", "Scope.upp"))
    ap.add_argument("--out", default=os.path.join(ROOT, "analysis", "bode_dev"))
    ap.add_argument("--strips", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tag = "plot_strips_" if a.strips else "plot_"
    m = Machine(a.package)
    print(f"build {m.image.build_id()}")
    ok = True
    m.scpi(":ACQuire:DEPMem 8K")
    m.scpi(":CH2:DISPlay ON")
    m.scpi(":DECode X 1" if a.strips else ":DECode X 0")
    m.wait_ms(500)

    def shot(name):
        m.wait_ms(900 if a.strips else 300)
        p = m.screenshot()
        p.save(os.path.join(a.out, tag + name + ".png"))
        try:
            print(f"  {name}: {runs(p)} colour runs")
        except Exception as e:                             # (the picture's layout is the emulator's own)
            print(f"  {name}: runs not counted ({e})")

    for k in (7, 7, 12, 12, 12):                           # Hori, its list, down to row 4
        m.key(k, settle_ms=500)
    shot("0_row")
    m.key(14, settle_ms=300)                               # Off -> XY
    m.key(14, settle_ms=300)                               # XY -> FFT
    m.key(14, settle_ms=300)                               # FFT -> Bode
    shot("1_row_bode")
    m.key(8, settle_ms=300)                                # Back: the list closes, the plot stays
    shot("2_empty")
    m.scpi(":DECode OPT 1 6 12")                           # 10 a decade, 1 kHz .. 100 kHz
    m.fpga.sample = Circuit(m)
    m.key(1, settle_ms=300)                                # Run: the question first
    shot("3a_ask")
    if m.fpga.w[0x90] & 1:
        ok = False
        print("  the output is on before the answer")
    m.key(1, settle_ms=300)                                # Run again: the sweep
    m.wait_ms(2500)
    print("  output register 0x90 during the sweep:", m.fpga.w[0x90] & 1, " mute 0xB8:", m.fpga.w[0xB8] & 1)
    if not m.fpga.w[0x90] & 1:
        ok = False
        print("  the output is not on during the sweep")
    shot("3_sweeping")
    bars = []                                              # the sweep's bar (step 71): row 203, x 30 .. 291, as long as the points taken

    def bar():
        m.wait_ms(700)
        row = m.screenshot().indices[320 * 203:320 * 204]
        return sum(v == 5 for v in row), sum(v == 10 for v in row)
    for _ in range(4):
        bars.append(bar())
    for _ in range(200):
        m.wait_ms(250)
        r = m.scpi(":DECode?").strip().split("\n")
        if "hunt=off" in r[0]:
            break
    print("  ", r[1] if len(r) > 1 else r[0][:80])
    if "Bode 21/21" not in "\n".join(r):
        ok = False
        print("  MISSING: the sweep's end")
    shot("4_done")
    after = bar()
    print("  the sweep's bar:", bars, "after the end:", after)
    run = [b for b in bars if sum(b)]
    if not run or any(sum(b) != 262 for b in run) or [b[0] for b in run] != sorted(b[0] for b in run) or run[0][0] == run[-1][0] or sum(after):
        ok = False
        print("  the bar is NOT as expected")
    print("  output register 0x90 after the sweep:", m.fpga.w[0x90] & 1, " generator:", m.scpi(":FUNCtion?").strip(), m.scpi(":CHANnel?").strip())
    if m.fpga.w[0x90] & 1:
        ok = False
        print("  the output is still on")
    m.key(2, settle_ms=300)                                # Marker
    for _ in range(3):
        m.key(13, settle_ms=300)                           # left
    shot("5_marker")
    m.key(11, settle_ms=300)                               # up: a sweep of the decade around the marker
    for _ in range(400):
        m.wait_ms(250)
        r = m.scpi(":DECode?").strip().splitlines()
        if "hunt=off" in r[0]:
            break
    print("  zoom:", r[1] if len(r) > 1 else r[0][:80], "|", r[3] if len(r) > 3 else "")
    if "Bode 51/51" not in " ".join(r):
        ok = False
        print("  MISSING: the zoomed sweep's end")
    m.key(2, settle_ms=300)
    shot("5b_zoom")
    m.key(2, settle_ms=300)
    m.key(4, settle_ms=300)                                # Settings
    shot("6_settings")
    m.key(4, settle_ms=300)
    m.key(3, settle_ms=300)                                # Details
    shot("7_details")
    m.key(3, settle_ms=300)
    m.key(8, settle_ms=400)                                # Back: the scope screen
    shot("8_scope_again")
    m.fpga.sample = 0
    print("as expected" if ok else "NOT as expected")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
