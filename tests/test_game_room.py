"""While a game runs, its memory stays out of the swap, and an app that starts to take all the memory has to give way itself (KI-325, D-280).

image/files/usr/libexec/tgos/tgos-game-room is run here on made-up control groups. What it does for a game in a real shortage was measured in VMs with the image's kernel, and how its unit starts and
ends was tried on the image's own systemd (evidence/fixes/memory-shortage/README.md).
"""
import configparser
import errno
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
    """32 GiB of memory. The tests set what an app has and what is free; the files of the groups only keep what is written."""

    def __init__(self, tmp, m):
        self.m, self.apps, self.run, self.total, self.free = m, tmp / APPS, tmp / "run", 32 * GIB, 20 * GIB
        self.apps.mkdir(parents=True); self.run.mkdir()
        for name in ("cgroup.procs", "memory.high", "memory.current"):                                                            # app.slice has files of its own
            (self.apps / name).write_text("max\n")
        self.info = tmp / "meminfo"
        self.group("tgos-game-room.service", 12 * MIB)
        (tmp / "own").write_text(f"1:name=systemd:/x\n0::/{APPS}/tgos-game-room.service\n")
        self.available(self.free)
        self.clock, self.rounds, self.ran = 0.0, [], []

    def group(self, name, has=0, high="max", swap="max", populated=1, anon=None, swapped=0, files=0, full=0):
        g = self.apps / name
        g.mkdir(exist_ok=True)
        stat = f"anon {has if anon is None else anon}\nfile {files}\nshmem 0\nactive_file {files}\ninactive_file 0"
        pressure = f"some avg10={full}.90 avg60=0.00 avg300=0.00 total=1\nfull avg10={full}.12 avg60=0.00 avg300=0.00 total=1"
        for file, value in (("memory.current", has), ("memory.high", high), ("memory.swap.max", swap), ("memory.swap.current", swapped), ("memory.stat", stat), ("memory.pressure", pressure),
                            ("cgroup.events", f"populated {populated}\nfrozen 0")):
            (g / file).write_text(f"{value}\n")
        return g

    def has(self, name, n):
        (self.apps / name / "memory.current").write_text(f"{n}\n")

    def gone(self, name):
        for file in (self.apps / name).iterdir():
            file.unlink()
        (self.apps / name).rmdir()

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

    def noted(self):
        return (self.run / "limited").read_text().splitlines()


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
    monkeypatch.delenv("EXIT_CODE", raising=False); monkeypatch.delenv("EXIT_STATUS", raising=False)
    monkeypatch.setattr(m.time, "monotonic", lambda: pc.clock)

    def sleep(seconds):
        pc.clock += seconds
        assert pc.clock < 1000, "it does not end"
        if pc.rounds:
            pc.rounds.pop(0)()
    monkeypatch.setattr(m.time, "sleep", sleep)
    monkeypatch.setattr(m.subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout="Konsole\n"))
    monkeypatch.setattr(m.subprocess, "Popen", lambda cmd, **k: pc.ran.append(cmd))
    return pc


nothing = lambda: None                                                                                                            # noqa: E731


# 1. The game stays out of the swap.

def test_nothing_of_the_game_goes_into_the_swap(pc):
    pc.group(GAME, 6 * GIB); pc.group("app-steam-app570-3.scope", 1 * GIB); pc.group(HOG, 3 * GIB); pc.group("app-steam@autostart.service", 1 * GIB)
    pc.room().look()
    assert pc.swap(GAME) == pc.swap("app-steam-app570-3.scope") == "0" and pc.high(GAME) == "max"
    assert pc.swap(HOG) == pc.swap("app-steam@autostart.service") == "max"                                                        # no share of the swap for the others: an app that is held must be able to give way


@pytest.mark.parametrize("anon, swapped, stays", [(19, 0, True), (19.5, 0, False), (16, 3, True), (16, 4, False)])
def test_a_game_that_needs_more_than_60_per_cent_of_the_memory_may_go_there(pc, anon, swapped, stays):
    """With no way out the kernel would end it. What lies in the swap already counts, or the answer would change with each look."""
    pc.group(GAME, int(anon * GIB) + 6 * GIB, anon=int(anon * GIB), swapped=swapped * GIB, files=6 * GIB)                         # its files do not count: they can be read again
    room = pc.room(); room.look(); room.look()
    assert pc.swap(GAME) == ("0" if stays else "max")


def test_two_games_count_together_and_a_game_that_grows_is_let_go(pc):
    pc.group(GAME, 10 * GIB); room = pc.room(); room.look()
    assert pc.swap(GAME) == "0"
    pc.group("app-steam-app570-3.scope", 10 * GIB); room.look()
    assert pc.swap(GAME) == pc.swap("app-steam-app570-3.scope") == "max"
    pc.gone("app-steam-app570-3.scope"); room.look()
    assert pc.swap(GAME) == "0"


def test_shared_memory_of_a_game_counts(pc):
    g = pc.group(GAME, 20 * GIB, anon=10 * GIB)
    (g / "memory.stat").write_text(f"anon {10 * GIB}\nshmem {10 * GIB}\n"); pc.room().look()
    assert pc.swap(GAME) == "max"


# 2. The other apps cannot use up what is free.

def test_an_app_may_have_what_is_free_beyond_the_reserve(pc):
    pc.group(GAME, 6 * GIB); pc.group(HOG, 3 * GIB); pc.group(BROWSER, 5 * GIB)
    assert pc.room().look() == 2                                                                                                  # 16 GiB beyond the reserve of 4
    assert pc.high(HOG) == 19 * GIB and pc.high(BROWSER) == 21 * GIB


def test_the_limit_of_an_app_that_grows_stays_where_it_was(pc):
    """What the app takes is what is free less: the kernel holds it at the same place between two looks and after them."""
    pc.group(GAME, 6 * GIB); pc.group(HOG, 3 * GIB)
    room = pc.room(); room.look()
    before = pc.high(HOG)
    for has in (8, 13, 18):
        pc.has(HOG, has * GIB); pc.available((23 - has) * GIB)
        room.look()
        assert pc.high(HOG) == before == 19 * GIB
    assert room.look() == 1                                                                                                       # near the reserve it looks twice as often


def test_the_files_that_the_game_uses_are_not_free(pc):
    """MemAvailable counts them, but a game that has to read them again stutters. An eighth of the memory at most, or a game that has read 20 GiB once would stop everything."""
    pc.group(GAME, 8 * GIB, anon=6 * GIB, files=2 * GIB); pc.group(HOG, 3 * GIB); room = pc.room(); room.look()
    assert pc.high(HOG) == 17 * GIB
    pc.group(GAME, 18 * GIB, anon=6 * GIB, files=12 * GIB); room.look()
    assert pc.high(HOG) == 15 * GIB


@pytest.mark.parametrize("total, reserve", [(8, 1024), (16, 2048), (32, 4096), (96, 4096)])
def test_the_reserve_is_an_eighth_and_4_gib_at_most(pc, total, reserve):
    pc.total = total * GIB; pc.available(5 * GIB)
    assert pc.room().reserve == reserve * MIB


# 3. Who gives memory back.

def test_the_app_that_has_grown_since_the_game_started_gives_it_back_in_steps(pc, capsys):
    """Not the largest one: a browser, a VM or an AI model that was there first and fitted keeps what it had."""
    pc.group(GAME, 6 * GIB); pc.group(HOG, 1 * GIB); pc.group(BROWSER, 14 * GIB); room = pc.room()
    pc.available(7 * GIB); room.look(); pc.has(HOG, 7 * GIB)
    pc.available(4 * GIB - 300 * MIB); assert room.look() == 0.2                                                                  # at once again
    assert pc.high(HOG) == 7 * GIB - 300 * MIB and pc.high(BROWSER) == 18 * GIB
    pc.available(1 * GIB); room.look()
    assert pc.high(HOG) == 7 * GIB - 512 * MIB and pc.high(BROWSER) == 18 * GIB                                                   # not 3 GiB at once: the write waits for it
    said = capsys.readouterr().out
    assert said.count(HOG) == 1 and "has 7168 MiB and may not have more while a game runs" in said


def test_what_an_app_had_when_the_game_started_and_an_eighth_more_stays(pc):
    """The browser with a video beside the game may open more pages on a full PC, as before."""
    pc.group(GAME, 6 * GIB); pc.group(BROWSER, 9 * GIB); pc.group(HOG, 1 * GIB)
    pc.available(50 * MIB); room = pc.room()
    assert room.look() == 1                                                                                                       # nobody has anything to give back
    assert pc.high(BROWSER) == 13 * GIB and pc.high(HOG) == 5 * GIB
    pc.has(BROWSER, 13 * GIB + 100 * MIB); pc.has(HOG, 5 * GIB + 50 * MIB); assert room.look() == 0.2
    assert pc.high(BROWSER) == 13 * GIB and pc.high(HOG) == 5 * GIB + 50 * MIB                                                    # one at a time
    pc.has(BROWSER, 5 * GIB); room.look()
    assert pc.high(BROWSER) == 13 * GIB                                                                                           # it may have it again


def test_on_a_large_pc_an_app_keeps_an_eighth_and_not_only_4_gib(pc):
    pc.total = 96 * GIB; pc.available(20 * GIB); pc.group(HOG, 1 * GIB); room = pc.room(); room.look()
    pc.has(HOG, 13 * GIB + 10 * MIB); pc.available(1 * GIB); room.look()
    assert pc.high(HOG) == 13 * GIB


def test_a_limit_rises_again_when_there_is_more(pc):
    pc.group(HOG, 1 * GIB); room = pc.room(); room.look(); pc.has(HOG, 15 * GIB)
    pc.available(1 * GIB); room.look(); low = pc.high(HOG)
    pc.available(12 * GIB); room.look()
    assert low == 15 * GIB - 512 * MIB and pc.high(HOG) == 23 * GIB


def test_a_limit_that_is_nearly_right_is_not_written_again(pc, monkeypatch):
    pc.group(HOG, 9 * GIB); pc.group(GAME, 1 * GIB); room = pc.room(); room.look()
    seen, real = [], pc.m.write
    monkeypatch.setattr(pc.m, "write", lambda path, value: (seen.append(value), real(path, value)))
    pc.available(20 * GIB - 31 * MIB); room.look(); assert seen == []
    pc.available(20 * GIB - 33 * MIB); room.look(); assert seen == [25 * GIB - 33 * MIB]


# 4. The person is told.

def test_one_message_about_an_app_that_is_really_slowed_down(pc):
    pc.group(GAME, 6 * GIB); pc.group(HOG, 1 * GIB); room = pc.room(); room.look()
    pc.has(HOG, 15 * GIB); pc.available(1 * GIB); room.look(); assert pc.ran == []                                                # it is only held: nothing to tell
    pc.group(HOG, 15 * GIB, high=pc.high(HOG), full=19); room.look(); assert pc.ran == []
    pc.group(HOG, 15 * GIB, high=pc.high(HOG), full=20); room.look(); room.look()
    assert [c[0] for c in pc.ran] == ["notify-send"] and "Konsole is slowed down" in pc.ran[0]


def test_an_app_that_is_slow_for_another_reason_gives_no_message(pc):
    pc.group(HOG, 9 * GIB, full=90); pc.group(BROWSER, 1 * GIB, full=90); room = pc.room(); room.look()                           # room for more
    pc.available(1 * GIB); pc.has(HOG, 5 * GIB); room.look(); assert pc.ran == []                                                 # far below its limit; the browser has less than its eighth


@pytest.mark.parametrize("name, says", [("app-org.kde.konsole-712.scope", "org.kde.konsole"), (r"app-org.kde.konsole\x2dquake@1f3c.service", "org.kde.konsole-quake"),
                                        ("app-flatpak-org.blender.Blender-99.scope", "org.blender.Blender"), ("tgos-x.service", "tgos")])
def test_the_name_in_the_message_when_systemd_has_no_better_one(pc, monkeypatch, name, says):
    monkeypatch.setattr(pc.m.subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, stdout=name + "\n"))
    pc.m.tell(name)
    assert f"{says} is slowed down" in pc.ran[0]


def test_without_a_way_to_tell_it_goes_on(pc, monkeypatch, capsys):
    def none(*a, **k):
        raise FileNotFoundError("notify-send")
    monkeypatch.setattr(pc.m.subprocess, "Popen", none); pc.m.tell(HOG)
    monkeypatch.setattr(pc.m.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("systemctl", 2))); pc.m.tell(HOG)
    assert capsys.readouterr().out.count("no notification about") == 2


# Which groups.

@pytest.mark.parametrize("name", ["app-steam@autostart.service", "app-steam-812.scope", "app-steam-app570-3.scope", "app-flatpak-com.valvesoftware.Steam-9.scope", "app-net.lutris.Lutris@4d.service",
                                  r"app-flatpak-io.github.Faugus.faugus\x2dlauncher-99.scope", "app-heroic-2.scope", "app-com.heroicgameslauncher.hgl@5.service", "tgos-game-room.service",
                                  r"app-bazzite\x2dsteam\x2dbpm@0f3c.service", "app-net.lutris.Lutris1@4d.service", r"app-net.lutris.celeste\x2d3@4d.service"])
def test_games_steam_and_launchers_have_no_limit(pc, name):
    pc.group(name, 1 * GIB); room = pc.room(); room.look(); pc.has(name, 9 * GIB); pc.available(1 * GIB); room.look()
    assert pc.high(name) == "max"


@pytest.mark.parametrize("app", ["net.rpcs3.RPCS3", "net.retrodeck.retrodeck", "org.libretro.RetroArch", "org.prismlauncher.PrismLauncher", "com.epicgames.launcher", r"faugus\x2dlauncher",
                                 r"org.DolphinEmu.dolphin\x2demu", "org.vinegarhq.Sober", "net.pcsx2.PCSX2", "info.cemu.Cemu", "app.xemu.xemu", "io.github.stella_emu.Stella", "org.ppsspp.PPSSPP"])
def test_a_program_that_is_a_game_or_runs_one_has_no_limit(pc, app):
    for name in (f"app-flatpak-{app}-9.scope", f"app-{app}@1.service"):
        pc.group(name, 9 * GIB); pc.available(1 * GIB); pc.room().look()
        assert pc.high(name) == "max"


@pytest.mark.parametrize("name", ["app-steamtinkerlaunch-1.scope", "app-org.example.steam-1.scope", "run-u5.scope", "app-dbus.slice", "app-heroicx@1.service", "run-app-steam-1.scope", "app-net.lutrisx-1.scope"])
def test_what_only_sounds_like_one_has_a_limit(pc, name):
    pc.group(name, 9 * GIB); pc.available(1 * GIB); pc.room().look()
    assert pc.high(name) == 13 * GIB


@pytest.mark.parametrize("name, counts", [("app-steam-app10-5.scope", True), ("app-steam-app3735928559-12.scope", True), ("app-steam-app570-3.service", False), ("x-app-steam-app570-3.scope", False),
                                          ("app-steam-app570-3.scope.d", False), ("app-steam@autostart.service", False), ("app-net.lutris.Lutris@4d.service", False)])
def test_which_groups_are_games(pc, name, counts):
    pc.group(name, 1 * GIB)
    assert pc.m.a_game_runs(pc.apps) is counts


def test_somebody_elses_limit_is_left_alone(pc):
    pc.group(HOG, 9 * GIB, high=10 * GIB); pc.group(BROWSER, 9 * GIB, swap=0); pc.group(GAME, 6 * GIB, swap=1 * GIB)
    room = pc.room(); pc.available(1 * GIB); room.look(); room.look()
    pc.m.off()
    assert pc.high(HOG) == 10 * GIB and pc.high(BROWSER) == "max" and pc.swap(BROWSER) == "0" and pc.swap(GAME) == str(1 * GIB)


def test_an_app_that_ends_and_comes_again_is_a_new_one(pc):
    pc.group(HOG, 9 * GIB)
    room = pc.room(); room.look(); pc.gone(HOG); room.look()
    pc.group(HOG, 1 * GIB); room.look(); pc.has(HOG, 9 * GIB); pc.available(1 * GIB); room.look()
    assert pc.high(HOG) == 9 * GIB - 512 * MIB                                                                                    # the new one started small


def test_a_limit_that_systemd_has_taken_away_comes_back(pc):
    """KDE gives the app in front a larger share of the processor, and systemd then writes all settings of that unit again: "max" for these two."""
    pc.group(HOG, 9 * GIB); pc.group(GAME, 6 * GIB)
    room = pc.room(); room.look()
    (pc.apps / HOG / "memory.high").write_text("max\n"); (pc.apps / GAME / "memory.swap.max").write_text("max\n"); room.look()
    assert pc.high(HOG) == 25 * GIB and pc.swap(GAME) == "0"


def test_an_app_that_ends_during_the_look_is_no_error(pc, monkeypatch):
    pc.group(HOG, 9 * GIB); pc.group(BROWSER, 9 * GIB); pc.group(GAME, 1 * GIB); room = pc.room()
    real = pc.m.meminfo
    monkeypatch.setattr(pc.m, "meminfo", lambda: ((pc.apps / HOG).exists() and pc.gone(HOG), real())[1])
    room.look()
    assert pc.high(BROWSER) == 25 * GIB


def test_a_game_that_ends_during_the_look_is_no_error_and_hides_no_other(pc):
    for n in range(8):
        (pc.apps / f"app-steam-app{n}-1.scope").mkdir()
    pc.room().look()
    assert pc.m.a_game_runs(pc.apps) is False
    pc.group("app-steam-app9-1.scope", 1 * GIB)
    assert pc.m.a_game_runs(pc.apps) is True


def test_the_files_of_app_slice_itself_are_no_apps(pc):
    room = pc.room(); room.look(); room.look()
    assert not (pc.run / "limited").exists() and room.ours == set() and (pc.apps / "memory.high").read_text() == "max\n"


@pytest.mark.parametrize("text, value", [("max\n", None), ("", None), ("4096\n", 4096), ("0\n", 0)])
def test_what_a_file_of_a_group_can_say(pc, text, value):
    (pc.run / "f").write_text(text)
    assert pc.m.number(pc.run / "f") == value and pc.m.number(pc.run / "gone") is None


def test_only_a_large_app_is_named_in_the_journal(pc, capsys):
    pc.group(HOG, 3 * GIB); pc.available(1 * GIB); room = pc.room(); pc.has(HOG, 4 * GIB); room.look()
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("fault, said", [(errno.EROFS, 1), (errno.EACCES, 1), (errno.ENOENT, 0), (errno.ENODEV, 0)])
def test_a_limit_that_cannot_be_written_is_said_once(pc, monkeypatch, capsys, fault, said):
    pc.group(HOG, 9 * GIB); room = pc.room()

    def refuse(self, *a, **k):
        raise OSError(fault, "x")
    monkeypatch.setattr(Path, "write_text", refuse); room.look(); room.look()
    assert capsys.readouterr().out.count(f"no limit for {HOG}") == said


# From the first look to the last limit.

def test_it_ends_ten_seconds_after_the_last_game_and_takes_the_limits_away(pc):
    pc.group(GAME, 6 * GIB); pc.group("app-steam-app570-12.scope", 1 * GIB); pc.group(HOG, 9 * GIB)
    end = lambda name: lambda: pc.group(name, 0, populated=0, swap=0)                                                             # noqa: E731  (the empty group can stay)
    pc.rounds = [nothing] * 10 + [end(GAME)] + [nothing] * 10 + [end("app-steam-app570-12.scope")]
    assert pc.m.main(["", "on"]) == 0
    assert pc.clock == 21 * 2 + 10 and pc.high(HOG) == 25 * GIB and pc.swap(GAME) == "0"                                          # the last look that saw it, and ten seconds
    assert pc.m.main(["", "off"]) == 0 and pc.high(HOG) == "max" and pc.swap(GAME) == "max" and not (pc.run / "limited").exists()


def test_the_limits_follow_during_the_whole_game(pc):
    pc.group(GAME, 6 * GIB); pc.group(HOG, 1 * GIB)
    at = []
    pc.rounds = [lambda: (pc.has(HOG, 15 * GIB), pc.available(1 * GIB)), lambda: at.append(pc.high(HOG)), lambda: pc.group("app-late-1.scope", 9 * GIB), nothing,
                 lambda: at.append(pc.high("app-late-1.scope")), lambda: pc.group(GAME, 0, populated=0)]
    pc.m.on()
    assert at == [15 * GIB - 512 * MIB, 13 * GIB]


def test_a_game_that_starts_in_the_last_second_is_seen(pc):
    pc.rounds = [nothing] * 4 + [lambda: pc.group(GAME, 1 * GIB)] + [nothing] * 9 + [lambda: pc.group(GAME, 0, populated=0)]
    pc.m.on()
    assert pc.clock == 14 * 2 + 10


@pytest.mark.parametrize("code, status, again", [("exited", "0", 1), ("killed", "TERM", 0), ("exited", "1", 0), (None, None, 0)])
def test_a_game_that_starts_while_the_program_ends_starts_the_unit_again(pc, monkeypatch, code, status, again):
    """systemd still calls the unit active then, so the game's Wants= does nothing. A failed `off` makes Restart=on-failure start it. Not after `systemctl stop`."""
    if code:
        monkeypatch.setenv("EXIT_CODE", code); monkeypatch.setenv("EXIT_STATUS", status)
    assert pc.m.main(["", "off"]) == 0
    pc.group(GAME, 1 * GIB)
    assert pc.m.main(["", "off"]) == again


def test_after_the_game_no_app_of_several_keeps_a_limit(pc):
    names = [f"app-x{n:02}-1.scope" for n in range(12)]
    for name in names:
        pc.group(name, 9 * GIB)
    pc.group(BROWSER, 9 * GIB, high=10 * GIB, swap=1 * GIB)
    pc.room().look()
    assert sorted(pc.noted()) == names
    for name in names[::2]:
        pc.gone(name)
    assert pc.m.off() == 0
    assert {pc.high(n) for n in names[1::2]} == {pc.swap(n) for n in names[1::2]} == {"max"}
    assert pc.high(BROWSER) == 10 * GIB and pc.swap(BROWSER) == str(1 * GIB)


def test_the_note_is_on_the_disk_before_any_limit(pc, monkeypatch):
    pc.group(HOG, 9 * GIB); pc.group(GAME, 9 * GIB)
    real, seen = pc.m.write, []

    def write(path, value):
        assert path.parent.name in pc.noted(), f"{path} was written before the note"
        seen.append(path.name); real(path, value)
    monkeypatch.setattr(pc.m, "write", write)
    pc.room().look()
    assert sorted(seen) == ["memory.high", "memory.swap.max"]


def test_limits_of_a_run_that_could_not_clean_up_are_not_taken_for_somebody_elses(pc):
    pc.group(HOG, 9 * GIB); pc.group(GAME, 1 * GIB); pc.available(12 * GIB); pc.room().look()
    assert pc.high(HOG) == 17 * GIB
    pc.available(20 * GIB); at = []
    pc.rounds = [lambda: at.append(pc.high(HOG)), lambda: pc.group(GAME, 0, populated=0)]
    pc.m.on(); pc.m.off()
    assert at == [25 * GIB] and pc.high(HOG) == "max"


@pytest.mark.parametrize("name", ["app-a\u2028b.scope", "app-a\x0cb.scope", b"app-a\xff.scope".decode("utf-8", "surrogateescape"), "app-a b.scope"])
def test_odd_names_lose_their_limit_too(pc, name):
    pc.group(name, 9 * GIB); pc.room().look(); assert pc.high(name) == 25 * GIB
    pc.m.off()
    assert pc.high(name) == "max"


def test_a_fault_is_not_hidden_from_systemd(pc, monkeypatch):
    pc.group(GAME, 1 * GIB); monkeypatch.setattr(pc.m.Room, "look", lambda self: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        pc.m.on()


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


def test_every_launcher_that_tgos_knows_has_no_limit(pc):
    """A launcher's games run inside its own unit, so a limit for the launcher would be one for the game."""
    known = set(re.findall(r'\.var/app/([\w.-]+)/', (ROOT / "src/tgos/launchers.py").read_text()))
    assert len(known) > 5
    for app in known:
        assert pc.m.FREE.fullmatch(f"app-flatpak-{app}-9.scope") and pc.m.FREE.fullmatch(f"app-{app}@9.service"), app


# The files of systemd.

def read(path: Path) -> dict:
    u = configparser.ConfigParser(strict=True, interpolation=None, comment_prefixes=("#",)); u.optionxform = str
    u.read_string(path.read_text())
    return {s: dict(u[s]) for s in u.sections()}


def test_each_steam_game_brings_the_unit_and_the_unit_cleans_up():
    assert read(UNITS / "app-steam-.scope.d/50-tgos-memory.conf") == {"Unit": {"Wants": "tgos-game-room.service"}, "Scope": {"OOMPolicy": "continue"}}
    assert read(UNITS / "app-steam@.service.d/50-tgos-memory.conf") == {"Service": {"OOMPolicy": "continue", "OOMScoreAdjust": "100"}}
    s = read(UNITS / "tgos-game-room.service")["Service"]
    assert s["ExecStart"] == "/usr/libexec/tgos/tgos-game-room on" and s["RuntimeDirectory"] == "tgos-game-room" and s["RuntimeDirectoryPreserve"] == "yes"
    assert s["ExecStopPost"] == "/usr/libexec/tgos/tgos-game-room off"                                                            # also after a kill or a failed start, where ExecStop= does not run
    assert s["Restart"] == "on-failure"                                                                                          # or a game would go on without it
    assert PROGRAM.stat().st_mode & 0o111 and PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n")
    assert subprocess.run(["git", "check-ignore", "-q", PROGRAM], cwd=ROOT).returncode == 1


def test_nothing_in_the_unit_can_silently_switch_it_off():
    """Each of these would leave the unit "active" and the game without help, or keep it from its files."""
    unit = read(UNITS / "tgos-game-room.service"); s = unit["Service"]
    assert set(unit) == {"Unit", "Service"} and set(unit["Unit"]) == {"Description", "Documentation", "StartLimitIntervalSec", "StartLimitBurst"}
    assert s["Type"] == "exec" and int(s["RestartSec"]) >= 2 and int(s["TimeoutStopSec"]) >= 30 and int(s["MemoryMax"].removesuffix("M")) >= 96 and int(s["TasksMax"]) >= 16
    assert int(unit["Unit"]["StartLimitIntervalSec"]) > int(unit["Unit"]["StartLimitBurst"]) * (int(s["RestartSec"]) + 1)          # or the limit would never be reached
    assert int(unit["Unit"]["StartLimitBurst"]) * 12 > int(unit["Unit"]["StartLimitIntervalSec"])                                 # eight short games in a minute do not reach it: each takes 10 s to end
    assert set(s) == {"Type", "RuntimeDirectory", "RuntimeDirectoryPreserve", "ExecStart", "ExecStopPost", "TimeoutStopSec", "Restart", "RestartSec", "NoNewPrivileges", "RestrictAddressFamilies",
                      "LockPersonality", "RestrictRealtime", "SystemCallArchitectures", "RestrictNamespaces", "MemoryDenyWriteExecute", "SystemCallFilter", "SystemCallErrorNumber", "RestrictSUIDSGID",
                      "UMask", "TasksMax", "MemoryMax"}                                                                           # a new line needs a run of evidence/fixes/memory-shortage/service/run.sh, and a VM
    assert s["SystemCallFilter"] == "@system-service" and s["RestrictAddressFamilies"] == "AF_UNIX"


def test_the_build_brings_the_settings_for_big_picture_and_stops_when_steam_has_another_name():
    lines = (ROOT / "image/build/build.sh").read_text().splitlines()
    assert ("install -D -m 0644 /usr/lib/systemd/user/app-steam@.service.d/50-tgos-memory.conf "
            r"'/usr/lib/systemd/user/app-bazzite\x2dsteam\x2dbpm@.service.d/50-tgos-memory.conf'") in lines
    assert any(x.startswith("for f in ") and x.endswith("/usr/libexec/tgos/tgos-game-room; do") for x in lines)
    find = next(x for x in lines if x.startswith("f=$(grep -lE '^Exec=") and "steam" in x)
    pattern, ours = re.findall(r"'([^']+)'", find)
    for line, starts in (("Exec=/usr/bin/bazzite-steam %U", True), ("Exec=steam steam://rungameid/570", True), ("Exec=/usr/bin/bazzite-steam-bpm %U", True), ("Exec=heroic %u", False), ("Exec=protontricks --steam", False)):
        assert bool(re.search(pattern, line)) is starts, line
    assert re.search(ours, "/usr/share/applications/steam.desktop") and not re.search(ours, "/usr/share/applications/other-steam.desktop")
