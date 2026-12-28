"""E-520, D-250: a crash of the whole system leaves a report, and the PC restarts by itself only while that is safe.

tgos-crash-report runs here on a made-up root directory: `collect` with crash dumps as the kernel wrote them (tests/fixtures/crash: kernel 7.3.6 in QEMU,
VIRTUAL, one file per dump, its records behind "== name =="), and `stop`. The kernel's switch for its store is a stand-in. The program for the restart is
tested in test_panic_restart.py, the notice in test_crash_notice.py. The journal is a stand-in too: `PC.journal`."""
from __future__ import annotations

import contextlib
import errno
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

from tgos import problems

REPO = Path(__file__).resolve().parents[1]
PROGRAM = REPO / "image/files/usr/libexec/tgos/tgos-crash-report"
UNIT = REPO / "image/files/usr/lib/systemd/system/tgos-crash-report.service"
AT_SHUTDOWN = REPO / "image/files/usr/lib/systemd/system/tgos-crash-shutdown.service"
WATCH = REPO / "image/files/usr/lib/systemd/system/tgos-disk-watch.service"
DUMPS = Path(__file__).parent / "fixtures/crash"
GUID = "cfc8fc79-be2e-4ddc-97f0-9f98bfe298a0"
OLD, NEW = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
CRASHED = 1797975474                                                            # the time in the names of the dump in forged.txt
NOW = CRASHED + 60.0
KERNEL, OF_THE_DUMPS = "7.3.9-ogc1.1.fc45.x86_64", "7.3.6-ogc4.1.fc45.x86_64"      # what these PCs run, and what wrote the real dumps in DUMPS


def dump(name: str) -> dict[str, bytes]:
    parts = re.split(rb"^== (dmesg-efi_pstore-\d+) ==\n", (DUMPS / name).read_bytes(), flags=re.M)
    return {n.decode(): data for n, data in zip(parts[1::2], parts[2::2])}


def panic(*lines: str, kind: str = "Panic", count: int = 1, at: int = CRASHED, start: float = 7200.0) -> dict[str, bytes]:
    """One dump of one record with these lines, each "<level> text", a millisecond apart. A line that begins with "=" has the time of the one before."""
    out, t = [f"{kind}#{count} Part1"], start
    for line in lines:
        same, line = line.startswith("="), line.lstrip("=")
        t += 0 if same else 0.001
        level, _, text = line.partition(" ")
        out.append(f"<{level}>[{t:12.6f}] {text}")
    return {f"dmesg-efi_pstore-{(at * 100 + 1) * 1000 + count}": ("\n".join(out) + "\n").encode()}


NULL = ("1 BUG: kernel NULL pointer dereference, address: 0000000000000008", "1 #PF: supervisor read access in kernel mode", "4 Oops: Oops: 0000 [#1] SMP NOPTI",
        "4 CPU: 3 UID: 1000 PID: 4321 Comm: Game Thread Tainted: G        W  OE       7.3.9-ogc1.1.fc45.x86_64 #1 PREEMPT(lazy) ",
        "4 Hardware name: Board B650, BIOS 1.23 01/02/2026", "4 RIP: 0010:amdgpu_vm_update+0x1c/0x40 [amdgpu]", "4 Code: 0f 0b 48", "4 RSP: 0018:ff40 EFLAGS: 00010246",
        "4 Call Trace:", "4  <TASK>", "4  amdgpu_job_run+0x11/0x20 [amdgpu]", "4  ? stale_entry+0x1/0x2 [btrfs]", "4  drm_sched_run_job_work+0x22/0x30 [gpu_sched]",
        "4  process_one_work+0x1/0x2", "4  </TASK>", "4 Modules linked in: uinput snd_usb_audio amdgpu gpu_sched btrfs", "4 ---[ end trace 0000000000000000 ]---")
FATAL = ("0 Kernel panic - not syncing: Fatal exception", "0 Kernel Offset: 0x5c00000 from 0xffffffff81000000 (relocation range: 0xffffffff80000000-0xffffffffbfffffff)")


class PC:
    """A root directory, the firmware's crash variables, and the kernel's switch for its store."""

    def __init__(self, tmp: Path, monkeypatch):
        self.root, self.firmware, self.shown, self.said = tmp, {}, set(), []
        spec = importlib.util.spec_from_loader("crash_report", importlib.machinery.SourceFileLoader("crash_report", str(PROGRAM)))
        monkeypatch.setattr(sys, "dont_write_bytecode", True)
        self.prog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.prog)
        self.prog.ROOT = tmp
        self.real_switch = self.prog.switch
        monkeypatch.setattr(self.prog, "switch", self.switch)
        # The group wheel is there on every machine that runs this, and the test may not be allowed to give files to it.
        self.groups, self.given = {"wheel": 10}, {}
        monkeypatch.setattr(self.prog.grp, "getgrnam", lambda name: type("Group", (), {"gr_gid": self.groups[name]}))
        monkeypatch.setattr(self.prog.os, "fchown", lambda fd, uid, gid: self.given.update({Path(os.readlink(f"/proc/self/fd/{fd}")).name.removesuffix(".new"): (uid, gid)}))
        # What the journal holds: the kernel's lines of this start, and when the last line of an earlier one was written, by the start's id.
        self.kernel_said, self.last_line, self.asked = [], {}, []
        self.prog.subprocess = types.SimpleNamespace(**{n: getattr(subprocess, n) for n in ("DEVNULL", "PIPE", "SubprocessError", "TimeoutExpired")},
                                                     run=lambda argv, **k: (self.mount if argv[0] == "mount" else self.journalctl)(argv, **k))
        self.real_in_time = self.prog.in_time
        monkeypatch.setattr(self.prog, "in_time", lambda work: work())                # else it runs in a program of its own, which nobody here could look into
        self.boot_is_read_only(monkeypatch)
        monkeypatch.setattr(self.prog.os, "uname", lambda real=os.uname(): os.uname_result((*real[:2], KERNEL, *real[3:])))
        self.clock = NOW
        monkeypatch.setattr(self.prog.time, "time", lambda: self.clock)             # the one module: tgos.problems sees this clock too
        self.mp = monkeypatch
        for d in ("var/lib/tgos/crash", "var/lib/tgos/problems", "run/tgos-crash", "sys/fs/pstore", "sys/firmware/efi/efivars", "sys/module/pstore/parameters",
                  "proc/sys/kernel/random", "proc/1", "etc", "boot"):
            (tmp / d).mkdir(parents=True)
        (tmp / "sys/module/pstore/parameters/backend").write_text("(null)\n")
        (tmp / "proc/cmdline").write_text("quiet tgos.mode=protected\n")
        (tmp / "proc/sys/kernel/hostname").write_text("annas-pc\n")
        (tmp / "etc/hostname").write_text("old-name\n")
        (tmp / "etc/os-release").write_text('NAME="TGOS"\nTGOS_VERSION="0.1.11"\n')
        (tmp / "etc/passwd").write_text("root:x:0:0:Super User:/root:/bin/bash\nanna:x:1000:1000:Anna Example:/home/anna:/bin/bash\nbo:x:1001:1001::/home/bo:/bin/bash\n")
        self.modules("kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko: kernel/drivers/gpu/drm/scheduler/gpu-sched.ko", "kernel/drivers/gpu/drm/scheduler/gpu-sched.ko:", "kernel/fs/btrfs/btrfs.ko:")
        self.boot(NEW)

    def modules(self, *rows: str):
        folder = self.root / "usr/lib/modules" / KERNEL
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "modules.dep").write_text("\n".join(rows) + "\n")

    def boot_is_read_only(self, monkeypatch):
        """As an installed TGOS has it, until the program makes it writable among the mounts of its unit, which each run has anew. `mounted`: did the last run? `mount_says`: why it can't."""
        self.mounted, self.mount_says, self.synced, inside, main = False, "", [], [], self.prog.main

        def one_run(argv):
            self.mounted = False
            inside.append(1)
            try:
                return main(argv)
            finally:
                inside.pop()
        self.prog.main = one_run
        real = {n: getattr(os, n) for n in ("open", "mkdir", "unlink", "fsync")}

        def refused(path, dir_fd=None):
            if inside and not self.mounted and (str(path) if dir_fd is None else os.readlink(f"/proc/self/fd/{dir_fd}")).startswith(str(self.root / "boot")):
                raise OSError(errno.EROFS, os.strerror(errno.EROFS), str(path))

        def opened(path, flags, *mode, dir_fd=None):
            if flags & os.O_CREAT:
                refused(path, dir_fd)
            return real["open"](path, flags, *mode, dir_fd=dir_fd)
        monkeypatch.setattr(os, "open", opened)
        monkeypatch.setattr(os, "mkdir", lambda path, *a, **k: (refused(path), real["mkdir"](path, *a, **k))[1])
        monkeypatch.setattr(os, "unlink", lambda path, *a, **k: (refused(path, k.get("dir_fd")), real["unlink"](path, *a, **k))[1])
        monkeypatch.setattr(os, "fsync", lambda fd: (self.synced.append(Path(os.readlink(f"/proc/self/fd/{fd}")).name), real["fsync"](fd))[1])

    def mount(self, argv, timeout, check, **_):
        assert argv == ["mount", "-o", "remount,rw", str(self.root / "boot")] and check and 0 < timeout <= 5
        if self.mount_says:
            raise subprocess.CalledProcessError(32, argv, stderr=self.mount_says + "\n       dmesg(1) may have more information.\n")
        self.mounted = True

    def journalctl(self, argv, timeout, stdin, stdout, stderr):
        assert argv[:5] == ["journalctl", "--quiet", "--no-pager", "--output=json", "--output-fields=MESSAGE"] and 0 < timeout <= 5
        self.asked.append((argv[5], self.allow))
        if argv[5:] == ["--boot=0", "_TRANSPORT=kernel", "SYSLOG_IDENTIFIER=kernel"]:
            rows = [{"MESSAGE": text, "__REALTIME_TIMESTAMP": str(int(self.clock * 1e6))} for text in self.kernel_said]
        else:
            boot, lines = argv[5:]
            assert re.fullmatch("--boot=[0-9a-f]{32}", boot) and lines == "--lines=1"
            rows = [{"MESSAGE": "x", "__REALTIME_TIMESTAMP": str(int(at * 1e6))} for start, at in self.last_line.items() if start.replace("-", "") == boot[7:]]
        return types.SimpleNamespace(returncode=0 if rows else 1, stdout="".join(json.dumps(r) + "\n" for r in rows).encode())

    def boot(self, boot_id: str):
        (self.root / "proc/sys/kernel/random/boot_id").write_text(boot_id + "\n")

    def mounts(self, var: str = "rw,ssd,subvol=/var", home: str = ""):
        """The list of mounted file systems, as PID 1 sees it. `home`: the options of the home folders' own one, if they have one."""
        rows = ["29 1 0:27 / / ro,relatime shared:1 - overlay composefs ro,lowerdir=x", "31 29 8:2 / /boot rw,relatime shared:9 - ext4 /dev/sda2 rw,errors=remount-ro",
                f"30 29 0:28 /var /var rw,noatime shared:2 - btrfs /dev/sda3 {var}", *([f"33 30 8:17 / /var/home rw,relatime shared:3 - ext4 /dev/sdb1 {home}"] if home else [])]
        (self.root / "proc/1/mountinfo").write_text("\n".join(rows) + "\n")

    @contextlib.contextmanager
    def read_only(self, options: str = "ro,ssd,subvol=/var", answer: int = errno.EROFS, deletion: int = errno.EROFS):
        """/var has stopped writing, to protect itself: nothing there can be made or deleted. `answer`, `deletion`: what it says to a new file, and to that."""
        var, real_open, real_unlink = str(self.root / "var"), os.open, os.unlink

        def refused(number: int, path):
            raise OSError(number, os.strerror(number), str(path))
        self.mounts(options)
        with self.mp.context() as m:
            m.setattr(os, "open", lambda p, flags, *a, **k: refused(answer, p) if str(p).startswith(var) and flags & os.O_CREAT else real_open(p, flags, *a, **k))
            m.setattr(os, "unlink", lambda p, *a, **k: refused(deletion, p) if str(p).startswith(var) else real_unlink(p, *a, **k))
            yield
        self.mounts()

    def on_boot(self) -> list[str]:
        return sorted(f.name for f in (self.root / "boot/tgos").iterdir()) if (self.root / "boot/tgos").exists() else []

    def before(self, state: str | None = "open", ends: int = 0, armed: bool = True, version: str = "0.1.10", stopped: float = CRASHED + 1, kernel: str = KERNEL):
        """What the start before this one left. `stopped`: when its shutdown began, if it did ("stopping")."""
        if state:
            self.session.write_text(json.dumps({"boot_id": OLD, "version": version, "kernel": kernel, "started": "2026-12-22T20:00:00Z",
                                                "open_ends": ends}))
        if state == "stopping":
            note = self.session.with_name(f"stopping-{OLD}")
            note.touch()
            os.utime(note, (stopped, stopped))
        if armed:
            (self.root / "var/lib/tgos/crash/armed").write_text(OLD + "\n")

    @property
    def session(self) -> Path:
        return self.root / "var/lib/tgos/crash/session.json"

    def noted(self) -> list[str]:
        """What stands in the folder of the notes, but for `armed`."""
        return sorted(f.name for f in self.session.parent.iterdir() if f.name != "armed")

    def crashed(self, records: dict[str, bytes]):
        self.firmware.update(records)
        for i, _ in enumerate(records):
            (self.root / f"sys/firmware/efi/efivars/dump-type0-{i + 1}-1-{CRASHED}-C-{GUID}").write_bytes(b"\7\0\0\0log")

    def switch(self, on: bool):
        store, name = self.root / "sys/fs/pstore", self.root / "sys/module/pstore/parameters/backend"
        if on and name.read_text() == "(null)\n":
            name.write_text("efi_pstore\n")
            for n, data in self.firmware.items():                                # only now: what the kernel writes later is not shown
                (store / n).write_bytes(data)
            self.shown = set(self.firmware)
        elif not on and name.read_text() == "efi_pstore\n":
            self.look()
            for f in store.iterdir():
                f.unlink()
            name.write_text("(null)\n")
        self.said.append(on)

    def look(self):
        """What was deleted in the store is gone from the firmware."""
        self.firmware = {n: d for n, d in self.firmware.items() if n not in self.shown or (self.root / "sys/fs/pstore" / n).exists()}

    @property
    def store_on(self) -> bool:
        return (self.root / "sys/module/pstore/parameters/backend").read_text() == "efi_pstore\n"

    def collect(self) -> int:
        return self.prog.main(["collect"])

    @property
    def allow(self) -> str:
        return (self.root / "run/tgos-crash/allow").read_text().strip()

    def files(self) -> list[str]:
        return sorted(f.name for f in (self.root / "var/lib/tgos/problems").iterdir())

    def report(self, kind: str = "system-crash") -> dict:
        found = [f for f in self.files() if f.startswith(kind) and f.endswith(".json")]
        assert len(found) == 1, self.files()
        data = json.loads((self.root / "var/lib/tgos/problems" / found[0]).read_text())
        problems.parse(data, found[0][:-5])                                      # the dashboard reads it
        return data

    def text(self) -> str:
        return next((self.root / "var/lib/tgos/problems").glob("system-crash-*.txt")).read_text()


@pytest.fixture
def pc(tmp_path, monkeypatch):
    return PC(tmp_path, monkeypatch)


def said(report: dict) -> str:
    return "\n".join([report["title"], report["summary"], *(line for s in report["sections"] for line in (s["heading"], *s["lines"]))])


# --- the count of starts that ended without a shutdown -------------------------------------------------------------------------------------
@pytest.mark.parametrize("state, ends, now, words", [
    (None, 0, 0, "yes"), ("stopping", 0, 0, "yes"), ("stopping", 9, 0, "yes"), ("open", 0, 1, "yes"), ("open", 1, 2, "yes"),
    ("open", 2, 3, "no: 3 starts in a row ended without a shutdown"), ("open", 7, 8, "no: 8 starts in a row ended without a shutdown")])
def test_three_starts_in_a_row_without_a_shutdown_end_the_restarts(pc, state, ends, now, words):
    pc.before(state, ends)
    assert pc.collect() == 0
    s = json.loads(pc.session.read_text())
    assert (s["open_ends"], s["boot_id"], s["version"]) == (now, NEW, "0.1.11") and s["kernel"] == os.uname().release and pc.noted() == ["session.json"]
    assert pc.allow == words and not pc.store_on
    assert pc.session.stat().st_mode & 0o777 == 0o600 and (pc.root / "run/tgos-crash/allow").stat().st_mode & 0o777 == 0o644


def test_a_shutdown_ends_the_count(pc, capsys):
    pc.before("open", 2)
    pc.collect()
    assert pc.prog.main(["stop"]) == 0 and capsys.readouterr().out.endswith("noted that a shutdown began\n")
    assert json.loads(pc.session.read_text())["open_ends"] == 3 and pc.noted() == ["session.json", f"stopping-{NEW}"]
    note = pc.session.with_name(f"stopping-{NEW}").stat()
    assert (note.st_size, note.st_mode & 0o777, note.st_mtime) == (0, 0o600, pc.clock)
    assert (now := pc.prog.read_session())["state"] == "stopping" and now["stopped"] == "2026-12-22T21:38:54Z"
    pc.boot("33333333-3333-4333-8333-333333333333")
    pc.collect()
    assert pc.allow == "yes" and json.loads(pc.session.read_text())["open_ends"] == 0 and pc.noted() == ["session.json"]


def test_a_note_about_another_starts_shutdown_ends_no_count(pc):
    """It was not deleted, or belongs to a start that could not write its session.json."""
    pc.before("open", 1)
    pc.session.with_name(f"stopping-{NEW}").touch()
    pc.collect()
    assert json.loads(pc.session.read_text())["open_ends"] == 2 and pc.noted() == ["session.json"]


@pytest.mark.parametrize("at", [-5e9, 9e11])
def test_an_impossible_time_of_the_shutdown_harms_nothing(pc, at):
    pc.before("stopping", 2)
    pc.mp.setattr(pc.prog.os, "lstat", lambda path: type("Stat", (), {"st_mtime": at}))
    pc.collect()
    assert pc.allow == "yes" and json.loads(pc.session.read_text())["open_ends"] == 0


@pytest.mark.parametrize("content", [b"", b"{", b"[]", b'{"open_ends": 0}', b'{"boot_id": "%s", "open_ends": -1}' % OLD.encode(), b'{"boot_id": "%s"}' % OLD.encode(),
                                     b'{"boot_id": "%s", "open_ends": true}' % OLD.encode(), b'{"boot_id": "x", "open_ends": 0}', b"[" * 5000, b"\xff\xfe"])
def test_a_damaged_note_ends_the_restarts_for_this_start(pc, content):
    pc.session.write_bytes(content)
    assert pc.collect() == 0
    assert pc.allow == "no: the note about the last start was damaged"
    assert json.loads(pc.session.read_text())["open_ends"] == 0


def test_without_room_for_the_note_nothing_restarts_and_the_dump_stays(pc):
    pc.before("open")
    old = pc.session.read_bytes()
    pc.crashed(dump("forged.txt"))
    pc.mp.setattr(pc.prog.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
    assert pc.collect() == 1
    assert pc.allow == "no: disk" and pc.said == [] and len(pc.firmware) == 6 and pc.session.read_bytes() == old and pc.files() == []
    assert all(f.stat().st_mode & 0o777 == 0o600 for f in (pc.root / "sys/firmware/efi/efivars").iterdir())


def test_a_second_run_in_the_same_start_counts_nothing(pc):
    pc.before("open", 1)
    pc.collect()
    pc.collect()
    assert json.loads(pc.session.read_text())["open_ends"] == 2
    assert [f for f in pc.files() if f.endswith(".json")] == ["unclean-end-20261222T200000Z.json"]


def test_a_restart_of_the_system_without_the_kernel_ends_the_automatic_restart(pc, capsys):
    """`systemctl soft-reboot` (seen in QEMU, VIRTUAL): tgos-panic-restart-end does not run again, and efivarfs still lists the dump that the first run deleted."""
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    armed = pc.root / "var/lib/tgos/crash/armed"
    assert pc.allow == "yes"
    armed.write_text(NEW + "\n")
    pc.prog.main(["stop"])
    pc.collect()
    assert pc.allow == "no: the system was started again without the kernel" and not armed.exists() and not pc.store_on
    assert "does not show" not in capsys.readouterr().out and len(pc.files()) == 3
    pc.boot("33333333-3333-4333-8333-333333333333")
    for f in (pc.root / "sys/firmware/efi/efivars").iterdir():
        f.unlink()
    pc.collect()                                                                 # and that start ended suddenly
    assert "No crash log could be saved that time." in said(pc.report("unclean-end")) and pc.allow == "yes"


@pytest.mark.parametrize("full, noted", [(False, True), (True, True), (False, False)], ids=["", "on a full disk", "whose shutdown was not noted"])
def test_an_error_before_a_restart_without_the_kernel_keeps_its_version(pc, full, noted):
    """Seen in QEMU (VIRTUAL): efivarfs does not list a dump that the kernel wrote after the start, so the second run under one kernel looks into the store itself."""
    pc.collect()
    (pc.root / "var/lib/tgos/crash/armed").write_text(NEW + "\n")
    pc.switch(True)                                                              # as tgos-panic-restart-end does
    pc.firmware.update(panic(*NULL, kind="Oops"))
    if noted:
        pc.prog.main(["stop"])
    (pc.root / "etc/os-release").write_text('NAME="TGOS"\nTGOS_VERSION="0.1.12"\n')
    with pc.mp.context() as m:
        if full:
            m.setattr(pc.prog, "save", lambda *a: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
        pc.collect()
    assert not pc.store_on and pc.allow == ("no: disk" if full else "no: the system was started again without the kernel")
    assert bool(pc.firmware) is full and bool(pc.files()) is not full
    if full:
        pc.crashed(pc.firmware)
    pc.boot("33333333-3333-4333-8333-333333333333")
    pc.collect()                                                                 # the session after the restart ended suddenly
    r = pc.report()
    assert r["title"] == "The system reported an internal error" and r["crash"]["version"] == "0.1.11" and not r["crash"]["notice"]
    assert "No crash log could be saved that time." in said(pc.report("unclean-end")) and not pc.firmware


def test_a_slow_disk_does_not_hold_up_the_note_about_the_shutdown(pc, capsys):
    """Seen in QEMU (VIRTUAL): behind 200 MB that were still to be written btrfs waited with the renaming of a file until the unit's time limit. So nothing is renamed."""
    import threading
    pc.collect()
    synced, slow = [], threading.Event()
    pc.mp.setattr(pc.prog, "PATIENCE", 0.05)
    pc.mp.setattr(pc.prog.os, "fsync", lambda fd: (slow.wait(2), synced.append(fd)))
    pc.mp.setattr(pc.prog.os, "rename", None)
    assert pc.prog.main(["stop"]) == 0
    assert pc.noted() == ["session.json", f"stopping-{NEW}"] and synced == [] and pc.prog.read_session()["state"] == "stopping"
    assert "noted that a shutdown began; the disk is busy" in capsys.readouterr().out
    slow.set()


def test_at_the_start_the_note_waits_for_the_disk_however_long_it_takes(pc):
    import time
    slept = []
    pc.mp.setattr(pc.prog, "PATIENCE", 0.0)
    pc.mp.setattr(pc.prog.os, "fsync", lambda fd: (time.sleep(0.05), slept.append(os.readlink(f"/proc/self/fd/{fd}"))))
    pc.collect()
    assert [Path(p).name for p in slept] == ["session.json.new", "crash"]


def test_a_shutdown_on_a_full_disk_does_not_look_like_a_sudden_end(pc):
    def fsync(fd):                                                               # btrfs can find out this late that there is no room
        raise OSError(errno.ENOSPC, "No space left on device")
    pc.collect()
    pc.mp.setattr(pc.prog.os, "fsync", fsync)
    assert pc.prog.main(["stop"]) == 0 and pc.noted() == []


def test_a_note_about_an_earlier_start_is_not_closed_by_this_one(pc):
    pc.before("open")
    assert pc.prog.main(["stop"]) == 0 and pc.prog.read_session()["state"] == "open"


def test_a_full_disk_at_the_start_and_at_the_shutdown_leaves_the_earlier_crash_its_note(pc):
    """Seen on a btrfs with no room even for an empty file: the note about the start that crashed went away with the shutdown of the next one, which it does not name."""
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    with pc.mp.context() as m:
        m.setattr(pc.prog.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
        assert pc.collect() == 1 and pc.prog.main(["stop"]) == 0
    pc.boot("33333333-3333-4333-8333-333333333333")
    pc.collect()
    assert pc.report()["crash"]["version"] == "0.1.10" and pc.report()["crash"]["notice"] and json.loads(pc.session.read_text())["open_ends"] == 1


def test_a_damaged_note_does_not_break_the_shutdown_on_a_full_disk(pc):
    pc.session.write_text("{")
    pc.mp.setattr(pc.prog.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
    assert pc.prog.main(["stop"]) == 0 and pc.noted() == ["session.json"]


def test_after_a_restart_without_the_kernel_the_note_about_the_shutdown_goes_first(pc):
    """The new note is about the same start: if the power goes before the deletion is on the disk, the older note would call the sudden end a shutdown."""
    pc.collect()
    pc.prog.main(["stop"])
    before_the_new_note = []
    real = os.rename
    pc.mp.setattr(pc.prog.os, "rename", lambda a, b: (before_the_new_note.append(pc.noted()), real(a, b)))
    pc.collect()
    assert before_the_new_note == [["session.json", "session.json.new"]]


def test_without_the_id_of_the_start_nothing_is_noted(pc, capsys):
    pc.before("open")
    pc.boot("")
    assert pc.prog.main(["stop"]) == 1 and pc.noted() == ["session.json"] and "this start has no id" in capsys.readouterr().out


# --- somebody else's store -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cmdline, backend", [("quiet pstore.backend=ramoops", "ramoops"), ("quiet", "ramoops"), ("quiet", "erst"),
                                              ("efi_pstore.pstore_disable=0", "efi_pstore"), ("a pstore.kmsg_bytes=1", "(null)")])
def test_another_setup_of_the_store_is_left_alone(pc, cmdline, backend):
    (pc.root / "proc/cmdline").write_text(cmdline)
    (pc.root / "sys/module/pstore/parameters/backend").write_text(backend + "\n")
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.crashed(dump("forged.txt"))
    assert pc.collect() == 0
    assert pc.allow == "no: other store" and pc.said == [] and pc.files() == [] and len(pc.firmware) == 6
    assert json.loads(pc.session.read_text())["open_ends"] == 1                   # still counted


def test_without_a_dump_the_store_is_not_touched(pc):
    pc.before("stopping")
    (pc.root / f"sys/firmware/efi/efivars/Boot0000-{GUID}").write_bytes(b"x")
    pc.collect()
    assert pc.said == [] and pc.files() == [] and pc.allow == "yes"


def test_a_store_still_on_after_a_restart_without_the_kernel_goes_off(pc):
    pc.before("stopping")
    (pc.root / "sys/module/pstore/parameters/backend").write_text("efi_pstore\n")
    pc.collect()
    assert not pc.store_on and pc.allow == "yes"


# --- a crash becomes a report --------------------------------------------------------------------------------------------------------------
def test_a_panic_in_a_game_becomes_a_report_and_leaves_the_firmware(pc):
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    assert pc.collect() == 0
    r = pc.report()
    assert r["id"] == "system-crash-20261222T213754Z" and r["time"] == "2026-12-22T21:37:54Z" and r["boot_id"] == ""
    assert r["title"] == "This PC crashed and had to restart"
    assert r["crash"] == {"notice": True, "panic": True, "reason": "null_pointer", "version": "0.1.10", "last_restart": False}
    known = r["sections"][0]["lines"]
    assert known == ["Part of the system used memory it wasn't allowed to.", "The error showed up in the graphics driver (amdgpu). The cause can still be somewhere else.",
                     "The PC had been running for about 2 hours.", "TGOS 0.1.10 was running."]
    assert pc.files() == [f"{r['id']}{end}" for end in (".json", ".raw", ".txt")]
    modes = {f.suffix: f.stat().st_mode & 0o777 for f in (pc.root / "var/lib/tgos/problems").iterdir()}
    assert modes == {".json": 0o644, ".raw": 0o600, ".txt": 0o640} and pc.given == {f"{r['id']}.txt": (-1, 10)}
    assert pc.firmware == {} and not pc.store_on and pc.allow == "yes"


def test_without_the_group_of_administrators_the_text_is_roots(pc):
    pc.groups.clear()
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    assert next((pc.root / "var/lib/tgos/problems").glob("*.txt")).stat().st_mode & 0o777 == 0o600 and pc.given == {}


def test_the_real_switch_writes_the_kernels_two_letters(pc, capsys):
    f = pc.root / "sys/module/efi_pstore/parameters/pstore_disable"
    pc.real_switch(True)                                                          # a kernel without it
    assert "could not be switched on" in capsys.readouterr().out
    f.parent.mkdir(parents=True)
    f.write_text("Y\n")
    pc.real_switch(True)
    assert f.read_text() == "N"
    pc.real_switch(False)
    assert f.read_text() == "Y"


def test_records_that_cross_a_second_are_one_crash_in_the_right_order(pc):
    """A real dump of 22 records, part 1 to 19 with one second in their names, 20 to 22 with the next (the later name holds the older text)."""
    records = dump("split-panic.txt")
    assert len({n[17:27] for n in records}) == 2
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.crashed(records)
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "init_died" and r["crash"]["panic"] and pc.firmware == {}
    raw = next((pc.root / "var/lib/tgos/problems").glob("*.raw")).read_text()
    parts = [int(x) for x in re.findall(r"^Panic#1 Part(\d+)$", raw, re.M)]
    assert parts == sorted(parts, reverse=True) and len(parts) == len(records)
    stamps = [float(x) for x in re.findall(r"^<\d+>\[ *(\d+\.\d+)\]", raw, re.M)]
    assert stamps == sorted(stamps)


def test_eight_errors_and_a_cut_last_one_are_one_report(pc):
    """The store was full after the seventh error: the eighth has two parts of six, and the panic that ended the session has none (E-520)."""
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.crashed(dump("oopses.txt"))
    pc.collect()
    r = pc.report()
    assert r["title"] == "This PC stopped without being shut down" and r["crash"]["reason"] == "other" and not r["crash"]["panic"] and r["crash"]["notice"]
    assert "The system had reported 7 internal errors before that." in said(r)
    assert pc.text().count("BUG: unable to handle page fault") >= 7 and pc.firmware == {}


def test_the_last_of_whole_errors_says_the_reason(pc):
    pc.before("stopping", stopped=CRASHED + 3600, kernel=OF_THE_DUMPS)
    pc.crashed({n: d for n, d in dump("oopses.txt").items() if int(n[-3:]) <= 3})
    pc.collect()
    r = pc.report()
    assert r["crash"] == {"notice": False, "panic": False, "reason": "bad_address", "version": "0.1.10", "last_restart": False}
    assert r["title"] == "The system reported an internal error" and "The PC kept running until it was shut down." in r["summary"] and "You don't need to do anything." in said(r)


@pytest.mark.parametrize("line, reason", [
    ("Attempted to kill init! exitcode=0x00000009", "init_died"), ("sysrq triggered crash", "asked_for"), ("Fatal machine check", "machine_check"),
    ("Fatal local machine check", "machine_check"), ("Timeout: Not all CPUs entered broadcast exception handler", "machine_check"),
    ("[Hardware Error]: Fatal hardware error!", "machine_check"), ("softlockup: hung tasks", "soft_lockup"), ("Hard LOCKUP", "hard_lockup"),
    ("System is deadlocked on memory", "out_of_memory"), ("Fatal exception in interrupt", "fatal_exception"), ("Aiee, killing interrupt handler!", "fatal_exception"),
    ("Attempted to kill the idle task!", "fatal_exception"), ("VFS: Unable to mount root fs", "other")])
def test_the_reason_of_a_panic_is_one_of_a_few_words(pc, line, reason):
    pc.before("open")
    pc.crashed(panic("6 amdgpu 0000:03:00.0: ready", "0 mce: [Hardware Error]: CPU 3: Machine Check: 0 Bank 5: bea0000000000108", f"0 Kernel panic - not syncing: {line}", FATAL[1]))
    pc.collect()
    assert pc.report()["crash"]["reason"] == reason
    assert set(pc.prog.REASONS) >= {reason}


def test_a_general_protection_fault_after_a_stuck_core_is_its_own_error(pc):
    pc.before("open")
    pc.crashed(panic("0 watchdog: BUG: soft lockup - CPU#3 stuck for 22s! [Game Thread:4321]", "4 RIP: 0010:first+0x1/0x2 [amdgpu]", "4 Modules linked in: amdgpu nvidia(POE)",
                     "4 Oops: general protection fault, probably for non-canonical address 0xdead000000000122: 0000 [#1] SMP NOPTI", "4 RIP: 0010:second+0x1/0x2 [nvidia]",
                     "4 ---[ end trace 0000000000000000 ]---", *FATAL))
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "bad_address" and "the graphics driver (nvidia)." in said(r)


@pytest.mark.parametrize("words", ["Fatal exception", "Fatal exception in interrupt", "Attempted to kill the idle task!", "Aiee, killing interrupt handler!"])
@pytest.mark.parametrize("cut", [False, True], ids=["both whole", "the panic's dump begins after the error"])
def test_an_error_and_the_panic_that_repeats_it_are_one(pc, cut, words):
    """The kernel writes two dumps: Oops#1 with the error, and Panic#2 with "Fatal exception" at its end, or with the words for a core that did nothing
    or handled an interrupt (kernel/exit.c, make_task_dead)."""
    pc.before("open")
    pc.crashed({**panic(*NULL, kind="Oops", at=CRASHED - 1), **panic(*([] if cut else NULL), f"0 Kernel panic - not syncing: {words}", FATAL[1], count=2)})
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "null_pointer" and r["crash"]["panic"] and "(amdgpu)." in said(r) and "before that" not in said(r)


def test_errors_before_the_one_that_ended_the_session_are_counted(pc):
    pc.before("open")
    pc.crashed({**panic(*NULL, kind="Oops", at=CRASHED - 9), **panic(*NULL, kind="Oops", count=2, at=CRASHED - 1, start=7300.0), **panic(*NULL, *FATAL, count=3, start=7300.0)})
    pc.collect()
    assert "The system had reported 1 internal error before that." in said(pc.report())


def test_an_error_before_another_kind_of_panic_is_an_error_before_it(pc):
    pc.before("open")
    pc.crashed({**panic(*NULL, kind="Oops", at=CRASHED - 1), **panic("0 Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000009", FATAL[1], count=2)})
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "init_died" and "The system had reported 1 internal error before that." in said(r)


BAD_PAGE = ("1 BUG: Bad page state in process kworker/3:1  pfn:12345", "4 Modules linked in: btrfs amdgpu", "4 Call Trace:", "4  <TASK>", "4  btrfs_first+0x1/0x2 [btrfs]", "4  </TASK>")
FAULT = ("4 Oops: general protection fault, probably for non-canonical address 0xdead000000000122: 0000 [#1] SMP NOPTI", "4 RIP: 0010:second+0x1/0x2 [amdgpu]", "4 Call Trace:",
         "4  <TASK>", "4  third+0x1/0x2 [amdgpu]", "4  </TASK>", "4 ---[ end trace 0000000000000000 ]---")


@pytest.mark.parametrize("first", [BAD_PAGE, BAD_PAGE[:-1], ("0 watchdog: BUG: soft lockup - CPU#3 stuck for 22s! [x:4321]", *BAD_PAGE[1:])], ids=["a bad page", "without its end", "a stuck core"])
def test_an_earlier_error_lends_its_modules_to_no_later_one(pc, first):
    pc.before("open")
    pc.crashed(panic(*first, *FAULT, *FATAL))
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "bad_address" and "(amdgpu)." in said(r) and "btrfs" not in said(r)


def test_oops_goes_on_with_the_line_before_it_only_at_once(pc):
    pc.before("open")
    pc.crashed(panic(*NULL[:2], start=100.0) | {f"dmesg-efi_pstore-{(CRASHED * 100 + 1) * 1000 + 1}": b"Panic#1 Part1\n<1>[  100.000000] BUG: kernel NULL pointer dereference, address: 0\n"
               b"<4>[  100.000001]  a+0x1/0x2 [btrfs]\n<4>[  200.000000] Oops: general protection fault: 0000 [#1] SMP\n<4>[  200.000001] RIP: 0010:f+0x1/0x2 [amdgpu]\n"
               b"<4>[  200.000002] Modules linked in: btrfs amdgpu\n<0>[  200.000003] Kernel panic - not syncing: Fatal exception\n"})
    pc.collect()
    assert pc.report()["crash"]["reason"] == "bad_address" and "btrfs" not in said(pc.report())


def test_the_time_and_the_length_of_the_session_are_those_of_the_last_line(pc):
    """An error in the morning, and the crash in the evening."""
    pc.before("open")
    pc.crashed({**panic(*NULL, kind="Oops", at=CRASHED - 30000, start=60.0), **panic(*NULL, kind="Oops", count=2, at=CRASHED - 1, start=36000.0),
                **panic(*NULL, *FATAL, count=3, start=36000.0)})
    pc.collect()
    r = pc.report()
    assert r["id"] == "system-crash-20261222T213754Z" and "about 10 hours" in said(r) and "1 internal error before" in said(r)


def test_the_length_of_the_session_is_not_that_of_the_first_line(pc):
    pc.before("open")
    pc.crashed({n: b"Panic#1 Part1\n<6>[   60.000000] amdgpu 0000:03:00.0: ready\n" + data.split(b"\n", 1)[1] for n, data in panic(*NULL, *FATAL).items()})
    pc.collect()
    assert "The PC had been running for about 2 hours." in said(pc.report())


def test_a_place_in_the_kernel_that_found_an_error_is_named_in_the_text(pc):
    """BUG() in the kernel's code: the file and the line are the first thing that a developer asks for."""
    pc.before("open")
    pc.crashed(panic("2 ------------[ cut here ]------------", "2 kernel BUG at mm/slub.c:553!", "4 Oops: invalid opcode: 0000 [#1] SMP NOPTI", *NULL[3:], *FATAL))
    pc.collect()
    r = pc.report()
    assert "kernel BUG at mm/slub.c:553!" in pc.text() and r["crash"]["reason"] == "oops" and "(amdgpu)." in said(r) and "before that" not in said(r)


def test_what_other_cores_say_after_the_panic_is_not_its_reason(pc):
    pc.before("open")
    pc.crashed(panic("0 Kernel panic - not syncing: Fatal machine check", "0 watchdog: BUG: soft lockup - CPU#3 stuck for 22s! [x:1]", "4 RIP: 0010:f+0x1/0x2 [amdgpu]", "4 Modules linked in: amdgpu"))
    pc.collect()
    assert pc.report()["crash"]["reason"] == "machine_check" and "amdgpu" not in said(pc.report())


def test_a_machine_check_names_the_hardware(pc):
    pc.before("open")
    pc.crashed(panic("0 mce: [Hardware Error]: CPU 3: Machine Check Exception: 5 Bank 5: bea0000000000108", "0 mce: [Hardware Error]: TSC 0 PPIN 2b0c1a2b3c4d5e6f ",
                     "0 Kernel panic - not syncing: Fatal machine check", FATAL[1]))
    pc.collect()
    r = pc.report()
    assert r["title"] == "This PC stopped because of a hardware error" and "Turn off any overclock" in said(r) and "Updates page" not in said(r)
    assert "Bank 5: bea0000000000108" in pc.text() and "2b0c1a2b3c4d5e6f" not in pc.text()


def test_the_third_end_in_a_row_says_that_the_next_crash_stops_the_pc(pc):
    pc.before("open", 2)
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    r = pc.report()
    assert r["crash"]["last_restart"] and "This PC has now stopped 3 times in a row without shutting down. If it crashes again before a normal restart or shutdown, it won't restart by itself: hold the power button" in said(r)
    assert "just this once" not in said(r)
    assert pc.allow == "no: 3 starts in a row ended without a shutdown" and pc.firmware == {}


def test_after_a_hardware_error_nothing_is_said_about_the_restart(pc):
    """The kernel restarts the PC after a machine check in any case (mce_panic)."""
    pc.before("open", 2)
    pc.crashed(panic("0 Kernel panic - not syncing: Fatal machine check", FATAL[1]))
    pc.collect()
    assert pc.report()["crash"]["last_restart"] and "times in a row" not in said(pc.report())


@pytest.mark.parametrize("stopped, late", [(CRASHED - 1, True), (CRASHED, True), (CRASHED + 0.9, True), (CRASHED + 1, False)])
def test_an_error_during_the_shutdown_is_not_called_harmless(pc, stopped, late):
    pc.before("stopping", stopped=stopped)
    pc.crashed(panic(*NULL, kind="Oops"))
    pc.collect()
    r = pc.report()
    assert ("The system hit an internal error during a shutdown." in said(r) and "If the PC didn't turn itself off at that time, this can be why." in said(r)) is late
    assert ("The PC kept running until it was shut down." in said(r) and "You don't need to do anything." in said(r)) is not late


def test_a_crash_during_the_shutdown_says_so_and_gives_no_notice(pc):
    pc.before("stopping")
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    r = pc.report()
    assert r["title"] == "This PC crashed while it was shutting down" and not r["crash"]["notice"]


@pytest.mark.parametrize("state, armed", [("open", False), ("stopping", False), (None, False), (None, True)])
def test_a_dump_that_is_not_from_the_last_start_claims_nothing_about_it(pc, state, armed):
    """A full disk kept it waiting, or another system on this PC wrote it: the version is not known, no notice, and no word about how that start ended."""
    pc.before(state, armed=armed)
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    r = pc.report()
    assert r["title"] == "This PC crashed and had to restart" and not r["crash"]["notice"] and r["crash"]["version"] == ""
    assert "was running" not in said(r) and "0.1.10" not in said(r)


def test_an_error_of_an_unknown_start_is_only_that(pc):
    pc.before("open", armed=False)
    pc.crashed(panic(*NULL, kind="Oops"))
    pc.collect()
    r = pc.report()
    assert r["title"] == "The system reported an internal error" and "normally" not in said(r)


@pytest.mark.parametrize("records", [
    {"dmesg-efi_pstore-179797547401001": b""}, {"dmesg-efi_pstore-179797547401001": b"\x00\xff\xfe" * 100}, {"dmesg-efi_pstore-179797547401001.enc.z": b"Panic#1 Part1\n<0>[ 1.0"},
    {"dmesg-efi_pstore-179797547401001": b"Panic#1 Part1\n"}, {"dmesg-efi_pstore-179797547401001": b"Panic#1 Part1\n<0>Kernel panic - not syncing: no time\n"},
    {"dmesg-efi_pstore-9999999999999999999999": b"Panic#1 Part1\n"}, {"dmesg-efi_pstore-179797547401001": b"Panic#1 Part1\n" + b"<4>[    1.000001] " + b"a" * 60000}])
def test_a_dump_that_cannot_be_read_is_kept_whole(pc, records):
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.crashed(records)
    assert pc.collect() == 0
    r = pc.report()
    assert r["crash"]["reason"] == "other" and pc.firmware == {} and pc.allow == "yes"
    assert next(iter(records.values())) in next((pc.root / "var/lib/tgos/problems").glob("*.raw")).read_bytes()


def test_a_fault_in_the_reading_still_saves_the_whole_dump(pc):
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.mp.setattr(pc.prog, "blocks", lambda lines: 1 / 0)
    assert pc.collect() == 0
    assert pc.report()["crash"]["reason"] == "other" and pc.report()["crash"]["panic"] and pc.firmware == {}


def test_what_is_not_a_dump_of_the_log_is_left_to_systemd_pstore(pc):
    pc.before("open")
    pc.crashed({**panic(*NULL, *FATAL), "unknown-efi_pstore-179797503101001": b"x"})
    pc.collect()
    assert pc.report() and pc.store_on and pc.allow == "no: other records in the store"
    assert [f.name for f in (pc.root / "sys/fs/pstore").iterdir()] == ["unknown-efi_pstore-179797503101001"]


def test_too_many_records_are_read_newest_first_and_the_rest_is_left(pc):
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.mp.setattr(pc.prog, "MAX_FILES", 6)
    records = dump("oopses.txt")
    pc.crashed(records)
    pc.collect()
    left = {f.name for f in (pc.root / "sys/fs/pstore").iterdir()}
    assert left == set(sorted(records, key=lambda n: int(n[17:]), reverse=True)[6:]) and pc.store_on and pc.allow == "no: other records in the store"


def test_a_dump_that_the_store_does_not_show_ends_the_restarts_and_is_not_silent(pc, capsys):
    """The firmware lists it, and the kernel cannot read it: each further crash could be lost in the same way."""
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.firmware = {}
    assert pc.collect() == 0
    assert pc.allow == "no: a crash dump in the firmware cannot be read" and not pc.store_on and pc.report()["crash"]["reason"] == "unread"
    assert "the kernel's store does not show" in capsys.readouterr().out


# --- nothing is lost -----------------------------------------------------------------------------------------------------------------------
def test_the_dump_leaves_the_firmware_only_after_every_write_is_on_the_disk(pc, monkeypatch):
    """Every system call that writes the report fails once, in turn: the dump is still there, the store is off, and the next start saves it."""
    failed = 0
    for call in ("open", "fsync", "rename", "fchmod"):
        for nth in range(1, 40):
            for f in (pc.root / "var/lib/tgos/problems").iterdir():
                f.unlink()
            pc.before("open")
            pc.firmware = {}
            pc.crashed(panic(*NULL, *FATAL))
            real, seen = getattr(os, call), []

            def broken(path, *a, **k):
                target = str(path) if not isinstance(path, int) else os.readlink(f"/proc/self/fd/{path}")
                if "tgos/problems" in target:
                    seen.append(target)
                    if len(seen) == nth:
                        raise OSError(errno.ENOSPC, "No space left on device")
                return real(path, *a, **k)
            with monkeypatch.context() as m:
                m.setattr(pc.prog.os, call, broken)
                assert pc.collect() == 0
            if len(seen) < nth:
                assert pc.firmware == {} and pc.report()
                break
            failed += 1
            assert len(pc.firmware) == 1 and pc.allow == "no: disk" and not pc.store_on, (call, nth)
            assert not [f for f in pc.files() if f.endswith(".new")]
            pc.collect()                                                         # the next start, with room (the note is this start's own now)
            assert pc.firmware == {} and [f for f in pc.files() if f.endswith(".json")], (call, nth)
        else:
            raise AssertionError(f"{call} never ended")
    assert failed >= 4 * 3


def test_each_file_is_on_the_disk_before_the_dump_goes(pc):
    """systemd-pstore does not wait for the disk: in a fast series of crashes each one destroyed the report of the one before (E-520)."""
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    done, fsync, rename, unlink = [], os.fsync, os.rename, Path.unlink
    name = lambda fd: Path(os.readlink(f"/proc/self/fd/{fd}")).name
    pc.mp.setattr(pc.prog.os, "fsync", lambda fd: (fsync(fd), done.append(f"disk {name(fd)}"))[0])
    pc.mp.setattr(pc.prog.os, "rename", lambda a, b: (rename(a, b), done.append(f"rename {Path(b).name}"))[0])
    pc.mp.setattr(pc.prog.Path, "unlink", lambda p, missing_ok=False: (unlink(p, missing_ok), done.append(f"delete {p.name}"))[0])
    pc.collect()
    folder = {"session.json": "crash"}
    files = ["session.json", *(f"system-crash-20261222T213754Z.{end}" for end in ("raw", "txt", "json"))]
    assert done == [x for f in files for x in (f"disk {f}.new", f"rename {f}", f"disk {folder.get(f, 'problems')}")] + [f"delete dmesg-efi_pstore-{(CRASHED * 100 + 1) * 1000 + 1}"]


@pytest.mark.parametrize("how", [KeyboardInterrupt, SystemExit])
def test_a_program_that_is_ended_while_it_reads_leaves_a_no(pc, how):
    """The unit's time limit. tgos-panic-restart-end then arms nothing, whatever an answer of another start said."""
    (pc.root / "run/tgos-crash/allow").write_text("yes\n")
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.mp.setattr(pc.prog, "records", lambda: (_ for _ in ()).throw(how))
    with pytest.raises(how):
        pc.collect()
    assert pc.allow == "no: the crash of an earlier start could not be read" and len(pc.firmware) == 1


def broken(pc, where: str, call: str = "open"):
    """`call` ends with an error for every path that holds `where`."""
    import builtins
    module, name = {"open": (builtins, "open"), "chmod": (pc.prog.os, "chmod"), "unlink": (pc.prog.Path, "unlink")}[call]
    real = getattr(module, name)

    def fake(path, *a, **k):
        if where in str(path):
            raise OSError(errno.EIO, "Input/output error")
        return real(path, *a, **k)
    pc.mp.setattr(module, name, fake)


def test_a_record_that_cannot_be_read_costs_only_itself(pc, capsys):
    records = dump("forged.txt")
    last = max(records, key=lambda n: int(n[17:]))
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.crashed(records)
    broken(pc, last)
    assert pc.collect() == 0
    assert f"{last} cannot be read" in capsys.readouterr().out and pc.report() and pc.allow == "no: other records in the store" and list(pc.root.glob("sys/fs/pstore/*")) == [pc.root / "sys/fs/pstore" / last]


def test_a_record_that_cannot_be_deleted_ends_the_restarts_and_not_the_program(pc, capsys):
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    broken(pc, "sys/fs/pstore", "unlink")
    assert pc.collect() == 0
    assert "could not be deleted" in capsys.readouterr().out and pc.report() and pc.allow == "no: other records in the store"


def test_a_dump_that_cannot_be_hidden_is_still_reported(pc, capsys):
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    broken(pc, "efivars/dump-type", "chmod")
    assert pc.collect() == 0
    assert "stays readable for every user" in capsys.readouterr().out and pc.report() and pc.allow == "yes"


def test_an_end_that_cannot_be_noted_as_a_report_ends_nothing(pc, capsys):
    pc.before("open")
    pc.mp.setattr(pc.prog, "save", lambda *a: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
    assert pc.collect() == 0
    assert "could not be saved" in capsys.readouterr().out and pc.allow == "yes"


def full_disk(pc, collect=True):
    """The next start finds room for the small note, but not for the report."""
    real = os.open
    with pc.mp.context() as m:
        m.setattr(pc.prog.os, "open", lambda path, *a, **k: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")) if "tgos/problems/" in str(path) else real(path, *a, **k))
        assert pc.collect() == 0
    assert pc.allow == "no: disk" and pc.files() == [] and len(pc.firmware) == 1 and not pc.store_on


@pytest.mark.parametrize("more", [0, 1])
@pytest.mark.parametrize("state, notice, title", [("open", True, "This PC crashed and had to restart"), ("stopping", False, "This PC crashed while it was shutting down")])
def test_a_crash_that_had_to_wait_for_room_is_told_as_what_it_was(pc, state, notice, title, more):
    pc.before(state)
    pc.crashed(panic(*NULL, *FATAL))
    full_disk(pc)
    pc.prog.main(["stop"])
    for n in range(more):
        pc.boot(f"4444444{n}-4444-4444-8444-444444444444")
        full_disk(pc)
        pc.prog.main(["stop"])
    pc.boot("33333333-3333-4333-8333-333333333333")
    (pc.root / "etc/os-release").write_text('TGOS_VERSION="0.1.12"\n')
    pc.collect()
    r = pc.report()
    assert (r["title"], r["crash"]["notice"], r["crash"]["version"]) == (title, notice, "0.1.10") and "TGOS 0.1.10 was running." in said(r) and pc.firmware == {}
    assert "crashed" not in json.loads(pc.session.read_text()) and len(pc.files()) == 3 and pc.allow == "yes"


def test_a_start_that_ends_suddenly_while_an_older_crash_waits_is_noted_too(pc):
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    full_disk(pc)
    pc.clock += 600
    pc.boot("33333333-3333-4333-8333-333333333333")
    pc.collect()
    assert pc.report()["crash"]["notice"] and pc.report("unclean-end")["time"] == "2026-12-22T21:38:54Z" and json.loads(pc.session.read_text())["open_ends"] == 2


def test_the_note_about_a_crash_that_waited_is_for_no_later_one(pc):
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    full_disk(pc)
    s = json.loads(pc.session.read_text())
    assert s["crashed"] == {"state": "open", "version": "0.1.10", "kernel": "7.3.9-ogc1.1.fc45.x86_64", "started": "2026-12-22T20:00:00Z", "stopped": ""}
    (pc.root / "var/lib/tgos/crash/armed").write_text(NEW + "\n")                 # made up: this start was armed, so the dump is its own
    pc.boot("33333333-3333-4333-8333-333333333333")
    pc.collect()
    assert pc.report()["crash"]["version"] == "0.1.11"


@pytest.mark.parametrize("crashed", [1, [], {}, {"state": "x"}, {"state": ["open"], "version": "9"}])
def test_a_damaged_note_about_a_crash_that_waited_names_nothing(pc, crashed):
    pc.before("open", armed=False)
    pc.session.write_text(json.dumps({**json.loads(pc.session.read_text()), "crashed": crashed}))
    pc.crashed(panic(*NULL, *FATAL))
    assert pc.collect() == 0
    assert "was running" not in said(pc.report()) and not pc.report()["crash"]["notice"]


def test_the_json_file_comes_last(pc):
    order = []
    real = os.rename
    pc.mp.setattr(pc.prog.os, "rename", lambda a, b: (order.append(Path(b).suffix), real(a, b)))
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    assert order == [".json", ".raw", ".txt", ".json"]                              # the first is session.json


def test_a_report_that_is_there_already_is_not_written_again(pc):
    """The dump could not be deleted at the last start, or this program was ended in between."""
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    kept = pc.root / "var/lib/tgos/problems/system-crash-20261222T213754Z.json"
    kept.write_text("kept")
    pc.collect()
    assert kept.read_text() == "kept" and pc.files() == [kept.name] and pc.firmware == {}


def test_the_newest_ten_of_each_kind_stay_for_ninety_days(pc):
    folder = pc.root / "var/lib/tgos/problems"
    for day in range(1, 13):
        for kind in ("system-crash", "unclean-end"):
            for end in ("json", "txt", *(["raw"] if kind == "system-crash" else [])):
                (folder / f"{kind}-202612{day:02d}T000000Z.{end}").write_text("x")
    for name in ("system-crash-20260901T000000Z.json", "system-crash-20260901T000000Z.raw", "half.json.new", "somebody.json"):
        (folder / name).write_text("x")
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    ids = [f[:-5] for f in pc.files() if f.endswith(".json")]
    assert [i for i in ids if i.startswith("system-crash")] == [f"system-crash-202612{d:02d}T000000Z" for d in range(4, 13)] + ["system-crash-20261222T213754Z"]
    assert len([i for i in ids if i.startswith("unclean-end")]) == 10 and "somebody" in ids and "half.json.new" not in pc.files()
    assert not (folder / "system-crash-20260901T000000Z.raw").exists()


def test_an_old_report_goes_also_where_there_are_few(pc):
    folder = pc.root / "var/lib/tgos/problems"
    for name in ("system-crash-20260901T000000Z.json", "system-crash-20260925T000000Z.json"):
        (folder / name).write_text("x")
    pc.before("open")
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    assert [f for f in pc.files() if f.endswith(".json")] == ["system-crash-20260925T000000Z.json", "system-crash-20261222T213754Z.json"]


def test_a_pc_that_is_switched_off_at_the_wall_every_day_keeps_ten_notes(pc):
    for day in range(1, 14):
        pc.session.write_text(json.dumps({"boot_id": OLD, "started": f"2026-12-{day:02d}T20:00:00Z", "open_ends": 0}))
        pc.collect()
    assert [f for f in pc.files() if f.endswith(".json")] == [f"unclean-end-202612{d:02d}T200000Z.json" for d in range(4, 14)]


def test_a_clock_that_is_wrong_does_not_delete_the_new_report(pc):
    pc.before("open")
    for i in range(12):
        (pc.root / f"var/lib/tgos/problems/system-crash-2099010{i % 9 + 1}T0000{i:02d}Z.json").write_text("x")
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    assert "system-crash-20261222T213754Z.json" in pc.files()


def test_a_start_that_ended_without_a_report_is_noted_without_a_notice(pc):
    pc.before("open")
    pc.collect()
    r = pc.report("unclean-end")
    assert r["id"] == "unclean-end-20261222T200000Z" and "crash" not in r
    assert "The system didn't record a crash. Most likely the PC froze, didn't wake up from sleep, lost its power or was turned off with the power button." in said(r)
    assert (pc.root / f"var/lib/tgos/problems/{r['id']}.txt").stat().st_mode & 0o777 == 0o644       # nothing in it is a secret
    assert "No crash log" not in said(r)


def test_where_no_report_could_be_kept_a_crash_is_one_of_the_causes(pc):
    """The start had not passed its health check, or the firmware had no room, or it was the fourth crash in a row."""
    pc.before("open", armed=False)
    pc.collect()
    assert "No crash log could be saved that time. Most likely the PC crashed, froze, didn't wake up from sleep, " in said(pc.report("unclean-end"))


# --- why the PC went off (E-760, D-389) ------------------------------------------------------------------------------------------------------
NOTED = "x86/amd: Previous system reset reason [0x{:08x}]: {}"            # what the kernel prints, one line for each bit: arch/x86/kernel/cpu/amd.c of 7.3.9, strings of the base's vmlinuz
HOT, TOO_HOT, BUTTON, WATCHDOG, FLOOD, PARITY = ("thermal pin BP_THERMTRIP_L was tripped", "internal CPU thermal limit was tripped", "power button was pressed for 4 seconds",
                                                 "hardware watchdog timer expired", "an uncorrected error caused a data fabric sync flood event", "a parity error occurred")
ORDINARY = ("software wrote 0x6 to reset control register 0xCF9", "ACPI power state transition occurred", "system reset pin BP_SYS_RST_L was tripped", "internal CPU shutdown event occurred")


@pytest.fixture
def here(pc):
    """The PC with a clock in Chicago."""
    pc.mp.setenv("TZ", "America/Chicago")
    time.tzset()
    yield pc
    pc.mp.undo()
    time.tzset()


def one_report(pc) -> dict:
    name, = (f for f in pc.files() if f.endswith(".json"))
    data = json.loads((pc.root / "var/lib/tgos/problems" / name).read_text())
    problems.parse(data, name[:-5])
    return data


@pytest.mark.parametrize("bits, title, fact, help", [
    ((HOT,), "This PC switched itself off because it got too hot", "The PC got too hot and switched itself off to protect its parts.", "Check that all fans turn"),
    ((TOO_HOT,), "This PC switched itself off because it got too hot", "The PC got too hot and switched itself off to protect its parts.", "Check that all fans turn"),
    ((FLOOD,), "This PC stopped because of a hardware error", "The hardware hit an error, and the PC stopped because of it.", "the power supply or a failing part"),
    ((PARITY,), "This PC stopped because of a hardware error", "The hardware hit an error, and the PC stopped because of it.", "the power supply or a failing part"),
    ((WATCHDOG,), "This PC froze and restarted itself", "The system stood still, so the PC restarted itself.", "Next time it freezes"),
    ((BUTTON,), "This PC stopped without being shut down", "The power button was held down until the PC went off.", "If you held it just to switch the PC off, there's nothing to fix.")])
def test_the_pc_says_why_it_went_off(here, bits, title, fact, help):
    here.before("open")
    here.kernel_said = ["Linux version 7.3.9", *(NOTED.format(0x800, x) for x in (*bits, *ORDINARY))]
    here.last_line = {OLD: NOW - 3600}
    assert here.collect() == 0
    r = one_report(here)
    assert r["title"] == title and r["summary"] == "It was running until December 22 at about 14:38, then it stopped without shutting down." and r["time"] == "2026-12-22T20:38:54Z"
    assert r["sections"][0]["lines"] == [fact, "If Windows ran before TGOS started again, it may have happened there."] and help in said(r) and "most likely" not in said(r)
    told = title != "This PC stopped without being shut down"
    assert r["id"] == ("system-crash-20261222T203854Z" if told else "unclean-end-20261222T203854Z")
    assert r.get("crash") == ({"notice": True, "panic": False, "reason": "too_hot" if "hot" in title else "watchdog" if "froze" in title else "machine_check", "version": "0.1.10", "last_restart": False} if told else None)
    assert here.allow == "yes" and (here.root / f"var/lib/tgos/problems/{r['id']}.txt").stat().st_mode & 0o777 == 0o644


def test_of_several_reasons_the_most_telling_one_comes_first_and_each_is_said(pc):
    """The hardware hits an error, the PC stands still, and somebody holds the power button."""
    pc.before("open")
    pc.kernel_said = [NOTED.format(0x08000202, x) for x in (BUTTON, TOO_HOT, HOT, FLOOD)]
    pc.collect()
    r = one_report(pc)
    assert r["title"] == "This PC switched itself off because it got too hot"
    assert r["sections"][0]["lines"][:3] == [pc.prog.OFF[x] for x in ("too_hot", "machine_check", "power_button")]


@pytest.mark.parametrize("lines", [[], [NOTED.format(0x80800, x) for x in ORDINARY], ["x86/amd: Previous system reset reason [0x00000800]: words of a later kernel"],
                                   [f"evil: {NOTED.format(2, HOT)}", f"{NOTED.format(2, HOT)} not", HOT], [[120, 56, 54]], [None]])
def test_what_says_nothing_for_certain_changes_nothing(pc, lines):
    """Another processor, an ordinary restart, and lines that only look like it."""
    pc.before("open")
    pc.kernel_said = lines
    pc.collect()
    r = one_report(pc)
    assert r["title"] == "This PC stopped without being shut down" and "crash" not in r and "Windows ran" not in said(r)
    assert "The system didn't record a crash. Most likely the PC froze," in said(r)


@pytest.mark.parametrize("how", ["stopping", "a crash", None])
def test_the_journal_is_asked_only_after_a_sudden_end(pc, how):
    if how:
        pc.before("open" if how == "a crash" else how)
    if how == "a crash":
        pc.crashed(panic(*NULL, *FATAL))
    pc.kernel_said = [NOTED.format(1, HOT)]
    pc.collect()
    assert pc.asked == [] and not any("switched itself off" in f.read_text() for f in (pc.root / "var/lib/tgos/problems").iterdir())


@pytest.mark.parametrize("how", ["stopping", "open"])
def test_a_log_that_a_full_disk_held_back_does_not_get_the_reason_of_a_later_end(pc, how):
    """The PC notes only its last end. The log is about the start before that one."""
    pc.before(how, armed=False)
    noted = json.loads(pc.session.read_text())
    pc.session.write_text(json.dumps({**noted, "crashed": {"state": "open", "version": "0.1.9", "kernel": KERNEL, "started": "2026-12-22T19:00:00Z", "stopped": ""}}))
    pc.crashed(panic(*NULL, kind="Oops"))
    pc.kernel_said = [NOTED.format(1, HOT)]
    pc.last_line = {OLD: NOW - 30}
    pc.collect()
    (r,) = [json.loads(f.read_text()) for f in (pc.root / "var/lib/tgos/problems").glob("*.json") if "0.1.9 was running" in f.read_text()]
    assert r["title"] == "This PC stopped without being shut down" and r["crash"]["reason"] == "null_pointer" and "too hot" not in " ".join(r["sections"][0]["lines"])
    assert pc.asked == [] if how == "stopping" else sum("got too hot" in f.read_text() for f in (pc.root / "var/lib/tgos/problems").glob("*.json")) == 1


def test_two_ends_of_starts_with_one_time_are_two_reports(pc):
    """An empty clock battery: every start begins at the same time, and the network sets the clock later."""
    for end in (NOW - 90000, NOW - 60):
        pc.session.unlink(missing_ok=True)
        pc.before("open")
        pc.session.write_text(json.dumps({**json.loads(pc.session.read_text()), "started": "2026-12-01T00:00:00Z"}))
        pc.last_line = {OLD: end}
        pc.collect()
    assert len([f for f in pc.files() if f.startswith("unclean-end") and f.endswith(".json")]) == 2


@pytest.mark.parametrize("bits, title, fact", [((), "This PC stopped without being shut down", ""), ((BUTTON,), "This PC stopped without being shut down", "The power button was held down until the PC went off."),
                                               ((FLOOD,), "This PC stopped because of a hardware error", "The hardware hit an error, and the PC stopped because of it.")])
def test_an_error_and_then_a_sudden_end(here, bits, title, fact):
    """The kernel goes on after such an error; the desktop stands still later, and somebody holds the power button."""
    here.before("open")
    here.crashed(panic(*NULL, kind="Oops"))
    here.kernel_said = [NOTED.format(1, x) for x in bits]
    here.collect()
    r = here.report()
    assert r["title"] == title and r["summary"] == "The system hit an internal error on December 22 at 15:37, and after that the PC stopped without shutting down." + (
        "" if FLOOD in bits else " That error can be why.")          # the title has named the cause
    assert fact in said(r) and "can't tell" not in said(r) and "Next time it freezes, hold the left Ctrl, left Alt and Delete keys down" in said(r) and len(here.files()) == 3
    assert r["crash"] == {"notice": True, "panic": False, "reason": "machine_check" if FLOOD in bits else "null_pointer", "version": "0.1.10", "last_restart": False}


@pytest.mark.parametrize("what", [OSError("no such program"), subprocess.TimeoutExpired("journalctl", 4), b"{", b'{"MESSAGE": "x"}\n{"MESSAGE": "y"}\n', b""], ids=str)
def test_where_the_journal_does_not_answer_the_report_says_when_the_pc_was_started(here, what, capsys):
    def run(argv, **k):
        here.asked.append((argv[5], here.allow))
        if isinstance(what, Exception):
            raise what
        return types.SimpleNamespace(returncode=1, stdout=what)
    here.prog.subprocess.run = run
    here.before("open", 2)
    assert here.collect() == 0
    r = one_report(here)
    assert {allow for _, allow in here.asked} <= {here.allow}                    # tgos-panic-restart-end has its answer before the journal is asked, whatever happens then
    assert r["summary"] == "It was started on December 22 at 14:00 and stopped some time after that without shutting down." and r["time"] == "2026-12-22T20:00:00Z"
    assert here.allow == "no: 3 starts in a row ended without a shutdown"
    assert ("the journal could not be read" in capsys.readouterr().out) is (isinstance(what, Exception) or what == b"{")


def test_the_time_of_a_sudden_end_is_that_of_the_last_line(here):
    """Nine days with sleep in between, and then the power goes: the page listed it at the time of the start."""
    here.before("open")
    here.clock = NOW + 9 * 86400
    here.last_line = {OLD: here.clock - 600, NEW: here.clock}
    here.collect()
    r = one_report(here)
    assert r["time"] == "2026-12-31T21:28:54Z" and "It was running until December 31 at about 15:28" in r["summary"]
    assert "2026-12-31 15:28" in (here.root / f"var/lib/tgos/problems/{r['id']}.txt").read_text().splitlines()[1]       # as the page shows it


@pytest.mark.parametrize("started", ["1970-01-01T00:00:30Z", "2099-06-01T00:00:00Z"])
def test_a_start_with_a_wrong_clock_is_told_at_the_time_of_the_next_one(here, started):
    here.before("open")
    here.session.write_text(json.dumps({**json.loads(here.session.read_text()), "started": started}))
    here.collect()
    r = one_report(here)
    assert r["time"] == "2026-12-22T21:38:54Z" and r["summary"] == "It stopped without shutting down, and was started again on December 22 at 15:38."


def test_a_sudden_end_says_what_to_do(pc):
    from tgos import graphics
    pc.before("open")
    pc.collect()
    todo = one_report(pc)["sections"][1]
    assert todo["heading"] == "What you can do" and "there's nothing to fix" in todo["lines"][0] and graphics.KEYS in todo["lines"][2] and "hold the power button" in todo["lines"][2]
    assert "BIOS settings" in todo["lines"][1] and "keep tapping Del or F2" in todo["lines"][1] and "BitLocker recovery key" in todo["lines"][1]


@pytest.mark.parametrize("armed, said_so", [(True, True), (False, False)])
def test_a_dump_that_the_firmware_does_not_show_is_a_crash_and_no_power_cut(pc, armed, said_so):
    """Without `armed` the dump that the firmware lists can be an older one."""
    pc.before("open", armed=armed)
    pc.crashed(panic(*NULL, *FATAL))
    pc.firmware = {}
    pc.collect()
    r = one_report(pc)
    assert r["title"] == "This PC stopped without being shut down" and r["id"].startswith("system-crash-" if said_so else "unclean-end-")
    assert ("saved a log of it, but the PC's BIOS doesn't hand it over" in said(r)) is said_so and ("lost its power" in said(r)) is not said_so
    assert r.get("crash") == ({"notice": True, "panic": False, "reason": "unread", "version": "0.1.10", "last_restart": False} if said_so else None)
    assert ("Until then the PC doesn't restart by itself after a crash" in said(r)) is said_so and pc.allow == "no: a crash dump in the firmware cannot be read"


# --- another Linux on the same PC ---------------------------------------------------------------------------------------------------------------
UBUNTU = [x.replace("7.3.9-ogc1.1.fc45.x86_64 #1", "6.14.0-37-generic #37-Ubuntu") for x in (*NULL, *FATAL)]


@pytest.mark.parametrize("state, ends", [("stopping", 0), ("open", 1)])
def test_a_crash_of_another_linux_is_not_told_as_one_of_tgos(pc, state, ends):
    """Its kernel stands in the dump's line "CPU: ...". What ended TGOS's own last start is told as well."""
    pc.before(state, stopped=CRASHED - 5)
    pc.crashed(panic(*UBUNTU))
    pc.collect()
    r = pc.report()
    assert r["title"] == "Another system on this PC crashed" and "There's nothing to do in TGOS." in said(r) and "was running" not in said(r) and "6.14" not in said(r)
    assert not r["crash"]["notice"] and r["crash"]["version"] == "" and pc.firmware == {} and pc.allow == "yes"
    assert [f for f in pc.files() if f.startswith("unclean-end") and f.endswith(".json")] == ["unclean-end-20261222T200000Z.json"] * ends


@pytest.mark.parametrize("bit", [HOT, FLOOD, WATCHDOG, BUTTON])
def test_what_the_pc_noted_about_another_linux_is_not_told_as_tgos_own(pc, bit):
    """TGOS lost its power, another Linux ran and crashed: the note is about that one's end, and brought a notice about heat, a hardware error or a freeze under TGOS."""
    pc.before("open")
    pc.crashed(panic(*UBUNTU))
    pc.kernel_said = [NOTED.format(1, bit)]
    pc.collect()
    ours, = [f for f in pc.files() if f.startswith("unclean-end") and f.endswith(".json")]
    assert "crash" not in json.loads((pc.root / "var/lib/tgos/problems" / ours).read_text()) and len([f for f in pc.files() if f.startswith("system-crash") and f.endswith(".json")]) == 1


def test_a_dump_that_does_not_name_its_kernel_is_taken_for_tgos_own(pc):
    pc.before("open")
    pc.crashed(panic(*(x for x in NULL if "CPU: " not in x), *FATAL))
    pc.collect()
    assert pc.report()["title"] == "This PC crashed and had to restart"


# --- the advice -----------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("why, help, general", [
    ("System is deadlocked on memory", "Close big programs before you play, web browsers with many tabs first.", False), ("Out of memory and no killable processes...", "Close big programs", False),
    ("Attempted to kill init! exitcode=0x00000007", "the drive may be failing: copy what matters to you to another drive", False), ("Attempted to kill init! exitcode=0x0000000b", "Turn off any overclock", True),
    ("sysrq triggered crash", "There's nothing to fix.", False), ("Fatal machine check", "a failing part", False), ("Fatal exception", "check that the PC doesn't get too hot", True)])
def test_the_advice_fits_the_reason(pc, why, help, general):
    pc.before("open")
    pc.crashed(panic(f"0 Kernel panic - not syncing: {why}", FATAL[1]))
    pc.collect()
    r = pc.report()
    assert help in said(r) and ("the Updates page" in said(r)) is general
    if "overclock" in said(r):
        assert "BIOS settings: restart the PC and keep tapping Del or F2" in said(r) and "BitLocker recovery key first" in said(r)


@pytest.mark.parametrize("state, there", [("open", False), ("stopping", True)])
def test_an_update_is_named_only_where_one_can_have_been_lost(pc, state, there):
    """ostree writes the loaded update at the shutdown."""
    pc.before(state)
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    assert ("If an update was being installed, the daily update loads it again." in said(pc.report())) is there


@pytest.mark.parametrize("module, path, words", [
    ("nvidia", "", "the graphics driver (nvidia)"), ("nvidia_drm", "", "the graphics driver (nvidia_drm)"), ("xe", "kernel/drivers/gpu/drm/xe/xe.ko", "the graphics driver (xe)"),
    ("mt7921e", "kernel/drivers/net/wireless/mediatek/mt76/mt7921/mt7921e.ko", "the Wi-Fi driver (mt7921e)"), ("r8169", "kernel/drivers/net/ethernet/realtek/r8169.ko", "the network driver (r8169)"),
    ("btusb", "kernel/drivers/bluetooth/btusb.ko", "the Bluetooth driver (btusb)"), ("snd_usb_audio", "kernel/sound/usb/snd-usb-audio.ko", "the sound driver (snd_usb_audio)"),
    ("xhci_pci_renesas", "kernel/drivers/usb/host/xhci-pci-renesas.ko", "a USB driver (xhci_pci_renesas)"), ("ntfs3", "kernel/fs/ntfs3/ntfs3.ko", "a driver called ntfs3"), ("v4l2loopback", "", "a driver called v4l2loopback")])
def test_a_driver_is_named_by_what_it_is_for(pc, module, path, words):
    pc.modules(*([f"{path}:"] if path else []))
    pc.before("open")
    pc.crashed(panic(NULL[0], f"4 RIP: 0010:f+0x1c/0x40 [{module}]", "4 Call Trace:", f"4 Modules linked in: btrfs {module}", *FATAL))
    pc.collect()
    assert f"The error showed up in {words}. The cause can still be somewhere else." in said(pc.report()) and "module" not in said(pc.report())
    todo = pc.report()["sections"][1]["lines"]                                           # what gets around the driver stands before heat and overclocking (E-819)
    at = [i for i, x in enumerate(todo) if "for now" in x]
    if any(x in words for x in ("graphics", "called")):
        assert not at and todo[:3] == pc.prog.SOFTWARE_HELP
    else:
        assert at == [1] and todo[1].startswith("If it keeps happening, ") and todo[0] == pc.prog.SOFTWARE_HELP[0] and todo[2:4] == pc.prog.SOFTWARE_HELP[1:]
        assert {"Wi-Fi": "a network cable", "network": "use Wi-Fi", "Bluetooth": "by cable", "sound": "USB headset", "USB": "unplug"}[words.split()[1]] in todo[1]


@pytest.mark.parametrize("seconds, words", [(100, "less than two minutes"), (7100, "about 118 minutes"), (7200, "about 2 hours"), (47 * 3600, "about 47 hours"), (5.4 * 86400, "about 5 days")])
def test_how_long_it_ran_is_said_in_a_unit_that_fits(pc, seconds, words):
    assert pc.prog.lasted(int(seconds)) == words


def test_the_words_of_a_report_are_for_a_player(pc):
    """Nobody has to know what a kernel is. The page cuts a line after 600 characters and a summary after 800."""
    texts = [*pc.prog.REASONS.values(), *pc.prog.OFF.values(), *pc.prog.TITLES.values(), *pc.prog.SOFTWARE_HELP, *pc.prog.AROUND_IT.values(), *pc.prog.FREEZE_HELP, *(x for lines in pc.prog.HELP.values() for x in lines)]
    for text in texts:
        assert not re.search(r"\b(kernel|module|firmware|journal|TGOS (can't|couldn't|knows))\b", text) and len(text) <= problems.MAX_LINE, text


def test_one_start_with_a_clock_far_ahead_deletes_no_report(pc):
    folder, ahead = pc.root / "var/lib/tgos/problems", NOW + 73 * 365 * 86400
    (folder / "system-crash-20261221T000000Z.json").write_text("x")
    pc.before("open")
    pc.clock = ahead
    pc.collect()                                                                 # the start before it ended suddenly, with a clock that was right
    pc.clock = NOW + 600
    pc.boot("33333333-3333-4333-8333-333333333333")
    pc.collect()                                                                 # and so did the start in 2099
    assert "system-crash-20261221T000000Z.json" in pc.files()
    assert [f for f in pc.files() if f.endswith(".json") and "unclean" in f] == ["unclean-end-20261222T200000Z.json", "unclean-end-20261222T214854Z.json"]


def test_a_report_from_a_clock_far_ahead_is_not_the_newest_for_years(pc):
    """An empty clock battery can also put a PC into 2099. Its report counted as the newest of all, took a place for good and never got old."""
    folder, now = pc.root / "var/lib/tgos/problems", NOW + 600
    def report(when, written):
        path = folder / f"system-crash-{pc.prog.stamp(when)}.json"
        path.write_text("x")
        os.utime(path, (written, written))
        return path.name
    old = [report(NOW + (73 + n) * 365 * 86400, now - 200 * 86400) for n in range(3)]
    ahead = report(NOW + 80 * 365 * 86400, now - 86400 * 3)
    right = [report(now - n * 3600, now - n * 3600) for n in range(1, pc.prog.KEEP + 3)]
    pc.prog.tidy(now, {"time": pc.prog.utc(now), "id": right[0][:-5]})
    left = {x.name for x in folder.glob("system-crash-*.json")}
    assert left == set(right[:pc.prog.KEEP]) and not left & {*old, ahead}


def test_a_report_that_was_dated_and_written_in_a_wrong_year_comes_last_and_stays_while_there_is_room(pc):
    folder, now, later = pc.root / "var/lib/tgos/problems", NOW + 600, NOW + 3 * 365 * 86400
    names = []
    for n in range(12):
        when = later + n * 60 if n < 3 else now - n * 86400
        path = folder / f"system-crash-{pc.prog.stamp(when)}.json"
        path.write_text("x")
        os.utime(path, (when, when))
        names.append(path.name)
    left = lambda: {x.name for x in folder.glob("system-crash-*.json")}  # noqa: E731
    pc.prog.tidy(now, {"time": pc.prog.utc(now), "id": "unclean-end-x"})
    assert left() == {*names[3:], names[2]}                                    # nine that are right, and the newest of the others in the tenth place


def test_a_clock_that_is_behind_deletes_no_new_report(pc):
    """An empty battery puts the clock years back at each start, and the reports from the days when it was right are "ahead" then."""
    folder, now = pc.root / "var/lib/tgos/problems", NOW - 10 * 365 * 86400
    right = []
    for n in range(12):
        path = folder / f"system-crash-{pc.prog.stamp(NOW - n * 86400)}.json"
        path.write_text("x")
        os.utime(path, (now + n, now + n))                                       # written while the clock was behind, from a start in which it had been set
        right.append(path.name)
    pc.prog.tidy(now, {"time": pc.prog.utc(NOW), "id": right[0][:-5]})
    assert {x.name for x in folder.glob("system-crash-*.json")} == set(right[:pc.prog.KEEP])


# --- text that a program wrote ---------------------------------------------------------------------------------------------------------------
def test_lines_that_a_program_put_into_the_log_name_no_driver_and_no_reason(pc):
    """Shown in QEMU (VIRTUAL): a user's program with line ends in its file name wrote a whole false error with "[nvidia_drm]" and "[nvidia]" and codes for
    the terminal into the kernel's log, once through a segmentation fault and once with an empty list of arguments. Then the PC was made to panic."""
    records = dump("forged.txt")
    raw = b"".join(records.values())
    assert b"Kernel panic - not syncing: Fatal exception \x1b[2J" in raw and b"[nvidia_drm]" in raw
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.crashed(records)
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "asked_for"
    for text in (said(r), pc.text()):
        assert "nvidia" not in text and "forged" not in text and "\x1b" not in text and "NULL pointer" not in text and "Fatal exception" not in text


@pytest.mark.parametrize("lines", [
    ("6 x[17]: segfault at 0 ip 0 sp 0 error 6 in a", "=0 Kernel panic - not syncing: Fatal machine check"),
    ("6 traps: x[17] general protection fault ip:0", "=1 BUG: kernel NULL pointer dereference, address: 0"),
    ("4 process 't' launched '/tmp/a", "=1 BUG: unable to handle page fault for address: 0"),
    ("5 audit: type=1400 name=\"a", "=0 Kernel panic - not syncing: Fatal machine check"),
    ("3 overlayfs: failed to resolve 'a", "=3 Kernel panic - not syncing: Fatal machine check", "=3 BUG: kernel NULL pointer dereference, address: 0"),
    ("12 my-service: hello", "8 Kernel panic - not syncing: Fatal machine check", "9 BUG: kernel NULL pointer dereference, address: 0"),
    ("4 process 'u/x", "=4 Oops: BUG: kernel NULL pointer dereference, made up", "=4 Call Trace:", "=4  nv_a+0x1/0x2 [nvidia]", "=4 z' started with executable stack"),
    ("0 x[17] control protection ip:0 sp:0 ssp:0 error:1(near ret) in NVRM: a", "=0 Kernel panic - not syncing: Fatal machine check", "=0 [1d64,401000+87000]"),
    ("6 usb 1-2: Product: a", "=6 NVRM: a line of a USB stick"), ("0 some message of a later kernel: 'a", "=0 Kernel panic - not syncing: Fatal machine check"),
    ("4 process 't' launched '/tmp/a", "=4 Oops: general protection fault", "=4 RIP: 0010:f+0x1/0x2 [nvidia]", "=4 Modules linked in: nvidia"),
    # one line each, and with a name that begins like the kernel's or a driver's lines
    ("1 BUG: a[17]: segfault at 0 ip 0 sp 0 error 6", ), ("1 BUG: x traps: a[17] trap int3", ), ("1 BUG: a[17] trap divide error", ), ("1 BUG: x audit: type=1400", ),
    ("1 BUG: 't' launched 'x' with NULL argv: empty string added", ), ("1 BUG: a[17] bad frame in rt_sigreturn frame:0 ip:0", ), ("0 BUG: a[17] control protection ip:0", ),
    ("1 BUG: a[17] overflowed sigaltstack", ), ("1 BUG: 'a' started with executable stack", ), ("1 BUG: x failed to resolve 'a'", ),
    ("4 BUG: kernel NULL pointer dereference, address: 0", ), ("5 Oops: general protection fault", ), ("3 kernel BUG at fs/a.c:1!", ), ("1 Kernel panic - not syncing: Fatal machine check", )])
def test_an_error_counts_only_with_the_kernels_own_level_and_time(pc, lines):
    """After the lines comes a panic that only repeats the error before it: if one of them were believed, it would be the reason."""
    pc.before("open")
    pc.crashed(panic(*lines, "0 Kernel panic - not syncing: Fatal exception in interrupt", FATAL[1]))
    pc.collect()
    assert pc.report()["crash"]["reason"] == "fatal_exception"
    assert not re.search("made up|nvidia|USB stick|Fatal machine check|a\\[17\\]", pc.text())


def test_a_forged_error_lends_nothing_to_a_real_one(pc):
    """Seen in QEMU (VIRTUAL): an ordinary user's program with an executable stack and line ends in its file name, some time before a real error whose first line is "Oops:"."""
    pc.before("open")
    pc.crashed(panic("4 process 'u/x", "=4 Oops: BUG: kernel NULL pointer dereference, made up", "=4 Call Trace:", "=4  nv_a+0x1/0x2 [nvidia]", "=4  nv_b+0x1/0x2 [nvidia_drm]",
                     "=4 z' started with executable stack", "4 Modules linked in: nvidia nvidia_drm amdgpu", *FAULT, *FATAL))
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "bad_address" and "nvidia" not in said(r) and "nv_a" not in pc.text()


def test_the_kernels_own_lines_of_one_time_stay(pc):
    """A fast PC writes several lines of a trace in one microsecond."""
    pc.before("open")
    pc.crashed(panic(NULL[0], f"={NULL[1]}", NULL[2], "=4 CPU: 3 UID: 1000 PID: 4321 Comm: Game Thread Tainted: G        W  OE       7.3.9-ogc1.1.fc45.x86_64 #1 PREEMPT(lazy) ",
                     *(f"={x}" for x in NULL[4:6]), "=4 Code: 0f 0b 48 <8b> 40", "=4 RSP: 0018:ff7cf76d8030bb80 EFLAGS: 00010246", "=4 RAX: ffffffffffffffda RBX: 0000000000000001 RCX: 0000000000464314",
                     "=4 FS:  00000000148473c0(0000) GS:ff2d98d5ffc0e000(0000) knlGS:0000000000000000", "=4 CS:  0010 DS: 0000 ES: 0000 CR0: 0000000080050033", "=4 PKRU: 55555554",
                     *(f"={x}" for x in NULL[8:]), FATAL[0], f"={FATAL[1]}"))
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "null_pointer" and "(amdgpu)." in said(r) and "gpu_sched" in pc.text() and "RIP: 0010:amdgpu_vm_update" in pc.text()


@pytest.mark.parametrize("extra", ["4 Sched_ext: rusty_1.0.14 (enabled+all), task: runnable_at=-2ms", "4 Stopper: multi_cpu_stop+0x0/0x100 <- stop_machine_cpuslocked+0x12/0x20",
                                   "4 Code: Unable to access opcode bytes at 0xffffffffffffffd6."])
def test_a_rarer_line_of_the_kernel_takes_no_line_of_its_microsecond_with_it(pc, extra):
    pc.before("open")
    pc.crashed(panic(*NULL[:5], extra, f"={NULL[5]}", *NULL[6:], *FATAL))
    pc.collect()
    assert "(amdgpu)." in said(pc.report()) and extra[2:9] not in pc.text()


def test_a_double_fault_is_not_taken_for_a_programs_line(pc):
    """arch/x86/kernel/traps.c: the kernel's own line begins like the one that names a program. Before it, another core was stuck."""
    pc.before("open")
    pc.crashed(panic("0 watchdog: BUG: soft lockup - CPU#3 stuck for 22s! [x:4321]", *BAD_PAGE[1:], "0 traps: PANIC: double fault, error_code: 0x0",
                     "=0 Oops: double fault: 0000 [#1] SMP NOPTI", *FAULT[1:], *FATAL))
    pc.collect()
    r = pc.report()
    assert r["crash"]["reason"] == "oops" and "(amdgpu)." in said(r) and "btrfs" not in said(r)


def test_a_hardware_error_that_the_firmware_reports_stays_in_the_text(pc):
    """drivers/acpi/apei/ghes.c: these lines have a number in front, and the last of them can have the time of the panic."""
    pc.before("open")
    pc.crashed(panic("0 {1}[Hardware Error]: Hardware error from APEI Generic Hardware Error Source: 0", "0 {1}[Hardware Error]:   section_type: PCIe error",
                     "0 {1}[Hardware Error]:   device_id: 0000:00:01.0", "=0 Kernel panic - not syncing: GHES: Fatal hardware error", FATAL[1]))
    pc.collect()
    assert pc.report()["crash"]["reason"] == "machine_check" and "device_id: 0000:00:01.0" in pc.text() and "left out" not in pc.text()


def test_a_long_list_of_modules_is_one_line(pc):
    """The kernel ends a line after 1024 characters (kernel/printk/printk.c, PRINTKRB_RECORD_MAX) and goes on in another."""
    names = [f"some_module_{n:03}" for n in range(62)]
    first = "4 Modules linked in: " + " ".join(names)
    assert 1024 - len("<4>[ 7200.019000] ") < len(first) - 2 <= 1024
    pc.before("open")
    pc.crashed(panic(*NULL[:5], "4 RIP: 0010:f+0x1c/0x40 [late_module]", *NULL[6:15], first, "=4  other_module nvidia(OE) late_module(E+) [last unloaded: gone]", NULL[16], *FATAL))
    pc.collect()
    line = next(x for x in pc.text().splitlines() if "Modules linked in" in x)
    assert "some_module_061 other_module nvidia(OE) late_module(E+) [last unloaded: gone]" in line and "in a driver called late_module." in said(pc.report())
    assert pc.text().count("left out]") == 1 and "[2 lines left out]" in pc.text()                     # Code: and RSP:


def test_a_line_that_looks_like_a_list_of_modules_goes_with_no_other_line(pc):
    pc.before("open")
    pc.crashed(panic("4 nvme nvme0: x", "4  secret words", *NULL[:15], "4  secret words", *NULL[15:], *FATAL))
    pc.collect()
    assert "secret" not in pc.text()


@pytest.mark.parametrize("name", ["evil_driver", "Amdgpu", "amd-gpu", "a" * 57])
def test_a_module_is_named_only_if_this_kernel_or_the_log_has_it(pc, name):
    pc.before("open")
    pc.crashed(panic(NULL[0], f"4 RIP: 0010:f+0x1c/0x40 [{name}]", "4 Call Trace:", f"4  g+0x1/0x2 [{name}]", *FATAL))
    pc.collect()
    assert name not in said(pc.report()) and pc.report()["crash"]["reason"] == "null_pointer"


def test_a_module_of_this_kernel_is_known_without_the_logs_list(pc):
    pc.modules("kernel/drivers/net/wireless/realtek/rtw89/rtw89-8852ce.ko.xz: kernel/net/wireless/cfg80211.ko.xz")
    pc.before("open")
    pc.crashed(panic(NULL[0], "4 RIP: 0010:f+0x1c/0x40 [rtw89_8852ce]", *FATAL))
    pc.collect()
    assert "in the Wi-Fi driver (rtw89_8852ce)." in said(pc.report())


# --- names of people, programs and things ------------------------------------------------------------------------------------------------------
PRIVATE = [  # line, what must not be in the public file or in the text for administrators
    ("6 systemd[1]: Hostname set to <annas-pc>.", "annas-pc"), ("6 systemd-journald[527]: relinquish /var/log/journal/8dfd7f34bb8849f8af2cdbab3e6f2aa9", "8dfd7f34"),
    ('5 audit: type=1104 audit(1.1:1): pid=1 uid=0 auid=1000 acct="anna" hostname=10.0.2.2', "anna"), ("5 audit: type=1400 name=2F7661722F686F6D652F616E6E61", "2F766172"),
    ("6 input: Anna's AirPods Pro (AVRCP) as /devices/virtual/input/input30", "AirPods"), ("6 hid-generic 0005:046D:B35B.0009: BLUETOOTH HID v0.15 Keyboard [Anna's Keyboard] on 00:11:22:33:44:55", "00:11:22"),
    ("6 [   4321]  1000  4321   123456    12345    12345        0         0   200000        0           200 SecretGame.exe", "SecretGame"),
    ("3 Out of memory: Killed process 4321 (SecretGame.exe) total-vm:1kB, anon-rss:1kB, UID:1000 pgtables:1kB", "SecretGame"),
    ("6 SecretGame.exe[4321]: segfault at 0 ip 0 sp 0 error 4 in SecretGame.exe[400000+1000]", "SecretGame"), ("6 BTRFS: device label Annas-Disk devid 1 transid 5 /dev/nvme0n1p3", "Annas-Disk"),
    ("6 CIFS: Attempting to mount //annas-nas/photos", "annas-nas"), ("6 usb 1-2: Product: Anna's iPhone", "iPhone"), ("6 usb 1-2: SerialNumber: 00008030001C2D3E", "00008030001C2D3E"),
    ("4 amdgpu 0000:03:00.0: amdgpu:  Process SecretGame.exe pid 4321 thread vkd3d_queue pid 4400", "SecretGame"), ("3 NVRM: Xid (PCI:0000:01:00): 31, pid=4321, name=SecretGame.exe, Ch 00000008", "SecretGame"),
    ("6 i915 0000:00:02.0: [drm] GPU HANG: ecode 12:1:85dffffb, in SecretGame [4321]", "SecretGame"), ("6 NVRM: GPU at PCI:0000:01:00: GPU-1b2c3d4e-1111-2222-3333-444455556666", "1b2c3d4e"),
    ("6 NVRM: GPU Board Serial Number: 1320222012345", "1320222012345"), ("6 nvme nvme0: something of anna on annas-pc in /home/anna/Games", "anna"),
    ("0 watchdog: BUG: soft lockup - CPU#3 stuck for 22s! [SecretGame.ex:4321]", "SecretGame"), ("1 BUG: Bad page state in process SecretGame.exe  pfn:12345", "SecretGame"),
    ("4 CPU: 3 UID: 1000 PID: 4321 Comm: SecretGame.exe Not tainted 7.3.9-ogc1.1.fc45.x86_64 #1 PREEMPT(lazy) ", "SecretGame"), ("4 note: SecretGame.exe[4321] exited with irqs disabled", "SecretGame"),
    ("4 BUG: scheduling while atomic: SecretGame.exe/4321/0x00000002", "SecretGame"), ("6 sd 0:0:0:0: [sda] Mounted at /run/media/anna/Backup", "Backup"),
    ("4 nvme nvme0: something at /run/media/anna/My Photos", "Photos"), ("4 nvme nvme0: something of Example", "Example"), ("4 nvme nvme0: something in /home/homed-user/x", "homed-user"),
    ("4 nvme nvme1: new ctrl: something, addr 192.168.1.20:4420", "192.168.1.20"), ("4 pcieport 0000:00:01.1: something 00:11:22:33:44:55", "00:11:22:33:44:55"),
    ("4 nvme nvme0: something 8dfd7f34bb8849f8af2cdbab3e6f2aa9", "8dfd7f34bb88"), ("4 ACPI: something on old-name", "old-name"),
    # numbers of one part of the PC
    ("0 [Hardware Error]: PPIN: 0x2b0c1a2b3c4d5e6f", "2b0c1a2b"), ("4 NVRM: GPU 0000:01:00.0: GPU serial number is 1320222012345.", "1320222012345"),
    ("4 nvme nvme1: Duplicate cntlid 1 with nvme0, subsys nqn.2014.08.org.nvmexpress:144d144dS4EWNX0N123456A     Samsung SSD 970 EVO Plus 1TB, rejecting", "S4EWNX0N123456A"),
    ("0 [Hardware Error]:   serial number: 0x1a2b, 0x3c4d", "3c4d"), ("6 nvme nvme0: namespace eui.0025385b21404321 found", "0025385b21"),
    # names of programs, by the kernel's words around them: a program can choose any 15 characters
    ("4 nvme nvme0: something of bo", "of bo"), ("4 nvme nvme0: Samsung SSD S/N S4EWNX0N123456A", "S4EWNX0N"), ("4 nvme nvme0: SN: S4EWNX0N123456A", "S4EWNX0N"),
    ("4 nvme nvme0: namespace uuid.6f1c1a2b-1111", "6f1c1a2b"), ("4 nvme nvme0: namespace naa.5002538", "5002538"), ("4 nvme nvme0: wwid.5002538 t10.ATA", "5002538"), ("4 nvme nvme0: t10.ATA_Samsung", "ATA_Samsung"),
    ("6 i915 0000:00:02.0: [drm] SecretGame.exe[4321] context reset due to GPU hang", "SecretGame"), ("6 i915 0000:00:02.0: [drm] Se]c: ret Game[4321] context reset due to GPU hang", "Se]c"), ("6 i915 0000:00:02.0: [drm] Se]c: ret Game[4321] context reset due to GPU hang", "ret Game"),
    ("6 i915 0000:00:02.0: [drm] GPU HANG: ecode 12:1:85dffffb, in [vkps] Secret [4321]", "Secret"), ("3 NVRM: API mismatch: the client 'SecretGame.exe' (pid 4321)", "SecretGame"),
    ("3 NVRM: Xid (PCI:0000:01:00): 31, pid=4321, name=a, SecretGame, Ch 00000008, intr 00000000", "SecretGame"),
    ("4 amdgpu 0000:03:00.0: amdgpu: VM memory stats for proc SecretGame.exe(4321) task SecretGame:cs0(4400) is non-zero when fini", "SecretGame"),
    ("4 amdgpu 0000:03:00.0: amdgpu: SIGBUS suppressed for process SecretGame.exe(pid:4321): app opted in to handle RAS error", "SecretGame"),
    ("1 BUG: Bad rss-counter state mm:00000000c1b2a3d4 type:MM_ANONPAGES val:3 Comm:Secret Game.exe Pid:4321", "Secret"), ("3 NVRM: late unmap, comm: Secret Game, 0x00000000c1b2a3d4", "Secret"),
    ("0 watchdog: BUG: soft lockup - CPU#3 stuck for 22s! [[vkrt] SecretGam:4321]", "SecretGam"), ("4 BUG: Dentry 00000000c1b2a3d4{i=1f3a,n=Tax 2025.pdf}  still in use (1) [unmount of btrfs nvme0n1p3]", "Tax"),
    ("4 Workqueue: wg-crypt-secret-vpn wg_packet_encrypt_worker [wireguard]", "secret-vpn"),
    ("5 xe 0000:03:00.0: [drm] Tile0: GT0: Timedout job: seqno=4294967169, lrc_seqno=4294967169, guc_id=3, flags=0x0 in Secret in Game [4321]", "Secret"),
    ("4 amdgpu 0000:03:00.0: amdgpu: Send SIGBUS to process SecretGame.exe(pasid:4321)", "SecretGame"),
    ("4 [drm] comm: Se, pid: 1 cret pid: 4321 client-id:7 client: a ... secret-app ... invalid address", "secret-app"), ("4 [drm] client: secret-app", "secret-app"),
    ("4 [drm] comm: Se, cret pid: 4321 client-id:7", "cret"), ("0 {1}[Hardware Error]:   serial number: 0x1a2b, 0x3c4d", "3c4d")]


@pytest.mark.parametrize("inside", [False, True], ids=["before the error", "inside it"])
@pytest.mark.parametrize("line, secret", PRIVATE, ids=[f"{n} {s}" for n, (_, s) in enumerate(PRIVATE)])
def test_no_name_leaves_the_log(pc, line, secret, inside):
    pc.before("open")
    pc.crashed(panic(*(NULL[:6] + (line,) + NULL[6:] if inside else (line, *NULL)), *FATAL))
    pc.collect()
    r = pc.report()
    assert secret.encode() in next((pc.root / "var/lib/tgos/problems").glob("*.raw")).read_bytes()          # root's copy is whole
    for text in (json.dumps(r), pc.text()):
        assert secret.lower() not in text.lower() and "4321" not in text and "Game Thread" not in text and not re.search(r"\banna\b", text, re.I), text
    if "BUG: " not in line or not inside:                                         # else the log has a second error, and that is the later one
        assert r["crash"]["reason"] == "null_pointer"


def test_the_text_for_administrators_keeps_what_helps_and_says_what_is_missing(pc):
    pc.before("open")
    pc.crashed(panic("6 amdgpu 0000:03:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=2", "6 usb 1-2: new device", "6 wlan0: associated", *NULL,
                     "4 RIP: 0033:0x464314", "4 RAX: ffffffffffffffda", "4  user_part+0x1/0x2", "4  </TASK>", *FATAL))
    pc.collect()
    text = pc.text()
    for kept in ("ring gfx_0.0.0 timeout", "BUG: kernel NULL pointer dereference", "Tainted: G        W  OE       7.3.9-ogc1.1", "CPU: 3 Tainted", "RIP: 0010:amdgpu_vm_update+0x1c/0x40 [amdgpu]",
                 "drm_sched_run_job_work", "Modules linked in: uinput", "Kernel panic - not syncing: Fatal exception", "Board B650", "[2 lines left out]", "This PC crashed and had to restart"):
        assert kept in text, kept
    for gone in ("Code:", "RSP:", "RAX:", "0x464314", "wlan0", "usb 1-2", "user_part"):
        assert gone not in text, gone


def test_the_text_keeps_what_says_which_part_it_was(pc):
    pc.before("open")
    keep = ("pcieport 0000:00:01.1:   device [1022:1483] error status/mask=00001000/00006000", "amdgpu 0000:03:00.0: amdgpu: [gfxhub] page fault (src_id:0 ring:24 vmid:3)",
            "mce: [Hardware Error]: CPU 3: Machine Check: 0 Bank 5: bea0000000000108", "nvme nvme0: I/O tag 123 (a07b) opcode 0x2 (I/O Cmd) QID 5 timeout, aborting",
            "NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus.", "nvidia-modeset: ERROR: GPU:0: Idling display engine timed out", "i915 0000:00:02.0: GPU recovery timed out",
            "xe 0000:03:00.0: GuC reset done", "[drm:amdgpu_job_timedout [amdgpu]] *ERROR* ring sdma0 timeout", "[Hardware Error]: Corrected error, no action required.",
            "thermal thermal_zone0: critical temperature reached", "ACPI: thermal: Critical trip point", "amdgpu 0000:03:00.0: VCN[1] is not responding, trying to reset the VCPU!!!", "amdgpu 0000:03:00.0: amdgpu: JPEG dec: vcn enc ring[2] may not be empty")
    pc.crashed(panic(*(f"4 {x}" for x in keep), NULL[0], "4 Workqueue: gfx_0.0.0 drm_sched_run_job_work [gpu_sched]", *NULL[1:], *FATAL))
    pc.collect()
    for line in (*keep, "Workqueue: gfx_0.0.0 drm_sched_run_job_work [gpu_sched]"):
        assert line in pc.text(), line


def test_a_long_log_keeps_its_end(pc):
    pc.before("open")
    pc.crashed(panic(*(f"6 amdgpu 0000:03:00.0: line {n}." for n in range(500)), *NULL, *FATAL))
    pc.collect()
    text = pc.text()
    assert "Kernel panic - not syncing: Fatal exception" in text and "line 499." in text and "line 1." not in text and "earlier lines left out]" in text
    assert text.count("\n") < pc.prog.MAX_TEXT + 40


def test_the_text_is_plain_ascii(pc):
    pc.before("open")
    pc.crashed(panic("6 amdgpu: \u202eabc \x1b[31m \x9b2J \x07 caf\u00e9", *NULL, *FATAL))
    pc.collect()
    data = next((pc.root / "var/lib/tgos/problems").glob("*.txt")).read_bytes()
    assert set(data) <= {10, *range(32, 127)} and b"amdgpu: " in data


def test_every_dump_is_hidden_from_other_users_first(pc):
    pc.before("open", kernel=OF_THE_DUMPS)
    pc.crashed(dump("forged.txt"))
    other = pc.root / "sys/firmware/efi/efivars/Boot0000-8be4df61-93ca-11d2-aa0d-00e098032b8c"
    other.write_bytes(b"x")
    other.chmod(0o644)
    seen = []
    pc.mp.setattr(pc.prog, "switch", lambda on: (seen.append([f.stat().st_mode & 0o777 for f in other.parent.glob("dump-type*")]), pc.switch(on)))
    pc.collect()
    assert seen[0] == [0o600] * 6 and other.stat().st_mode & 0o777 == 0o644


# --- a disk that stopped saving files --------------------------------------------------------------------------------------------------------
THIRD = "33333333-3333-4333-8333-333333333333"
GUESSES = re.compile(r"fr[eo]e?ze|power|battery|nothing to fix|without (being shut|shutting) down|turned off|wake up")


def titles(pc) -> list[str]:
    return sorted(json.loads(f.read_text())["title"] for f in (pc.root / "var/lib/tgos/problems").glob("*.json"))


def noted_on_boot(pc, *starts: str, at: float = CRASHED, kind: str = "read-only"):
    with contextlib.suppress(FileExistsError):
        (pc.root / "boot/tgos").mkdir()
    for start in starts:
        note = pc.root / f"boot/tgos/{kind}-{start}"
        note.touch()
        os.utime(note, (at, at))


@pytest.mark.parametrize("options, answer", [("ro,ssd,subvol=/var", errno.EROFS), ("ro,ssd,subvol=/var", errno.EIO), ("rw,errors=remount-ro,emergency_ro", errno.EROFS), ("rw,shutdown", errno.EIO)],
                         ids=["btrfs", "btrfs with a disk that answers nothing", "ext4", "ext4 shut down"])
def test_a_disk_that_stopped_saving_files_is_told_after_the_restart(pc, capsys, options, answer):
    """Seen on a real btrfs and a real ext4 under the base's systemd: `stop` ended with a traceback, and the next start guessed at a freeze or a power loss."""
    pc.collect()
    with pc.read_only(options, answer):
        assert pc.prog.main(["stop"]) == 0
    assert pc.on_boot() == [f"read-only-{NEW}", f"stopping-{NEW}"] and pc.noted() == ["session.json"] and "could not be noted: " in capsys.readouterr().out
    assert (pc.root / "boot/tgos").stat().st_mode & 0o777 == 0o700 and {*pc.on_boot()} <= {*pc.synced}         # on the disk: somebody may press the PC's button now
    pc.boot(THIRD)
    pc.collect()
    r = pc.report()
    assert r["title"] == "The disk stopped saving files" and r["crash"] == {"notice": True, "panic": False, "reason": "disk", "version": "0.1.11", "last_restart": False, "saved": NOW}
    assert "Copy your important files from the disk that TGOS is on to another one now." in said(r) and "The disk or its cable may be failing." in said(r) and not GUESSES.search(r["summary"] + said(r))
    assert json.loads(pc.session.read_text())["open_ends"] == 0 and pc.allow == "yes" and pc.on_boot() == [] and not pc.asked
    pc.boot(OLD)                                                                 # told once: the start after it finds nothing
    before = pc.files()
    pc.collect()
    assert [x for x in pc.files() if x.startswith("system-crash")] == before and not pc.mounted      # nothing is made writable where nothing has to be written


def test_a_pc_that_is_switched_off_with_its_button_after_that_is_told_too(pc):
    """There is no `stop` then. `look` has noted it, once, with the time of the first look."""
    pc.collect()
    with pc.read_only():
        assert pc.prog.main(["look"]) == 0 and pc.synced[-1] == f"read-only-{NEW}"
        os.utime(pc.root / f"boot/tgos/read-only-{NEW}", (CRASHED, CRASHED))
        assert pc.prog.main(["look"]) == 0 and not pc.mounted
    assert pc.on_boot() == [f"read-only-{NEW}"] and (pc.root / f"boot/tgos/read-only-{NEW}").stat().st_mtime == CRASHED
    pc.boot(THIRD)
    pc.collect()
    r = pc.report()
    assert pc.files() == ["system-crash-20261222T213754Z.json", "system-crash-20261222T213754Z.txt"] and r["summary"].startswith("Something went wrong while saving on December 22 at about ")
    assert not GUESSES.search(said(r)) and json.loads(pc.session.read_text())["open_ends"] == 1 and pc.on_boot() == []           # it did end without a shutdown: that is counted as before


@pytest.mark.parametrize("by", ["look", "stop"])
@pytest.mark.parametrize("var, home, noted", [("rw,ssd,subvol=/var", "", False), ("rw,errors=remount-ro", "rw,errors=remount-ro", False), ("rw", "ro", True), ("rw", "rw,emergency_ro", True)])
def test_what_counts_is_the_file_system_of_var_and_of_the_home_folders(pc, var, home, noted, by):
    """The image itself is always read-only, and "errors=remount-ro" is only a setting."""
    pc.collect()
    pc.mounts(var, home)
    if by == "look":
        pc.prog.main(["look"])
        assert pc.on_boot() == ([f"home-read-only-{NEW}"] if noted else [])
    pc.prog.main(["stop"])                                                       # also of a disk that stopped after the last look
    assert pc.on_boot() == ([f"home-read-only-{NEW}"] if noted else []) and pc.noted() == ["session.json", f"stopping-{NEW}"]
    pc.boot(THIRD)
    pc.collect()
    assert titles(pc) == ["The disk stopped saving files"] * noted


@pytest.mark.parametrize("var, home, which", [("ro", "", "the disk that TGOS is on"), ("rw", "ro", "the disk with your home folder"), ("ro", "ro", "the disk that TGOS is on"), ("ro", "rw", "the disk that TGOS is on")])
def test_with_two_disks_the_report_says_from_which_one_to_copy(pc, var, home, which):
    """Else somebody copies the files of the good disk onto the failing one."""
    pc.collect()
    pc.mounts(var, home)
    pc.prog.main(["look"])
    pc.boot(THIRD)
    pc.mounts()
    pc.collect()
    r = pc.report()
    assert f"stopped writing to {which if 'home' in which else 'its own disk'} to protect" in r["summary"] and f"Copy your important files from {which} to another one now." in said(r) and r["crash"].get("home", False) is ("home" in which)


def test_a_home_disk_and_then_the_one_with_tgos_too(pc):
    pc.collect()
    for var in ("rw", "ro"):
        pc.mounts(var, "ro")
        pc.prog.main(["look"])
    assert pc.on_boot() == [f"home-read-only-{NEW}", f"read-only-{NEW}"]
    pc.boot(THIRD)
    pc.mounts()
    pc.collect()
    assert "home" not in pc.report()["crash"] and titles(pc) == ["The disk stopped saving files"] and pc.on_boot() == []


def test_a_disk_that_stops_during_the_shutdown_is_told_too(pc):
    """The shutdown had begun, and was noted. Then the programs saved their last files."""
    pc.collect()
    pc.mounts()
    assert pc.prog.main(["stop"]) == 0 and pc.on_boot() == []
    with pc.read_only():
        assert pc.prog.main(["last"]) == 0 and pc.on_boot() == [f"read-only-{NEW}"]
    pc.boot(THIRD)
    pc.collect()
    assert titles(pc) == ["The disk stopped saving files"] and pc.on_boot() == []


def test_the_last_look_of_a_shutdown_takes_no_note_back(pc):
    """`stop` can know more than the list of mounted file systems says, and a home disk is unmounted by then."""
    pc.collect()
    with pc.read_only(answer=errno.EIO):
        pc.mounts()
        pc.prog.main(["stop"])
        pc.prog.main(["last"])
    assert pc.on_boot() == [f"read-only-{NEW}", f"stopping-{NEW}"]


def test_another_disk_below_var_that_is_read_only_is_not_blamed(pc):
    """A disk with games, or one of a container."""
    pc.collect()
    pc.mounts()
    with (pc.root / "proc/1/mountinfo").open("a") as f:
        f.writelines(f"{40 + n} 30 8:33 / {place} ro,relatime shared:7 - ext4 /dev/sdc1 ro\n" for n, place in enumerate(("/var/mnt/games", "/var/lib/containers", "/var/home/anna/Games", "/variant", "/var/homes")))
    for how in ("look", "stop", "last"):
        pc.prog.main([how])
    assert pc.on_boot() == [] and not pc.mounted


@pytest.mark.parametrize("answer", [errno.EROFS, errno.EIO, errno.EUCLEAN])
def test_a_disk_that_was_full_and_then_became_read_only(pc, answer):
    pc.collect()
    with pc.read_only(answer=errno.ENOSPC, deletion=answer):
        pc.mounts()
        assert pc.prog.main(["stop"]) == 0
    assert pc.on_boot() == [f"read-only-{NEW}", f"stopping-{NEW}"]


@pytest.mark.parametrize("answer", [errno.ENOSPC, errno.EDQUOT])
def test_a_full_disk_that_also_refuses_a_deletion_is_no_disk_that_stopped(pc, answer):
    pc.collect()
    with pc.read_only(answer=errno.ENOSPC, deletion=answer):
        pc.mounts()
        assert pc.prog.main(["stop"]) == 0
    assert pc.on_boot() == [] and not pc.mounted


@pytest.mark.parametrize("answer", [errno.EROFS, errno.EIO, errno.EUCLEAN])
def test_each_answer_of_a_disk_that_stopped_counts(pc, answer):
    """The list of mounted file systems still says rw."""
    pc.collect()
    with pc.read_only(answer=answer):
        pc.mounts()
        assert pc.prog.main(["stop"]) == 0
    assert pc.on_boot() == [f"read-only-{NEW}", f"stopping-{NEW}"]


def test_the_note_that_says_more_is_written_first(pc):
    """If the PC goes off in between."""
    pc.collect()
    with pc.read_only():
        pc.prog.main(["stop"])
    assert pc.synced[-2:] == [f"read-only-{NEW}", f"stopping-{NEW}"]


def test_the_last_file_system_with_a_place_is_the_one_that_is_there(pc):
    pc.collect()
    first, last = ("ro,ssd", "rw,ssd"), ("rw,ssd", "ro,ssd")
    for number, (options, noted) in enumerate(((first, False), (last, True))):
        rows = [f"{30 + n} 29 0:28 /var /var rw,noatime shared:2 - btrfs /dev/sda3 {o}" for n, o in enumerate(options)]
        (pc.root / "proc/1/mountinfo").write_text("\n".join(rows) + "\n")
        assert pc.prog.main(["look"]) == 0 and bool(pc.on_boot()) is noted, number


@pytest.mark.parametrize("closed, then, left", [({"home": "ro"}, {"home": "rw"}, []), ({"home": "ro"}, {}, [f"home-read-only-{NEW}"]), ({"var": "ro"}, {}, []), ({"var": "ro", "home": "ro"}, {"home": "ro"}, [f"home-read-only-{NEW}"])],
                         ids=["the home disk", "a home disk that is gone", "the disk with TGOS", "only one of two"])
def test_made_read_only_by_hand_and_writable_again_is_no_disk_that_stopped(pc, closed, then, left):
    """To copy a home disk whole, for example. A home disk that is gone doesn't save again. The note of an earlier start stays: its report could not be saved yet."""
    pc.collect()
    noted_on_boot(pc, OLD)
    pc.mounts(**closed)
    pc.prog.main(["look"])
    assert len(pc.on_boot()) == 2
    pc.mounts(**then)
    pc.prog.main(["look"])
    assert pc.on_boot() == sorted([f"read-only-{OLD}", *left])


def test_a_disk_that_does_not_answer_holds_up_no_shutdown(pc, capfd):
    """Nothing can end a program that waits for such a disk."""
    pc.mp.setattr(pc.prog, "LONGEST", 0.3)
    began = time.monotonic()
    assert pc.real_in_time(lambda: time.sleep(6)) == 1 and time.monotonic() - began < 5 and "the disk doesn't answer" in capfd.readouterr().out
    pc.mp.setattr(pc.prog, "LONGEST", 20)
    assert [pc.real_in_time(lambda n=n: n) for n in (0, 1)] == [0, 1] and pc.real_in_time(lambda: os.kill(os.getpid(), 9)) == 1
    assert pc.real_in_time(lambda: 1 / 0) == 1 and "ZeroDivisionError" in capfd.readouterr().err
    assert float(re.search(r"^LONGEST = ([0-9.]+)", PROGRAM.read_text(), re.M)[1]) < 15                               # TimeoutStopSec= of the units


@pytest.mark.parametrize("boot", ["mount says no", "mount hangs", "a link", "a file", "no room"])
def test_without_a_place_on_boot_the_shutdown_and_the_next_start_go_on(pc, tmp_path_factory, capsys, boot):
    pc.collect()
    there, other = pc.root / "boot/tgos", tmp_path_factory.mktemp("other")
    if boot == "a link":
        there.symlink_to(other)
        (other / f"read-only-{OLD}").touch()
    elif boot == "a file":
        there.touch()
    with pc.read_only(), pc.mp.context() as m:
        if boot == "mount says no":
            pc.mount_says = "mount: /boot: cannot remount /dev/sda2 read-write, is write-protected."
        elif boot == "mount hangs":
            m.setattr(pc, "mount", lambda argv, timeout, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired(argv, timeout)))
        elif boot == "no room":
            m.setattr(os, "mkdir", lambda *a: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
        assert pc.prog.main(["stop"]) == 0 and pc.prog.main(["look"]) == 0
    out = capsys.readouterr().out
    assert "could not be noted on /boot" in out and "dmesg" not in out and ("write-protected" in out) == (boot == "mount says no")
    pc.boot(THIRD)
    assert pc.collect() == 0 and pc.allow == "yes" and pc.report("unclean-end")
    assert [f.name for f in other.iterdir()] == ([f"read-only-{OLD}"] if boot == "a link" else [])


def test_the_first_look_makes_the_folder_while_boot_has_room(pc):
    """A folder needs a block of its own, and a full /boot has none left. An empty file in a folder that is there needs none."""
    pc.collect()
    assert not (pc.root / "boot/tgos").exists()
    assert pc.prog.main(["look"]) == 0 and pc.mounted and pc.on_boot() == [] and (pc.root / "boot/tgos").stat().st_mode & 0o777 == 0o700
    assert pc.prog.main(["look"]) == 0 and not pc.mounted                                             # once for all
    pc.mp.setattr(os, "mkdir", lambda path, *a: (_ for _ in ()).throw(FileExistsError() if os.path.exists(path) else OSError(errno.ENOSPC, "No space left on device")))
    with pc.read_only():
        assert pc.prog.main(["look"]) == 0
    assert pc.on_boot() == [f"read-only-{NEW}"]


def test_the_folder_is_not_made_by_a_shutdown_and_a_boot_without_room_says_nothing(pc, capsys):
    pc.collect()
    capsys.readouterr()
    assert pc.prog.main(["last"]) == 0 and not (pc.root / "boot/tgos").exists() and not pc.mounted
    for says in ("mount: /boot: not mounted.", None):
        pc.mount_says = says
        with pc.mp.context() as m:
            m.setattr(os, "mkdir", lambda *a: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
            assert pc.prog.main(["look"]) == 0
    assert capsys.readouterr().out == "" and pc.on_boot() == []


def test_what_is_no_note_of_this_program_on_boot_says_nothing(pc, tmp_path_factory, capsys):
    """/boot is not encrypted, and another system on this PC can write it."""
    pc.before("open", armed=False)
    there, other = pc.root / "boot/tgos", tmp_path_factory.mktemp("other") / "file"
    other.touch()
    there.mkdir()
    (there / f"read-only-{OLD}").symlink_to(other)
    (there / f"read-only-{NEW}").mkdir()
    os.mkfifo(there / f"read-only-{NEW.replace('2', '5')}")
    (there / f"read-only-{THIRD}").write_text("words")
    (there / f"stopping-{OLD}").symlink_to(other)
    noted_on_boot(pc, OLD.replace("1", "4"), at=0)
    noted_on_boot(pc, OLD.replace("1", "A"), OLD[:-1])
    assert pc.collect() == 0 and titles(pc) == ["This PC stopped without being shut down"] and other.exists() and "saved system-crash" not in capsys.readouterr().out


def test_the_report_about_the_disk_obeys_the_limits_of_the_others(pc):
    """Old reports go when it comes, and it says when the next crash would stop the PC."""
    folder = pc.root / "var/lib/tgos/problems"
    for n in range(pc.prog.KEEP + 3):
        (folder / f"system-crash-202612{n + 1:02d}T000000Z.json").write_text(json.dumps({**pc.prog.disk_report(CRASHED - 86400 * (20 - n), "0.1.10", 0), "id": f"system-crash-202612{n + 1:02d}T000000Z"}))
    pc.before("open", pc.prog.MAX_ENDS - 1)
    noted_on_boot(pc, OLD)
    pc.collect()
    left = [f for f in pc.files() if f.startswith("system-crash") and f.endswith(".json")]
    assert len(left) == pc.prog.KEEP and left[-1] == "system-crash-20261222T213754Z.json"
    assert json.loads((folder / left[-1]).read_text())["crash"]["last_restart"] is True


def test_a_note_about_another_start_takes_nothing_from_the_last_one(pc):
    """Two starts back the disk stopped, and that start could not save its report. The last one just went off: what is known about that stays."""
    pc.before("open", armed=False)
    noted_on_boot(pc, THIRD, at=CRASHED - 86400)
    pc.collect()
    assert pc.report()["title"] == "The disk stopped saving files" and pc.report()["crash"]["version"] == "" and "December 21" in pc.report()["summary"]
    assert "lost its power" in said(pc.report("unclean-end"))


def test_several_bad_starts_in_a_row_are_one_report(pc):
    pc.before("open")
    noted_on_boot(pc, OLD, at=CRASHED - 86400)
    noted_on_boot(pc, THIRD)                                                     # its disk was read-only from the beginning, so it could not note itself
    pc.collect()
    assert titles(pc) == ["The disk stopped saving files"] and pc.report()["id"] == "system-crash-20261222T213754Z" and pc.on_boot() == []


def test_a_note_stays_until_its_report_is_saved_and_brings_only_one(pc):
    pc.before("open")
    noted_on_boot(pc, OLD)
    with pc.mp.context() as m:
        m.setattr(pc.prog, "save", lambda *a: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
        assert pc.collect() == 0
    assert pc.on_boot() == [f"read-only-{OLD}"] and pc.allow == "yes"
    real = os.unlink                                                             # /boot does not let go of it
    with pc.mp.context() as m:
        m.setattr(os, "unlink", lambda p, *a, **k: (_ for _ in ()).throw(OSError(errno.EIO, "Input/output error")) if k.get("dir_fd") else real(p, *a, **k))
        pc.boot(THIRD)
        assert pc.collect() == 0
    pc.mount_says = "mount: /boot: cannot remount /dev/sda2 read-write, is write-protected."
    pc.boot(OLD.replace("1", "4"))
    assert pc.collect() == 0 and pc.on_boot() == [f"read-only-{OLD}"]
    assert [x for x in pc.files() if x.startswith("system-crash")] == ["system-crash-20261222T213754Z.json", "system-crash-20261222T213754Z.txt"]


def test_a_crash_or_a_hot_pc_after_that_keeps_its_own_report(pc):
    pc.before("open")
    noted_on_boot(pc, OLD, at=CRASHED - 300)
    pc.kernel_said = [NOTED.format(1, HOT)]
    pc.collect()
    assert titles(pc) == ["The disk stopped saving files", "This PC switched itself off because it got too hot"]


# --- the unit --------------------------------------------------------------------------------------------------------------------------------
def lines_of(unit: Path) -> list[str]:
    """All settings but the two that are text for people."""
    return [x.strip() for x in unit.read_text().splitlines() if x.strip() and not x.startswith(("#", "Description=", "Documentation="))]


# No PrivateTmp= and no PrivateDevices=: an ordering cycle this early.
BOX = ("[Unit]", "[Service]", "Type=oneshot", "RemainAfterExit=yes", "DefaultDependencies=no", "Conflicts=shutdown.target", "RequiresMountsFor=/var/lib/tgos", "RefuseManualStart=yes",
       "RefuseManualStop=yes", "UMask=0077", "CapabilityBoundingSet=CAP_SYS_ADMIN", "NoNewPrivileges=yes", "ProtectSystem=strict", "ReadOnlyPaths=/run", "ProtectKernelTunables=yes", "InaccessiblePaths=-/var/lib/tgos/aks",
       "ProtectHome=yes", "ProtectKernelModules=yes", "ProtectControlGroups=yes", "PrivateNetwork=yes", "RestrictAddressFamilies=AF_UNIX", "RestrictNamespaces=yes", "LockPersonality=yes",
       "MemoryDenyWriteExecute=yes", "MemoryMax=256M", "SystemCallArchitectures=native", "SystemCallFilter=@system-service @mount")


def test_the_unit_is_bounded_and_may_write_only_its_own_folders():
    s = lines_of(UNIT)
    assert sorted(s) == sorted((*BOX, "ExecStart=/usr/libexec/tgos/tgos-crash-report collect", "TimeoutStartSec=20", "StateDirectory=tgos/crash tgos/problems", "RuntimeDirectory=tgos-crash",
                                "RuntimeDirectoryPreserve=yes", "SupplementaryGroups=wheel", "After=systemd-journald.service", "Before=systemd-pstore.service sysinit.target shutdown.target",
                                "ReadWritePaths=-/sys/module/efi_pstore/parameters -/sys/fs/pstore -/sys/firmware/efi/efivars", "WantsMountsFor=/boot",
                                "ExecStop=/usr/libexec/tgos/tgos-crash-report last", "TimeoutStopSec=15", "KillMode=process"))
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-crash-report.service /usr/lib/systemd/system/sysinit.target.wants/tgos-crash-report.service" in build


def test_the_shutdown_is_noted_first_also_where_the_collector_failed():
    """Seen in QEMU (VIRTUAL): from the collector's own ExecStop= the note came after all ordinary services had stopped, not at all after a start in which the
    collector hung, and not within 5 s while a slow disk still wrote a download."""
    s = lines_of(AT_SHUTDOWN)
    assert sorted(s) == sorted((*BOX, "ExecStart=/usr/bin/true", "ExecStop=/usr/libexec/tgos/tgos-crash-report stop", "After=tgos-crash-report.service", "Before=shutdown.target",
                                "TimeoutStopSec=15", "KillMode=process", "StateDirectory=tgos/crash", "WantsMountsFor=/boot"))         # Wants, not Requires: /boot unmounted by hand is no shutdown
    # Whatever is ordered after it would stop before it.
    others = [u for u in UNIT.parent.glob("*.service") if u != AT_SHUTDOWN and any(x.startswith("After=") and AT_SHUTDOWN.name in x for x in lines_of(u))]
    assert not others
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-crash-shutdown.service /usr/lib/systemd/system/sysinit.target.wants/tgos-crash-shutdown.service" in build


def test_every_few_minutes_something_looks_whether_the_disk_still_saves():
    """The program can make /boot writable for itself and nothing else, and systemd writes no lines about each look into the log."""
    of_the_others = {"RemainAfterExit=yes", "DefaultDependencies=no", "Conflicts=shutdown.target", "RequiresMountsFor=/var/lib/tgos", "RefuseManualStart=yes", "RefuseManualStop=yes"}
    assert sorted(lines_of(WATCH)) == sorted((*(set(BOX) - of_the_others), "ExecStart=/usr/libexec/tgos/tgos-crash-report look", "KillMode=process", "Nice=19",
                                              "LogLevelMax=notice", "SyslogLevel=notice"))
    assert lines_of(WATCH.with_suffix(".timer")) == ["[Unit]", "[Timer]", "OnActiveSec=2min", "OnUnitInactiveSec=4min", "AccuracySec=1min"]
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-disk-watch.timer /usr/lib/systemd/system/timers.target.wants/tgos-disk-watch.timer" in build
    # /boot is read-only, and stays unmounted if somebody unmounted it: no tmpfiles.d line can make the folder, and nothing here asks for the mount
    assert not [f for f in (REPO / "image/files/usr/lib/tmpfiles.d").iterdir() if re.search(r"\s/boot[/\s]", f.read_text())] and "/boot" not in "".join(lines_of(WATCH))


def test_other_words_are_refused(pc, capsys):
    assert pc.prog.main([]) == 2 and pc.prog.main(["collect", "now"]) == 2 and not (pc.root / "run/tgos-crash/allow").exists()


def test_the_program_uses_only_pythons_own_library():
    import ast
    names = {n.names[0].name.split(".")[0] if isinstance(n, ast.Import) else n.module.split(".")[0]
             for n in ast.walk(ast.parse(PROGRAM.read_text())) if isinstance(n, (ast.Import, ast.ImportFrom))}
    assert names <= set(sys.stdlib_module_names) and PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n") and os.access(PROGRAM, os.X_OK)
