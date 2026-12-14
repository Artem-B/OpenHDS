#!/usr/bin/env python3
"""Unpack / repack OWON HDS2202S ".upp" UpgradePack firmware files.

File format (reverse engineered from V2.5.1, model "HDS2202S_LS"):

  The whole file is obfuscated with a repeating 8-byte additive key:
      encoded[i] = (plain[i] + KEY[i % 8]) & 0xFF

  Decoded layout:
    0x00  u32   CRC32 of decoded bytes [4:]
    0x04  char  version string, e.g. "V2.5.1"
    0x14  char  "UpgradePack"
    0x20  section table: 8 entries of 16 bytes {u32 type (1 = in use, 0 = empty), u32 offset, u32 size, u32 crc32}
          (an empty one is all zeros); this tool handles two of them:
    0x20    slot 0: FPGA bitstream
    0x60    slot 4: MCU application
    0xA0  char  model string, e.g. "HDS2202S_LS"
    0xC8  section data, back to back

  The MCU application is a GD32F30x (Cortex-M4) image linked at 0x0800C800
  (a ~50 KB bootloader, not included in the .upp, lives at 0x08000000).
  OWON's V6.1.0 for the HDS2202SE_LSc is an app-only package (slot 0 empty) of a program linked at 0x0800D000 for the
  1 MB / 96 KB board: unpack writes an empty fpga_bitstream.bin and the load address it finds in the program
  (keil_rwdata.region_table) into the manifest, and pack writes an empty slot as zeros, so unpacking and packing such a
  file gives it back byte for byte.

Usage:
    python upp_tool.py unpack Scope.upp outdir/
    python upp_tool.py pack   outdir/   NewScope.upp
"""
import json
import os
import struct
import sys
import zlib

KEY = bytes.fromhex("949490a191899192")
HEADER_SIZE = 0xC8
ENTRY_OFFSETS = (0x20, 0x60)
SECTION_NAMES = ("fpga_bitstream.bin", "mcu_app.bin")
MCU_LOAD_ADDR = 0x0800C800                       # V2.5.1's (and the old board's); load_address() reads a program's own


def decode(data):
    return bytes((b - KEY[i % 8]) & 0xFF for i, b in enumerate(data))


def encode(data):
    return bytes((b + KEY[i % 8]) & 0xFF for i, b in enumerate(data))


def cstr(buf):
    return buf.split(b"\0", 1)[0].decode("ascii", "replace")


def load_address(app):
    """Where the program is linked: found in its own Keil region table (keil_rwdata.region_table: 0x0800C800 for the
    programs of the 512 KB board, 0x0800D000 for OWON's V6.1.0), MCU_LOAD_ADDR if there is none."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import keil_rwdata
    found = keil_rwdata.region_table(app)
    return found[0] if found else MCU_LOAD_ADDR


def unpack(upp_path, outdir):
    plain = decode(open(upp_path, "rb").read())
    file_crc = struct.unpack_from("<I", plain, 0)[0]
    if zlib.crc32(plain[4:]) != file_crc:
        sys.exit("file CRC mismatch - wrong key or not an UpgradePack")

    os.makedirs(outdir, exist_ok=True)
    typ, off, size, _ = struct.unpack_from("<IIII", plain, ENTRY_OFFSETS[1])
    manifest = {
        "version": cstr(plain[0x04:0x14]),
        "magic": cstr(plain[0x14:0x20]),
        "model": cstr(plain[0xA0:HEADER_SIZE]),
        "mcu_load_addr": hex(load_address(plain[off:off + size]) if typ == 1 else MCU_LOAD_ADDR),
        "sections": [],
    }
    for entry, name in zip(ENTRY_OFFSETS, SECTION_NAMES):
        typ, off, size, crc = struct.unpack_from("<IIII", plain, entry)
        seg = plain[off:off + size]
        if zlib.crc32(seg) != crc:
            sys.exit(f"{name}: section CRC mismatch")
        open(os.path.join(outdir, name), "wb").write(seg)
        manifest["sections"].append(
            {"file": name, "type": typ, "offset": hex(off), "size": size, "crc32": hex(crc)})

    open(os.path.join(outdir, "header.bin"), "wb").write(plain[:HEADER_SIZE])
    with open(os.path.join(outdir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    print(json.dumps(manifest, indent=2))


def pack(indir, upp_path, app_only=False):
    """app_only: leave the FPGA slot empty (type 0). The bootloader handles only slots of type 1
    (analysis/device/bootloader.md 3.2), so it then rewrites the MCU application and nothing else.
    A slot the header itself has empty (type 0: OWON's app-only packages) stays empty: all zeros, no data."""
    header = bytearray(open(os.path.join(indir, "header.bin"), "rb").read())
    body = b""
    for entry, name in zip(ENTRY_OFFSETS, SECTION_NAMES):
        if (app_only and name == SECTION_NAMES[0]) or struct.unpack_from("<I", header, entry)[0] == 0:
            struct.pack_into("<IIII", header, entry, 0, 0, 0, 0)
            continue
        seg = open(os.path.join(indir, name), "rb").read()
        typ = struct.unpack_from("<I", header, entry)[0]
        struct.pack_into("<IIII", header, entry,
                         typ, HEADER_SIZE + len(body), len(seg), zlib.crc32(seg))
        body += seg
    plain = bytearray(header + body)
    struct.pack_into("<I", plain, 0, zlib.crc32(plain[4:]))
    open(upp_path, "wb").write(encode(plain))
    print(f"wrote {upp_path} ({len(plain)} bytes)")


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("unpack", "pack"):
        sys.exit(__doc__)
    (unpack if sys.argv[1] == "unpack" else pack)(sys.argv[2], sys.argv[3])
