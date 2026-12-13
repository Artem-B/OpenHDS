"""tools/usb_file.py without a scope: the reading and its checks against a stand-in for the scope's framed reply, and
main() against a stand-in for tools/scope_usb.py (no USB).
python tools/test_usb_file.py"""
import contextlib
import io
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import usb_file  # noqa: E402

PIECE = usb_file.PIECE


def content(n):
    return bytes((k * 13 + (k >> 7) + 1) & 255 for k in range(n))


class Scope:
    """`:MEMory? D <piece> <name>` as the firmware answers it. `flip`: the second read of the file differs."""

    def __init__(self, files, caps="files", flip=False):
        self.files, self.caps, self.flip, self.asked = {k.upper(): v for k, v in files.items()}, caps, flip, []

    def query_text(self, cmd):
        assert cmd == ":DECode? C"
        return f"# caps build=1 model=X modes=DMX has=strips,flash,{self.caps}\n# end\n".encode()

    def framed(self, cmd):
        self.asked.append(cmd)
        _, word, piece, name = cmd.split()
        assert word == "D" and len(cmd) <= 35, cmd
        data = self.files.get(name.upper(), b"")[int(piece) * PIECE:(int(piece) + 1) * PIECE]
        if self.flip and data and sum(1 for c in self.asked if c == cmd) == 2:
            data = bytes([data[0] ^ 1]) + data[1:]
        return data


def run(scope, argv):
    out, err = io.StringIO(), io.StringIO()
    fake = types.ModuleType("scope_usb")
    fake.Scope = lambda: scope
    with mock.patch.dict(sys.modules, {"scope_usb": fake}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = usb_file.main(argv)
    return code, out.getvalue(), err.getvalue()


class Reading(unittest.TestCase):
    def test_a_file_of_several_pieces_and_a_short_last_one(self):
        data = content(3 * PIECE + 17)
        s = Scope({"wave1.csv": data})
        self.assertEqual(usb_file.read_file(s.framed, "wave1.csv"), data)
        self.assertEqual(len(s.asked), 8)

    def test_a_file_that_ends_on_a_piece_boundary(self):
        data = content(2 * PIECE)
        s = Scope({"a.bin": data})
        self.assertEqual(usb_file.read_file(s.framed, "a.bin"), data)
        self.assertEqual(s.asked[:3], [":MEMory? D 0 a.bin", ":MEMory? D 1 a.bin", ":MEMory? D 2 a.bin"])

    def test_no_such_file_reads_empty(self):
        self.assertEqual(usb_file.read_file(Scope({}).framed, "wave2.csv"), b"")

    def test_two_reads_that_differ_are_refused(self):
        with self.assertRaises(usb_file.FileError):
            usb_file.read_file(Scope({"wave1.csv": content(500)}, flip=True).framed, "wave1.csv")

    def test_names_that_are_not_plain_are_never_sent(self):
        s = Scope({})
        for name in ("../x.csv", "1:/wave1.csv", "a/b.csv", "wave*.csv", "waveform1.csv", "wave1.csvx", "wave1.", ".csv", "a b.csv", ""):
            with self.assertRaises(usb_file.FileError, msg=name):
                usb_file.read_file(s.framed, name)
        self.assertEqual(s.asked, [])

    def test_a_reply_longer_than_a_piece_is_refused(self):
        with self.assertRaises(usb_file.FileError):          # (an older build answers D with the capture)
            usb_file.read_once(lambda cmd: bytes(PIECE + 1), "wave1.csv")


class Main(unittest.TestCase):
    def test_files_are_written(self):
        data = content(PIECE + 5)
        with tempfile.TemporaryDirectory() as d:
            code, out, err = run(Scope({"wave1.csv": data, "DMM.TXT": b"x"}), ["wave1.csv", "DMM.TXT", "--out", d])
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(open(os.path.join(d, "wave1.csv"), "rb").read(), data)
            self.assertEqual(open(os.path.join(d, "DMM.TXT"), "rb").read(), b"x")

    def test_a_missing_file_is_exit_1_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, err = run(Scope({"wave1.csv": b"abc"}), ["wave2.csv", "wave1.csv", "--out", d])
            self.assertEqual(code, 1)
            self.assertIn("wave2.csv: no such file", err)
            self.assertEqual(os.listdir(d), ["wave1.csv"])

    def test_a_build_without_the_capability_is_asked_nothing(self):
        s = Scope({"wave1.csv": b"abc"}, caps="plot,bode")
        with tempfile.TemporaryDirectory() as d:
            code, out, err = run(s, ["wave1.csv", "--out", d])
            self.assertEqual((code, s.asked, os.listdir(d)), (1, [], []))
            self.assertIn("files", err)

    def test_profiles_is_not_files(self):
        self.assertFalse(usb_file.has_files("# caps has=strips,profiles\n"))
        self.assertTrue(usb_file.has_files("# caps build=1 has=strips,files\n# end"))


if __name__ == "__main__":
    unittest.main()
