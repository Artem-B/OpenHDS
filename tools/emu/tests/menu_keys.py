"""Hori, CH and Trigger: a tap gives the arrows to the trace, the list comes second (step 68, issue 8). PC only.

    python tools/emu/tests/menu_keys.py [PACKAGE]        (default fw/build/usb/Scope.upp)

On the real program, with Screen memory = Strips and Full: where the stock arrow focus is after a tap, that no list and no
stock bar shows, that the arrow then changes the stock setting, that a second tap opens the list (CH: the other channel),
that a key held for half a second opens its list while it is down and that its release does nothing, the keys that
come over USB (`:DECode KEY 6`, `KEY 106`), Menu keys = List first, and how deep the stack goes.
Pictures: analysis/menu_keys/emu/."""
import os
import sys
sys.path.insert(0, '.')
from tools.emu import Machine
sys.path.insert(0, "tools")
import targets

PKG = sys.argv[1] if len(sys.argv) > 1 else 'fw/build/usb/Scope.upp'
OUT = 'analysis/menu_keys/emu'
CH, HORI, TRIG, BACK, UP = 6, 7, 17, 8, 11
os.makedirs(OUT, exist_ok=True)
bad = []


def check(ok, text):
    print(("ok     " if ok else "FAIL   ") + text, flush=True)
    if not ok:
        bad.append(text)


def rect(img, x0, y0, x1, y1):
    return b"".join(img.indices[320 * y + x0:320 * y + x1] for y in range(y0, y1))


def run(strips):
    m = Machine(PKG)
    ram = getattr(targets.load(m.t.name.lower()), "FW_RAM", {}) if m.t.name != "A05" else {}
    A = lambda a: ram.get(a, a)
    FOCUS, SEL, STYLE, TB, POS = (A(a) for a in (0x20000501, 0x200001CA, 0x20001E4D, 0x20001D10, 0x20001C74))
    tag = "strips" if strips else "full"
    m.scpi(":DECode X %d" % strips)
    m.wait_ms(800)
    m.paint_stack()
    m.wait_ms(1200)
    plain = m.screenshot()

    def shot(name):
        s = m.screenshot()
        s.save(f"{OUT}/{tag}_{name}.png")
        return s

    def listed(s):                                   # a list's panel covers the plot's right half
        return rect(s, 150, 45, 300, 180) != rect(plain, 150, 45, 300, 180)

    def state():
        return m.rd8(FOCUS), m.rd8(SEL)
    print(f"{tag}: after the start the arrows have {m.rd8(FOCUS)}, channel {m.rd8(SEL)}")
    tb = m.scpi(":HORizontal:SCALe?").strip()
    for round_ in range(2):                          # the second time round the keys come from another key's state
        m.key(CH, settle_ms=800) if m.rd8(FOCUS) == 3 else None
        m.key(HORI, settle_ms=800)
        s = shot(f"hori_1_{round_}")
        check(state()[0] == 3 and not listed(s), f"{tag}: Hori: focus {m.rd8(FOCUS)}, list {listed(s)}")
        m.key(UP, settle_ms=800)
        now = m.scpi(":HORizontal:SCALe?").strip()
        check(now != tb, f"{tag}: up: the time base {tb} -> {now}")
        s = shot(f"hori_2_{round_}")
        m.key(12, settle_ms=800)
        m.key(HORI, settle_ms=800)
        check(listed(shot(f"hori_3_{round_}")), f"{tag}: Hori again: the list")
        m.key(HORI, settle_ms=800)
        check(not listed(m.screenshot()), f"{tag}: Hori in its list: closed")
        m.key(TRIG, settle_ms=800)
        s = shot(f"trig_1_{round_}")
        check(state()[0] == 0 and not listed(s), f"{tag}: Trigger: focus {m.rd8(FOCUS)}, list {listed(s)}")
        m.key(TRIG, settle_ms=800)
        check(listed(shot(f"trig_2_{round_}")), f"{tag}: Trigger again: the list")
        sel = m.rd8(SEL)
        m.key(CH, settle_ms=800)
        s = shot(f"ch_1_{round_}")
        check(state() == (1, sel) and not listed(s), f"{tag}: CH over the Trigger list: focus and channel {state()}, list {listed(s)}")
        m.key(CH, settle_ms=800)
        s = shot(f"ch_2_{round_}")
        check(state() == (1, 1 - sel) and not listed(s), f"{tag}: CH again: {state()}, list {listed(s)}")
    sel = m.rd8(SEL)
    for key, focus, name in ((CH, 1, "ch"), (HORI, 3, "hori"), (TRIG, 0, "trig")):
        m.gpio.keys.add(key)                         # down, and looked at while it is
        m.wait_ms(300)
        early = listed(m.screenshot())
        m.wait_ms(1300)
        s = shot(f"hold_{name}")
        check(listed(s) and m.rd8(SEL) == sel and m.rd8(FOCUS) == focus and not early, f"{tag}: {name} held: at 0.3 s list {early}, then list {listed(s)}, {state()}")
        m.gpio.keys.discard(key)
        m.wait_ms(800)
        s = shot(f"held_{name}")
        check(listed(s) and m.rd8(SEL) == sel, f"{tag}: {name} let go: list {listed(s)}, {state()}")
        m.key(BACK, settle_ms=800)
        check(not listed(m.screenshot()), f"{tag}: Back")
    m.scpi(":DECode KEY 6", settle_ms=900)
    check(state() == (1, sel) and not listed(m.screenshot()), f"{tag}: KEY 6 over USB is a tap: {state()}")
    m.scpi(":DECode KEY 106", settle_ms=900)
    check(state() == (1, sel) and listed(m.screenshot()), f"{tag}: KEY 106 is the key held: {state()}")
    m.key(BACK, settle_ms=800)
    m.wr(STYLE, bytes([2]))                          # Menu keys = List first
    m.key(HORI, settle_ms=800)
    check(listed(shot("list_first")), f"{tag}: List first: Hori opens the list")
    m.key(BACK, settle_ms=800)
    m.wr(STYLE, bytes([0]))
    used = m.stack_used()
    check(used <= 900, f"{tag}: stack used {used} of 1024")


for strips in (1, 0):
    run(strips)
print("all as expected" if not bad else f"{len(bad)} NOT as expected")
sys.exit(1 if bad else 0)
