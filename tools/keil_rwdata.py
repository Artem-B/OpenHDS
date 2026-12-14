#!/usr/bin/env python3
"""Reproduce Keil __scatterload for the HDS2202S app: write the initial SRAM image.

The region table (0x0807C4F0..0x0807C510 in V2.5.1) holds {src, dst, len, handler}
entries. The first region's handler (0x0800DCCE) is armlink's __decompress1; the
second region is zero-init (.bss + stack). Output = the initialized (non-zero-init)
part of RAM as it is right before main(), starting at 0x20000000.

Other programs (2026-12-14): the table, the load address and the unpacker are found in the image itself
(region_table): the table's first region unpacks to 0x20000000 from the bytes right behind the table, and the
regions follow each other in RAM; the unpacker must be armlink's __decompress1 byte for byte (DECOMPRESS1_SHA256: the
same 92 bytes in V2.5.1, V4.10.0 and V6.1.0). V2.5.1 gives the table above, so its output is what it always was;
V4.10.0 (table 0x0807C8B0) and V6.1.0 (linked at 0x0800D000, table 0x080A9F70) need no constants of their own.

Usage: python keil_rwdata.py mcu_app.bin sram_init.bin
"""
import hashlib
import struct
import sys

BASE = 0x0800C800                       # V2.5.1's (the module's names stay its values)
TABLE = (0x0807C4F0, 0x0807C510)
DECOMPRESS1 = 0x0800DCCE
DECOMPRESS1_SHA256 = "5ce3c04ed258ace914187abf94ca15566bf2d632e764ee7971935bec91249449"     # its first 92 bytes
FLASH_LO, FLASH_HI, RAM_LO = 0x08000000, 0x08100000, 0x20000000


def region_table(fw):
    """(load address, table start, table end, unpacker address) of a Keil image, found in its bytes: n = 2..4 entries
    of {src, dst, len, handler} whose first unpacks to 0x20000000 from the bytes right behind the table (so
    src - table end gives the load address, a multiple of 2 KB in the MCU's flash), each region in RAM right behind
    the one before, every handler an address inside the image (the table holds them without the Thumb bit), the reset
    vector a Thumb address inside it. None if there is none."""
    for off in range(0, len(fw) - 64, 4):
        src, dst = struct.unpack_from("<II", fw, off)
        if dst != RAM_LO:
            continue
        for n in (2, 3, 4):
            base = src - (off + 16 * n)
            if base % 0x800 or not FLASH_LO <= base < FLASH_HI:
                continue
            inside = lambda a: base <= a < base + len(fw)
            reset = struct.unpack_from("<I", fw, 4)[0]
            entries = [struct.unpack_from("<4I", fw, off + 16 * k) for k in range(n)]
            if all(inside(e[3]) for e in entries) and all(entries[k][1] == entries[k - 1][1] + entries[k - 1][2]
                                                         for k in range(1, n)) and reset & 1 and inside(reset):
                return base, base + off, base + off + 16 * n, entries[0][3] & ~1
    return None


def decompress1(src, i, out_len):
    out = bytearray()
    while len(out) < out_len:
        b = src[i]; i += 1
        lit = b & 7 or src[(i := i + 1) - 1]
        run = b >> 4 or src[(i := i + 1) - 1]
        out += src[i:i + lit - 1]; i += lit - 1
        if b & 8:
            back = len(out) - src[i]; i += 1
            for k in range(run + 2):
                out.append(out[back + k])
        else:
            out += bytes(run)
    return bytes(out[:out_len])


def main(app_path, out_path):
    fw = open(app_path, "rb").read()
    found = region_table(fw)
    if found is None:
        sys.exit("no Keil region table found")
    base, lo, hi, unpacker = found
    if hashlib.sha256(fw[unpacker - base:unpacker - base + 92]).hexdigest() != DECOMPRESS1_SHA256:
        sys.exit(f"the first region's handler {unpacker:#x} is not armlink's __decompress1")
    if base != BASE or (lo, hi) != TABLE:
        print(f"load address {base:#010x}, region table {lo:#010x}..{hi:#010x}, __decompress1 {unpacker:#010x}")
    ram = bytearray()
    data_end = 0
    for entry in range(lo, hi, 16):
        src, dst, size, handler = struct.unpack_from("<4I", fw, entry - base)
        if dst != 0x20000000 + len(ram):
            sys.exit(f"unexpected region layout at {dst:#x}")
        if handler & ~1 == unpacker:
            ram += decompress1(fw, src - base, size)
            data_end = len(ram)
        else:
            ram += bytes(size)
        print(f"{dst:#010x} +{size:#07x} via handler {handler:#010x}")
    open(out_path, "wb").write(ram[:data_end])
    print(f"wrote {data_end} initialized bytes; RAM in use up to {0x20000000 + len(ram):#010x}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
