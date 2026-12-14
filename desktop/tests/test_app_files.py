"""The file fetch of the Device dialog (Files page): files of the scope's own drive read twice over USB by the link
(`:MEMory? D`, Link.read_file) and written under their own names into a new folder scope_<date>_<time>. A name the
scope has no file for is said so; a file that was read stays when a later one fails or the fetch is cancelled. Not
while the app is busy, not on a build without the file read, not in safe mode. Every file here is made up."""
import datetime
import glob
import os
import shutil
import tempfile
import threading
import unittest

import app_helpers as ah
import helpers  # noqa: F401

from scopeapp import drivefiles, simbench
from scopeapp.drivefiles import DriveFiles
from scopelink import table
from scopelink.errors import Cancelled
from test_app_gui import BenchCase

BUILD = table.FILES_BUILD
OLDER = 29930842                    # the release before the file read
NOW = datetime.datetime(2026, 12, 14, 9, 30, 45)
PIECE = table.FILE_PIECE


def made_up(n):
    return bytes((k * 13 + (k >> 7) + 1) & 0xFF for k in range(n))


def temp_dir(case):
    folder = tempfile.mkdtemp(prefix="scopeapp_files_")
    case.addCleanup(shutil.rmtree, folder, True)
    return folder


def files_in(folder):
    return sorted(os.path.relpath(p, folder).replace(os.sep, "/")
                  for p in glob.glob(os.path.join(folder, "**", "*"), recursive=True))


def file_sent(sim, start=0):
    return [p for p in sim.received[start:] if p.startswith(b":MEMory? D")]


class Names(unittest.TestCase):
    def test_the_groups(self):
        self.assertEqual(drivefiles.names_of(("waves",)), ("wave1.csv", "wave2.csv", "wave3.csv", "wave4.csv"))
        self.assertEqual(drivefiles.names_of(("logs", "waves"))[-2:], ("DMM.TXT", "DECODE.TXT"))      # the page's order
        self.assertEqual(drivefiles.names_of(()), ())
        self.assertEqual(len(drivefiles.names_of(tuple(k for k, _ in drivefiles.GROUPS))), 20)
        self.assertEqual([k for k, _ in drivefiles.GROUPS], [k for k, _, _ in drivefiles.GROUPS_SHOWN])

    def test_every_name_is_one_the_table_builds(self):
        for _, names in drivefiles.GROUPS:
            for name in names:
                self.assertEqual(table.build_file_read(0, name).data, f":MEMory? D 0 {name}".encode("ascii"))

    def test_the_default_folder(self):
        from PySide6 import QtCore
        ah.qapp()
        documents = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DocumentsLocation)
        self.assertEqual(drivefiles.default_folder(), os.path.join(os.path.normpath(documents), "OpenHDS files"))

    def test_sizes(self):
        self.assertEqual([drivefiles.size_text(n) for n in (5, 1023, 2048, 90500, 3 * 1024 * 1024)],
                         ["5 bytes", "1023 bytes", "2 KB", "88 KB", "3.0 MB"])


class Client(ah.AppCase):
    def test_a_file_comes_back_in_the_gui_thread_with_its_progress(self):
        client, sim = self.make_client(simbench.BenchSim(realistic=False, build=BUILD))
        want = sim.files["BIG.BIN"] = made_up(PIECE + 10)
        got, steps, replied = [], [], []
        client.replied.connect(lambda *a: replied.append(a[:2]))
        main = threading.current_thread()
        client.read_file("big.bin", lambda value, error, seconds: got.append((value, error, threading.current_thread() is main)),
                         lambda n, total: steps.append((n, total, threading.current_thread() is main)))
        ah.pump(lambda: got, "the file")
        value, error, in_main = got[0]
        self.assertIsNone(error)
        self.assertEqual(value, want)
        self.assertTrue(in_main)
        self.assertEqual([s[:2] for s in steps], [(1, 0), (2, 4), (3, 4), (4, 4)])
        self.assertTrue(all(s[2] for s in steps))
        self.assertEqual(replied, [])                    # (not a reply of a command)
        self.assertEqual(client.outstanding, 0)

    def test_cancel(self):
        client, sim = self.make_client(simbench.BenchSim(realistic=False, build=BUILD))
        sim.files["BIG.BIN"] = made_up(40 * PIECE)
        got = []
        cancel = client.read_file("big.bin", lambda value, error, seconds: got.append(error))
        cancel.set()
        ah.pump(lambda: got, "the end of the read")
        self.assertIsInstance(got[0], Cancelled)
        self.assertLess(len(file_sent(sim)), 80)


class Controller(ah.AppCase):
    def make(self, build=BUILD, sim=None, **kw):
        sim = sim or simbench.BenchSim(realistic=False, build=build, **kw)
        client, sim = self.make_client(sim)
        self.holds = []
        files = DriveFiles(client, hold=lambda: self.holds.append("hold"), release=lambda: self.holds.append("release"))
        files._now = lambda: NOW
        return files, client, sim

    def fetch(self, files, names, out):
        self.assertTrue(files.start(names, out))
        ah.pump(lambda: not files.running, "the fetch to end")

    def log_rows(self, client):
        return [(e.sent, e.reply, e.state) for e in client.log.exchanges() if e.sent.startswith("File fetch")]

    def test_reads_twice_and_writes_what_the_scope_has(self):
        files, client, sim = self.make()
        out = temp_dir(self)
        self.assertEqual(files.why_not(), "")
        start = len(sim.received)
        self.fetch(files, drivefiles.names_of(("waves", "logs")), out)
        folder = os.path.join(out, "scope_20261214_093045")
        self.assertEqual(files_in(out), ["scope_20261214_093045", "scope_20261214_093045/DMM.TXT",
                                         "scope_20261214_093045/wave1.csv"])
        for name in ("wave1.csv", "DMM.TXT"):
            with open(os.path.join(folder, name), "rb") as f:
                self.assertEqual(f.read(), sim.files[name.upper()], name)
        self.assertEqual(sim.received[start:], file_sent(sim, start))          # nothing but the file read
        self.assertEqual(client.sets, [])
        self.assertEqual([n for n, _ in files.written], ["wave1.csv", "DMM.TXT"])
        self.assertEqual(files.absent, ["wave2.csv", "wave3.csv", "wave4.csv", "DECODE.TXT"])
        self.assertEqual(files.failed, [])
        self.assertEqual(files.folder, folder)
        status = files.status()
        self.assertIn(f"Written to {folder}: wave1.csv (", status)
        self.assertIn("Not on the scope: wave2.csv, wave3.csv, wave4.csv, DECODE.TXT.", status)
        self.assertEqual(self.holds, ["hold", "release"])
        self.assertEqual(files.fraction(), 1.0)
        rows = self.log_rows(client)
        self.assertEqual([r[2] for r in rows], ["note", "ok", "ok", "ok"])
        self.assertIn("2 written, 4 not on the scope, 0 failed", rows[-1][1])

    def test_nothing_there_leaves_no_folder(self):
        files, client, sim = self.make()
        sim.files.clear()
        out = temp_dir(self)
        self.fetch(files, drivefiles.names_of(("waves",)), out)
        self.assertEqual(files_in(out), [])
        self.assertIsNone(files.folder)
        self.assertIn("The scope has none of these files", files.status())
        self.assertEqual(self.log_rows(client)[-1][2], "note")

    def test_the_progress(self):
        files, client, sim = self.make()
        sim.files["WAVE2.CSV"] = made_up(2 * PIECE + 5)
        seen = []
        files.changed.connect(lambda: seen.append((files.running, files.index, files.piece, round(files.fraction(), 3))))
        self.fetch(files, ("wave2.csv", "wave3.csv"), temp_dir(self))
        self.assertIn((True, 0, (3, 6), 0.25), seen)
        self.assertIn((True, 0, (6, 6), 0.5), seen)
        self.assertEqual(seen[-1][0], False)
        self.assertEqual(files.fraction(), 1.0)

    def test_a_file_that_changes_between_the_reads_is_not_written_and_the_rest_is(self):
        files, client, sim = self.make()
        asked = []
        real = sim._file_read

        def growing(text):
            asked.append(text)
            if text.endswith("dmm.txt") or text.endswith("DMM.TXT"):
                sim.files["DMM.TXT"] += b"1.0,DCV\r\n"
            return real(text)
        sim._file_read = growing
        out = temp_dir(self)
        self.fetch(files, ("DMM.TXT", "wave1.csv"), out)
        self.assertEqual(files_in(out), ["scope_20261214_093045", "scope_20261214_093045/wave1.csv"])
        self.assertEqual([n for n, _ in files.failed], ["DMM.TXT"])
        self.assertIn("Not fetched: DMM.TXT: the two reads of DMM.TXT differ", files.status())
        self.assertEqual(self.log_rows(client)[-1][2], "bad")

    def test_a_folder_that_cannot_be_written(self):
        files, client, sim = self.make()
        out = temp_dir(self)
        blocker = os.path.join(out, "scope_20261214_093045")
        with open(blocker, "wb") as f:                   # a file where the folder would be
            f.write(b"x")
        self.fetch(files, ("wave1.csv",), out)
        self.assertEqual(files_in(out), ["scope_20261214_093045"])
        self.assertEqual([n for n, _ in files.failed], ["wave1.csv"])
        self.assertIn("not written", files.status())
        self.assertIsNone(files.folder)

    def test_an_old_file_is_never_overwritten(self):
        files, client, sim = self.make()
        out = temp_dir(self)
        folder = os.path.join(out, "scope_20261214_093045")
        os.makedirs(folder)
        with open(os.path.join(folder, "wave1.csv"), "wb") as f:
            f.write(b"mine")
        self.fetch(files, ("wave1.csv",), out)
        with open(os.path.join(folder, "wave1.csv"), "rb") as f:
            self.assertEqual(f.read(), b"mine")
        self.assertEqual([n for n, _ in files.failed], ["wave1.csv"])

    def test_cancel_keeps_what_was_written(self):
        files, client, sim = self.make()
        sim.files["WAVE2.CSV"] = made_up(60 * PIECE)
        out = temp_dir(self)
        self.assertTrue(files.start(("wave1.csv", "wave2.csv", "wave3.csv"), out))
        ah.pump(lambda: files.index >= 1, "the first file")
        files.cancel()
        ah.pump(lambda: not files.running, "the fetch to end")
        self.assertEqual(files_in(out), ["scope_20261214_093045", "scope_20261214_093045/wave1.csv"])
        self.assertIn("Cancelled: 2 of 3 names were not asked for.", files.status())
        self.assertEqual(self.holds, ["hold", "release"])
        self.assertLess(len(file_sent(sim)), 100)

    def test_who_is_refused(self):
        for kw, word in ((dict(build=OLDER), "cannot read its files out over USB"),
                         (dict(build=BUILD, firmware="safe"), "safe mode"),
                         (dict(build=None, firmware="stock"), "no OpenHDS firmware")):
            files, client, sim = self.make(**kw)
            out = temp_dir(self)
            self.assertIn(word, files.why_not(), kw)
            self.assertFalse(files.start(("wave1.csv",), out))
            self.assertEqual(file_sent(sim), [], kw)
            self.assertEqual(files_in(out), [])
            self.assertEqual(self.log_rows(client)[-1][2], "bad")
            self.assertEqual(self.holds, [])

    def test_not_while_the_app_is_busy_and_not_with_no_names(self):
        files, client, sim = self.make()
        files.blocked = lambda: "a capture loop is running"
        self.assertEqual(files.why_not(), "Not now: a capture loop is running.")
        self.assertFalse(files.start(("wave1.csv",), temp_dir(self)))
        files.blocked = lambda: ""
        self.assertFalse(files.start((), temp_dir(self)))
        self.assertIn("no file was asked for", files.status())
        self.assertEqual(file_sent(sim), [])

    def test_one_at_a_time(self):
        files, client, sim = self.make()
        out = temp_dir(self)
        self.assertTrue(files.start(("wave1.csv",), out))
        self.assertFalse(files.start(("DMM.TXT",), out))
        ah.pump(lambda: not files.running, "the fetch to end")
        self.assertEqual([n for n, _ in files.written], ["wave1.csv"])


class Page(BenchCase):
    def make_page(self, build=BUILD, **kw):
        bench, sim = self.make_bench(simbench.BenchSim(realistic=False, build=build, **kw))
        self.out = temp_dir(self)
        self.asked_folders = []
        bench.ask_folder = lambda title, folder: (self.asked_folders.append(folder), self.out)[1]
        bench.device.files._now = lambda: NOW
        bench.device.show()
        d = bench.device.dialog
        d.view.chosen.emit("files")
        return bench, sim, d

    def test_the_page(self):
        bench, sim, d = self.make_page()
        self.assertIs(d.pages.currentWidget(), d.files_page)
        self.assertEqual(list(d.files_groups), ["waves", "images", "logs", "settings"])
        self.assertEqual([k for k, box in d.files_groups.items() if box.isChecked()], ["waves", "images"])
        self.assertTrue(d.files_button.isEnabled())
        self.assertFalse(d.files_cancel.isEnabled())
        self.assertEqual(d.files_status.text(), drivefiles.HOW)

    def test_fetch_from_the_page(self):
        bench, sim, d = self.make_page()
        d.files_groups["logs"].setChecked(True)
        start = len(sim.received)
        d.files_button.click()
        ah.pump(lambda: bench.device.files.written and not bench.device.files.running, "the fetch")
        self.assertEqual(self.asked_folders, [drivefiles.default_folder()])
        self.assertEqual(files_in(self.out), ["scope_20261214_093045", "scope_20261214_093045/DMM.TXT",
                                              "scope_20261214_093045/wave1.csv"])
        self.assertEqual(len({p for p in file_sent(sim, start)}), 11 + 2)          # 11 names, and two more pieces of the wave file
        self.assertIn("Written to", d.files_status.text())
        self.assertTrue(d.files_button.isEnabled())
        self.assertEqual(d.files_button.text(), "Fetch files…")

    def test_nothing_ticked_asks_no_folder(self):
        bench, sim, d = self.make_page()
        for box in d.files_groups.values():
            box.setChecked(False)
        d.files_button.click()
        self.assertEqual(self.asked_folders, [])
        self.assertIn("nothing is ticked", d.files_status.text())
        self.assertEqual(file_sent(sim), [])

    def test_no_folder_chosen_reads_nothing(self):
        bench, sim, d = self.make_page()
        bench.ask_folder = lambda title, folder: ""
        d.files_button.click()
        self.assertFalse(bench.device.files.running)
        self.assertEqual(file_sent(sim), [])

    def test_an_older_build_says_why(self):
        bench, sim, d = self.make_page(build=OLDER)
        self.assertFalse(d.files_button.isEnabled())
        self.assertIn("cannot read its files out over USB", d.files_status.text())
        self.assertIn("System > USB = MSC", d.files_status.text())


if __name__ == "__main__":
    unittest.main()
