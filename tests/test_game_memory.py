"""While a game runs, nothing of its memory goes into the swap, and no program takes the last of it (KI-325, D-280).

image/files/usr/libexec/tgos/tgos-game-memory is run here on made-up control groups. What it does for a game in a real shortage was measured in VMs with the image's kernel, and how its unit starts
and ends was tried on the image's own systemd (evidence/fixes/memory-shortage/README.md).
"""
import configparser
import errno
import importlib.machinery
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNITS = ROOT / "image/files/usr/lib/systemd/user"
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-game-memory"
SLEEP = ROOT / "image/files/usr/lib/systemd/system-sleep/tgos-game-memory"
APPS = "user.slice/user-1000.slice/user@1000.service/app.slice"
GIB, MIB = 1 << 30, 1 << 20
GAME, OTHER, BROWSER = "app-steam-app236390-4711.scope", "app-steam-app570-12.scope", "app-org.mozilla.firefox@1f.service"


class Pc:
    """32 GiB of memory, 2 of them the kernel's and the driver's, so that 23.6 GiB can stay out of the swap. The control groups only keep what is written; a game at work uses processor time."""

    def __init__(self, tmp, m):
        self.m, self.apps, self.proc, self.clock, self.rounds, self.sleeps, self.each, self.work, self.stolen = m, tmp / APPS, tmp / "proc", 86400.0, [], 0, None, {}, 50 * GIB
        self.held, self.played = None, []
        self.apps.mkdir(parents=True); (self.proc / "self").mkdir(parents=True)
        for name in ("cgroup.procs", "memory.swap.max"):                                                                          # app.slice has files of its own
            (self.apps / name).write_text("max\n")
        self.group("tgos-game-memory.service", 12 * MIB)
        (self.proc / "self/cgroup").write_text(f"1:name=systemd:/x\n0::/{APPS}/tgos-game-memory.service\n")
        self.memory(32, 2)

    def memory(self, total, system, zram=0, anon=0, files=0, swap_free=16.0, available=8.0, swap=16):
        kb = lambda gib: int(gib * (1 << 20))                                                                                     # noqa: E731
        (self.proc / "meminfo").write_text(f"MemTotal:       {kb(total)} kB\nMemFree:  {kb(total - system - zram - anon - files)} kB\nBuffers:  {kb(files) // 4} kB\nCached:  {kb(files) // 2} kB\n"
                                           f"SwapCached:  7 kB\nActive(anon):  9 kB\nAnonPages:  {kb(anon)} kB\nSReclaimable:  {kb(files) // 4} kB\nSUnreclaim:  5 kB\nHugePages_Total:       0\n"
                                           f"MemAvailable:  {kb(available)} kB\nSwapTotal:  {kb(swap)} kB\nSwapFree:  {kb(swap_free)} kB\n")
        (self.proc / "vmstat").write_text(f"nr_free_pages 5\nnr_zspages {kb(zram) // 4}\nnr_foo 1\npgsteal_anon 7\npgsteal_file {int(self.stolen) // 4096}\n")

    def takes(self, files):
        """The kernel takes FILES bytes of files from the memory, no matter whose."""
        self.stolen += files; at = self.proc / "vmstat"; at.write_text(re.sub(r"pgsteal_file \d+", f"pgsteal_file {int(self.stolen) // 4096}", at.read_text()))

    def group(self, name, anon=0, shmem=0, swapped=0, files=0, swap="max", populated=1, cores=1.0, pids=()):
        g = self.apps / name
        g.mkdir(exist_ok=True)
        self.work[name] = cores
        for file, value in (("memory.stat", f"anon {int(anon)}\nfile {files + shmem}\nshmem {shmem}\nfile_mapped {files}\nactive_file {files // 5}\ninactive_file {files - files // 5}"), ("memory.swap.max", swap), ("memory.swap.current", swapped),
                            ("memory.high", "max"), ("memory.max", "max"), ("memory.current", int(anon + shmem + files)), ("cgroup.events", f"populated {populated}\nfrozen 0"), ("cgroup.procs", "\n".join(map(str, pids)))):
            (g / file).write_text(f"{value}\n")
        if not (g / "cpu.stat").exists():
            (g / "cpu.stat").write_text("usage_usec 7000000\nuser_usec 5\n")

    def passes(self, seconds):
        self.clock += seconds
        for name, cores in self.work.items():
            if (file := self.apps / name / "cpu.stat").exists():
                used = int(re.search(r"usage_usec (\d+)", file.read_text())[1])
                file.write_text(f"usage_usec {used + int(cores * seconds * 1e6)}\nuser_usec 5\n")

    def process(self, pid, score):
        (self.proc / str(pid)).mkdir(exist_ok=True)
        (self.proc / str(pid) / "oom_score_adj").write_text(f"{score}\n")

    def score(self, pid):
        return (self.proc / str(pid) / "oom_score_adj").read_text().strip()

    def maps(self, pid, files, addresses, anon=0, shmem=0, reserved=0, name="game"):
        """A process that has FILES bytes of files in its memory, of ADDRESSES bytes that belong to files, and RESERVED bytes of addresses for memory of its own that it does not use now."""
        (self.proc / str(pid)).mkdir(exist_ok=True)
        (self.proc / str(pid) / "status").write_bytes(b"Name:\t" + name.encode()[:15] + f"\nUmask:\t0022\nPid:\t{pid}\nGroups:\t10 1000 \nVmPeak:\t99999999 kB\nVmSize:\t{int(addresses + anon + shmem + reserved) // 1024:8} kB\n"
                                                      f"VmRSS:\t{int(files + anon + shmem) // 1024:8} kB\nRssAnon:\t{anon // 1024:8} kB\nRssFile:\t{int(files) // 1024:8} kB\nRssShmem:\t{shmem // 1024:8} kB\nThreads:\t3\n".encode())

    def gone(self, name):
        for file in (self.apps / name).iterdir():
            file.unlink()
        (self.apps / name).rmdir()

    def swap(self, name):
        return (self.apps / name / "memory.swap.max").read_text().strip()

    def look(self, seen=None):
        self.held, self.played = self.m.look(self.apps, {} if seen is None else seen, self.held if self.held or self.played else None)    # as on() does it
        return self.held


@pytest.fixture
def pc(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("tgos_game_memory", str(PROGRAM))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_game_memory", loader))
    monkeypatch.setattr("sys.dont_write_bytecode", True)
    loader.exec_module(m)
    assert (m.CGROUP, m.PROC) == (Path("/sys/fs/cgroup"), Path("/proc"))                                                          # the real places, before they are replaced
    pc = Pc(tmp_path, m)
    monkeypatch.setattr(m, "CGROUP", tmp_path); monkeypatch.setattr(m, "PROC", pc.proc)
    monkeypatch.delenv("EXIT_CODE", raising=False); monkeypatch.delenv("EXIT_STATUS", raising=False)
    monkeypatch.setattr(m.time, "monotonic", lambda: pc.clock)

    def sleep(seconds):
        pc.passes(seconds); pc.sleeps += 1
        assert pc.clock < 87400, "it does not end"
        if pc.each:
            pc.each()
        if pc.rounds and pc.sleeps % m.TIMES == 0:                                                                                # one entry for each look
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


@pytest.mark.parametrize("anon, shmem, swapped, stays", [(23.5, 0, 0, True), (23.7, 0, 0, False), (20, 0, 3, True), (20, 0, 4, False), (12, 12, 0, False), (12, 11, 0, True)])
def test_games_that_leave_too_little_for_the_rest_may_go_there(pc, capsys, anon, shmem, swapped, stays):
    """With no way out the kernel would end such a game. What lies in the swap already counts, or the answer would change with each look; files do not, they can be read again."""
    pc.group(GAME, anon * GIB, shmem * GIB, swapped * GIB, files=9 * GIB)
    assert (len(pc.look()), len(pc.look())) == (stays, stays)
    assert pc.swap(GAME) == ("0" if stays else "max")
    assert capsys.readouterr().out.count("only 24166 MiB can stay out of the swap") == (not stays)


@pytest.mark.parametrize("total, system, room", [
    (7.6, 1.1, 4.0), (7.6, 3.1, 2.0),                                                                                             # 8 GB: with a card of its own, and a laptop whose graphics share the memory
    (15.5, 1.5, 10.9), (15.0, 5.8, 6.2),                                                                                          # 16 GB: the same two
    (31.3, 2.4, 22.64), (62.6, 3.0, 47.08)])
def test_the_bound_is_what_remains_beside_the_driver_and_the_other_programs(pc, total, system, room):
    pc.memory(total, system)
    assert pc.m.room() / GIB == pytest.approx(room, abs=0.01)


def test_neither_programs_nor_files_nor_the_store_of_the_swap_move_the_bound(pc):
    """zram's store is as large as the shortage is: if it counted as the driver's, a game would be let go exactly then."""
    before = pc.m.room()
    pc.memory(32, 2, zram=4, anon=20, files=4)
    assert abs(pc.m.room() - before) < 2 * MIB


def test_what_the_graphics_driver_keeps_without_need_does_not_count(pc):
    """After a level change the driver holds pages that the game gave back. The kernel can take them at any time."""
    before = pc.m.room(); pc.memory(32, 4)
    assert before - pc.m.room() == 2 * GIB
    with (pc.proc / "meminfo").open("a") as f:
        f.write(f"GPUActive:      {1 << 20} kB\nGPUReclaim:     {2 << 20} kB\n")
    assert pc.m.room() == before


def test_two_games_count_together_and_the_answer_can_change(pc):
    seen = {}
    pc.group(GAME, 12 * GIB); pc.look(seen)
    assert pc.swap(GAME) == "0"
    pc.group(OTHER, 12 * GIB, swap="0"); pc.look(seen)
    assert pc.swap(GAME) == pc.swap(OTHER) == "max"
    pc.gone(OTHER); pc.look(seen)
    assert pc.swap(GAME) == "0"


@pytest.mark.parametrize("sizes, changes", [((23.4, 23.8), 1), ((22.0, 25.0), 11)], ids=["a little: once", "much: it does fit each time"])
def test_a_need_that_swings_around_the_bound_does_not_change_the_setting_with_each_look(pc, sizes, changes):
    """Once let go, the games are kept out of the swap again when a 64th of the memory is free below the bound (KI-566)."""
    seen, was = {}, []
    for n in range(12):
        pc.group(GAME, sizes[n % 2] * GIB, swap=was[-1] if was else "max"); pc.look(seen); was.append(pc.swap(GAME)); pc.passes(2)
    assert was[0] == "0" and sum(a != b for a, b in zip(was, was[1:])) == changes and pc.played == [pc.apps / GAME]              # it is played all the time
    pc.group(GAME, 23.0 * GIB, swap=was[-1]); pc.look(seen)
    assert pc.swap(GAME) == "0"


def test_a_game_that_was_only_left_open_comes_back_without_a_margin(pc, monkeypatch, capsys):
    """The margin is for games that were too large. One just below the bound that was paused is kept out of the swap as soon as it is played again (KI-566)."""
    monkeypatch.setattr(pc.m, "IDLE", 10); pc.group(GAME, 23.3 * GIB); at = []
    def then(cores): return lambda: (at.append(pc.swap(GAME)), pc.work.update({GAME: cores}))
    pc.rounds = [then(1.0)] * 3 + [then(0.0)] * 10 + [then(1.0)] * 4 + [lambda: pc.group(GAME, populated=0)]
    pc.m.on()
    assert (at[2], at[12], at[-1]) == ("0", "max", "0") and "the games need" not in capsys.readouterr().out


@pytest.mark.parametrize("system, need, said", [(5.05, None, ""), (5.05, 0, ""), (6.0, 1, "the games need 1024 MiB, and only 0 MiB can stay out of the swap: they may go there\n")], ids=["no game", "one that has just ended", "a game, and less than nothing left"])
def test_what_is_said_when_there_is_no_room_at_all(pc, capsys, system, need, said):
    """A small PC, its graphics have most of the memory: the bound is 51 MiB or below 0. Without a game that needs something there is nothing to say (KI-566)."""
    pc.memory(7.6, system); seen = {}
    if need is not None: pc.group(GAME, need * GIB)
    pc.held = []; pc.played = [pc.apps / GAME]; pc.look(seen); pc.look(seen)                                                      # a game was too large just before
    assert capsys.readouterr().out == said


def account(pc, number):
    """The folder of the apps of another person who is logged in at the same time."""
    apps = pc.apps.parents[2] / f"user-{number}.slice/user@{number}.service/app.slice"; apps.mkdir(parents=True, exist_ok=True)
    return apps


@pytest.mark.parametrize("second", [100, 1001], ids=["sorts first", "sorts last"])
@pytest.mark.parametrize("starts", ["mine first", "theirs first", "at the same moment"])
@pytest.mark.parametrize("gib, held", [(14, 1), (8, 2)])
def test_the_games_of_two_accounts_share_one_bound(pc, second, starts, gib, held):
    """Switch user: each game fits, and both together do not. One stays out of the swap, always the same one, and the other comes when that one has ended (KI-566)."""
    mine, state = pc.apps, {}; theirs = account(pc, second); order = [mine, theirs] if starts != "theirs first" else [theirs, mine]
    def turn(apps):
        pc.apps = apps; seen, before = state.get(apps, ({}, None)); state[apps] = seen, pc.m.look(apps, seen, before)[0]
    swap = lambda: [(apps / GAME / "memory.swap.max").read_text().strip() for apps in order]                                      # noqa: E731
    for apps in order:
        pc.apps = apps; pc.group(GAME, gib * GIB)
    turn(order[0])
    if starts == "at the same moment":
        (order[0] / GAME / "memory.swap.max").write_text("max"); turn(order[1]); (order[0] / GAME / "memory.swap.max").write_text("0"); assert swap() == ["0", "0"]
    was = []
    for _ in range(6):
        for apps in order:
            turn(apps); was.append(swap())
    assert {tuple(x) for x in was[2:]} == {tuple(was[-1])} and was[-1].count("0") == held                                          # nobody changes anymore
    if held == 1:
        assert starts == "at the same moment" or was[-1] == ["0", "max"]                                                           # the one that was there first, when both appear at their full size
        winner = order[was[-1].index("0")]; assert starts != "at the same moment" or winner == min(order)                            # else the one whose folder sorts first
        pc.apps = winner; pc.gone(GAME); turn([x for x in order if x != winner][0])
        assert [(x / GAME / "memory.swap.max").read_text().strip() for x in order if x != winner] == ["0"]


def test_what_another_account_does_not_keep_out_of_the_swap_does_not_count(pc):
    mine = pc.apps; pc.apps = account(pc, 1001); pc.group(GAME, 20 * GIB); pc.group("app-steam-app570-3.service", 20 * GIB, swap=0); (pc.apps / "app-steam-app570-9.scope").mkdir()
    pc.group(OTHER, 20 * GIB, swap=5)                                                                                             # an amount that somebody has set
    pc.apps = mine; pc.group(GAME, 14 * GIB, swap=0); pc.look()                                                                   # and a game of one's own counts once
    assert pc.swap(GAME) == "0"


def test_two_games_of_another_account_count_together_with_all_that_they_need(pc, capsys):
    mine = pc.apps; pc.apps = account(pc, 1001); pc.group(GAME, 5 * GIB, swap=0); pc.group(OTHER, 1 * GIB, shmem=4 * GIB, swap=0)
    pc.apps = mine; pc.group(GAME, 14 * GIB); pc.look()
    assert pc.swap(GAME) == "max"
    pc.group(GAME, 6 * GIB); pc.rounds = [lambda: pc.group(GAME, populated=0)]; pc.m.on()
    assert "it stays out of the swap while it needs 13926 MiB at most" in capsys.readouterr().out                                 # and the first line of the journal knows it


@pytest.mark.parametrize("need, comes_back", [(23.15, False), (23.05, True)])
def test_the_margin_is_a_64th_of_the_memory(pc, need, comes_back):
    pc.group(GAME, 24 * GIB); seen = {}; pc.look(seen); pc.group(GAME, need * GIB); pc.look(seen)
    assert (pc.swap(GAME) == "0") is comes_back


def test_the_margin_holds_in_the_running_program(pc):
    sizes, was = [23.4, 23.8] * 6, []
    def next_size(): was.append(pc.swap(GAME)); pc.group(GAME, sizes.pop() * GIB, swap=was[-1]) if sizes else pc.group(GAME, populated=0)
    pc.group(GAME, 23.4 * GIB); pc.rounds = [next_size] * 13; pc.m.on()
    assert was[0] == "0" and sum(a != b for a, b in zip(was, was[1:])) == 1


def test_a_small_game_that_was_left_open_keeps_its_place_beside_a_later_account(pc, monkeypatch):
    monkeypatch.setattr(pc.m, "IDLE", 10); mine, theirs, at = pc.apps, account(pc, 1001), []
    pc.group(GAME, 2 * GIB, cores=0)
    def theirs_starts(): pc.apps = theirs; pc.group(OTHER, 22 * GIB, swap=0); pc.apps = mine
    pc.rounds = [nothing] * 8 + [theirs_starts] + [lambda: at.append(pc.swap(GAME))] * 3 + [lambda: pc.group(GAME, populated=0)]; pc.m.on()
    assert at[1:] == ["0", "0"]


def test_a_game_that_has_ended_is_not_played(pc):
    pc.group(GAME, 6 * GIB); seen = {}; pc.look(seen); pc.gone(GAME); pc.look(seen)
    assert pc.played == []


def test_a_small_game_counts_too(pc):
    pc.group(GAME, 60 * MIB); pc.look()
    assert pc.swap(GAME) == "0"


def test_a_game_that_was_only_left_open_may_go_there_and_comes_back(pc, capsys):
    """Paused in the menu it draws on and counts as played. Behind other windows or stopped it uses next to nothing, and the programs in use need the memory."""
    pc.group(GAME, 6 * GIB); pc.group(OTHER, 4 * GIB, cores=0.19)
    at = {}

    def note():
        at.setdefault(pc.swap(OTHER), pc.clock); at[f"last {pc.swap(OTHER)}"] = pc.clock
        if pc.clock == 86400 + 400:
            pc.work[OTHER] = 0.21
        if pc.clock == 86400 + 420:
            pc.group(GAME, populated=0); pc.group(OTHER, populated=0, swap=pc.swap(OTHER))
    pc.each = note
    pc.m.on()
    assert at["max"] - 86400 == pytest.approx(300, abs=2.1) and at["last max"] - 86400 == pytest.approx(402, abs=2.1) and pc.swap(GAME) == "0"
    assert capsys.readouterr().out.count("is only left open") == 1


@pytest.mark.parametrize("gib, stays", [(3.1, True), (3.3, False)])
def test_a_small_game_that_needs_little_of_the_processor_counts_as_played(pc, gib, stays):
    """A card game at 60 frames a second can stay below a fifth of a core. With less than a tenth of the memory it takes little from the others."""
    pc.group(GAME, gib * GIB, cores=0.05); seen = {}; pc.look(seen); pc.passes(400); pc.look(seen)
    assert pc.swap(GAME) == ("0" if stays else "max")


def test_a_game_that_was_only_left_open_does_not_count_against_the_one_that_is_played(pc):
    pc.group(GAME, 14 * GIB); pc.group(OTHER, 14 * GIB, cores=0.0); seen = {}
    for _ in range(149):
        assert pc.look(seen) == []; pc.passes(2)
    pc.passes(2)
    assert [g.name for g in pc.look(seen)] == [GAME] and pc.swap(GAME) == "0" and pc.swap(OTHER) == "max"


def test_one_busy_moment_counts_as_played(pc):
    pc.group(GAME, 6 * GIB, cores=0); seen = {}
    pc.look(seen); pc.passes(298); pc.work[GAME] = 0.5; pc.look(seen); pc.passes(2); pc.look(seen)
    pc.work[GAME] = 0; pc.passes(290); pc.look(seen)
    assert pc.swap(GAME) == "0"


def test_the_processes_of_a_game_are_not_the_kernels_first_choice(pc):
    """A person's programs have the score 200. Another score was given on purpose, and other programs keep theirs."""
    for pid, score in ((1, 200), (2, 200), (3, 0), (4, 300), (5, -1000), (6, 200), (7, 200)):
        pc.process(pid, score)
    pc.group(GAME, 6 * GIB, pids=(1, 2, 3, 4, 5, 99)); pc.group(BROWSER, 1 * GIB, pids=(6,)); pc.group("app-steam@autostart.service", pids=(7,)); pc.look()
    assert [pc.score(n) for n in range(1, 8)] == ["100", "100", "0", "300", "-1000", "200", "200"]
    assert not (pc.proc / "99").exists()


def test_a_process_that_starts_later_is_seen_too(pc):
    seen = {}; pc.process(1, 200); pc.group(GAME, 6 * GIB, pids=(1,)); pc.look(seen)
    pc.process(2, 200); pc.group(GAME, 6 * GIB, swap="0", pids=(1, 2)); pc.look(seen)
    assert pc.score(2) == "100"


def test_a_process_that_does_not_allow_it_keeps_its_score(pc, monkeypatch):
    pc.process(1, 200); pc.process(2, 200); pc.group(GAME, 6 * GIB, pids=(1, 2)); real = Path.write_text

    def refuse(self, *a, **k):
        if self.parent.name == "1":
            raise PermissionError(errno.EACCES, "x")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "write_text", refuse); pc.look()
    assert (pc.score(1), pc.score(2), pc.swap(GAME)) == ("200", "100", "0")


@pytest.mark.parametrize("name, counts", [("app-steam-app10-5.scope", True), ("app-steam-app3735928559-12.scope", True), ("app-steam-app570-3.service", False), ("x-app-steam-app570-3.scope", False),
                                          ("app-steam-app570-3.scope.d", False), ("app-steam@autostart.service", False), ("app-steam-812.scope", False), ("app-net.lutris.Lutris@4d.service", False)])
def test_which_groups_are_games(pc, name, counts):
    pc.group(name, 1 * GIB); pc.look()
    assert pc.m.a_game_runs(pc.apps) is counts and pc.swap(name) == ("0" if counts else "max")


def test_a_setting_that_systemd_has_taken_away_comes_back(pc):
    """KDE gives the window in front a larger share of the processor, and systemd then writes all settings of that unit again: "max" for this one."""
    pc.group(GAME, 6 * GIB); pc.group(OTHER, 1 * GIB, swap=5, populated=0); at = []

    def systemd():
        at.append(pc.swap(GAME)); pc.group(GAME, 6 * GIB, swap="max", populated=len(at) < 20)
    pc.each = systemd
    pc.m.on()
    assert pc.m.EVERY / pc.m.TIMES == 0.25 and at == ["0"] * len(at) and pc.swap(OTHER) == "5"                                   # a quarter of a second later, not only at the next look


def test_somebody_elses_amount_is_left_alone(pc):
    pc.group(GAME, 6 * GIB, swap=1 * GIB); pc.look(); pc.m.off()
    assert pc.swap(GAME) == str(1 * GIB)


def test_nothing_is_written_when_nothing_changes(pc, monkeypatch):
    pc.process(1, 200); pc.group(GAME, 6 * GIB, pids=(1,)); pc.look()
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


def test_each_game_that_cannot_be_written_is_said(pc, monkeypatch, capsys):
    pc.group(GAME, 6 * GIB); pc.group(OTHER, 1 * GIB)
    monkeypatch.setattr(Path, "write_text", lambda *a, **k: (_ for _ in ()).throw(OSError(errno.EROFS, "x"))); pc.look()
    out = capsys.readouterr().out
    assert GAME in out and OTHER in out


@pytest.mark.parametrize("fault", [errno.ENODEV, errno.ENOENT, errno.EACCES])
def test_a_group_that_goes_while_its_files_are_read_is_no_error(pc, monkeypatch, fault):
    """cgroupfs answers ENODEV, not ENOENT, for a file that was opened before the group went."""
    pc.group(GAME, 6 * GIB); pc.group(OTHER, 1 * GIB); real = Path.read_text

    def gone(self, *a, **k):
        if self.parent.name == GAME:
            raise OSError(fault, "x")
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", gone); pc.look()
    assert pc.m.a_game_runs(pc.apps) is True and pc.swap(OTHER) == "0" and pc.m.off() == 0


def test_it_ends_ten_seconds_after_the_last_game_and_puts_the_setting_back(pc):
    pc.group(GAME, 6 * GIB); pc.group(OTHER, 1 * GIB)
    end = lambda name: lambda: pc.group(name, populated=0, swap=0)                                                                # noqa: E731  (the empty group can stay)
    pc.rounds = [nothing] * 10 + [end(GAME)] + [nothing] * 10 + [end(OTHER)]
    assert pc.m.main(["", "on"]) == 0
    assert pc.clock - 86400 == 21 * 2 + 10 and pc.swap(GAME) == pc.swap(OTHER) == "0"                                                     # the last look that saw it, and ten seconds
    assert pc.m.main(["", "off"]) == 0 and pc.swap(GAME) == pc.swap(OTHER) == "max"


def test_it_looks_during_the_whole_game(pc):
    pc.group(GAME, 6 * GIB)
    at = []
    pc.rounds = [lambda: pc.group(OTHER, 1 * GIB), lambda: at.append(pc.swap(OTHER)), lambda: pc.group(GAME, 24 * GIB, swap=0), nothing, lambda: at.append(pc.swap(GAME)),
                 lambda: (pc.gone(OTHER), pc.group(GAME, populated=0))]
    pc.m.on()
    assert at == ["0", "max"]


def test_a_game_that_starts_in_the_last_second_is_seen(pc):
    pc.rounds = [nothing] * 4 + [lambda: pc.group(GAME, 1 * GIB)] + [nothing] * 9 + [lambda: pc.group(GAME, populated=0)]
    pc.m.on()
    assert pc.clock - 86400 == 14 * 2 + 10


# The last tenth of the swap.

HOG = "app-org.example.Hog-1.scope"
NEW = "app-new-1.scope"


def missed(swap):
    return swap.missed


class Shortage:
    """A PC with a game that is using 2 GiB of files, a browser of 3 GiB and a program of 9 that takes 200 MiB each second. The swap has 1 GiB of 16 left, and half a GiB can
    be had beside these two. Each step is a quarter of a second. What is taken comes from that half GiB first, then from the swap, and after that from the game's files, which must not happen. An app that has all that
    its limit allows is ended, as the kernel does it."""

    def __init__(self, pc, swap_free=1.0, spare=0.5, files=2.0, cold=0.0, hog=200, total=32, swap=None, packed=0.0, hog_had=9.0, blind=False, group=GAME):
        self.pc, self.swap, self.total, self.of_swap, self.packed, self.cold = pc, pc.m.Last(), total, total / 2 if swap is None else swap, packed, cold
        self.was_swapped = 1.0                                                                                                     # the part of an ended program that lay in the swap
        self.left, self.spare, self.files, self.outside = swap_free * GIB, spare * GIB, files * GIB, 0
        self.taken, self.group = 0.0, group                                                                                        # of the game's files, by the kernel; the group that they count for
        self.writer, self.shmem = None, 0                                                                                          # the app that writes files to /tmp: they are shared memory and stay when it ends
        self.blind = blind                                                                                                         # once the swap is full the kernel takes the game's files as soon as others
        self.sizes, self.grows, self.ended = {BROWSER: 3 * GIB, HOG: hog_had * GIB}, {BROWSER: 0, HOG: hog * MIB}, {}
        self.played = [pc.apps / GAME]
        self.step(0)

    def step(self, seconds=0.25, played=None):
        self.pc.clock += seconds
        take = self.outside * seconds
        for name in list(self.sizes):
            self.sizes[name] += self.grows[name] * seconds; take += self.grows[name] * seconds
            if (self.pc.apps / name).exists() and "max" not in (limits := [self.limit(name), self.limit(name, "memory.swap.max")]) and self.sizes[name] > (
                    int(limits[0]) + min(int(limits[1]), int((self.pc.apps / name / "memory.swap.current").read_text()) + self.left)):
                self.ended[name] = self.pc.clock; back = min(self.sizes.pop(name), 2 * GIB) * (name != self.writer); self.pc.gone(name)
                self.left += back * self.was_swapped; self.spare += back * (1 - self.was_swapped)
        if self.blind and self.left < 1:
            self.files -= take / 2; self.taken += take / 2; take /= 2
        self.spare, take = max(self.spare - take, 0), max(take - self.spare, 0)
        self.left, take = max(self.left - take / (1 - self.packed), 0), max(take - self.left * (1 - self.packed), 0)
        self.taken += min(take, self.files); self.files = max(self.files - take, 0)
        for name, size in self.sizes.items():
            kept = {f: self.limit(name, f) for f in ("memory.max", "memory.swap.max")} if (self.pc.apps / name).exists() else {}
            swapped = int(size) // 4 // 4096 * 4096
            files = int(size - swapped) if name == self.writer else 0; self.shmem = files or self.shmem
            self.pc.group(name, size - swapped - files, files, swapped=swapped)
            for file, value in kept.items():
                (self.pc.apps / name / file).write_text(value + "\n")
        self.meminfo()
        self.swap.look(self.pc.apps, self.played if played is None else played)

    def meminfo(self):
        self.pc.stolen = 50 * GIB + self.taken
        self.pc.group(GAME, 6 * GIB, files=int(self.files) if self.group == GAME else 0, swap="0", pids=(4711, 4712, 4713))
        self.pc.maps(4711, 0.03 * GIB, 3 * GIB); self.pc.maps(4712, self.files, self.files + self.taken + 1 * GIB, 6 * GIB)       # the game and a helper; a third process has just ended
        self.pc.memory(self.total, 2, zram=(self.of_swap - self.left / GIB) * self.packed, swap_free=self.left / GIB, available=(self.spare + self.files) / GIB + self.cold, swap=self.of_swap)
        with (self.pc.proc / "meminfo").open("a") as f:
            f.write(f"Shmem:  {self.shmem // 1024} kB\n")

    def steps(self, n):
        for _ in range(n):
            self.step()

    def until_a_limit(self, name=HOG):
        for n in range(1, 1200):
            self.step()
            if name in self.ended or self.limit(name) != "max":
                return n / 4
        return None

    def limit(self, name, file="memory.max"):
        return (self.pc.apps / name / file).read_text().strip()

    def marked(self, name):
        return self.pc.m.CAPPED in os.listxattr(self.pc.apps / name)


@pytest.mark.parametrize("name", ["app-org.example.Hog-1.scope", "app-org.example.Hog@1f.service"])
def test_the_app_that_would_take_the_files_of_the_game_may_take_what_is_left_and_no_more(pc, capsys, monkeypatch, name):
    """The kernel ends it in its own group then, and the game has all of its files."""
    monkeypatch.setattr(sys.modules[__name__], "HOG", name)
    s = Shortage(pc); assert s.until_a_limit(name) == 4                                                                           # 800 MiB more, and 736 are left: 512 of the half GiB are gone, and 288 of the swap
    more = [round((int(s.limit(name, f"memory.{x}max")) - int((pc.apps / name / f"memory.{x}current").read_text())) / MIB) for x in ("", "swap.")]
    assert more == [64, 736 - 64]                                                                                                 # nearly all in the swap, where it is
    assert (s.limit(BROWSER), s.limit(GAME), s.limit(BROWSER, "memory.swap.max"), s.marked(name), s.marked(BROWSER)) == ("max", "max", "max", True, False)
    assert capsys.readouterr().out == f"{name} has grown by 800 MiB in 4 s, and 736 MiB are left: it may take that and no more\n"
    both = lambda: int(s.limit(name)) + int(s.limit(name, "memory.swap.max"))                                                     # noqa: E731
    at = both(); s.steps(12)
    assert both() == pytest.approx(at, abs=70 * MIB) and s.limit(BROWSER) == "max" and capsys.readouterr().out == ""              # no more than at first, once, and nobody else for it
    s.steps(12)
    assert list(s.ended) == [name] and s.files > 1.9 * GIB


def test_files_that_the_kernel_has_taken_from_the_game_are_not_what_is_left(pc):
    """It does not take other files first. In a whole TGOS the limit grew with each of the game's files that was gone, and the program at the limit took the rest too (E-562)."""
    s = Shortage(pc, swap_free=0.6, spare=1.0, files=0.8, blind=True); s.left = 0; s.steps(60)
    assert list(s.ended) == [HOG] and s.spare + s.files > 0.75 * GIB and s.files > 0.3 * GIB


def test_files_that_the_game_has_given_back_can_be_had(pc):
    """A new level: the game no longer maps 1.5 GiB of its files. A browser that needs 1.2 of them lives (sixth review)."""
    s = Shortage(pc, swap_free=0.4, spare=0, hog=0, files=2.5, total=16); s.steps(40)
    s.files = 1.0 * GIB; s.spare = 1.5 * GIB; s.steps(80)
    s.grows[BROWSER] = 150 * MIB; s.steps(32); s.grows[BROWSER] = 0; s.steps(40)
    assert s.ended == {} and s.files == 1 * GIB


def test_what_the_kernel_has_taken_is_forgotten_when_the_game_does_not_need_it(pc):
    s = Shortage(pc, hog=0, files=2.0, spare=0); s.steps(8); assert missed(s.swap) == 0
    s.files = 1.0 * GIB; s.taken += 1.0 * GIB; s.spare = 0; s.steps(8); assert missed(s.swap) == pytest.approx(1 * GIB, rel=0.08)
    s.steps(480); assert missed(s.swap) == pytest.approx(0.5 * GIB, rel=0.08)                                                       # after two minutes half of it
    s.files = 1.25 * GIB; s.steps(8); assert missed(s.swap) == pytest.approx(0.25 * GIB, rel=0.25)                                  # what has come back is not missed
    s.files = 2.0 * GIB; s.steps(8); assert missed(s.swap) == 0
    s.files = 1.0 * GIB; s.taken += 1.0 * GIB; s.steps(8); s.step(played=[]); assert (missed(s.swap), s.swap.missing, s.swap.files) == (0, {}, {})      # and the next game begins anew


def test_the_games_files_count_wherever_they_were_read_first(pc):
    """The kernel counts a file for the group that read it first. At the second start of a game that is a group that is gone, and after an update it is Steam's. The game's own number is 0 then."""
    s = Shortage(pc, group=None, spare=0.4, blind=True); s.steps(80)
    assert list(s.ended) == [HOG] and s.files > 1.7 * GIB


def test_the_files_of_another_app_are_not_the_games(pc):
    """An app that maps a file of 3 GiB was closed and opened again. Its files count for a group that is gone, like those of a game at its second start (seventh review)."""
    s = Shortage(pc, swap_free=0.4, spare=3, hog=0); (pc.apps / "memory.stat").write_text(f"file_mapped {5 * GIB}\npgsteal 0\n"); pc.group(OTHER, files=3 * GIB); s.steps(4)
    s.sizes[NEW], s.grows[NEW] = 0, 250 * MIB; s.steps(44); s.grows[NEW] = 0; s.steps(20)
    assert s.ended == {} and s.files == 2 * GIB and s.swap.use(pc.apps, s.played, pc.clock) == pytest.approx(2 * GIB, abs=4096)    # nor those of a game that nobody plays


def test_the_files_of_one_process_stand_for_the_game(pc):
    """The others map the same ones. A launcher that has ended, or a game that has just begun, gives nothing back and misses nothing."""
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1, 2, 3))
    pc.maps(1, 300 * MIB, 1 * GIB); pc.maps(2, 200 * MIB, 1 * GIB)
    assert (swap.use(pc.apps, game, 1), missed(swap)) == (300 * MIB, 0)
    pc.maps(2, 900 * MIB, 4 * GIB); assert (swap.use(pc.apps, game, 2), missed(swap)) == (900 * MIB, 0)
    shutil.rmtree(pc.proc / "1"); assert (swap.use(pc.apps, game, 3), missed(swap)) == (900 * MIB, 0)
    pc.maps(3, 300 * MIB, 1 * GIB); pc.maps(2, 100 * MIB, 4 * GIB); pc.takes(800 * MIB); swap.use(pc.apps, game, 4)
    assert missed(swap) / MIB == pytest.approx(800, abs=1)                                                                         # another one has more files now, but the game has been using 900


def test_what_two_processes_lose_counts_when_they_are_the_largest_in_turns(pc):
    """Both map the game's files, and the kernel takes them from both. A process number that comes again belongs to a new process, and a new process has lost nothing."""
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1, 2)); size = 2000
    for n in range(20):
        pc.maps(1 + n % 2, size * MIB, 6 * GIB); pc.maps(2 - n % 2, (size - 1) * MIB, 6 * GIB); swap.use(pc.apps, game, n * 0.01); size -= 50; pc.takes(50 * MIB)
    assert missed(swap) / MIB == pytest.approx(950, abs=40)
    shutil.rmtree(pc.proc / "1"); swap.use(pc.apps, game, 0.21); assert missed(swap) / MIB == pytest.approx(950, abs=40)           # the other one has lost the same files
    shutil.rmtree(pc.proc / "2"); swap.use(pc.apps, game, 0.22); assert missed(swap) == 0
    pc.maps(1, 100 * MIB, 8 * GIB); pc.takes(2000 * MIB); swap.use(pc.apps, game, 0.23); assert missed(swap) == 0
    pc.maps(2, 400 * MIB, 8 * GIB); pc.takes(2000 * MIB); swap.use(pc.apps, game, 0.24); assert missed(swap) == 0


@pytest.mark.parametrize("back", [0, 40], ids=["the launcher does nothing", "the launcher reads its files again"])
def test_what_a_launcher_has_lost_does_not_count_beside_the_game(pc, back):
    """The launcher has the most files, and the kernel takes 400 of its 500 MiB. Then the game itself begins and maps 1.5 GiB (review of the last repairs)."""
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1, 2)); pc.maps(1, 500 * MIB, 2 * GIB); pc.maps(2, 50 * MIB, 6 * GIB); swap.use(pc.apps, game, 1)
    pc.maps(1, 100 * MIB, 2 * GIB); pc.takes(400 * MIB); swap.use(pc.apps, game, 1.25); assert missed(swap) / MIB == pytest.approx(400, abs=1)
    for n in range(1, 16):
        pc.maps(2, 100 * n * MIB, 6 * GIB); pc.maps(1, min(100 + back * n, 500) * MIB, 2 * GIB); files = swap.use(pc.apps, game, 1.25 + n / 4)
    assert (files, missed(swap)) == (1500 * MIB, 0)


def test_a_launcher_that_has_its_files_again_misses_nothing(pc):
    """The game has more files and loses none of them."""
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1, 2)); pc.maps(2, 600 * MIB, 6 * GIB); pc.maps(1, 500 * MIB, 2 * GIB); swap.use(pc.apps, game, 1)
    pc.maps(1, 100 * MIB, 2 * GIB); pc.takes(400 * MIB); assert (swap.use(pc.apps, game, 1.25), missed(swap)) == (600 * MIB, 0)
    for n in range(1, 9):
        pc.maps(1, (100 + 50 * n) * MIB, 2 * GIB); assert (swap.use(pc.apps, game, 1.25 + n / 4), missed(swap)) == (600 * MIB, 0)


def test_files_that_have_come_back_are_not_missed_by_another_process(pc):
    """Two processes with the same files have the most in turns while the kernel takes 950 MiB, and then all of them come back."""
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1, 2)); size = 2000
    for n in range(42):
        first = 1 + n % 2 if n < 20 else 1; pc.maps(first, size * MIB, 6 * GIB); pc.maps(3 - first, (size - 1) * MIB, 6 * GIB); swap.use(pc.apps, game, n / 4)
        if n < 19: size -= 50; pc.takes(50 * MIB)
        elif n == 19: assert missed(swap) / MIB == pytest.approx(950, abs=30)
        else: size = min(size + 50, 2000)
    assert missed(swap) < 2 * MIB


@pytest.mark.parametrize("then", ["a level ends", "the game ends"])
def test_what_has_come_back_to_the_game_is_not_missed_for_a_helper(pc, then):
    """Both map the same 2000 MiB, and the kernel takes 1000. The game reads them again, and the helper does nothing. When the game has fewer files than the helper, the helper stands for the game: with the 1000 that it has (second review of the last repairs)."""
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1, 2)); pc.maps(1, 2000 * MIB, 8 * GIB); pc.maps(2, 2000 * MIB, 4 * GIB); swap.use(pc.apps, game, 1)
    pc.maps(1, 1000 * MIB, 8 * GIB); pc.maps(2, 1000 * MIB, 4 * GIB); pc.takes(1000 * MIB); swap.use(pc.apps, game, 1.25); assert missed(swap) / MIB == pytest.approx(1000, abs=2)
    for n in range(1, 11):
        pc.maps(1, (1000 + 100 * n) * MIB, 8 * GIB); assert swap.use(pc.apps, game, 1.25 + n / 4) + missed(swap) == pytest.approx(2000 * MIB, rel=0.02)
    if then == "a level ends": pc.maps(1, 400 * MIB, 8 * GIB - 1600 * MIB)
    else: shutil.rmtree(pc.proc / "1")
    assert (swap.use(pc.apps, game, 4), missed(swap)) == (1000 * MIB, 0)


@pytest.mark.parametrize("rate", [80, 150, 200, 300, 500])
def test_the_first_app_is_ended_while_the_program_looks(pc, rate):
    """Its memory is free then, but the numbers were read before that. The next app must not get the smallest limit from them (review of the last repairs)."""
    s = Shortage(pc, total=8, swap_free=0.3, spare=0.1, hog=80); assert s.until_a_limit(HOG); s.grows[HOG], s.grows[BROWSER] = 0, rate * MIB; real, done = s.swap.use, []
    def use(*asked):
        files = real(*asked)
        if not done and s.taken > 40 * MIB:
            done.append(s.limit(BROWSER)); s.left += s.sizes.pop(HOG) / 4; pc.gone(HOG)
        return files
    s.swap.use = use
    while not done: s.step(); assert not s.ended
    s.steps(8); assert BROWSER not in s.ended


def test_the_files_of_two_games_and_of_kde_add_up(pc):
    pc.group(GAME, pids=(1,)); pc.maps(1, 300 * MIB, 1 * GIB); pc.group(OTHER, pids=(2,)); pc.maps(2, 200 * MIB, 1 * GIB)
    kwin = pc.apps.parent / "session.slice/plasma-kwin_wayland.service"; kwin.mkdir(parents=True); (kwin / "cgroup.procs").write_text("3\n"); pc.maps(3, 50 * MIB, 1 * GIB)
    assert pc.m.Last().use(pc.apps, [pc.apps / GAME, pc.apps / OTHER], 1) == 550 * MIB


def test_what_the_kernel_has_taken_from_kde_counts_at_the_next_looks_too(pc):
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1,)); pc.maps(1, 300 * MIB, 1 * GIB); desk = pc.apps.parent / "session.slice"; desk.mkdir()
    (desk / "memory.stat").write_text(f"file_mapped {400 * MIB}\n"); swap.use(pc.apps, game, 1)
    (desk / "memory.stat").write_text(f"file_mapped {100 * MIB}\n"); pc.takes(300 * MIB)
    for n in range(4):
        assert swap.use(pc.apps, game, 1.25 + n / 4) == 400 * MIB and missed(swap) / MIB == pytest.approx(300, abs=3)


@pytest.mark.parametrize("change, taken, lost", [
    (dict(), 1024, 1024), (dict(anon=1 * GIB), 1024, 1024), (dict(shmem=1 * GIB), 1024, 1024), (dict(addresses=5 * GIB), 1024, 0), (dict(addresses=5.5 * GIB), 1024, 512), (dict(addresses=9 * GIB), 4000, 1024),
    (dict(), 300, 300), (dict(addresses=5 * GIB, anon=2 * GIB, reserved=3 * GIB), 0, 0), (dict(addresses=6 * GIB), 0, 0), (dict(anon=4 * GIB, reserved=1 * GIB), 1024, 1024)],
    ids=["the kernel, and nothing else happens", "the game frees memory of its own", "or shared memory", "it has given the files back", "a half of them", "and it has mapped new ones", "the kernel has taken less than that",
         "a level ends, and the game keeps the addresses of its own memory", "it maps another file instead", "it fills memory that it had reserved"])
def test_who_has_taken_the_files(pc, change, taken, lost):
    """Of 2 GiB of files one is gone. When the game gives files back its address space shrinks, and when the kernel takes them it does not. A game can keep the addresses of memory that it has given back (eighth review)."""
    swap, game = pc.m.Last(), [pc.apps / GAME]; pc.group(GAME, pids=(1,)); before = dict(files=2 * GIB, addresses=6 * GIB, anon=3 * GIB, shmem=2 * GIB, reserved=2 * GIB)
    pc.maps(1, **before); swap.use(pc.apps, game, 1); pc.takes(taken * MIB)
    pc.maps(1, **before | dict(files=1 * GIB) | change); swap.use(pc.apps, game, 1.01)
    assert missed(swap) / MIB == pytest.approx(lost, abs=1)
    pc.maps(1, **before | dict(files=0.9 * GIB, addresses=1 * GIB)); pc.takes(taken * MIB); swap.use(pc.apps, game, 1.02)
    assert missed(swap) / MIB == pytest.approx(lost, abs=1)                                                                       # more than its files goes: what was missed before still is


def test_a_process_whose_name_was_cut_in_the_middle_of_a_letter(pc):
    """Windows games keep the name of their program. The kernel cuts it after 15 bytes, and a letter outside of English has two or more."""
    pc.group(GAME, 6 * GIB, pids=(1, 2, 3)); pc.maps(1, 7 * MIB, 9 * MIB, name="ЛетоВДеревне.exe"); pc.process(1, 200); pc.process(2, 200); (pc.proc / "2/status").write_text("Name:\tended\nThreads:\t1\n")
    with pytest.raises(UnicodeDecodeError):
        (pc.proc / "1/status").read_text(encoding="utf-8")
    assert pc.m.mapped(pc.apps / GAME) == {"1": (7 * MIB, 0, 9 * MIB)}                                                                 # the second has ended and waits for its parent, the third is gone


def test_what_can_be_had_beside_the_games_files_is_part_of_what_is_left(pc):
    s = Shortage(pc, swap_free=1.0, spare=1.5, hog=400); s.until_a_limit()
    had = pc.m.numbers(pc.apps / HOG / "memory.stat")["anon"]
    assert (int(s.limit(HOG)) - had) / MIB == pytest.approx(s.spare / MIB, abs=1) and s.spare > 200 * MIB
    s.steps(40)
    assert HOG in s.ended and s.files == 2 * GIB


@pytest.mark.parametrize("swap_free, back, total, more", [(1.0, 0.3, 32, [64, 736 - 64]), (0, 0, 32, [64, 0]), (0, 0, 8, [16, 0])], ids=["the kernel keeps a reserve", "nothing is left", "nor on a small PC"])
def test_the_limit_when_nothing_can_be_had_beside_the_games_files(pc, swap_free, back, total, more):
    """MemAvailable leaves out the kernel's own reserve, so it can be less than the files in use. That is no debt of the swap. And an app that runs away with nothing left may take a 512th of the memory."""
    s = Shortage(pc, swap_free=swap_free, spare=0.5 if swap_free else 0, total=total); memory = pc.memory
    pc.memory = lambda *a, **k: memory(*a, **k | {"available": k["available"] - back * (s.spare == 0)})
    s.until_a_limit()
    assert [round((int(s.limit(HOG, f"memory.{x}max")) - int((pc.apps / HOG / f"memory.{x}current").read_text())) / MIB) for x in ("", "swap.")] == more


def test_what_was_seen_before_the_last_tenth_counts(pc):
    """On a small PC the last tenth is gone in two seconds. The sizes are known by then, because they are taken from the last quarter on."""
    s = Shortage(pc, swap_free=3.4, spare=0)
    assert s.until_a_limit() == 9.25 and s.left / GIB == pytest.approx(1.6, abs=0.03)                                             # at once when the last tenth begins: ten seconds' growth is more than that


def test_a_slower_one_is_stopped_later(pc):
    s = Shortage(pc, swap_free=1.7, spare=0, hog=20)
    assert s.until_a_limit() == pytest.approx(76, abs=2) and s.left / MIB == pytest.approx(220, abs=30)


@pytest.mark.parametrize("hog, total", [(4, 32), (2, 32), (1, 32), (0.6, 32), (9, 64), (5, 64), (1.2, 64), (2, 16), (0.4, 16)])
def test_a_leak_gets_a_limit_when_nothing_is_left(pc, capsys, hog, total):
    """A program that takes 1 MiB each second fills the swap in hours, and then it takes the game's files bit by bit."""
    s = Shortage(pc, swap_free=0.05, spare=0, hog=hog, total=total); s.until_a_limit()
    assert HOG not in s.ended and s.left < 150 * MIB
    while not s.ended:
        s.step(); assert pc.clock < 87000
    assert list(s.ended) == [HOG] and s.files > 1.7 * GIB and len(capsys.readouterr().out.splitlines()) < 6                        # not one limit after the other


@pytest.mark.parametrize("change", [dict(spare=2), dict(files=0, spare=2.5), dict(hog=1)], ids=["other files can go first", "the game has no files", "it grows slowly"])
def test_as_long_as_there_is_enough_no_app_gets_a_limit(pc, capsys, change):
    s = Shortage(pc, **change); s.steps(13)
    assert (s.limit(HOG), s.marked(HOG), capsys.readouterr().out) == ("max", False, "")
    if "hog" in change:
        s.grows[HOG] = 0.3 * MIB; s.left, s.spare = 0, 0; s.steps(200)
        assert s.limit(HOG) == "max"                                                                                              # nothing is left, but 3 MiB in ten seconds can be anybody


@pytest.mark.parametrize("had, left, ends, said", [(500, 500, True, True), (500, 0, True, False), (500, 100, True, False), (200, 200, True, False), (500, 500, False, False)],
                         ids=["files that stay", "memory that goes with it", "most of it goes", "a little", "only the limit has gone"])
def test_only_what_an_ended_app_has_left_in_the_memory_is_said(pc, capsys, had, left, ends, said):
    """Shared memory of an app with a limit that has ended. Files read from the disk don't count, nor does an app without a limit (KI-566)."""
    last = pc.m.Last(); pc.group(HOG, 1 * GIB, shmem=had * MIB, files=2 * GIB); pc.group(NEW, 1 * GIB, shmem=1 * MIB); pc.group(BROWSER, 1 * GIB, shmem=300 * MIB)
    last.capped = {pc.apps / HOG: (0, 0, []), pc.apps / NEW: (0, 0, [])}; last.left_behind(1 * GIB + had * MIB); pc.gone(BROWSER); pc.gone(NEW)
    if ends: pc.gone(HOG)
    last.capped = {}; last.left_behind(1 * GIB + left * MIB); last.left_behind(1 * GIB + left * MIB)
    out = capsys.readouterr().out; assert out.count("has ended at its limit") == out.count(f"{HOG} has ended at its limit, and at least 0.5 GiB of shared memory that it had are still in use") == said


@pytest.mark.parametrize("rate, room", [(0, False), (0, True), (1000, False), (4000, False)], ids=["slowly", "and the swap has room again", "in a second", "before the next look"])
def test_the_journal_says_once_that_an_ended_program_has_left_files(pc, capsys, rate, room):
    """A program writes to /tmp until it is ended at its limit. Its files stay, so nothing is free again (KI-566)."""
    s = Shortage(pc, total=8, swap_free=0.35, spare=0.1, hog=0, hog_had=0.5, files=1.0) if rate else Shortage(pc); s.writer = HOG; s.steps(8); s.grows[HOG] = (rate or 200) * MIB; real = pc.gone
    def gone(name): real(name); s.left += 8 * GIB * room
    pc.gone = gone; assert s.until_a_limit()
    while not s.ended: s.step()
    s.steps(20); said = re.findall(r"(\S+) has ended at its limit, and at least ([0-9.]+) GiB of shared memory", capsys.readouterr().out)
    assert [name for name, _ in said] == [HOG] and float(said[0][1]) > 0.3


@pytest.mark.parametrize("total, limit", [(8, 120), (32, 170)])
def test_a_program_that_writes_files_and_is_started_again_costs_the_game_little_each_time(pc, total, limit):
    """Its files fill the memory for good. A version that let the next app take 256 MiB beside them took 400 MiB of the game's files each time instead of 150, and with 8 GiB all of them (KI-566)."""
    small = total == 8; s = Shortage(pc, total=total, swap_free=0.35 if small else 1.0, spare=0.1 if small else 0.5, files=0.5 if small else 2.0, hog_had=1.0 if small else 9.0); s.writer, kept, real = HOG, 0, s.meminfo
    def meminfo(): now = s.shmem; s.shmem += kept; real(); s.shmem = now
    s.meminfo = meminfo; s.until_a_limit()
    while not s.ended: s.step()
    for n in range(4):
        s.left = s.spare = 0; s.steps(48); before = s.files; kept += s.shmem; s.shmem = 0; s.writer = name = f"app-again{n}-1.scope"; s.sizes[name], s.grows[name] = 0.0, 200 * MIB
        while name not in s.ended: s.step()
        assert before - s.files <= limit * MIB


@pytest.mark.parametrize("total", [8, 16, 32])
@pytest.mark.parametrize("need", [500, 950, 1200])
def test_an_app_that_needs_less_than_what_is_left_gets_it(pc, need, total):
    """1.2 GiB are left. A browser that opens its pages again, or a program that starts: it needs NEED MiB in six seconds and then no more. A little later it needs the rest."""
    s = Shortage(pc, swap_free=0.095 * total / 2, spare=1.2 - 0.095 * total / 2, hog=0, total=total, hog_had=2); s.steps(48)
    s.sizes[NEW], s.grows[NEW] = 0, need / 6 * MIB; s.steps(24)
    s.grows[NEW] = 0; s.steps(20); s.grows[NEW] = (1200 - need) / 4 * MIB; s.steps(4); s.grows[NEW] = 0; s.steps(300)
    assert s.ended == {} and s.files == 2 * GIB and (s.limit(NEW) == "max") == (s.left + s.spare > total * GIB / 512 or need < 1200)      # a limit stays when nothing is left


@pytest.mark.parametrize("leak, had, at", [(20, 9, 1), (40, 9, 1.3), (50, 9, 1), (100, 9, 1), (150, 9, 1), (100, 0.1, 1)])
def test_a_browser_that_opens_pages_is_not_taken_for_the_program_that_fills_the_memory(pc, leak, had, at):
    """A program with a leak has filled the swap. In the last tenth the browser takes more than it for six seconds. The leaking one is the larger of the two, or the smaller one."""
    s = Shortage(pc, swap_free=6, spare=0, hog=leak, hog_had=had); s.sizes[HOG] += 4 * GIB; s.sizes[BROWSER] += (had < 1) * 3 * GIB; s.left = 1.6 * GIB
    while s.left > at * GIB:
        s.step(1)
    s.grows[BROWSER] = 120 * MIB; s.steps(24); s.grows[BROWSER] = 0
    while not s.ended:
        s.step(); assert leak < 30 or s.limit(BROWSER) == "max"                                                                    # a slow one takes too little: at the end the browser gets one too, and needs no more
    assert list(s.ended) == [HOG] and s.files > 1.7 * GIB


def test_a_browser_gets_no_limit_for_a_slow_leak_as_long_as_something_is_left(pc):
    """The leak has taken 11 GiB since the swap was half full, and only 20 MiB each second of the last ten. The browser opens pages for six seconds."""
    s = Shortage(pc, swap_free=6, spare=0, hog=20); s.sizes[HOG] += 11 * GIB; s.left = 1.5 * GIB; s.steps(40)
    s.grows[BROWSER] = 120 * MIB; s.steps(24)
    assert s.limit(BROWSER) == s.limit(HOG) == "max" and 0.4 * GIB < s.left < 0.6 * GIB


@pytest.mark.parametrize("browser, runaway, total", [(40, 300, 32), (60, 300, 32), (120, 300, 32), (60, 150, 32), (40, 300, 16), (60, 300, 16)])
def test_an_app_that_takes_a_little_does_not_hide_the_one_that_runs_away(pc, browser, runaway, total):
    """The browser has taken 5 GiB since the swap was half full and opens pages again. Beside it a program takes all that is left."""
    s = Shortage(pc, swap_free=total / 5, spare=0, hog=0, total=total); s.sizes[BROWSER] += 5 * GIB; s.left = 0.09 * total / 2 * GIB; s.spare = 1 * GIB; s.steps(80)
    s.grows[BROWSER] = browser * MIB; s.steps(12); s.sizes[NEW], s.grows[NEW] = 0, runaway * MIB
    while NEW not in s.ended:
        s.step(); assert pc.clock < 86600
    assert s.files > 1.75 * GIB and (list(s.ended) == [NEW] or browser > 100)                                                      # one that takes more than a quarter of it can go first


@pytest.mark.parametrize("runaway", [300, 700])
def test_an_app_with_a_limit_does_not_hide_the_next_one(pc, runaway):
    s = Shortage(pc, swap_free=1.0, spare=0.8, hog=0); s.steps(40); s.grows[BROWSER] = 164 * MIB; assert s.until_a_limit(BROWSER); s.steps(2); s.grows[BROWSER] = 0
    s.sizes[NEW], s.grows[NEW] = 0, runaway * MIB; s.steps(40)
    assert list(s.ended) == [NEW] and s.files > 1.5 * GIB


def test_an_app_that_waits_at_its_limit_does_not_hide_the_next_one(pc):
    """It has grown by more in the last ten seconds, and what was left for it is taken by another one."""
    s = Shortage(pc, swap_free=1.4, hog=3000); assert s.until_a_limit(HOG); s.grows[HOG] = 0
    s.sizes[NEW], s.grows[NEW] = 0, 200 * MIB; s.steps(40)
    assert list(s.ended) == [NEW] and s.files > 1.7 * GIB


def test_at_the_end_a_third_of_what_is_taken_is_enough(pc):
    """The rest goes to a virtual machine of the system's. The limit comes with the last 128 MiB, and not when they are gone."""
    s = Shortage(pc, spare=0, hog=30); s.outside = 60 * MIB; assert s.until_a_limit(HOG)
    assert 64 * MIB < s.left < 128 * MIB


@pytest.mark.parametrize("ends", [True, False])
def test_the_next_one_gets_no_limit_in_the_moment_in_which_the_first_one_is_ended(pc, ends):
    """In a small VM a browser was ended eleven thousandths of a second after the leaking program: both had come to the end of what was left."""
    s = Shortage(pc, total=8, swap_free=0.3, spare=0.1, hog=80); assert s.until_a_limit(HOG); s.grows[HOG], s.grows[BROWSER] = 0, 200 * MIB
    while s.taken < 40 * MIB:                                                                                                       # more than two of the smallest limits
        s.step(); assert not s.ended
    assert s.limit(BROWSER) == "max"
    if ends:
        s.left += s.sizes.pop(HOG) / 4; pc.gone(HOG); s.steps(8); assert s.limit(BROWSER) == "max"
    else:
        s.step(); assert BROWSER in s.ended or s.limit(BROWSER) != "max"


def test_the_half_second_begins_with_the_first_limit(pc):
    """The game misses files before anybody has a limit, for example because of a virtual machine of the system's. Then two apps begin to take memory at once."""
    s = Shortage(pc, swap_free=0.2, spare=0, hog=0); s.files -= 400 * MIB; s.taken += 400 * MIB; s.left = 0; s.steps(8); assert s.limit(HOG) == s.limit(BROWSER) == "max" and missed(s.swap) > 380 * MIB
    s.grows[HOG], s.grows[BROWSER] = 250 * MIB, 240 * MIB; assert s.until_a_limit(HOG); s.grows[HOG] = 0
    assert s.limit(BROWSER) == "max"; s.step(); assert s.limit(BROWSER) == "max"; s.step(); assert s.limit(BROWSER) != "max"


def test_what_a_closed_program_gave_back_counts_as_taken_when_it_is_gone_again(pc):
    s = Shortage(pc, swap_free=1.4, spare=0.1, hog=0); s.steps(8); s.outside = -2.5 * GIB; s.steps(4); s.outside = 0
    s.grows[HOG] = 1200 * MIB; s.steps(8)
    assert s.limit(HOG) != "max" and s.left + s.spare > 1.6 * GIB


def test_the_next_one_gets_no_limit_when_hardly_anything_is_missing(pc):
    """One waits at its limit, and the browser needs 80 MiB more than what is left. That is little, and it may be the last that it takes."""
    s = Shortage(pc); assert s.until_a_limit(HOG); s.grows[HOG] = 0; s.grows[BROWSER] = (s.left + 80 * MIB) / 5; s.steps(20); s.grows[BROWSER] = 0; s.steps(20)
    assert s.limit(BROWSER) == "max" != s.limit(HOG) and s.files == pytest.approx(2 * GIB - 80 * MIB, abs=MIB)


def test_each_limit_gets_a_half_second_before_the_next_app_gets_one(pc):
    """Three apps: the first has all that it wants at its limit, the second runs away, and the third began with it and fits when the second has been ended (last review)."""
    third = "app-org.example.Third-3.scope"; s = Shortage(pc, swap_free=1.4, hog=3000); assert s.until_a_limit(HOG); s.grows[HOG] = 0
    s.sizes[NEW], s.grows[NEW] = 500 * MIB, 160 * MIB; s.sizes[third], s.grows[third] = 100 * MIB, 300 * MIB
    while s.sizes[third] < 800 * MIB:
        s.step(); assert third not in s.ended
    s.grows[third] = 0; s.steps(60)
    assert list(s.ended) == [NEW] and s.files > 1.5 * GIB


@pytest.mark.parametrize("rate", [150, 700, 1500])
def test_an_app_that_was_ended_is_not_the_first_one_any_more(pc, rate):
    """It lay in the memory and not in the swap, so the swap stays nearly full. The program is started again two seconds later and gets its limit as early as the first one (last review)."""
    s = Shortage(pc, hog=0, total=16, swap_free=1.9, spare=0.3, hog_had=0.05); s.was_swapped = 0.05; s.steps(16); s.grows[HOG] = rate * MIB
    while HOG not in s.ended:
        s.step()
    s.steps(8); before = s.files; s.sizes[NEW], s.grows[NEW] = 0, rate * MIB; s.steps(100)
    assert list(s.ended) == [HOG, NEW] and s.files > before - 20 * MIB


@pytest.mark.parametrize("name", [HOG, NEW])
def test_the_next_one_after_an_end_is_seen_at_once(pc, name):
    """The program was started again, or another one begins. What the first one has given back is no reason to wait until that is gone."""
    s = Shortage(pc, hog=700, total=16, swap_free=0.7); s.steps(16); assert list(s.ended) == [HOG]; before = s.files; s.left = min(s.left, 0.7 * GIB)
    s.sizes[name], s.grows[name] = 0, 700 * MIB; s.ended.clear(); s.steps(16)
    assert list(s.ended) == [name] and s.files > before - 0.15 * GIB


def test_the_files_that_the_game_misses_are_not_left_in_the_swap(pc):
    """The kernel has taken 1 GiB of them before the last tenth of the swap began. The game reads them again, so that much of the swap is not for the app that grows."""
    s = Shortage(pc, swap_free=2.0, spare=0, hog=300); s.steps(4); s.taken += 1 * GIB; s.files -= 1 * GIB; s.left = 1.5 * GIB; s.steps(12)
    assert list(s.ended) == [HOG] or int(s.limit(HOG)) + int(s.limit(HOG, "memory.swap.max")) - s.sizes[HOG] < 0.5 * GIB


def test_an_app_that_grew_long_ago_does_not_hide_the_one_that_runs_away(pc):
    """In the evening the browser has taken 4.5 GiB since the swap was half full, and is quiet now. A program that takes 300 MiB each second can never catch up with that, because less than two are left."""
    s = Shortage(pc, swap_free=6, spare=0, hog=0); s.sizes[BROWSER] += 4.5 * GIB; s.left = 1.4 * GIB; s.steps(80)
    s.sizes[NEW], s.grows[NEW] = 0, 300 * MIB; s.steps(60)
    assert list(s.ended) == [NEW] and s.limit(BROWSER) == "max" and s.files > 1.9 * GIB


def test_the_limit_follows_when_the_swap_goes_to_others_and_files_become_free_for_it(pc):
    """The kernel puts idle programs into the swap and keeps files that the game has read once. As much is left as before, but not in the swap."""
    s = Shortage(pc); s.until_a_limit(); s.grows[HOG] = 0; s.steps(4)
    for _ in range(40):
        moved = min(s.left, 20 * MIB); s.left -= moved; s.spare += moved; s.step()
    assert s.left == 0 and s.spare > 600 * MIB
    s.grows[HOG] = 100 * MIB; s.steps(20)
    assert s.ended == {} and s.files == 2 * GIB
    s.steps(60)
    assert list(s.ended) == [HOG] and s.files > 1.9 * GIB


def test_the_limit_follows_when_another_program_is_closed(pc):
    s = Shortage(pc, hog=200); s.until_a_limit(); s.steps(4); s.spare += 0.9 * GIB; s.steps(20)
    assert s.ended == {} and s.files == 2 * GIB
    s.grows[HOG] = 0; s.steps(300)
    assert s.limit(HOG) == "max"


def test_the_limit_follows_when_the_game_needs_more_of_its_files(pc):
    """The kernel had not seen yet that the game is using these. Then it takes some, and the game reads them again."""
    s = Shortage(pc, swap_free=0.5, files=0.5, spare=2.2, hog=300); s.until_a_limit(); before = int(s.limit(HOG)) + int(s.limit(HOG, "memory.swap.max"))
    s.files += s.spare; s.spare = 0; s.step()
    assert int(s.limit(HOG)) + int(s.limit(HOG, "memory.swap.max")) < before - 600 * MIB
    s.steps(12)
    assert list(s.ended) == [HOG] and s.files > 1.25 * GIB


def test_one_that_is_smaller_than_before_can_run_away_too(pc):
    """It gave back 5 GiB after the swap was half full. Now it takes 300 MiB each second, and the browser a little."""
    s = Shortage(pc, swap_free=6, spare=0, hog=0); s.steps(4); s.sizes[HOG] -= 5 * GIB; s.left = 1.4 * GIB; s.steps(80)
    s.grows[HOG], s.grows[BROWSER] = 300 * MIB, 20 * MIB; assert s.until_a_limit(HOG)
    assert s.left > 0.5 * GIB and s.limit(BROWSER) == "max"


def test_a_large_program_that_was_there_first_is_not_taken_for_it_either(pc):
    """The kernel would end the largest one, although it has not grown."""
    s = Shortage(pc, swap_free=6, spare=0, hog=0); s.sizes[NEW], s.grows[NEW] = 0, 250 * MIB
    s.until_a_limit(NEW); s.steps(40)
    assert list(s.ended) == [NEW] and s.limit(HOG) == "max" and s.files > 1.9 * GIB


@pytest.mark.parametrize("swap_free, browser", [(1.4, 25), (6, 25), (1.4, 75)])
def test_nobody_gets_a_limit_for_what_something_else_takes(pc, swap_free, browser):
    """A virtual machine of the system's takes the memory, and a browser opens some pages beside it."""
    s = Shortage(pc, swap_free=swap_free, spare=0, hog=0); s.outside, s.grows[BROWSER] = 300 * MIB, browser * MIB
    while s.left:
        s.step(); assert s.limit(BROWSER) == "max"


@pytest.mark.parametrize("swap_free, swap", [(1.1, 16), (0, 0)], ids=["full of what nobody uses", "none"])
def test_a_game_that_has_read_many_files_takes_nothing_from_the_others(pc, swap_free, swap):
    """The memory is full of files that the game has read once. The kernel can take them at any time, so 12 GiB are left for an app that needs 3."""
    s = Shortage(pc, swap_free=swap_free, swap=swap, spare=0, cold=12, hog=300)
    for _ in range(40):
        s.spare = 1 * GIB; s.cold -= 75 / 1024; s.step(); assert s.limit(HOG) == "max"


def test_without_a_swap_the_last_memory_is_looked_at_too(pc):
    s = Shortage(pc, swap_free=0, swap=0, spare=6); s.until_a_limit()
    assert s.spare / GIB == pytest.approx(2.1, abs=0.2)                                                                           # what it takes in about ten seconds is left beside the game's files
    s.steps(60)
    assert list(s.ended) == [HOG] and s.files == 2 * GIB


def test_the_code_of_the_desktop_is_kept_as_well(pc):
    """Without the window manager's code no picture of the game's comes to the screen."""
    s = Shortage(pc, files=1, spare=1.5, cold=1.1); s.steps(26)
    assert s.limit(HOG) == "max"
    (pc.apps.parent / "session.slice").mkdir(); (pc.apps.parent / "session.slice/memory.stat").write_text(f"file_mapped {int(2.2 * GIB)}\nactive_file 0\ninactive_file {3 * GIB}\n"); s.steps(1)
    assert s.limit(HOG) != "max"


def test_memory_that_the_game_shares_is_no_file(pc):
    """An emulator keeps the memory of its guest there. The kernel calls it mapped, but it cannot be read again, and `MemAvailable` does not contain it."""
    s = Shortage(pc, swap_free=0.02, spare=2.0, hog=0); maps = pc.maps; pc.maps = lambda *a, **k: maps(*a, **k, shmem=2 * GIB); s.steps(4)
    s.sizes[NEW], s.grows[NEW] = 0, 200 * MIB; s.steps(28); s.grows[NEW] = 0; s.steps(20)
    assert s.ended == {} and s.files == 2 * GIB


def test_what_the_graphics_driver_can_give_back_is_left_too(pc):
    s = Shortage(pc); memory = pc.memory
    def driver(*a, **k):
        memory(*a, **k)
        with (pc.proc / "meminfo").open("a") as f:
            f.write(f"GPUActive:      {1 << 20} kB\nGPUReclaim:     {2 << 20} kB\n")
    pc.memory = driver; s.steps(16)
    assert s.limit(HOG) == "max"


@pytest.mark.parametrize("driver, browser, said", [(200, 90, 1), (90, 200, 0), (0, 200, 0)])
def test_what_the_graphics_driver_takes_is_said_once(pc, capsys, driver, browser, said):
    """The kernel counts that memory for no group. Who gets a limit stays as it is (KI-566)."""
    memory, began = pc.memory, pc.clock
    def with_driver(*a, **k):
        memory(*a, **k)
        with (pc.proc / "meminfo").open("a") as f:
            f.write(f"GPUActive:      {int(1 * GIB + driver * MIB * (pc.clock - began)) // 1024} kB\nGPUReclaim:     0 kB\n")
    pc.memory = with_driver; s = Shortage(pc, hog=0); s.outside, s.grows[BROWSER] = driver * MIB, browser * MIB
    while BROWSER not in s.ended:
        s.step(); assert pc.clock < 86500
    assert capsys.readouterr().out.count("the graphics driver has taken") == said


def test_what_the_graphics_driver_took_is_counted_over_ten_seconds(pc, capsys):
    memory, began = pc.memory, pc.clock
    def with_driver(*a, **k):
        memory(*a, **k)
        with (pc.proc / "meminfo").open("a") as f:
            f.write(f"GPUActive:      {int(1 * GIB + 200 * MIB * (pc.clock - began)) // 1024} kB\n")
    pc.memory = with_driver; s = Shortage(pc, hog=0, swap_free=1.6, spare=2.0); s.outside = 200 * MIB; pc.m.told.add("driver"); s.steps(58); pc.m.told.discard("driver"); capsys.readouterr(); s.step()
    assert 1900 <= int(re.search(r"has taken: (\d+) MiB", capsys.readouterr().out)[1]) <= 2500


@pytest.mark.parametrize("steam, hog", [(200, 0), (220, 200)], ids=["alone", "beside another program that runs away"])
def test_steams_own_group_gets_a_limit_also_when_its_client_would_end_there(pc, steam, hog):
    """A game can need the client. But without that limit the kernel chooses among all programs, where a large game comes before it, and what else fills the memory gets no limit either (KI-566)."""
    s = Shortage(pc, hog=hog); name = "app-steam@autostart.service"; s.sizes[name], s.grows[name] = 1 * GIB, steam * MIB; real = pc.group
    pc.group = lambda n, *a, **k: real(n, *a, **k | ({"pids": [50, 51]} if n == name else {}))                                    # noqa: E731
    for pid, size, comm in ((50, 850, "steam"), (51, 300, "steamwebhelper")):
        pc.process(pid, 200); (pc.proc / str(pid) / "comm").write_text(comm + "\n"); (pc.proc / str(pid) / "status").write_text(f"Name:\t{comm}\nVmRSS:\t{size * 1024} kB\n")
    s.steps(160)
    assert list(s.ended) == [name, HOG][:1 + bool(hog)] and s.files > 1.9 * GIB


def test_what_the_swap_takes_from_the_memory_itself_is_not_left(pc):
    """zram keeps the swap in the memory. When it packs to a half, a free GiB there is worth half a GiB."""
    s = Shortage(pc, packed=0.5, swap_free=1.5); s.until_a_limit()
    more = sum(int(s.limit(HOG, f"memory.{x}max")) - int((pc.apps / HOG / f"memory.{x}current").read_text()) for x in ("", "swap."))
    assert more / MIB == pytest.approx((s.spare + s.left / 2) / MIB, abs=2)
    s.steps(40)
    assert HOG in s.ended and s.files > 1.9 * GIB


def test_kdes_files_count_without_its_shared_memory(pc):
    """What a program writes to /tmp is shared memory that nobody has mapped. There can be more of it than files, and then at least those of the window manager count."""
    desk = pc.apps.parent / "session.slice"; assert pc.m.of_the_desktop(desk) == 0
    for unit in ("a-small-one.service", "z-small-one.service"):
        (desk / unit).mkdir(parents=True); (desk / unit / "cgroup.procs").write_text("20\n"); pc.maps(20, 1 * MIB, 9 * MIB)
    kwin = desk / "plasma-kwin_wayland.service"; kwin.mkdir(); (kwin / "cgroup.procs").write_text("21\n22\n"); pc.maps(21, 3 * MIB, 9 * MIB); pc.maps(22, 1 * MIB, 99 * MIB)
    for files, shmem, used in ((9, 2, 7), (2, 9, 3), (4, 2, 3)):
        (desk / "memory.stat").write_text(f"file_mapped {files * MIB}\nshmem {shmem * MIB}\n")
        assert pc.m.of_the_desktop(desk) == used * MIB


def test_a_limit_is_whole_pages(pc):
    """The kernel rounds it. With another number in the mark than in the file the limit would count as somebody else's and stay forever."""
    s = Shortage(pc, packed=0.37, swap_free=1.0123); s.until_a_limit()
    values = [s.limit(HOG), s.limit(HOG, "memory.swap.max")]
    assert [int(x) % 4096 for x in values] == [0, 0] and os.getxattr(pc.apps / HOG, pc.m.CAPPED).decode().split() == values


@pytest.mark.parametrize("driver", [2, 20])
def test_a_limit_stays_when_the_game_does_not_fit_any_more(pc, capsys, driver):
    """In the middle of a shortage the graphics driver takes more, or the game does. The game may go into the swap then, and the program that fills the memory keeps its limit (KI-566)."""
    s = Shortage(pc); s.until_a_limit(); seen = {}; pc.look(seen); memory = pc.memory
    pc.memory = lambda total, system, *a, **k: memory(total, driver, *a, **k)                                                     # noqa: E731
    s.step(); pc.look(seen); assert (pc.swap(GAME), pc.played) == ("0" if driver == 2 else "max", [pc.apps / GAME])
    while not s.ended:
        s.step(played=pc.played); assert pc.clock < 86500 and (s.ended or s.limit(HOG) != "max")
    assert list(s.ended) == [HOG] and s.files > 1.9 * GIB and "no limit anymore" not in capsys.readouterr().out


def test_no_app_gets_a_limit_when_no_game_is_played(pc):
    s = Shortage(pc); s.played = []; s.steps(60)
    assert s.limit(HOG) == "max" and s.left == 0


def test_files_that_an_app_reads_are_no_growth(pc):
    s = Shortage(pc, hog=0); s.steps(8); s.left = 0; s.step(); swapped = pc.m.numbers(pc.apps / HOG / "memory.stat")["anon"]
    pc.group(HOG, swapped, swapped=int(s.sizes[HOG] - swapped), files=9 * GIB); s.swap.look(pc.apps, s.played)
    assert s.limit(BROWSER) == s.limit(HOG) == "max"


def test_when_two_run_away_the_second_follows_the_first(pc):
    s = Shortage(pc, hog=300); s.sizes[NEW], s.grows[NEW] = 0, 250 * MIB
    s.steps(200)
    assert list(s.ended) == [HOG, NEW] and s.limit(BROWSER) == "max" == s.limit(GAME)


def test_a_game_never_gets_a_limit(pc):
    """Not even one that was only left open and that is not held."""
    s = Shortage(pc); s.sizes[OTHER], s.grows[OTHER] = 1 * GIB, 400 * MIB
    s.steps(40)
    assert s.limit(OTHER) == s.limit(GAME) == "max"


def test_the_files_of_all_held_games_are_kept(pc):
    """The files of the second one were not known to be in use before it was played."""
    s = Shortage(pc, files=1, spare=1.5, cold=1.1); pc.group(OTHER, 1 * GIB, swap="0", pids=(5,)); pc.maps(5, 2.2 * GIB, 3 * GIB); s.steps(26)
    assert s.limit(HOG) == "max"
    s.played.append(pc.apps / OTHER); s.steps(1)
    assert s.limit(HOG) != "max"


@pytest.mark.parametrize("change, said", [("swap", "the swap has room again"), ("much of the swap", "the swap has room again"), ("room", "there is room again"), ("minute", "a minute is over"), ("game", "no game is played")])
def test_the_limit_goes_away(pc, capsys, change, said):
    s = Shortage(pc); s.until_a_limit(); s.grows[HOG] = 0; capsys.readouterr()
    if change == "swap":
        s.swap.capped = {app: (at, 9 * GIB, limit) for app, (at, _, limit) in s.swap.capped.items()}                                            # not for the other reason
        s.left = 1.9 * GIB; s.step()                                                                                              # more than a tenth: not at once again after a little more
        assert s.limit(HOG) != "max"
        s.left = 2.1 * GIB; s.step()
    elif change == "much of the swap":
        s.left = 9 * GIB; s.step()
    elif change == "room":
        s.spare = 0.5 * GIB; s.step()                                                                                             # not for a little: it had grown by 800 MiB, and 1250 are left
        assert s.limit(HOG) != "max"
        s.spare = 9 * GIB; s.step()                                                                                               # another program was closed; what lies in the swap stays there
    elif change == "game":
        s.step(played=[])
    else:
        s.steps(4 * 60)
        assert s.limit(HOG) != "max"
        s.steps(1)
    assert (s.limit(HOG), s.limit(HOG, "memory.swap.max"), s.marked(HOG)) == ("max", "max", False)
    assert capsys.readouterr().out == f"{HOG} has no limit anymore: {said}\n"


def test_an_app_that_has_ended_at_its_limit_is_no_news(pc, capsys):
    s = Shortage(pc); s.until_a_limit(); capsys.readouterr()
    shutil.rmtree(pc.apps / HOG); s.swap.look(pc.apps, [])
    assert capsys.readouterr().out == "" and not s.swap.capped


def test_a_limit_that_systemd_has_taken_away_comes_back(pc):
    s = Shortage(pc); s.until_a_limit(); (pc.apps / HOG / "memory.max").write_text("max\n"); (pc.apps / HOG / "memory.swap.max").write_text("max\n"); s.step()
    assert "max" not in (s.limit(HOG), s.limit(HOG, "memory.swap.max"))


def test_it_comes_back_as_well_when_the_app_does_not_grow_at_that_moment(pc):
    s = Shortage(pc); s.until_a_limit(); s.grows[HOG] = 0; s.steps(52); (pc.apps / HOG / "memory.max").write_text("max\n"); (pc.apps / HOG / "memory.swap.max").write_text("max\n"); s.step()
    assert "max" not in (s.limit(HOG), s.limit(HOG, "memory.swap.max"))


def test_a_new_limit_that_cannot_be_written_leaves_none_behind(pc, monkeypatch):
    """The mark is written first. If it had the new numbers and the files the old ones, nobody would ever take that limit away."""
    s = Shortage(pc, spare=1.5); s.until_a_limit(); s.grows[HOG] = 0; write = Path.write_text
    def full(self, text, *a, **k):
        if self.name == "memory.swap.max" and text.isdigit():                                                                     # what the program writes; the model's lines have an end
            raise OSError(errno.ENOMEM, "x")
        return write(self, text, *a, **k)
    monkeypatch.setattr(Path, "write_text", full)
    s.spare += 0.5 * GIB; s.step()
    assert (s.limit(HOG), s.limit(HOG, "memory.swap.max"), s.marked(HOG)) == ("max", "max", False)


def test_somebody_elses_limit_stays(pc):
    s = Shortage(pc)
    for name, file in ((HOG, "memory.max"), (BROWSER, "memory.swap.max")):
        (pc.apps / name / file).write_text("7000\n")
    s.grows[BROWSER] = 100 * MIB; s.steps(40); s.step(played=[]); pc.m.off()
    assert (s.limit(HOG), s.limit(HOG, "memory.swap.max"), s.limit(BROWSER), s.limit(BROWSER, "memory.swap.max")) == ("7000", "max", "max", "7000")


def test_an_app_with_somebody_elses_limit_for_the_swap_gets_none(pc):
    s = Shortage(pc); (pc.apps / HOG / "memory.swap.max").write_text(f"{99 * GIB}\n"); s.steps(60)
    assert (s.limit(HOG), s.limit(HOG, "memory.swap.max"), s.marked(HOG)) == ("max", str(99 * GIB), False)


def test_a_limit_that_somebody_sets_in_the_meantime_stays_too(pc):
    """`systemctl --user set-property APP MemoryMax=11G` while the app has one from here."""
    s = Shortage(pc); s.until_a_limit(); (pc.apps / HOG / "memory.max").write_text(f"{11 * GIB}\n"); (pc.apps / HOG / "memory.swap.max").write_text("max\n")
    s.steps(8)
    assert (s.limit(HOG), s.limit(HOG, "memory.swap.max")) == (str(11 * GIB), "max")
    s.step(played=[])
    assert (s.limit(HOG), s.limit(HOG, "memory.swap.max"), s.marked(HOG)) == (str(11 * GIB), "max", False)


@pytest.mark.parametrize("word", ["on", "off"])
def test_a_limit_from_a_run_that_was_killed_is_taken_away(pc, word):
    s = Shortage(pc); s.until_a_limit(); assert s.limit(HOG) != "max"
    pc.memory(32, 2); pc.group(GAME, populated=0)
    pc.m.main(["", word])
    assert (s.limit(HOG), s.limit(HOG, "memory.swap.max"), s.marked(HOG)) == ("max", "max", False)


def test_an_app_that_cannot_be_marked_gets_no_limit(pc, monkeypatch, capsys):
    """Without the mark nobody would take the limit away again. It is said once, and nobody says that there is a limit."""
    s = Shortage(pc); monkeypatch.setattr(os, "setxattr", lambda *a: (_ for _ in ()).throw(OSError(errno.ENOTSUP, "x")))
    s.steps(40)
    assert s.limit(HOG) == s.limit(HOG, "memory.swap.max") == "max" and capsys.readouterr().out == f"{HOG} gets no limit: [Errno {errno.ENOTSUP}] x\n"


@pytest.mark.parametrize("fault, said", [(errno.ENODEV, 0), (errno.EPERM, 1)])
def test_an_app_that_ends_while_it_gets_its_limit_is_no_error(pc, monkeypatch, capsys, fault, said):
    s = Shortage(pc); real = os.open
    def gone(path, *a, **k):
        if Path(path).name == "memory.max" and Path(path).parent.name == HOG:
            raise OSError(fault, "x")
        return real(path, *a, **k)
    monkeypatch.setattr(os, "open", gone)
    s.steps(40)
    assert s.limit(HOG) == s.limit(HOG, "memory.swap.max") == "max" and not s.marked(HOG) and capsys.readouterr().out.count("gets no limit") == said


def test_the_mark_is_there_before_the_limit_and_goes_after_it(pc, monkeypatch):
    """When the program is killed in between, the next run finds the mark."""
    s = Shortage(pc); order = []; write = Path.write_text
    for name in ("setxattr", "removexattr"):
        monkeypatch.setattr(os, name, lambda *a, name=name, real=getattr(os, name): order.append(name) or real(*a))
    monkeypatch.setattr(Path, "write_text", lambda self, text, *a, **k: (order.append(self.name) if self.name in ("memory.max", "memory.swap.max") and not text.endswith("\n") else None) or write(self, text, *a, **k))
    real = os.open
    monkeypatch.setattr(os, "open", lambda path, flags, *a, **k: (order.append(Path(path).name) if Path(path).name == "memory.max" and flags & os.O_NONBLOCK else None) or real(path, flags, *a, **k))
    s.until_a_limit(); s.grows[HOG] = 0; s.step(played=[])
    assert order == ["setxattr", "memory.swap.max", "memory.max", "memory.max", "memory.swap.max", "removexattr"]


def test_it_costs_nothing_while_nothing_happens(pc, monkeypatch):
    """The sizes of all apps are read every two seconds in the last quarter of the swap, more often only when somebody takes much, once when half of it is used, and never before."""
    s, read = Shortage(pc, hog=0), []; real = pc.m.needs
    monkeypatch.setattr(pc.m, "needs", lambda group: read.append(group) or real(group)); apps = len(pc.m.others(pc.apps))
    s.steps(80)
    assert len(read) == 10 * apps
    s.left = 5 * GIB; read.clear(); s.steps(80)
    assert read == []
    s.left = 9 * GIB; s.step(); s.left = 7 * GIB; s.steps(80)
    assert len(read) == apps


def test_on_looks_at_the_swap_four_times_a_second(pc, monkeypatch):
    seen = []; pc.group(GAME, 6 * GIB); monkeypatch.setattr(pc.m.Last, "look", lambda self, apps, played: seen.append((pc.clock, apps == pc.apps, played)))
    pc.rounds = [nothing] * 3 + [lambda: pc.group(GAME, populated=0)]
    pc.m.on()
    assert len(seen) > 30 and {b - a for (a, *_), (b, *_) in zip(seen, seen[1:])} == {0.25} and {x[1:] == (True, [pc.apps / GAME]) for x in seen} == {True}


@pytest.mark.parametrize("gib, cores, counts", [(6, 1.0, True), (1, 0.0, False), (25, 1.0, True)], ids=["played", "a small one that was left open", "too large to be held, and played"])
def test_only_a_game_that_is_played_brings_limits(pc, monkeypatch, gib, cores, counts):
    """Steam's group of a Flatpak game holds a small launcher that does nothing, and the game itself would be one of the other apps. A game that may go into the swap is played all the same (KI-566)."""
    seen = []; pc.group(GAME, gib * GIB, cores=cores); monkeypatch.setattr(pc.m.Last, "look", lambda self, apps, played: seen.append(played))
    pc.rounds = [nothing] * 160 + [lambda: pc.group(GAME, populated=0)]
    pc.m.on()
    assert seen[1200] == ([pc.apps / GAME] if counts else [])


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


def test_without_its_unit_or_with_another_word_it_does_nothing(pc):
    assert pc.m.main([""]) == 2 and pc.m.main(["", "both"]) == 2
    for own in ("0::/user.slice/user-1000.slice/session-2.scope\n", "0::/system.slice/tgos-game-memory.service\n", "0::/user.slice/x/session.slice/tgos-game-memory.service\n"):
        (pc.proc / "self/cgroup").write_text(own)
        for word in ("on", "off"):
            with pytest.raises(SystemExit, match="not started by its unit"):
                pc.m.main(["", word])


@pytest.mark.parametrize("words, code, said", [([], 2, "usage"), (["both"], 2, "usage"), (["on"], 1, "not started by its unit"), (["off"], 1, "not started by its unit")])
def test_the_file_itself_runs_and_hands_its_result_to_systemd(words, code, said):
    r = subprocess.run([sys.executable, "-I", PROGRAM, *words], capture_output=True, text=True, timeout=20)
    assert r.returncode == code and said in r.stderr
    assert PROGRAM.read_text().endswith('if __name__ == "__main__":\n    sys.exit(main(sys.argv))\n')


@pytest.mark.parametrize("when, value, after", [("pre", "0", "max"), ("post", "0", "0"), ("pre", "max", "max"), ("pre", "1048576", "1048576")])
def test_before_the_pc_sleeps_the_games_may_go_into_the_swap(tmp_path, when, value, after):
    """amdgpu moves the card's memory into the main memory first. Afterward the program itself takes it back."""
    for name in (GAME, BROWSER):
        (tmp_path / APPS / name).mkdir(parents=True)
        (tmp_path / APPS / name / "memory.swap.max").write_text(value + "\n")
    text = SLEEP.read_text()
    assert text.count("/sys/fs/cgroup/user.slice/user-*.slice/user@*.service/app.slice/") == 1
    r = subprocess.run(["bash", "-c", text.replace("/sys/fs/cgroup", str(tmp_path)), "x", when, "suspend"], capture_output=True, text=True)
    assert r.returncode == 0 and r.stderr == "" and (GAME in r.stdout) is (value != after)
    assert [(tmp_path / APPS / name / "memory.swap.max").read_text().strip() for name in (GAME, BROWSER)] == [after, value]


def test_before_a_sleep_without_a_game_nothing_happens(tmp_path):
    r = subprocess.run(["bash", "-euc", SLEEP.read_text().replace("/sys/fs/cgroup", str(tmp_path)), "x", "pre", "suspend"], capture_output=True, text=True)
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "") and SLEEP.stat().st_mode & 0o111 and SLEEP.read_text().startswith("#!/usr/bin/bash\n")


# The files of systemd.

def read(path: Path) -> dict:
    u = configparser.ConfigParser(strict=True, interpolation=None, comment_prefixes=("#",)); u.optionxform = str
    u.read_string(path.read_text())
    return {s: dict(u[s]) for s in u.sections()}


def test_each_steam_game_brings_the_unit_and_the_unit_cleans_up():
    assert read(UNITS / "app-steam-.scope.d/50-tgos-memory.conf") == {"Unit": {"Wants": "tgos-game-memory.service"}, "Scope": {"OOMPolicy": "continue"}}
    assert read(UNITS / "app-steam@.service.d/50-tgos-memory.conf") == {"Service": {"OOMPolicy": "continue"}}                                    # no score: see the next test
    s = read(UNITS / "tgos-game-memory.service")["Service"]
    assert s["ExecStart"] == "/usr/libexec/tgos/tgos-game-memory on"
    assert s["ExecStopPost"] == "/usr/libexec/tgos/tgos-game-memory off"                                                          # also after a kill or a failed start, where ExecStop= does not run
    assert s["Restart"] == "on-failure"                                                                                          # or a game would go on without it
    assert PROGRAM.stat().st_mode & 0o111 and PROGRAM.read_text().startswith("#!/usr/bin/python3 -I\n")
    assert subprocess.run(["git", "-c", "safe.directory=*", "check-ignore", "-q", PROGRAM], cwd=ROOT).returncode == 1                       # GitHub runs the tests as root in a checkout of another account


def test_the_desktop_is_never_the_kernels_choice_before_a_game_or_steam():
    """The program with the most memory and the highest score is ended. The game's processes get 100, so KWin and the panel need it too: with 200 they went before a game of 5 GiB (review)."""
    for unit in ("plasma-kwin_wayland", "plasma-plasmashell"):
        assert read(UNITS / f"{unit}.service.d/30-tgos-memory.conf") == {"Service": {"OOMScoreAdjust": "100"}}
    ours = {f for f in UNITS.rglob("*") if f.is_file() and "OOMScoreAdjust" in f.read_text()}
    assert ours == {UNITS / f"plasma-{x}.service.d/30-tgos-memory.conf" for x in ("kwin_wayland", "plasmashell")}


def test_the_build_stops_when_systemd_does_not_know_a_key_of_these_files(tmp_path):
    """systemd passes over such a line. What it says of the files of the base stops nothing. It reads a file beside a unit only with that unit, so the build names those of the base too, and a stand-in for Steam's."""
    build = (ROOT / "image/build/build.sh").read_text()
    pattern = re.search(r"^if grep -E '(\^/usr/lib/systemd/[^']+)' \"\$REPORT_DIR/systemd-analyze-verify.txt\"; then$", build, re.M)[1]
    says = "/usr/lib/systemd/{}:5: Unknown key 'NoSuchKey' in section [Slice], ignoring."
    for file in ("user/-.slice.d/20-tgos-memory.conf", "user/session.slice.d/20-tgos-memory.conf", "user/app-steam@.service.d/50-tgos-memory.conf", "system/tgos-game-memory.service", "system/systemd-pcrphase.service.d/tgos-protected.conf"):
        assert re.search(pattern, says.format(file))
    for file in ("user/slice.d/10-oomd-per-slice-defaults.conf", "system/sddm.service", "user/dconf.service.d/50-other.conf"):
        assert not re.search(pattern, says.format(file))
    looks = re.search(r"^for scope in system user; do\n.*?^done\n", build, re.M | re.S)[0]
    shutil.copytree(ROOT / "image/files/usr/lib/systemd", tmp_path / "systemd")
    for unit in ("system/usbmuxd.service", "system/sddm.service", "user/session.slice", "user/background.slice", "user/plasma-kwin_wayland.service", "user/plasma-plasmashell.service"):
        (tmp_path / "systemd" / unit).write_text("[Unit]\n")
    (tmp_path / "systemd/system/sddm.service.d").mkdir()
    (tmp_path / "systemd/system/sddm.service.d/10-base.conf").write_text("[Unit]\n")
    r = subprocess.run(["bash", "-c", 'set -euo pipefail; systemd-analyze() { [ -d "$XDG_RUNTIME_DIR" ]; printf "%s\\n" "$@"; return 1; }; ' + looks.replace("/usr/lib/systemd", str(tmp_path / "systemd"))],
                       env={**os.environ, "REPORT_DIR": str(tmp_path)}, capture_output=True, text=True)
    lines = (tmp_path / "systemd-analyze-verify.txt").read_text()
    asked = {line.removeprefix(f"{tmp_path}/systemd/") for line in lines.splitlines() if line.startswith(f"{tmp_path}/systemd/") and ":" not in line}
    assert r.returncode == 0, r.stderr
    assert {"system/usbmuxd.service", "user/session.slice", "user/background.slice", "user/plasma-kwin_wayland.service", "user/plasma-plasmashell.service"} <= asked and "system/sddm.service" not in asked
    assert re.search(r"^/\S+/app-steam@tgos\.service$", lines, re.M) and "--system\n" in lines and "--user\n" in lines
    # Not looked at is the file for the units of Steam's games, which systemd makes: it has the keys of the one for Steam itself, which is.
    keys = [set(re.findall(r"^(\w+=\S+)", (UNITS / d / "50-tgos-memory.conf").read_text(), re.M)) for d in ("app-steam-.scope.d", "app-steam@.service.d")]
    assert keys[0] - keys[1] == {"Wants=tgos-game-memory.service"}


def test_systemd_oomd_may_end_apps_and_no_part_of_the_desktop():
    """The base's file for every slice has it watch the session's, the background's and the one that holds them all too. In a VM it ended the window manager there while an app filled the memory (KI-561)."""
    files = [f for f in UNITS.rglob("*") if f.is_file() and "ManagedOOM" in f.read_text()]; ours = {f.parent.name: read(f) for f in files}
    assert all("10-oomd-per-slice-defaults.conf" < f.name < "50-ManagedOOMMemoryPressure.conf" for f in files)                              # systemd sorts them by name, whichever folder they are in: after the base's, and before what `systemctl --user set-property` writes
    assert ours == {f"{s}.slice.d": {"Slice": {"ManagedOOMMemoryPressure": "auto"}} for s in ("-", "session", "background")}                  # not app.slice: there it is the last help
    assert {f.parent.parent for f in (ROOT / "image").rglob("*") if f.is_file() and re.search(r"^\s*ManagedOOM(Memory|Swap)", f.read_text(errors="replace"), re.M)} == {UNITS}          # nor does the PC's systemd say anything else of a session
    assert not re.search(r"(mask|disable)[^\n;&]*systemd-oomd", (ROOT / "image/build/build.sh").read_text())                                  # and it is not switched off


def test_no_other_file_of_the_image_changes_these_units():
    ours = {UNITS / "app-steam-.scope.d/50-tgos-memory.conf", UNITS / "app-steam@.service.d/50-tgos-memory.conf"}
    folders = {"service.d", "scope.d", "app-.scope.d", "app-.service.d", "app-steam-.scope.d", "app-steam@.service.d", "tgos-game-memory.service.d", "tgos-game-.service.d", "tgos-.service.d"}
    for root in (UNITS, ROOT / "image/files/etc/systemd/user", ROOT / "image/files/usr/local/lib/systemd/user"):
        assert {f for d in folders for f in (root / d).glob("*") if f.is_file()} <= ours


def test_nothing_in_the_unit_can_silently_switch_it_off():
    """Each of these would leave the unit "active" and the game without help, or keep it from its files."""
    unit = read(UNITS / "tgos-game-memory.service"); s = unit["Service"]
    assert set(unit) == {"Unit", "Service"} and set(unit["Unit"]) == {"Description", "Documentation", "StartLimitIntervalSec", "StartLimitBurst"}
    assert s["Type"] == "exec" and int(s["RestartSec"]) >= 2 and int(s["MemoryMax"].removesuffix("M")) >= 64
    assert int(unit["Unit"]["StartLimitIntervalSec"]) > int(unit["Unit"]["StartLimitBurst"]) * (int(s["RestartSec"]) + 1)          # or the limit would never be reached
    assert int(unit["Unit"]["StartLimitBurst"]) * 12 > int(unit["Unit"]["StartLimitIntervalSec"])                                 # eight short games in a minute do not reach it: each takes 10 s to end
    assert set(s) == {"Type", "ExecStart", "ExecStopPost", "Restart", "RestartSec", "NoNewPrivileges", "RestrictAddressFamilies", "LockPersonality", "RestrictRealtime", "SystemCallArchitectures",
                      "RestrictNamespaces", "MemoryDenyWriteExecute", "SystemCallFilter", "SystemCallErrorNumber", "RestrictSUIDSGID", "UMask", "TasksMax", "MemoryMax"}
    values = {"NoNewPrivileges": "yes", "LockPersonality": "yes", "RestrictRealtime": "yes", "SystemCallArchitectures": "native", "RestrictNamespaces": "yes", "MemoryDenyWriteExecute": "yes",
              "SystemCallErrorNumber": "EPERM", "RestrictSUIDSGID": "yes", "UMask": "0077"}
    assert {k: s[k] for k in values} == values and int(s["TasksMax"]) >= 4 and int(s["MemoryMax"].removesuffix("M")) <= 256
    assert s["SystemCallFilter"] == "@system-service" and s["RestrictAddressFamilies"] == "AF_UNIX"                               # a new line needs evidence/fixes/memory-shortage/service/run.sh, and a VM


BUILD = (ROOT / "image/build/build.sh").read_text()


def test_the_build_brings_the_settings_for_big_picture():
    lines = BUILD.splitlines()
    assert ("install -D -m 0644 /usr/lib/systemd/user/app-steam@.service.d/50-tgos-memory.conf "
            r"'/usr/lib/systemd/user/app-bazzite\x2dsteam\x2dbpm@.service.d/50-tgos-memory.conf'") in lines
    assert any(x.startswith("for f in ") and x.endswith("/usr/libexec/tgos/tgos-game-memory; do") for x in lines)


@pytest.mark.parametrize("change, stops, said", [
    (None, False, ""), ("rm steam", True, "steam.desktop is gone"), ("rm bpm", False, "bpm.desktop is gone"), ("rm kwin_wayland", True, "no user unit plasma-kwin_wayland"),
    ("rm plasmashell", True, "no user unit plasma-plasmashell"), ("chmod", True, ""), ("Exec=/usr/bin/bazzite-steam %U", False, "starts Steam too"), ("Exec=env FOO=1 /usr/bin/bazzite-steam", False, "starts Steam too"),
    ("Exec=gamescope -e -- steam", False, "starts Steam too"), ('Exec=sh -c "exec steam"', False, "starts Steam too"), ("Exec=steam steam://rungameid/570", False, "starts Steam too"),
    ("Exec=heroic %u", False, ""), ("Exec=steam-rom-manager", False, ""), ("Exec=protontricks --steam", False, ""), ("Exec=/usr/bin/steamtinkerlaunch %u", False, "")])
def test_the_checks_of_the_build(tmp_path, change, stops, said):
    """A base without Steam's or KDE's names stops the build: the settings would do nothing, in silence. What only loses a part of them is a line in the build's report."""
    apps, units, sleep = tmp_path / "usr/share/applications", tmp_path / "usr/lib/systemd/user", tmp_path / "usr/lib/systemd/system-sleep"
    for d in (apps / "kde", units, sleep):
        d.mkdir(parents=True)
    files = {"steam": apps / "steam.desktop", "bpm": apps / "bazzite-steam-bpm.desktop", "kwin_wayland": units / "plasma-kwin_wayland.service", "plasmashell": units / "plasma-plasmashell.service"}
    for name, f in files.items():
        f.write_text(f"[Desktop Entry]\nExec=/usr/bin/bazzite-{name} %U\n")
    (sleep / SLEEP.name).write_text(SLEEP.read_text()); (sleep / SLEEP.name).chmod(0o644 if change == "chmod" else 0o755)
    if change and change.startswith("rm "):
        files[change[3:]].unlink()
    elif change and change != "chmod":
        (apps / "kde/other.desktop").write_text(f"[Desktop Entry]\n{change}\n")
    part = BUILD[BUILD.index("[[ -f /usr/share/applications/steam.desktop ]]"):BUILD.index("# tgos-update-kargs must be able to read this image's own kargs.d")]
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", re.sub(r"(?<![\w.])/usr/(share|lib)/", rf"{tmp_path}/usr/\1/", part)], capture_output=True, text=True)
    assert r.returncode == int(stops) and (said in r.stdout + r.stderr if said else r.stdout + r.stderr == ""), r
