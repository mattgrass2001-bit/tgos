"""While a game runs, no other app can take the memory that the game needs (KI-325, D-280).

image/files/usr/libexec/tgos/tgos-game-room is run here on made-up control groups. What it does for a game in a real shortage was measured in VMs with the image's kernel, and how its unit starts and
ends was tried on the image's own systemd (evidence/fixes/memory-shortage/README.md).
"""
import configparser
import importlib.machinery
import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ROOT / "image/files/usr/lib/systemd/user"
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-game-room"
APPS = "user.slice/user-1000.slice/user@1000.service/app.slice"
GIB, MIB = 1 << 30, 1 << 20
GAME, HOG, BROWSER = "app-steam-app236390-4711.scope", "app-hog-1.scope", "app-org.mozilla.firefox@1f.service"


class Pc:
    """32 GiB of memory. An app's memory.current and what is free are set by the tests; a write to memory.high takes the memory away at once, as the kernel's does when it can."""

    def __init__(self, tmp, m):
        self.m, self.apps, self.run, self.total, self.free = m, tmp / APPS, tmp / "run", 32 * GIB, 20 * GIB
        self.apps.mkdir(parents=True); self.run.mkdir()
        self.info = tmp / "meminfo"
        self.group("tgos-game-room.service", 12 * MIB)
        (tmp / "own").write_text(f"1:name=systemd:/x\n0::/{APPS}/tgos-game-room.service\n")
        self.available(self.free)
        self.clock, self.rounds = 0.0, []

    def group(self, name, has, high="max", swap="max", populated=1):
        g = self.apps / name
        g.mkdir(exist_ok=True)
        for file, value in (("memory.current", has), ("memory.high", high), ("memory.swap.max", swap), ("cgroup.events", f"populated {populated}\nfrozen 0")):
            (g / file).write_text(f"{value}\n")
        return g

    def available(self, n):
        self.free = n
        self.info.write_text(f"MemTotal: {self.total >> 10} kB\nMemFree: 5 kB\nMemAvailable: {n >> 10} kB\nSwapTotal: {16 << 20} kB\nHugePages_Total:       0\n")

    def room(self):
        return self.m.Room(self.apps, self.m.note())

    def high(self, name):
        text = (self.apps / name / "memory.high").read_text().strip()
        return text if text == "max" else int(text)

    def swap(self, name):
        return (self.apps / name / "memory.swap.max").read_text().strip()


@pytest.fixture
def pc(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("tgos_game_room", str(PROGRAM))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_game_room", loader))
    monkeypatch.setattr("sys.dont_write_bytecode", True)
    loader.exec_module(m)
    assert (m.CGROUP, m.OWN, m.MEMINFO) == (Path("/sys/fs/cgroup"), Path("/proc/self/cgroup"), Path("/proc/meminfo"))             # the real places, before they are replaced
    pc = Pc(tmp_path, m)
    monkeypatch.setattr(m, "CGROUP", tmp_path); monkeypatch.setattr(m, "OWN", tmp_path / "own"); monkeypatch.setattr(m, "MEMINFO", pc.info)
    monkeypatch.setenv("RUNTIME_DIRECTORY", str(pc.run))
    monkeypatch.setattr(m.time, "monotonic", lambda: pc.clock)

    def sleep(seconds):
        pc.clock += seconds
        assert pc.clock < 1000, "it does not end"
        if pc.rounds:
            pc.rounds.pop(0)()
    monkeypatch.setattr(m.time, "sleep", sleep)
    return pc


def test_an_app_may_have_what_is_free_beyond_the_reserve(pc):
    pc.group(GAME, 6 * GIB); pc.group(HOG, 3 * GIB); pc.group(BROWSER, 5 * GIB)
    assert pc.room().look() is False                                                                                              # 16 GiB beyond the reserve of 4
    assert pc.high(HOG) == 19 * GIB and pc.high(BROWSER) == 21 * GIB and pc.high(GAME) == "max"
    assert pc.swap(HOG) == str(8 * GIB) and pc.swap(GAME) == "max"                                                                # half of the swap


def test_the_limit_of_an_app_that_grows_stays_where_it_was(pc):
    """What the app takes is what is free less: the kernel holds it at the same place between two looks and after them."""
    pc.group(GAME, 6 * GIB); pc.group(HOG, 3 * GIB)
    room = pc.room(); room.look()
    before = pc.high(HOG)
    for has in (8, 13, 18):
        (pc.apps / HOG / "memory.current").write_text(str(has * GIB)); pc.available((23 - has) * GIB)
        room.look()
        assert pc.high(HOG) == before == 19 * GIB
    assert room.look() is True                                                                                                    # near the reserve it looks twice as often


def test_when_the_game_needs_more_the_largest_app_gives_it_back_in_steps(pc, capsys):
    pc.group(GAME, 6 * GIB); pc.group(HOG, 15 * GIB); pc.group(BROWSER, 5 * GIB)
    room = pc.room()
    pc.available(4 * GIB - 300 * MIB); room.look()
    assert pc.high(HOG) == 15 * GIB - 300 * MIB and pc.high(BROWSER) == 5 * GIB                                                   # no more for the other, but nothing back either
    pc.available(1 * GIB); room.look()
    assert pc.high(HOG) == 14 * GIB                                                                                               # not 3 GiB at once
    said = capsys.readouterr().out
    assert said.count(HOG) == 1 and "has 15360 MiB and may not have more while a game runs" in said


def test_every_app_keeps_an_eighth_of_the_memory(pc):
    pc.group(GAME, 6 * GIB); pc.group(HOG, 4 * GIB + 10 * MIB); pc.group(BROWSER, 1 * GIB)
    pc.available(50 * MIB); pc.room().look()
    assert pc.high(HOG) == pc.high(BROWSER) == 4 * GIB


@pytest.mark.parametrize("total, reserve", [(8, 1024), (16, 2048), (32, 4096), (96, 4096)])
def test_the_reserve_is_an_eighth_and_4_gib_at_most(pc, total, reserve):
    pc.total = total * GIB; pc.available(5 * GIB)
    assert pc.room().reserve == reserve * MIB


@pytest.mark.parametrize("name", ["app-steam@autostart.service", "app-steam-812.scope", "app-steam-app570-3.scope", "app-flatpak-com.valvesoftware.Steam-9.scope", "app-net.lutris.Lutris@4d.service",
                                  r"app-flatpak-io.github.Faugus.faugus\x2dlauncher-99.scope", "app-heroic-2.scope", "app-com.heroicgameslauncher.hgl@5.service", "tgos-game-room.service"])
def test_games_steam_and_launchers_have_no_limit(pc, name):
    pc.group(name, 9 * GIB); pc.available(1 * GIB); pc.room().look()
    assert pc.high(name) == "max" and pc.swap(name) == "max"


@pytest.mark.parametrize("name", ["app-steamtinkerlaunch-1.scope", "app-org.example.steam-1.scope", "run-u5.scope", "app-dbus.slice", "app-heroicx@1.service"])
def test_what_only_sounds_like_one_has_a_limit(pc, name):
    pc.group(name, 9 * GIB); pc.available(1 * GIB); pc.room().look()
    assert pc.high(name) == 8 * GIB


def test_somebody_elses_limit_is_left_alone(pc):
    pc.group(HOG, 9 * GIB, high=10 * GIB); pc.group(BROWSER, 9 * GIB, swap=0)
    room = pc.room(); pc.available(1 * GIB); room.look(); room.look()
    assert pc.high(HOG) == 10 * GIB and pc.high(BROWSER) == "max" and pc.swap(BROWSER) == "0"
    pc.m.off()
    assert pc.high(HOG) == 10 * GIB and pc.swap(BROWSER) == "0"


def test_a_pc_without_swap(pc):
    pc.group(HOG, 9 * GIB)
    pc.info.write_text(re.sub("SwapTotal.*", "SwapTotal: 0 kB", pc.info.read_text()))
    pc.room().look()
    assert pc.swap(HOG) == "max" and pc.high(HOG) == 25 * GIB                                                                     # not 0: swap that is added later may be used


def test_an_app_that_ends_and_comes_again_is_a_new_one(pc):
    g = pc.group(HOG, 9 * GIB)
    room = pc.room(); room.look()
    for file in g.iterdir():
        file.unlink()
    room.look(); g.rmdir(); room.look()
    pc.group(HOG, 9 * GIB); room.look()
    assert pc.high(HOG) == 25 * GIB and pc.swap(HOG) == str(8 * GIB)


def test_a_limit_that_systemd_has_taken_away_comes_back(pc):
    pc.group(HOG, 9 * GIB)
    room = pc.room(); room.look(); (pc.apps / HOG / "memory.high").write_text("max\n"); room.look()
    assert pc.high(HOG) == 25 * GIB


def test_it_ends_ten_seconds_after_the_last_game_and_takes_the_limits_away(pc):
    pc.group(GAME, 6 * GIB); pc.group("app-steam-app570-12.scope", 1 * GIB); pc.group(HOG, 9 * GIB)
    end = lambda name: lambda: pc.group(name, 0, populated=0)                                                                     # noqa: E731  (the empty group can stay)
    pc.rounds = [lambda: None] * 10 + [end(GAME)] + [lambda: None] * 10 + [end("app-steam-app570-12.scope")]
    assert pc.m.main(["", "on"]) == 0
    assert pc.clock == 21 * 2 + 10 and pc.high(HOG) == 25 * GIB                                                                   # the last look that saw it, and ten seconds
    assert pc.m.main(["", "off"]) == 0 and pc.high(HOG) == "max" and pc.swap(HOG) == "max"


def test_a_game_whose_group_comes_a_moment_later_is_seen(pc):
    pc.rounds = [lambda: None] * 3 + [lambda: pc.group(GAME, 1 * GIB)] + [lambda: None] * 30 + [lambda: pc.group(GAME, 0, populated=0)]
    assert pc.m.main(["", "on"]) == 0 and pc.clock > 70


def test_only_a_game_of_steams_counts(pc):
    pc.group("app-steam@autostart.service", 1 * GIB); pc.group("app-steam-812.scope", 1 * GIB); pc.group("app-net.lutris.Lutris@4d.service", 1 * GIB)
    assert pc.m.main(["", "on"]) == 0 and pc.clock <= 12


def test_the_end_works_without_a_beginning_and_with_apps_that_are_gone(pc):
    assert pc.m.main(["", "off"]) == 0
    (pc.run / "limited").write_text("app-gone-1.scope\n")
    assert pc.m.main(["", "off"]) == 0


def test_without_its_unit_or_with_another_word_it_does_nothing(pc, tmp_path, monkeypatch):
    assert pc.m.main([""]) == 2 and pc.m.main(["", "both"]) == 2
    for own in ("0::/user.slice/user-1000.slice/session-2.scope\n", "0::/system.slice/tgos-game-room.service\n"):
        (tmp_path / "own").write_text(own)
        with pytest.raises(SystemExit, match="not started by its unit"):
            pc.m.main(["", "on"])
    monkeypatch.delenv("RUNTIME_DIRECTORY")
    with pytest.raises(SystemExit, match="RUNTIME_DIRECTORY"):
        pc.m.note()


def test_every_flatpak_launcher_that_tgos_knows_has_no_limit(pc):
    """A launcher's games run inside its own unit, so a limit for the launcher would be one for the game."""
    known = set(re.findall(r'\.var/app/([\w.-]+)/', (ROOT / "src/tgos/launchers.py").read_text()))
    assert len(known) > 5 and known <= set(pc.m.RUN_GAMES), known - set(pc.m.RUN_GAMES)


def read(path: Path) -> dict:
    u = configparser.ConfigParser(strict=True, interpolation=None, comment_prefixes=("#",)); u.optionxform = str
    u.read_string(path.read_text())
    return {s: dict(u[s]) for s in u.sections()}


def test_each_steam_game_brings_the_unit_and_the_unit_cleans_up():
    assert read(UNITS / "app-steam-.scope.d/50-tgos-memory.conf") == {"Unit": {"Wants": "tgos-game-room.service"}, "Scope": {"OOMPolicy": "continue"}}
    assert read(UNITS / "app-steam@.service.d/50-tgos-memory.conf") == {"Service": {"OOMPolicy": "continue", "OOMScoreAdjust": "100"}}
    unit = read(UNITS / "tgos-game-room.service")
    s = unit["Service"]
    assert s["ExecStart"] == "/usr/libexec/tgos/tgos-game-room on" and s["RuntimeDirectory"] == "tgos-game-room"
    assert s["ExecStopPost"] == "/usr/libexec/tgos/tgos-game-room off"                                                            # also after a kill or a failed start, where ExecStop= does not run
    assert s["Restart"] == "on-failure"                                                                                          # or a game would go on without it
    assert "StopWhenUnneeded" not in unit["Unit"] and "Install" not in unit
    assert not {"ProtectControlGroups", "Slice"} & set(s)                                                                         # it writes there, and finds its neighbours by its own place
    assert PROGRAM.stat().st_mode & 0o111 and PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n")
    assert subprocess.run(["git", "check-ignore", "-q", PROGRAM], cwd=ROOT).returncode == 1
