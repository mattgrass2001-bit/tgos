"""The desktop's share of the graphics card's memory (KI-245, D-206).

image/files/usr/libexec/tgos/tgos-desktop-vram runs once per login as the user unit tgos-desktop-vram.service. These tests run it on made-up
control groups; what the share does on a full card was measured with bench/vramfull.py (E-444).
"""
import configparser
import importlib.machinery
import importlib.util
import re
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
    monkeypatch.setattr(m.time, "sleep", m.slept.append)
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
    assert run(pc) == 0 and len(pc.slept) == 7 and pc.amounts(pc.low) == {CARD: SIZE}


def test_without_the_boost_nothing_is_changed(pc, capsys):
    (pc.base / "app.slice/dmem.low").write_text(f"{CARD} 0\n")
    assert run(pc) == 0 and pc.amounts(pc.low) == {CARD: 0} and 55 <= len(pc.slept) <= 65
    assert "Nothing changed" in capsys.readouterr().out


@pytest.mark.parametrize("capacity", [None, ""])
def test_a_pc_whose_card_the_kernel_does_not_list_ends_at_once(pc, capsys, capacity):
    path = pc.CGROUP / "dmem.capacity"
    path.unlink() if capacity is None else path.write_text(capacity)
    assert run(pc) == 0 and not pc.slept and "Nothing to do" in capsys.readouterr().out
    assert run(pc, "stop") == 0 and pc.amounts(pc.low) == {CARD: 0}


@pytest.mark.parametrize("value", ["1073741824", "max"])
def test_a_value_that_somebody_else_has_set_is_left_alone(pc, capsys, value):
    pc.low.write_text(f"{CARD} {value}\n")
    assert run(pc) == 0 and pc.low.read_text() == f"{CARD} {value}\n" and "protected already" in capsys.readouterr().out
    assert run(pc, "stop") == 0 and pc.low.read_text() == f"{CARD} {value}\n"


def test_the_boost_may_write_max(pc):
    (pc.base / "app.slice/dmem.low").write_text(f"{CARD} max\n")
    assert run(pc) == 0 and not pc.slept and pc.amounts(pc.low) == {CARD: SIZE}


def test_each_card_gets_its_own_size(pc, monkeypatch):
    (pc.CGROUP / "dmem.capacity").write_text(f"{CARD} {SIZE}\n{SECOND} 536870912\n")
    said = []
    monkeypatch.setattr(pc, "write", lambda low, card, value: said.append((low, card, value)))
    assert run(pc) == 0 and said == [(pc.low, CARD, SIZE), (pc.low, SECOND, 536870912)]


def test_a_value_that_the_kernel_does_not_take_is_an_error(pc, monkeypatch):
    monkeypatch.setattr(pc, "amounts", lambda path, real=pc.amounts: {CARD: 0} if path == pc.low else real(path))
    with pytest.raises(SystemExit, match="did not take"):
        run(pc)


def test_it_needs_a_user_manager_and_a_known_word(pc, capsys):
    assert pc.main(["tgos-desktop-vram"]) == 2 and pc.main(["tgos-desktop-vram", "both"]) == 2
    pc.OWN.write_text("0::/system.slice/something.service\n")
    with pytest.raises(SystemExit, match="not started by a user's systemd"):
        run(pc)


def test_the_unit_and_the_build():
    u = configparser.ConfigParser(strict=False, interpolation=None, comment_prefixes=("#",))
    u.optionxform = str
    u.read(UNIT)
    assert u["Service"]["ExecStart"] == "/usr/libexec/tgos/tgos-desktop-vram start" and u["Service"]["ExecStop"] == "/usr/libexec/tgos/tgos-desktop-vram stop"
    assert u["Service"]["Type"] == "oneshot" and u["Service"]["RemainAfterExit"] == "yes" and int(u["Service"]["TimeoutStartSec"]) > 60
    assert u["Unit"]["PartOf"] == "graphical-session.target" and "dmemcg-booster-user.service" in u["Unit"]["After"].split()
    assert "Install" not in u                                                                     # static: linked by build.sh, masked by a user who does not want it
    text = BUILD.read_text()
    assert "ln -sfn ../tgos-desktop-vram.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-desktop-vram.service" in text
    assert re.search(r"for f in [^;]*tgos-desktop-vram[^;]*; do\n\s+python3 -I -c 'import ast", text)
