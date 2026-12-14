"""`:MEMory? D <piece> <name>`, the file read (fw/decode_ui.c file_send, step 59; builds from 29977833 on, named `files`
in `:DECode? C`): a framed reply of the bytes of a file in the root of the scope's drive from byte piece x 32768 on, at
most 32768; the length 0 when there is no such file. Only the app's own fetch asks it: the table builds it for
build_file_read alone, so the typed line and the SCPI bridge cannot. The link's read_file() reads a file twice and
compares. Every file here is made up."""
import os
import struct
import threading
import unittest

import helpers  # noqa: F401  (puts desktop/ on the import path)
from helpers import WAIT, LinkCase

from scopelink import SimScope, gate, table
from scopelink import sim as sim_module
from scopelink.errors import BadArgument, Cancelled, DriveFileError, GateError, NotAvailable
from scopelink.link import Firmware, Identity, file_refusal
from scopelink.parsers import parse_caps
from scopelink.table import Reply

os.environ["SCOPEAPP_FORBID_REAL"] = "1"

BUILD, PIECE = 29977833, 32768
BAD_NAMES = ("../wave1.csv", "1:/wave1.csv", "a/b.csv", "a\\b.csv", "wave*.csv", "wave?.csv", "waveform1.csv",
             "wave1.csvx", "wave1.", ".csv", "wave1..csv", "a b.csv", "", "0:wave1.csv")


def made_up(n):
    return bytes((k * 13 + (k >> 7) + 1) & 0xFF for k in range(n))


def file_sent(sim, start=0):
    return [p for p in sim.received[start:] if p.startswith(b":MEMory? D")]


class TableAndGate(unittest.TestCase):
    def test_the_constants(self):
        self.assertEqual((table.FILES_BUILD, table.FILE_PIECE, table.FILE_PIECES), (BUILD, PIECE, 256))

    def test_one_piece_of_a_file(self):
        command = table.build_file_read(0, "wave1.csv")
        self.assertEqual(command.data, b":MEMory? D 0 wave1.csv")
        self.assertEqual((command.kind, command.arg, command.entry.path), (table.QUERY, "D 0 wave1.csv", ":MEMory"))
        self.assertEqual(gate.check(command.data), (":MEMory", "query", "D 0 wave1.csv"))
        self.assertIsNone(gate.denied(command.data))
        self.assertEqual(table.build_file_read(255, "ABCDEFGH.TXT").data, b":MEMory? D 255 ABCDEFGH.TXT")
        self.assertLessEqual(len(table.build_file_read(255, "ABCDEFGH.TXT").data), gate.MAX_LEN)    # the longest there is
        self.assertEqual(table.build_file_read(3, "NOTES_1").data, b":MEMory? D 3 NOTES_1")       # no dot

    def test_its_reply_is_framed_of_any_length_up_to_a_piece_and_it_reads_in_any_mode(self):
        command = table.build_file_read(0, "wave1.csv")
        e = command.entry
        self.assertIs(e.reply, Reply.FRAMED)
        self.assertEqual(e.requires, ())
        self.assertTrue(all(n in e.lengths for n in (0, 1, 4096, PIECE)))
        self.assertNotIn(PIECE + 1, e.lengths)
        self.assertEqual(table.TABLE[":MEMory"].lengths, (0, 4000, 8000, 16000))      # the table's own entry is as it was
        self.assertEqual(table.TABLE[":MEMory"].requires, (("query", "run", "STOP"),))

    def test_what_is_no_piece_of_a_file_is_not_built(self):
        for piece, name in [(-1, "wave1.csv"), (256, "wave1.csv"), (1000, "a"), ("0", "wave1.csv"), (0.0, "wave1.csv"),
                            (True, "wave1.csv"), (0, None), (0, b"wave1.csv")] + [(0, n) for n in BAD_NAMES]:
            with self.assertRaises(BadArgument, msg=(piece, name)):
                table.build_file_read(piece, name)

    def test_the_typed_line_and_the_bridge_cannot_build_it(self):
        for text in ("D 0 wave1.csv", "D", "D 0", "d 0 wave1.csv"):
            with self.assertRaises(BadArgument, msg=text):
                table.build_query(":MEMory", text)
        self.assertEqual(table.query_arguments(table.TABLE[":MEMory"]), [None])

    def test_the_gate_takes_the_one_form_and_nothing_near_it(self):
        for data in (b":MEMory? D 00 wave1.csv", b":MEMory? D 256 wave1.csv", b":MEMory? D 0 ../x.csv",
                     b":MEMory? D 0 waveform1.csv", b":MEMory? D 0 wave1.csvx", b":MEMory? D wave1.csv",
                     b":MEMory? D 0", b":MEMory? D 0 a b", b":MEMory? D 0 1:/a.csv", b":MEMory? d 0 wave1.csv",
                     b":MEMory? D 0 wave1.", b":MEMory? D 0 .csv", b":CH1:SCALe? D 0 wave1.csv", b":DECode? D 0 wave1.csv"):
            with self.assertRaises(GateError, msg=data):
                gate.check(data)
        self.assertEqual(gate.check(b":MEMory? F 0 32768"), (":MEMory", "query", "F 0 32768"))    # the flash read as before

    def test_no_other_command_came_with_it(self):
        self.assertEqual(table.TABLE[":MEMory"].query_args, ())
        for word in ("D 0 wave1.csv", "D"):
            with self.assertRaises(BadArgument):
                table.build_set(":MEMory", word)


def frame(sim, text):
    sim.feed(f":MEMory? {text}".encode("ascii"))
    reply = sim.take()
    return struct.unpack_from("<I", reply)[0], reply[4:]


class Simulator(unittest.TestCase):
    def test_the_constants_agree_with_the_table(self):
        self.assertEqual((sim_module.FILES_BUILD, sim_module.FILE_PIECE), (table.FILES_BUILD, table.FILE_PIECE))

    def test_the_made_up_files(self):
        sim = SimScope(build=BUILD)
        self.assertEqual(sorted(sim.files), ["DMM.TXT", "WAVE1.CSV"])
        rows = [line for line in sim.files["WAVE1.CSV"].decode("ascii").splitlines() if line[:1].isdigit()]
        self.assertEqual(len(rows), 7968)                              # as the firmware writes an 8K file from this build on
        self.assertEqual([int(r.split(",")[0]) for r in rows], list(range(7968)))
        other = SimScope(build=BUILD)
        other.files["X.TXT"] = b"x"
        self.assertNotIn("X.TXT", sim.files)                           # each scope its own drive

    def test_a_file_in_pieces(self):
        sim = SimScope(build=BUILD)
        data = sim.files["BIG.BIN"] = made_up(2 * PIECE + 100)
        self.assertEqual(frame(sim, "D 0 big.bin"), (PIECE, data[:PIECE]))                 # the name in either case
        self.assertEqual(frame(sim, "D 1 BIG.BIN"), (PIECE, data[PIECE:2 * PIECE]))
        self.assertEqual(frame(sim, "D 2 Big.Bin"), (100, data[2 * PIECE:]))
        self.assertEqual(frame(sim, "D 3 big.bin"), (0, b""))

    def test_what_it_does_not_take_gets_the_length_0(self):
        sim = SimScope(build=BUILD)
        for text in ["D 0 wave2.csv", "D", "D 0", "D wave1.csv", "D 0 wave1.csv x", "D 1000 wave1.csv", "D 5 wave1.csv"] + [
                f"D 0 {n}" for n in BAD_NAMES if n]:
            self.assertEqual(frame(sim, text), (0, b""), text)
        self.assertEqual(sim.crashes, [])

    def test_in_any_mode_and_not_while_the_scope_logs(self):
        sim = SimScope(build=BUILD)
        want = sim.files["DMM.TXT"]
        self.assertEqual(frame(sim, "D 0 dmm.txt"), (len(want), want))                     # running
        sim.feed(b":MODe DMM")
        sim.take()
        self.assertEqual(frame(sim, "D 0 dmm.txt"), (len(want), want))
        sim.files_busy = True
        self.assertEqual(frame(sim, "D 0 dmm.txt"), (0, b""))

    def test_safe_mode_gets_the_length_0(self):
        sim = SimScope(firmware="safe", build=BUILD)
        self.assertEqual(frame(sim, "D 0 dmm.txt"), (0, b""))

    def test_an_older_build_answers_as_the_firmware_did_then(self):
        sim = SimScope(build=BUILD - 1)                                # the plain :MEMory?: running, so the length 0
        self.assertEqual(frame(sim, "D 0 dmm.txt"), (0, b""))
        sim.s["stopped"] = True
        self.assertEqual(frame(sim, "D 0 dmm.txt")[0], sim._depth())   # ... and stopped, the capture

    def test_the_caps_name_it_from_its_build_on(self):
        self.assertEqual(SimScope(build=BUILD).caps_has[-2:], ("flash", "files"))
        self.assertNotIn("files", SimScope(build=BUILD - 1).caps_has)
        sim = SimScope(build=BUILD)
        sim.feed(b":DECode? C")
        self.assertIn("files", parse_caps(sim.take().decode("ascii")).has)


class ReadFile(LinkCase):
    def test_a_file_twice_in_pieces_and_nothing_else(self):
        sim = SimScope(build=BUILD)
        want = sim.files["BIG.BIN"] = made_up(2 * PIECE + 100)
        link, sim = self.make(sim)
        start = len(sim.received)
        seen = []
        data = link.read_file("big.bin", progress=lambda done, total: seen.append((done, total))).result(WAIT)
        self.assertEqual(data, want)
        asked = [b":MEMory? D %d big.bin" % k for k in range(3)]
        self.assertEqual(sim.received[start:], asked * 2)
        self.assertEqual(seen, [(1, 0), (2, 0), (3, 6), (4, 6), (5, 6), (6, 6)])
        self.assertEqual(sim.crashes + sim.rejected, [])
        self.assertIn(":MEMory? D 0 big.bin", self.log_text())

    def test_a_file_that_ends_on_a_piece_boundary(self):
        sim = SimScope(build=BUILD)
        want = sim.files["TWO.BIN"] = made_up(2 * PIECE)
        link, sim = self.make(sim)
        start = len(sim.received)
        self.assertEqual(link.read_file("two.bin").result(WAIT), want)
        self.assertEqual(len(sim.received[start:]), 6)                 # 0, 1 and the empty piece 2, twice

    def test_no_such_file_is_empty_and_asked_once(self):
        link, sim = self.make(SimScope(build=BUILD))
        start = len(sim.received)
        self.assertEqual(link.read_file("wave2.csv").result(WAIT), b"")
        self.assertEqual(sim.received[start:], [b":MEMory? D 0 wave2.csv"])

    def test_in_any_mode(self):
        link, sim = self.make(SimScope(build=BUILD))
        self.assertFalse(sim.s["stopped"])
        self.assertEqual(link.read_file("DMM.TXT").result(WAIT), sim.files["DMM.TXT"])
        link.set(":MODe", "DMM", confirmed=True).result(WAIT)
        self.assertEqual(link.read_file("DMM.TXT").result(WAIT), sim.files["DMM.TXT"])
        self.assertNotIn(b":TRIGger:STATus?", sim.received)

    def test_which_builds_are_asked(self):
        for sim in (SimScope(build=BUILD - 1), SimScope(build=29930842), SimScope(firmware="safe", build=BUILD),
                    SimScope(firmware="stock", build=None)):
            link, sim = self.make(sim)
            with self.assertRaises(NotAvailable, msg=sim.build):
                link.read_file("wave1.csv").result(WAIT)
            self.assertEqual(file_sent(sim), [], sim.build)
        sim = SimScope(build=BUILD + 5)
        sim.caps_has = tuple(name for name in sim.caps_has if name != "files")
        link, sim = self.make(sim)
        with self.assertRaises(NotAvailable):
            link.read_file("wave1.csv").result(WAIT)
        self.assertEqual(file_sent(sim), [])

    def test_the_worker_refuses_a_piece_where_there_is_no_file_read(self):
        link, sim = self.make(SimScope(build=BUILD - 1))
        with self.assertRaises(NotAvailable):
            link._submit(table.build_file_read(0, "wave1.csv")).result(WAIT)
        self.assertEqual(file_sent(sim), [])

    def test_a_name_that_is_not_plain_is_never_sent(self):
        link, sim = self.make(SimScope(build=BUILD))
        for name in BAD_NAMES:
            with self.assertRaises(BadArgument, msg=name):
                link.read_file(name).result(WAIT)
        self.assertEqual(file_sent(sim), [])

    def test_the_two_reads_differ(self):
        sim = SimScope(build=BUILD)
        sim.files["LOG.TXT"] = b"one line\r\n"
        link, sim = self.make(sim)
        asked = []
        real = sim._file_read

        def growing(text):                               # the scope appends to the file between the two reads
            asked.append(text)
            if len(asked) == 2:
                sim.files["LOG.TXT"] += b"another\r\n"
            return real(text)
        sim._file_read = growing
        with self.assertRaises(DriveFileError) as caught:
            link.read_file("log.txt").result(WAIT)
        self.assertIn("differ", str(caught.exception))

    def test_cancel_with_the_event_after_the_piece_on_its_way(self):
        sim = SimScope(build=BUILD)
        sim.files["BIG.BIN"] = made_up(5 * PIECE)
        link, sim = self.make(sim)
        cancel = threading.Event()
        start = len(sim.received)

        def progress(done, total):
            if done == 2:
                cancel.set()
        with self.assertRaises(Cancelled):
            link.read_file("big.bin", progress=progress, cancel=cancel).result(WAIT)
        self.assertEqual(len(file_sent(sim, start)), 2)

    def test_a_progress_callback_that_raises_does_not_stop_it(self):
        link, sim = self.make(SimScope(build=BUILD))

        def progress(done, total):
            raise RuntimeError("a GUI bug")
        self.assertEqual(link.read_file("DMM.TXT", progress=progress).result(WAIT), sim.files["DMM.TXT"])


class Refusal(unittest.TestCase):
    """file_refusal(identity): why a scope's files cannot be read over USB, or ""."""

    def ident(self, build, caps=None, firmware=Firmware.PATCHED, patch=True, safe=False):
        return Identity("OWON,HDS2202S,SIM00001,V2.5.1", "HDS2202S_LS", firmware, build, patch, safe, False, None, caps)

    def caps(self, *names):
        return parse_caps(f"# caps build={BUILD} has={','.join(names)}\n# end")

    def test_who_may(self):
        self.assertEqual(file_refusal(self.ident(BUILD, self.caps("flash", "files"))), "")
        self.assertEqual(file_refusal(self.ident(1, self.caps("files"))), "")             # its own words count

    def test_who_may_not(self):
        for ident_, word in ((None, "no scope"),
                             (self.ident(BUILD + 9, self.caps("rows", "flash")), "does not say"),
                             (self.ident(BUILD), "does not say"),                         # no caps at all
                             (self.ident(BUILD, self.caps("files"), firmware=Firmware.SAFE_MODE, patch=False, safe=True),
                              "safe mode"),
                             (self.ident(None, firmware=Firmware.STOCK, patch=False), "OpenHDS"),
                             (self.ident(BUILD, self.caps("files"), patch=False), "accepted")):
            self.assertIn(word, file_refusal(ident_), ident_)


if __name__ == "__main__":
    unittest.main()
