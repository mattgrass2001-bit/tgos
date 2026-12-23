"""With a full disk the journal of a start stays in memory (KI-235, D-198).

image/files/usr/libexec/tgos/tgos-journal-room says before systemd-journal-flush.service whether there is room. What happens without it, and with it, on a
whole PC is VIRTUAL: the-login-screen-on-a-full-disk in lab/edge-cases.py (E-424, E-426).
"""
import configparser
import re
import shlex
import subprocess
from pathlib import Path

import pytest

FILES = Path(__file__).resolve().parents[1] / "image/files"
PROGRAM = FILES / "usr/libexec/tgos/tgos-journal-room"
SKIP = 75
MB = 1024                                                  # df answers in KB
UNIT = "[Unit]\nDescription=Flush Journal to Persistent Storage\n[Service]\nExecStart=journalctl --flush\nExecStop=journalctl --smart-relinquish-var\nType=oneshot\n"


def ask(tmp_path, kind: str, df: str, *folder: str) -> subprocess.CompletedProcess:
    """The program with stand-ins for `stat` and `df` that answer only the question that it has to ask, about the folder that it has to ask for."""
    about = folder[0] if folder else "/var/log/journal"
    for name, question, answer in (("stat", f"-f -c %T -- {about}", f"echo '{kind}' | grep ."), ("df", f"--output=avail -k -- {about}", df)):
        (tmp_path / name).write_text(f"#!/bin/sh\n[ \"$*\" = '{question}' ] || {{ echo \"{name} was asked: $*\" >>{tmp_path}/wrong; exit 1; }}\n{answer}\n")
        (tmp_path / name).chmod(0o755)
    r = subprocess.run([PROGRAM, *folder], capture_output=True, text=True, env={"PATH": f"{tmp_path}:/usr/bin:/bin"}, timeout=20)
    assert r.stderr == "" and not (tmp_path / "wrong").exists(), (r.stderr, (tmp_path / "wrong").read_text())
    return r


@pytest.mark.parametrize("folder", [(), ("/another/place",)], ids=["journal", "named"])
@pytest.mark.parametrize("kind, df, moves", [
    ("btrfs", "echo Avail; echo 0", False), ("btrfs", f"echo Avail; echo ' {63 * MB}'", False), ("btrfs", f"echo Avail; echo {64 * MB}", True),
    ("btrfs", f"echo Avail; echo {900000 * MB}", True), ("ext2/ext3", "echo Avail; echo 0", True),
    ("btrfs", "exit 1", True), ("btrfs", "echo Avail; echo -", True), ("", "echo Avail; echo 0", True)],
    ids=["no-block", "a-little-short", "just-room", "room", "another-file-system", "df-fails", "df-cannot-say", "no-folder"])
def test_the_journal_goes_to_the_disk_only_with_room(kind, df, moves, folder, tmp_path):
    r = ask(tmp_path, kind, df, *folder)
    assert r.returncode == (0 if moves else SKIP)
    said = r"<4>The disk is full \((0|63) MB are free\): the system's log of this start stays in memory .* run: sudo systemctl start systemd-journal-flush\n"
    assert r.stdout == "" if moves else re.fullmatch(said, r.stdout)


def test_the_real_programs_can_say_it():
    """`stat` and `df` of this machine: whatever file system this is, the answer is one of the two, without a word on stderr."""
    r = subprocess.run([PROGRAM, "/"], capture_output=True, text=True, timeout=20)
    assert r.stderr == "" and r.returncode in (0, SKIP)
    assert subprocess.run([PROGRAM, "/no/such/folder"], capture_output=True, text=True, timeout=20).returncode == 0


@pytest.mark.parametrize("program, moves", [("exit 0", True), (f"exit {SKIP}", False), ("exit 1", True), ("exit 127", True), ("kill -9 $$", True), (None, True)],
                         ids=["room", "no-room", "breaks", "misses-a-tool", "killed", "is-missing"])
def test_only_its_own_answer_keeps_the_journal_off_the_disk(program, moves, tmp_path):
    """The unit's own line. A program that cannot run must not cost every PC its log on the disk."""
    unit = configparser.ConfigParser(strict=True)
    unit.optionxform = str
    unit.read_string((FILES / "usr/lib/systemd/system/systemd-journal-flush.service.d/20-tgos-room.conf").read_text())
    assert unit.sections() == ["Service"] and list(unit["Service"]) == ["ExecCondition"]
    command = shlex.split(unit["Service"]["ExecCondition"].replace("$$", "$"))
    assert command[0] == "/usr/bin/bash" and command[-1].startswith("/usr/libexec/tgos/tgos-journal-room;")
    if program:
        (tmp_path / "program").write_text(f"#!/bin/sh\n{program}\n")
        (tmp_path / "program").chmod(0o755)
    command[-1] = command[-1].replace("/usr/libexec/tgos/tgos-journal-room", str(tmp_path / "program"))
    assert (subprocess.run(["bash", *command[1:]], capture_output=True, timeout=20).returncode == 0) == moves


@pytest.mark.parametrize("unit, builds", [
    (UNIT, True), (UNIT.replace("ExecStop=", "ExecStartPost=mkdir /x\nExecStop="), False), (UNIT.replace("--flush", "--flush --rotate"), False),
    (UNIT.replace("ExecStop=journalctl --smart-relinquish-var\n", ""), False), (None, False)],
    ids=["as-it-is", "does-more", "does-something-else", "does-less", "is-gone"])
def test_the_build_stops_when_the_unit_is_another_one(unit, builds, tmp_path):
    lines = (FILES.parent / "build/build.sh").read_text().splitlines()
    at = lines.index("u=/usr/lib/systemd/system/systemd-journal-flush.service")
    assert lines[at - 1].startswith("bash -n /usr/libexec/tgos/tgos-journal-room;")
    if unit:
        (tmp_path / "unit").write_text(unit)
    check = "\n".join(["set -euo pipefail", f"u={tmp_path / 'unit'}", lines[at + 1], "echo built"])
    r = subprocess.run(["bash", "-c", check], capture_output=True, text=True, timeout=20)
    assert (r.returncode, r.stdout) == ((0, "built\n") if builds else (1, "")) and ("no longer only moves the journal to the disk" in r.stderr) != builds
