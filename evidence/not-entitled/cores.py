#!/usr/bin/env python3
"""Do the fast and the slow cores of a processor answer the same when a program asks what processor it is? (KI-752, E-1153)

Runs the CPUID instruction on every core and compares the answers. It reads only, changes nothing and prints no serial number. x86-64 Linux:
  python3 -I evidence/not-entitled/cores.py
"""
import ctypes
import mmap
import os

LEAVES = {0: 1, 1: 1, 2: 1, 4: 5, 5: 1, 7: 3, 0xa: 1, 0xd: 3, 0x14: 2, 0x15: 1, 0x16: 1, 0x18: 4, 0x1a: 1, 0x1c: 1, 0x80000000: 1, 0x80000001: 1,
          0x80000002: 1, 0x80000003: 1, 0x80000004: 1, 0x80000005: 1, 0x80000006: 1, 0x80000008: 1}         # leaf: how many of its parts
# Not asked, because they hold the number of the core itself: 6, 0xb, 0x1f. Leaf 3, the old serial number, is not asked either.
CODE = bytes.fromhex("53 89f8 89f1 4989d0 0fa2 418900 41895804 41894808 4189500c 5b c3")   # f(leaf, part, answer): cpuid, and store the four registers

page = mmap.mmap(-1, 4096, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)
page.write(CODE)
call = ctypes.CFUNCTYPE(None, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p)(ctypes.addressof(ctypes.c_char.from_buffer(page)))


def ask(leaf, part):
    answer = (ctypes.c_uint32 * 4)()
    call(leaf, part, ctypes.addressof(answer))
    if leaf == 1:
        answer[1] &= 0x00ffffff         # the top byte is the core's own number
    return tuple(answer)


allowed = os.sched_getaffinity(0)
answers = {}
for core in sorted(allowed):
    os.sched_setaffinity(0, {core})
    answers[core] = {(leaf, part): ask(leaf, part) for leaf, parts in LEAVES.items() for part in range(parts)}
os.sched_setaffinity(0, allowed)

groups = {}
for core, a in answers.items():
    groups.setdefault(tuple(a.values()), []).append(core)
for g in groups.values():
    print(f"the same answers: cores {g[0]} to {g[-1]} ({len(g)})")
for key in answers[min(answers)]:
    if len({a[key] for a in answers.values()}) > 1:
        print(f"leaf {key[0]:#x}/{key[1]}: " + "; ".join(f"cores {g[0]} to {g[-1]}: " + " ".join(f"{x:08x}" for x in answers[g[0]][key]) for g in groups.values()))
