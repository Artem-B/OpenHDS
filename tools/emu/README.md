# tools/emu: see a firmware build's screen without the scope

The application image (stock V2.5.1, any build of our patch, OWON's stock V4.10.0, or OWON's stock V6.1.0 for the
HDS2202SE_LSc on the 1 MB board: see "Other stock programs") runs in a Cortex-M4 emulator (Unicorn) from its reset vector, with stubs for the hardware around the MCU. Panel keys and USB
commands go through the stock code; the picture is the 4-bit UI layer the firmware pushes to the
FPGA. Nothing here talks to the real device.

Python 3.12 with `unicorn` and `Pillow` (`pip install unicorn pillow`), nothing else. It runs on Windows and on Linux, and
the same package gives the same pictures on both, pixel for pixel (checked 2026-12-16 with 30 screens and the tests in
`tests/`). Run everything from the repository root.

## Render a screen

```
python tools/emu_screen.py --package fw/build/step2b/Scope.upp --out shot.png
python tools/emu_screen.py --package fw/build/step2b/Scope.upp --scpi ":DECode THEme 1" --inject 17 --out trigger.png
python tools/emu_screen.py --package extracted/mcu_app.bin --key 15 --wait-ms 500 --out stock_measure.png
```

`--package` takes a `Scope.upp` or a raw application image (458,684 bytes, or 459,656 for stock
V4.10.0; load address 0x0800C800; 643,712 for stock V6.1.0, load address 0x0800D000).
The steps run in the order they are given:

| option | what it does |
|---|---|
| `--key N[:HOLD_MS]` | a panel key: the key's wires in the emulated matrix are closed for 60 ms (or HOLD_MS), the firmware's own SysTick scan and key task do the rest. `--key 10:4000` is a long press |
| `--inject N` | a remote key: `:DECode KEY N` if the image has our `:DECode` node, else `:PRACTISE:KEYSET N` |
| `--scpi "TEXT"` | a command line through the USB command path; a reply is printed |
| `--wait-ms N` | let the main loop run for N ms of firmware time |
| `--shot FILE` | write the picture as it is at this point (`--out` is written at the end) |

Keys: 1-4 F1-F4, 5 Mode, 6 CH, 7 Hori, 8 Back, 9 System, 10 Save, 11 up, 12 down, 13 left, 14 right,
15 Measure, 16 Auto, 17 Trigger, 18 Run/Stop (19 = left + right, 20 = up + down).
Other options: `--boot-ms N` (default 12000), `--scale N` (default 2), `--no-margin`, `--no-grid`,
`--no-cache`, `--pass-ms N`, `--slow-flush`, `--trace`, `--no-retrace`, `--quiet`,
`--model INTERNAL DISPLAY` (another model's names in the factory block), `--version TEXT` and
`--serial TEXT` (the factory block's version text and serial number).
Exit code 0 = picture written, 1 = the firmware faulted (report on stderr), 2 = bad arguments.

As a library:

```python
from tools.emu import Machine
m = Machine("fw/build/step2b/Scope.upp")        # booted (from the cache if it can)
m.scpi(":DECode THEme 1")                       # returns the reply text
m.inject_key(17)                                # or m.key(17) for the panel key
m.wait_ms(500)
pic = m.screenshot()
pic.indices        # 76800 bytes, one colour index per pixel, row by row
pic.rgb            # 230400 bytes R, G, B
pic.palette565     # RGB565 of indices 3..15 as the firmware last wrote them
pic.save("shot.png")
snap = m.snapshot(); ...; m.restore(snap)       # go back to a state without booting again
```

`Machine(package, model=("HDS2102S_LS", "HDS2102S"))` starts as another model of the family (the
names in the factory block; the program decides the rest from them).

Also useful: `m.rd8/rd16/rd32/rd(addr)` and `m.wr(addr, bytes)` on the emulated memory, `m.ms`
(firmware time), `m.fpga.w[reg]` (last value written to an FPGA register), `m.fpga.trigger = True`
(a signal that triggers), `m.gpio.keys` (keys held down), `m.dmm.reading`, `m.disk` (the 8 MB drive),
`m.irq(function, args)` (call a firmware function on the current stack), `m.usb_in`,
`m.paint_stack()` / `m.stack_used()` (how deep the 1024-byte stock stack went since the paint; the
main program plus the interrupts the emulator delivers, see "What is not covered").

## Other stock programs

`firmware.py` holds one address table per stock program (`Target`): `A05` = V2.5.1 = V4.7.1 = V8.8.2,
the program our patch is built for, `A08` = OWON's HDS2102S_LS V4.10.0, and `C06` = OWON's V6.1.0 for the
HDS2202SE_LSc (1 MB board, below). `load_image()` tells
them apart by the main loop's first call and the SysTick vector (anything else is refused) and sets
`image.target` (and `image.base`, the board's load address); `Machine` takes every address that differs from there
(`m.t`, and `m.board` for the memory map). The module-level
names of `firmware.py` (`F.MAIN_LOOP`, `F.SETTINGS`, ...) stay A05's. All addresses in this file
are A05's too; `analysis/emu_a08/README.md` has both columns and how each A08 value was verified.

```
python tools/emu_screen.py --package owon_firmwares/Scope.upp --model HDS2102S_LS HDS2102S --version V4.10.0 --key 17 --out a08_trigger.png
python tools/emu/tests/a08_shots.py        # A05 and A08 side by side as an HDS2102S -> analysis/emu_a08/
```

```python
img = load_image("owon_firmwares/Scope.upp")          # img.target.name == "A08", img.package_version == "V4.10.0"
m = Machine(img, model=("HDS2102S_LS", "HDS2102S"), version=img.package_version, serial="00000000")
m.rd8(m.t.SETTINGS)                                   # the image's own addresses
```

- The patch built for A08 (`tools/build_patch.py --target a08`, `fw/build_a08/usb/Scope.upp`) runs here too:
  `load_image()` takes it as program A08, `m.t.PATCH_STATE` is where that build keeps its state block (the start of
  RAM2, not above the stack). `python tools/emu/tests/a08_patched.py` compares it with stock A08 (idle and safe
  mode) and with the A05 build (lists, keys, strips, files, the first start after an install); what it found is in
  `analysis/firmware_compare/a08_port.md`. The unittests of `tools/emu/tests` are A05's. The emulated hardware stays
  the HDS2202S's.
- `version=`: `*IDN?` and About show the factory block's version text, which the bootloader writes
  at an install. The block comes from the flash backup and says V2.5.1 whatever program runs.
- `serial=`: puts another serial number into the factory block, for pictures and replies that are
  shown to others (About and `*IDN?` show it).
- Fault reports of A08 have addresses without names (`analysis/functions.tsv` is A05's).
- A08 sends the LCD controller's words to FPGA register 0xFD where A05 uses 0xFC; both are plain
  registers here. Nothing else differed in the hardware the two programs touched
  (`analysis/emu_a08/README.md`).

### C06: OWON's V6.1.0 on the 1 MB board (2026-12-14)

`C06` = OWON's V6.1.0 for the HDS2202SE_LSc (`owon_firmwares/Scope_HDS200_V6.1.0/Scope.upp`, an app-only package),
linked at 0x0800D000 for the other board generation: 1 MB flash, 96 KB RAM (`firmware.NEW_BOARD`; A05 and A08 run on
`OLD_BOARD`, the module's names). `target.BOARD` gives `Machine` the memory map: the flash and RAM sizes, the program's
base, the data pages (parameter page 0x080FC000, factory block 0x080FD000; above 0x08080000 the flash is bank 1 with
4 KB pages, erased through FMC_CTL1 / FMC_ADDR1), and where the rest of the flash comes from.

```
python tools/emu/tests/c06_boot.py          # boot, screen, *IDN?, keys in three modes, a whole-slot package -> analysis/firmware_compare/c06_emu/
python tools/emu_screen.py --package owon_firmwares/Scope_HDS200_V6.1.0/Scope.upp --key 17 --out v6_trigger.png
```

- No unit of this board has been read out for this project, so its flash outside the program is made up
  (`firmware.made_up_flash`): the parameter page, and a factory block of 0x698 bytes with the model
  `HDS2202SE_LSc` / `HDS320S`, version `V6.1.0`, serial `00000000`, an HDS2202S's flag bytes, every language on, and
  every calibration field 0. The device-information words say 1024 KB flash / 96 KB RAM (the program's flash
  driver reads the first to choose bank 1). `model=`, `version=`, `serial=` write over the texts as on the old board.
  `*IDN?` answers `OWON,HDS320S,00000000,V6.1.0`.
- What it showed (`analysis/firmware_compare/c06_tools_port.md`): the start-up needs nothing that A08 does not; the
  first start is in Chinese as on every program (settings +8 = 1 for English, as `a08_shots.py` does); with English
  menus every screen of the walk equals stock A08's (run as an HDS2202SE_LS) pixel for pixel but the multimeter's.
- Not modelled: V6's multimeter is new code with another protocol on USART1 (it sends nothing first and waits for
  framed packets: a type byte from a 34-entry table at 0x0807CE0C, the payload length the table gives, a checksum).
  The emulated chip (A05's) does not answer it, so the multimeter screen shows no reading.
- `STACK_LO` by rule (the stack taken as 0x400 below the SP, as read from the start-up). `PATCH_STATE` 0x20000E3C: the
  start of RAM2, where the c06 build (`tools/build_patch.py --target c06`, 2026-12-14) puts S; `PATCH_REGIONS` are
  `tools/targets/c06.py`'s REGIONS.
- The bootloader area holds V11's bootloader's two vector words (`C06.BOOT_VECTORS`, the C11 values): ASSUMED, no
  HDS320S bootloader has been read. They only make the patch's restart land in "the bootloader" as on C11.
- The patched V6 (`analysis/firmware_compare/c06_port.md`):

```
python tools/emu/tests/c06_patched.py       # the patch on V6 (fw/build_c06/usb/Scope.upp) against stock V6 and patched A05
python tools/emu/tests/c06_model_run.py tools/emu/tests/lane_shots.py --package ...   # a script with every machine an HDS320S
```

  Both set `C06.FACTORY_FLAGS = (0x85, 0x86)` for their machines (OWON's FFT and Wave Calc keys shown, as on the V11
  unit; what an HDS320S holds there is not known). c06_boot.py keeps the HDS2202S's flag bytes.

### C11: OWON's V11.0.0 of the HDS242S_1 on the 1 MB board (2026-12-14)

`C11` = the program of one owner's full MCU dump (HDS242S_1 V11.0.0), cut out by
`analysis/firmware_compare/scripts/c11_extract.py` and packed by `tools/build_patch.py --target c11` as
`fw/build_c11/stock/Scope.upp` (private: never published). The same board as C06 (`NEW_BOARD`); its addresses were
paired from A08's (`analysis/firmware_compare/scripts/c11_emu_addrs.py`) and read (`analysis/firmware_compare/c11_port.md`).

```
python tools/emu/tests/c11_boot.py          # stock V11: boot, screen, *IDN?, keys in three modes, OWON's FFT and Wave Calc
python tools/emu/tests/c11_patched.py       # the patch on V11 (fw/build_c11/usb/Scope.upp) against stock V11 and patched A05
```

- The flash outside the program is made up as for C06, with the factory block 0x678 bytes, model `HDS242S_1` / `HDS242S`
  (the display name inferred), version `V11.0.0`, serial `00000000`, calibration 0, and +0x85 / +0x86 = 1 (OWON's FFT and
  Wave Calc keys shown, as on the dumped unit). Nothing of the dump's own factory block or parameter page is used.
  `*IDN?` answers `OWON,HDS242S,00000000,V11.0.0`.
- The bootloader area holds only the dump bootloader's two vector words (SP 0x2000FA68, reset 0x08000145,
  `C11.BOOT_VECTORS`), so that the patch's restart (`fw/reboot.c`) lands in it and the run ends there as on A05; the
  bootloader itself is not emulated here (its install routine is, separately:
  `analysis/firmware_compare/scripts/c11_boot_install.py`).
- `STACK_LO` by rule (0x400 below the SP 0x20017FF8; c11_port.md). `PATCH_STATE` 0x20000E48: RAM2 0x20000E44's first
  8-byte boundary, where the c11 build puts S.

## What the picture is

The MCU draws menus, lists, labels, markers and read-outs into a 320 x 240 buffer of colour indices
(0x20002BD2, 38,400 bytes, high nibble = even x) and pushes it to the FPGA, which lays it over what
it draws itself. `screenshot()` is the last complete picture the firmware pushed.

- index 0 is transparent. On the scope the FPGA's grid and traces show there. In the PNG it is black
  with a plain dotted grid at the place of the real one (frame x 10..311, y 19..220, a line every 25
  pixels). The grid is a stand-in; the strip under the PNG says so. `--no-grid` / `pic.rgb_plain`
  leave it out.
- index 1 is white, 2 black, 3..15 are the RGB565 values the firmware last wrote to FPGA registers
  0xC0..0xCC, so a theme (`:DECode THEme n`) shows in the PNG.
- RGB565 becomes RGB as `tools/screen_grab.py` converts the scope's own read-back
  (`r5 << 3, g6 << 2, b5 << 3`; white is 248, 252, 248), so a picture from here and a screenshot
  from the device can be compared value for value (`tools.emu.compare_region`).

## Time

Firmware time is the 1 ms tick at 0x200003A8, counted by the firmware's own SysTick handler. The
emulator does not count CPU cycles. It runs the handler 30 times after every pass of the main loop
(`pass_ms`; a real pass takes 25-45 ms) and n times whenever the firmware calls `delay(n)`. So
firmware time runs as fast as the host can run the main loop (about 20 ms of host time per pass),
and every countdown of the handler (Menu Time, popups, arrow pacing, the key scan every 20 ms) sees
every millisecond. Inside a pass the tick stands still unless `delay()` is called.

Code that waits for the tick in a loop of its own (no `delay()`) would never end. After 15 s of host
time without a pass end or a `delay()` the emulator says so on stderr and feeds one tick every 4000
instructions until the pass ends. A loop that really never ends is then stopped by the watchdog's
deadline.

Booting means: reset vector, main's init, then the main loop until firmware time is 12 s. Our patch
sets itself up at 10 s (`decode_task`), so the lists work from the first key. The emulated drive is
empty, so every boot is a first start after an install: the firmware formats the drive, loads its
factory defaults and runs its self-calibration (4.5 s of firmware time in the second pass).

## Cache

The booted state is kept in `tools/emu/.cache/boot_<image>_<flash inputs>_<boot ms>ms_p<pass ms>_<model>.pkl`
(11 KB) and loaded next time: per image hash, per content of the flash outside the image, per boot
time, and per version of `firmware.py` / `hardware.py` / `machine.py`. Change the model and the old
files are ignored and removed. `--no-cache` / `cache=False` boots from reset and writes nothing. A
cached state is the booted state bit for bit (`test_boot.CacheAndFlush`). Only the boot that
`Machine(...)` itself runs uses the cache: a machine made with `boot=False` and booted later (a drive
with files, a key held, RAM noise given first) boots from reset and neither reads nor writes it, so
nothing one script gives its machine can reach another run through a cached state (2026-12-12).

Measured here: boot from the reset vector 4.5 s, from the cache 0.06 s; a whole run of
`emu_screen.py` with five steps 5.4 s without and 0.9 s with the cache.

## Hardware model

One line per stub (`hardware.py`, `machine.py`):

| what | model |
|---|---|
| FPGA bus | registers at 0x60000000 + (n << 17); the last value written to each is kept (`m.fpga.w`) |
| FPGA picture | register 2 = 1, 19200 halfwords to register 1, register 2 = 0: the picture. The stock `flush()` is applied in one step when it is the stock routine byte for byte (same state as the 19200 bus writes: `--slow-flush`, `test_boot`) |
| FPGA palette | registers 0xC0..0xCC, used for the PNG; 0xCD is kept (its stock value 0xB9F7 is the colour of the reference trace in the device screenshots) |
| FPGA ready flags | 0x0B, 0x3B, 0x49, 0x4A, 0x4E, 0xA4 read 1 |
| FPGA acquisition | 0x3E (stopped) = 1 after 0x2D = 1 or a taken single shot; 0x3C (trigger status) = 3 while `m.fpga.trigger` is set or just after a forced trigger (0x30), else 0; 0x3F = the memory depth |
| FPGA data | sample FIFOs 0x4B / 0x4C return a flat line (`m.fpga.sample`); every measurement and counter register reads 0 ("no signal": read-outs show `?`) |
| FPGA screen read-back | 0xA0..0xA5: the UI layer over black as RGB565, so `:SNAP?` and Save Image work |
| FPGA, anything else | a read gives 0xFFFF, a write is kept; each such register is named once on stderr |
| key matrix | PC0-2, PC15 (columns), PC14, PC13, PE1, PE0 (rows) and the two direct keys as wires; the firmware's scan reads its own raw codes for all 20 keys (`test_hardware.Keys`) |
| other GPIO | ports A..E as registers; PA0 power key (up), PA1 power latch (released = "the scope switched itself off"), PB0 charger (charging: a USB cable is in) |
| multimeter chip | USART1: answers the start byte 0xEE with 0xBB, then one frame every 300 ms: 1.234 V DC, auto range (`m.dmm.reading`) |
| drive `1:` | the 8 MB SPI flash as a byte array, served at the driver's entry points (read, write, erase, ID). Starts erased |
| FPGA configuration flash (SPI1) | reads 0xFF (only used for the "Checksum" of the About box) |
| USB OUT | a packet is put where the class driver receives it and its data callback 0x080301E4 is run (pre-filter, command splitter, queue), as the USB interrupt does |
| USB IN | every packet handed to `usbd_ep_send` is recorded (`m.usb_in`) and acknowledged at once |
| USB host | a start-of-frame interrupt before each look of the firmware for the host (twice per pass): the USB sign is shown |
| ADC0 | battery full (3300), drift sensor mid-scale |
| RCU, PMU, SPI, USART, FMC | status bits follow their enable bits / read "ready"; FMC page erase works on the data pages (bank 1 of a 1 MB part too: FMC_CTL1 / FMC_ADDR1, 4 KB pages) |
| watchdog | reloaded by the firmware; 19.2 s of firmware time without a reload is a fault |
| internal flash | bootloader and data pages (model string, serial number, calibration) from `backups/mcu_after_v2.5.1/flash.bin`; without that file the factory block is erased and the firmware does not answer commands. The 1 MB board (C06): no bootloader (erased), data pages made up (`firmware.made_up_flash`, see "C06") |

### Add a stub

- An FPGA register the firmware reads: give it a name in `FPGA_READ_REGS` and a value in
  `Fpga.read()` (`hardware.py`). One it writes: a name in `FPGA_WRITE_REGS`; if it has an effect the
  picture depends on, handle it in `Fpga.write()`. New state goes into `Fpga.STATE`.
- An MCU peripheral register: `Peripherals.read_word()` / `write_word()`; the offsets are from
  0x40000000. Everything without a rule is a plain register (reads back what was written).
- A pin: `m.gpio.ext[("A", 0)] = 1` sets what an input sees.
- A firmware routine that only waits for hardware: a code hook at its entry in `Machine.__init__`
  (see `_disk_read`, `_usb_send`), ending in `self._return(uc)`.
- Then run the tests: the model's version is part of the cache key, so the next run boots afresh.

## Faults

A bad jump or access (a HardFault on the scope), a reached exception handler, the watchdog, a jump
into the bootloader (`:DECode REBOOT`), a system reset request and a released power latch all raise
`FirmwareFault`. Its `report` has what happened, the PC and LR with function names
(`analysis/functions.tsv`), the registers and the return addresses on the stack. `emu_screen.py`
prints it, then runs the same steps again with call tracing and prints the last 24 calls
(`Machine(trace=True)`), and exits with code 1. Example: `--package extracted/mcu_app.bin --scpi ":MEAS?"`
(a query on a branch node calls a NULL handler).

## What is not covered

- **Traces, grid, cursor lines, reference traces, the progress bar**: drawn by the FPGA. Only the
  MCU's layer is in the picture.
- **Real acquisition data**: no signal. Samples are a flat line, measurements read `?`, autoset finds
  nothing, decodes have nothing to decode. `m.fpga.trigger` and `m.fpga.sample` are all there is.
- **Timing**: firmware time is counted in passes and `delay()` calls, not in CPU cycles. Durations
  inside a pass, frame rates, USB transfer times, stack-depth-versus-interrupt questions and races
  cannot be studied here. An interrupt is only ever taken between passes, inside `delay()` or at
  the points named above.
- **The bootloader** and the update path: a jump below the program's base (0x0800C800; 0x0800D000 on the 1 MB
  board) ends the run.
- **Settings from a previous session**: the drive starts empty, so the firmware starts from its
  factory defaults (CH1 and CH2 on, 1 V, 1 ms, stock colours, lists on). Set what you need with
  commands. `test_device_screens.py` shows how (`emu_support.DEVICE_SETUP`).
- **Analog hardware**: relays, DACs, gain words, the clock chip and the LCD controller are registers
  that keep what is written.
- **USB enumeration and drive mode**: commands only; the mass-storage side is not served.
- **Sound, backlight, battery discharge, the DMM chip's ranges and functions** beyond one fixed
  reading.

## Validation

`python -m unittest discover -s tools/emu/tests` (about 2.5 minutes; the table goes to stderr).

`test_device_screens.py` reproduces 30 screens of the two builds that were on the real scope (9 of
build 28869644, 21 of build 28873518) from the key presses that made them and compares them with
the screenshots taken from the scope by FPGA read-back (`analysis/step2a_dev`, `analysis/step2b_dev`):

- list panel region (x 140..313, y 22..186) of the 23 screens with a list: 0 of 28,710 pixels differ;
- every pixel the UI layer draws, whole screen, all 30 screens: 0 differ (15,831 to 46,105 pixels
  per screen), including status bar, channel bar, markers, stock popups, the Decode bar, notices,
  cursor and measurement read-outs and the label of a saved reference;
- where the emulated layer is transparent the device shows only what the FPGA draws (black, frame,
  grid dots, the CH1 trace, the reference trace).

A screen only matches when the state matches: the settings, the selected channel and what the
arrows last belonged to (which box of the bottom bar is highlighted), and the time since the last
key (the trigger level line stays 1 s, a stock popup 3 s, a measurement read-out appears after
0.6 s). The test file names each of these where it matters.

`test_boot.py`: the stock image boots and draws its scope screen (and equals a device screenshot once
the scope's settings are applied); the patched builds with nothing pressed draw the stock picture
pixel for pixel; cache and quick flush change nothing. `test_hardware.py`: each stub through the
firmware's own code. `test_faults.py`, `test_cli.py`: fault reports and the command line.
