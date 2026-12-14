"""Target c06: OWON's V6.1.0 program of the 1 MB board, model HDS2202SE_LSc (owon_firmwares/Scope_HDS200_V6.1.0/Scope.upp;
the program the notes call "V6": an A08 descendant with V11's FFT and a rewritten multimeter).

The same names as a05.py / a08.py (the model tables; read their comments for what each fact is and why the build needs
it), with the values of THIS stock image. How each value was found and checked is in analysis/firmware_compare/
c06_table.md (scripts: analysis/firmware_compare/scripts/c06_*.py; c06_check_table.py reads this file against the image).
PC work only. 2026-12-14: built (tools/build_patch.py --target c06 -> fw/build_c06/) and run in the emulator, stock and
patched (analysis/firmware_compare/c06_port.md); never put on a scope. The board is new: program base 0x0800D000,
1 MB of flash in two banks, 96 KB of RAM, parameter page and factory block in bank 1 (the layout attributes below).

What a comment here says about a value:
  (no remark)   read from the V6 image at the place the A08 fact maps to (instruction pairing of the two listings, A08
                -> V6 and A08 -> V11 -> V6 agreeing; literal words; identical content), and c06_check_table.py finds
                the bytes / checksum given here
  (a remark)    not settled by the pairing alone: read in both listings at that place (the remark says what was read)
  DERIVED       not a fact read from the image alone: made by a rule from such facts (the rule is named)
  UNSURE        a value is given, but it is not established (the reason is given): do not build on it unchecked
  None          V6 has no counterpart: a source that names it stops the build (tools/build_patch.py
                write_target_header), which is what it must do

The multimeter: V6 drives a different meter (framed commands with a checksum, new function numbers, new ranges).
fw_dmm_cmd, fw_dmm_click and FW_DMM_FRAME have no counterpart (None), and the meter state is UNSURE: meter.c's own
meter screen, the meter on the scope screen and the meter log cannot be built for this target as they are
(c06_table.md, "The multimeter"). So the c06 build leaves them out (fw/meter.c, sensor.c, keypad.c under FW_TARGET_C06,
c06_port.md): a None entry gets no FWA_ name in fw_target.h (tools/build_patch.py), so a compiled use of one stops the
compile, and no UNSURE value is in the build's objects (scripts/c06_unsure_check.py).
"""
NAME = "c06"
PROGRAM = "C06"
VERSION = "V6.1.0"                                   # as the build's messages name the stock application
MODEL = "HDS2202SE_LSc"                              # the package's model field (the bootloader compares it with factory block +0x3C)
# The stock inputs, from the project root. The package is application-only: its FPGA slot is empty (type 0), so there
# is no stock FPGA part to copy and only an application-only package can be made for this target.
# scripts/c06_extract.py unpacks the package into external/c06_extracted/ the way a08_extract.py does for A08 (it was
# not run into the project: the scripts decode the package in memory). OWON's files: never published.
STOCK_UPP = "owon_firmwares/Scope_HDS200_V6.1.0/Scope.upp"   # 643,912 bytes, SHA-256 afa65e9d...42a6 (decoded 7356f457...28c6)
STOCK_APP = "external/c06_extracted/mcu_app.bin"
STOCK_DATA = "external/c06_extracted/sram_init.bin"
STOCK_HEADER = "external/c06_extracted/header.bin"
STOCK_FPGA = None                                    # the package's slot 0 is empty: no bitstream (v6_package.txt)

BASE = 0x0800D000
# ---- the layout of the board (new names; a05 / a08 have none of them: their board is the 512 KB / 64 KB one) ----
APP_BASE = BASE                                      # vector table: initial SP 0x20017FC8, reset 0x0800D205; main sets VTOR to 0x0800D000 (0x0804197A: mov.w r1,#0xD000)
FLASH_SIZE = 0x100000                                # the program's own data reaches 0x080AA280, its page literals 0x080FC000 / 0x080FD000: a 1 MB part (two 512 KB banks)
# RAM: the program needs 0x17FC8 bytes (zero fill to 0x20017FC8), more than any 64 KB part; 96 KB is the GD32F303's
# size at 1 MB of flash and what V11's device_info.bin (the sister board) reports. INFERRED, not read from an HDS320S.
RAM_SIZE = 0x18000
APP_LEN = 643712                                     # = STOCK_LEN: OWON's section, = the region table's end (0x080AA280) - BASE
PARAM_PAGE = 0x080FC000                              # the parameter page: the param save 0x080452AC (literal 0x080452C8), its copy to RAM 0x08044A0C (0x080FC00C)
FACTORY_BLOCK = 0x080FD000                           # the factory block (model, version, serial, calibration; 0x698 bytes used): 3 literals (FW_FLASH 0x0807D800)
STACK_TOP = 0x20017FC8                               # initial SP = vector 0 = the end of the zero fill (region table 0x080A9F70, 2nd entry)
# The stock stack: STACK_TOP - 0x400 .. STACK_TOP. INFERRED: the highest .bss object the code names is the text buffer
# 0x20017BB8 (sprintf "%.2f", 0x08049D5A) and nothing between it and the SP; 16 bytes for it leave 1,024 (A05, A08: 1 KB).
STACK_SIZE = 0x400
BSS_END = STACK_TOP                                  # the stack is the zero fill's last object; microlib start (__main: SP, __scatterload, main), no heap set up
RAM_FREE = 56                                        # bytes of RAM above the stack, STACK_TOP .. 0x20018000 (= RAM below): all there is outside the stock .bss
# The application slot: what the bootloader erases before it writes a package's application. UNSURE: 0x080ED000 is the
# end of V11's bootloader's erase range (the sister board's dump: 0x0800D000..0x080ED000, analysis/firmware_compare/
# v11_hds242s_full_dump.md 3). This program fits that bootloader exactly (base, the two pages it names), but the
# HDS320S bootloader itself has never been read. The bootloader has no size check (bootloader.md 3.5; V11's the same),
# so an application section may be longer than OWON's 643,712 bytes, up to the erase range's end; what lies beyond the
# range is not erased and would be programmed over old contents (no error is reported: the FMC status is ignored).
SLOT_END = 0x080ED000
STOCK_LEN = 643712
STOCK_SHA256 = "492b3d0d30018cc98a7672c67681adc8a9563875cea6173c4cba530a25c9adf5"
DATA_SHA256 = "f0c1e349647ace065fa5ec93c07e18501f6fb474eeaeba0209423784d5b7c087"
DATA_LEN = 0x904                                     # a08: 0x868. The .bss starts at 0x20000904 and ends at the stack top 0x20017FC8

# ---- where patch code and constants may live: (region name, its output section, from, to) ----
# The font, glyph and wave-table regions hold A08's bytes, 0x5FD4 higher (each once in the image). That they are unused
# is a05's analysis carried over, with a08's checks repeated on V6: the literals that reach the glyph and Bessel tables
# are the paired ones and the only words with those values (GLYPH_LITERALS, BESSEL_LITERALS), the text routines are
# A08's instructions (fw_draw_text, fw_text_width, the three glyph routines), the 2-byte character list is the same 227
# bytes. a08's FLASH11..FLASH21 (font 5 glyphs that no text can draw) are left out: font 5 draws only the multimeter's
# unit, whose table (A08 0x0804783C) is not in V6 any more - the meter is rewritten - so which glyphs V6 draws is not
# known. The region behind the image (FLASH10) is the large one; the regions inside it hold 87,128 bytes (the A08 build
# places 107,824), so a build uses the tail too.
REGIONS = [
    ("FLASH", ".text", 0x08050668, 0x08053970),      # the 18x18 CJK font
    ("FLASH2", ".text2", 0x080545D4, 0x08056D30),    # unused 12x12 CJK glyphs
    ("FLASH3", ".text3", 0x08068AA8, 0x0806A280),    # unused 2-byte UTF-8 glyphs 2..112 of font 3
    ("FLASH4", ".text4", 0x0806B1CC, 0x08074E0C),    # generator Bessel J / Y tables
    # DERIVED, a05's rules applied to V6's free pieces of the string pool (c06_pool.py):
    ("FLASH5", ".text5", 0x080A51F8, 0x080A8320),    # string pool: its largest free piece, from the first multiple of 4
    ("FLASH6", ".text6", 0x080A8324, 0x080A8F28),    # ... the first CJK code-point list behind its first 4 bytes, and the free piece behind it
    ("FLASH7", ".text7", 0x080A9804, 0x080A9E94),    # ... the other CJK code-point list behind its first 4 bytes, and the free piece behind it
    ("FLASH8", ".text8", 0x080A9410, 0x080A95D8),    # ... and what the moved English strings leave of their last piece
    ("FLASH9", ".text9", 0x0806AEF4, 0x0806AF4C),    # the 14-px 2-byte glyphs behind the SCPI table: 88 bytes (as a08)
    # The end of the slot, behind the stock image: 273,792 bytes, inside the erase range only if SLOT_END is right
    # (UNSURE above). Nothing of the stock program names an address in it: the only words of the image with values
    # from 0x080AA280 up are the two pages, the region table's own end word, and five constants A08 and V11 hold too
    # (0x080B0000, 0x080B0804, 0x080D0000 inside font / table data; 0x080C0000 a clock-register mask, 0x08047860;
    # 0x080FF000, a word no instruction loads).
    ("FLASH10", ".text10", 0x080AA280, SLOT_END),
]
TAIL = "FLASH10"
# Above the stock stack (initial stack pointer 0x20017FC8 = vector 0 = the end of the .bss): 56 bytes (a08 304, a05 536).
# No word of the code or of the initialised data names an address in it but the SP. Not emulated.
RAM = ("RAM", ".bss", 0x20017FC8, 0x20018000)
# Where the stock firmware builds its SCPI tree: node array 0x20000E3C (131 records of 16), link array 0x2000166C
# (131 records of 8; records 1..128 used). From the tree's first byte to the end of the last link the builder writes:
# 3,128 bytes, as a08 (c06_scpi.py: the stock builder run in unicorn on both images, the same 129 nodes as A08's,
# counters 129 / 128, the writes end at 0x20001A74). The 16 bytes behind it are the two link records no node uses; the
# next address the stock code uses is 0x20001A84 (the multimeter's block). The parser block below it is A08's moved by
# +0x9C (PARSER_STATE 0x20000904 .. REPLY_BUF 0x20000BE8 ..). NOT repeated for V6: ram2_risk.md's proof that no stock
# code writes into RAM2 (the bound of every writer of the parser block, the emulated run): UNSURE until it is.
RAM2 = ("RAM2", ".bss2", 0x20000E3C, 0x20001A74)
SCPI_SPARE = (0x20001A74, 0x20001A84)

# every literal that reaches the Bessel tables (the two routines paired with a08's), and the only words with these values
BESSEL_LITERALS = [(0x08010EB8, 0x0806B1CC), (0x080349C0, 0x0806B1CC),
                   (0x08010EBC, 0x0806FFEC), (0x080349C8, 0x0806FFEC)]
AMPALT_TABLE = 0x08074E0C                            # A08's 20,000 bytes there, once in the image
GLYPH_LITERALS = [(0x0803735C, 0x08068A3A), (0x08037784, 0x08068A3A), (0x08037E7C, 0x08068A3A),
                  (0x08037360, 0x0806A281), (0x0803778C, 0x0806A281), (0x08037B08, 0x0806A281),
                  (0x08037E80, 0x0806A281)]
# ---- strings ---------------------------------------------------------------------------------------
# 195 strings per language (a08: 190), all 1,560 table words valid. In every one of the 8 languages A08's 0..136 are
# V6's 0..136 and A08's 137..189 are V6's 142..194, the same bytes (c06_check_table.py compares all of them; the
# About lines differ only in their RAM address). New 137..141: "Center Fre", "Fre Scale", "Vertical", "Window",
# "AutoSetting" (V11 has the same five).
STR_TABLES, LANG_WORDS, ENGLISH = 0x0804EB60, 195, 1
POOL_LO, POOL_HI = 0x080A4820, 0x080A9F70            # the string pool: the lowest table pointer into flash, to the Keil region table
# found from the image and its initialised data by pool_plan()'s own search (c06_pool.py; c06_check_table.py repeats it)
POOL_FREE = [(0x080A50E3, 0x080A51F4), (0x080A51F6, 0x080A8320), (0x080A85F7, 0x080A8F28),
             (0x080A8F2B, 0x080A95D8), (0x080A96BB, 0x080A9800), (0x080A9D0E, 0x080A9E94)]
ENGLISH_MOVED = (157, 1847)                          # strings, bytes
# DERIVED (a layout, by a05's rule: small pieces from their first multiple of 4, smallest first; the strings, longest
# first, each into the first area with room, fill them to the byte): the 273-byte piece, the 325-byte piece, and the
# first 1,251 bytes of the 1,709-byte piece (FLASH8 is the rest of it).
STRING_AREAS = [(0x080A50E4, 0x080A51F4), (0x080A96BC, 0x080A9800), (0x080A8F2C, 0x080A940F)]
# The code-point lists of the 3-byte characters: (address, bytes with the end mark, the word of the initialised data
# that points at it): A08's two lists byte for byte (each once in the pool).
CJK_LISTS = [(0x080A8320, 727, 0x20000540), (0x080A9800, 1294, 0x2000053C)]
# ... and the two lists that stay: the 2-byte characters (A08's 227 bytes) and its one-entry twin
KEPT_LISTS = [(0x080A95D8, 227, 0x20000534), (0x080A8F28, 3, 0x20000538)]
LIST_LITERALS = [(0x08032AE8, 0x20000540), (0x08032AEC, 0x2000053C), (0x08032AF0, 0x20000534)]
# ---- the 14-px table of 2-byte UTF-8 glyphs: A08's 3,277 bytes, 0x5FD4 higher (once in the image) ----
GLYPH14 = (0x0806A281, 113, 29)
# DERIVED: from the first multiple of 4 inside entry 2, as a05; as long as RAM2 (3,128 bytes). 88 bytes stay behind it.
SCPI_TABLE = (0x0806A2BC, 0x0806AEF4)
SCPI_TABLE_SPARE = 0x0806AF4C                        # (the glyph table ends at 0x0806AF4E)
# the builder's call in the start-up wrapper (before, after), and the two literals through which the dispatcher
# and the child lookup reach the tree
SCPI_NOP = (0x0802060A, bytes.fromhex("fff7b5f9"), bytes.fromhex("00bf00bf"))     # bl 0x0801F978 -> nop; nop
SCPI_LITERALS = [0x0801BDE0, 0x08014930]

BL_SITE = 0x08019FDC
MAIN_SITE, SETTLE_FN = 0x08041A0E, 0x080179A8        # main's loop is A08's call for call, with two more calls at its end (0x08044A54(0), 0x08044B14)
KEY_SITE, KEY_FN = 0x080225CE, 0x08042C78            # key_task: bl scope_key_handler
DMM_KEY_SITE, DMM_KEY_FN = 0x080225D6, 0x0803930C    # key_task: bl the multimeter's key handler (its body is the rewritten meter's)
# set_pixel: the same 60 bytes as in a05 and a08 (so the same body, the same SHA-256)
PIXEL_SITE = 0x0803660C
PIXEL_OLD = bytes.fromhex("30b50446")
PIXEL_BODY_LEN = 56
PIXEL_BODY_SHA256 = "3f5d235b7dd307ed04b83277ded63cb84232b5af8de7007a203bd8f98bc98636"
# the display task's call of the scope renderer and of the multimeter renderer; the task's tail is a08's instruction
# for instruction (only the call targets differ: a new CRC)
RENDER_SITE, RENDER_FN = 0x08019FA8, 0x080433A8
DMM_SITE, DMM_FN = 0x08019FCC, 0x0804264C
TASK_TAIL = (0x08019F9A, 0x08019FE4, 0x4B39BF02)     # (from, to, crc32 with the bl at RENDER_SITE and BL_SITE zeroed)
STRIP_SITES = [
    (0x080312B4, bytes.fromhex("342d0020")),      # get_buffer's literal: the framebuffer is 0x20002D34 (word-aligned here: strip.h)
    (0x08019F30, bytes.fromhex("70b5")),          # display task: push {r4,r5,r6,lr}
    (0x080433A8, bytes.fromhex("10b50446")),      # scope-mode renderer entry
    (0x0803D7A0, bytes.fromhex("4af6aa20")),      # watchdog kick: movw r0,#0xAAAA
]
# The wave file's export: the caller's one call of the export routine (the call's 4 bytes are a05's and a08's)
CSV_SITE, CSV_FN = 0x08026426, 0x08025DBC
# Flash CRC routine: a08's instructions, the base literal 0x0800D000 (45 x 10 KB from it, 0x0800D000..0x0807D800, then
# 150 x 10 KB of the configuration flash; scratch: get_buffer(0), the framebuffer). (address, old, new): the old bytes
# are a08's. DERIVED, the new ones: a05's - pieces of 6 KB and 75 / 250 of them, the same totals as the stock
# routine's, so that the scratch use ends at 0x20004534, below STRIP_A_HASH 0x200052B4. The CRC covers the first
# 460,800 bytes of the slot only, as in the stock program (whose last 182,912 bytes it does not cover either).
CRC_BYTES = [
    (0x08032B16, 0x84, 0x44),     # add.w r0,r4,r4,lsl #2 -> lsl #1
    (0x08032B22, 0x20, 0xC0),     # add.w r1,r5,#0x2800 -> #0x1800
    (0x08032B2E, 0x20, 0xC0),     # mov.w r1,#0x2800 -> #0x1800
    (0x08032B3A, 0x2D, 0x4B),     # cmp r4,#45 -> #75
    (0x08032B44, 0x84, 0x44),     # add.w r0,r4,r4,lsl #2 -> lsl #1
    (0x08032B4E, 0x20, 0xC0),     # mov.w r2,#0x2800 -> #0x1800
    (0x08032B5C, 0x20, 0xC0),     # mov.w r1,#0x2800 -> #0x1800
    (0x08032B68, 0x96, 0xFA),     # cmp r4,#150 -> #250
]
CRC_FN = (0x08032B00, 0x08032B6A, 0xCE8DB41D)        # (from, to, crc32 of the stock bytes)
# USB packet splitter: `cmp r0,#0x23; bne next` (the same 4 bytes as in a05 and a08)
HASH_SITE, HASH_OLD, HASH_NEW = 0x0801F856, bytes.fromhex("232817d1"), bytes.fromhex("232817e0")
# Factory defaults (the routine at 0x0803BCE0, a08's 46 instructions): the settings offsets are a08's + 8:
#   movs r1,#3; ldr r0,=settings; strb r1,[r0,#0x165]      (backlight time: Unlimited)
#   movs r1,#1; strb r1,[r0,#0x166]; strb r1,[r0,#0x168]   (menu time; shut-off: 30 min)
AUTO_OFF_SITE = 0x0803BD0C
AUTO_OFF_BEFORE = bytes.fromhex("0321" "1548" "80f86511")      # the three instructions in front of it
AUTO_OFF_OLD = bytes.fromhex("0121" "80f86611" "80f86811")
AUTO_OFF_NEW = bytes.fromhex("80f86811" "0121" "80f86611")     # DERIVED: a05's reordering with V6's two store instructions
# Start-up (0x08043A6C): a08's instructions with two more (`mov.w r0,#0x1F4; bl delay` at 0x08043B6C, behind both
# paths, far from the site):
#   0x08043A76  FPGA table[0x8C] = 1; parameter page to RAM (0x08044A0C)
#   0x08043A92  ldr r0,=0x200000B8; ldr r0,[r0]; movw r1,#0x359; cmp r0,r1; beq reset      the key chord
#   0x08043A9E  bl 0x080449B4; cbz r0, reset                                               settings load
#   0x08043AA4  ldr r0,=0x20001AE8; ldr r0,[r0,#4]          <- these 4 bytes
#   0x08043AA8  cbnz r0, reset
#   0x08043AAA  the normal start, a08's calls; b 0x08043B0C
#   0x08043AD4  reset: upgraded = 0; bl 0x080452AC; bl 0x0803BCE0; ...
#   0x08043B0C  a08's new code: factory-block flags (+0x84 at settings +0x28C: the second LCD init 0x0801E800), 500 ms
# The routines, each from its entry to the next routine (crc32 of the V6 bytes; each a08's instructions):
KEEP_SITE = 0x08043AA4
KEEP_OLD = bytes.fromhex("61484068")
KEEP_STOCK = [(0x08043A6C, 0x08043C34, 0x85DA81E7, "start-up FUN_08043A6C"),
              (0x080449B4, 0x08044A0C, 0xC12D0BF5, "settings load FUN_080449B4"),
              (0x08044A0C, 0x08044A24, 0x6DF6CCA0, "parameter page to RAM FUN_08044A0C"),
              (0x080452AC, 0x080452D0, 0xB124FF25, "parameter page save FUN_080452AC"),
              (0x0801E6F8, 0x0801E780, 0x8AA53780, "SPI1 set-up FUN_0801E6F8"),
              (0x0803BCE0, 0x0803BD64, 0xE7A84E99, "factory reset FUN_0803BCE0")]

# (address, expected original word, new symbol). The three tables (labels 0x0804E1FC, keys 0x0804EA58, enter
# 0x0804EADC) have a08's 33 words each; menu 6 of page 0 is empty in all three. The enter routine is rewritten
# (FW_ROUTINES 0x0801CC60: the same five stores through a helper).
TABLE_PATCHES = [
    (0x0804EAEC, 0x0801EE63, "save_menu_enter"),    # enter  [page 0][menu 4]
    (0x0804E20C, 0x0801EDC5, "save_menu_label"),    # labels [page 0][menu 4]
    (0x0804EA68, 0x0801EB5D, "save_menu_key"),      # keys   [page 0][menu 4]
    (0x0804EAF4, 0x00000000, "decode_menu_enter"),  # enter  [page 0][menu 6]
    (0x0804E214, 0x00000000, "decode_menu_label"),  # labels [page 0][menu 6]
    (0x0804EA70, 0x00000000, "decode_menu_key"),    # keys   [page 0][menu 6]
]
# SCPI tree builder (0x0801F978): the four nodes are still setter-only root nodes, each name occurs once (c06_scpi.py).
# (old name, movs addr, mov addr, literal addr, original setter, new handler, name addr, new name). The :VIDEO setter
# 0x08045875 is the builder's literal; it is not the routine the pairing gives for a08's (0x080458DC): V6 has another one.
SCPI_PATCHES = [
    (b"SECurity", 0x08020120, 0x08020126, 0x0802039C, 0x0801E4D1, "scpi_decode", 0x080203A0, b"DECode"),
    (b"VIDEO",    0x080201DC, 0x080201E2, 0x08020480, 0x08045875, "scpi_snap",   0x08020484, b"SNAP"),
    (b"VOLFULL",  0x080201E8, 0x080201EE, 0x0802048C, 0x080459A1, "scpi_memory", 0x08020490, b"MEMory"),
    (b"SERial",   0x080200E2, 0x080200E8, 0x08020354, 0x0801E541, "scpi_noop",   0x08020358, b"SERial"),
]
# FPGA write helpers: (address, original first 4 bytes, replacement target); the helpers are a08's bytes
HELPER_PATCHES = [
    (0x08016F7A, bytes.fromhex("10b54204"), "trace_w16"),   # push {r4,lr}; lsls r2,r0,#17
    (0x08016F86, bytes.fromhex("10b54204"), "trace_w32"),   # push {r4,lr}; lsls r2,r0,#17
    (0x08016FA4, bytes.fromhex("30b54104"), "trace_w48"),   # push {r4,r5,lr}; lsls r1,r0,#17
    (0x08016FCC, bytes.fromhex("42044ff0"), "trace_w16"),   # lsls r2,r0,#17; mov.w r3,#0x60000000
]

# ---- further facts of the stock image that the build's functions rely on --------------------------
DATA_BASE = 0x20000000
ABOUT_LINES = [(166, 0x20002B3E), (167, 0x20002B70), (168, 0x20002BA2), (169, 0x20002BD4)]
STR_LANGS = 8
FLUSH_FN = 0x08041040                                # what the display task's bl at BL_SITE calls
FAR_REGION = "FLASH4"
SCPI_TABLE_REGION = "FLASH9"                         # exactly SCPI_TABLE[1]..SCPI_TABLE_SPARE
SCPI_MAX_NODES = 131                                 # the builder's clear loop: `cmp r4,#0x83`; add_node refuses from 0x81 on (both as a08)


# ---- the SCPI tree: what experiments/ram/scpi_table/scpi_emu.py relies on --------------------------
# 129 nodes with the root, the same paths as A08's (c06_scpi.py). scpi_emu.py itself maps a 512 KB / 64 KB machine and
# cannot run this image as it is.
class SCPI_EMU:
    MAIN = 0x08041978
    MAIN_CALLS_WRAPPER = 0x0804198E         # bl 0x08020608
    MAIN_AFTER_WRAPPER = 0x08041992
    WRAPPER = 0x08020608                    # push {r4,lr}; bl builder; pop {r4,pc}
    WRAPPER_BL = 0x0802060A
    WRAPPER_RET = 0x0802060E
    BUILDER = 0x0801F978                    # builds the tree
    ADD_NODE = 0x0802A79C                   # add_node(parent, name, setter, query) -> node index (a08's bytes)
    CMD_LOOP = 0x0801E344                   # main-loop task: runs every ready command slot
    QUEUE = 0x08016D2C                      # queue_command(text, source)
    DISPATCH = 0x0801BD64                   # tree walk + handler call
    LOOKUP = 0x080148D0                     # find a child by name
    CALL_QUERY = 0x0801BDAA                 # blx r0   (query handler)
    CALL_SET = 0x0801BDC6                   # blx r1   (setter)
    LIT_DISPATCH = 0x0801BDE0               # literal: node array base, dispatcher
    LIT_LOOKUP = 0x08014930                 # literal: node array base, child lookup
    LIT_BUILDER = 0x0801FD70                # literal: node array base, builder's clear loop
    LIT_ADD_NODES = 0x0802A888              # literal: node array base, add_node
    LIT_ADD_NNODES = 0x0802A88C             # literal: address of the node counter (0x20000084; a08 0x2000009C)
    LIT_ADD_NLINKS = 0x0802A890             # literal: address of the link counter (0x20000088; a08 0x200000A0)
    LIT_ADD_LINKS = 0x0802A894              # literal: link array base (0x2000166C), add_node
    NODE_SIZE, LINK_SIZE = 16, 8
    PARSER_STATE = 0x20000904               # command slots, parser state, reply buffer, error FIFO (the first object of the .bss)
    REPLY_BUF = 0x20000BE8
    ARG_BUF = REPLY_BUF - 0x37
    # handlers reached without the tree; a dispatch run stops at their entry too
    OTHER_HANDLERS = {
        0x0802065C: "INTernal",             # hidden :INTernal:* handler
        0x0801F8BC: "star",                 # *IDN / *RST / *ODN dispatcher
        0x080208DC: "send_reply",           # reply transmit (USB / USART)
        0x0803D3D0: "after_set",            # menu redraw request after an accepted setter
    }
    # (address, expected bytes): the instructions the harness and the patch rely on
    CODE_SITES = [
        (WRAPPER, bytes.fromhex("10b5"), "wrapper: push {r4,lr}"),
        (WRAPPER_RET, bytes.fromhex("10bd"), "wrapper: pop {r4,pc}"),
        (BUILDER, bytes.fromhex("2de9f047"), "builder: push {r4-r10,lr}"),
        (ADD_NODE, bytes.fromhex("2de9f041"), "add_node: push {r4-r8,lr}"),
        (DISPATCH, bytes.fromhex("70b50024"), "dispatcher entry"),
        (CALL_QUERY - 2, bytes.fromhex("48688047"), "dispatcher: ldr r0,[r1,#4]; blx r0"),
        (CALL_SET - 6, bytes.fromhex("81680948373888 47".replace(" ", "")), "dispatcher: ldr r1,[r0,#8]; ...; blx r1"),
        (LOOKUP, bytes.fromhex("70b50546"), "child lookup entry"),
        (CMD_LOOP, bytes.fromhex("10b50024"), "command loop entry"),
        (MAIN_CALLS_WRAPPER, None, "main: bl wrapper"),
    ]


# ---- ... and what the rework itself relies on (ram_scpi.py; static_scan.py's own report) ----------
class SCPI_REWORK:
    # functions the rework relies on, byte-exact: (start, end, first 16 hex digits of the sha256 of the stock bytes).
    # Each is a08's instruction for instruction; add_node is a08's byte for byte (its literals' values are equal).
    FUNCTIONS = {
        "dispatcher FUN_0801BD64": (0x0801BD64, 0x0801BDE0,
                                    "839e21d9285c2cfc"),
        "child lookup FUN_080148D0": (0x080148D0, 0x08014928,
                                      "a2c7c9113ad5844c"),
        "add_node FUN_0802A79C": (0x0802A79C, 0x0802A888,
                                  "bd44c924354d53c1"),
        "command loop FUN_0801E344": (0x0801E344, 0x0801E3B2,
                                      "91d1df3e335f8f25"),
    }
    ADD_NODE_FN = "add_node FUN_0802A79C"           # the key of add_node in FUNCTIONS
    BUILDER_END = 0x0802058C                        # builder code + its literal pools (names) end here (the next routine)
    MAIN_END = SCPI_EMU.MAIN + 0xC8                 # main with its literal pool (a08 0xB8: V6's main has three calls more)
    # every ldr that loads the node array base, per function: (instruction address, literal address)
    LITERAL_LOADS = [(0x0801BD6A, SCPI_EMU.LIT_DISPATCH), (0x0801BDA2, SCPI_EMU.LIT_DISPATCH),
                     (0x0801BDBA, SCPI_EMU.LIT_DISPATCH), (0x0801490E, SCPI_EMU.LIT_LOOKUP)]
    DISPATCH_CALLER = 0x0801F79C                    # the one bl of the dispatcher, and of the child lookup
    LOOKUP_CALLER = 0x0801BD80
    # static_scan.py's report (not the build). CODE_END: DERIVED, the word that points at the same string "end" as
    # a08's 0x080477AC, in the same run of command-name pointers (the code itself ends at 0x0804D380). PATCH_CODE:
    # DERIVED, the V6 places of a05's four regions (no patch has been installed on this program).
    CODE_END = 0x0804D43C
    PATCH_CODE = [(0x08050668, 0x08053970), (0x080545D4, 0x08056D30), (0x08068AA8, 0x0806A280), (0x0806B1CC, 0x08074E0C)]
    DISPATCH_SPAN = (0x0801BD64, 0x0801BDEC)
    LOOKUP_SPAN = (0x080148D0, 0x08014934)


# ---- for the patch's sources (tools/build_patch.py write_target_header, tools/target_check.py) ----------------------
# Every stock address fw/*.h and fw/*.c name, a05 -> c06 (a08.py's entries, each through its A08 value; c06_table.md,
# c06_table.txt per entry: the two pairing routes, whether the routine's instructions are A08's in step).
# 267 entries: 218 with no remark, 24 read by hand, 11 DERIVED, 11 UNSURE (the multimeter's state and step), 3 None.
FW_ROUTINES = {
    0x0803EC00: 0x0804341C, 0x0800D100: 0x0800E998, 0x0800D20A: 0x0800EAA2, 0x0800D36A: 0x0800EC02,
    0x0800D3F0: 0x0800EC88, 0x0800EA4C: 0x080102E4, 0x0800EB0C: 0x080103A4, 0x0800FF30: 0x08011874,
    0x0800FFD8: 0x0801191C, 0x08010628: 0x08011F6C, 0x0801067C: 0x08011FEC, 0x080106B0: 0x08012020,
    0x080126F0: 0x0801408C, 0x080128A0: 0x0801423C, 0x08012B38: 0x080144D4, 0x08013DF0: 0x080157A0,
    0x08013E64: 0x08015814, 0x08013FA8: 0x08015958, 0x080155EA: 0x08016F4A, 0x0801561A: 0x08016F7A,
    0x08015626: 0x08016F86, 0x08015C14: 0x08017574, 0x08015C94: 0x080175F4, 0x08016048: 0x080179A8,
    0x080167C0: 0x08018120, 0x08016D8C: 0x080186EC, 0x0801858C: 0x08019F30, 0x0801AFE4: 0x0801CDC8,
    0x0801C048: 0x0801DEDC, 0x0801E6A4: 0x080208DC, 0x0801E6EC: 0x08020924, 0x08021468: 0x08023688,
    0x080214B0: 0x080236D0, 0x08021E70: 0x08023FB4, 0x08021F08: 0x0802404C, 0x08023B18: 0x08025C00,
    0x08023CD4: 0x08025DBC, 0x080242C4: 0x080263AC, 0x080247B4: 0x080268B0, 0x08024A94: 0x08026B90,
    0x08027C68: 0x08029E64, 0x0802EB2C: 0x08031294, 0x0802ECEC: 0x080318A0, 0x0802ED74: 0x08031944,
    0x0802ED9C: 0x0803196C, 0x0802F1F8: 0x08031DA4, 0x0802F6D4: 0x08032280, 0x0802FCEC: 0x08032948,
    0x0802FCFC: 0x08032958, 0x08030420: 0x0803311C, 0x080329F0: 0x08035888, 0x08033B40: 0x080369D8,
    0x08033B60: 0x080369F8, 0x080340C4: 0x08036F5C, 0x08034B54: 0x080379EC, 0x08037800: 0x0803AC24,
    0x08037820: 0x0803AC44, 0x080381FC: 0x0803B620, 0x08038372: 0x0803B796, 0x08038542: 0x0803B966,
    0x08038698: 0x0803BABC, 0x080391BC: 0x0803D3D0, 0x080391D8: 0x0803D3EC, 0x080391F8: 0x0803D414,
    0x08039238: 0x0803D454, 0x080392BC: 0x0803D4D8, 0x080392EC: 0x0803D50C, 0x08039350: 0x0803D570,
    0x080394CC: 0x0803D7A0, 0x08039674: 0x0803D948, 0x08039B34: 0x0803DE98, 0x0803A39C: 0x0803E73C,
    0x0803B218: 0x0803F618, 0x0803B264: 0x0803F664, 0x0803C3B0: 0x08040794, 0x080410A0: 0x08045DA8,
    0x0803CC5C: 0x08041040, 0x0803E3F4: 0x08042B98, 0x0803E4B0: 0x08042C5C, 0x0803E4C4: 0x08042C78,
    0x0803EB9C: 0x080433A8, 0x0803FE94: 0x08044710, 0x0804046C: 0x08044EFC, 0x0804048C: 0x08044F1C,
    0x0804049C: 0x08044F2C, 0x080404D4: 0x08044F64, 0x080407A8: 0x080452F8, 0x080409C4: 0x08045514,
    0x080412D0: 0x0804607C, 0x080412F4: 0x080460AC, 0x08041318: 0x080460D0, 0x080421DC: 0x08047034,
    0x080424BC: 0x0804733C, 0x08042C5C: 0x08047B8C, 0x08042E9C: 0x08047DCC, 0x08042EB0: 0x08047DE0,
    0x08043146: 0x0804808E, 0x080437DC: 0x08048724, 0x08044A8C: 0x0804A7B4, 0x080473F8: 0x0804D218,
    0x08047480: 0x0804D2A8,
    0x0802C3D8: 0x0802E7B4,     # fw_gen_out: A08's 35 instructions in step; the :CHANnel setter word of the builder's pool (0x08020334) holds it
    0x0800D01C: 0x0800E8B4,     # d_mul: the 228 bytes are A08's byte for byte; 393 of 394 paired calls (the other one lands on f2d at a conversion V6 put in)
    0x0801425C: None,     # None: fw_dmm_cmd: no counterpart. A08's routine (relay / GPIO configurations 0..7, one byte n-8 to the meter chip for 8..14) is gone with its eight configuration routines (0x08014148..0x08014358); V6 talks to its meter in framed commands (c06_table.md, the multimeter)
    0x0801506C: None,     # None: fw_dmm_click: no counterpart. A08's 150 x (FPGA table[0x77] = 1, 1 ms, = 0) is not in V6: of A08's 13 users of table[0x77] the two in this routine have no partner, the other 11 pair
    0x0801509C: 0x08016918,     # UNSURE: fw_dmm_step: the routine main calls at the same place (0x080419CE; A08 0x0803D6DA), with A08's guard (mode byte == 2, the 100 ms countdown 0x20000090, two 0x34-byte buffers cleared); its body is new (a new meter protocol: 37 of 119 instructions paired with V11). What meter.c's use of it does on V6 is not established
    0x08019EA4: 0x0801BCA4,     # fw_dmm_start: entry and calls paired; its body is new: (1) bl 0x08039BA4 (new meter code), then the board's power on (0x0801BBEC(1), A08 0x08019668) - no 500 ms, no byte 0xEE, no configuration 0 as in A08; (0) the power off
    0x0801BB10: 0x0801D9A4,     # fw_draw_label: A08's 44 instructions in step; 414 of 416 paired calls (the 2 others land in rewritten meter code)
    0x0801C800: 0x0801E698,     # fw_set_sweep: A08's 36 instructions in step; the setter word of :TRIGger:SWEep in the builder's pool (0x0801FF20) holds it
    0x0801C96A: 0x0801EB5C,     # fw_save_key: the menu key table's word [page 0][menu 4] (0x0804EA68) holds it; A08's instructions but one branch (reference save) with two more calls (0x08041C6A -> 0x0803CA38, 0x08041C7A -> 0x0804A364(0)) in place of a b
    0x0801CBC0: 0x0801EDC4,     # fw_save_label: the label table's word [page 0][menu 4] (0x0804E20C) holds it; A08's instructions in step up to the routine behind it
    0x0801CC60: 0x0801EE62,     # fw_save_enter: the enter table's word [page 0][menu 4] (0x0804EAEC) holds 0x0801EE63. Rewritten: push; bl 0x08031068(1, 1, 1, 0, [sp] 1); pop - and 0x08031068 makes exactly A08's five stores (redraw records +0x1A2 +0x1AE +0x1BA +0x1C6 +0x18A of 0x20002750 = 1 1 1 0 1)
    0x08020610: 0x0802282C,     # fw_tb_step: A08's 127 instructions and one more call before its end (0x0803C684, new code that reads the new settings fields +0x1EC / +0x1F0)
    0x0802392C: 0x08025A10,     # fw_ch_vdiv_step: A08's 78 instructions and one more call before its end (0x08049640, a routine A08 has no partner for)
    0x080304D0: 0x080331D0,     # fw_delay_ms: A08's 8 instructions in step; 130 of 131 paired calls
    0x08035B7C: 0x0803930C,     # fw_dmm_key: entry and the key task's call paired (DMM_KEY_SITE); the body is the rewritten meter's (755 instructions, A08 881)
    0x08037594: 0x0803A9B8,     # fw_update_arm: A08's 11 instructions in step (USB byte settings +0x169 = 0, fw_usb_apply 0x08023FB4, param +8 = 1, param save 0x080452AC); the pairing's entry 0x0803A954 is the routine in front of it; one call 0x080413DE
    0x0803B318: 0x0803F718,     # fw_cursor_time_text: A08's 95 instructions in step; 3 of 3 paired calls
    0x0803B474: 0x0803F874,     # fw_trig_level_text: A08's 134 instructions in step; 3 of 4 paired calls (the other lands on fw_hpos_text)
    0x0803DABC: 0x0804215C,     # fw_recall_meas: push {r4,lr}, A08's 21 instructions, then the tail A05 has and A08 dropped (bl 0x08018864, a model test; if 1: bl 0x0804A180); called by the start-up (0x08043AC6) and the setup recall (0x08044EA0) as in A08; the pairing's 0x0804215E is its second instruction
    0x0804312C: 0x08048074,     # fw_usart_int_off: A08's bytes; 4 of 5 paired calls
    0x08047194: 0x0804CF78,     # fw_icon_usb: A08's instructions and one new branch (a model test, then the new settings byte +0x1E8) that draws through 0x08034148 instead
}
FW_RAM = {
    0x20001DD0: 0x20001ED0, 0x20001DE8: 0x20001EE8, 0x20001E30: 0x20001F30, 0x20000014: 0x20000014,
    0x20000084: 0x2000006C, 0x2000008C: 0x20000074, 0x200000C8: 0x200000B8, 0x20000120: 0x20000108,
    0x20000130: 0x20000118, 0x20000140: 0x20000128, 0x2000015C: 0x20000144, 0x20000160: 0x20000148,
    0x200001CA: 0x200001C2, 0x200001D0: 0x200001C8, 0x200001D8: 0x200001D0, 0x2000024C: 0x20000244,
    0x20000250: 0x20000248, 0x200002F4: 0x200002F4, 0x200002F5: 0x200002F5, 0x200002F6: 0x200002F6,
    0x200002F7: 0x200002F7, 0x200002F8: 0x200002F8, 0x20000398: 0x20000398, 0x200003A0: 0x200003A0,
    0x200003A8: 0x200003A8, 0x20000494: 0x2000049C, 0x20000498: 0x200004A0, 0x200004F2: 0x200004FA,
    0x200004F8: 0x20000500, 0x20000500: 0x20000508, 0x20000501: 0x20000509, 0x2000050A: 0x20000512,
    0x2000051F: 0x20000527, 0x20000540: 0x2000054C, 0x20000541: 0x2000054D, 0x2000061C: 0x20000628,
    0x20000AE1: 0x20000BB1, 0x20000B14: 0x20000BE4, 0x20000C31: 0x20000D01, 0x20001980: 0x20001AC8,
    0x200019E8: 0x20001AE8, 0x200019EC: 0x20001AEC, 0x20001B48: 0x20001C48, 0x20001BE0: 0x20001CE0,
    0x20001BE8: 0x20001CE8, 0x20001C70: 0x20001D70, 0x20001C74: 0x20001D74, 0x20001C78: 0x20001D78,
    0x20001C7C: 0x20001D7C, 0x20001C80: 0x20001D80, 0x20001C99: 0x20001D99, 0x20001CD0: 0x20001DD0,
    0x20001CD1: 0x20001DD1, 0x20001CD2: 0x20001DD2, 0x20001CD3: 0x20001DD3, 0x20001D08: 0x20001E08,
    0x20001D09: 0x20001E09, 0x20001D10: 0x20001E10, 0x20001D20: 0x20001E20, 0x20001D30: 0x20001E30,
    0x20001D34: 0x20001E34, 0x20001D38: 0x20001E38, 0x20001D50: 0x20001E50, 0x20001D51: 0x20001E51,
    0x20001D54: 0x20001E54, 0x20001D58: 0x20001E58, 0x20001DBC: 0x20001EC0, 0x20001DC0: 0x20001EC4,
    0x20001DC1: 0x20001EC5, 0x20001DC2: 0x20001EC6, 0x20001DC4: 0x20001EC8, 0x20001DC5: 0x20001EC9,
    0x20001E50: 0x20001F68, 0x20001E78: 0x20001F90, 0x20001E8C: 0x20001FA4, 0x20001EA0: 0x20001FB8,
    0x20001EC8: 0x20001FE0, 0x20001EC9: 0x20001FE1, 0x20002510: 0x20002650, 0x20002520: 0x20002660,
    0x20002540: 0x20002680, 0x20002618: 0x20002758, 0x20002678: 0x200027B8, 0x20002684: 0x200027C4,
    0x2000272E: 0x2000286E, 0x20002782: 0x200028CE, 0x2000278E: 0x200028DA, 0x2000279A: 0x200028E6,
    0x200027A4: 0x200028F0, 0x200027A6: 0x200028F2, 0x200027A7: 0x200028F3, 0x20002910: 0x20002A68,
    0x20002914: 0x20002A6C, 0x20002924: 0x20002A7C, 0x2000C76C: 0x2000C8D0, 0x2000D80C: 0x2000D970,
    0x2000E854: 0x2000E9B8, 0x2000E8D4: 0x2000EA38, 0x2000F9CC: 0x2000FB2C,
    0x200003C1: 0x200003C1,     # UNSURE: FW_DMM_UNIT: paired accesses agree; its stock writers are the rewritten meter code
    0x200003C8: 0x200003C8,     # UNSURE: FW_DMM_RANGE: the place the block shift (-0x10 against A08) gives; one paired store (0x08039B70) is all V6 has there: no stock instruction reads it as the range label index any more
    0x200003C9: 0x200003C9,     # UNSURE: FW_DMM_HOLD: 17 of 18 paired accesses; written also by new meter code (0x08038368, 0x0803870C)
    0x200004C8: 0x200004D0,     # FW_KEY_CODE: the one literal of the key scan (V6 0x0803EA44, paired with A08 0x0803AB2C)
    0x20000858: 0x20000928,     # DERIVED: FW_SCPI_SRC_USB slot base: the parser block moved by +0x9C as one (PARSER_STATE 0x20000904, the other three entries in it +0x9C, every one sure)
    0x20001934: 0x20001A74,     # DERIVED: FW_SCPI_SPARE: RAM2's end, by the emulated builder (c06_scpi.py: link records 1..128 used, 0x2000166C + 8 * 129)
    0x20001944: 0x20001A8C,     # UNSURE: FW_DMM_FUNC (V6 stores the function number of a new table, 0x08041B0C, from the meter's frames): paired accesses agree; its stock writers are the rewritten meter code
    0x20001964: 0x20001AAC,     # UNSURE: FW_DMM_AUTO: paired accesses agree; its stock writers are the rewritten meter code
    0x20001965: 0x20001AAD,     # UNSURE: FW_DMM_REL: paired accesses agree; its stock writers are the rewritten meter code
    0x20001970: None,     # None: FW_DMM_FRAME: no counterpart found. No V6 instruction names 0x20001AB8 (the block shift's place), and the new meter parser stores no such word that was found
    0x20001C60: 0x20001D60,     # FW_MODE / FW_SETTINGS: 1,254 of 1,256 paired references (the 2 others in rewritten meter code); the settings load / save use movw #0x8A4 with this base
    0x20001C88: 0x20001D88,     # DERIVED: FW_CH_VDIV_W: settings +0x28 (channel record +0x18): offsets below +0x158 are A08's (2,155 of 2,157 votes over the block)
    0x20001C98: 0x20001D98,     # DERIVED: FW_CH_PROBE_A: settings +0x38 (channel record +0x28), by the same field map
    0x20001DC8: 0x20001ECC,     # UNSURE: FW_DMM_VSEL: settings +0x16C by the field map (A08 +0x158..+0x1D9 are 8 higher); what V6's rewritten meter keeps there (V6 has ACmA / DCuA / mV functions) is not established
    0x20001DC9: 0x20001ECD,     # UNSURE: FW_DMM_ASEL: settings +0x16D, as FW_DMM_VSEL
    0x20001E4C: 0x20001F64,     # DERIVED: FW_SET_THEME: our spare byte +0x204, between the setup checksum (+0x200) and the factory block copy (+0x208); no V6 instruction names +0x204..+0x207 with a constant base and offset (V6's new settings stop at +0x1FD)
    0x20001E4D: 0x20001F65,     # DERIVED: FW_SET_STYLE: spare +0x205, as FW_SET_THEME
    0x20001E4E: 0x20001F66,     # DERIVED: FW_SET_MENUS: spare +0x206, as FW_SET_THEME
    0x20001E4F: 0x20001F67,     # DERIVED: FW_SET_METER: spare +0x207, as FW_SET_THEME
    0x20001ECA: 0x20001FE2,     # FW_ABOUT_MODEL flag: factory block copy (0x20001F68) + 0x7A; one paired access
    0x20001F97: 0x200020AF,     # FW_ABOUT_SUM_TEXT: factory block copy + 0x147; one paired pointer
    0x20002ABE: 0x20002C16,     # UNSURE: FW_DMM_VALUE: 3 of 4 paired literals (multimeter key handler, the meter's SCPI getter 0x08040098, 0x080463A6); what writes the text in V6 is the new meter code
    0x20002AC8: 0x20002C20,     # UNSURE: FW_DMM_REL_TEXT: 2 of 3 paired literals; written by the new meter code
    0x20002BD2: 0x20002D34,     # FW_FB: get_buffer(0)'s literal (0x080312B4, the only word of the image with this value); get_buffer(1) / (2) are 0x2000C334 / 0x2000C590 = FB + 38400 / FB + 39004, as in A08
    0x20005154: 0x200052B4,     # DERIVED: STRIP_A_HASH: strip.h's rule, the first aligned word behind the strip buffer (FB + 9600). The framebuffer is word-aligned here, so this is FB + 9600, not FB + 9602: strips.c's _Static_assert (STRIP_A_HASH == STRIP_A_FB + STRIP_BUF + 2) does not hold for this image
    0x2000D830: 0x2000D994,     # DERIVED: FW_FIL_BUF: FIL (0x2000D970, sure) + 36; f_open / f_write / f_sync / f_close / f_lseek are A08's code
}
FW_FLASH = {
    0x0801C860: 0x0801E6F8, 0x0802FEA4: 0x08032B00, 0x0803B695: 0x0803FB25, 0x0803DEA9: 0x0804264D,
    0x0803EB9D: 0x080433A9, 0x0804075C: 0x080452AC, 0x08047568: 0x0804D3A4, 0x08047B48: 0x0804DCE0,
    0x08047B50: 0x0804DCE8, 0x08047EA0: 0x0804E038, 0x08047EFF: 0x0804E09F, 0x08048268: 0x0804E410,
    0x080483F8: 0x0804E5A0, 0x08048A70: 0x0804EB60, 0x0807D800: 0x080FD000,
    0x08000000: 0x08000000,     # DERIVED: the MCU's flash base (bootloader vectors): not part of the program
    0x08052122: 0x080583FA,     # FW_DMM_DIGITS: A08's 5,600 bytes, once in V6; one paired literal
}
FW_EXTRA = {
    0x2000C7DC: 0x2000C940, 0x20001E64: 0x20001F7C, 0x20001F83: 0x2000209B,
}

# Numbers in the sources that are not addresses (c06_table.md "Numbers that are not addresses"):
STRINGS = 195                    # per language; fw_api.h STR_RAW ("no string, use the text") is this count: 0xC3 (405 of 405 paired label calls: a08 0xBE -> 0xC3)
# an a05 string number n is: n below 137; n + 5 for 137..181; n + 7 from 182 on (a05 -> a08: +2 from 182; a08 -> V6:
# +5 from 137). STRING_SHIFT has a08's one-step form and is exact for a05 numbers 0..181 only; STRING_SHIFTS has both
# steps. No source names a string from 182 on (a08_source_inventory.md 3); the highest is 0xB5 = 181.
STRING_SHIFT = (137, 5)
STRING_SHIFTS = ((137, 5), (182, 7))
# popup numbers (the first argument of fw_popup, the popup id byte): A08 -> V6 is the identity (c06_popups.py: 36 ids
# with a constant at 63 paired calls, every one the same; the drawing routine's table has ids 0..44 in both, the same
# strings per id), so a05 -> c06 is a05 -> a08: 0x00..0x19 the same; 0x1A..0x1E are 0x1D..0x21; 0x1F..0x27 are
# 0x24..0x2C. V6's 0x1B and 0x1C now have texts of their own (A08: none), raised by new code only.
POPUP_SHIFT = ((0x1A, 3), (0x1F, 5))
# label regions: A08 -> V6 the identity (346 of 350 paired calls with a constant r3; the 4 others are soft keys of two
# rewritten menus, the generator's and the meter's; the redraw records' block moved by +0x88 as one), so a05's rule of
# a08: regions 0..23 the same, a05 region r >= 24 is r + 1
REGION_SHIFT = (24, 1)
# the settings structure (a05 0x20001C60, a08 0x20001D18, here 0x20001D60). A08 -> V6 (c06_table.md, 3,141 of 3,144
# paired accesses): +0x000..+0x157 the same, +0x158..+0x1D9 8 higher, +0x1E0..+0x85C 0x20 higher, the checksum +0x860 ->
# +0x8A0. So from a05: below +0x158 the same; +0x15C..+0x169 4 higher (+0x160..+0x16D); +0x170..+0x1E1 the same (the
# generator block); the setup checksum +0x1E8 -> +0x200; our spare bytes +0x1EC..+0x1EF -> +0x204..+0x207; the factory
# block copy +0x1F0 -> +0x208. A setup file's block is 0x204 bytes (the recall 0x08044E3C and the save 0x08045520:
# `mov.w #0x204`; checksum at +0x200); the factory block 0x698 bytes (0x0801DF1A, 0x0801DF2E, 0x0804528C, 0x0804D32A);
# the whole structure 0x8A4 bytes with its checksum at +0x8A0 (the load 0x080449B6, the save 0x0804D2B0).
SETTINGS_SETUP_N = 0x204
SETTINGS_N = 0x8A4
FACTORY_BLOCK_N = 0x698
# probe ratio tables: a08's (the name table at 0x0804E038 is a08's 12 texts: 1X 10X 20X 100X 1000X 10000X, 1.0 0.1
# 0.05 0.01 V/A; fw_ch_probe_key's limits `movs #3 / #5 / #4` are a08's at the paired instructions)
PROBE_V_RATIOS = 6
PROBE_A_RATIOS = 4

# Three more addresses fw/fw_api.h names (a08.py FW_EXTRA): each the paired literal (the FATFS object; the two version
# texts at factory block copy + 0x14 and + 0x133).

# More numbers of this image that the patch's own code repeats.
# The wave file's export (0x08025DBC): a08's instructions, "%d,%.4f" a sample and "%.4f" the sample interval.
CSV_DECIMALS = 4
# The key task (0x0802251C) is a08's instruction for instruction: the scan first, a remote key takes its result's
# place, the remote byte cleared after the handler, kept when a waiting confirmation returns.
KEY_REMOTE_LATE = True
# `:PRACTISE:KEYSET n,m` stores m here (handler 0x08043E48, a08's instructions) and the arrow pacing routine 0x0803E96C
# (a08's) returns it while a remote key is handled; the only two literals with this value are those two routines'
# (0x0803EA28, 0x08043E94).
KEY_REMOTE_STEPS = 0x20000498

# ---- new in V6 (and V11), no a05 counterpart (2026-12-14, analysis/firmware_compare/c06_port.md "OWON's FFT") ---------
# V6 has V11's own FFT and Wave Calc (scripts/c06_fft.py: every V11 routine of c11_fft.md 5 paired into V6 with its
# calls; read in V6). tools/build_patch.py writes these into fw_target.h (FW_STOCK_FFT_ON, FW_STOCK_WCALC_ON,
# FW_STOCK_MEASURE_KEY0); fw/decode_ui.c and fw/scope_lists.c handle them as on c11 (c11_port.md 6). Read in V6:
#   settings +0x1E8 (0x20001F48): the main loop's FFT task 0x08044A54 (`movs r0,#0; bl` at 0x08041A1E, behind MAIN_SITE)
#     returns unless it is set and the scope runs (`ldrb.w r0,[r0,#0x1e8]; cbz`, fw_is_stopped 0x0803F618), then reads
#     4,096 samples through the FIFO register of table[0x37 + ch] (0x0804E09F) into 0x2000FB5C; the F1 toggle
#     0x0803CA6C flips it, the FFT off 0x0803CA38 stores 0 (and writes reg table[0x58] := 0 when it was 1). 16 V11
#     references of V11's +0x1E8 pair with this address, every one.
#   settings +0x15A (0x20001EBA): Wave Calc on / off 0x0804A364(r0) stores r0 there (`strb.w r4,[r0,#0x15a]`); its test
#     0x08040330 -> 0x08040340 reads it; the Wave Calc task 0x08044B14 (`bl` at 0x08041A24) returns while that test says
#     0 and reads the FIFOs every third pass. 2 of 2 V11 references pair.
STOCK_FFT_ON = 0x20001F48
STOCK_WCALC_ON = 0x20001EBA
# The last soft key pressed on the first page of menu 2 (Measure): 0x2000C8DC + 3 x menu + page, written by the soft-key
# dispatcher 0x080328B0 (`strb r2,[r3,r0]`, r3 = 0x2000C8DC + 3 x menu), read by 0x0803EB48 (page 0 of the current
# menu; 4 of 4 V11 literals of 0x2000C908 pair with 0x2000C8DC). The stock arrow handler with the focus on the cursors
# (0x08033688..0x080336BA) steps OWON's FFT when it is 2 (0x08018774 -> 0x0803C63C), Wave Calc when it is 3 (0x08018854
# -> 0x0804A198), the cursors otherwise (0x08015814): V11's code. The FFT and Wave Calc keys of that page show only when
# factory block +0x85 / +0x86 (settings +0x28D / +0x28E: 0x08018764, 0x08018864) are not 0; what an HDS320S holds there
# is not known (no unit read).
STOCK_MEASURE_KEY0 = 0x2000C8E2
