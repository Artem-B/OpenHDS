"""Run one of this folder's scripts with every emulated machine as an HDS242S (factory block model HDS242S_1 / HDS242S,
version text V11.0.0, serial 00000000), whatever program it runs: so that patched A05 and patched C11 are compared on the
same model (c11_patched.py decode). PC only.

    python tools/emu/tests/c11_model_run.py tools/emu/tests/lane_shots.py --package ... [--out ...]

The script's own arguments follow its path. Why: the scripts build their machines without a model, so A05 would run as
the flash backup's HDS2202S_LS and C11 as the made-up HDS242S_1, and the two models have other time base ranges (shown
2026-12-14 with lane_shots.py: time base index 17 against 15 for the same frame; equal once both are HDS242S_1).
"""
import functools
import os
import runpy
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True

import tools.emu as E                       # noqa: E402
from tools.emu import machine as M          # noqa: E402

E.Machine = functools.partial(M.Machine, model=("HDS242S_1", "HDS242S"), version="V11.0.0", serial="00000000")

if __name__ == "__main__":
    script = os.path.abspath(sys.argv[1])
    sys.argv = sys.argv[1:]
    runpy.run_path(script, run_name="__main__")
