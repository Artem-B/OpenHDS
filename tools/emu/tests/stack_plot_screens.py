import sys
sys.path.insert(0, '.')
from tools.emu import Machine
from tools.emu.tests.bode_shots import Circuit
def base(pkg):
    m = Machine(pkg)
    m.scpi(":ACQuire:DEPMem 8K"); m.scpi(":CH2:DISPlay ON"); m.scpi(":DECode X 1"); m.wait_ms(800)
    m.wr(0x20001E4D, bytes([2]))         # Menu keys = List first (step 68): the Hori key below opens its list (an older build reads it as the side panel)
    m.paint_stack(); m.wait_ms(1500)
    return m
m = base('fw/build/step57/Scope.upp')
for k in (7, 12, 12, 12, 12, 12): m.key(k, settle_ms=300)
a = m.stack_used(); m.key(14, settle_ms=500); b = m.stack_used(); m.key(14, settle_ms=500); m.key(8, settle_ms=300)
print("released build 29860315: Hori list %d, XY on %d, XY off %d" % (a, b, m.stack_used()))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'fw/build/usb/Scope.upp'      # (until 2026-12-16 a fixed path: the build of the Bode work)
print('measured:', PKG)
m = base(PKG)
out = []
for k in (7, 12, 12, 12, 12, 12): m.key(k, settle_ms=300)
out.append(("Hori list", m.stack_used()))
m.key(13, settle_ms=500); out.append(("left: Off -> Bode (no XY)", m.stack_used()))
m.key(8, settle_ms=400); m.wait_ms(1500); out.append(("the Bode screen drawn", m.stack_used()))
m.scpi(":DECode OPT 1 6 12"); m.fpga.sample = Circuit(m)
m.key(1, settle_ms=400); m.key(1, settle_ms=400)
for i in range(400):
    m.wait_ms(250)
    if "hunt=off" in m.scpi(":DECode?").splitlines()[0]: break
out.append(("sweep", m.stack_used()))
m.key(2, settle_ms=400); m.key(14, settle_ms=400); out.append(("marker", m.stack_used()))
m.key(11, settle_ms=400)
for i in range(400):
    m.wait_ms(250)
    if "hunt=off" in m.scpi(":DECode?").splitlines()[0]: break
out.append(("zoom sweep", m.stack_used()))
m.key(3, settle_ms=600); out.append(("Details", m.stack_used())); m.key(3, settle_ms=400)
m.key(4, settle_ms=600); out.append(("Settings", m.stack_used())); m.key(12, settle_ms=300); m.key(12, settle_ms=300); m.key(12, settle_ms=300); m.key(12, settle_ms=300); m.key(12, settle_ms=300)
m.key(14, settle_ms=500); out.append(("Amplitude step", m.stack_used())); m.key(13, settle_ms=500); m.key(4, settle_ms=400)
m.key(1, settle_ms=600); m.wait_ms(1500); m.key(1, settle_ms=800); m.wait_ms(800); out.append(("sweep stopped by Stop", m.stack_used()))
for k in (7, 12, 12, 12, 12, 12, 13, 8): m.key(k, settle_ms=400)
out.append(("row: Bode -> FFT", m.stack_used()))
m.key(1, settle_ms=600); m.wait_ms(3000); m.key(1, settle_ms=600); out.append(("FFT live", m.stack_used()))
m.key(2, settle_ms=400); m.key(3, settle_ms=500); m.key(3, settle_ms=400); out.append(("FFT marker, Details", m.stack_used()))
m.key(8, settle_ms=500); out.append(("Back", m.stack_used()))
for n, v in out: print("   %-28s %4d" % (n, v))
worst = max(v for _, v in out)
print("worst %d of 1024 (the released build's XY switch: %d)" % (worst, b))
sys.exit(0 if worst <= 900 else 1)
