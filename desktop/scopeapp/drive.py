"""The scope as a drive: finding it, copying the package onto it, proving the copy, letting go.

This is the drive half of tools/usb_update.py (the proven hands-off update), copied here so that
the app stands on its own, with its checks kept as they are:

  - the scope's drive is the drive letter that was not there before the scope was asked, and it
    must be removable, smaller than 64 MB and have a `system` directory in its root;
  - the package is written to <drive>/Scope.upp and synced, then read back past the Windows cache
    (FILE_FLAG_NO_BUFFERING: a normal read of a file just written is answered from the cache and
    would prove nothing) and compared by SHA-256; one mismatch is retried once, a second ends it;
  - before writing, the package must fit (an old Scope.upp on the drive counts as room);
  - no other file on the drive is touched;
  - afterwards the volume is flushed, locked and dismounted through its handle, so that Windows
    has nothing pending on it when the scope restarts. Best effort: the first step that is refused
    ends it and is reported; it never fails the update, because the copy is already proven.

Everything that asks the system is in WindowsDrives and LinuxDrives; `for_this_pc()` gives the one that fits, and a
stand-in with the same methods (the simulator's drive, a test's temp folder) takes its place where there is no scope.

On Linux the "letter" is the name of the block device (sdb, or sdb1 if the disk has partitions). A desktop mounts a new
drive by itself; where nobody does within MOUNT_GRACE seconds, udisksctl is asked to (what the file manager uses: no
password for who is logged in at the PC). The copy is read back with O_DIRECT, past the page cache, and afterwards the
drive is unmounted. On any other system there is no drive side: `supported()` says so.
"""
import ctypes
import errno
import hashlib
import mmap
import os
import re
import shutil
import subprocess
import sys
import time

from .package import NAME_ON_DRIVE

PLATFORM = os.name                             # "nt" where the real drive side works
DRIVE_REMOVABLE = 2                            # GetDriveTypeW
MAX_DRIVE_BYTES = 64 << 20                     # the scope's drive is 8 MB
CHUNK = 1 << 16
MOUNT_GRACE = 3.0                              # seconds a Linux desktop gets to mount a new drive by itself
MOUNT_AGAIN = 3.0                              # ... and between two tries of ours
UNRELEASED = "no harm, the copy was already verified by the uncached read-back"

# Win32: CreateFileW access / share / disposition / flag, volume control codes
GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
SHARE_READ, SHARE_WRITE, SHARE_DELETE = 1, 2, 4
OPEN_EXISTING = 3
FILE_FLAG_NO_BUFFERING = 0x20000000
FSCTL_LOCK_VOLUME, FSCTL_DISMOUNT_VOLUME = 0x00090018, 0x00090020
INVALID_HANDLE = ctypes.c_void_p(-1).value


class DriveError(Exception):
    """An expected failure of the drive side; the text is for the user."""


# ---- pure helpers ----

def drive_problem(root, total_bytes, kind=DRIVE_REMOVABLE):
    """Why the volume at `root` cannot be the scope's drive, or None if it qualifies."""
    if kind != DRIVE_REMOVABLE:
        return "not a removable drive"
    if total_bytes >= MAX_DRIVE_BYTES:
        return f"{total_bytes / 2**20:.0f} MB, the scope's drive is below {MAX_DRIVE_BYTES >> 20} MB"
    if not os.path.isdir(os.path.join(root, "system")):
        return "no 'system' directory in its root"
    return None


def label(drives, letter):
    """The drive as the user knows it: `E:`, or `/dev/sdb`."""
    named = getattr(drives, "label", None)
    return named(letter) if named else f"{letter}:"


def find_drive(drives, before):
    """One look for the scope's drive among the letters that were not there `before`:
    (letter, None), or (None, why not)."""
    why = getattr(drives, "nothing_new", "no new drive letter")
    for letter in sorted(drives.letters() - set(before)):
        try:
            root = drives.root(letter)
            problem = drive_problem(root, drives.space(root)[0], drives.kind(root))
        except OSError as e:
            problem = e.strerror or str(e)
        if problem is None:
            return letter, None
        why = f"{label(drives, letter)} {problem}" if label(drives, letter).endswith(":") else f"{label(drives, letter)}: {problem}"
    return None, why


def write_synced(data, dst, progress=None):
    """Write the file and have it on the device before returning."""
    with open(dst, "wb") as f:
        for k in range(0, len(data), CHUNK):
            f.write(data[k:k + CHUNK])
            if progress:
                progress(min(len(data), k + CHUNK), len(data))
        f.flush()
        os.fsync(f.fileno())


def copy_verified(drives, data, dst, attempts=2, say=None, progress=None):
    """Write data to dst (synced to the device), read dst back and compare SHA-256; a mismatch is
    retried once. Returns the hex digest. progress(fraction 0..1): writing is the first half,
    reading back the second."""
    want = hashlib.sha256(data).hexdigest()
    for left in reversed(range(attempts)):
        write_synced(data, dst, (lambda done, total: progress(0.5 * done / total)) if progress else None)
        if drives.digest(dst, (lambda done, total: progress(0.5 + 0.5 * done / max(total, 1))) if progress else None) == want:
            return want
        if say:
            say(f"{dst} reads back different from the package" + (": copying again" if left else ""))
    raise DriveError(f"{dst} still reads back wrong after {attempts} copies")


def install_package(drives, src, root, say=None, progress=None):
    """src -> <root>Scope.upp, verified. Fails before writing if it cannot fit."""
    dst = os.path.join(root, NAME_ON_DRIVE)
    with open(src, "rb") as f:
        data = f.read()
    # overwriting an old Scope.upp gives its clusters back first
    free = drives.space(root)[1] + (os.path.getsize(dst) if os.path.isfile(dst) else 0)
    if len(data) > free:
        raise DriveError(f"{src} ({len(data)} bytes) does not fit on {root} ({free} bytes free)")
    return copy_verified(drives, data, dst, say=say, progress=progress)


# ---- Windows ----

def kernel32():
    """kernel32 with the prototypes of the calls made on raw handles here."""
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    k32.ReadFile.argtypes = (wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.LPDWORD,
                             wintypes.LPVOID)
    k32.FlushFileBuffers.argtypes = (wintypes.HANDLE,)
    k32.DeviceIoControl.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                    wintypes.LPVOID, wintypes.DWORD, wintypes.LPDWORD, wintypes.LPVOID)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    return k32


def sha256_on_disk(path, progress=None):
    """SHA-256 of a file as the drive returns it. Read with FILE_FLAG_NO_BUFFERING: a normal read
    of a file that was just written is answered from the Windows cache and would prove nothing."""
    from ctypes import wintypes
    k32 = kernel32()
    handle = k32.CreateFileW(path, GENERIC_READ, SHARE_READ | SHARE_WRITE | SHARE_DELETE, None,
                             OPEN_EXISTING, FILE_FLAG_NO_BUFFERING, None)
    if handle in (None, INVALID_HANDLE):
        raise ctypes.WinError(ctypes.get_last_error())
    total = os.path.getsize(path)
    digest = hashlib.sha256()
    read = 0
    with mmap.mmap(-1, CHUNK) as page:         # unbuffered reads take whole sectors into sector-aligned memory
        buf = (ctypes.c_char * CHUNK).from_buffer(page)
        got = wintypes.DWORD()
        try:
            while True:
                if not k32.ReadFile(handle, buf, CHUNK, ctypes.byref(got), None):
                    raise ctypes.WinError(ctypes.get_last_error())
                if not got.value:
                    break
                digest.update(page[:got.value])
                read += got.value
                if progress:
                    progress(read, total)
        finally:
            k32.CloseHandle(handle)
            del buf                            # the mmap cannot close while this points into it
    return digest.hexdigest()


def release_volume(letter, k32=None):
    """Flush, lock and dismount the scope's volume, so that Windows has nothing cached or pending
    on it when the scope restarts. Done on the volume handle: the drive letter stays assigned and
    nothing is ejected. Best effort: the first step that is refused (not elevated, volume in use)
    ends it. Returns (released, what happened in words). k32: a stand-in for kernel32() in tests."""
    from ctypes import wintypes
    k32 = k32 or kernel32()
    done = wintypes.DWORD()

    def control(code):
        return k32.DeviceIoControl(handle, code, None, 0, None, 0, ctypes.byref(done), None)

    handle = k32.CreateFileW(f"\\\\.\\{letter}:", GENERIC_READ | GENERIC_WRITE, SHARE_READ | SHARE_WRITE, None,
                             OPEN_EXISTING, 0, None)
    if handle in (None, INVALID_HANDLE):
        failed, error = "open", ctypes.get_last_error()
    else:
        # no dismount without the lock: that would cut off whoever else has the volume open
        steps = (("flush", lambda: k32.FlushFileBuffers(handle)),
                 ("lock", lambda: control(FSCTL_LOCK_VOLUME)),
                 ("dismount", lambda: control(FSCTL_DISMOUNT_VOLUME)))
        failed = next((name for name, step in steps if not step()), None)
        error = ctypes.get_last_error()
        k32.CloseHandle(handle)                # gives the lock back too
    if failed:
        return False, (f"{letter}: {failed} of the volume refused (error {error}: {ctypes.FormatError(error).strip()}); "
                       f"{UNRELEASED}")
    return True, f"{letter}: flushed and dismounted"


class WindowsDrives:
    """The drive letters of this PC. Windows only."""
    name = "this PC's drive letters"
    nothing_new = "no new drive letter"
    unusable = ("Windows gave it no usable drive letter; assign one in Disk Management and run the update again")

    @staticmethod
    def supported():
        return PLATFORM == "nt"

    @staticmethod
    def why_not():
        return ("Installing from this app needs Windows or Linux: it finds the scope's drive and reads the copy back "
                "past the system's file cache. On this system use the scope's own update procedure.")

    def prepare(self):
        """A new drive letter can exist before its volume is ready: no "insert a disk" box then."""
        ctypes.windll.kernel32.SetErrorMode(1)             # SEM_FAILCRITICALERRORS

    def letters(self):
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        return {chr(ord("A") + i) for i in range(26) if mask >> i & 1}

    def root(self, letter):
        return letter + ":\\"

    def kind(self, root):
        return ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))

    def space(self, root):
        """(total, free) bytes; OSError while a new letter's volume is not mounted yet."""
        usage = shutil.disk_usage(root)
        return usage.total, usage.free

    def digest(self, path, progress=None):
        return sha256_on_disk(path, progress)

    def release(self, letter):
        return release_volume(letter)


# ---- Linux ----

def run_command(*command):
    """(exit code, what it said). 127: there is no such program."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return 127, f"{command[0]} is not installed"
    except subprocess.TimeoutExpired:
        return 1, f"{command[0]} gave no answer"
    return done.returncode, (done.stdout + done.stderr).strip()


def sha256_past_the_cache(path, progress=None):
    """SHA-256 of a file as the drive returns it. O_DIRECT reads past the page cache, which would answer a read of a file
    just written from memory. A file system that has no O_DIRECT is told to forget the file's pages first."""
    total, digest, read = os.path.getsize(path), hashlib.sha256(), 0
    try:
        handle = os.open(path, os.O_RDONLY | os.O_DIRECT)
    except OSError as e:
        if e.errno != errno.EINVAL:
            raise
        handle = os.open(path, os.O_RDONLY)
        os.fsync(handle)
        os.posix_fadvise(handle, 0, 0, os.POSIX_FADV_DONTNEED)
    try:
        with mmap.mmap(-1, CHUNK) as page:     # O_DIRECT wants memory aligned to whole blocks: a page of our own is
            while True:
                got = os.readv(handle, [page])
                if not got:
                    break
                digest.update(page[:got])
                read += got
                if progress:
                    progress(read, total)
    finally:
        os.close(handle)
    return digest.hexdigest()


class LinuxDrives:
    """The removable disks of this PC, by the names of their block devices. Linux only.
    block, mounts, run, clock: stand-ins for /sys/block, the mount table, run_command and the clock in tests."""
    name = "this PC's removable drives"
    nothing_new = "no new removable drive"
    unusable = "Linux has not mounted it; open it in the file manager once and run the update again"

    def __init__(self, block="/sys/block", mounts="/proc/self/mountinfo", run=run_command, clock=time.monotonic):
        self.block, self.mounts, self.run, self.clock = block, mounts, run, clock
        self.prepare()

    @staticmethod
    def supported():
        return True

    @staticmethod
    def why_not():
        return ""

    def prepare(self):
        """Before an update: what was seen during the last one no longer counts."""
        self._roots = {}                       # letter -> where it is (or was) mounted
        self._tries = {}                       # letter -> when we may ask for a mount next
        self._refused = {}                     # letter -> why the last one failed
        self._released = set()

    @staticmethod
    def label(letter):
        return f"/dev/{letter}"

    def _read(self, *path):
        try:
            with open(os.path.join(self.block, *path), encoding="ascii", errors="replace") as f:
                return f.read().strip()
        except OSError:
            return ""

    def _path(self, letter):
        """The device's directory: a whole disk's, or a partition's inside its disk's."""
        if os.path.isdir(os.path.join(self.block, letter)):
            return (letter,)
        return (re.sub(r"p?\d+$", "", letter), letter)

    def letters(self):
        found = set()
        try:
            disks = os.listdir(self.block)
        except OSError:
            return found
        for disk in disks:
            if disk.startswith(("loop", "ram", "zram", "dm-", "md", "sr", "fd")) or self._read(disk, "removable") != "1":
                continue
            parts = [p for p in os.listdir(os.path.join(self.block, disk)) if self._read(disk, p, "partition")]
            found.update(parts or [disk])
        return found

    def _mounted(self, letter):
        """Where the device is mounted ("/media/me/NAME/"), or None. By its number: the mount table may name it otherwise."""
        number = self._read(*self._path(letter), "dev")
        try:
            with open(self.mounts, encoding="utf-8", errors="surrogateescape") as f:
                lines = [line.split(" ") for line in f]
        except OSError:
            return None
        for fields in lines:
            if number and len(fields) > 4 and fields[2] == number:
                at = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4])
                return at.rstrip("/") + "/"
        return None

    def root(self, letter):
        """The drive's root directory. OSError while it is not mounted (and could not be)."""
        if letter in self._released:
            return self._roots[letter]
        at, now = self._mounted(letter), self.clock()
        if at is None:
            if now >= self._tries.setdefault(letter, now + MOUNT_GRACE):
                self._tries[letter] = now + MOUNT_AGAIN
                code, text = self.run("udisksctl", "mount", "-b", self.label(letter), "--no-user-interaction")
                self._refused[letter] = "" if code == 0 else text
                at = self._mounted(letter)
            if at is None:
                why = self._refused.get(letter)
                raise OSError(errno.ENODEV, "not mounted" + (f" ({why})" if why else ""))
        self._roots[letter] = at
        return at

    def kind(self, root):
        return DRIVE_REMOVABLE                  # letters() names no other

    def space(self, root):
        usage = shutil.disk_usage(root)
        return usage.total, usage.free

    def digest(self, path, progress=None):
        return sha256_past_the_cache(path, progress)

    def release(self, letter):
        """Unmount, which writes out whatever is left. Best effort. Returns (released, what happened in words)."""
        self._released.add(letter)
        self._roots.setdefault(letter, self.label(letter))
        code, text = self.run("udisksctl", "unmount", "-b", self.label(letter), "--no-user-interaction")
        if code and self._mounted(letter) is not None:
            return False, f"{self.label(letter)}: unmounting was refused ({text}); {UNRELEASED}"
        return True, f"{self.label(letter)}: written out and unmounted"


def for_this_pc():
    """The drive side of the system the app runs on (one that says `supported()` False where there is none)."""
    return LinuxDrives() if sys.platform.startswith("linux") else WindowsDrives()
