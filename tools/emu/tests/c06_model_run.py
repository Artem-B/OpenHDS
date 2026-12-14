"""Run one of this folder's scripts with every emulated machine as an HDS320S (factory block model HDS2202SE_LSc /
HDS320S, version text V6.1.0, serial 00000000), whatever program it runs: so that patched A05 and patched C06 are compared
on the same model (c06_patched.py decode). As c11_model_run.py for the HDS242S. PC only.

    python tools/emu/tests/c06_model_run.py tools/emu/tests/lane_shots.py --package ... [--out ...]

The script's own arguments follow its path. Also, as in every run of c06_patched.py, the made-up factory block of a C06
machine has +0x85 / +0x86 = 1 (firmware.C06.FACTORY_FLAGS: OWON's FFT and Wave Calc keys shown, as on the V11 unit; what
an HDS320S holds there is not known). A05 machines keep the flash backup's flag bytes.
"""
import functools
import os
import runpy
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True

import tools.emu as E                       # noqa: E402
from tools.emu import firmware as F         # noqa: E402
from tools.emu import machine as M          # noqa: E402

MODEL, VERSION, SERIAL = ("HDS2202SE_LSc", "HDS320S"), "V6.1.0", "00000000"
F.C06.FACTORY_FLAGS = (0x85, 0x86)
E.Machine = functools.partial(M.Machine, model=MODEL, version=VERSION, serial=SERIAL)

# bode_shots.Circuit (the made-up circuit of the Bode scripts) reads the sample rate index and the V/div where A05 keeps
# them; on a C06 machine it reads them where V6 does (tools/targets/c06.py FW_RAM: a05 0x20001BE8 -> 0x20001CE8, the
# channel records 0x100 higher), as c06_patched.py's CircuitC06
from tools.emu.tests import bode_shots as _bs     # noqa: E402
_make = _bs.Circuit.make


def _make_c06(self):
    m = self.m
    if m.t.name != "C06":
        return _make(self)
    real = m.rd
    m.rd = lambda at, n: real({0x20001BE8: 0x20001CE8}.get(at, at if not 0x20001C88 <= at < 0x20001CF0 else at + 0x100), n)
    try:
        return _make(self)
    finally:
        del m.rd


_bs.Circuit.make = _make_c06

if __name__ == "__main__":
    script = os.path.abspath(sys.argv[1])
    sys.argv = sys.argv[1:]
    runpy.run_path(script, run_name="__main__")
