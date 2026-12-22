"""Fill the graphics card's memory and keep it in use, as a large game does. Plain Python over libvulkan; nothing to install.

It takes video memory in blocks of 64 MB up to the size it is told, and then submits "frames": each one writes to a part of its blocks, up to three frames ahead of the
card, in 16 submissions. All of a game's own memory shares one lock with RADV, and the kernel holds that lock while it takes a submission in. amdgpu then also waits for the
submission 32 places back, with the lock held, so a program that is 48 submissions ahead of the card should hold it most of the time (KI-82, E-441). Whether a given game
is that far ahead is not known. It ends by itself after --seconds, also when the program that started it is gone, and gives everything back.

    python3 -m tgosbench.vkload --mib 16800 --seconds 45 --log OUT.csv
"""
from __future__ import annotations

import argparse
import ctypes as C
import ctypes.util
import signal
import sys
import time
from pathlib import Path

BLOCK = 64 << 20
AHEAD = 3                               # frames
SUBMITS = 16                            # submissions per frame; AHEAD * SUBMITS has to be more than the 32 of amdgpu_sched_jobs
u32, u64, P = C.c_uint32, C.c_uint64, C.c_void_p


def struct_(name: str, *fields):
    return type(name, (C.Structure,), {"_fields_": [(n, t) for n, t in fields]})


Head = [("sType", u32), ("pNext", P)]
AppInfo = struct_("AppInfo", *Head, ("name", C.c_char_p), ("v", u32), ("engine", C.c_char_p), ("ev", u32), ("api", u32))
InstanceInfo = struct_("InstanceInfo", *Head, ("flags", u32), ("app", P), ("nl", u32), ("layers", P), ("ne", u32), ("ext", P))
QueueInfo = struct_("QueueInfo", *Head, ("flags", u32), ("family", u32), ("count", u32), ("prio", P))
DeviceInfo = struct_("DeviceInfo", *Head, ("flags", u32), ("nq", u32), ("queues", P), ("nl", u32), ("layers", P), ("ne", u32), ("ext", P), ("features", P))
BufferInfo = struct_("BufferInfo", *Head, ("flags", u32), ("size", u64), ("usage", u32), ("sharing", u32), ("nf", u32), ("families", P))
AllocInfo = struct_("AllocInfo", *Head, ("size", u64), ("type", u32))
PoolInfo = struct_("PoolInfo", *Head, ("flags", u32), ("family", u32))
CmdInfo = struct_("CmdInfo", *Head, ("pool", u64), ("level", u32), ("count", u32))
BeginInfo = struct_("BeginInfo", *Head, ("flags", u32), ("inherit", P))
FenceInfo = struct_("FenceInfo", *Head, ("flags", u32))
SubmitInfo = struct_("SubmitInfo", *Head, ("nw", u32), ("wait", P), ("stages", P), ("nc", u32), ("cmds", P), ("ns", u32), ("signal", P))
Requirements = struct_("Requirements", ("size", u64), ("align", u64), ("bits", u32))
MemType = struct_("MemType", ("flags", u32), ("heap", u32))
MemHeap = struct_("MemHeap", ("size", u64), ("flags", u32))
MemProps = struct_("MemProps", ("nt", u32), ("types", MemType * 32), ("nh", u32), ("heaps", MemHeap * 16))
QueueProps = struct_("QueueProps", ("flags", u32), ("count", u32), ("ts", u32), ("gx", u32), ("gy", u32), ("gz", u32))
KINDS = {1: "integrated", 2: "discrete", 3: "virtual", 4: "software"}


class VkError(RuntimeError):
    pass


def device_local(p: MemProps) -> int:
    """The memory type a game's textures use: on the card, and not readable by the CPU where there is a choice."""
    good = [i for i in range(p.nt) if p.types[i].flags & 1]
    if not good:
        raise VkError("no memory type on the card")
    return min(good, key=lambda i: (bool(p.types[i].flags & 2), i))


def choose(found: list[tuple], want: str) -> tuple:
    """The first card of the wanted kind. Never another one: a test on the wrong card says nothing."""
    card = next((f for f in found if f[0] == want), None)
    if card is None:
        raise VkError(f"no {want} card among {[(kind, name) for kind, name, _ in found]}")
    return card


class Card:
    def __init__(self, software: bool = False):
        self.vk = C.CDLL(ctypes.util.find_library("vulkan") or "libvulkan.so.1")
        app = AppInfo(0, None, b"tgos-vkload", 1, None, 0, 1 << 22 | 1 << 12)
        self.inst = P()
        self.call("vkCreateInstance", C.byref(InstanceInfo(1, None, 0, C.cast(C.pointer(app), P))), None, C.byref(self.inst))
        n = u32()
        self.call("vkEnumeratePhysicalDevices", self.inst, C.byref(n), None)
        cards = (P * n.value)()
        self.call("vkEnumeratePhysicalDevices", self.inst, C.byref(n), cards)
        found = []
        for c in cards:
            raw = (C.c_uint8 * 2048)()                       # VkPhysicalDeviceProperties: 5 numbers, then the name
            self.vk.vkGetPhysicalDeviceProperties(P(c), raw)
            kind = KINDS.get(u32.from_buffer(raw, 16).value, "other")
            found.append((kind, bytes(raw[20:276]).split(b"\0")[0].decode(), P(c)))
        self.kind, self.name, self.phys = choose(found, "software" if software else "discrete")
        self.mem = MemProps()
        self.vk.vkGetPhysicalDeviceMemoryProperties(self.phys, C.byref(self.mem))
        self.type = device_local(self.mem)
        n = u32()
        self.vk.vkGetPhysicalDeviceQueueFamilyProperties(self.phys, C.byref(n), None)
        fam = (QueueProps * n.value)()
        self.vk.vkGetPhysicalDeviceQueueFamilyProperties(self.phys, C.byref(n), fam)
        self.family = next(i for i in range(n.value) if fam[i].flags & 1)
        prio = C.c_float(0.5)
        q = QueueInfo(2, None, 0, self.family, 1, C.cast(C.pointer(prio), P))
        self.dev = P()
        self.call("vkCreateDevice", self.phys, C.byref(DeviceInfo(3, None, 0, 1, C.cast(C.pointer(q), P))), None, C.byref(self.dev))
        self.queue = P()
        self.vk.vkGetDeviceQueue(self.dev, self.family, 0, C.byref(self.queue))
        self.blocks: list[tuple[u64, u64]] = []
        pool = u64()
        self.call("vkCreateCommandPool", self.dev, C.byref(PoolInfo(39, None, 2, self.family)), None, C.byref(pool))
        self.cmds = (P * (AHEAD * SUBMITS))()
        self.call("vkAllocateCommandBuffers", self.dev, C.byref(CmdInfo(40, None, pool, 0, AHEAD * SUBMITS)), self.cmds)
        self.fences = []
        for _ in range(AHEAD):
            f = u64()
            self.call("vkCreateFence", self.dev, C.byref(FenceInfo(8, None, 1)), None, C.byref(f))
            self.fences.append(f)

    def call(self, name: str, *args) -> None:
        r = getattr(self.vk, name)(*args)
        if r:
            raise VkError(f"{name}: {r}")

    def take(self) -> bool:
        """One more block. False when the driver refuses."""
        buf, mem, need = u64(), u64(), Requirements()
        self.call("vkCreateBuffer", self.dev, C.byref(BufferInfo(12, None, 0, BLOCK, 2)), None, C.byref(buf))
        self.vk.vkGetBufferMemoryRequirements(self.dev, buf, C.byref(need))
        if self.vk.vkAllocateMemory(self.dev, C.byref(AllocInfo(5, None, need.size, self.type)), None, C.byref(mem)):
            self.vk.vkDestroyBuffer(self.dev, buf, None)
            return False
        self.call("vkBindBufferMemory", self.dev, buf, mem, u64(0))
        self.blocks.append((buf, mem))
        return True

    def give_back(self, index: int) -> None:
        buf, mem = self.blocks.pop(index)
        self.vk.vkDestroyBuffer(self.dev, buf, None)
        self.vk.vkFreeMemory(self.dev, mem, None)

    def frame(self, n: int, touch: int) -> None:
        """Wait for the frame AHEAD places back, then submit one that writes to `touch` blocks, in SUBMITS parts. The fence is on the last part."""
        i = n % AHEAD
        fence = C.byref(self.fences[i])
        self.call("vkWaitForFences", self.dev, 1, fence, 1, u64(30 * 10 ** 9))
        self.call("vkResetFences", self.dev, 1, fence)
        for part in range(SUBMITS):
            cmd = P(self.cmds[i * SUBMITS + part])
            self.call("vkBeginCommandBuffer", cmd, C.byref(BeginInfo(42, None, 1)))
            for k in range(part, min(touch, len(self.blocks)), SUBMITS):
                self.vk.vkCmdFillBuffer(cmd, self.blocks[(n * touch + k) % len(self.blocks)][0], u64(0), u64(BLOCK), u32(n))
            self.call("vkEndCommandBuffer", cmd)
            one = P(cmd.value)
            self.call("vkQueueSubmit", self.queue, 1, C.byref(SubmitInfo(4, None, 0, None, None, 1, C.cast(C.pointer(one), P))),
                      self.fences[i] if part == SUBMITS - 1 else u64(0))

    def idle(self) -> None:
        self.vk.vkDeviceWaitIdle(self.dev)


def run(card: Card, mib: int, seconds: float, touch: int, log: Path, churn: int = 0) -> dict:
    """Grow to `mib` in the first third, then hold it. `churn`: blocks per second given back and taken again, as a game that streams textures does."""
    start = time.monotonic()
    want, n, refused, churned = max(1, (mib << 20) // BLOCK), 0, 0, 0
    with open(log, "w", buffering=1) as f:                   # line by line: if the driver refuses a submission, what was seen until then is kept
        f.write(f"# card={card.name} kind={card.kind}\n")
        while (now := time.monotonic() - start) < seconds:
            target = min(want, 1 + int(want * now / (seconds / 3)))
            while len(card.blocks) < target:
                if not card.take():
                    refused += 1
                    want = len(card.blocks)
                    break
            if churn and len(card.blocks) >= want and churned < (now - seconds / 3) * churn:
                card.idle()
                card.give_back(0)
                card.take()
                churned += 1
            card.frame(n, touch)
            f.write(f"{time.monotonic():.6f},{len(card.blocks) * BLOCK >> 20}\n")
            n += 1
        card.idle()
        held = len(card.blocks) * BLOCK >> 20
        f.write(f"# mib={held} refused={refused} churned={churned}\n")
    while card.blocks:
        card.give_back(-1)
    return {"frames": n, "mib": held, "refused": refused, "churned": churned}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fill the graphics card's memory and keep it in use, as a large game does.")
    ap.add_argument("--mib", type=int, required=True)
    ap.add_argument("--seconds", type=float, default=45)
    ap.add_argument("--touch", type=int, default=40, help="blocks of 64 MB written per frame")
    ap.add_argument("--churn", type=int, default=4, help="blocks given back and taken again per second")
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--software", action="store_true", help="use a software Vulkan driver (to try this program, not to measure)")
    a = ap.parse_args(argv)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(int(a.seconds) + 40)                        # the end of this program, whatever hangs
    try:
        print(run(Card(a.software), a.mib, a.seconds, a.touch, a.log, a.churn))
    except (VkError, OSError) as e:
        print(f"vkload: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
