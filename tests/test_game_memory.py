"""While a game runs, nothing of its memory goes into the swap (KI-325, D-280).

image/files/usr/libexec/tgos/tgos-game-memory is run here on made-up control groups. What it does for a game in a real shortage was measured in VMs with the image's kernel, and how its unit starts
and ends was tried on the image's own systemd (evidence/fixes/memory-shortage/README.md).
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
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-game-memory"
APPS = "user.slice/user-1000.slice/user@1000.service/app.slice"
GIB, MIB = 1 << 30, 1 << 20
GAME, OTHER, BROWSER = "app-steam-app236390-4711.scope", "app-steam-app570-12.scope", "app-org.mozilla.firefox@1f.service"


class Pc:
    """32 GiB of memory, and control groups that only keep what is written."""

    def __init__(self, tmp, m):
        self.m, self.apps, self.clock, self.rounds = m, tmp / APPS, 0.0, []
        self.apps.mkdir(parents=True)
        for name in ("cgroup.procs", "memory.swap.max"):                                                                          # app.slice has files of its own
            (self.apps / name).write_text("max\n")
        self.group("tgos-game-memory.service", 12 * MIB)
        (tmp / "own").write_text(f"1:name=systemd:/x\n0::/{APPS}/tgos-game-memory.service\n")
        (tmp / "meminfo").write_text(f"MemTotal:       {32 << 20} kB\nMemFree:  5 kB\nHugePages_Total:       0\n")

    def group(self, name, anon=0, shmem=0, swapped=0, files=0, swap="max", populated=1):
        g = self.apps / name
        g.mkdir(exist_ok=True)
        for file, value in (("memory.stat", f"anon {int(anon)}\nfile {files + shmem}\nshmem {shmem}\nactive_file {files}"), ("memory.swap.max", swap), ("memory.swap.current", swapped),
                            ("memory.high", "max"), ("cgroup.events", f"populated {populated}\nfrozen 0")):
            (g / file).write_text(f"{value}\n")

    def gone(self, name):
        for file in (self.apps / name).iterdir():
            file.unlink()
        (self.apps / name).rmdir()

    def swap(self, name):
        return (self.apps / name / "memory.swap.max").read_text().strip()

    def look(self):
        self.m.look(self.apps, 32 * GIB)


@pytest.fixture
def pc(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("tgos_game_memory", str(PROGRAM))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_game_memory", loader))
    monkeypatch.setattr("sys.dont_write_bytecode", True)
    loader.exec_module(m)
    assert (m.CGROUP, m.OWN, m.MEMINFO) == (Path("/sys/fs/cgroup"), Path("/proc/self/cgroup"), Path("/proc/meminfo"))             # the real places, before they are replaced
    pc = Pc(tmp_path, m)
    monkeypatch.setattr(m, "CGROUP", tmp_path); monkeypatch.setattr(m, "OWN", tmp_path / "own"); monkeypatch.setattr(m, "MEMINFO", tmp_path / "meminfo")
    monkeypatch.delenv("EXIT_CODE", raising=False); monkeypatch.delenv("EXIT_STATUS", raising=False)
    monkeypatch.setattr(m.time, "monotonic", lambda: pc.clock)

    def sleep(seconds):
        pc.clock += seconds
        assert pc.clock < 1000, "it does not end"
        if pc.rounds:
            pc.rounds.pop(0)()
    monkeypatch.setattr(m.time, "sleep", sleep)
    return pc


def nothing():
    pass


def test_nothing_of_a_game_goes_into_the_swap_and_nothing_else_is_touched(pc):
    pc.group(GAME, 6 * GIB); pc.group(OTHER, 1 * GIB); pc.group(BROWSER, 3 * GIB); pc.group("app-steam@autostart.service", 1 * GIB)
    pc.look()
    assert pc.swap(GAME) == pc.swap(OTHER) == "0" and pc.swap(BROWSER) == pc.swap("app-steam@autostart.service") == "max"
    assert (pc.apps / "memory.swap.max").read_text() == "max\n"
    assert {(g / "memory.high").read_text() for g in pc.apps.iterdir() if g.is_dir()} == {"max\n"}


@pytest.mark.parametrize("anon, shmem, swapped, stays", [(19, 0, 0, True), (19.3, 0, 0, False), (16, 0, 3, True), (16, 0, 4, False), (10, 10, 0, False), (10, 9, 0, True)])
def test_games_that_need_more_than_60_per_cent_of_the_memory_may_go_there(pc, capsys, anon, shmem, swapped, stays):
    """With no way out the kernel would end such a game. What lies in the swap already counts, or the answer would change with each look; files do not, they can be read again."""
    pc.group(GAME, anon * GIB, shmem * GIB, swapped * GIB, files=9 * GIB)
    pc.look(); pc.look()
    assert pc.swap(GAME) == ("0" if stays else "max")
    assert capsys.readouterr().out.count("more than 60 % of the memory") == (not stays)


def test_two_games_count_together_and_the_answer_can_change(pc):
    pc.group(GAME, 10 * GIB); pc.look()
    assert pc.swap(GAME) == "0"
    pc.group(OTHER, 10 * GIB); pc.look()
    assert pc.swap(GAME) == pc.swap(OTHER) == "max"
    pc.gone(OTHER); pc.look()
    assert pc.swap(GAME) == "0"


@pytest.mark.parametrize("name, counts", [("app-steam-app10-5.scope", True), ("app-steam-app3735928559-12.scope", True), ("app-steam-app570-3.service", False), ("x-app-steam-app570-3.scope", False),
                                          ("app-steam-app570-3.scope.d", False), ("app-steam@autostart.service", False), ("app-steam-812.scope", False), ("app-net.lutris.Lutris@4d.service", False)])
def test_which_groups_are_games(pc, name, counts):
    pc.group(name, 1 * GIB); pc.look()
    assert pc.m.a_game_runs(pc.apps) is counts and pc.swap(name) == ("0" if counts else "max")


def test_a_setting_that_systemd_has_taken_away_comes_back(pc):
    """KDE gives the window in front a larger share of the processor, and systemd then writes all settings of that unit again: "max" for this one."""
    pc.group(GAME, 6 * GIB); pc.look(); pc.group(GAME, 6 * GIB, swap="max"); pc.look()
    assert pc.swap(GAME) == "0"


def test_somebody_elses_amount_is_left_alone(pc):
    pc.group(GAME, 6 * GIB, swap=1 * GIB); pc.look(); pc.m.off()
    assert pc.swap(GAME) == str(1 * GIB)


def test_nothing_is_written_when_nothing_changes(pc, monkeypatch):
    pc.group(GAME, 6 * GIB); pc.look()
    monkeypatch.setattr(Path, "write_text", lambda *a: pytest.fail("written"))
    pc.look()


def test_a_game_that_ends_during_the_look_is_no_error_and_hides_no_other(pc, capsys):
    for n in range(8):
        (pc.apps / f"app-steam-app{n}-1.scope").mkdir()                                                                           # its files are gone already
    pc.look()
    assert pc.m.a_game_runs(pc.apps) is False
    pc.group("app-steam-app9-1.scope", 1 * GIB); pc.look()
    assert pc.m.a_game_runs(pc.apps) is True and pc.swap("app-steam-app9-1.scope") == "0" and capsys.readouterr().out == ""


@pytest.mark.parametrize("fault, said", [(errno.EROFS, 1), (errno.EACCES, 1), (errno.ENOENT, 0), (errno.ENODEV, 0)])
def test_a_setting_that_cannot_be_written_is_said_once(pc, monkeypatch, capsys, fault, said):
    pc.group(GAME, 6 * GIB)

    def refuse(self, *a, **k):
        raise OSError(fault, "x")
    monkeypatch.setattr(Path, "write_text", refuse); pc.look(); pc.look()
    assert capsys.readouterr().out.count(f"{GAME} is not kept out of the swap") == said


def test_it_ends_ten_seconds_after_the_last_game_and_puts_the_setting_back(pc):
    pc.group(GAME, 6 * GIB); pc.group(OTHER, 1 * GIB)
    end = lambda name: lambda: pc.group(name, populated=0, swap=0)                                                                # noqa: E731  (the empty group can stay)
    pc.rounds = [nothing] * 10 + [end(GAME)] + [nothing] * 10 + [end(OTHER)]
    assert pc.m.main(["", "on"]) == 0
    assert pc.clock == 21 * 2 + 10 and pc.swap(GAME) == pc.swap(OTHER) == "0"                                                     # the last look that saw it, and ten seconds
    assert pc.m.main(["", "off"]) == 0 and pc.swap(GAME) == pc.swap(OTHER) == "max"


def test_it_looks_during_the_whole_game(pc):
    pc.group(GAME, 6 * GIB)
    at = []
    pc.rounds = [lambda: pc.group(OTHER, 1 * GIB), lambda: at.append(pc.swap(OTHER)), lambda: pc.group(GAME, 25 * GIB, swap=0), nothing, lambda: at.append(pc.swap(GAME)),
                 lambda: (pc.gone(OTHER), pc.group(GAME, populated=0))]
    pc.m.on()
    assert at == ["0", "max"]


def test_a_game_that_starts_in_the_last_second_is_seen(pc):
    pc.rounds = [nothing] * 4 + [lambda: pc.group(GAME, 1 * GIB)] + [nothing] * 9 + [lambda: pc.group(GAME, populated=0)]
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


def test_the_setting_of_a_run_that_was_killed_is_taken_over(pc):
    pc.group(GAME, 25 * GIB, swap=0); pc.look()
    assert pc.swap(GAME) == "max"


def test_a_fault_is_not_hidden_from_systemd(pc, monkeypatch):
    pc.group(GAME, 1 * GIB); monkeypatch.setattr(pc.m, "look", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        pc.m.on()


def test_without_its_unit_or_with_another_word_it_does_nothing(pc, tmp_path):
    assert pc.m.main([""]) == 2 and pc.m.main(["", "both"]) == 2
    for own in ("0::/user.slice/user-1000.slice/session-2.scope\n", "0::/system.slice/tgos-game-memory.service\n", "0::/user.slice/x/session.slice/tgos-game-memory.service\n"):
        (tmp_path / "own").write_text(own)
        for word in ("on", "off"):
            with pytest.raises(SystemExit, match="not started by its unit"):
                pc.m.main(["", word])


# The files of systemd.

def read(path: Path) -> dict:
    u = configparser.ConfigParser(strict=True, interpolation=None, comment_prefixes=("#",)); u.optionxform = str
    u.read_string(path.read_text())
    return {s: dict(u[s]) for s in u.sections()}


def test_each_steam_game_brings_the_unit_and_the_unit_cleans_up():
    assert read(UNITS / "app-steam-.scope.d/50-tgos-memory.conf") == {"Unit": {"Wants": "tgos-game-memory.service"}, "Scope": {"OOMPolicy": "continue"}}
    assert read(UNITS / "app-steam@.service.d/50-tgos-memory.conf") == {"Service": {"OOMPolicy": "continue", "OOMScoreAdjust": "100"}}
    s = read(UNITS / "tgos-game-memory.service")["Service"]
    assert s["ExecStart"] == "/usr/libexec/tgos/tgos-game-memory on"
    assert s["ExecStopPost"] == "/usr/libexec/tgos/tgos-game-memory off"                                                          # also after a kill or a failed start, where ExecStop= does not run
    assert s["Restart"] == "on-failure"                                                                                          # or a game would go on without it
    assert PROGRAM.stat().st_mode & 0o111 and PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n")
    assert subprocess.run(["git", "check-ignore", "-q", PROGRAM], cwd=ROOT).returncode == 1


def test_nothing_in_the_unit_can_silently_switch_it_off():
    """Each of these would leave the unit "active" and the game without help, or keep it from its files."""
    unit = read(UNITS / "tgos-game-memory.service"); s = unit["Service"]
    assert set(unit) == {"Unit", "Service"} and set(unit["Unit"]) == {"Description", "Documentation", "StartLimitIntervalSec", "StartLimitBurst"}
    assert s["Type"] == "exec" and int(s["RestartSec"]) >= 2 and int(s["MemoryMax"].removesuffix("M")) >= 64
    assert int(unit["Unit"]["StartLimitIntervalSec"]) > int(unit["Unit"]["StartLimitBurst"]) * (int(s["RestartSec"]) + 1)          # or the limit would never be reached
    assert int(unit["Unit"]["StartLimitBurst"]) * 12 > int(unit["Unit"]["StartLimitIntervalSec"])                                 # eight short games in a minute do not reach it: each takes 10 s to end
    assert set(s) == {"Type", "ExecStart", "ExecStopPost", "Restart", "RestartSec", "NoNewPrivileges", "RestrictAddressFamilies", "LockPersonality", "RestrictRealtime", "SystemCallArchitectures",
                      "RestrictNamespaces", "MemoryDenyWriteExecute", "SystemCallFilter", "SystemCallErrorNumber", "RestrictSUIDSGID", "UMask", "TasksMax", "MemoryMax"}
    assert s["SystemCallFilter"] == "@system-service" and s["RestrictAddressFamilies"] == "AF_UNIX"                               # a new line needs evidence/fixes/memory-shortage/service/run.sh, and a VM


def test_the_build_brings_the_settings_for_big_picture_and_stops_when_steam_has_another_name():
    lines = (ROOT / "image/build/build.sh").read_text().splitlines()
    assert ("install -D -m 0644 /usr/lib/systemd/user/app-steam@.service.d/50-tgos-memory.conf "
            r"'/usr/lib/systemd/user/app-bazzite\x2dsteam\x2dbpm@.service.d/50-tgos-memory.conf'") in lines
    assert any(x.startswith("for f in ") and x.endswith("/usr/libexec/tgos/tgos-game-memory; do") for x in lines)
    find = next(x for x in lines if x.startswith("f=$(grep -lE '^Exec=") and "steam" in x)
    pattern, ours = re.findall(r"'([^']+)'", find)
    for line, starts in (("Exec=/usr/bin/bazzite-steam %U", True), ("Exec=steam steam://rungameid/570", True), ("Exec=/usr/bin/bazzite-steam-bpm %U", True), ("Exec=heroic %u", False), ("Exec=protontricks --steam", False)):
        assert bool(re.search(pattern, line)) is starts, line
    assert re.search(ours, "/usr/share/applications/steam.desktop") and not re.search(ours, "/usr/share/applications/other-steam.desktop")
