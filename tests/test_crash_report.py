"""E-520, D-250: a crash of the whole system leaves a report, and the PC restarts by itself only while that is safe.

tgos-crash-report runs here on a made-up root directory: `collect` with crash dumps as the kernel wrote them (tests/fixtures/crash: kernel 7.3.6 in QEMU,
VIRTUAL, one file per dump, its records behind "== name =="), and `stop`. The kernel's switch for its store is a stand-in. The program for the restart is
tested in test_panic_restart.py, the notice in test_crash_notice.py."""
from __future__ import annotations

import errno
import importlib.machinery
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import pytest

from tgos import problems

REPO = Path(__file__).resolve().parents[1]
PROGRAM = REPO / "image/files/usr/libexec/tgos/tgos-crash-report"
UNIT = REPO / "image/files/usr/lib/systemd/system/tgos-crash-report.service"
DUMPS = Path(__file__).parent / "fixtures/crash"
GUID = "cfc8fc79-be2e-4ddc-97f0-9f98bfe298a0"
OLD, NEW = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
CRASHED = 1797975474                                                            # the time in the names of the dump in forged.txt
NOW = CRASHED + 60.0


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
        self.root, self.firmware, self.said = tmp, {}, []
        spec = importlib.util.spec_from_loader("crash_report", importlib.machinery.SourceFileLoader("crash_report", str(PROGRAM)))
        monkeypatch.setattr(sys, "dont_write_bytecode", True)
        self.prog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.prog)
        self.prog.ROOT = tmp
        monkeypatch.setattr(self.prog, "switch", self.switch)
        self.clock = NOW
        monkeypatch.setattr(self.prog.time, "time", lambda: self.clock)             # the one module: tgos.problems sees this clock too
        self.mp = monkeypatch
        for d in ("var/lib/tgos/crash", "var/lib/tgos/problems", "run/tgos-crash", "sys/fs/pstore", "sys/firmware/efi/efivars", "sys/module/pstore/parameters",
                  "proc/sys/kernel/random", "etc"):
            (tmp / d).mkdir(parents=True)
        (tmp / "sys/module/pstore/parameters/backend").write_text("(null)\n")
        (tmp / "proc/cmdline").write_text("quiet tgos.mode=protected\n")
        (tmp / "proc/sys/kernel/hostname").write_text("annas-pc\n")
        (tmp / "etc/os-release").write_text('NAME="TGOS"\nTGOS_VERSION="0.1.11"\n')
        (tmp / "etc/passwd").write_text("root:x:0:0:Super User:/root:/bin/bash\nanna:x:1000:1000:Anna Example:/home/anna:/bin/bash\nbo:x:1001:1001::/home/bo:/bin/bash\n")
        self.boot(NEW)

    def boot(self, boot_id: str):
        (self.root / "proc/sys/kernel/random/boot_id").write_text(boot_id + "\n")

    def before(self, state: str | None = "open", ends: int = 0, armed: bool = True, version: str = "0.1.10"):
        """What the start before this one left."""
        if state:
            self.session.write_text(json.dumps({"boot_id": OLD, "version": version, "kernel": "7.3.9-ogc1.1.fc45.x86_64", "started": "2026-12-22T20:00:00Z",
                                                "state": state, "open_ends": ends}))
        if armed:
            (self.root / "var/lib/tgos/crash/armed").write_text(OLD + "\n")

    @property
    def session(self) -> Path:
        return self.root / "var/lib/tgos/crash/session.json"

    def crashed(self, records: dict[str, bytes]):
        self.firmware.update(records)
        for i, _ in enumerate(records):
            (self.root / f"sys/firmware/efi/efivars/dump-type0-{i + 1}-1-{CRASHED}-C-{GUID}").write_bytes(b"\7\0\0\0log")

    def switch(self, on: bool):
        store, name = self.root / "sys/fs/pstore", self.root / "sys/module/pstore/parameters/backend"
        if on and name.read_text() == "(null)\n":
            name.write_text("efi_pstore\n")
            for n, data in self.firmware.items():
                (store / n).write_bytes(data)
        elif not on and name.read_text() == "efi_pstore\n":
            self.look()
            for f in store.iterdir():
                f.unlink()
            name.write_text("(null)\n")
        self.said.append(on)

    def look(self):
        """What was deleted in the store is gone from the firmware."""
        self.firmware = {n: d for n, d in self.firmware.items() if (self.root / "sys/fs/pstore" / n).exists()}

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
    assert (s["open_ends"], s["state"], s["boot_id"], s["version"]) == (now, "open", NEW, "0.1.11") and s["kernel"] == os.uname().release
    assert pc.allow == words and not pc.store_on
    assert pc.session.stat().st_mode & 0o777 == 0o600 and (pc.root / "run/tgos-crash/allow").stat().st_mode & 0o777 == 0o644


def test_a_shutdown_ends_the_count(pc):
    pc.before("open", 2)
    pc.collect()
    assert pc.prog.main(["stop"]) == 0
    s = json.loads(pc.session.read_text())
    assert s["state"] == "stopping" and s["open_ends"] == 3
    pc.boot("33333333-3333-4333-8333-333333333333")
    pc.collect()
    assert pc.allow == "yes" and json.loads(pc.session.read_text())["open_ends"] == 0


@pytest.mark.parametrize("content", [b"", b"{", b"[]", b'{"state": "open"}', b'{"state": "open", "boot_id": "%s", "open_ends": -1}' % OLD.encode(),
                                     b'{"state": "open", "boot_id": "%s", "open_ends": true}' % OLD.encode(), b'{"state": 1, "boot_id": "x", "open_ends": 0}', b"[" * 5000, b"\xff\xfe"])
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


def test_a_shutdown_on_a_full_disk_does_not_look_like_a_sudden_end(pc):
    pc.collect()
    pc.mp.setattr(pc.prog.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
    assert pc.prog.main(["stop"]) == 0
    assert not pc.session.exists()


def test_a_note_about_an_earlier_start_is_not_closed_by_this_one(pc):
    pc.before("open")
    assert pc.prog.main(["stop"]) == 0
    assert json.loads(pc.session.read_text())["state"] == "open"


# --- somebody else's store -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cmdline, backend", [("quiet pstore.backend=ramoops", "ramoops"), ("quiet", "ramoops"), ("quiet", "erst"),
                                              ("efi_pstore.pstore_disable=0", "efi_pstore"), ("a pstore.kmsg_bytes=1", "(null)")])
def test_another_setup_of_the_store_is_left_alone(pc, cmdline, backend):
    (pc.root / "proc/cmdline").write_text(cmdline)
    (pc.root / "sys/module/pstore/parameters/backend").write_text(backend + "\n")
    pc.before("open")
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
    assert known == ["A part of the kernel used an address that points to nothing.",
                     "The error came up in the module amdgpu. That does not prove that it is the cause.", "Also at work at that moment: gpu_sched.",
                     "The PC had been running for about 2 hours, sleep not counted.", "TGOS 0.1.10 was running with kernel 7.3.9-ogc1.1.fc45.x86_64."]
    assert pc.files() == [f"{r['id']}{end}" for end in (".json", ".raw", ".txt")]
    modes = {f.suffix: f.stat().st_mode & 0o777 for f in (pc.root / "var/lib/tgos/problems").iterdir()}
    assert modes[".json"] == 0o644 and modes[".raw"] == 0o600 and modes[".txt"] in (0o640, 0o600)      # 0600 where the group wheel is missing
    assert pc.firmware == {} and not pc.store_on and pc.allow == "yes"


def test_records_that_cross_a_second_are_one_crash_in_the_right_order(pc):
    """A real dump of 22 records, part 1 to 19 with one second in their names, 20 to 22 with the next (the later name holds the older text)."""
    records = dump("split-panic.txt")
    assert len({n[17:27] for n in records}) == 2
    pc.before("open")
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
    pc.before("open")
    pc.crashed(dump("oopses.txt"))
    pc.collect()
    r = pc.report()
    assert r["title"] == "This PC stopped without being shut down" and r["crash"]["reason"] == "other" and not r["crash"]["panic"] and r["crash"]["notice"]
    assert "The system had reported 7 internal errors before that." in said(r)
    assert pc.text().count("BUG: unable to handle page fault") >= 7 and pc.firmware == {}


def test_the_last_of_whole_errors_says_the_reason(pc):
    pc.before("stopping")
    pc.crashed({n: d for n, d in dump("oopses.txt").items() if int(n[-3:]) <= 3})
    pc.collect()
    r = pc.report()
    assert r["crash"] == {"notice": False, "panic": False, "reason": "bad_address", "version": "0.1.10", "last_restart": False}
    assert r["title"] == "The system reported an internal error" and "shut down normally later" in r["summary"] and "Nothing needs to be done." in said(r)


@pytest.mark.parametrize("line, reason", [
    ("Attempted to kill init! exitcode=0x00000009", "init_died"), ("sysrq triggered crash", "asked_for"), ("Fatal machine check", "machine_check"),
    ("Fatal local machine check", "machine_check"), ("Timeout: Not all CPUs entered broadcast exception handler", "machine_check"),
    ("[Hardware Error]: Fatal hardware error!", "machine_check"), ("softlockup: hung tasks", "soft_lockup"), ("Hard LOCKUP", "hard_lockup"),
    ("System is deadlocked on memory", "out_of_memory"), ("Fatal exception in interrupt", "fatal_exception"), ("Aiee, killing interrupt handler!", "other")])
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
    assert r["crash"]["reason"] == "bad_address" and "module nvidia." in said(r)


def test_a_machine_check_names_the_hardware(pc):
    pc.before("open")
    pc.crashed(panic("0 mce: [Hardware Error]: CPU 3: Machine Check Exception: 5 Bank 5: bea0000000000108", "0 mce: [Hardware Error]: TSC 0 PPIN 2b0c1a2b3c4d5e6f ",
                     "0 Kernel panic - not syncing: Fatal machine check", FATAL[1]))
    pc.collect()
    r = pc.report()
    assert r["title"] == "The processor reported a hardware error" and "Switch overclocks off first." in said(r) and "page Updates" not in said(r)
    assert "Bank 5: bea0000000000108" in pc.text() and "2b0c1a2b3c4d5e6f" not in pc.text()


def test_the_third_end_in_a_row_says_that_the_next_crash_stops_the_pc(pc):
    pc.before("open", 2)
    pc.crashed(panic(*NULL, *FATAL))
    pc.collect()
    r = pc.report()
    assert r["crash"]["last_restart"] and "it will not restart by itself." in said(r)
    assert pc.allow == "no: 3 starts in a row ended without a shutdown" and pc.firmware == {}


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
    assert "Which version of TGOS was running is not known." in said(r) and "0.1.10" not in said(r)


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
    pc.before("open")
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
    pc.before("open")
    pc.mp.setattr(pc.prog, "MAX_FILES", 6)
    records = dump("oopses.txt")
    pc.crashed(records)
    pc.collect()
    left = {f.name for f in (pc.root / "sys/fs/pstore").iterdir()}
    assert left == set(sorted(records, key=lambda n: int(n[17:]), reverse=True)[6:]) and pc.store_on and pc.allow == "no: other records in the store"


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
            for end in ("json", "txt"):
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
    assert "A freeze, a power cut and a held power button look the same afterwards." in said(r)
    assert (pc.root / f"var/lib/tgos/problems/{r['id']}.txt").stat().st_mode & 0o777 == 0o644       # nothing in it is a secret


# --- text that a program wrote ---------------------------------------------------------------------------------------------------------------
def test_lines_that_a_program_put_into_the_log_name_no_driver_and_no_reason(pc):
    """Shown in QEMU (VIRTUAL): a user's program with line ends in its file name wrote a whole false error with "[nvidia_drm]" and "[nvidia]" and codes for
    the terminal into the kernel's log, once through a segmentation fault and once with an empty list of arguments. Then the PC was made to panic."""
    records = dump("forged.txt")
    raw = b"".join(records.values())
    assert b"Kernel panic - not syncing: Fatal exception \x1b[2J" in raw and b"[nvidia_drm]" in raw
    pc.before("open")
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
    ("4 Oops: made up", )])
def test_an_error_counts_only_with_the_kernels_own_level_and_time(pc, lines):
    pc.before("open")
    pc.crashed(panic(*lines, "0 Kernel panic - not syncing: sysrq triggered crash", FATAL[1]))
    pc.collect()
    assert pc.report()["crash"]["reason"] == "asked_for"


@pytest.mark.parametrize("name", ["evil_driver", "Amdgpu", "amd-gpu", "a" * 57])
def test_a_module_is_named_only_if_this_kernel_or_the_log_has_it(pc, name):
    pc.before("open")
    pc.crashed(panic(NULL[0], f"4 RIP: 0010:f+0x1c/0x40 [{name}]", "4 Call Trace:", f"4  g+0x1/0x2 [{name}]", *FATAL))
    pc.collect()
    assert name not in said(pc.report()) and pc.report()["crash"]["reason"] == "null_pointer"


def test_a_module_of_this_kernel_is_known_without_the_logs_list(pc):
    modules = pc.root / "usr/lib/modules" / os.uname().release
    modules.mkdir(parents=True)
    (modules / "modules.dep").write_text("kernel/drivers/net/wireless/realtek/rtw89/rtw89-8852ce.ko.xz: kernel/net/wireless/cfg80211.ko.xz\n")
    pc.before("open")
    pc.crashed(panic(NULL[0], "4 RIP: 0010:f+0x1c/0x40 [rtw89_8852ce]", *FATAL))
    pc.collect()
    assert "in the module rtw89_8852ce." in said(pc.report())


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
    ("4 BUG: scheduling while atomic: SecretGame.exe/4321/0x00000002", "SecretGame"), ("6 sd 0:0:0:0: [sda] Mounted at /run/media/anna/Backup", "Backup")]


@pytest.mark.parametrize("inside", [False, True], ids=["before the error", "inside it"])
@pytest.mark.parametrize("line, secret", PRIVATE, ids=[s for _, s in PRIVATE])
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
    for gone in ("Code:", "RSP:", "RAX:", "0x464314", "wlan0", "usb 1-2"):
        assert gone not in text, gone


def test_the_text_is_plain_ascii(pc):
    pc.before("open")
    pc.crashed(panic("6 amdgpu: \u202eabc \x1b[31m \x9b2J \x07 caf\u00e9", *NULL, *FATAL))
    pc.collect()
    data = next((pc.root / "var/lib/tgos/problems").glob("*.txt")).read_bytes()
    assert set(data) <= {10, *range(32, 127)} and b"amdgpu: " in data


def test_every_dump_is_hidden_from_other_users_first(pc):
    pc.before("open")
    pc.crashed(dump("forged.txt"))
    other = pc.root / "sys/firmware/efi/efivars/Boot0000-8be4df61-93ca-11d2-aa0d-00e098032b8c"
    other.write_bytes(b"x")
    other.chmod(0o644)
    seen = []
    pc.mp.setattr(pc.prog, "switch", lambda on: (seen.append([f.stat().st_mode & 0o777 for f in other.parent.glob("dump-type*")]), pc.switch(on)))
    pc.collect()
    assert seen[0] == [0o600] * 6 and other.stat().st_mode & 0o777 == 0o644


# --- the unit --------------------------------------------------------------------------------------------------------------------------------
def test_the_unit_is_bounded_and_may_write_only_its_own_folders():
    s = [x.strip() for x in UNIT.read_text().splitlines() if x.strip() and not x.startswith("#")]
    for line in ("Type=oneshot", "RemainAfterExit=yes", "TimeoutStartSec=20", "TimeoutStopSec=5", "TimeoutStopFailureMode=kill", "DefaultDependencies=no", "CapabilityBoundingSet=",
                 "ProtectSystem=strict", "ProtectKernelTunables=yes", "MemoryMax=256M", "StateDirectory=tgos/crash tgos/problems", "RuntimeDirectory=tgos-crash", "RuntimeDirectoryPreserve=yes",
                 "Before=systemd-pstore.service sysinit.target shutdown.target", "Conflicts=shutdown.target", "RequiresMountsFor=/var/lib/tgos", "NoNewPrivileges=yes", "PrivateNetwork=yes",
                 "ReadWritePaths=-/sys/module/efi_pstore/parameters -/sys/fs/pstore -/sys/firmware/efi/efivars"):
        assert line in s, line
    assert not any(x.startswith(("PrivateTmp=", "PrivateDevices=")) for x in s)       # an ordering cycle this early
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-crash-report.service /usr/lib/systemd/system/sysinit.target.wants/tgos-crash-report.service" in build


def test_other_words_are_refused(pc, capsys):
    assert pc.prog.main([]) == 2 and pc.prog.main(["collect", "now"]) == 2 and not (pc.root / "run/tgos-crash/allow").exists()


def test_the_program_uses_only_pythons_own_library():
    import ast
    names = {n.names[0].name.split(".")[0] if isinstance(n, ast.Import) else n.module.split(".")[0]
             for n in ast.walk(ast.parse(PROGRAM.read_text())) if isinstance(n, (ast.Import, ast.ImportFrom))}
    assert names <= set(sys.stdlib_module_names) and PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n") and os.access(PROGRAM, os.X_OK)
