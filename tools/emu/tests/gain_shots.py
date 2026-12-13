#!/usr/bin/env python3
"""Meas: the gain and phase of CH2 against CH1 (the first step of the Bode plot) in the emulated
firmware, as report lines and a picture (PC only; not a unittest).

    python tools/emu/tests/gain_shots.py [--package fw/build/usb/Scope.upp] [--out analysis/bode_dev]

The emulator has no signal; as pulse_shots.py does, Fpga.sample is replaced by a made-up record,
here with both channels (exact sines, no noise, so a 10-code sine reads 0.1 dB off): CH1 a sine, CH2 the same sine smaller and later, as an RC low-pass gives
at its corner (0.707 of the amplitude, 45 degrees behind). `:DECode PROTO MEAS`, `:DECode RUN`.
Exit code 0 = every report is as expected.
"""
import argparse
import math
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)

from tools.emu import Machine                    # noqa: E402
from tools.emu.tests.plog_shots import Record    # noqa: E402


def pair(period, a1, a2, phase):
    w = [2 * math.pi * i / period for i in range(8000)]
    one = bytes(round(a1 * math.sin(x)) & 0xFF for x in w)
    two = bytes(round(a2 * math.sin(x + math.radians(phase))) & 0xFF for x in w)
    return one, two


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
    m.scpi(":CH2:DISPlay ON")
    m.key(18, settle_ms=300)                     # stop: a run reads the stored record
    m.scpi(":DECode CH1")
    m.scpi(":DECode PROTO MEAS")
    for name, (period, a1, a2, ph), want in (
            ("corner", (628.0, 100, 70.71, -45), "CH2/CH1 -3.0dB -45.0deg"),
            ("stopband", (100.0, 100, 10, -84.3), "CH2/CH1 -19.9dB -84.2deg"),
            ("lost", (500.0, 100, 0.3, -80), "CH2/CH1 no output at 1.000kHz"),
            ("lead", (250.0, 60, 60, 90), "CH2/CH1 0.0dB 90.0deg")):
        rec = Record(m.fpga, b"")
        rec.ch = pair(period, a1, a2, ph)
        m.fpga.sample = rec
        m.scpi(":DECode RUN", settle_ms=400)
        r = m.scpi(":DECode?").strip().split("\n")
        print(f"{name}:", *r[1:-1], sep="\n  ")
        if want not in "\n".join(r):
            ok = False
            print(f"  MISSING: {want!r}")
        m.wait_ms(300)
        m.screenshot().save(os.path.join(a.out, f"gain_{name}.png"))
    m.fpga.sample = 0
    print("as expected" if ok else "NOT as expected")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
