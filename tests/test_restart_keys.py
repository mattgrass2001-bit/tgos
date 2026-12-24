"""The keys that restart a PC with a dead screen: tgos-restart-keys.service (E-581, D-290). That the kernel does it is shown by lab/cloud/crash-lab.sh keys and lab/edge-cases.py (VIRTUAL)."""
from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path

import pytest

from tgos import graphics

REPO = Path(__file__).resolve().parents[1]
UNIT = REPO / "image/files/usr/lib/systemd/system/tgos-restart-keys.service"
PARAMETERS = "/sys/module/sysrq/parameters"


def run_unit(folder: Path) -> int:
    """The unit's own command, on a folder in place of the kernel's."""
    line = re.search(r"^ExecStart=(.*)$", UNIT.read_text(), re.M)[1]
    assert line.count(PARAMETERS) == 1
    argv = shlex.split(line.replace(PARAMETERS, str(folder)))
    assert argv[0] == "/usr/bin/bash" and "%" not in line and "$$" not in line and not re.search(r"\$\{?[A-Za-z]", line)          # nothing that systemd would replace
    return subprocess.run(argv, timeout=20).returncode


@pytest.mark.parametrize("before,want", [("", ("29,56,111\n", "5000\n")), ("29,56,111\n", ("29,56,111\n", "0\n")), ("1,2\n", ("1,2\n", "0\n"))])
def test_the_keys_are_written_once(tmp_path, before, want):
    """A second write would leave the kernel waiting for six keys, so keys that are there, TGOS's or somebody's own, stay."""
    (tmp_path / "reset_seq").write_text(before)
    (tmp_path / "sysrq_downtime_ms").write_text("0\n")
    assert run_unit(tmp_path) == 0
    assert ((tmp_path / "reset_seq").read_text(), (tmp_path / "sysrq_downtime_ms").read_text()) == want


def test_without_the_time_no_keys_are_set(tmp_path):
    """With keys and no time to hold them, one short press would restart the PC."""
    (tmp_path / "reset_seq").write_text("")
    (tmp_path / "sysrq_downtime_ms").mkdir()
    assert run_unit(tmp_path) != 0 and (tmp_path / "reset_seq").read_text() == ""


def test_the_unit_and_the_build():
    text = UNIT.read_text()
    lines = set(text.splitlines())
    assert {"DefaultDependencies=no", "Before=sysinit.target", "Type=oneshot", "RemainAfterExit=yes", f"ConditionPathExists={PARAMETERS}/reset_seq", f"ReadWritePaths={PARAMETERS}"} <= lines
    build = (REPO / "image/build/build.sh").read_text()
    assert re.search(r"^ln -sfn \.\./tgos-restart-keys\.service /usr/lib/systemd/system/sysinit\.target\.wants/tgos-restart-keys\.service$", build, re.M) and re.search(r"^grep -qxF CONFIG_MAGIC_SYSRQ=y ", build, re.M)
    others = [p for p in (REPO / "image").rglob("*") if p.is_file() and p != UNIT and b"module/sysrq" in p.read_bytes()]
    assert not others                                            # one writer


def test_keys_that_are_held_on_do_not_cut_the_restart_short():
    """E-738: when the desktop has ended, the held keys reach systemd as Ctrl+Alt+Del, many times a second, and by its own setting it then forces the restart."""
    ours = REPO / "image/files/usr/lib/systemd/system.conf.d/90-tgos-restart-keys.conf"
    acting = [line for line in ours.read_text().splitlines() if line and line[0] not in "#;"]
    assert ours.read_bytes().isascii() and acting == ["[Manager]", "CtrlAltDelBurstAction=none"]
    others = [p for p in (REPO / "image").rglob("*") if p != ours and (p.name == ours.name or p.is_file() and b"CtrlAltDelBurstAction=" in p.read_bytes().replace(b"`CtrlAltDelBurstAction=none`", b""))]
    assert not others                                            # a file of the same name in /etc would win, a link to nothing too, and so would a later name or a line of the build


def test_the_same_keys_are_named_everywhere():
    """What a person is told is what the unit sets: left Ctrl (29), left Alt (56) and Delete (111) in include/uapi/linux/input-event-codes.h, for five seconds."""
    assert "5000" in UNIT.read_text() and "five seconds" in graphics.KEYS and all(k in graphics.KEYS for k in ("left Ctrl", "left Alt", "Delete"))
    for doc in ("docs/when-something-goes-wrong.md", "docs/install-and-recovery.md"):
        text = " ".join((REPO / doc).read_text(encoding="utf-8").split())
        assert re.search(r"left \*{0,2}Ctrl\*{0,2}[^.]{0,60}left \*{0,2}Alt\*{0,2}[^.]{0,60}Del[^.]{0,80}five seconds", text), doc
