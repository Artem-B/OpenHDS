#!/usr/bin/env python3
"""Fetch a file from the scope's drive over USB, without making the scope a drive.

    python tools/usb_file.py wave1.csv [image1.bmp ...] [--out DIR]

Needs OpenHDS with `:MEMory? D` (the capability `files` in `:DECode? C`; docs/SCPI.md) running, not in safe mode, and
the WinUSB driver that tools/scope_usb.py uses. The scope keeps running and nothing on it changes: the query only
reads. A name is a plain 8.3 name in the drive's root (letters, digits, `_`, one dot): `wave1.csv` to `wave4.csv`,
`image1.bmp` ..., `DMM.TXT`, `DECODE.TXT`, `METER.TXT`, `THEME1.TXT` ... Not while the scope logs to a file.

A file is read twice and both reads must be the same; then it is written to DIR (default: the current folder).
Exit code 0 when every file asked for was written, else 1.
"""
import argparse
import os
import re
import sys

PIECE = 32768
MAX_PIECES = 1000
NAME = re.compile(r"^[A-Za-z0-9_]{1,8}(\.[A-Za-z0-9_]{1,3})?$")


class FileError(Exception):
    pass


def read_once(framed, name):
    """The file's bytes through framed(cmd) -> payload; b"" when the scope has no such file (or it is empty)."""
    out = bytearray()
    for k in range(MAX_PIECES):
        piece = framed(f":MEMory? D {k} {name}")
        if len(piece) > PIECE:
            raise FileError(f"piece {k}: {len(piece)} bytes, more than a piece holds")
        out += piece
        if len(piece) < PIECE:
            return bytes(out)
    raise FileError(f"more than {MAX_PIECES} pieces: not a file of the scope's drive")


def read_file(framed, name):
    """The file, read twice; FileError unless the name is plain and both reads are the same."""
    if not NAME.match(name):
        raise FileError(f"'{name}' is not a plain 8.3 name (letters, digits, _, one dot)")
    first = read_once(framed, name)
    if first != read_once(framed, name):
        raise FileError("the two reads differ (is the scope writing the file?): nothing written, try again")
    return first


def has_files(caps):
    """True when the reply to `:DECode? C` lists the capability `files`."""
    for word in caps.split():
        if word.startswith("has="):
            return "files" in word[4:].split(",")
    return False


def fail(message):
    print(message, file=sys.stderr)
    return 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("names", nargs="+", help="file names on the scope's drive, e.g. wave1.csv")
    p.add_argument("--out", default=".", help="the folder to write into")
    a = p.parse_args(argv)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from scope_usb import Scope                     # (only here: the tests need no USB)
    scope = Scope()
    try:
        caps = scope.query_text(":DECode? C").decode("ascii", "replace")
    except OSError as e:                            # pyusb's USBError: OWON's firmware does not answer
        return fail(f"no answer to :DECode? C ({e}): the scope runs OWON's own firmware or an older OpenHDS. Nothing was read.")
    if not has_files(caps):
        return fail("this build does not list the capability `files` (`:MEMory? D`), or the scope is in safe mode. "
                    "Nothing was read. Switch USB to MSC in the System list to reach the drive instead.")
    bad = 0
    os.makedirs(a.out, exist_ok=True)
    for name in a.names:
        try:
            data = read_file(scope.framed, name)
        except (FileError, OSError) as e:
            bad += 1
            print(f"FAILED  {name}: {e}", file=sys.stderr)
            continue
        if not data:
            bad += 1
            print(f"FAILED  {name}: no such file on the scope's drive (or it is empty, or the scope is logging to a file)", file=sys.stderr)
            continue
        path = os.path.join(a.out, name)
        with open(path, "wb") as f:
            f.write(data)
        print(f"ok      {name}: {len(data)} bytes -> {path}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
