"""The desktop's share of the graphics card's memory (KI-245, D-206).

image/files/usr/libexec/tgos/tgos-desktop-vram runs once per login as the user unit tgos-desktop-vram.service. These tests run it on made-up
control groups. What the share does on a full card was measured with bench/vramfull.py (E-444); how the unit behaves at logins and logouts was
tried on the image's own systemd (evidence/fixes/vram-full/service/).
"""
import configparser
import importlib.machinery
import importlib.util
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-desktop-vram"
UNIT = ROOT / "image/files/usr/lib/systemd/user/tgos-desktop-vram.service"
BUILD = ROOT / "image/build/build.sh"
CARD, SECOND, SIZE = "drm/0000:03:00.0/vram", "drm/0000:7a:00.0/vram", 17095983104
MANAGER = "user.slice/user-1000.slice/user@1000.service"


@pytest.fixture
def pc(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("tgos_desktop_vram", str(PROGRAM))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_desktop_vram", loader))
    monkeypatch.setattr("sys.dont_write_bytecode", True)
    loader.exec_module(m)
    assert m.CGROUP == Path("/sys/fs/cgroup") and m.OWN == Path("/proc/self/cgroup")               # the real places, before they are replaced
    (tmp_path / "run").mkdir()
    monkeypatch.setenv("RUNTIME_DIRECTORY", str(tmp_path / "run"))
    m.base = tmp_path / MANAGER
    for name in ("app.slice", "session.slice"):
        (m.base / name).mkdir(parents=True)
    (tmp_path / "own").write_text(f"0::/{MANAGER}/app.slice/tgos-desktop-vram.service\n")
    (tmp_path / "dmem.capacity").write_text(f"{CARD} {SIZE}\n")
    (m.base / "app.slice/dmem.low").write_text(f"{CARD} {SIZE}\n")
    m.low = m.base / "session.slice/dmem.low"
    m.low.write_text(f"{CARD} 0\n")
    m.slept = []
    monkeypatch.setattr(m, "CGROUP", tmp_path)
    monkeypatch.setattr(m, "OWN", tmp_path / "own")
    monkeypatch.setattr(m.time, "monotonic", lambda: float(len(m.slept)))

    def sleep(seconds):
        m.slept.append(seconds)
        assert len(m.slept) < 200, "it waits for ever"
    monkeypatch.setattr(m.time, "sleep", sleep)
    return m


def run(m, what="start"):
    return m.main(["tgos-desktop-vram", what])


def test_the_desktop_gets_the_whole_card_like_the_games_and_loses_it_at_the_end(pc, capsys):
    assert run(pc) == 0 and pc.amounts(pc.low) == {CARD: SIZE} and not pc.slept
    assert "as protected as the games' memory" in capsys.readouterr().out
    assert run(pc, "stop") == 0 and pc.amounts(pc.low) == {CARD: 0}
    assert pc.amounts(pc.base / "app.slice/dmem.low") == {CARD: SIZE}                              # the boost's own setting stays


def test_it_waits_for_the_boost(pc, monkeypatch):
    low = pc.base / "app.slice/dmem.low"
    low.write_text(f"{CARD} 0\n")
    pc.low.unlink()                                                                               # the kernel makes the file when the boost turns the controller on

    def sleep(s):
        pc.slept.append(s)
        if len(pc.slept) == 5:
            low.write_text(f"{CARD} {SIZE}\n")
        if len(pc.slept) == 7:
            pc.low.write_text(f"{CARD} 0\n")
    monkeypatch.setattr(pc.time, "sleep", sleep)
    assert run(pc) == 0 and pc.slept == [1] * 7 and pc.amounts(pc.low) == {CARD: SIZE}


def test_without_the_boost_nothing_is_changed(pc, capsys):
    (pc.base / "app.slice/dmem.low").write_text(f"{CARD} 0\n")
    assert run(pc) == 0 and pc.amounts(pc.low) == {CARD: 0} and 55 <= len(pc.slept) <= 65
    assert "Nothing changed" in capsys.readouterr().out and not (pc.CGROUP / "run/cards").exists()


@pytest.mark.parametrize("capacity", [None, ""])
def test_a_pc_whose_card_the_kernel_does_not_list_ends_at_once(pc, capsys, capacity):
    path = pc.CGROUP / "dmem.capacity"
    path.unlink() if capacity is None else path.write_text(capacity)
    assert run(pc) == 0 and not pc.slept and "Nothing to do" in capsys.readouterr().out
    assert run(pc, "stop") == 0 and pc.amounts(pc.low) == {CARD: 0}


@pytest.mark.parametrize("value", ["1073741824", "max", str(SIZE)])                                # SIZE: what a later version of the boost might write
def test_a_value_that_somebody_else_has_set_is_left_alone(pc, capsys, value):
    pc.low.write_text(f"{CARD} {value}\n")
    assert run(pc) == 0 and pc.low.read_text() == f"{CARD} {value}\n" and "protected already" in capsys.readouterr().out
    assert run(pc, "stop") == 0 and pc.low.read_text() == f"{CARD} {value}\n"


def test_the_boost_may_write_max(pc):
    (pc.base / "app.slice/dmem.low").write_text(f"{CARD} max\n")
    assert run(pc) == 0 and not pc.slept and pc.amounts(pc.low) == {CARD: SIZE}


class TwoCards:
    """dmem.low as the kernel keeps it: a write changes the line of one card."""

    def __init__(self, m, monkeypatch, refuses=None):
        (m.CGROUP / "dmem.capacity").write_text(f"{CARD} {SIZE}\n{SECOND} 536870912\n")
        self.values, real = {CARD: 0, SECOND: 0}, m.amounts
        self.refuses = refuses

        def write_text(path, text):
            card, value = text.split()
            if card == self.refuses:
                raise PermissionError(13, "Permission denied")
            self.values[card] = int(value)
        monkeypatch.setattr(m, "amounts", lambda path: dict(self.values) if path == m.low else real(path))
        monkeypatch.setattr(type(m.low), "write_text", write_text)


def test_each_card_gets_its_own_size_and_goes_back(pc, monkeypatch):
    two = TwoCards(pc, monkeypatch)
    (pc.base / "app.slice/dmem.low").open("w").write(f"{CARD} 0\n{SECOND} 536870912\n")            # one protected card is enough to begin
    assert run(pc) == 0 and two.values == {CARD: SIZE, SECOND: 536870912}
    assert run(pc, "stop") == 0 and two.values == {CARD: 0, SECOND: 0}


def test_a_start_that_fails_half_way_is_undone(pc, monkeypatch):
    two = TwoCards(pc, monkeypatch, refuses=SECOND)
    with pytest.raises(SystemExit, match="cannot set .*7a:00.0.*Permission denied"):
        run(pc)
    assert two.values == {CARD: SIZE, SECOND: 0}
    assert run(pc, "stop") == 0 and two.values == {CARD: 0, SECOND: 0}                             # ExecStopPost= runs after a failed start too


def test_a_value_that_was_changed_during_the_session_stays(pc):
    assert run(pc) == 0
    pc.low.write_text(f"{CARD} 1073741824\n")
    assert run(pc, "stop") == 0 and pc.amounts(pc.low) == {CARD: 1073741824}


def test_a_line_that_it_does_not_know_is_passed_over(pc):
    pc.low.write_text(f"something\n{CARD} 0\n{SECOND} many\n")
    assert run(pc) == 0 and pc.amounts(pc.low) == {CARD: SIZE}


def test_a_value_that_the_kernel_does_not_take_is_an_error(pc, monkeypatch):
    monkeypatch.setattr(pc, "amounts", lambda path, real=pc.amounts: {CARD: 0} if path == pc.low else real(path))
    with pytest.raises(SystemExit, match="did not take"):
        run(pc)


def test_it_needs_a_user_manager_and_a_known_word(pc, capsys):
    assert pc.main(["tgos-desktop-vram"]) == 2 and pc.main(["tgos-desktop-vram", "both"]) == 2
    pc.OWN.write_text("0::/system.slice/something.service\n")
    with pytest.raises(SystemExit, match="not started by a user's systemd"):
        run(pc)


def test_without_its_unit_it_changes_nothing(pc, monkeypatch):
    monkeypatch.delenv("RUNTIME_DIRECTORY")
    with pytest.raises(SystemExit, match="not started by its unit"):
        run(pc)
    assert pc.amounts(pc.low) == {CARD: 0}


def test_the_unit_says_exactly_this():
    """Every line counts here: ProtectControlGroups= would make the program useless, another After= could make a cycle."""
    u = configparser.ConfigParser(strict=True, interpolation=None, comment_prefixes=("#",))
    u.optionxform = str
    u.read(UNIT)
    assert {name: dict(u[name]) for name in u.sections()} == {
        "Unit": {"Description": "TGOS: protect the desktop's memory on a full graphics card", "Documentation": "file:///usr/share/doc/tgos/image-README.md",
                 "PartOf": "graphical-session.target", "After": "graphical-session.target dmemcg-booster-user.service"},
        "Service": {"Type": "oneshot", "RemainAfterExit": "yes", "RuntimeDirectory": "tgos-desktop-vram",
                    "ExecStart": "/usr/libexec/tgos/tgos-desktop-vram start", "ExecStopPost": "/usr/libexec/tgos/tgos-desktop-vram stop",
                    "SuccessExitStatus": "SIGTERM", "TimeoutStartSec": "90"}}                       # more than the 60 s that the program waits


def test_the_build_links_and_checks_it():
    lines = BUILD.read_text().splitlines()
    assert "ln -sfn ../tgos-desktop-vram.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-desktop-vram.service" in lines
    at = next(i for i, x in enumerate(lines) if x.startswith("for f in ") and "/usr/libexec/tgos/tgos-desktop-vram" in x.rstrip("; do").split())
    assert "python3 -I -c 'import ast" in lines[at + 1]


def test_the_program_can_be_started():
    assert PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n") and PROGRAM.stat().st_mode & stat.S_IXUSR
    assert "`systemctl --user stop tgos-desktop-vram.service`, then `systemctl --user mask" in PROGRAM.read_text()       # not mask --now
