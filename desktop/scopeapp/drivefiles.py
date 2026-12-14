"""The Files page of the Device dialog: files of the scope's own drive copied to this PC over USB.

The scope keeps saved waveforms (wave1.csv ...), screenshots (image1.bmp ...), its logs (DMM.TXT, DECODE.TXT) and
its settings files (METER.TXT, THEME1.TXT ...) on an 8 MB drive of its own. To reach them it had to be switched to a
USB drive (System > USB = MSC), and as one it takes no commands. From build FILES_BUILD on the firmware hands a file
over while it stays what it is (`:MEMory? D <piece> <name>`, docs/SCPI.md), and "Fetch files…" uses that: each ticked
file is read through the link (scopelink's Link.read_file: pieces of 32 KB, the whole file twice, both reads the
same) and written into a new folder scope_<date>_<time> in the folder the user chose (Documents/OpenHDS files unless
told otherwise), under its own name. The firmware cannot list the drive, so the page asks for the names a scope can
have; a name the scope has no file for is said so and is no failure.

It only reads: the file read is the one command it sends, and nothing else in the app can send that one (the table
builds it for the link's read_file alone; the typed line and the SCPI bridge cannot). Not while the app is in the
middle of something that takes many commands (`blocked`: the SCPI bridge's busy rule), not on a build without the
file read (features: `files`), not in safe mode. The live view is held while it reads. A file that was read stays
written when a later one fails or the fetch is cancelled; a folder with nothing in it is taken away. Every start,
refusal and outcome goes to the command log as a row of its own.
"""
import datetime
import os

from PySide6 import QtCore

from scopelink import Firmware
from scopelink.errors import Cancelled
from scopelink.table import FILES_BUILD

from . import builds

WHAT = "File fetch"                 # its rows in the command log
FOLDER_NAME = "OpenHDS files"       # in Documents: where the folder question starts
# the names a scope can have, by group: key, the files
GROUPS = (
    ("waves", ("wave1.csv", "wave2.csv", "wave3.csv", "wave4.csv")),
    ("images", ("image1.bmp", "image2.bmp", "image3.bmp", "image4.bmp", "HDS2XX.bmp")),
    ("logs", ("DMM.TXT", "DECODE.TXT")),
    ("settings", ("METER.TXT",) + tuple(f"THEME{n}.TXT" for n in range(1, 9))),
)
# ... as the page shows them: key, the box's text, its tip
GROUPS_SHOWN = (
    ("waves", "Waveforms (wave1.csv …)", "wave1.csv to wave4.csv: Save > File type Wave > Save file on the scope"),
    ("images", "Screenshots (image1.bmp …)", "image1.bmp to image4.bmp and HDS2XX.bmp: Save > File type Image, and a "
                                             "long press of Save"),
    ("logs", "Logs (DMM.TXT, DECODE.TXT)", "The multimeter's log and the decoder's packet log (Log to file)"),
    ("settings", "Settings (METER.TXT, THEME1.TXT …)", "METER.TXT and THEME1.TXT to THEME8.TXT: the sensors' settings "
                                                       "and your own colour themes"),
)
TICKED = ("waves", "images")        # the boxes ticked when the page is first shown
HOW = ("Reads each ticked file that is on the scope twice, checks that both reads are the same, and writes it under "
       "its own name into a new folder scope_<date>_<time> in the folder you choose.")
NO_SCOPE = "No scope connected."
SAFE = ("The scope is in safe mode, where OpenHDS does not read its files out. Switch the scope off and on (without "
        "Back held), then try again.")
NO_PATCH = ("The scope runs no OpenHDS firmware that the app accepts: only OpenHDS reads its files out over USB. "
            "Switch the scope to a USB drive instead (System > USB = MSC).")
TOO_OLD = (f"This firmware build cannot read its files out over USB: that came with build {builds.text(FILES_BUILD)}. "
           "Install a newer build from the Update dialog, or switch the scope to a USB drive (System > USB = MSC).")


def names_of(groups):
    """The file names of these groups' keys, in the page's order."""
    return tuple(name for key, names in GROUPS if key in groups for name in names)


def default_folder():
    """Documents/OpenHDS files, where the folder question starts (made when the first file is written)."""
    documents = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DocumentsLocation)
    return os.path.join(os.path.normpath(documents or os.path.expanduser("~")), FOLDER_NAME)


def size_text(n):
    return f"{n} bytes" if n < 1024 else f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


class DriveFiles(QtCore.QObject):
    """One fetch at a time: start(names, folder), cancel(); `changed` after every step. blocked() -> why the app is
    busy, or ""; hold() / release() keep the live view quiet while it reads."""
    changed = QtCore.Signal()

    def __init__(self, client, blocked=None, hold=None, release=None, parent=None):
        super().__init__(parent)
        self.client = client
        self.blocked = blocked or (lambda: "")
        self.hold = hold or (lambda: None)
        self.release = release or (lambda: None)
        self.running = False
        self.names = ()                         # the files of this fetch, in order
        self.index = 0                          # the one being read
        self.piece = (0, 0)                     # pieces read of it, pieces in all (0 until its end is known)
        self.folder = None                      # the folder the last fetch wrote into (None: it wrote nothing)
        self.written = []                       # (name, bytes) of the files written
        self.absent = []                        # names the scope has no file for
        self.failed = []                        # (name, why) of files that were not written
        self.outcome = ""                       # what the last fetch came to
        self._out = None
        self._cancel = None
        self._now = datetime.datetime.now       # (a test sets the clock)

    def why_not(self):
        """Why no fetch can start now, in one sentence, or ""."""
        c = self.client
        if not c.connected or c.identity is None:
            return NO_SCOPE
        ident = c.identity
        if ident.safe or ident.firmware is Firmware.SAFE_MODE:
            return SAFE
        if not c.patch:
            return NO_PATCH
        if not c.features.has("files"):
            return TOO_OLD
        busy = self.blocked()
        return f"Not now: {busy}." if busy else ""

    def refuse(self, why):
        """A fetch that does not start: in the command log, and on the page."""
        self.client.log.action(WHAT, f"not started: {why}", "bad")
        if not self.why_not():
            self.outcome = f"Not started: {why}."
        self.changed.emit()

    def start(self, names, out_dir):
        """Read these files and write those the scope has into a new folder in out_dir. False when it did not start."""
        if self.running:
            return False
        why = self.why_not()
        if why:
            self.refuse(why)
            return False
        if not names:
            self.refuse("no file was asked for")
            return False
        self.running, self.names, self.index, self.piece = True, tuple(names), 0, (0, 0)
        self.folder, self.written, self.absent, self.failed, self.outcome = None, [], [], [], ""
        self._out = os.path.join(out_dir, self._now().strftime("scope_%Y%m%d_%H%M%S"))
        self.hold()
        self.client.log.action(WHAT, f"started: {len(self.names)} names asked for, each file read twice, for {self._out}", "note")
        self._next()
        self.changed.emit()
        return True

    def cancel(self):
        """Stop after the piece on its way; files already written stay."""
        if self.running and self._cancel is not None:
            self._cancel.set()

    def fraction(self):
        """How far the fetch is: the files done, and of the one being read the pieces done."""
        if not self.names:
            return 0.0
        if not self.running:
            return 1.0 if self.outcome and (self.written or self.absent or self.failed) else 0.0
        done, total = self.piece
        return (self.index + (done / total if total else 0.0)) / len(self.names)

    def _next(self):
        self.piece = (0, 0)
        self._cancel = self.client.read_file(self.names[self.index], self._finished, self._progressed)

    def _progressed(self, done, total):
        self.piece = (done, total)
        self.changed.emit()

    def _write(self, name, data):
        os.makedirs(self._out, exist_ok=True)
        with open(os.path.join(self._out, name), "xb") as f:
            f.write(data)
        self.folder = self._out

    def _finished(self, data, error, seconds):
        name = self.names[self.index]
        cancelled = isinstance(error, Cancelled)
        if cancelled:
            pass
        elif error is not None:
            why = str(error) or type(error).__name__
            self.failed.append((name, why))
            self.client.log.action(WHAT, f"{name} failed: {why}; not written", "bad")
        elif not data:
            self.absent.append(name)
        else:
            try:
                self._write(name, data)
            except OSError as e:
                why = e.strerror or str(e)
                self.failed.append((name, f"not written: {why}"))
                self.client.log.action(WHAT, f"{name} not written to {self._out}: {why}", "bad")
            else:
                self.written.append((name, len(data)))
                self.client.log.action(WHAT, f"{name} written, {len(data)} bytes, read in {seconds:.1f} s", "ok")
        self.index += 1
        if cancelled or self.index >= len(self.names):
            return self._end(cancelled)
        self._next()
        self.changed.emit()

    def _end(self, cancelled):
        self.running, self._cancel = False, None
        self.release()
        parts = []
        if self.written:
            files = ", ".join(f"{name} ({size_text(n)})" for name, n in self.written)
            parts.append(f"Written to {self.folder}: {files}.")
        if self.failed:
            parts.append("Not fetched: " + "; ".join(f"{name}: {why}" for name, why in self.failed) + ".")
        if self.absent:
            parts.append("Not on the scope: " + ", ".join(self.absent) + ".")
        if cancelled:
            left = len(self.names) - len(self.written) - len(self.absent) - len(self.failed)
            parts.append(f"Cancelled: {left} of {len(self.names)} names were not asked for.")
        if not self.written and not self.failed and not cancelled:
            parts.append("The scope has none of these files (or it is logging to a file just now).")
        self.outcome = " ".join(parts)
        state = "bad" if self.failed else "note" if cancelled or not self.written else "ok"
        self.client.log.action(WHAT, f"ended: {len(self.written)} written, {len(self.absent)} not on the scope, "
                                     f"{len(self.failed)} failed{', cancelled' if cancelled else ''}", state)
        self.changed.emit()

    def status(self):
        """What the page says: the reading on its way; else why none can start now and what the last one came to; else
        what it does."""
        if self.running:
            done, total = self.piece
            pieces = f", piece {done} of {total}" if total else ""
            return f"Reading {self.names[self.index]} ({self.index + 1} of {len(self.names)}){pieces}…"
        return " ".join(text for text in (self.why_not(), self.outcome) if text) or HOW
