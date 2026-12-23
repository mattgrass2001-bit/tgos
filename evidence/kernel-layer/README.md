# Can a layer under the kernel keep the kernel's code when the kernel itself is broken into? (E-570 to E-573, D-285)

2026-12-23. **VIRTUAL**, in throw-away VMs. Nothing of it is in the image, and nothing ran on a PC that somebody uses.

Windows has such a layer: a small hypervisor (VBS) with "memory integrity" (HVCI). TGOS has none, because Linux has none on a normal PC ([architecture.md §8.1](../../docs/architecture.md#81-the-structural-gap-no-hypervisor-enforced-kernel-integrity-on-bare-metal-linux)).
The question was whether a layer made of parts that exist would help, and what it would cost. The answer is in [D-285](../../docs/decisions.md#d-285): wait for upstream.

## What exists (E-570)

[survey.md](survey.md) has the list with sources: four readers, then a second reader for each part who opened the sources again. In short: nothing is ready for a gaming PC. The upstream work protects guests on somebody else's hypervisor, and it is not merged.

The nearest public code is Microsoft's "VBS/VSM on KVM" (August 2026, [github.com/safe-tee](https://github.com/safe-tee)). Its newest branch with a
part for Linux guests that seals code (`kvm-planes-v7.2-rc5`, commit `bf6ed39a4e`, July 2026) was read, and a second reader checked every point against the source and corrected three:

| Read in that code | Where |
|---|---|
| The guest's kernel asks the secure part to seal its code and constants, before drivers and programs start, and logs "kernel sealed successfully" | `security/vbs/core.c`, 170 to 205 |
| The secure part answers every request, this one too, with a no-op: "No handlers are plumbed in yet: acknowledge the call as a no-op". No other path in that tree seals. **So nothing is sealed.** | `drivers/virt/secure_monitor.c`, 187 to 195 |
| KVM has no-read, no-write and no-execute rights for each side. The secure part uses them only to hide its own memory. Whether they hold was not shown; the reader saw gaps, for example with large pages | `arch/x86/kvm/mmu/mmu.c`, 4712 to 4738; `secure_monitor.c`, 135 |
| The kernel's own changes of its code (static keys, ftrace) have no way through the secure part | no caller in `arch/x86/kernel` |
| A module that the secure part refuses is loaded all the same, and the secure part checks nothing; the kernel's ordinary signature check still runs | `kernel/module/main.c`, 3448 and 3493 |
| The normal kernel loads the secure kernel from its root file system, with no check of a signature | `init/vm_planes.c`, 397 to 545 |
| Nothing pins the processor's control registers from outside, and there is no list of pages that may be executed | searched, not found |

The branch of October 2026 (`kvm-planes-v7.3`, `2067423a5b`) has none of the sealing code any more.

It was read and not run. The working session's own safety check refused twice to build its QEMU, also with the owner's general permission attached, and it was left at that. So whether that code starts at all was not seen.

## The trial (E-571)

**The layer** is made of the unchanged KVM and the unchanged QEMU of a distribution, and 150 lines of its own ([seal.c](../../lab/kernel-layer/seal.c)). QEMU holds the guest's memory as its own memory. A page that QEMU's process may only read, KVM maps
only readable into the guest, in the second level of page tables that the guest cannot reach. So once the guest has started, `seal.c` makes the pages of its kernel's code and constants read-only from outside. No command takes it back, and it lasts until the guest restarts: a restarted kernel lies elsewhere, unsealed.

**The guest** is TGOS's real kernel (`7.3.9-ogc1.1.fc45`, from Bazzite 45.20261221) with a tiny system and no security modules (`lsm=`). **The attacker** is a module ([layer_probe.c](../../lab/kernel-layer/probe/layer_probe.c)) that plays a kernel which is already broken into. It is no way in: whoever
loads it has every right already. It changes one harmless thing that a program can see, so each attack shows by itself whether it worked.

Four runs of each on one of GitHub's machines (AMD EPYC 9V45, KVM inside Microsoft's cloud, 2 CPUs for the guest), all four alike. The emulated machine gave the same (one or two runs of each):

| What the broken-into kernel does | Without the layer | With the layer |
|---|---|---|
| Writes into the code of a system call, through a second address, as the kernel itself does it | It worked: `getppid()` answers 4242 | **Stopped.** KVM refuses the write ("Bad address"), QEMU stops the VM, the bytes in memory are unchanged |
| Writes into a constant (the text of `/proc/version`) | It worked | **Stopped**, the same way |
| Leaves the code alone and points the page tables at a changed copy | It worked | **It still worked**: `getppid()` answers 4242, and the sealed bytes are unchanged |
| Runs code from a page that was data a moment ago | It worked | **It still worked** |
| Changes a security setting that lies in data (`kernel.kptr_restrict` from 2 to 0) | It worked | **It still worked** |

So the layer does what it says, and an attacker goes around it. The first two lines show that a layer below the kernel holds although the kernel is lost. The last three show why Windows' layer also decides what may be *executed*.

The same with the kernel's ordinary work (four runs each on GitHub's machine, all alike). "Page writes" are the changes that a watching layer (`audit`) saw. It is a lower bound: several writes to one page within about 2 ms count as one, so a slower machine gives a higher number
(the kprobe: 30 in the emulated one).

| Ordinary work | Without the layer | With the layer | Page writes |
|---|---|---|---|
| Nothing | goes on | goes on | 0 |
| A driver is loaded (`loop`); its own code is not sealed | goes on | goes on | 0 |
| The scheduler's statistics are switched on (`kernel.sched_schedstats`) | goes on | **the VM stops** | 90 |
| A kprobe is set, as tracing tools do | goes on | **the VM stops** | 17 |
| The function tracer is switched on | goes on | **the VM stops** | 16,201 or 16,202 |

Linux switches many of its features by writing into its own code. A layer that forbids every write stops the PC at the first of them.

## A whole TGOS (E-572)

WHOLE

## What it costs (E-573)

Twelve pairs of runs of [bench.c](../../lab/kernel-layer/bench.c) on the same machine, each pair one run without the layer and then one with it. The middle of the runs:

| Work | Without (ns) | With (ns) | Difference | 95 % range |
|---|---|---|---|---|
| A system call | 140 | 137 | -1.1 % | -3.3 to +1.1 % |
| Read a file of `/proc` | 5,454 | 5,488 | +0.1 % | -0.8 to +2.2 % |
| Touch 256 new pages | 398,790 | 400,983 | +0.3 % | -0.5 to +1.5 % |
| Start a program | 3,693,665 | 3,719,080 | +0.8 % | -1.7 to +3.1 % |
| Two programs take turns | 5,612 | 5,605 | -0.3 % | -1.0 to +1.3 % |
| Walk through 64 MiB | 146 | 145 | -0.6 % | -2.8 to +1.7 % |

"Difference" is the middle of the twelve differences within a pair, not the difference of the two columns; the range is for that middle (bootstrap), not for a single run. No difference was seen; one of up to about 4 % would have stayed hidden. That fits how it works: a sealed page costs nothing until somebody writes to it. **This is not the price of such a layer for a gaming PC.** Both sides of the comparison run in a VM, so the price of being in a VM at all is in both.
Windows' layer, which also controls execution, does cost speed in games ([survey.md](survey.md)). And here both runs of a pair always came in the same order (`run.py` changes the order in every second round since). (`lab/kernel-layer/cost.py evidence/kernel-layer/github/cost.jsonl` makes the table.)

## What this does not show

- **Nothing about a normal PC.** The layer needs Linux to be a guest. All of it ran in VMs, on processors that a cloud gave.
- **Nothing about games**, graphics cards, sleep on a real PC, or Secure Boot of such a layer. For those there are only other people's reports ([survey.md](survey.md)), and no measurement of a game under any such layer on Linux was found.
- **Not the best layer possible.** This one guards places in memory. A layer that also decides what the processor may execute, and that watches the page tables, would stop the moved and the new code too. KVM's maintainers have patches for the first half (no-write
  and no-execute attributes for guest pages), not merged. That they would stop these attacks is THEORETICAL.
- **Not every attack.** Five kinds were chosen, one of each. No attack was made against the layer itself, against KVM or QEMU, or through a device's direct memory access.
- A stopped VM is a crude answer: whoever breaks into the kernel can still switch the PC off that way.

## Files

- [survey.md](survey.md): what exists, with sources.
- `emulated/`: the first runs, in a machine without `/dev/kvm`: a computed PC with an AMD processor (QEMU's TCG) and KVM inside it ([nested.sh](../../lab/kernel-layer/nested.sh)). They show what happens, never how fast.
  Each row's `how` was added by hand. Left out: two runs of `bench` that had no end in time, and a kprobe on a function that this kernel does not have.
- `github/`: the runs on GitHub's machines, with a real processor's virtualization.
- The tools: [lab/kernel-layer/](../../lab/kernel-layer/), the words `kernel-layer` and `kernel-layer-whole` in `lab/github/request.txt`, and `tests/test_kernel_layer.py`, which tries the seal on a process's own memory.
