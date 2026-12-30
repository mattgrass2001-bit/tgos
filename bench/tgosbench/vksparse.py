"""Move pages of sparse memory while the card is busy, as a game that streams its textures does. Plain Python over libvulkan; nothing to install.

A game with "tiled" textures binds and unbinds 64 KiB pages of them all the time while the camera turns (vkQueueBindSparse). With an AMD card every such page is one
change of the card's page tables by the kernel. Linux 7.3 makes each change wait for all the work that the game has already given the card, and the game's next work wait
for the change (KI-782, read in drivers/gpu/drm/amd/amdgpu: amdgpu_vm_clear_freed, amdgpu_cs_vm_handling). This program does the same without a game:

    python3 -m tgosbench.vksparse check
    python3 -m tgosbench.vksparse stall  [--binds 0,64,512,2048,0 --seconds 6 --frame-ms 8 --ahead 2] [--queue same] [--out FILE.json]
    python3 -m tgosbench.vksparse verify [--rounds 300 --binds 256] [--out FILE.json]
    python3 -m tgosbench.vksparse verify --neighbors [--rounds 100] [--out FILE.json]

`stall` keeps the card busy with compute work, --ahead frames in front of the card, and before every frame moves --binds pages of a sparse buffer that the work does not
use. It says how many frames a second the card finished, how long vkQueueBindSparse held the caller, and what share of the time the card worked for this program (from
the kernel's own count, /proc/self/fdinfo). Fewer frames with more moves have two possible causes: the card waited for the binds, or the binds by themselves take longer than the
frames that lie ahead. So before each entry it times the same bind while nothing is on the card (bind_alone_call_ms, bind_alone_done_ms).

`verify` is the check of a changed driver or kernel: it moves and removes random pages while other work is on the card, then lets the card write a mark into the first and
the last word of every page and reads the marks back, through the sparse buffer and through the memory behind it. A page table that is stale, written too late or not flushed
puts a mark into the wrong place. A wrong mapping of the middle of a page is not seen. It ends with 1 when one mark is wrong, when the driver says that the card was lost, or when the
card does not finish within 30 seconds. What was found before such an end is printed too.

`verify --neighbors` is the check of a kernel that lets changes of the page tables overtake work that runs: a page that nobody moved has to stay reachable all the time.
Every run of 32 pages (2 MiB) is bound in one piece to memory in one piece, so that the driver and the kernel can hold it as one mapping. Then the card writes into the
pages that stay, several submissions in a row, and meanwhile single pages in the middle of every run are bound to other memory, and later back. A kernel that takes the whole
mapping away and writes the rest of it again a moment later loses writes in between. So that a later write cannot hide a lost one, every write of a round goes to a word of
its own, and its value says which page and which write it is. The card also reads words that were written before the moves, and counts the wrong ones.
Two numbers say whether binds and work overlapped. bind_calls_returned_while_the_card_wrote counts calls that came back before the write given just before them had finished; a driver
that only puts the bind into a queue does that always. binds_done_while_the_card_wrote_at_least counts binds that the driver called done (their own fence) while that write still
ran. It is a lower bound, because the program looks only twice, right after the call and right before it waits anyway: a look must not hold up the test.

What the program may expect, from the Vulkan specification (chapter "Sparse Resources"): "Applications can access other ranges of the same resource while a bind operation is
executing" (Sparse Resource Memory Binding). So the pages that stay need no waiting. Everything else does, and the program waits: no submission touches a page from before
it is bound anew until the fence of that bind is signaled, a page is bound again only after the bind before it has finished (vkQueueBindSparse), and no piece of memory is ever
bound to two pages. A mark that is missing or in the wrong place is therefore the fault of the driver, the kernel or the card. Pages without memory may be read and written; what
they read is defined (zero) only with residencyNonResidentStrict, and `verify` looks at it only then.

--queue: `auto` binds on the queue family that can do nothing else, where the driver has one (RADV has). `same` binds on the queue of the work, which is what vkd3d-proton does when
a game moves tiles, because every queue family of RADV for graphics, compute or copies can bind (read in vkd3d-proton f5210c14 and Mesa 26.3.2). Try both. RADV does the binds of its own bind queue
in a thread of the driver, so the time of the call says little there.

It takes 260 MiB of the card, ends by itself, and refuses to start while a game runs: its work would slow it. A game is what tools/pc-use.sh calls one, a game that Steam started or
anything in Wine or Proton. `--software` uses a software Vulkan driver, to try the program, not to measure. Exit codes: 0 no fault, 1 faults, 2 it could not run or could not write
--out, 3 a game runs, 130 stopped with Ctrl+C and no fault until then.

The shader is in SHADER below; the SPIR-V in SPIRV was made from it with `glslangValidator -V --target-env vulkan1.0` (glslang 15.1.0). SHADER_SUM is the SHA-256 of the
text followed by the SPIR-V, so that a unit test sees when only one of the two was changed.
"""
from __future__ import annotations

import argparse
import array
import base64
import ctypes as C
import ctypes.util
import json
import os
import platform
import random
import signal
import sys
import time
from pathlib import Path

from .vkload import (KINDS, AllocInfo, AppInfo, BeginInfo, BufferInfo, CmdInfo, DeviceInfo, FenceInfo, Head, InstanceInfo, MemProps, P, PoolInfo, QueueInfo,
                     QueueProps, Requirements, SubmitInfo, VkError, choose, struct_, u32, u64)

PAGE = 64 << 10                         # what a game binds at a time: one tile of a texture
PAGES = 2048                            # pages of the sparse buffer; each of the two memories behind it has room for all of them
WORDS = 1 << 20                         # 32-bit words of the ordinary buffer that the compute work writes
GROUP = 64                              # invocations in one work group of the shader
SPREAD = 37                             # stall: page p lies at chunk 37 * p, so neighbors in the buffer are no neighbors in the memory and no driver can merge two moves
RUN = 32                                # neighbors: pages that are bound in one piece, 2 MiB: what one large entry of an AMD card's page table covers
LOOSE = 5                               # neighbors: pages of each run that move
SLICES, SLICE = 16, 64                  # neighbors: submissions in a round, and words that each of them writes into every page
TOTAL = SLICES * SLICE                  # words of a page that a round uses, half of them at its start and half at its end
AWAY, BACK = SLICES // 2, SLICES - 1    # neighbors: the slices that are written when all moved pages are away, and when all are back
EVERY = 0xffffffff                      # the mask that names every page of a run
WINE = {name[:15] for name in ("wineserver", "wineserver64", "wine-preloader", "wine64-preloader")}          # the kernel keeps 15 characters of a program's name
SPARSE_BINDING, SPARSE_RESIDENCY, STORAGE = 1, 2, 0x20
F_SPARSE_BINDING, F_SPARSE_RESIDENCY_BUFFER, FEATURES = 44, 45, 55          # places in VkPhysicalDeviceFeatures
STRICT_AT = 816                         # VkPhysicalDeviceProperties.sparseProperties.residencyNonResidentStrict
Q_COMPUTE, Q_SPARSE = 2, 8
M_LOCAL, M_VISIBLE, M_COHERENT = 1, 2, 4
M_ASK_FIRST = 0x20 | 0x40 | 0x80        # protected, and the two of AMD that need the feature deviceCoherentMemory
Q_PROTECTED = 0x10
COMPUTE_STAGE, COMPUTE_POINT, STORAGE_BUFFER = 0x20, 1, 7
AT_COMPUTE, AT_HOST, SHADER_READ, SHADER_WRITE, HOST_READ = 0x800, 0x4000, 0x20, 0x40, 0x2000
LOST, TIMEOUT = -4, 2                   # VK_ERROR_DEVICE_LOST, VK_TIMEOUT
WAIT = u64(30 * 10 ** 9)                # no wait for the card is longer than this

SHADER = """#version 450
layout(local_size_x = 64) in;
layout(push_constant) uniform Push {
    uint iters; uint mode; uint serial; uint page_words; uint pages; uint mask; uint first; uint count; uint known; uint to;
} pc;
layout(set = 0, binding = 0) buffer Work { uint work[]; };
layout(set = 0, binding = 1) coherent buffer Probe { uint probe[]; };
uint mixbits(uint x) { x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16; return x; }
uint place(uint page, uint n) { return page * pc.page_words + ((n & 1u) == 0u ? n >> 1 : pc.page_words - 1u - (n >> 1)); }
uint mark(uint page, uint n) { return (pc.serial + n) * pc.pages + page; }
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (pc.mode == 0u) {                                              // work that has nothing to do with the sparse buffer
        uint x = i * 747796405u + 2891336453u;
        for (uint n = 0u; n < pc.iters; ++n) x = mixbits(x + n);
        work[i] = x;
        return;
    }
    if (i >= pc.pages || (pc.mask >> (i & 31u) & 1u) == 0u) return;
    if (pc.mode == 2u) {                                              // read `count` words of the page back
        for (uint n = 0u; n < pc.count; ++n) work[pc.to + i * pc.count + n] = probe[place(i, pc.first + n)];
        return;
    }
    uint x = i, bad = 0u, where = 0u, saw = 0u;
    for (uint n = 0u; n < pc.count; ++n) {                            // mode 1: write `count` marks, spread over the time, and look at `known` older ones. mode 3: look at `count` marks
        for (uint k = 0u; k < pc.iters; ++k) x = mixbits(x + k);
        if (pc.mode == 3u || pc.known != 0u) {
            uint m = pc.mode == 3u ? pc.first + n : n % pc.known;
            uint got = probe[place(i, m)];
            if (got != mark(i, m)) {
                if (bad == 0u) { where = m; saw = got; }
                ++bad;
            }
        }
        if (pc.mode == 1u) probe[place(i, pc.first + n)] = mark(i, pc.first + n);
    }
    uint at = pc.to + i * 4u;
    work[at] = bad; work[at + 1u] = where; work[at + 2u] = saw; work[at + 3u] = x;
}
"""
SHADER_SUM = "f592f42a11cd39d78cc0dd6b408cd9b7137a3603d902ee2c05bc286de9f04aa1"
SPIRV = base64.b64decode(
    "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"
)

ShaderInfo = struct_("ShaderInfo", *Head, ("flags", u32), ("size", C.c_size_t), ("code", P))
LayoutBinding = struct_("LayoutBinding", ("binding", u32), ("type", u32), ("count", u32), ("stages", u32), ("samplers", P))
SetLayoutInfo = struct_("SetLayoutInfo", *Head, ("flags", u32), ("n", u32), ("bindings", P))
PushRange = struct_("PushRange", ("stages", u32), ("offset", u32), ("size", u32))
PipeLayoutInfo = struct_("PipeLayoutInfo", *Head, ("flags", u32), ("nl", u32), ("layouts", P), ("np", u32), ("ranges", P))
StageInfo = struct_("StageInfo", *Head, ("flags", u32), ("stage", u32), ("module", u64), ("name", C.c_char_p), ("spec", P))
ComputeInfo = struct_("ComputeInfo", *Head, ("flags", u32), ("stage", StageInfo), ("layout", u64), ("base", u64), ("index", C.c_int32))
PoolSize = struct_("PoolSize", ("type", u32), ("count", u32))
DescPoolInfo = struct_("DescPoolInfo", *Head, ("flags", u32), ("sets", u32), ("n", u32), ("sizes", P))
DescAllocInfo = struct_("DescAllocInfo", *Head, ("pool", u64), ("n", u32), ("layouts", P))
DescBuffer = struct_("DescBuffer", ("buffer", u64), ("offset", u64), ("range", u64))
WriteSet = struct_("WriteSet", *Head, ("set", u64), ("binding", u32), ("element", u32), ("count", u32), ("type", u32), ("image", P), ("buffer", P), ("view", P))
SparseBind = struct_("SparseBind", ("offset", u64), ("size", u64), ("memory", u64), ("mem_offset", u64), ("flags", u32))
SparseBufferBinds = struct_("SparseBufferBinds", ("buffer", u64), ("n", u32), ("binds", P))
BindSparseInfo = struct_("BindSparseInfo", *Head, ("nw", u32), ("wait", P), ("nb", u32), ("buffers", P), ("no", u32), ("opaque", P), ("ni", u32), ("images", P),
                         ("ns", u32), ("signal", P))
MemoryBarrier = struct_("MemoryBarrier", *Head, ("before", u32), ("after", u32))
Push = struct_("Push", *((name, u32) for name in ("iters", "mode", "serial", "page_words", "pages", "mask", "first", "count", "known", "to")))
# sizeof() of each as a C compiler lays it out for x86-64 and aarch64 (vulkan_core.h 1.3.275); the unit test compares
SIZES = {"ShaderInfo": 40, "LayoutBinding": 24, "SetLayoutInfo": 32, "PushRange": 12, "PipeLayoutInfo": 48, "StageInfo": 48, "ComputeInfo": 96, "PoolSize": 8,
         "DescPoolInfo": 40, "DescAllocInfo": 40, "DescBuffer": 24, "WriteSet": 64, "SparseBind": 40, "SparseBufferBinds": 24, "BindSparseInfo": 96, "MemoryBarrier": 24, "Push": 40}


class Lost(VkError):
    """The driver says that the card was lost: a page fault that it could not survive, or a hang."""


class Late(VkError):
    """The card did not finish its work within WAIT."""


def mark(page: int, serial: int) -> int:
    """What the shader writes into a page. `serial` counts the writes into one page and starts above 0, so a mark is never 0 and no two writes of a run have the same one."""
    return serial * PAGES + page


def whose(value: int) -> str:
    """The page that a mark belongs to, for the messages."""
    return f"the mark of page {value % PAGES}" if value >= PAGES else "no mark"


def families(found: list[tuple[int, int]], want: str = "auto") -> tuple[int, int]:
    """(family for the compute work, family for the binds) out of [(flags, count)]. `auto` takes a family that can only bind when there is one: not RADV's family for
    copies, which can bind too. `same` binds on the work's queue."""
    work = next((i for i, (flags, count) in enumerate(found) if flags & Q_COMPUTE and count), None)
    if work is None:
        raise VkError("no queue for compute work")
    own = next((i for i, (flags, count) in enumerate(found) if flags & ~Q_PROTECTED == Q_SPARSE and count), None)
    if want == "auto" and own is not None:
        return work, own
    if found[work][0] & Q_SPARSE:
        return work, work
    anyone = next((i for i, (flags, count) in enumerate(found) if flags & Q_SPARSE and count), None)
    if anyone is None:
        raise VkError("no queue that binds sparse memory")
    return work, anyone


def visible(types: list[tuple[int, int]], bits: int) -> int:
    """The memory type for the pages: one that the CPU can read without flushing (for `verify`), on the card where there is a choice. [(flags, heap)], and the
    types that the buffers allow."""
    good = [i for i, (flags, _) in enumerate(types) if bits >> i & 1 and flags & M_VISIBLE and flags & M_COHERENT and not flags & M_ASK_FIRST]
    if not good:
        raise VkError("no memory type that the CPU can read for these buffers")
    return min(good, key=lambda i: (not types[i][0] & M_LOCAL, i))


def stall_moves(cursor: int, count: int, side: list[int]) -> list[tuple[int, int, int]]:
    """The next `count` moves of `stall`: [(page, memory 0 or 1, chunk)]. Each page changes between the two memories and keeps its chunk number there."""
    moves = []
    for k in range(count):
        page = (cursor + k) % PAGES
        side[page] ^= 1
        moves.append((page, side[page], page * SPREAD % PAGES))
    return moves


class Book:
    """Which page of the sparse buffer has which chunk of memory, for `verify`."""

    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        self.where: dict[int, tuple[int, int]] = {}                    # page -> (memory, chunk)
        self.free = [(m, c) for m in (0, 1) for c in range(PAGES)]

    def round(self, count: int, remove: float = 0.15) -> list[tuple[int, tuple[int, int] | None]]:
        """Random pages get another chunk, or none. A chunk that a page gives up in this round is free only in the next one."""
        given_up, moves = [], []
        for page in self.rng.sample(range(PAGES), min(count, PAGES)):
            old = self.where.pop(page, None)
            if old is not None:
                given_up.append(old)
            if old is not None and self.rng.random() < remove:
                moves.append((page, None))
                continue
            new = self.free.pop(self.rng.randrange(len(self.free)))
            self.where[page] = new
            moves.append((page, new))
        self.free += given_up
        return moves

    def faults(self, epoch: int, through_buffer, in_memory, strict: bool) -> list[str]:
        """Compare what the card wrote in round `epoch`. through_buffer(page, end) is the first (end 0) or last (end 1) word of the page as the card read it through the
        sparse buffer, in_memory(memory, chunk, end) the same word of a chunk as the CPU reads it."""
        out = []
        for end, word in enumerate(("first", "last")):
            serial = epoch * 2 + end
            for page in range(PAGES):
                got, at = through_buffer(page, end), self.where.get(page)
                if at is None:
                    if strict and got:
                        out.append(f"round {epoch}: page {page} has no memory and its {word} word reads {got:#x}")
                    continue
                want = mark(page, serial)
                if got != want:
                    out.append(f"round {epoch}: the {word} word of page {page} reads {got:#x} ({whose(got)}) through the buffer, not its mark {want:#x}")
                if (there := in_memory(*at, end)) != want:
                    out.append(f"round {epoch}: page {page} is at memory {at[0]} chunk {at[1]}, whose {word} word is {there:#x} ({whose(there)}), not its mark {want:#x}")
            for m, c in self.free:
                if (there := in_memory(m, c, end)) // PAGES == serial:
                    out.append(f"round {epoch}: memory {m} chunk {c} belongs to no page and got {whose(there)} of this round in its {word} word")
        return out


class Runs:
    """One round of `verify --neighbors`: where each run of pages lies, which pages move, and what must be in the memory at the end."""

    def __init__(self, number: int, rng: random.Random):
        self.number, self.serial = number, number * TOTAL
        self.memory = number % 2                                       # the runs lie in one memory, the pages that move go to the other; the next round changes the two
        self.shift = rng.randrange(PAGES // RUN)
        self.loose: list[int] = []                                     # places in a run, never its first or last and never two side by side
        while len(self.loose) < LOOSE:
            place = rng.randrange(1, RUN - 1)
            if all(abs(place - other) > 1 for other in self.loose):
                self.loose.append(place)
        self.moving = sum(1 << place for place in self.loose)
        self.staying = EVERY ^ self.moving
        pages = [run * RUN + place for run in range(PAGES // RUN) for place in self.loose]
        self.away = {page: (1 - self.memory, chunk) for page, chunk in zip(pages, rng.sample(range(PAGES), len(pages)))}

    def home(self, page: int) -> tuple[int, int]:
        """The chunk of a page while its run is in one piece. Runs that are side by side in the buffer are not side by side in the memory, so no two become one mapping."""
        return self.memory, (page // RUN * SPREAD + self.shift) % (PAGES // RUN) * RUN + page % RUN

    def whole(self) -> list[tuple[int, tuple[int, int]]]:
        return [(page, self.home(page)) for page in range(0, PAGES, RUN)]

    def moves(self, place: int, back: bool = False) -> list[tuple[int, tuple[int, int]]]:
        """The page at this place of every run goes away, or back."""
        return [(page, self.home(page) if back else self.away[page]) for page in range(place, PAGES, RUN)]

    def written(self) -> dict[tuple[int, int], tuple[int, list[tuple[int, int]]]]:
        """chunk -> (the page whose marks it must have, [(first word, word after the last)])."""
        out = {}
        for page in range(PAGES):
            if page in self.away:
                out[self.home(page)] = page, [(0, SLICE), (BACK * SLICE, TOTAL)]
                out[self.away[page]] = page, [(AWAY * SLICE, (AWAY + 1) * SLICE)]
            else:
                out[self.home(page)] = page, [(0, TOTAL)]
        return out

    def faults(self, words) -> list[str]:
        """words(memory, chunk): the TOTAL words of a chunk that a round uses, in the order of the writes. Marks of earlier rounds are smaller than every mark of this one."""
        out, written, start = [], self.written(), mark(0, self.serial)
        for m in (0, 1):
            for c in range(PAGES):
                have = words(m, c)
                page, spans = written.get((m, c), (0, []))
                done = 0
                for a, b in [*spans, (TOTAL, TOTAL)]:
                    if done < a and max(have[done:a]) >= start:
                        n, value = next((n, v) for n, v in enumerate(have[done:a], done) if v >= start)
                        out.append(f"round {self.number}: memory {m} chunk {c} got {whose(value)} in word {n}, written by submission {n // SLICE}, when it did not belong to that page")
                    want = array.array("I", range(mark(page, self.serial + a), mark(page, self.serial + b), PAGES))
                    if have[a:b] != want:
                        lost = [n for n in range(a, b) if have[n] != want[n - a]]
                        n = lost[0]
                        out.append(f"round {self.number}: page {page} ({'moved' if page in self.away else 'never moved'}) lacks {len(lost)} of its writes in memory {m} chunk {c}, the "
                                   f"first by submission {n // SLICE}: word {n} is {have[n]:#x} ({whose(have[n])}), not {want[n - a]:#x}")
                    done = b
        return out

    def misread(self, what: str, mask: int, results) -> list[str]:
        """What the card counted when it read marks through the sparse buffer: results[page * 4 ...] = wrong ones, the first wrong word, what it read there."""
        return [f"round {self.number}: {what}: page {page} ({'moved' if page in self.away else 'never moved'}) read {results[page * 4]} wrong words through the buffer, the first "
                f"is word {results[page * 4 + 1]}: {results[page * 4 + 2]:#x} ({whose(results[page * 4 + 2])}), not {mark(page, self.serial + results[page * 4 + 1]):#x}"
                for page in range(PAGES) if mask >> page % RUN & 1 and results[page * 4]]


def engine_ns(proc: Path = Path("/proc/self/fdinfo")) -> int | None:
    """Nanoseconds that the card worked for this program, as the kernel counts them for each of its DRM clients. None where the driver does not say."""
    seen, total, found = set(), 0, False
    try:
        names = sorted(proc.iterdir())
    except OSError:
        return None
    for f in names:
        try:
            lines = dict(line.split(":", 1) for line in f.read_text().splitlines() if ":" in line)
        except OSError:
            continue
        client = lines.get("drm-pdev", "").strip(), lines.get("drm-client-id", "").strip()
        if not client[1] or client in seen:
            continue
        seen.add(client)
        for key, value in lines.items():
            if key.startswith("drm-engine-") and not key.startswith("drm-engine-capacity") and value.split()[-1:] == ["ns"]:
                total += int(value.split()[0])
                found = True
    return total if found else None


def game_running(proc: Path = Path("/proc"), cgroup: Path = Path("/sys/fs/cgroup")) -> bool:
    """The rule of tools/pc-use.sh: Steam gives every game a control group of its own, and Wine's or Proton's server or loader runs for the games of other launchers."""
    if any(name.startswith("app-steam-app") and name.endswith(".scope") for _, folders, _ in os.walk(cgroup / "user.slice") for name in folders):
        return True
    for comm in proc.glob("[0-9]*/comm"):
        try:
            if comm.read_text().strip() in WINE:
                return True
        except OSError:
            pass
    return False


def spread(values: list[float], share: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(len(s) * share))] if s else 0.0


def calibrate(frame_ms: float, work, clock=time.perf_counter) -> tuple[int, float]:
    """How often the shader has to loop so that work(loops) keeps the card busy for about frame_ms, and what it took with that number.
    The first try is a small fixed amount of work. A later one of more than one loop that takes more than 4 times what was asked ends the test: the kernel resets a card whose work takes too long."""
    loops = 64
    for attempt in range(5):
        times = []
        for _ in range(3):
            t = clock()
            work(loops)
            times.append((clock() - t) * 1000)
        took = sorted(times)[1]
        if attempt and loops > 1 and took > 4 * frame_ms:                              # with one loop the work cannot get shorter, and work that short endangers no card
            raise VkError(f"the card took {took:.1f} ms for work that was to take {frame_ms:g} ms (--frame-ms): too far off to go on")
        better = max(1, min(1 << 22, int(loops * frame_ms / max(took, 0.01))))
        if attempt == 4 or abs(took - frame_ms) < frame_ms * 0.1 or better == loops:
            break
        loops = better
    return loops, took


class Sparse:
    def __init__(self, software: bool = False, queue: str = "auto", ahead: int = 2):
        self.vk = vk = C.CDLL(ctypes.util.find_library("vulkan") or "libvulkan.so.1")
        self.ahead = ahead
        self.begin()
        app = AppInfo(0, None, b"tgos-vksparse", 1, None, 0, 1 << 22 | 1 << 12)
        self.inst = P()
        self.call("vkCreateInstance", C.byref(InstanceInfo(1, None, 0, C.cast(C.pointer(app), P))), None, C.byref(self.inst))
        n = u32()
        self.call("vkEnumeratePhysicalDevices", self.inst, C.byref(n), None)
        cards = (P * n.value)()
        self.call("vkEnumeratePhysicalDevices", self.inst, C.byref(n), cards)
        found = []
        for c in cards:
            raw = (C.c_uint8 * 2048)()
            vk.vkGetPhysicalDeviceProperties(P(c), raw)
            found.append((KINDS.get(u32.from_buffer(raw, 16).value, "other"), bytes(raw[20:276]).split(b"\0")[0].decode(), P(c)))
        self.kind, self.name, self.phys = choose(found, "software" if software else "discrete")
        raw = (C.c_uint8 * 2048)()
        vk.vkGetPhysicalDeviceProperties(self.phys, raw)
        self.driver_version = u32.from_buffer(raw, 4).value
        self.strict = bool(u32.from_buffer(raw, STRICT_AT).value)
        has = (u32 * FEATURES)()
        vk.vkGetPhysicalDeviceFeatures(self.phys, has)
        if not (has[F_SPARSE_BINDING] and has[F_SPARSE_RESIDENCY_BUFFER]):
            raise VkError(f"{self.name} has no sparse buffers of which only a part has memory")
        n = u32()
        vk.vkGetPhysicalDeviceQueueFamilyProperties(self.phys, C.byref(n), None)
        fam = (QueueProps * n.value)()
        vk.vkGetPhysicalDeviceQueueFamilyProperties(self.phys, C.byref(n), fam)
        self.families = [(f.flags, f.count) for f in fam]
        self.work_family, self.bind_family = families(self.families, queue)
        prio = C.c_float(0.5)
        infos = (QueueInfo * 2)(QueueInfo(2, None, 0, self.work_family, 1, C.cast(C.pointer(prio), P)),
                                QueueInfo(2, None, 0, self.bind_family, 1, C.cast(C.pointer(prio), P)))
        want = (u32 * FEATURES)()
        want[F_SPARSE_BINDING] = want[F_SPARSE_RESIDENCY_BUFFER] = 1
        self.dev = P()
        self.call("vkCreateDevice", self.phys, C.byref(DeviceInfo(3, None, 0, 1 if self.work_family == self.bind_family else 2, C.cast(infos, P), 0, None, 0, None,
                                                               C.cast(want, P))), None, C.byref(self.dev))
        self.queue, self.bind_queue = P(), P()
        vk.vkGetDeviceQueue(self.dev, self.work_family, 0, C.byref(self.queue))
        vk.vkGetDeviceQueue(self.dev, self.bind_family, 0, C.byref(self.bind_queue))
        mem = MemProps()
        vk.vkGetPhysicalDeviceMemoryProperties(self.phys, C.byref(mem))
        types = [(mem.types[i].flags, mem.types[i].heap) for i in range(mem.nt)]

        self.work, self.sparse = u64(), u64()
        self.call("vkCreateBuffer", self.dev, C.byref(BufferInfo(12, None, 0, WORDS * 4, STORAGE)), None, C.byref(self.work))
        self.call("vkCreateBuffer", self.dev, C.byref(BufferInfo(12, None, SPARSE_BINDING | SPARSE_RESIDENCY, PAGES * PAGE, STORAGE)), None, C.byref(self.sparse))
        need, need_sparse = Requirements(), Requirements()
        vk.vkGetBufferMemoryRequirements(self.dev, self.work, C.byref(need))
        vk.vkGetBufferMemoryRequirements(self.dev, self.sparse, C.byref(need_sparse))
        if PAGE % need_sparse.align:
            raise VkError(f"sparse memory of {self.name} comes in pieces of {need_sparse.align} bytes, which does not divide {PAGE}")
        self.type = visible(types, need.bits & need_sparse.bits)
        self.work_mem = self.memory(max(need.size, WORDS * 4))
        self.call("vkBindBufferMemory", self.dev, self.work, self.work_mem, u64(0))
        self.mems = [self.memory(PAGES * PAGE), self.memory(PAGES * PAGE)]
        self.work_at = self.map(self.work_mem, WORDS * 4)
        self.mems_at: list[int] | None = None

        module, self.layout, set_layout, pool = u64(), u64(), u64(), u64()
        code = (C.c_uint8 * len(SPIRV)).from_buffer_copy(SPIRV)
        self.call("vkCreateShaderModule", self.dev, C.byref(ShaderInfo(16, None, 0, len(SPIRV), C.cast(code, P))), None, C.byref(module))
        bindings = (LayoutBinding * 2)(LayoutBinding(0, STORAGE_BUFFER, 1, COMPUTE_STAGE, None), LayoutBinding(1, STORAGE_BUFFER, 1, COMPUTE_STAGE, None))
        self.call("vkCreateDescriptorSetLayout", self.dev, C.byref(SetLayoutInfo(32, None, 0, 2, C.cast(bindings, P))), None, C.byref(set_layout))
        push = PushRange(COMPUTE_STAGE, 0, C.sizeof(Push))
        self.call("vkCreatePipelineLayout", self.dev, C.byref(PipeLayoutInfo(30, None, 0, 1, C.cast(C.pointer(set_layout), P), 1, C.cast(C.pointer(push), P))), None,
                  C.byref(self.layout))
        self.pipeline = u64()
        info = ComputeInfo(29, None, 0, StageInfo(18, None, 0, COMPUTE_STAGE, module, b"main", None), self.layout, 0, -1)
        self.call("vkCreateComputePipelines", self.dev, u64(0), 1, C.byref(info), None, C.byref(self.pipeline))
        size = PoolSize(STORAGE_BUFFER, 4)
        self.call("vkCreateDescriptorPool", self.dev, C.byref(DescPoolInfo(33, None, 0, 2, 1, C.cast(C.pointer(size), P))), None, C.byref(pool))
        layouts, sets = (u64 * 2)(set_layout, set_layout), (u64 * 2)()
        self.call("vkAllocateDescriptorSets", self.dev, C.byref(DescAllocInfo(34, None, pool, 2, C.cast(layouts, P))), sets)
        self.plain_set, self.probe_set = u64(sets[0]), u64(sets[1])      # the work alone, and the work with the sparse buffer
        whole = u64(0xffffffffffffffff)
        buffers = (DescBuffer * 4)(DescBuffer(self.work, 0, whole), DescBuffer(self.work, 0, whole), DescBuffer(self.work, 0, whole), DescBuffer(self.sparse, 0, whole))
        writes = (WriteSet * 4)(*(WriteSet(35, None, sets[i // 2], i % 2, 0, 1, STORAGE_BUFFER, None, C.cast(C.byref(buffers, i * C.sizeof(DescBuffer)), P), None)
                                  for i in range(4)))
        vk.vkUpdateDescriptorSets(self.dev, 4, writes, 0, None)

        cmd_pool = u64()
        self.call("vkCreateCommandPool", self.dev, C.byref(PoolInfo(39, None, 2, self.work_family)), None, C.byref(cmd_pool))
        self.cmds = (P * (ahead + 2))()
        self.call("vkAllocateCommandBuffers", self.dev, C.byref(CmdInfo(40, None, cmd_pool, 0, ahead + 2)), self.cmds)
        self.fences = []
        for _ in range(ahead + 3 + 2 * LOOSE):                           # one for each frame ahead, two for `verify`, then those of the binds
            f = u64()
            self.call("vkCreateFence", self.dev, C.byref(FenceInfo(8, None, 1)), None, C.byref(f))
            self.fences.append(f)
        self.for_binds = ahead + 2                                       # the first fence of the binds
        self.chain, self.linked = [], 0                                  # `stall`: each bind waits for the one before it
        for _ in range(2):
            semaphore = u64()
            self.call("vkCreateSemaphore", self.dev, C.byref(FenceInfo(9, None, 0)), None, C.byref(semaphore))      # the same three fields
            self.chain.append(semaphore)
        self.iters = 64

    def call(self, name: str, *args) -> None:
        r = getattr(self.vk, name)(*args)
        if r:
            if r == TIMEOUT and name == "vkWaitForFences":
                raise Late(f"{name}: the card did not finish within {WAIT.value // 10 ** 9} seconds ({r})")
            raise Lost(f"{name}: the card was lost ({r})") if r == LOST else VkError(f"{name}: {r}")

    def begin(self, **progress) -> None:
        """What `verify` has found so far lies in the object, so that an error or Ctrl+C in the middle loses none of it."""
        self.faults: list[str] = []
        self.progress = {"rounds": 0, **progress}

    def report(self) -> dict:
        return {**self.progress, "faults": len(self.faults), "first_faults": self.faults[:20]}

    def memory(self, size: int) -> u64:
        mem = u64()
        self.call("vkAllocateMemory", self.dev, C.byref(AllocInfo(5, None, size, self.type)), None, C.byref(mem))
        return mem

    def map(self, mem: u64, size: int) -> int:
        at = P()
        self.call("vkMapMemory", self.dev, mem, u64(0), u64(size), 0, C.byref(at))
        return at.value

    def wait(self, *fences: int) -> None:
        for f in fences:
            self.call("vkWaitForFences", self.dev, 1, C.byref(self.fences[f]), 1, WAIT)

    def finished(self, fence: int) -> bool:
        r = self.vk.vkGetFenceStatus(self.dev, self.fences[fence])
        if r < 0:
            raise Lost(f"vkGetFenceStatus: the card was lost ({r})") if r == LOST else VkError(f"vkGetFenceStatus: {r}")
        return r == 0

    def submit(self, slot: int, which: u64, push: Push, groups: int, wait: bool = False) -> None:
        """Record one dispatch into command buffer `slot` and give it to the card with fence `slot`. It starts after the submissions before it have finished and sees what they
        wrote; what it wrote can be read by the CPU once the fence is signaled. The fence alone does not give that, nor does the order of the submissions."""
        vk, cmd, fence = self.vk, P(self.cmds[slot]), C.byref(self.fences[slot])
        self.wait(slot)
        self.call("vkResetFences", self.dev, 1, fence)
        self.call("vkBeginCommandBuffer", cmd, C.byref(BeginInfo(42, None, 1)))
        before = MemoryBarrier(46, None, SHADER_WRITE, SHADER_READ | SHADER_WRITE)
        vk.vkCmdPipelineBarrier(cmd, AT_COMPUTE, AT_COMPUTE, 0, 1, C.byref(before), 0, None, 0, None)
        vk.vkCmdBindPipeline(cmd, COMPUTE_POINT, self.pipeline)
        vk.vkCmdBindDescriptorSets(cmd, COMPUTE_POINT, self.layout, 0, 1, C.byref(which), 0, None)
        vk.vkCmdPushConstants(cmd, self.layout, COMPUTE_STAGE, 0, C.sizeof(Push), C.byref(push))
        vk.vkCmdDispatch(cmd, groups, 1, 1)
        after = MemoryBarrier(46, None, SHADER_WRITE, HOST_READ)
        vk.vkCmdPipelineBarrier(cmd, AT_COMPUTE, AT_HOST, 0, 1, C.byref(after), 0, None, 0, None)
        self.call("vkEndCommandBuffer", cmd)
        one = P(cmd.value)
        self.call("vkQueueSubmit", self.queue, 1, C.byref(SubmitInfo(4, None, 0, None, None, 1, C.cast(C.pointer(one), P))), self.fences[slot])
        if wait:
            self.wait(slot)

    def busy_frame(self, slot: int, loops: int, wait: bool = False) -> None:
        self.submit(slot, self.plain_set, Push(loops, 0), WORDS // GROUP, wait)

    def pages(self, slot: int, mode: int, serial: int, first: int, count: int, to: int, mask: int = EVERY, loops: int = 0, known: int = 0, wait: bool = False) -> None:
        """The shader's modes 1 (write marks), 2 (read words back) and 3 (compare marks) for the pages of the mask."""
        self.submit(slot, self.probe_set, Push(loops, mode, serial, PAGE // 4, PAGES, mask, first, count, known, to), -(-PAGES // GROUP), wait)

    def bind(self, moves: list[tuple[int, tuple[int, int] | None]], length: int = 1, fence: int | None = None, link: bool = False) -> None:
        """One vkQueueBindSparse: `length` pages from each page named get the memory from the chunk named, or lose theirs. The caller sees to it that a page is not bound
        again before its last bind has finished: with `fence` (the place in self.fences) and wait(), or with `link`, which makes this bind wait for the last linked one."""
        if not moves:
            return
        binds = (SparseBind * len(moves))()
        for b, (page, at) in zip(binds, moves):
            b.offset, b.size = page * PAGE, length * PAGE
            if at is not None:
                b.memory, b.mem_offset = self.mems[at[0]].value, at[1] * PAGE
        per_buffer = SparseBufferBinds(self.sparse, len(moves), C.cast(binds, P))
        info = BindSparseInfo(7, None, 0, None, 1, C.cast(C.pointer(per_buffer), P))
        if link:
            if self.linked:
                info.nw, info.wait = 1, C.cast(C.pointer(self.chain[(self.linked - 1) % 2]), P)
            info.ns, info.signal = 1, C.cast(C.pointer(self.chain[self.linked % 2]), P)
            self.linked += 1
        if fence is not None:
            self.call("vkResetFences", self.dev, 1, C.byref(self.fences[fence]))
        self.call("vkQueueBindSparse", self.bind_queue, 1, C.byref(info), u64(0) if fence is None else self.fences[fence])

    def bind_now(self, moves: list[tuple[int, tuple[int, int] | None]], length: int = 1) -> None:
        if moves:
            self.bind(moves, length, self.for_binds)
            self.wait(self.for_binds)

    def idle(self) -> None:
        self.call("vkDeviceWaitIdle", self.dev)

    def open(self) -> None:
        """Let the CPU see both memories, and clear the words that the checks use: new memory may hold anything, also the marks of an earlier run of this program."""
        if self.mems_at is None:
            self.mems_at = [self.map(m, PAGES * PAGE) for m in self.mems]
        for at in self.mems_at:
            for chunk in range(PAGES):
                C.memset(at + chunk * PAGE, 0, TOTAL * 2)
                C.memset(at + (chunk + 1) * PAGE - TOTAL * 2, 0, TOTAL * 2)

    def words(self, memory: int, chunk: int) -> array.array:
        """The words of a chunk that a round of `verify --neighbors` uses, in the order in which the shader's place() counts them."""
        at = self.mems_at[memory] + chunk * PAGE
        out = array.array("I", bytes(TOTAL * 4))
        out[0::2] = array.array("I", C.string_at(at, TOTAL * 2))
        out[1::2] = array.array("I", C.string_at(at + PAGE - TOTAL * 2, TOTAL * 2))[::-1]
        return out

    def results(self, to: int) -> array.array:
        return array.array("I", C.string_at(self.work_at + to * 4, PAGES * 16))

    def stall(self, binds: int, seconds: float, loops: int) -> dict:
        """Frames of compute work, self.ahead of them in front of the card, with `binds` moved pages before each."""
        side, cursor, n, held, done = [0] * PAGES, 0, 0, [], []
        self.bind_now([(p, (0, p * SPREAD % PAGES)) for p in range(PAGES)])          # every page has memory before the clock starts
        self.idle()
        alone: list[tuple[float, float]] = []                                        # the same bind with nothing on the card: until the call is back, and until it is done
        for _ in range(5 if binds else 0):
            moves = stall_moves(cursor, binds, side)
            cursor = (cursor + binds) % PAGES
            t = time.perf_counter()
            self.bind([(page, (memory, chunk)) for page, memory, chunk in moves], fence=self.for_binds)
            back = time.perf_counter()
            self.wait(self.for_binds)
            alone.append(((back - t) * 1000, (time.perf_counter() - t) * 1000))
        self.idle()
        busy0, start = engine_ns(), time.monotonic()
        while time.monotonic() - start < seconds:
            if binds:
                moves = stall_moves(cursor, binds, side)
                cursor = (cursor + binds) % PAGES
                t = time.perf_counter()
                self.bind([(page, (memory, chunk)) for page, memory, chunk in moves], link=True)
                held.append((time.perf_counter() - t) * 1000)
            self.busy_frame(n % self.ahead, loops)                                      # waits for the frame that used this place, `ahead` frames back
            done.append(time.monotonic())
            n += 1
        self.idle()
        took = time.monotonic() - start
        busy1 = engine_ns()
        gaps = [(b - a) * 1000 for a, b in zip(done, done[1:])]
        return {"binds_per_frame": binds, "frames": n, "seconds": round(took, 3), "frames_per_second": round(n / took, 2),
                "frame_ms_middle": round(spread(gaps, 0.5), 3), "frame_ms_99": round(spread(gaps, 0.99), 3),
                "bind_call_ms_middle": round(spread(held, 0.5), 3), "bind_call_ms_99": round(spread(held, 0.99), 3),
                "bind_alone_call_ms": round(spread([call for call, _ in alone], 0.5), 3), "bind_alone_done_ms": round(spread([done for _, done in alone], 0.5), 3),
                "card_busy_share": None if busy0 is None or busy1 is None else round((busy1 - busy0) / (took * 1e9), 3)}

    def verify(self, rounds: int, binds: int, seed: int, frame_ms: float) -> dict:
        self.begin(binds_per_round=binds, seed=seed)
        self.open()
        book, a, b = Book(seed), self.ahead, self.ahead + 1
        loops, took = calibrate(frame_ms, lambda n: self.busy_frame(0, n, wait=True))
        self.progress["one_frame_ms"] = round(took, 3)
        for epoch in range(1, rounds + 1):
            self.progress["rounds"] = epoch
            self.busy_frame(epoch % self.ahead, loops)                           # other work is on the card while the pages move
            self.bind_now(book.round(binds))
            self.pages(a, 1, epoch * 2, 0, 2, to=PAGES * 2)
            self.pages(b, 2, epoch * 2, 0, 2, to=0, wait=True)
            self.faults += book.faults(epoch, lambda page, end: u32.from_address(self.work_at + (page * 2 + end) * 4).value,
                                       lambda m, c, end: u32.from_address(self.mems_at[m] + c * PAGE + end * (PAGE - 4)).value, self.strict)
            if len(self.faults) > 200:
                break
        self.idle()
        self.progress |= {"pages_with_memory_at_the_end": len(book.where), "pages_without_memory_read_zero": self.strict}
        return self.report()

    def neighbors(self, rounds: int, seed: int, frame_ms: float) -> dict:
        """See the top of this file. Slice k of a round is the k-th submission that writes: words k * SLICE to (k + 1) * SLICE of each page of its mask."""
        self.begin(seed=seed, one_submission_ms=None, pages_in_a_run=RUN, pages_moved_in_a_round=LOOSE * PAGES // RUN, bind_calls=0, bind_calls_returned_while_the_card_wrote=0,
                   binds_done_while_the_card_wrote_at_least=0)
        self.open()
        rng, check, counts = random.Random(seed), self.ahead, self.progress
        plan = Runs(0, rng)                                                      # round 0 only measures the time
        self.bind_now(plan.whole(), RUN)
        loops, took = calibrate(frame_ms, lambda n: self.pages(0, 1, plan.serial, 0, SLICE, 0, loops=n, wait=True))
        counts["one_submission_ms"] = round(took, 3)
        for number in range(1, rounds + 1):
            counts["rounds"] = number
            plan = Runs(number, rng)
            self.bind_now(plan.whole(), RUN)                                     # nothing is on the card here
            self.pages(0, 1, plan.serial, 0, SLICE, 0, wait=True)                # slice 0: what the later ones read
            for back, first, last in ((False, 1, AWAY), (True, AWAY + 1, BACK)):
                early = set()                                                    # the binds that were done while the write before them still ran
                for k in range(first, last):
                    slot = k % self.ahead
                    self.pages(slot, 1, plan.serial, k * SLICE, SLICE, k * PAGES * 4, plan.staying, loops, SLICE)
                    if k - first < LOOSE:                                        # the pages that move are in no submission since the last wait
                        self.bind(plan.moves(plan.loose[k - first], back), fence=self.for_binds + k - first)
                        done, running = self.finished(self.for_binds + k - first), not self.finished(slot)              # in this order: a write that runs now ran when the bind was done
                        counts["bind_calls"] += 1
                        counts["bind_calls_returned_while_the_card_wrote"] += running
                        if done and running:
                            early.add(k)
                for k in range(max(first, last - self.ahead), min(last, first + LOOSE)):                # once more, for the binds whose write still has its fence
                    if k not in early and self.finished(self.for_binds + k - first) and not self.finished(k % self.ahead):
                        early.add(k)
                counts["binds_done_while_the_card_wrote_at_least"] += len(early)
                self.wait(*range(self.for_binds, self.for_binds + LOOSE), *range(self.ahead))
                self.pages(0, 1, plan.serial, last * SLICE, SLICE, last * PAGES * 4)            # all pages, through the binds as they are now
                looks = [(EVERY, last * SLICE, SLICE)] + ([(plan.staying, 0, TOTAL), (plan.moving, 0, SLICE)] if back else [])
                for mask, word, count in looks:
                    self.pages(check, 3, plan.serial, word, count, SLICES * PAGES * 4, mask, wait=True)
                    self.faults += plan.misread(f"after the pages went {'back' if back else 'away'}", mask, self.results(SLICES * PAGES * 4))
                for k in range(first, last):
                    self.faults += plan.misread(f"submission {k}, while pages moved", plan.staying, self.results(k * PAGES * 4))
            self.faults += plan.faults(self.words)
            if len(self.faults) > 200:
                break
        self.idle()
        return self.report()


def setup(card: Sparse) -> dict:
    """What the result depends on. No name of the PC or of an account."""
    v = card.driver_version
    out = {"card": card.name, "kind": card.kind, "driver_version": f"{v >> 22}.{v >> 12 & 0x3ff}.{v & 0xfff}", "kernel": platform.release(),
           "queue_families": card.families, "work_family": card.work_family, "bind_family": card.bind_family, "page_bytes": PAGE, "pages": PAGES}
    for name in ("vm_update_mode", "sched_hw_submission", "sched_jobs"):
        try:
            out[f"amdgpu_{name}"] = Path(f"/sys/module/amdgpu/parameters/{name}").read_text().strip()
        except OSError:
            pass
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="vksparse", description="Move pages of sparse memory while the card is busy, as a game that streams its textures does.")
    ap.add_argument("what", choices=("check", "stall", "verify"))
    ap.add_argument("--neighbors", action="store_true", help="verify: check that pages which nobody moves stay reachable while pages next to them move")
    ap.add_argument("--binds", default=None, help="stall: pages moved before each frame, a list (default 0,64,512,2048,0). verify: pages changed in a round (default 256)")
    ap.add_argument("--seconds", type=float, default=6, help="stall: for each entry of --binds")
    ap.add_argument("--frame-ms", type=float, default=8, help="how long the card works on one frame (verify --neighbors: on one submission)")
    ap.add_argument("--ahead", type=int, default=None, help="frames given to the card before the oldest is finished (default 2; verify --neighbors: 4)")
    ap.add_argument("--rounds", type=int, default=None, help="verify (default 300; with --neighbors 100)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--queue", choices=("auto", "same"), default="auto", help="bind on the driver's own queue for binds where it has one (auto), or on the work's queue")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--software", action="store_true", help="use a software Vulkan driver (to try this program, not to measure)")
    a = ap.parse_args(argv)
    if a.neighbors and (a.what != "verify" or a.binds is not None):
        ap.error("--neighbors belongs to verify, and has its own number of binds")
    ahead = a.ahead if a.ahead is not None else 4 if a.neighbors else 2
    rounds = a.rounds if a.rounds is not None else 100 if a.neighbors else 300
    most = (1 << 32) // (TOTAL * PAGES) - 1 if a.neighbors else (1 << 31) // PAGES - 1             # a mark has 32 bits
    if not 1 <= ahead <= 16:
        ap.error("--ahead is between 1 and 16")
    if not 1 <= rounds <= most:
        ap.error(f"--rounds is between 1 and {most}")
    if not 0 < a.seconds <= 3600 or not 0 < a.frame_ms <= 100:
        ap.error("--seconds is above 0 and at most 3600, --frame-ms above 0 and at most 100")
    try:
        counts = [int(x) for x in (a.binds or ("256" if a.what == "verify" else "0,64,512,2048,0")).split(",")]
    except ValueError:
        ap.error("--binds is a number, or a list such as 0,64,512")
    if any(c < 0 or c > PAGES for c in counts):
        ap.error(f"--binds is between 0 and {PAGES}")
    if a.what == "verify" and (len(counts) > 1 or not counts[0]):
        ap.error("verify takes one number above 0 for --binds")
    if game_running():
        print("vksparse: a game, or something in Wine or Proton, is running. This program would slow it, so it does not start.", file=sys.stderr)
        return 3
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    each = SLICES if a.neighbors else 1
    signal.alarm(int(a.seconds * len(counts) if a.what == "stall" else rounds * (each * a.frame_ms * 3 / 1000 + 3)) + 120)          # the end of this program, whatever hangs
    result: dict = {"test": a.what + " --neighbors" * a.neighbors}
    card, code = None, 0
    try:
        card = Sparse(a.software, a.queue, ahead)
        result["setup"] = setup(card)
        if a.what == "stall":
            loops, took = calibrate(a.frame_ms, lambda n: card.busy_frame(0, n, wait=True))
            result |= {"one_frame_ms": round(took, 3), "loops_per_invocation": loops, "runs": []}
            for c in counts:
                result["runs"].append(card.stall(c, a.seconds, loops))
        elif a.neighbors:
            result |= card.neighbors(rounds, a.seed, a.frame_ms)
        elif a.what == "verify":
            result |= card.verify(rounds, counts[0], a.seed, a.frame_ms)
    except KeyboardInterrupt:
        if card and a.what == "verify":
            result |= card.report()
        result["interrupted"], code = True, 130
    except (VkError, OSError) as e:
        print(f"vksparse: {e}", file=sys.stderr)
        if a.what != "verify" or not (isinstance(e, (Lost, Late)) or card and card.progress["rounds"]):
            return 2                                                        # it never came to the check, or there is none
        if card:
            card.faults.append(str(e))
        result |= (card.report() if card else {"faults": 1, "first_faults": [str(e)]}) | {"ended_by": str(e)}
    text = json.dumps(result, indent=1)
    print(text, flush=True)
    if a.out:
        try:
            a.out.write_text(text + "\n")
        except OSError as e:
            print(f"vksparse: --out was not written: {e}", file=sys.stderr)
            code = 2
    return 1 if result.get("faults") else code


if __name__ == "__main__":
    sys.exit(main())
