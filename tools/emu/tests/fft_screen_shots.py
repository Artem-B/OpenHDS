#!/usr/bin/env python3
"""The FFT plot screen in the emulated firmware, as pictures (PC only; not a unittest).

    python tools/emu/tests/fft_screen_shots.py [--package fw/build/usb/Scope.upp] [--out analysis/bode_dev]

Chosen as a user does: Hori, down to the "XY / FFT / Bode" row, right twice (Off, XY, FFT), Back. The made-up record
is a sine of 80 codes at a 40th of the sample rate with 2 % second and 5 % third harmonic and a little noise. Run
(every capture until Stop), Marker, Settings with its Scale / Window / Average rows. Writes fft_*.png.
"""
import argparse
import math
import os
import random
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)

from tools.emu import Machine                              # noqa: E402
from tools.emu.tests.plog_shots import Record              # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", default=os.path.join(ROOT, "fw", "build", "usb", "Scope.upp"))
    ap.add_argument("--out", default=os.path.join(ROOT, "analysis", "bode_dev"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    m = Machine(a.package)
    print(f"build {m.image.build_id()}")
    ok = True
    m.scpi(":ACQuire:DEPMem 8K")
    m.scpi(":DECode X 0")
    random.seed(3)
    w = [2 * math.pi * i / 40.5 for i in range(8000)]
    m.fpga.sample = Record(m.fpga, bytes(round(80 * math.sin(x) + 1.6 * math.sin(2 * x) + 4 * math.sin(3 * x) + random.uniform(-1, 1)) & 0xFF for x in w))

    def shot(name):
        m.wait_ms(400)
        m.screenshot().save(os.path.join(a.out, "fft_" + name + ".png"))

    for k in (7, 12, 12, 12, 12, 12, 14, 14):              # Hori, down to row 6, right: XY, right: FFT
        m.key(k, settle_ms=250)
    shot("0_row")
    m.key(8, settle_ms=300)
    shot("1_empty")
    m.key(1, settle_ms=300)                                # Run
    m.wait_ms(2500)
    r = m.scpi(":DECode?").strip().split("\n")
    print("  ", r[0][:60], "|", r[1] if len(r) > 1 else "")
    shot("2_running")
    m.key(1, settle_ms=400)                                # Stop
    shot("3_stopped")
    r = m.scpi(":DECode?").strip().split("\n")
    print(*r[1:6], sep="\n   ")
    if "proto=FFT" not in r[0] or not any("peak" in x for x in r):
        ok = False
        print("  MISSING: the FFT's result")
    m.key(2, settle_ms=300)                                # Marker
    m.key(14, settle_ms=300)
    shot("4_marker")
    m.key(4, settle_ms=300)                                # Settings
    for _ in range(2):
        m.key(12, settle_ms=200)
    shot("5_settings")
    m.key(14, settle_ms=300)                               # Scale: 5 dB a division
    m.key(4, settle_ms=300)
    m.key(2, settle_ms=300)
    shot("6_scale5")
    m.key(3, settle_ms=300)                                # Details
    shot("7_details")
    m.key(3, settle_ms=300)
    m.key(8, settle_ms=400)
    shot("8_scope_again")
    m.fpga.sample = 0
    print("as expected" if ok else "NOT as expected")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
