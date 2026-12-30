"""Unit tests for the test of sparse memory (bench/tgosbench/vksparse.py). UNIT, also where a software Vulkan driver is installed: nothing here says how an
AMD card, its driver or its kernel part behaves. The faults further down stand between the program and the driver, to show that the program finds them. Each of them runs twice: on a
stand-in card made of Python, everywhere, and on Mesa's software driver (lavapipe), where it is installed.
Run: PYTHONPATH=bench python3 -m pytest -q -p no:cacheprovider bench/tests/test_vksparse.py
"""
from __future__ import annotations

import array
import ctypes
import ctypes.util
import hashlib
import json
import mmap
import os
import random
import subprocess
import sys
import types
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))

from tgosbench import vkload, vksparse  # noqa: E402
from tgosbench.vksparse import AWAY, BACK, LOOSE, PAGES, RUN, SLICE, TOTAL, Book, Runs, VkError, mark  # noqa: E402



# --- the program without a card ---------------------------------------------------------------------------------------------------------------------------------

def test_every_structure_has_the_size_that_the_c_compiler_gives_it():
    assert {n: ctypes.sizeof(getattr(vksparse, n)) for n in vksparse.SIZES} == vksparse.SIZES
    here = {n for n, v in vars(vksparse).items() if isinstance(v, type) and issubclass(v, ctypes.Structure) and not hasattr(vkload, n)}
    assert here == set(vksparse.SIZES)


def test_the_compiled_shader_belongs_to_the_text():
    assert hashlib.sha256(vksparse.SHADER.encode() + vksparse.SPIRV).hexdigest() == vksparse.SHADER_SUM, "compile SHADER again, then replace SPIRV and SHADER_SUM together"
    assert vksparse.SPIRV[:4] == b"\x03\x02\x23\x07" and len(vksparse.SPIRV) % 4 == 0


def test_a_mark_names_its_page_and_its_write():
    assert [mark(0, 1), mark(5, 2), mark(2047, 1023), mark(2047, (1 << 21) - 1)] == [2048, 4101, 2097151, 0xffffffff]
    assert "page 5" in vksparse.whose(mark(5, 2)) and vksparse.whose(0) == "no mark"


def test_the_queue_for_the_binds():
    radv = [(1 | 2 | 4 | 8, 1), (2 | 4 | 8, 4), (0x20, 1), (4 | 8, 2), (8, 1)]
    assert vksparse.families(radv) == (0, 4)                           # not family 3, which copies
    assert vksparse.families(radv, "same") == (0, 0)
    assert vksparse.families([(f | 0x10, n) for f, n in radv]) == (0, 4)             # with protected memory
    assert vksparse.families([(2, 1), (4 | 8, 1)], "same") == (0, 1)                 # the work's queue cannot bind
    assert vksparse.families([(15, 0), (15, 1)]) == (1, 1)
    for bad in ([(4 | 8, 1)], [(3, 1)]):
        with pytest.raises(VkError):
            vksparse.families(bad)


def test_the_memory_is_one_that_the_cpu_sees_and_on_the_card_if_there_is_one():
    types = [(1, 0), (2 | 4, 1), (1 | 2 | 4 | 0x40, 0), (1 | 2 | 4, 0), (1 | 2, 0)]
    assert vksparse.visible(types, 0b11111) == 3                       # not 2, which needs a feature that the program does not ask for
    assert vksparse.visible(types, 0b00111) == 1
    with pytest.raises(VkError):
        vksparse.visible(types, 0b10101)


def test_stall_moves_every_page_between_the_two_memories():
    side = [0] * PAGES
    first = vksparse.stall_moves(PAGES - 2, 4, side)
    assert [(page, memory) for page, memory, _ in first] == [(PAGES - 2, 1), (PAGES - 1, 1), (0, 1), (1, 1)]
    assert [m for _, m, _ in vksparse.stall_moves(0, 2, side)] == [0, 0]
    everything = vksparse.stall_moves(0, PAGES, side)
    assert len({chunk for _, _, chunk in everything}) == PAGES         # no two pages share a chunk
    assert all(abs(a[2] - b[2]) != 1 for a, b in zip(everything, everything[1:]))


def played(seed: int, rounds: int, count: int):
    """A card that does everything right: yields the round, the book, and the first and last word of every chunk."""
    book, memory = Book(seed), {}
    for epoch in range(1, rounds + 1):
        before = dict(book.where)
        moves = book.round(count)
        given_up = {before[p] for p, _ in moves if p in before}
        assert not given_up & {at for _, at in moves}                  # a chunk is never bound anew in the round in which it is given up
        assert len(set(book.where.values())) == len(book.where) and len(book.where) + len(book.free) == 2 * PAGES
        for page, at in book.where.items():
            for end in (0, 1):
                memory[(*at, end)] = mark(page, epoch * 2 + end)
        yield epoch, book, memory


def book_faults(book, epoch, memory, strict=True, buffer=None):
    through = lambda page, end: (buffer or {}).get((page, end), memory[(*book.where[page], end)] if page in book.where else 0)       # noqa: E731
    return book.faults(epoch, through, lambda m, c, end: memory.get((m, c, end), 0), strict)


def test_a_card_that_does_everything_right_has_no_faults():
    for epoch, book, memory in played(5, 40, 256):                     # with the marks of the first version, seed 5 gave a false one in round 36
        assert book_faults(book, epoch, memory) == []
    for epoch, book, memory in played(1, 3, PAGES):                    # every page at once: the last chunk is taken too
        assert book_faults(book, epoch, memory) == []


@pytest.mark.parametrize("end", [0, 1])
def test_verify_finds_each_kind_of_fault(end):
    *_, (epoch, book, memory) = played(1, 3, 256)
    page, at = next(iter(book.where.items()))
    empty = next(p for p in range(PAGES) if p not in book.where)
    assert len(book_faults(book, epoch, memory | {(*at, end): mark(page, epoch * 2 - 2 + end)})) == 2             # the write of this round is missing, there and through the buffer
    assert len(book_faults(book, epoch, memory, buffer={(page, end): 0})) == 1
    stray = book_faults(book, epoch, memory | {(*book.free[0], end): mark(page, epoch * 2 + end)})
    assert len(stray) == 1 and "belongs to no page" in stray[0] and f"page {page} " in stray[0]
    assert len(book_faults(book, epoch, memory, buffer={(empty, end): 7})) == 1
    assert book_faults(book, epoch, memory, strict=False, buffer={(empty, end): 7}) == []                         # not defined without residencyNonResidentStrict


def played_runs(plan: Runs) -> dict:
    """What a card that does everything right leaves in the memory: the words of each chunk in the order of the writes."""
    memory = {}
    for k in range(TOTAL // SLICE):
        for page in range(PAGES):
            moves = page in plan.away
            if moves and k not in (0, AWAY, BACK):
                continue
            at = plan.away[page] if moves and k == AWAY else plan.home(page)
            have = memory.setdefault(at, array.array("I", bytes(TOTAL * 4)))
            have[k * SLICE:(k + 1) * SLICE] = array.array("I", (mark(page, plan.serial + n) for n in range(k * SLICE, (k + 1) * SLICE)))
    return memory


def test_the_plan_of_a_round_with_neighbors():
    rng = random.Random(3)
    for number in range(1, 40):
        plan = Runs(number, rng)
        assert len(plan.loose) == LOOSE and all(0 < p < RUN - 1 for p in plan.loose)
        places = sorted(plan.loose)
        assert all(b - a > 1 for a, b in zip(places, places[1:]))                    # a page that stays on both sides of each one that moves
        assert plan.moving & plan.staying == 0 and plan.moving | plan.staying == 0xffffffff and plan.moving.bit_count() == LOOSE
        homes = [plan.home(p) for p in range(PAGES)]
        assert len(set(homes)) == PAGES and not set(homes) & set(plan.away.values()) and len(set(plan.away.values())) == LOOSE * PAGES // RUN
        assert all(homes[p + 1][1] == homes[p][1] + 1 for p in range(PAGES - 1) if (p + 1) % RUN)                # a run is one piece
        assert all(homes[p + 1][1] != homes[p][1] + 1 for p in range(RUN - 1, PAGES - 1, RUN))                   # and two runs are not
        assert plan.whole() == [(p, homes[p]) for p in range(0, PAGES, RUN)]
        moved = [m for place in plan.loose for m in plan.moves(place)]
        assert dict(moved) == plan.away and len(moved) == len(plan.away)
        assert all(at == plan.home(p) for place in plan.loose for p, at in plan.moves(place, back=True))
    assert Runs(1, rng).memory != Runs(2, rng).memory


def test_neighbors_finds_each_kind_of_fault():
    plan, nothing = Runs(2, random.Random(1)), array.array("I", bytes(TOTAL * 4))
    good = played_runs(plan)
    old = array.array("I", (mark(9, plan.serial - TOTAL + n) for n in range(TOTAL)))              # a chunk that holds the round before
    free = next((m, c) for m in (0, 1) for c in range(PAGES) if (m, c) not in good)

    def found(**changes):
        memory = good | {free: old} | changes.get("memory", {})
        return plan.faults(lambda m, c: memory.get((m, c), nothing))

    def but(at, n, value):
        have = array.array("I", good.get(at, nothing))
        have[n] = value
        return {at: have}

    assert found() == []
    stays = next(p for p in range(PAGES) if p not in plan.away)
    lost = found(memory=but(plan.home(stays), 5 * SLICE + 3, 0))
    assert len(lost) == 1 and f"page {stays} (never moved) lacks 1 of its writes" in lost[0] and "first by submission 5" in lost[0]
    moves = next(iter(plan.away))
    assert len(found(memory=but(plan.away[moves], AWAY * SLICE, 0))) == 1            # the page that moved
    for at, n in ((free, 0), (plan.home(moves), AWAY * SLICE), (plan.away[moves], 0), (plan.away[moves], TOTAL - 1)):
        stray = found(memory=but(at, n, mark(77, plan.serial + n)))
        assert len(stray) == 1 and "got the mark of page 77" in stray[0], (at, n)


def test_what_the_card_misread_is_named_for_the_pages_of_the_mask():
    plan = Runs(1, random.Random(1))
    moves, stays = plan.loose[0], 0
    results = array.array("I", bytes(PAGES * 16))
    assert plan.misread("x", vksparse.EVERY, results) == []
    for page in (moves, stays):
        results[page * 4:page * 4 + 3] = array.array("I", (3, 7, 0))
    assert len(plan.misread("x", vksparse.EVERY, results)) == 2
    only = plan.misread("x", plan.staying, results)
    assert len(only) == 1 and f"page {stays} (never moved) read 3 wrong words" in only[0] and f"{mark(stays, plan.serial + 7):#x}" in only[0]


def test_the_time_of_the_card(tmp_path):
    def client(name, pdev, number, gfx):
        (tmp_path / name).write_text(f"pos:\t0\ndrm-driver:\tamdgpu\ndrm-client-id:\t{number}\ndrm-pdev:\t{pdev}\ndrm-engine-gfx:\t{gfx} ns\ndrm-engine-compute:\t5 ns\n"
                                     "drm-engine-capacity-compute:\t4\ndrm-memory-vram:\t100 KiB\n")
    (tmp_path / "0").write_text("pos:\t0\nflags:\t02\n")
    assert vksparse.engine_ns(tmp_path) is None                        # no card, or a driver that does not count
    client("3", "0000:03:00.0", 12, 1000)
    client("4", "0000:03:00.0", 12, 1000)                              # the same client, opened twice
    client("5", "0000:03:00.0", 13, 70)
    client("6", "0000:0e:00.0", 12, 200)                               # another card
    assert vksparse.engine_ns(tmp_path) == 1270 + 3 * 5
    assert vksparse.engine_ns(tmp_path / "none") is None


def test_wine_and_proton_are_seen(tmp_path):
    for number, name in (("1", "systemd"), ("20", "wine-is-nice"), ("self", "wineserver")):
        (tmp_path / number).mkdir()
        (tmp_path / number / "comm").write_text(name + "\n")
    (tmp_path / "30").mkdir()                                          # a process that ended
    assert not vksparse.game_running(tmp_path, tmp_path / "none")
    for name in ("wineserver", "wine64-preloade"):                     # the kernel keeps 15 characters
        (tmp_path / "20/comm").write_text(name + "\n")
        assert vksparse.game_running(tmp_path, tmp_path / "none")


def test_a_native_game_of_steam_is_seen_as_tools_pc_use_sees_it(tmp_path):
    app = tmp_path / "user.slice/user-1000.slice/user@1000.service/app.slice"
    for other in ("app-steam@autostart.service", "app-steam-1234.scope", "app-steam-app730.slice"):
        (app / other).mkdir(parents=True)
    (tmp_path / "system.slice/app-steam-app730-1.scope").mkdir(parents=True)
    assert not vksparse.game_running(tmp_path / "none", tmp_path)
    (app / "app-steam-app730-4711.scope").mkdir()
    assert vksparse.game_running(tmp_path / "none", tmp_path)
    rule = (BENCH.parent / "tools/pc-use.sh").read_text(encoding="utf-8")
    assert """find "$PC_CGROUP/user.slice" -type d -name 'app-steam-app*.scope'""" in rule and "pgrep -a -x wineserver" in rule       # when that rule changes, this one has to


def test_the_length_of_a_frame_is_found_and_belongs_to_the_number_that_is_used():
    now = [0.0]

    def work(loops):
        now[0] += (0.4 + loops * 0.01) / 1000                          # 0.4 ms, and 10 microseconds for each loop
    loops, took = vksparse.calibrate(8, work, lambda: now[0])
    assert abs(took - 8) < 0.8 and took == pytest.approx(0.4 + loops * 0.01)
    loops, took = vksparse.calibrate(0.2, work, lambda: now[0])        # cannot be reached
    assert loops == 1 and took == pytest.approx(0.41)
    seen = []

    def unsteady(loops):                                               # every other group of three takes twice as long, so it never settles: the last number that was measured counts
        seen.append(loops)
        now[0] += loops * 0.01 * (1 + (len(seen) - 1) // 3 % 2) / 1000
    loops, took = vksparse.calibrate(8, unsteady, lambda: now[0])
    assert len(seen) == 15 and loops == seen[-1] and took == pytest.approx(loops * 0.01)


def test_work_that_takes_far_longer_than_asked_ends_the_test():
    """The kernel resets a card whose work takes too long, so a guess that is far off is not tried again."""
    now, seen = [0.0], []

    def jumps(loops):                                                  # 64 loops are quick, and more of them are much slower than 64 let expect
        seen.append(loops)
        now[0] += (0.64 if loops <= 64 else loops * 0.05) / 1000
    with pytest.raises(VkError, match="took 40.0 ms for work that was to take 8 ms"):
        vksparse.calibrate(8, jumps, lambda: now[0])
    assert seen == [64] * 3 + [800] * 3

    def slow(loops):                                                   # the first try is not chosen from --frame-ms: being slower than that is what the next one corrects
        now[0] += loops * 1 / 1000
    assert vksparse.calibrate(8, slow, lambda: now[0]) == (8, pytest.approx(8))


# --- what it asks of the driver -----------------------------------------------------------------------------------------------------------------------------------

class Recorder:
    """Stands in for libvulkan: keeps the calls and answers 0."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*args):
            self.calls.append((name, args))
            return 0
        return call


def bare(vk) -> vksparse.Sparse:
    card = vksparse.Sparse.__new__(vksparse.Sparse)
    u64 = vksparse.u64
    card.vk, card.dev, card.queue, card.bind_queue, card.layout, card.pipeline = vk, None, None, None, u64(1), u64(2)
    card.cmds, card.fences, card.for_binds = (vksparse.P * 4)(1, 2, 3, 4), [u64(100 + i) for i in range(6)], 4
    card.sparse, card.mems, card.chain, card.linked, card.probe_set = u64(9), [u64(50), u64(51)], [u64(70), u64(71)], 0, u64(8)
    return card


def test_a_submission_waits_for_the_one_before_and_lets_the_cpu_read():
    """Vulkan orders neither by itself: without the first barrier two submissions may overlap, without the second one the CPU may read old memory."""
    vk = Recorder()
    bare(vk).pages(1, 1, 5, 0, 2, 0)
    names = [name for name, _ in vk.calls if name.startswith("vkCmd")]
    assert names == ["vkCmdPipelineBarrier", "vkCmdBindPipeline", "vkCmdBindDescriptorSets", "vkCmdPushConstants", "vkCmdDispatch", "vkCmdPipelineBarrier"]
    first, last = (args for name, args in vk.calls if name == "vkCmdPipelineBarrier")
    barrier = lambda args: (args[1], args[2], args[5]._obj.sType, args[5]._obj.before, args[5]._obj.after)       # noqa: E731
    assert barrier(first) == (0x800, 0x800, 46, 0x40, 0x60)
    assert barrier(last) == (0x800, 0x4000, 46, 0x40, 0x2000)


def test_a_bind_is_what_was_asked_for():
    vk = Recorder()
    card = bare(vk)
    card.bind([])
    card.bind_now([])
    assert vk.calls == []                                              # a bind of nothing is not allowed (VkSparseBufferMemoryBindInfo, bindCount)
    seen = []

    def queue_bind(queue, n, info, fence):
        i = info._obj
        one = ctypes.cast(i.buffers, ctypes.POINTER(vksparse.SparseBufferBinds)).contents
        binds = ctypes.cast(one.binds, ctypes.POINTER(vksparse.SparseBind * one.n)).contents
        handle = lambda count, at: ctypes.cast(at, ctypes.POINTER(vksparse.u64)).contents.value if count else None       # noqa: E731
        seen.append(([(b.offset, b.size, b.memory, b.mem_offset) for b in binds], handle(i.nw, i.wait), handle(i.ns, i.signal), fence.value))
        return 0
    vk.vkQueueBindSparse = queue_bind
    card.bind([(3, (1, 7)), (5, None)], length=2, fence=4)
    page = vksparse.PAGE
    assert seen.pop() == ([(3 * page, 2 * page, 51, 7 * page), (5 * page, 2 * page, 0, 0)], None, None, 104)
    for _ in range(3):
        card.bind([(0, (0, 0))], link=True)
    assert [(wait, signals) for _, wait, signals, _ in seen] == [(None, 70), (70, 71), (71, 70)]                 # each waits for the one before it


class Loader(Recorder):
    """A driver with one graphics card, of which the program reads what it needs. The numbers of the places are those of vulkan_core.h, not the program's."""

    def __init__(self, numbers: dict[int, int], features=(44, 45)):
        super().__init__()
        self.numbers, self.features = numbers, features

    def vkEnumeratePhysicalDevices(self, inst, n, cards):
        n._obj.value = 1
        return 0

    def vkGetPhysicalDeviceProperties(self, card, raw):
        for at, value in {16: 2, **self.numbers}.items():                # deviceType: discrete
            vksparse.u32.from_buffer(raw, at).value = value
        raw[20:24] = b"Card"

    def vkGetPhysicalDeviceFeatures(self, card, has):
        for at in self.features:
            has[at] = 1

    def vkGetPhysicalDeviceQueueFamilyProperties(self, card, n, fam):
        n._obj.value = 1
        if fam is not None:
            fam[0].flags, fam[0].count = 15, 1

    def vkGetPhysicalDeviceMemoryProperties(self, card, mem):
        mem._obj.nt, mem._obj.types[0].flags = 1, 7

    def vkGetBufferMemoryRequirements(self, dev, buffer, need):
        need._obj.size, need._obj.align, need._obj.bits = 4096, 65536, 1


@pytest.mark.parametrize("numbers, strict", [({816: 1}, True), ({812: 1, 820: 1}, False)])
def test_what_a_page_without_memory_reads_is_defined_only_when_the_driver_says_so(monkeypatch, numbers, strict):
    vk = Loader(numbers | {4: 26 << 22 | 3 << 12 | 2})                 # residencyNonResidentStrict is the last field of the structure
    monkeypatch.setattr(vksparse.C, "CDLL", lambda name: vk)
    card = vksparse.Sparse()
    assert card.strict is strict and (card.kind, card.name) == ("discrete", "Card") and vksparse.setup(card)["driver_version"] == "26.3.2"
    vk.features = (44, 46)
    with pytest.raises(VkError, match="no sparse buffers"):
        vksparse.Sparse()


@pytest.mark.parametrize("binds", [0, 64])
def test_the_numbers_of_stall(monkeypatch, binds):
    """10 ms for each frame, of which the card works 6; 2 ms for each bind call, and 3 more until the bind is done; 50 ms for the last wait."""
    vk, now, busy, bound = Recorder(), [100.0], [10 ** 12], []

    def queue_bind(queue, n, info, fence):
        one = ctypes.cast(info._obj.buffers, ctypes.POINTER(vksparse.SparseBufferBinds)).contents
        bound.append([b.offset // vksparse.PAGE for b in ctypes.cast(one.binds, ctypes.POINTER(vksparse.SparseBind * one.n)).contents])
        now[0] += 0.002
        return 0

    def submit(*args):
        now[0] += 0.010
        busy[0] += 6 * 10 ** 6
        return 0

    def wait(dev, n, fence, every, limit):
        now[0] += 0.003 * (fence._obj.value == 104)                    # the fence of the binds
        return 0

    def idle(dev):
        now[0] += 0.050
        return 0
    vk.vkQueueBindSparse, vk.vkQueueSubmit, vk.vkWaitForFences, vk.vkDeviceWaitIdle = queue_bind, submit, wait, idle
    card = bare(vk)
    card.ahead, card.plain_set = 2, vksparse.u64(7)
    monkeypatch.setattr(vksparse, "time", types.SimpleNamespace(monotonic=lambda: now[0], perf_counter=lambda: now[0]))
    monkeypatch.setattr(vksparse, "engine_ns", lambda: busy[0])
    out = card.stall(binds, 0.1, 1)
    frames = 9 if binds else 10
    took = frames * (0.012 if binds else 0.010) + 0.050
    assert bound[0] == list(range(PAGES)) and [len(b) for b in bound[1:]] == [binds] * (5 + frames if binds else 0)
    assert [p for b in bound[1:] for p in b] == list(range(len(bound[1:]) * binds))                               # one after another
    assert (out["frames"], out["seconds"], out["frames_per_second"]) == (frames, round(took, 3), round(frames / took, 2))
    assert out["card_busy_share"] == round(frames * 0.006 / took, 3)
    assert (out["bind_call_ms_middle"], out["bind_alone_call_ms"], out["bind_alone_done_ms"]) == ((2, 2, 5) if binds else (0, 0, 0))


def test_the_driver_s_answers_about_a_fence():
    vk = Recorder()
    card = bare(vk)
    vk.vkGetFenceStatus = vk.vkWaitForFences = lambda *args: answer
    for answer, wait in ((2, vksparse.Late), (-4, vksparse.Lost), (-1, VkError)):
        with pytest.raises(VkError) as e:
            card.wait(0)
        assert e.type is wait
    for answer, finished in ((0, True), (1, False)):
        assert card.finished(0) is finished
    for answer in (-4, -1):                                            # not "still running"
        with pytest.raises(VkError):
            card.finished(0)


# --- the command line ---------------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def command(monkeypatch, capsys):
    """Calls main() with a card that cannot be opened. Returns the exit code, what was asked of the card, and what was printed. run.alarms: the seconds until the alarm, set before."""
    asked, alarms = [], []

    def card(*args):
        asked.append(args)
        raise VkError("the card was asked for")
    monkeypatch.setattr(vksparse, "Sparse", card)
    monkeypatch.setattr(vksparse, "game_running", lambda: False)
    monkeypatch.setattr(vksparse.signal, "signal", lambda *a: None)
    monkeypatch.setattr(vksparse.signal, "alarm", lambda s: alarms.append((s, len(asked))))

    def run(*args):
        asked.clear()
        alarms.clear()
        try:
            code = vksparse.main(list(args))
        except SystemExit as e:
            code = e.code
        return code, list(asked), capsys.readouterr().err
    run.alarms = alarms
    return run


@pytest.mark.parametrize("args, ahead", [
    (["check"], 2), (["stall"], 2), (["verify"], 2), (["verify", "--neighbors"], 4),                             # the defaults: once a default for --binds was above the limit
    (["stall", "--binds", f"0,{PAGES}"], 2), (["verify", "--binds", "1", "--rounds", "1", "--frame-ms", "100"], 2), (["verify", "--neighbors", "--rounds", "2047", "--ahead", "1"], 1)])
def test_arguments_that_are_all_right(command, args, ahead):
    code, asked, err = command(*args)
    assert (code, asked) == (2, [(False, "auto", ahead)]) and "the card was asked for" in err


def test_the_queue_that_was_asked_for_is_the_one_that_is_used(command):
    """Section 10 tells the reader to run everything a second time with --queue same. A program that dropped the option would repeat the first run."""
    for args, ahead in ((["stall", "--queue", "same"], 2), (["verify", "--queue", "same"], 2), (["verify", "--neighbors", "--queue", "same"], 4)):
        code, asked, _ = command(*args)
        assert (code, asked) == (2, [(False, "same", ahead)]), args


@pytest.mark.parametrize("args, what", [
    (["stall", "--binds", str(PAGES + 1)], "--binds"), (["stall", "--binds=-1"], "--binds"), (["stall", "--binds", "a"], "--binds"), (["verify", "--binds", "1,2"], "one number"),
    (["verify", "--rounds", "0"], "--rounds"), (["verify", "--neighbors", "--rounds", "2048"], "--rounds"), (["verify", "--ahead", "0"], "--ahead"), (["stall", "--ahead", "17"], "--ahead"),
    (["stall", "--seconds", "0"], "--seconds"), (["stall", "--seconds", "nan"], "--seconds"), (["stall", "--frame-ms", "0"], "--frame-ms"),
    (["stall", "--frame-ms", "100.1"], "--frame-ms"), (["verify", "--binds", "0"], "above 0"),
    (["stall", "--neighbors"], "--neighbors"), (["verify", "--neighbors", "--binds", "3"], "--neighbors")])
def test_arguments_that_are_refused_before_the_card_is_touched(command, args, what):
    code, asked, err = command(*args)
    assert code == 2 and asked == [] and what in err.splitlines()[-1]


def test_it_does_not_start_while_a_game_runs(command, monkeypatch):
    monkeypatch.setattr(vksparse, "game_running", lambda: True)
    for args in (["stall"], ["verify"], ["verify", "--neighbors"], ["check"], ["check", "--software"], ["verify", "--software"], ["stall", "--software"]):
        assert command(*args)[:2] == (3, []), args


@pytest.mark.parametrize("args, seconds", [
    (["check"], 1027), (["stall"], 5 * 6 + 120), (["stall", "--binds", "0,1", "--seconds", "100"], 320), (["verify"], 1027), (["verify", "--neighbors"], 458)])
def test_it_ends_by_itself_whatever_hangs(command, args, seconds):
    """vksparse sets the alarm before it touches the card. The seconds are what the runs may take, and 120."""
    command(*args)
    assert command.alarms == [(seconds, 0)]


# --- faults, on a card made of Python and on a software driver -----------------------------------------------------------------------------------------------------------

class Pretend(vksparse.Sparse):
    """A card that does everything right, in Python: it binds, and does the shader's modes 1 to 3. The loops of the program and all its checks are the real ones. Work that nobody
    has waited for counts as unfinished, and a bind is done at once."""
    store = [mmap.mmap(-1, size) for size in (vksparse.WORDS * 4, PAGES * vksparse.PAGE, PAGES * vksparse.PAGE)]

    def __init__(self, software=False, queue="auto", ahead=2):
        self.begin()
        self.kind, self.name, self.driver_version, self.families, self.work_family, self.bind_family = "software", "Python", 0, [(15, 1)], 0, 0
        self.vk, self.dev, self.ahead, self.for_binds, self.strict = Recorder(), None, ahead, ahead + 2, True
        self.fences = [vksparse.u64(i) for i in range(ahead + 3 + 2 * LOOSE)]
        self.work_at, *self.mems_at = (ctypes.addressof(ctypes.c_char.from_buffer(m)) for m in self.store)
        self.where, self.unfinished = {}, set()

    def bind(self, moves, length=1, fence=None, link=False):
        self.call("vkQueueBindSparse")
        self.where |= {page + i: at and (at[0], at[1] + i) for page, at in moves for i in range(length)}

    def wait(self, *fences):
        super().wait(*fences)
        self.unfinished -= set(fences)

    def finished(self, fence):
        return fence not in self.unfinished

    def idle(self):
        self.unfinished.clear()

    def busy_frame(self, slot, loops, wait=False):
        self.wait(slot)

    def stall(self, binds, seconds, loops):
        return {"binds_per_frame": binds}

    def ends(self, page, first, count):
        memory, chunk = self.where[page]
        at = self.mems_at[memory] + chunk * vksparse.PAGE
        return at + first * 2, at + vksparse.PAGE - (first + count) * 2

    def read(self, page, first, count):
        out = array.array("I", bytes(count * 4))
        if self.where.get(page):
            a, b = self.ends(page, first, count)
            out[0::2], out[1::2] = array.array("I", ctypes.string_at(a, count * 2)), array.array("I", ctypes.string_at(b, count * 2))[::-1]
        return out

    def pages(self, slot, mode, serial, first, count, to, mask=vksparse.EVERY, loops=0, known=0, wait=False):
        self.wait(slot)
        for page in range(PAGES):
            if not mask >> page % RUN & 1:
                continue
            marks = lambda a, n: array.array("I", range(mark(page, serial + a), mark(page, serial + a + n), PAGES))       # noqa: E731
            if mode == 2:
                ctypes.memmove(self.work_at + (to + page * count) * 4, self.read(page, first, count).tobytes(), count * 4)
                continue
            a, n = (first, count) if mode == 3 else (0, known)
            have, want = self.read(page, a, n), marks(a, n)
            wrong = [k for k in range(n) if have[k] != want[k]] if have != want else []
            if mode == 1 and self.where.get(page):
                new, (start, end) = marks(first, count), self.ends(page, first, count)
                ctypes.memmove(start, new[0::2].tobytes(), count * 2)
                ctypes.memmove(end, new[1::2][::-1].tobytes(), count * 2)
            line = array.array("I", (len(wrong), a + wrong[0], have[wrong[0]], 0) if wrong else (0, 0, 0, 0))
            ctypes.memmove(self.work_at + (to + page * 4) * 4, line.tobytes(), 16)
        self.unfinished.add(slot)
        if wait:
            self.wait(slot)


@pytest.fixture
def pretend(monkeypatch, capsys):
    """Runs the program on the stand-in card, or on one made from it. Returns the exit code, the JSON and what stands on stderr."""
    monkeypatch.setattr(vksparse, "game_running", lambda: False)
    monkeypatch.setattr(vksparse, "calibrate", lambda frame_ms, work: (1, frame_ms))
    monkeypatch.setattr(vksparse.signal, "signal", lambda *a: None)
    monkeypatch.setattr(vksparse.signal, "alarm", lambda s: None)

    def run(*args, card=Pretend, first=""):
        monkeypatch.setattr(vksparse, "Sparse", card)
        monkeypatch.setattr(Runs, "__init__", Runs.__init__)           # some of the faults below change both, and both are put back
        exec(first, vars(vksparse) | {"vksparse": vksparse, "Sparse": card})
        try:
            code = vksparse.main(list(args))
        except KeyboardInterrupt:
            code = "Ctrl+C went through"                                # and would end pytest
        out, err = capsys.readouterr()
        return code, json.loads(out) if out else None, err
    return run


def test_a_card_that_does_everything_right_passes(pretend):
    code, out, err = pretend("verify", "--rounds", "4")
    assert (code, out["faults"], out["first_faults"], out["rounds"], out["binds_per_round"], err) == (0, 0, [], 4, 256, "")
    assert out["pages_without_memory_read_zero"] is True and out["pages_with_memory_at_the_end"] > 256
    code, out, err = pretend("verify", "--neighbors", "--rounds", "2")
    assert (code, out["faults"], out["first_faults"], out["rounds"], out["bind_calls"], out["pages_moved_in_a_round"], err) == (0, 0, [], 2, 2 * 2 * LOOSE, 320, "")


def in_order(self, moves, length=1, fence=None, link=False):
    Pretend.bind(self, moves, length)
    self.unfinished.add(fence)                                         # done only when somebody has waited for it


def in_the_call(self, moves, length=1, fence=None, link=False):
    self.idle()                                                        # the call waits for the work
    Pretend.bind(self, moves, length)


def soon(self, moves, length=1, fence=None, link=False):
    Pretend.bind(self, moves, length)
    self.unfinished.add(fence)
    self.later = {f for f in self.unfinished if f >= self.for_binds}


def pages_and_soon(self, *args, **more):
    Pretend.pages(self, *args, **more)
    self.unfinished -= getattr(self, "later", set())                   # a thread of the driver has done the binds by the time of the next submission


def all_at_once(self, fence):
    was = Pretend.finished(self, fence)
    self.unfinished.clear()                                            # everything finishes between two looks
    return was


@pytest.mark.parametrize("driver, returned, done", [
    ({}, 20, 20),                                                      # beside the work, at once
    ({"bind": in_order}, 20, 0),                                       # in order with the work, as Mesa's software driver
    ({"bind": in_the_call}, 0, 0),
    ({"bind": soon, "pages": pages_and_soon}, 20, 10),                 # in a thread: only the last look sees it, for the two and three binds of a round whose write still has its fence
    ({"bind": in_order, "finished": all_at_once}, 0, 0)])              # the bind was not done while the write ran, whichever is asked first
def test_binds_that_were_only_queued_are_told_from_binds_that_were_done(pretend, driver, returned, done):
    code, out, _ = pretend("verify", "--neighbors", "--rounds", "2", card=type("Driver", (Pretend,), driver))
    assert code == 0 and out["bind_calls"] == 20
    assert (out["bind_calls_returned_while_the_card_wrote"], out["binds_done_while_the_card_wrote_at_least"]) == (returned, done)



# --- the whole program on Mesa's software driver ---------------------------------------------------------------------------------------------------------

def program(*args, first: str = "") -> subprocess.CompletedProcess:
    code = (f"import sys\nfrom tgosbench import vksparse\nfrom tgosbench.vksparse import *\nvksparse.game_running = lambda: False\n{first}\n"
            "sys.exit(vksparse.main(sys.argv[1:]))")
    return subprocess.run([sys.executable, "-c", code, *args, "--software"], cwd=BENCH, capture_output=True, text=True, timeout=60)


def lavapipe(env: dict[str, str]) -> list[Path]:
    """The files that tell the Vulkan loader where Mesa's software driver is, in the places where the loader looks (its LoaderDriverInterface.md)."""
    named = env.get("VK_DRIVER_FILES") or env.get("VK_ICD_FILENAMES")
    if named:
        places = [Path(p) for p in named.split(os.pathsep) if p]
    else:
        home = Path(env.get("HOME", "/"))
        roots = [env.get("XDG_CONFIG_HOME") or home / ".config", *(env.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"), "/etc",
                 env.get("XDG_DATA_HOME") or home / ".local/share", *(env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
        places = [Path(r) / "vulkan/icd.d" for r in roots if r]
    files = [f for p in places for f in (sorted(p.glob("*.json")) if p.is_dir() else [p])]
    return [f for f in files if f.name.startswith("lvp_icd") and f.is_file()]


def test_where_the_software_driver_is_looked_for(tmp_path):
    folder = tmp_path / "share/vulkan/icd.d"
    folder.mkdir(parents=True)
    (folder / "radeon_icd.json").touch()
    env = {"XDG_DATA_DIRS": f"{tmp_path}/share", "HOME": str(tmp_path)}
    here = lavapipe(env)                                               # /etc/vulkan may have one
    (folder / "lvp_icd.x86_64.json").touch()
    file = folder / "lvp_icd.x86_64.json"
    assert file not in here and file in lavapipe(env)
    assert lavapipe({"VK_DRIVER_FILES": str(folder)}) == lavapipe({"VK_ICD_FILENAMES": f"/nowhere/a.json:{file}"}) == [file]
    assert lavapipe(env | {"VK_DRIVER_FILES": "/nonexistent/lvp_icd.json"}) == [] == lavapipe({"VK_DRIVER_FILES": str(folder / "radeon_icd.json")})


@pytest.fixture(scope="module")
def driver():
    """Whether the driver is there is decided here, not by the program: once a program that misread the driver's answers let all these tests skip themselves."""
    try:
        ctypes.CDLL(ctypes.util.find_library("vulkan") or "libvulkan.so.1")
    except OSError:
        pytest.skip("Mesa's software Vulkan driver is not installed: no Vulkan loader")
    if not lavapipe(dict(os.environ)):
        pytest.skip("Mesa's software Vulkan driver is not installed: no lvp_icd*.json")
    r = program("check")
    assert r.returncode == 0, r.stderr                                 # also with a Mesa so old that its software driver has no sparse buffers: update it
    return json.loads(r.stdout)


def test_check_prints_the_setup(driver):
    assert driver["test"] == "check" and driver["setup"]["kind"] == "software" and driver["setup"]["pages"] == PAGES


def test_verify_on_a_software_driver(driver, tmp_path):
    r = program("verify", "--rounds", "5", "--binds", "256", "--frame-ms", "4", "--out", str(tmp_path / "r.json"))
    out = json.loads(r.stdout)
    assert (r.returncode, out["faults"], out["rounds"]) == (0, 0, 5), r.stdout + r.stderr
    assert out["pages_with_memory_at_the_end"] > 256 and json.loads((tmp_path / "r.json").read_text()) == out


def test_neighbors_on_a_software_driver(driver):
    r = program("verify", "--neighbors", "--rounds", "2", "--frame-ms", "4")
    out = json.loads(r.stdout)
    assert (r.returncode, out["faults"], out["rounds"], out["bind_calls"]) == (0, 0, 2, 2 * 2 * LOOSE), r.stdout + r.stderr
    assert out["binds_done_while_the_card_wrote_at_least"] == 0        # this driver does binds in order with the work


def test_a_short_stall_on_a_software_driver(driver):
    r = program("stall", "--binds", "0,64", "--seconds", "0.2", "--frame-ms", "4")
    assert r.returncode == 0, r.stderr
    runs = json.loads(r.stdout)["runs"]
    assert [run["binds_per_frame"] for run in runs] == [0, 64] and all(run["frames"] > 0 for run in runs)
    assert runs[0]["bind_call_ms_middle"] == 0 < runs[1]["bind_call_ms_middle"]
    assert runs[0]["bind_alone_done_ms"] == 0 < runs[1]["bind_alone_call_ms"] <= runs[1]["bind_alone_done_ms"]


# A kernel that takes the whole mapping of a run away when one page of it moves, and writes the rest again only after the next submission.
WHOLE_MAPPING = """
class Faulty(Sparse):
    owed = None
    def bind(self, moves, length=1, fence=None, link=False):
        if length == 1:
            page = moves[0][0]
            self.owed = page - page % RUN + (RUN - 1 if page % RUN < RUN // 2 else 0)
            super().bind([(self.owed, None)])
        super().bind(moves, length, fence, link)
    def pages(self, *args, **more):
        super().pages(*args, **more)
        if self.owed is not None:
            super().bind([(self.owed, self.home(self.owed))])
            self.owed = None
def remember(self, *args, was=Runs.__init__):
    was(self, *args)
    Faulty.home = staticmethod(self.home)
Runs.__init__ = remember
vksparse.Sparse = Faulty
"""
# A driver that forgets the last page of each bind.
FORGETS = """
class Faulty(Sparse):
    def bind(self, moves, length=1, fence=None, link=False):
        super().bind(moves[:-1] if length == 1 and len(moves) > 1 else moves, length, fence, link)
vksparse.Sparse = Faulty
"""
# A driver that loses the card at the first bind.
LOSES = """
class Faulty(Sparse):
    def call(self, name, *args):
        super().call(name, *args)
        if name == "vkQueueBindSparse":
            raise Lost(name + ": the card was lost (-4)")
vksparse.Sparse = Faulty
"""


# A page that never moves has no memory while the card compares, and is back where it was afterward: the memory is right at the end.
UNREADABLE = """
class Faulty(Sparse):
    def pages(self, slot, mode, *args, **more):
        if mode == 3:
            super().bind_now([(0, None)])
        super().pages(slot, mode, *args, **more)
        if mode == 3:
            super().bind_now([(0, self.home(0))])
def remember(self, *args, was=Runs.__init__):
    was(self, *args)
    Faulty.home = staticmethod(self.home)
Runs.__init__ = remember
vksparse.Sparse = Faulty
"""
# FORGETS, and from the bind number AFTER on every wait ends as END says: with that answer of the driver, or with Ctrl+C.
FORGETS_AND_ENDS = """
class Answer:
    def __getattr__(self, name):
        return lambda *args: END
class Faulty(Sparse):
    binds = 0
    def bind(self, moves, length=1, fence=None, link=False):
        self.binds += 1
        super().bind(moves[:-1] if length == 1 and len(moves) > 1 else moves, length, fence, link)
    def call(self, name, *args):
        if name == "vkWaitForFences" and self.binds >= AFTER:
            if END is None:
                raise KeyboardInterrupt
            self.vk = Answer()
        super().call(name, *args)
vksparse.Sparse = Faulty
"""


@pytest.fixture(params=["on a card made of Python", "on Mesa's software driver"])
def tried(request):
    """Runs the program with a fault in front of the card. Returns the exit code, the JSON and what stands on stderr."""
    if "Python" in request.param:
        return request.getfixturevalue("pretend")
    request.getfixturevalue("driver")

    def run(*args, first=""):
        r = program(*args, first=first)
        return r.returncode, json.loads(r.stdout) if r.stdout else None, r.stderr
    return run


def test_a_page_that_is_away_for_a_moment_is_found(tried):
    code, out, err = tried("verify", "--neighbors", "--rounds", "1", "--frame-ms", "4", first=WHOLE_MAPPING)
    assert code == 1 and out["faults"] > 0, err
    assert any("(never moved) lacks" in f for f in out["first_faults"])


def test_a_page_that_the_card_cannot_read_for_a_moment_is_found(tried):
    code, out, err = tried("verify", "--neighbors", "--rounds", "1", "--frame-ms", "4", first=UNREADABLE)
    assert (code, out["faults"]) == (1, 3), err                        # one for each comparison that page 0 is in
    assert all("page 0 (never moved) read" in f and "wrong words through the buffer" in f for f in out["first_faults"])


@pytest.mark.parametrize("args", [["--binds", "64"], ["--neighbors"]])
def test_a_bind_that_never_happens_is_found(tried, args):
    code, out, err = tried("verify", "--rounds", "2", "--frame-ms", "4", *args, first=FORGETS)
    assert code == 1 and out["faults"] > 0 and len(out["first_faults"]) == min(out["faults"], 20), err


def test_a_lost_card_is_an_error_of_stall(driver):
    r = program("stall", "--seconds", "0.1", first=LOSES)
    assert r.returncode == 2 and "the card was lost" in r.stderr and not r.stdout


def test_a_lost_card_is_a_fault_of_verify(tried):
    code, out, _ = tried("verify", "--neighbors", "--rounds", "1", first=LOSES)
    assert (code, out["faults"]) == (1, 1) and "the card was lost" in out["first_faults"][0]


@pytest.mark.parametrize("args, after, rounds", [(["--binds", "64"], 3, 3), (["--neighbors"], 14, 2)])
@pytest.mark.parametrize("end, says", [(2, "vkWaitForFences: the card did not finish within 30 seconds (2)"), (-4, "vkWaitForFences: the card was lost (-4)"),
                                       (-1, "vkWaitForFences: -1"), (None, None)])
def test_what_was_found_before_the_end_is_kept(tried, tmp_path, args, after, rounds, end, says):
    file = tmp_path / "r.json"
    code, out, err = tried("verify", "--rounds", "5", "--frame-ms", "4", *args, "--out", str(file), first=f"END, AFTER = {end}, {after}\n{FORGETS_AND_ENDS}")
    assert code == 1 and out["rounds"] == rounds and out["seed"] == 1 and json.loads(file.read_text()) == out, err
    assert "round 1: " in out["first_faults"][0] and "setup" in out
    if says:
        assert out["ended_by"] == says and says in err and "interrupted" not in out and out["faults"] > 1
        assert says in out["first_faults"] or out["faults"] > 20
    else:
        assert out["interrupted"] is True and "ended_by" not in out


@pytest.mark.parametrize("end, code, faults", [(2, 1, 1), (-4, 1, 1), (-1, 2, None), (None, 130, 0)])
def test_an_end_before_the_first_round(pretend, end, code, faults):
    """A card that hangs or is lost is a fault at any time. Another error before the first round means that the program could not run."""
    got, out, err = pretend("verify", first=f"END, AFTER = {end}, 0\n{FORGETS_AND_ENDS}", card=type("Waits", (Pretend,), {"open": lambda self: self.wait(0)}))
    assert (got, out and out["faults"]) == (code, faults) and bool(err) is (end is not None)


def test_ctrl_c_keeps_what_stall_has_measured(pretend):
    def stall(self, binds, seconds, loops):
        if binds == 512:
            raise KeyboardInterrupt
        return {"binds_per_frame": binds}
    code, out, err = pretend("stall", card=type("Stopped", (Pretend,), {"stall": stall}))
    assert (code, out["runs"], out["interrupted"], err) == (130, [{"binds_per_frame": 0}, {"binds_per_frame": 64}], True, "")
    code, out, _ = pretend("stall")
    assert code == 0 and [r["binds_per_frame"] for r in out["runs"]] == [0, 64, 512, 2048, 0] and "interrupted" not in out


def test_a_file_that_cannot_be_written_does_not_lose_the_result(pretend, tmp_path):
    file = str(tmp_path / "none/r.json")
    code, out, err = pretend("verify", "--rounds", "1", "--out", file)
    assert (code, out["faults"]) == (2, 0) and "--out was not written" in err and len(err.splitlines()) == 1
    code, out, err = pretend("verify", "--rounds", "1", "--binds", "64", "--out", file, first=FORGETS)
    assert code == 1 and out["faults"] > 0 and "--out was not written" in err                                     # faults count more
