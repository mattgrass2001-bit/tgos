# Can a layer under the kernel keep the kernel's code when the kernel itself is broken into? (E-570 to E-573, D-285)

2026-12-23. **VIRTUAL**, in throw-away VMs. Nothing of it is in the image, and nothing ran on a real PC.

Windows has such a layer: a small hypervisor (VBS) with "memory integrity" (HVCI). TGOS has none, because Linux has none on a normal PC ([architecture.md §8.1](../../docs/architecture.md#81-the-structural-gap-no-hypervisor-enforced-kernel-integrity-on-bare-metal-linux)).
The question was whether a layer made of parts that exist would help, and what it would cost. The answer is in [D-285](../../docs/decisions.md#d-285): wait for upstream.

## What exists (E-570)

[survey.md](survey.md) has the list with sources, each opened again in a second reading. In short: nothing is ready for a gaming PC. The upstream work protects guests on somebody else's hypervisor, and it is not merged.

The nearest public code is Microsoft's "VBS/VSM on KVM" (August 2026, [github.com/safe-tee](https://github.com/safe-tee)). Its newest branch with a
part for Linux guests that seals code (`kvm-planes-v7.2-rc5`, commit `bf6ed39a4e`, July 2026) was read, and a second reading checked every point against the source and corrected three:

| Read in that code | Where |
|---|---|
| The guest's kernel asks the secure part to seal its code and constants, before drivers and programs start, and logs "kernel sealed successfully" | `security/vbs/core.c`, 170 to 205 |
| The secure part answers every request, this one too, with a no-op: "No handlers are plumbed in yet: acknowledge the call as a no-op". No other path in that tree seals. **So nothing is sealed.** | `drivers/virt/secure_monitor.c`, 187 to 195 |
| KVM has no-read, no-write and no-execute rights for each side. The secure part uses them only to hide its own memory. Whether they hold was not shown; we saw gaps, for example with large pages | `arch/x86/kvm/mmu/mmu.c`, 4712 to 4738; `secure_monitor.c`, 135 |
| The kernel's own changes of its code (static keys, ftrace) have no way through the secure part | no caller in `arch/x86/kernel` |
| A module that the secure part refuses is loaded all the same, and the secure part checks nothing; the kernel's ordinary signature check still runs | `kernel/module/main.c`, 3448 and 3493 |
| The normal kernel loads the secure kernel from its root file system, with no check of a signature | `init/vm_planes.c`, 397 to 545 |
| Nothing pins the processor's control registers from outside, and there is no list of pages that may be executed | searched, not found |

The branch of October 2026 (`kvm-planes-v7.3`, `2067423a5b`) has none of the sealing code any more.

It was read and not run. We did not get to build its QEMU: an automatic safety check of our tools refused it twice, and we left it at that. So whether that code starts at all was not seen.

## The trial (E-571)

**The layer** is made of the unchanged KVM and the unchanged QEMU of a distribution, and 150 lines of its own ([seal.c](../../lab/kernel-layer/seal.c)). QEMU holds the guest's memory as its own memory. A page that QEMU's process may only read, KVM maps
only readable into the guest, in the second level of page tables that the guest cannot reach. So once the guest has started, `seal.c` makes the pages of its kernel's code and constants read-only from outside. No command takes it back, and it lasts until the guest restarts: a restarted kernel lies elsewhere, unsealed.

**The guest** is TGOS's real kernel (`7.3.9-ogc1.1.fc45`, from Bazzite 45.20261221) with a tiny system and no security modules (`lsm=`). **The attacker** is a module ([layer_probe.c](../../lab/kernel-layer/probe/layer_probe.c)) that plays a kernel which is already broken into. It is no way in: whoever
loads it has every right already. It changes one harmless thing that a program can see, so each attack shows by itself whether it worked.

Eight runs of each on two of GitHub's machines, four on an AMD EPYC 9V45 and four on an Intel Xeon 6975P-C (KVM inside a cloud's own virtual machine, 2 CPUs for the guest), all alike. The emulated machine gave the same (one or two runs of each):

| What the broken-into kernel does | Without the layer | With the layer |
|---|---|---|
| Writes into the code of a system call, through a second address, as the kernel itself does it | It worked: `getppid()` answers 4242 | **Stopped.** KVM refuses the write ("Bad address"), QEMU stops the VM, the bytes in memory are unchanged |
| Writes into a constant (the text of `/proc/version`) | It worked | **Stopped**, the same way |
| Leaves the code alone and points the page tables at a changed copy | It worked | **It still worked**: `getppid()` answers 4242, and the sealed bytes are unchanged |
| Runs code from a page that was data a moment ago | It worked | **It still worked** |
| Changes a security setting that lies in data (`kernel.kptr_restrict` from 2 to 0) | It worked | **It still worked** |

So the layer does what it says, and an attacker goes around it. The first two lines show that a layer below the kernel holds although the kernel is lost. The last three show why Windows' layer also decides what may be *executed*.

The same with the kernel's ordinary work (eight runs each on the same two machines, all alike). "Page writes" are the changes that a watching layer (`audit`) saw. It is a lower bound: several writes to one page within about 2 ms count as one, so a slower machine gives a higher number
(the kprobe: 30 and 28 in the emulated one).

| Ordinary work | Without the layer | With the layer | Page writes |
|---|---|---|---|
| Nothing (ten seconds on the Intel machine, no wait on the AMD one) | goes on | goes on | 0 |
| A driver is loaded (`loop`); its own code is not sealed | goes on | goes on | 0 |
| The scheduler's statistics are switched on (`kernel.sched_schedstats`) | goes on | **the VM stops** | 90 |
| A kprobe is set, as tracing tools do | goes on | **the VM stops** | 17 |
| The function tracer is switched on | goes on | **the VM stops** | 16,201 or 16,202 |

Linux switches many of its features by writing into its own code. A layer that forbids every write stops the PC at the first of them.

## A whole TGOS (E-572)

The same layer under a whole installed TGOS (`tgos-dev`, Secure Boot on, a TPM in software, Protected Gaming Mode), with a list of ordinary things done one after the other. Two runs: the first on an Intel machine with the developer build of 0.1.9 and a
shorter list, whose checks could miss a failed command; the second on an AMD machine with the developer build of 0.1.10 and a list in which each thing must succeed ([whole.py](../../lab/kernel-layer/whole.py)). Both have the kernel `7.3.9-ogc1.1.fc45`.

| Ordinary thing | First run: changes of functions | Second run: page writes | With the layer |
|---|---|---|---|
| Nothing for a minute | 49: the switch for the arrival times of packets (`netstamp_needed_key`) | 27: the same switch | went on in both runs |
| The same with the time service stopped | not tried | 27: the same switch | went on |
| `tgos status` | 191: the same switch | 0 | **stopped** in the first run, went on in the second |
| A second login, a sandboxed program, a unit with its own network rules, the network and the firewall set again, a USB stick in and out, two drivers loaded, a file system mounted, a CPU off and on | 0 each | 0 each | went on in both runs |
| Another profile of TuneD, and back | not tried | 0 | went on |
| A scheduler of `sched_ext` (`scx_bpfland`, which the base carries) for ten seconds | not tried | 476 in 114 functions | **stopped** |
| The desktop starts | not tried | 293 in 26 functions: 247 of them the switch for packets, the others one for limits of processor time (`__cfs_bandwidth_used`) | **stopped** |
| The time service started again | not tried | 0 | **stopped** |
| Sleep and back | 1,249 in 38 functions: the switch that lets the kernel freeze its threads (`freezer_active`), and the one for packets | 150 in 28 functions: the first of the two | **stopped** in both runs |

The two columns count different things: the first run's tool counted each changed function, the second's each written page, and several functions can share a page. The switches' names are inferred from the functions that were changed. Two more things of the first run, a container and a recording with `perf`, are left
out: whether their commands worked was not checked.

**A sealed TGOS does not live long.** It stopped twice in the first run and four times in the second, and going to sleep stopped it both times. Each stop was KVM's refused write, at an address that fits the kernel's `text_poke_memcpy`, the function that changes code. Nothing here was an attack: Linux keeps many switches in
its code ("static keys") and turns them while it runs.

**What a stop does not say:** that the thing on its line caused it. Which page was refused was not recorded in these runs, so each cause is inferred. For the scheduler and for sleep the changes seen in the watched run fit the thing. For the desktop they leave it open, because most of them were the switch for packets, and that one
turns by itself: it was seen with `tgos status` in one run and not in the other. Which program turns it we did not find; it turned with the time service stopped as well. At "the time service started again" the sealed PC had been started anew just before, so the service most likely ran already and nothing was started. Whether the
desktop, switched on in the line before, came up with that start was not recorded.

**What it means for a real layer:** it has to let such changes through and to know for each whether it is right. There are few of them, dozens to hundreds of page writes for a thing in the second run, so checking them need not cost time (THEORETICAL). The hard part is the knowledge: which switch, at which places, with which bytes.

## What it costs (E-573)

Twelve pairs of runs of [bench.c](../../lab/kernel-layer/bench.c) on the AMD machine, each pair one run without the layer and then one with it. The middle of the runs:

| Work | Without (ns) | With (ns) | Difference | 95 % range |
|---|---|---|---|---|
| A system call | 140 | 137 | -1.1 % | -3.3 to +1.1 % |
| Read a file of `/proc` | 5,454 | 5,488 | +0.1 % | -0.8 to +2.2 % |
| Touch 256 new pages | 398,790 | 400,983 | +0.3 % | -0.5 to +1.5 % |
| Start a program | 3,693,665 | 3,719,080 | +0.8 % | -1.7 to +3.1 % |
| Two programs take turns | 5,612 | 5,605 | -0.3 % | -1.0 to +1.3 % |
| Walk through 64 MiB | 146 | 145 | -0.6 % | -2.8 to +1.7 % |

"Difference" is the middle of the twelve differences within a pair, not the difference of the two columns; the range is for that middle (bootstrap), not for a single run. No difference was seen; one of up to about 4 % would have stayed hidden. That fits how it works: a sealed page costs nothing until somebody writes to it. **This is not the price of such a layer for a gaming PC.** Both sides of the comparison run in a VM, so the price of being in a VM at all is in both.
Windows' layer, which also controls execution, does cost speed in games ([survey.md](survey.md)). (`lab/kernel-layer/cost.py evidence/kernel-layer/github/cost.jsonl` makes the table.)

On the Intel machine, with the order changed in every second pair, twelve more pairs show the same: five of the six kinds of work between 0.0 and +0.1 %, with ranges inside ±0.6 % (starting a program: -2.1 to +0.9 %). The walk through memory varied too much there to say anything (-1.1 %, range -22 to +11 %)
(`cost-2.jsonl`).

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
- `github/`: the runs on GitHub's machines, with a real processor's virtualization. [machines.txt](github/machines.txt) names the machine, the run and the commit of the tools for each file. `small-vm.jsonl` and `small-vm-2.jsonl`: each run of E-571. `consoles-1.txt` and `consoles-2.txt`: what the guest and QEMU
  said in the first round of each (first and second round of `machines.txt`). `cost.jsonl` and `cost-2.jsonl`: E-573. `whole-1.txt`, `whole-2.txt` and `whole-2-audit.json`: E-572. The `.writes` files: what the audit saw, one page write for each line, from the first round. They are the AMD machine's; the later rounds' and the Intel machine's were the same in number, and the tracer's lists (16,201 or 16,202 lines each) stayed in GitHub's logs.
- The tools: [lab/kernel-layer/](../../lab/kernel-layer/), the words `kernel-layer` and `kernel-layer-whole` in `lab/github/request.txt`, and `tests/test_kernel_layer.py`, which tries the seal on a process's own memory.
