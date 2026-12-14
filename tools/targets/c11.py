"""Target c11: OWON's program V11.0.0 of the HDS242S_1 on the new 1 MB board (the program in a forum owner's full MCU dump,
owon_firmwares/mcu_20261214_043152/flash.bin; an A08 descendant with an FFT and a Wave Calc screen).

The same names as a05.py / a08.py (the model tables; read their comments for what each fact is and why the build needs
it), with the values of THIS stock image, and the board's layout attributes at the top (tools/targets/__init__.py
board()). How each value was found and checked is in analysis/firmware_compare/c11_table.md (scripts:
analysis/firmware_compare/scripts/c11_*.py; c11_check_table.py reads this file against the dump's program).
PC work only. 2026-12-14: built (tools/build_patch.py --target c11 -> fw/build_c11/) and run in the emulator, stock and
patched (analysis/firmware_compare/c11_port.md); never put on a scope. There is no OWON package of this program.

What a comment here says about a value:
  (no remark)   read from the V11 program at the place the A08 fact maps to (the A08 -> V11 instruction pairing of
                scripts/wec_lib.py on the whole program, literal words, identical content), and c11_check_table.py
                finds the bytes / checksum given here
  (a remark)    not settled by the pairing alone: read in both listings at that place (the remark says what was read)
  DERIVED       not a fact read from the image alone: made by a rule from such facts (the rule is named)
  UNSURE        a value is given, but it is not established (the reason is given): do not build on it unchecked
  INFERRED      a board fact that follows from read facts by the reason given, not read itself

What the sources take from this table (fw/fw_port.h; tools/build_patch.py write_target_header puts it into
<build>/fw_target.h): every address they name (FW_ROUTINES / FW_RAM / FW_FLASH / FW_EXTRA), the string count and
the shifts of string, popup and region numbers, the setup block's size, the probe ratio tables' lengths, the wave
file's decimals, and how the key task treats a remote key. What a table cannot give is a choice of the patch
(build_patch.py TARGET_OPTIONS): here RAM above the stack is 8 bytes (a08 304, a05 536), so the state block S and
every small variable must live in RAM2 (3,128 bytes); c11_table.md "RAM" has the numbers.

Two forms differ from a08.py and need the tools that read them: STRING_SHIFT has two steps (a tuple of (first, by)
pairs, the form POPUP_SHIFT has), and STOCK_UPP / STOCK_FPGA are None (no OWON package: the application is cut from
the dump, the header made from its fields; only an application-only package can be made).
"""
NAME = "c11"
PROGRAM = "C11"
VERSION = "V11.0.0"                                  # as the build's messages name the stock application (factory block +0x14 of the unit)
MODEL = "HDS242S_1"                                  # the package's model field: the bootloader compares it with factory block +0x3C; never "HDS200" (batch mode skips the checks)
# The stock inputs, from the project root. There is no OWON package of V11: the program is the owner's dump's bytes
# 0x0800D000..0x080A9DE0. Its length is OWON's OS section rule (section length = the second region-table entry's
# source word = the end of the packed RW data, word padded; it holds for A05 and A08: v11_package.py 2): 642,528
# bytes, all 0xFF behind it to the slot's end. scripts/c11_extract.py cuts it into external/c11_extracted/ (with the
# initialised data unpacked as armlink __decompress1 does, and a 200-byte header made from the known fields:
# "V11.0.0", "UpgradePack", slot 0 empty, slot 4 type 1, model "HDS242S_1"). Run with --write on 2026-12-14 for the
# c11 build (external/c11_extracted/, never published). The dump is private (it holds the owner's serial number and
# calibration in the factory block 0x080FD000, which the cut leaves out: c11_package_check.py looks for every 16-byte run
# of those pages in the packages and finds none); the c11_* scripts read it in place. OWON's files and the dump: never
# published. tools/build_patch.py also packs STOCK_APP with STOCK_HEADER as <build>/stock/Scope.upp (the way back).
STOCK_UPP = None                                     # no OWON package of this program exists here
STOCK_DUMP = "owon_firmwares/mcu_20261214_043152/flash.bin"   # 1,048,576 bytes, SHA-256 f8004ead...f5a5 (private)
STOCK_APP = "external/c11_extracted/mcu_app.bin"     # = STOCK_DUMP[0xD000:0xD000 + STOCK_LEN]
STOCK_DATA = "external/c11_extracted/sram_init.bin"  # the region table's first entry (0x080A9ACC) unpacked: DATA_LEN bytes
STOCK_HEADER = "external/c11_extracted/header.bin"   # made from fields (v11_package.py 3), not OWON's
STOCK_FPGA = None                                    # the FPGA bitstream is in the separate configuration flash, unread and none we hold

BASE = 0x0800D000
# ---- the layout of the board (a05 / a08 have none of these names: their board is the 512 KB / 64 KB one) ----
APP_BASE = BASE                                      # the bootloader's jump test, OS write and CRC use 0x0800D000 (x3); vectors: SP 0x20017FF8, reset 0x0800D205
FLASH_SIZE = 0x100000                                # device_info.bin of this unit: 1024 KB (two 512 KB banks; bank 1 from 0x08080000)
RAM_SIZE = 0x18000                                   # device_info.bin of this unit: 96 KB
# The application slot: the bootloader's OS install erases 0x0800D000..0x080ED000 (fmc_erase_range at 0x08006430,
# literals 0x080065B4 / 0x080065B0) and then programs as many bytes as the package's slot 4 says, 10 KB per chunk, with
# no size check (0x08006438..0x080064DC). So an application section may be longer than OWON's 642,528 bytes, up to
# SLOT_END - BASE = 917,504 bytes; beyond it nothing is erased (blank 0xFF on this unit up to the parameter page).
SLOT_END = 0x080ED000
PARAM_PAGE = 0x080FC000                              # literals 0x08045398 (param save), 0x08044AF0 (+0xC: copy to RAM)
FACTORY_BLOCK = 0x080FD000                           # 3 literals (0x0801E624, 0x08045378, 0x08045394); 0x678 bytes used of 12 KB
APP_LEN = 642528                                     # = STOCK_LEN: OWON's section (the build writes the whole slot: SLOT_END - BASE)
STACK_TOP = 0x20017FF8                               # vector 0 = __main's `ldr.w sp,=0x20017FF8` (0x0800D1F0) = the end of the zero fill
# The stock stack: STACK_TOP - 0x400 .. STACK_TOP. INFERRED: microlib start-up (__main: SP, __scatterload, b main; no
# heap set up), the stack is the zero fill's last object, and the highest .bss object the code names is the Wave Calc
# text buffer 0x20017BE8 (sprintf "%.2f", 0x08049C90): 16 bytes for it leave 1,024 (A05, A08: 1 KB).
STACK_SIZE = 0x400
BSS_END = STACK_TOP
RAM_FREE = 8                                         # 0x20017FF8..0x20018000: all the RAM outside the stock .bss
STOCK_LEN = 642528
STOCK_SHA256 = "762ae3740e19fd9499b72bab3633ec165a5f77a2f25f35bed3dd315fb72910d5"
DATA_SHA256 = "f1c930b1f595f53a805a971ddcf5945bb8f56b8febe87ddeb64fcc345be4cb49"
DATA_LEN = 0x90C                                     # a08: 0x868. The .bss starts at 0x2000090C and ends at the stack top 0x20017FF8

# ---- where patch code and constants may live: (region name, its output section, from, to) ----
# a08's arrangement, at V11's places: the font, glyph and wave-table regions hold A08's bytes 0x5CD0 higher (each once
# in the image; scripts/c11_glyphs.py). That they are unused is a05's analysis carried over, with a08's checks repeated
# on V11: the literals that reach the glyph and Bessel tables are the paired ones and the only words with those values
# (GLYPH_LITERALS, BESSEL_LITERALS), the routines that load them are A08's instruction for instruction, no other word
# of the program or its data points into any region, the 2-byte character list is the same 227 bytes, and the
# multimeter's unit table (A08 0x0804783C, here 0x0804D434) is the same 256 bytes behind one literal (font 5 draws
# only those units). The tail behind the program (FLASH10) is new and large: 274,976 bytes, inside the bootloader's
# erase range, blank in the dump, and no word of the program or its data points into it but the region table's own
# source word (0x080A9ADC = 0x080A9DE0). The A08 build's 107,824 bytes fit it alone; the regions inside the image are
# kept so that the build places code as on a08 (bank 0, the arrangement the a08 emulation ran). A layout with FLASH10
# alone would write no font / table bytes (a choice for tools/build_patch.py, not a fact of the image).
REGIONS = [
    ("FLASH", ".text", 0x08050364, 0x0805366C),      # the 18x18 CJK font
    ("FLASH2", ".text2", 0x080542D0, 0x08056A2C),    # unused 12x12 CJK glyphs
    ("FLASH3", ".text3", 0x080687A4, 0x08069F7C),    # unused 2-byte UTF-8 glyphs 2..112 of font 3
    ("FLASH4", ".text4", 0x0806AEC8, 0x08074B08),    # generator Bessel J / Y tables
    # The string pool (POOL_FREE below). DERIVED, a05's rules applied to V11's free pieces (as a08.py):
    ("FLASH5", ".text5", 0x080A4D44, 0x080A7E7C),    # string pool: its largest free piece, from the first multiple of 4
    ("FLASH6", ".text6", 0x080A7E80, 0x080A8A84),    # ... the first CJK code-point list behind its first 4 bytes, and the free piece behind it
    ("FLASH7", ".text7", 0x080A9360, 0x080A99F0),    # ... the other CJK code-point list (1,294 bytes, at the end of the pool) and the free piece behind it
    ("FLASH8", ".text8", 0x080A8F7C, 0x080A9134),    # ... and what the moved English strings leave of their last piece (440 bytes)
    ("FLASH9", ".text9", 0x0806ABF0, 0x0806AC48),    # the 14-px 2-byte glyphs behind the SCPI table: 88 bytes (a08: 88)
    ("FLASH10", ".text10", 0x080A9DE0, SLOT_END),    # the end of the slot, behind the stock image: 274,976 bytes (a08: 1,144); all in flash bank 1
    ("FLASH11", ".text11", 0x0805C018, 0x0805FC34),  # font 5 glyphs '!'..'@'
    ("FLASH12", ".text12", 0x0805FE18, 0x080603B8),  # font 5 glyphs 'B'..'D'
    ("FLASH13", ".text13", 0x08060780, 0x0806095C),  # font 5 glyphs 'G'
    ("FLASH14", ".text14", 0x08060B40, 0x080612C0),  # font 5 glyphs 'I'..'L'
    ("FLASH15", ".text15", 0x080614A4, 0x080623AC),  # font 5 glyphs 'N'..'U'
    ("FLASH16", ".text16", 0x08062590, 0x08064B20),  # font 5 glyphs 'W'..'j'
    ("FLASH17", ".text17", 0x08064D04, 0x08064EE0),  # font 5 glyphs 'l'
    ("FLASH18", ".text18", 0x080652A8, 0x08065484),  # font 5 glyphs 'o'
    ("FLASH19", ".text19", 0x08065668, 0x08065DE8),  # font 5 glyphs 'q'..'t'
    ("FLASH20", ".text20", 0x08065FCC, 0x08066750),  # font 5 glyphs 'v'..'y'
    ("FLASH21", ".text21", 0x08066934, 0x08067294),  # font 5 glyphs '{'..0x7F
]
TAIL = "FLASH10"
# Above the stock stack (initial SP 0x20017FF8 = vector 0 = the end of the zero fill): 8 bytes. Not zeroed at a start
# (the zero fill ends at the SP) and kept over a warm restart; no instruction names an address in it, the only words
# with its start's value are vector 0 and __main's literal. Too small for the state block S (520) and for the 16 bytes
# of small variables the a08 build keeps above its stack: on this target they all go to RAM2 (TARGET_OPTIONS).
RAM = ("RAM", ".bss", 0x20017FF8, 0x20018000)
# Where the stock firmware builds its SCPI tree: node array 0x20000E44 (A08 +0xA4; 131 records of 16), link array
# 0x20001674 (131 records of 8; records 1..128 used). From the tree's first byte to the end of the last link the builder
# writes: 3,128 bytes, as A08 (the builder is A08's instruction for instruction, every name and handler the paired one:
# the same 128 nodes and the root). The 16 bytes behind it are the two link records no node uses; the next address the
# stock code names is 0x20001A8C (the multimeter block, FW_DMM_FUNC - 8).
# What may live here: a05.py's rule at RAM2, under its three conditions (tools/target_check.py scpi_guards). Read on
# V11 (c11_table.md "RAM2"): the parser block below it is A08's moved up by 0xA4 (0x2000090C..0x20000E44); its writers
# are A08's instructions with the same bounds (the USART0 receive line's `cmp #0x23`: the highest stock write is
# 0x20000D2C, 280 bytes below RAM2, and nothing names 0x20000D2D..0x20000E3F); no instruction outside the tree's five
# functions names an address of RAM2, no FFT or Wave Calc code among them; the only stock write into RAM2 besides the
# dead builder is the C library's zero fill before main (__scatterload, handler 0x0802960C). Static evidence only: no
# emulated run of V11 (a08 had one).
RAM2 = ("RAM2", ".bss2", 0x20000E44, 0x20001A7C)
SCPI_SPARE = (0x20001A7C, 0x20001A8C)

# every literal that reaches the Bessel tables (A08's two routines), and the only words with these values
BESSEL_LITERALS = [(0x08010DD0, 0x0806AEC8), (0x08034F34, 0x0806AEC8),
                   (0x08010DD4, 0x0806FCE8), (0x08034F3C, 0x0806FCE8)]
AMPALT_TABLE = 0x08074B08                            # found by its 32 KB (A08's at +0x5CD0); named by two literals, as in A08
GLYPH_LITERALS = [(0x080378D0, 0x08068736), (0x08037CF8, 0x08068736), (0x080383F0, 0x08068736),
                  (0x080378D4, 0x08069F7D), (0x08037D00, 0x08069F7D), (0x0803807C, 0x08069F7D),
                  (0x080383F4, 0x08069F7D)]
# ---- strings ---------------------------------------------------------------------------------------
# 195 strings per language (a08: 190, a05: 188): numbers 0..136 are a08's (= a05's), 137..141 are new ("Center Fre",
# "Fre Scale", "Vertical", "Window", "AutoSetting": the FFT's), a08's 137..189 are 142..194. Checked text by text in all
# eight languages against a05 directly (c11_strings.py: 1,504 of 1,504 equal at the rule's number).
STR_TABLES, LANG_WORDS, ENGLISH = 0x0804E85C, 195, 1
POOL_LO, POOL_HI = 0x080A42C0, 0x080A9ACC            # the string pool (to the Keil region table)
# found from the image and its initialised data by pool_plan()'s own search, replicated on V11 (c11_pool.py)
POOL_FREE = [(0x080A4C2F, 0x080A4D40), (0x080A4D42, 0x080A7E7C), (0x080A8153, 0x080A8A84),
             (0x080A8A87, 0x080A9134), (0x080A9217, 0x080A935C), (0x080A986A, 0x080A99F0)]
ENGLISH_MOVED = (161, 1863)                          # strings, bytes
# DERIVED (a layout, by a05's rule: small pieces from their first multiple of 4; the strings, longest first, each
# into the first area with room, fill them to the byte): the 273-byte piece, the 325-byte piece, and the first
# 1,267 bytes of the 1,709-byte piece (FLASH8 is the rest of it).
STRING_AREAS = [(0x080A4C30, 0x080A4D40), (0x080A9218, 0x080A935C), (0x080A8A88, 0x080A8F7B)]
# The code-point lists of the 3-byte characters: (address, bytes with the end mark, the word of the initialised data
# that points at it): a08's two lists byte for byte (the second at the end of the pool, as in a08)
CJK_LISTS = [(0x080A7E7C, 727, 0x2000054C), (0x080A935C, 1294, 0x20000548)]
# ... and the two lists that stay: the 2-byte characters (the same 227 bytes as in a05) and its one-entry twin
KEPT_LISTS = [(0x080A9134, 227, 0x20000540), (0x080A8A84, 3, 0x20000544)]
LIST_LITERALS = [(0x0803305C, 0x2000054C), (0x08033060, 0x20000548), (0x08033064, 0x20000540)]
# ---- the 14-px table of 2-byte UTF-8 glyphs: the same 3,277 bytes as in a08, 0x5CD0 higher ----
GLYPH14 = (0x08069F7D, 113, 29)
# DERIVED: from the first multiple of 4 inside entry 2, as a05; as long as RAM2 (3,128 bytes). 88 bytes stay behind it.
SCPI_TABLE = (0x08069FB8, 0x0806ABF0)
SCPI_TABLE_SPARE = 0x0806AC48                        # (the glyph table ends at 0x0806AC4A)
# the builder's call in the start-up wrapper (before, after; the same 4 bytes as a08's: builder and wrapper moved
# together), and the two literals through which the dispatcher and the child lookup reach the tree
SCPI_NOP = (0x08020CB6, bytes.fromhex("fff7b5f9"), bytes.fromhex("00bf00bf"))     # bl 0x08020024 -> nop; nop
SCPI_LITERALS = [0x0801C48C, 0x080147D0]

BL_SITE = 0x08019F80
# the main loop: `movs r0,#2; bl settle` as in a08, then the pass's three A08 calls, then two new ones every pass: the
# FFT task (`movs r0,#0; bl 0x08044B24`) and the Wave Calc task (`bl 0x08044BE4`), 0x08041C06..0x08041C0C
MAIN_SITE, SETTLE_FN = 0x08041BF6, 0x0801794C
# (SysTick, vector 15 = 0x0802289F, and the tick body it calls, 0x08033758, are A08's 0x08020302 / 0x0803073C with every
# operand and the same literal values: FW_MS 0x200003B8 and the other tick counters are unmoved)
KEY_SITE, KEY_FN = 0x08022B82, 0x08042D50            # key_task: bl scope_key_handler
DMM_KEY_SITE, DMM_KEY_FN = 0x08022B8A, 0x08039030    # key_task: bl the multimeter's key handler
# set_pixel: the same 60 bytes as in a05 and a08 (so the same body, the same SHA-256), the only copy in the image
PIXEL_SITE = 0x08036B80
PIXEL_OLD = bytes.fromhex("30b50446")
PIXEL_BODY_LEN = 56
PIXEL_BODY_SHA256 = "3f5d235b7dd307ed04b83277ded63cb84232b5af8de7007a203bd8f98bc98636"
# the display task's call of the scope renderer and of the multimeter renderer; the task is a08's instruction for
# instruction (one factory-copy offset, +0x263 -> +0x283) and its tail with every operand (only call targets differ)
RENDER_SITE, RENDER_FN = 0x08019F4C, 0x08043480
DMM_SITE, DMM_FN = 0x08019F70, 0x08042724
TASK_TAIL = (0x08019F3E, 0x08019F88, 0x11CCF6C0)     # (from, to, crc32 with the bl at RENDER_SITE and BL_SITE zeroed)
STRIP_SITES = [
    (0x08031874, bytes.fromhex("622d0020")),      # get_buffer's literal (the paired routine's `ldr r0,[pc,#0x10]`): the framebuffer is 0x20002D62; the only word with it
    (0x08019ED4, bytes.fromhex("70b5")),          # display task: push {r4,r5,r6,lr}
    (0x08043480, bytes.fromhex("10b50446")),      # scope-mode renderer entry
    (0x0803DAD8, bytes.fromhex("4af6aa20")),      # watchdog kick: movw r0,#0xAAAA
]
# The wave file's export: the caller's one call of the export routine (the call's 4 bytes are a05's and a08's)
CSV_SITE, CSV_FN = 0x08026A9A, 0x08026430
# Flash CRC routine: a08's instructions with every operand (0x08033074..0x080330DE). (address, old, new); the new values
# are a05's: 75 pieces of 0x1800 cover what 45 of 0x2800 did (0x70800 bytes from 0x0800D000: here 0x0800D000..
# 0x0807D800, not the whole program), and 250 of 0x1800 the 0x177000 of the configuration flash; the pieces then fit
# the strips' part of the framebuffer, which is why the patch makes them smaller
CRC_BYTES = [
    (0x0803308A, 0x84, 0x44),     # add.w r0,r4,r4,lsl #2 -> lsl #1
    (0x08033096, 0x20, 0xC0),     # add.w r1,r5,#0x2800 -> #0x1800
    (0x080330A2, 0x20, 0xC0),     # mov.w r1,#0x2800 -> #0x1800
    (0x080330AE, 0x2D, 0x4B),     # cmp r4,#45 -> #75
    (0x080330B8, 0x84, 0x44),     # add.w r0,r4,r4,lsl #2 -> lsl #1
    (0x080330C2, 0x20, 0xC0),     # mov.w r2,#0x2800 -> #0x1800
    (0x080330D0, 0x20, 0xC0),     # mov.w r1,#0x2800 -> #0x1800
    (0x080330DC, 0x96, 0xFA),     # cmp r4,#150 -> #250
]
CRC_FN = (0x08033074, 0x080330DE, 0x8A89BEA1)        # (from, to, crc32 of the stock bytes)
# USB packet splitter: `cmp r0,#0x23; bne next` (the same 4 bytes as in a05 and a08)
HASH_SITE, HASH_OLD, HASH_NEW = 0x0801FF02, bytes.fromhex("232817d1"), bytes.fromhex("232817e0")
# Factory defaults (the routine at 0x0803C0A4): a08's instructions with the settings offsets 8 higher (a05's 4 higher):
#   movs r1,#3; ldr r0,=settings; strb r1,[r0,#0x165]      (backlight time: Unlimited)
#   movs r1,#1; strb r1,[r0,#0x166]; strb r1,[r0,#0x168]   (menu time; shut-off: 30 min)
AUTO_OFF_SITE = 0x0803C0D0
AUTO_OFF_BEFORE = bytes.fromhex("0321" "1548" "80f86511")      # the three instructions in front of it
AUTO_OFF_OLD = bytes.fromhex("0121" "80f86611" "80f86811")
AUTO_OFF_NEW = bytes.fromhex("80f86811" "0121" "80f86611")     # DERIVED: a05's reordering with V11's two store instructions
# Start-up (0x08043B44): a08's routine instruction for instruction, the same length (0x1C0); the factory-copy and
# settings offsets 0x20 higher (+0x263 -> +0x283, +0x300 -> +0x320, the LCD-route bytes +0x264.. -> +0x284..):
#   0x08043B6A  ldr r0,=0x200000C8; ldr r0,[r0]; movw r1,#0x359; cmp r0,r1; beq reset
#   0x08043B76  bl 0x08044A84; cbz r0, reset
#   0x08043B7C  ldr r0,=0x20001B44; ldr r0,[r0,#4]          <- these 4 bytes
#   0x08043B80  cbnz r0, reset
#   0x08043B82  the normal start, a08's 10 calls; b 0x08043BE4
#   0x08043BAC  reset: upgraded = 0; bl 0x0804537C; bl 0x0803C0A4; ...
#   0x08043BE4  a08's code behind both paths (factory-copy byte +0x84 -> the second LCD init, FPGA writes, 500 ms)
# The routines, each from its entry to the next routine (crc32 of the V11 bytes; the settings load takes 0x884 bytes
# where a08 takes 0x864, the factory reset has the offsets above):
KEEP_SITE = 0x08043B7C
KEEP_OLD = bytes.fromhex("5f484068")
KEEP_STOCK = [(0x08043B44, 0x08043D04, 0x5D783749, "start-up FUN_08043B44"),
              (0x08044A84, 0x08044ADC, 0xC965DA03, "settings load FUN_08044A84"),
              (0x08044ADC, 0x08044AF4, 0x5720436A, "parameter page to RAM FUN_08044ADC"),
              (0x0804537C, 0x080453A0, 0x6093083E, "parameter page save FUN_0804537C"),
              (0x0801EDA4, 0x0801EE2C, 0x6CFBFFDB, "SPI1 set-up FUN_0801EDA4"),
              (0x0803C0A4, 0x0803C128, 0x2FC67D84, "factory reset FUN_0803C0A4")]

# (address, expected original word, new symbol). The three tables (labels 0x0804DE08, keys 0x0804E754, enter 0x0804E7D8)
# have a08's 33 words each, index = sub-page x 11 + menu as in a08; menu 6 of page 0 is empty in all three. The Save
# menu's enter routine is rewritten (read: a call of the new helper 0x08031650(1, 1, 1, 0, 1), which stores a08's five
# enable bytes of the redraw block): the word below holds it, and FW_ROUTINES' fw_save_enter is that routine.
TABLE_PATCHES = [
    (0x0804E7E8, 0x0801F50F, "save_menu_enter"),    # enter  [page 0][menu 4]
    (0x0804DE18, 0x0801F471, "save_menu_label"),    # labels [page 0][menu 4]
    (0x0804E764, 0x0801F209, "save_menu_key"),      # keys   [page 0][menu 4]
    (0x0804E7F0, 0x00000000, "decode_menu_enter"),  # enter  [page 0][menu 6]
    (0x0804DE20, 0x00000000, "decode_menu_label"),  # labels [page 0][menu 6]
    (0x0804E76C, 0x00000000, "decode_menu_key"),    # keys   [page 0][menu 6]
]
# SCPI tree builder (0x08020024, a08's +0x259C): the four nodes are still setter-only root nodes, each name occurs once.
# (old name, movs addr, mov addr, literal addr, original setter, new handler, name addr, new name)
SCPI_PATCHES = [
    (b"SECurity", 0x080207CC, 0x080207D2, 0x08020A48, 0x0801EB7D, "scpi_decode", 0x08020A4C, b"DECode"),
    (b"VIDEO",    0x08020888, 0x0802088E, 0x08020B2C, 0x08045945, "scpi_snap",   0x08020B30, b"SNAP"),
    (b"VOLFULL",  0x08020894, 0x0802089A, 0x08020B38, 0x08045A09, "scpi_memory", 0x08020B3C, b"MEMory"),
    (b"SERial",   0x0802078E, 0x08020794, 0x08020A00, 0x0801EBED, "scpi_noop",   0x08020A04, b"SERial"),
]
# FPGA write helpers: (address, original first 4 bytes, replacement target); the helpers are a05's bytes
HELPER_PATCHES = [
    (0x08016F1E, bytes.fromhex("10b54204"), "trace_w16"),   # push {r4,lr}; lsls r2,r0,#17
    (0x08016F2A, bytes.fromhex("10b54204"), "trace_w32"),   # push {r4,lr}; lsls r2,r0,#17
    (0x08016F48, bytes.fromhex("30b54104"), "trace_w48"),   # push {r4,r5,lr}; lsls r1,r0,#17
    (0x08016F70, bytes.fromhex("42044ff0"), "trace_w16"),   # lsls r2,r0,#17; mov.w r3,#0x60000000
]

# ---- further facts of the stock image that the build's functions rely on --------------------------
DATA_BASE = 0x20000000
ABOUT_LINES = [(166, 0x20002B76), (167, 0x20002BA8), (168, 0x20002BDA), (169, 0x20002C0C)]
STR_LANGS = 8
FLUSH_FN = 0x08041228                                # what the display task's bl at BL_SITE calls
FAR_REGION = "FLASH4"
SCPI_TABLE_REGION = "FLASH9"                         # exactly SCPI_TABLE[1]..SCPI_TABLE_SPARE
SCPI_MAX_NODES = 131                                 # the builder's clear loop: `cmp r4,#0x83` (0x08020038); add_node refuses from 0x81 on (its bytes are a08's)


# ---- the SCPI tree: what experiments/ram/scpi_table/scpi_emu.py relies on --------------------------
# a08's tree: the builder is a08's instruction for instruction with the same 90 names and 125 add_node calls, every
# handler literal the paired routine (128 nodes with the root's children, as a08; not emulated on V11).
class SCPI_EMU:
    MAIN = 0x08041B60
    MAIN_CALLS_WRAPPER = 0x08041B76         # bl 0x08020CB4
    MAIN_AFTER_WRAPPER = 0x08041B7A
    WRAPPER = 0x08020CB4                    # push {r4,lr}; bl builder; pop {r4,pc}
    WRAPPER_BL = 0x08020CB6
    WRAPPER_RET = 0x08020CBA
    BUILDER = 0x08020024                    # builds the tree
    ADD_NODE = 0x0802AE14                   # add_node(parent, name, setter, query) -> node index
    CMD_LOOP = 0x0801E9F0                   # main-loop task: runs every ready command slot
    QUEUE = 0x08016CD0                      # queue_command(text, source)
    DISPATCH = 0x0801C410                   # tree walk + handler call
    LOOKUP = 0x08014770                     # find a child by name
    CALL_QUERY = 0x0801C456                 # blx r0   (query handler)
    CALL_SET = 0x0801C472                   # blx r1   (setter)
    LIT_DISPATCH = 0x0801C48C               # literal: node array base, dispatcher
    LIT_LOOKUP = 0x080147D0                 # literal: node array base, child lookup
    LIT_BUILDER = 0x0802041C                # literal: node array base, builder's clear loop
    LIT_ADD_NODES = 0x0802AF00              # literal: node array base, add_node
    LIT_ADD_NNODES = 0x0802AF04             # literal: address of the node counter (0x2000009C, as a05 and a08)
    LIT_ADD_NLINKS = 0x0802AF08             # literal: address of the link counter (0x200000A0, as a05 and a08)
    LIT_ADD_LINKS = 0x0802AF0C              # literal: link array base (0x20001674), add_node
    NODE_SIZE, LINK_SIZE = 16, 8
    PARSER_STATE = 0x2000090C               # command slots, parser state, reply buffer, error FIFO (the first object of the .bss)
    REPLY_BUF = 0x20000BF0
    ARG_BUF = REPLY_BUF - 0x37
    # handlers reached without the tree; a dispatch run stops at their entry too
    OTHER_HANDLERS = {
        0x08020D08: "INTernal",             # hidden :INTernal:* handler
        0x0801FF68: "star",                 # *IDN / *RST / *ODN dispatcher
        0x08020F88: "send_reply",           # reply transmit (USB / USART)
        0x0803D794: "after_set",            # menu redraw request after an accepted setter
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
    # Each is a08's instruction for instruction with every operand (add_node is a08's byte for byte).
    FUNCTIONS = {
        "dispatcher FUN_0801C410": (0x0801C410, 0x0801C48C,
                                    "aa11e46e84ebf1c8"),
        "child lookup FUN_08014770": (0x08014770, 0x080147C8,
                                      "20de4aff72838fb9"),
        "add_node FUN_0802AE14": (0x0802AE14, 0x0802AF00,
                                  "bd44c924354d53c1"),
        "command loop FUN_0801E9F0": (0x0801E9F0, 0x0801EA5E,
                                      "91d1df3e335f8f25"),
    }
    ADD_NODE_FN = "add_node FUN_0802AE14"           # the key of add_node in FUNCTIONS
    BUILDER_END = 0x08020C38                        # builder code + its literal pools (names) end here (a08's length, 0xC14)
    MAIN_END = SCPI_EMU.MAIN + 0xC8                 # main, as far as the table must stay clear of it (a08's main + the FFT and Wave Calc calls)
    # every ldr that loads the node array base, per function: (instruction address, literal address)
    LITERAL_LOADS = [(0x0801C416, SCPI_EMU.LIT_DISPATCH), (0x0801C44E, SCPI_EMU.LIT_DISPATCH),
                     (0x0801C466, SCPI_EMU.LIT_DISPATCH), (0x080147AE, SCPI_EMU.LIT_LOOKUP)]
    DISPATCH_CALLER = 0x0801FE48                    # the one bl of the dispatcher, and of the child lookup
    LOOKUP_CALLER = 0x0801C42C
    # static_scan.py's report (not the build). CODE_END: DERIVED, a08's 0x080477AC lies in the constant tables that moved
    # by 0x5BF8 as one block (the word there points at the same string, "end"); V11's code ends at 0x0804D2E8.
    # PATCH_CODE: DERIVED, the V11 places of a05's four regions (no patch has been installed on this program).
    CODE_END = 0x0804D3A4
    PATCH_CODE = [(0x08050364, 0x0805366C), (0x080542D0, 0x08056A2C), (0x080687A4, 0x08069F7C), (0x0806AEC8, 0x08074B08)]
    DISPATCH_SPAN = (0x0801C410, 0x0801C498)
    LOOKUP_SPAN = (0x08014770, 0x080147D4)


# ---- for the patch's sources (tools/build_patch.py write_target_header, tools/target_check.py) ----------------------
# Every stock address fw/*.h and fw/*.c name, a05 -> c11 (the keys are a05's, as in a08.py; each value is the V11 place
# of a08.py's value), as verified in analysis/firmware_compare/c11_table.md (per entry there: pairing evidence, hand
# reading where the pairing alone did not settle it). None would mean UNVERIFIED; there is none. Read by hand:
#   fw_save_enter 0x0801CC60 -> 0x0801F50E: no partner (rewritten: the Save enter word's routine, a call of 0x08031650
#     with the five stores of a08's body; void(int), the result unused)
#   fw_update_arm 0x08037594 -> 0x0803AD7C: a08's body; the pairing first took a new routine's `push` at 0x0803AD18
#   fw_recall_meas 0x0803DABC -> 0x080421E8: a `push {r4,lr}` in front of a08's body and a model-variant call behind it
#   fw_trig_level_text 0x0803B474 -> 0x0803FB68: 4 of 4 calls (the 4th in the reworked popup drawer at 0x0801DE1C)
#   fw_usart_int_off 0x0804312C -> 0x08047FDC: 5 of 5 calls (main's at 0x08041B9C; the pairing's vote for 0x08032F08
#     is the next instruction's partner)
#   fw_cursor_time_text 0x0803B318 -> 0x0803FA0C: 3 of 3 calls, the same entry bytes (the sweep missed the entry)
#   fw_gen_out, fw_set_sweep: the paired builder's setter literal (0x080209E0, 0x080205CC); fw_save_key, fw_save_label:
#     the Save menu's key and label words
FW_ROUTINES = {
    0x0802C3D8: 0x0802ED9C, 0x0803EC00: 0x080434F4,     # (the Bode sweep's generator: analysis/firmware_compare gen_control_brief.md)
    0x0800D01C: 0x0800E8B4, 0x0800D100: 0x0800E998, 0x0800D20A: 0x0800EAA2, 0x0800D36A: 0x0800EC02,
    0x0800D3F0: 0x0800EC88, 0x0800EA4C: 0x080102E4, 0x0800EB0C: 0x080103A4, 0x0800FF30: 0x0801178C,
    0x0800FFD8: 0x08011834, 0x08010628: 0x08011E84, 0x0801067C: 0x08011F04, 0x080106B0: 0x08011F38,
    0x080126F0: 0x08013F2C, 0x080128A0: 0x080140DC, 0x08012B38: 0x08014374, 0x08013DF0: 0x08015640,
    0x08013E64: 0x080156B4, 0x08013FA8: 0x080157F8, 0x0801425C: 0x08015AAC, 0x0801506C: 0x080168BC,
    0x0801509C: 0x080168EC, 0x080155EA: 0x08016EEE, 0x0801561A: 0x08016F1E, 0x08015626: 0x08016F2A,
    0x08015C14: 0x08017518, 0x08015C94: 0x08017598, 0x08016048: 0x0801794C, 0x080167C0: 0x080180C4,
    0x08016D8C: 0x08018690, 0x0801858C: 0x08019ED4, 0x08019EA4: 0x0801C334, 0x0801AFE4: 0x0801D474,
    0x0801BB10: 0x0801E050, 0x0801C048: 0x0801E588, 0x0801C800: 0x0801ED44, 0x0801C96A: 0x0801F208,
    0x0801CBC0: 0x0801F470, 0x0801CC60: 0x0801F50E, 0x0801E6A4: 0x08020F88, 0x0801E6EC: 0x08020FD0,
    0x08020610: 0x08022DE0, 0x08021468: 0x08023C3C, 0x080214B0: 0x08023C84, 0x08021E70: 0x08024628,
    0x08021F08: 0x080246C0, 0x0802392C: 0x08026084, 0x08023B18: 0x08026274, 0x08023CD4: 0x08026430,
    0x080242C4: 0x08026A20, 0x080247B4: 0x08026F24, 0x08024A94: 0x08027204, 0x08027C68: 0x0802A4DC,
    0x0802EB2C: 0x08031854, 0x0802ECEC: 0x08031E48, 0x0802ED74: 0x08031EEC, 0x0802ED9C: 0x08031F14,
    0x0802F1F8: 0x0803234C, 0x0802F6D4: 0x08032828, 0x0802FCEC: 0x08032EBC, 0x0802FCFC: 0x08032ECC,
    0x08030420: 0x08033690, 0x080304D0: 0x08033744, 0x080329F0: 0x08035DFC, 0x08033B40: 0x08036F4C,
    0x08033B60: 0x08036F6C, 0x080340C4: 0x080374D0, 0x08034B54: 0x08037F60, 0x08035B7C: 0x08039030,
    0x08037594: 0x0803AD7C, 0x08037800: 0x0803AFE8, 0x08037820: 0x0803B008, 0x080381FC: 0x0803B9E4,
    0x08038372: 0x0803BB5A, 0x08038542: 0x0803BD2A, 0x08038698: 0x0803BE80, 0x080391BC: 0x0803D794,
    0x080391D8: 0x0803D7B0, 0x080391F8: 0x0803D7D8, 0x08039238: 0x0803D818, 0x080392BC: 0x0803D89C,
    0x080392EC: 0x0803D8D0, 0x08039350: 0x0803D934, 0x080394CC: 0x0803DAD8, 0x08039674: 0x0803DC80,
    0x08039B34: 0x0803E1D0, 0x0803A39C: 0x0803EA74, 0x0803B218: 0x0803F90C, 0x0803B264: 0x0803F958,
    0x0803B318: 0x0803FA0C, 0x0803B474: 0x0803FB68, 0x0803C3B0: 0x0804097C, 0x080410A0: 0x08045E10,
    0x0803CC5C: 0x08041228, 0x0803DABC: 0x080421E8, 0x0803E3F4: 0x08042C70, 0x0803E4B0: 0x08042D34,
    0x0803E4C4: 0x08042D50, 0x0803EB9C: 0x08043480, 0x0803FE94: 0x080447E0, 0x0804046C: 0x08044FCC,
    0x0804048C: 0x08044FEC, 0x0804049C: 0x08044FFC, 0x080404D4: 0x08045034, 0x080407A8: 0x080453C8,
    0x080409C4: 0x080455E4, 0x080412D0: 0x08046040, 0x080412F4: 0x08046070, 0x08041318: 0x08046094,
    0x080421DC: 0x08046FB4, 0x080424BC: 0x080472BC, 0x08042C5C: 0x08047B0C, 0x08042E9C: 0x08047D4C,
    0x08042EB0: 0x08047D60, 0x0804312C: 0x08047FDC, 0x08043146: 0x08047FF6, 0x080437DC: 0x0804868C,
    0x08044A8C: 0x0804A71C, 0x08047194: 0x0804CEE0, 0x080473F8: 0x0804D180, 0x08047480: 0x0804D210,
}
# RAM: every entry in the initialised data (below 0x20000640) is at a08's address (the key code table 0x200004DC:
# the same 42 bytes of initialised data); the parser block and what follows it to the multimeter block +0xA4; the settings structure +0xA0 (0x20001DB8); the
# objects behind it +0xC0. Inside the settings structure (fields by a08 offset): +0x000..+0x157 the same, +0x158..
# +0x1D9 8 higher (Wave Calc's bytes at +0x158..+0x15F), +0x1E0..+0x863 0x20 higher (the FFT's fields +0x1E8..+0x1FD
# in the setup block). Not by a reference of their own: FW_SCPI_SPARE (DERIVED: the link array 0x20001674 + 129 x 8),
# FW_SCPI_SRC_USB 0x20000930 (slot 0 +0x24: queue_command `strb r6,[r0,#0x24]`, a08's instructions, slot base
# PARSER_STATE), FW_CH_PROBE_A (channel record +0x28, the record layout read in fw_ch_probe_ratio / fw_ch_probe_key),
# our four spare settings bytes 0x20001FBC..BF (settings +0x204..+0x207: between the setup checksum +0x200 and the
# factory copy +0x208; no instruction names them), STRIP_A_HASH (DERIVED: strip.h's rule, the first multiple of 4
# behind framebuffer + 9600), FW_FIL_BUF (DERIVED: FIL + 36).
FW_RAM = {
    0x20001DD0: 0x20001F28, 0x20001DE8: 0x20001F40, 0x20001E30: 0x20001F88,     # (the generator block: +0xA8 against a08, by the code)
    0x20000014: 0x20000014, 0x20000084: 0x20000084, 0x2000008C: 0x2000008C, 0x200000C8: 0x200000C8,
    0x20000120: 0x20000118, 0x20000130: 0x20000128, 0x20000140: 0x20000138, 0x2000015C: 0x20000154,
    0x20000160: 0x20000158, 0x200001CA: 0x200001D2, 0x200001D0: 0x200001D8, 0x200001D8: 0x200001E0,
    0x2000024C: 0x20000254, 0x20000250: 0x20000258, 0x200002F4: 0x20000304, 0x200002F5: 0x20000305,
    0x200002F6: 0x20000306, 0x200002F7: 0x20000307, 0x200002F8: 0x20000308, 0x20000398: 0x200003A8,
    0x200003A0: 0x200003B0, 0x200003A8: 0x200003B8, 0x200003C1: 0x200003D1, 0x200003C8: 0x200003D8,
    0x200003C9: 0x200003D9, 0x20000494: 0x200004A8, 0x20000498: 0x200004AC, 0x200004C8: 0x200004DC,
    0x200004F2: 0x20000506, 0x200004F8: 0x2000050C, 0x20000500: 0x20000514, 0x20000501: 0x20000515,
    0x2000050A: 0x2000051E, 0x2000051F: 0x20000533, 0x20000540: 0x20000558, 0x20000541: 0x20000559,
    0x2000061C: 0x20000634, 0x20000858: 0x20000930, 0x20000AE1: 0x20000BB9, 0x20000B14: 0x20000BEC,
    0x20000C31: 0x20000D09, 0x20001934: 0x20001A7C, 0x20001944: 0x20001A94, 0x20001964: 0x20001AB4,
    0x20001965: 0x20001AB5, 0x20001970: 0x20001AC0, 0x20001980: 0x20001AD0, 0x200019E8: 0x20001B44,
    0x200019EC: 0x20001B48, 0x20001B48: 0x20001CA0, 0x20001BE0: 0x20001D38, 0x20001BE8: 0x20001D40,
    0x20001C60: 0x20001DB8, 0x20001C70: 0x20001DC8, 0x20001C74: 0x20001DCC, 0x20001C78: 0x20001DD0,
    0x20001C7C: 0x20001DD4, 0x20001C80: 0x20001DD8, 0x20001C88: 0x20001DE0, 0x20001C98: 0x20001DF0,
    0x20001C99: 0x20001DF1, 0x20001CD0: 0x20001E28, 0x20001CD1: 0x20001E29, 0x20001CD2: 0x20001E2A,
    0x20001CD3: 0x20001E2B, 0x20001D08: 0x20001E60, 0x20001D09: 0x20001E61, 0x20001D10: 0x20001E68,
    0x20001D20: 0x20001E78, 0x20001D30: 0x20001E88, 0x20001D34: 0x20001E8C, 0x20001D38: 0x20001E90,
    0x20001D50: 0x20001EA8, 0x20001D51: 0x20001EA9, 0x20001D54: 0x20001EAC, 0x20001D58: 0x20001EB0,
    0x20001DBC: 0x20001F18, 0x20001DC0: 0x20001F1C, 0x20001DC1: 0x20001F1D, 0x20001DC2: 0x20001F1E,
    0x20001DC4: 0x20001F20, 0x20001DC5: 0x20001F21, 0x20001DC8: 0x20001F24, 0x20001DC9: 0x20001F25,
    0x20001E4C: 0x20001FBC, 0x20001E4D: 0x20001FBD, 0x20001E4E: 0x20001FBE, 0x20001E4F: 0x20001FBF,
    0x20001E50: 0x20001FC0, 0x20001E78: 0x20001FE8, 0x20001E8C: 0x20001FFC, 0x20001EA0: 0x20002010,
    0x20001EC8: 0x20002038, 0x20001EC9: 0x20002039, 0x20001ECA: 0x2000203A, 0x20001F97: 0x20002107,
    0x20002510: 0x20002688, 0x20002520: 0x20002698, 0x20002540: 0x200026B8, 0x20002618: 0x20002790,
    0x20002678: 0x200027F0, 0x20002684: 0x200027FC, 0x2000272E: 0x200028A6, 0x20002782: 0x20002906,
    0x2000278E: 0x20002912, 0x2000279A: 0x2000291E, 0x200027A4: 0x20002928, 0x200027A6: 0x2000292A,
    0x200027A7: 0x2000292B, 0x20002910: 0x20002AA0, 0x20002914: 0x20002AA4, 0x20002924: 0x20002AB4,
    0x20002ABE: 0x20002C4E, 0x20002AC8: 0x20002C58, 0x20002BD2: 0x20002D62, 0x20005154: 0x200052E4,
    0x2000C76C: 0x2000C8FC, 0x2000D80C: 0x2000D99C, 0x2000D830: 0x2000D9C0, 0x2000E854: 0x2000E9E4,
    0x2000E8D4: 0x2000EA64, 0x2000F9CC: 0x2000FB5C,
}
FW_FLASH = {
    0x08000000: 0x08000000, 0x0801C860: 0x0801EDA4, 0x0802FEA4: 0x08033074, 0x0803B695: 0x0803FE19,
    0x0803DEA9: 0x08042725, 0x0803EB9D: 0x08043481, 0x0804075C: 0x0804537C, 0x08047568: 0x0804D30C,
    0x08047B48: 0x0804D8EC, 0x08047B50: 0x0804D8F4, 0x08047EA0: 0x0804DC44, 0x08047EFF: 0x0804DCAB,
    0x08048268: 0x0804E01C, 0x080483F8: 0x0804E1AC, 0x08048A70: 0x0804E85C, 0x08052122: 0x080580F6,
    0x0807D800: 0x080FD000,                             # KS_NAMES_FLASH: the factory block (FACTORY_BLOCK), 3 of 3 literals
}
# Numbers in the sources that are not addresses (c11_table.md "Numbers that are not addresses"):
STRINGS = 195                    # per language; fw_api.h STR_RAW ("no string, use the text") is this count: 0xC3 (a08 0xBE, a05 0xBC)
STRING_SHIFT = ((137, 5), (182, 7))  # a05 string n < 137: n; 137..181: n + 5; 182..187: n + 7 (a08's 184..189 -> 189..194). TWO steps: the form of POPUP_SHIFT
# popup numbers (the first argument of fw_popup, the popup id byte 0x20000533): a05 id -> c11 id, a08's map (A08 -> V11
# is the identity for 0x00..0x2C: 63 of 63 paired calls, the drawer's `cmp r0,#0x2D; tbb` cases by their strings,
# fw_popup's value-popup bounds `#0x25` / `#0x29`). New in V11: 0x1A, 0x1B, 0x1C are the FFT / Wave Calc arrow
# legends (empty cases in A08). a05's 0x1F -> 0x24 is by the routine's bound only, as on a08 (UNSURE; no source names it).
POPUP_SHIFT = ((0x1A, 3), (0x1F, 5))
# label regions (r3 of fw_draw_label; the 12-byte records at a08 0x200026C8 / V11 0x20002788): a08's (A08 -> V11 the
# identity: 361 paired calls with the same r3, 275 record offsets at the same offset)
REGION_SHIFT = (24, 1)
# the settings structure (a05 0x20001C60, a08 0x20001D18, here 0x20001DB8): a05 +0x000..+0x157 the same; a05 +0x15C..
# +0x169 4 higher (a08 4 lower, then 8 higher); a05 +0x170..+0x1E1 the same; a05 +0x1E8.. 0x18 higher. A setup file's
# block (fw_api.h FW_SETTINGS_N) is 0x204 bytes (a08 0x1E4: recall 0x08044F0C, save 0x080455F0 `mov.w #0x204`), its
# checksum at +0x200 (the FFT's settings inside it); the factory block's copy is at +0x208 and has 0x678 bytes (a08's
# size: 0x0801E5C6, 0x0801E5DA, 0x0804535C, 0x0804D292 `mov.w #0x678`); the whole structure has 0x884 bytes with its
# checksum at +0x880 (load 0x08044A86, save 0x0804D218 `movw #0x884`).
SETTINGS_SETUP_N = 0x204
SETTINGS_N = 0x884
FACTORY_BLOCK_N = 0x678
# probe ratio tables (the indices in the channel records): a08's, the same names (0x0804DC44: 1X 10X 20X 100X 1000X
# 10000X; 1.0 0.1 0.05 0.01 V/A) and fw_ch_probe_key is a08's with every operand (the bounds `movs r2,#3 / #5`)
PROBE_V_RATIOS = 6
PROBE_A_RATIOS = 4

# Three more addresses fw/fw_api.h names: the same three literals as in a08 (FW_FATFS at the paired places of the
# drive routines; the two version texts at the paired places of the *IDN? routine), each 2 or 3 of 3 paired literals;
# the version texts are the factory copy's +0x14 and +0x133 (copy 0x20001FC0).
FW_EXTRA = {
    0x2000C7DC: 0x2000C96C,      # FW_FATFS, the one FATFS object
    0x20001E64: 0x20001FD4,      # FW_ABOUT_VER, factory block + 0x14
    0x20001F83: 0x200020F3,      # FW_ABOUT_VER (second text), factory block + 0x133
}

# More numbers of this image that the patch's own code repeats (c11_table.md; scripts/c11_replica.py compares every A08
# routine the sources mention with its V11 counterpart).
# The wave file's export (0x08026430): a08's instructions with every operand, with " %d,%.4f" and "%.4f" in its literal
# pool (0x08026A0F, 0x0802687B), as a08.
CSV_DECIMALS = 4
# The key task (0x08022AD0) is a08's with every operand (only its three literals moved): the scan runs first and a
# remote key takes its result's place, the remote byte 0x20000514 is cleared after the handler, and a waiting
# confirmation returns without clearing it (a08_table.md 8).
KEY_REMOTE_LATE = True
# `:PRACTISE:KEYSET n,m` stores m here (handler 0x08043F18) and the arrow pacing routine 0x0803ECA4 returns it while the
# remote key byte is not 0: both are a08's with every operand, the same literal value; the only two words with this value
# in the image are those routines' literals (0x0803ED60, 0x08043F64).
KEY_REMOTE_STEPS = 0x200004A4

# ---- new in V11, no a05 counterpart (2026-12-14, analysis/firmware_compare/c11_port.md 6) -------------------------------
# OWON's own FFT and Wave Calc: the settings bytes that say they are on. tools/build_patch.py writes them into fw_target.h
# (FW_STOCK_FFT_ON, FW_STOCK_WCALC_ON); fw/decode_ui.c and fw/scope_lists.c (under FW_TARGET_C11) keep the patch's plot
# screen, its Horizontal-list row and its hunts out of the way while either is on (c11_fft.md 6: both read the sample
# FIFOs, both draw). Read in V11:
#   settings +0x1E8 (0x20001FA0): the FFT task 0x08044B24 returns unless it is 1 (`ldrb.w r0,[r0,#0x1e8]; cbz`), the FFT
#     key's toggle 0x0803CE30 flips it, the FFT off routine 0x0803CDFC stores 0 (and writes reg 0x75 := 0 when it was 1)
#   settings +0x15A (0x20001F12): Wave Calc on / off 0x0804A2CC(r0) stores r0 there (`strb.w r4,[r0,#0x15a]`); its test
#     0x08040518 -> 0x08040528 reads it, and the Wave Calc task 0x08044BE4 returns while that test says 0
STOCK_FFT_ON = 0x20001FA0
STOCK_WCALC_ON = 0x20001F12
# The last soft key pressed on the first page of menu 2 (Measure): 0x2000C908 + 3 x menu + page, written by the soft-key
# dispatcher 0x08032E24 (`strb r2,[r3,r0]`, r3 = 0x2000C908 + 3 x menu, r0 = the page), read by 0x0803EE80 (page 0 of the
# current menu). The stock arrow handler with the focus on the cursors (0x08033BFC..0x08033C2E) steps OWON's FFT when it
# is 2 (0x08018718 -> 0x0803CA00), Wave Calc when it is 3 (0x080187F8 -> 0x0804A100), the cursors otherwise
# (0x080156B4); the stock Cursor key (F2) leaves 1 there. fw/scope_lists.c cursor_focus does the same on c11, so that
# the Measure list's cursor rows move the cursors after a visit to OWON's FFT or Wave Calc page (emulator, 2026-12-14:
# without it they did not move).
STOCK_MEASURE_KEY0 = 0x2000C90E
