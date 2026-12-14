"""c06_patched.py fuzz, strips on (seed 12): the six pictures where patched C06 differs from patched A05 (steps 48..55: an
injected right arrow `:DECode KEY 14` while our Decode menu's bar shows). Replayed here on patched A05, A08, C11 and C06
of the same sources and build id (analysis/firmware_compare/c06_emu/port_ref/ref_*), every machine an HDS320S: the current
menu and the stock "menu bar showing" byte (fw_api.h FW_MENU_VISIBLE) after steps 47 and 48. PC only.

    python -B tools/emu/tests/c06_fuzz_crosscheck.py      (prints; analysis/firmware_compare/c06_emu/patched/fuzz_crosscheck.txt)

Result 2026-12-14: A05's stock handler hides the bar on that arrow, A08's, V11's and V6's leave it showing: a stock
difference between A05 and the A08 family, not one of the c06 port.
"""
import os, sys, random
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT + r"\tools"); sys.dont_write_bytecode = True
os.chdir(ROOT)
import tools.emu.tests.c06_patched as C
import targets
pk = {"A05": r"analysis\firmware_compare\c06_emu\port_ref\ref_a05\usb\Scope.upp", "A08": r"analysis\firmware_compare\c06_emu\port_ref\ref_a08\usb\Scope.upp",
      "C11": r"analysis\firmware_compare\c06_emu\port_ref\ref_c11\usb\Scope.upp", "C06": r"fw\build_c06\usb\Scope.upp"}
tabs = {"A05": None, "A08": targets.load("a08"), "C11": targets.load("c11"), "C06": targets.load("c06")}
def ad(name, a):
    t = tabs[name]
    return a if t is None else next(tb[a] for tb in (t.FW_RAM, t.FW_ROUTINES, t.FW_FLASH, t.FW_EXTRA) if a in tb)
ms = {n: C.mk(p) for n, p in pk.items()}
for m in ms.values():
    m.scpi(":DECode X 1")
for m in ms.values():
    m.wait_ms(900)
rng = random.Random(12)
keys = [17, 6, 7, 10, 1, 2, 3, 4, 11, 12, 13, 14, 8, 18]
for step in range(49):
    k = rng.choice(keys); r = rng.random()
    for m in ms.values():
        if r < 0.2 and k != 5: m.inject_key(k)
        elif r < 0.3 and 11 <= k <= 14: m.key(k, hold_ms=700, settle_ms=200)
        else: m.key(k, settle_ms=120)
        if step % 25 == 24: m.wait_ms(3200)
    if step >= 47:
        print(step, {n: (m.rd8(ad(n, 0x2000C76C)), m.rd8(ad(n, 0x2000279A))) for n, m in ms.items()})
