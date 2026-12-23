# Can a layer under the kernel keep the kernel's code when the kernel itself is broken into? (E-570 to E-578, D-285, D-286)

2026-12-23. The trials are **VIRTUAL**, in throw-away VMs; E-570 and E-578 are THEORETICAL (read), and E-574 is UNIT (read out of the kernel file). Nothing of it is in the image, and nothing ran on a real PC.

Windows has such a layer: a small hypervisor (VBS) with "memory integrity" (HVCI). TGOS has none, because Linux has none on a normal PC ([architecture.md §8.1](../../docs/architecture.md#81-the-structural-gap-no-hypervisor-enforced-kernel-integrity-on-bare-metal-linux)).
The question was whether a layer made of parts that exist would help, and what it would cost. The answer is in [D-285](../../docs/decisions.md#d-285): wait for upstream.

A second round on the same day took up what the first had left open, and [D-286](../../docs/decisions.md#d-286) says what follows. In short:

- The signed kernel file itself lists the places where the kernel's switches and changeable calls lie. So "is this change right?" can be answered for a switch, and weakly for a call (E-574).
- A layer that checks each change by that list stops changed code and lets the kernel's switches turn (E-575). In one run of a few minutes a whole TGOS went through its desktop and a sleep under it. What jumps to code made while the kernel runs still stops it: a scheduler of `sched_ext` (E-576), a kprobe, the function tracer.
- With patches for KVM that no released kernel has, the layer can also decide what the kernel may *run*. Then moved code and new code are stopped too. Three of the attacks stay open (code in a program's page, a setting in data, and an ordinary switch that the attacker turns), and loading a driver becomes impossible (E-577).
- None of this can be used on a real PC today, and upstream has not come closer. What TGOS can switch on by itself gives nothing equal (E-578).

## What exists (E-570)

[survey.md](survey.md) has the list with sources, each opened again in a second reading. In short: nothing is ready for a gaming PC. The upstream work protects guests on somebody else's hypervisor, and it is not merged.

The nearest public code is Microsoft's "VBS/VSM on KVM" (August 2026, [github.com/safe-tee](https://github.com/safe-tee)). Its newest branch with a
part for Linux guests that seals code (`kvm-planes-v7.2-rc5`, commit `bf6ed39a4e`, July 2026) was read, and a second reading checked every point against the source and corrected three:

| Read in that code | Where |
|---|---|
| The guest's kernel asks the secure part to seal its code and constants, before drivers and programs start, and logs "kernel sealed successfully" | `security/vbs/core.c`, 170 to 205 |
| The secure part answers every request, this one too, with a no-op: "No handlers are plumbed in yet: acknowledge the call as a no-op". No other path in that tree seals. **So nothing is sealed.** | `drivers/virt/secure_monitor.c`, 187 to 195 |
| KVM has no-read, no-write and no-execute rights for each side. The secure part uses them only to hide its own memory. Whether they hold was not shown | `arch/x86/kvm/mmu/mmu.c`, 4712 to 4738; `secure_monitor.c`, 135 |
| The kernel's own changes of its code (static keys, ftrace) have no way through the secure part | no caller in `arch/x86/kernel` |
| A module that the secure part refuses is loaded all the same, and the secure part checks nothing; the kernel's ordinary signature check still runs | `kernel/module/main.c`, 3448 and 3493 |
| The normal kernel loads the secure kernel from its root file system, with no check of a signature | `init/vm_planes.c`, 397 to 545 |
| Nothing pins the processor's control registers from outside, and there is no list of pages that may be executed | searched, not found |

The branch of October 2026 (`kvm-planes-v7.3`, `2067423a5b`) has none of the sealing code any more.

It was read and not run. We did not get to build its QEMU: an automatic safety check of our tools refused it twice, and we left it at that. So whether that code starts at all was not seen.

## The trial (E-571)

**The layer** is made of the unchanged KVM and the unchanged QEMU of a distribution, and 150 lines of its own (the first version of [seal.c](../../lab/kernel-layer/seal.c), which has grown since). QEMU holds the guest's memory as its own memory. A page that QEMU's process may only read, KVM maps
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

So the layer does what it says, and an attacker goes around it. The first two lines show that a layer below the kernel holds although the kernel is lost. The third and the fourth show why Windows' layer also decides what may be *executed*, and the last that a layer which guards code leaves data open.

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
turns by itself: it was seen with `tgos status` in one run and not in the other. Which program turns it we did not find in this round (E-576: most likely the time service itself); it turned with the time service stopped as well. At "the time service started again" the sealed PC had been started anew just before, so the service most likely ran already and nothing was started. Whether the
desktop, switched on in the line before, came up with that start was not recorded.

**What it means for a real layer:** it has to let such changes through and to know for each whether it is right. There are few of them, dozens to hundreds of page writes for a thing in the second run, so checking them need not cost time (THEORETICAL; no run measured the cost of a check). The hard part is the knowledge: which switch, at which places, with which bytes. The next round found most of it in the kernel file (E-574).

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

## Which changes are right? (E-574)

The kernel needs lists of its own to find the places that it changes, and they are part of the kernel file, which is signed. [rules.py](../../lab/kernel-layer/rules.py) reads them out of `7.3.9-ogc1.1.fc45`:

| What the kernel file lists | Places | What may stand there |
|---|---|---|
| Switches ("static keys", `__jump_table`) that may turn while the PC runs | 8,639 | one jump to one address, or the same number of bytes that do nothing. Both follow from the file, so no other finished instruction passes |
| Places that never change after the start: 3,734 of switches and 6,006 of static calls. 8,965 of them belong to the security modules' hooks | 9,740 | what stands there after the start |
| Other calls to a changeable function ("static calls") and their trampolines | 10,933 | a call or a jump to one of 79,642 named places in the code (functions, trampolines, some labels), or a few fixed bytes. **Which** of them is right the file does not say. The runs on GitHub's machines and the first two rounds of E-577 still had 163,627, with the padding before each function and split-off parts among them; the review found that |

Four limits. For static calls the rule is weak: an attacker who writes the kernel's memory could still point such a call at another function of the kernel. **A breakpoint that is left behind opens the same places wider:** the first of the three steps of a change is a breakpoint, and the layer does not ask when the other two come. Where the kernel goes on at a breakpoint it reads from a list in
ordinary memory (`text_poke_array`), so whoever writes there could send such a place to code of their own, in a driver's memory for example (read in the kernel file and in `seal.c`, not tried). A real layer would have to protect that list too. Some protections hang on switches that the kernel itself treats as changeable, so the rule lets them turn. At least
nine were found by their names: `init_on_free`, `init_on_alloc`, `page_alloc_shuffle_key`, and six against flaws of processors, such as `switch_to_cond_stibp`. And the lists' places are looked up in `System.map`, which lies beside the kernel and is not part of the signed file; a real layer would have to get them in another way.

The kernel marks some switches read-only after the start, but not those of the security modules' hooks. `rules.py` names these by hand.

**Does the list cover what a whole TGOS does?** Every function that was changed in the watched run of E-576 has a place in the list, with one exception: `bpf_scx_reg`, changed when a scheduler of `sched_ext` starts. This compares functions, not places or bytes, and the run was a list of short things in a VM, with no game and no real graphics driver.

## A layer that checks each change (E-575)

The same layer, with a new mode, `check`. When the guest writes into its code, KVM refuses the write and hands over to QEMU's process, as before. There [seal.c](../../lab/kernel-layer/seal.c) now looks at the bytes *before* they are written. Linux changes its code in three steps (a breakpoint on the first byte, the rest, the first
byte); each step must fit the list and what stands there. A right step is written from outside, so the guest never gets a writable page; a wrong one stops the VM as before. Constants stay sealed.

Nine rounds of each on three of GitHub's machines (all with Intel processors), all alike. In the first three the attack with a program's page was faulty, so it counts from the other six ([small-vm-3.jsonl](github/small-vm-3.jsonl), [-4](github/small-vm-4.jsonl), [-5](github/small-vm-5.jsonl)):

| What happens | Only sealed | Each change checked |
|---|---|---|
| The broken-into kernel writes into the code of a system call | **stopped** | **stopped**: "not one of the three steps" |
| It writes into a constant | **stopped** | **stopped** |
| It turns a switch of the security modules' hooks, with the kernel's own function for it (on, for a hook that no module uses) | not tried in this mode | **stopped**: "this one never turns after the start" |
| It moves the code, runs new code, runs code that lies in a program's page, or changes a setting in data | still worked | still worked |
| It turns an ordinary switch (`netstamp_needed_key`) the same way | not tried in this mode | **let through**, 33 steps: the list cannot tell who turns a switch |
| The scheduler's statistics are switched on | the VM stops | **goes on**; 222 steps let through |
| A kprobe is set, or the function tracer is switched on | the VM stops | the VM stops: their switches pass, but the change at `ftrace_call` is in no list |

Without the layer the attack on the hook does work, in a crude way: every file that is opened afterwards gives an error, because nothing stands behind the hook. Switching a hook *off* that is in use, which an attacker would rather want, was not tried; the rule refuses every change at these places.

**The cost** (nine pairs of runs on each machine, `cost-3.jsonl` to `cost-5.jsonl`): no difference seen between none and `check`. In none of these runs did the kernel change its code, so this is the cost of the layer while it waits; what a checked step costs was not measured (the 222 steps for the scheduler's statistics took less than 0.05 s together). On the first machine -0.4 to +0.2 % in the middle for the six kinds of work, with ranges inside ±1.6 %; on the third -0.7 to +1.1 %, with ranges inside ±5 %. The second varied too much to say anything (one range goes
from 0 to +32 %). `lab/kernel-layer/cost.py FILE check` makes the table.

## A whole TGOS under it (E-576)

The list of ordinary things from E-572 again, one run each, on two machines with the same Intel processor and with two developer builds of 0.1.10 that carry the same kernel: `dev-g8ee318c` watched, `dev-gf77c66e` with each change checked ([whole-3-audit.txt](github/whole-3-audit.txt), [whole-3-check.txt](github/whole-3-check.txt)).

| Ordinary thing | Watched: page writes | Each change checked: steps let through |
|---|---|---|
| Nothing for a minute | 0 | 132, the switch for packets (`netstamp_needed_key`); went on |
| The same with the time service stopped | 109: 108 of the same switch, and one of a switch that turns once | 132, the same; went on |
| A scheduler of `sched_ext` (`scx_bpfland`) for ten seconds | 463 in 111 functions | 54 of tracepoints, then **the VM stopped** |
| The desktop starts | 930 in 26 functions | 264 for packets, 72 for limits of processor time; **went on** |
| Sleep and back | 289 in 38 functions | 180 for freezing threads, 1,254 for packets; **went on** |
| Eleven other things: `tgos status`, a second login, a sandboxed program, network rules, the network and the firewall again, drivers, a file system, TuneD's profile, a CPU off and on, the time service again | 0 | 0; went on |
| A USB stick is put in and taken out | 0; it did not appear | 0; it did not appear. Most likely TGOS held it back, since these builds let a new USB device wait while nobody is logged in ([D-273](../../docs/decisions.md#d-273); inferred). So this line says nothing about the layer |

**So a TGOS that was stopped by its own desktop and by every sleep went through both here.** What still stops it is known: `scx_bpfland` hangs a BPF program on the entry of the function `bpf_scx_reg` (inferred from the address, `bpf_scx_reg+4`, where the kernel has room for the function tracer). Such a change jumps to code that the kernel has made while it runs.
The kernel file can list the place (a list of them exists in it), never the target. A real layer has to check new code when it becomes executable, not when something jumps to it. The VM stopped at the first change without a rule, so whether the scheduler's later ones fit was not seen.

**Who turns the switch for packets?** E-572 had not found it. In this watched run every recorded request came from `chronyd`, the time service, which asks the kernel for the arrival times of packets. Line by line the numbers do not fit: the first minute has a request and no page write, the second more turnings than requests; both together fit. `chronyd` also
ran again while the desktop started (28 requests), although the list had stopped it, and what started it was not recorded. In the runs of E-572 and in the checked run nobody recorded who asked; in the checked run the switch turned four times in the minute with the time service stopped. Most likely it was `chronyd` there too.

## A layer that also decides what the kernel may run (E-577)

KVM's maintainers have patches that let QEMU forbid the guest to write a page, or to run it. They are in no released kernel (branch `kvm-memprot-v4` of `kvm.git`, `e71c4e83c039`, November 2026). We built that kernel for a computed PC (QEMU's TCG with an AMD processor, [nested.sh](../../lab/kernel-layer/nested.sh)) and gave the
layer a third mode, `guard`: at one moment it walks through the guest kernel's page tables. Pages that the kernel can run then may not be written any more, except by checked changes as above. All other pages may not be run. A program's own page may be run by the program, and until somebody writes to it again. Two runs of each case (one of changed code), all alike,
in [guard.jsonl](emulated/guard.jsonl); two more starts of the guest failed before its kernel's first line and were repeated. An earlier version stopped the VM wrongly in two cases, when both processors asked for one page at the same moment; that is repaired, and its runs are not counted. There was no real processor, because GitHub's machines keep their own kernel. So this says what happens, never how fast.

| What happens | Each change checked (E-575) | The guard as well |
|---|---|---|
| Changed code, a changed constant, a turned switch of a security hook | stopped | **stopped** |
| The page tables point at a changed copy of the code | still worked | **stopped**: the copy may not be run |
| New code in a page that was data a moment ago | still worked | **stopped** |
| The kernel runs code that lies in a **program's** page | still worked | **still worked** |
| A setting in data is changed | still worked | **still worked** |
| An ordinary switch is turned by the attacker | let through | let through |
| Nothing; the scheduler's statistics | go on | go on |
| A driver is loaded | goes on | **the VM stops** at the driver's first instruction |
| A kprobe; the function tracer | the VM stops | the VM stops |

**The first two holes of E-571 are closed, and three ways stay open:** a program's page, a setting in data, and an ordinary switch, some of which belong to protections (E-574). The page of a program is the way around: KVM's patches forbid to run a page to everybody or to nobody, and a page that a program may run cannot be forbidden to the kernel. Many Intel and AMD processors can tell the two apart (MBEC, GMET), and the patches leave that for later.
Data stays open with every layer that guards code only.

**The price is every new piece of kernel code.** Memory that the VM would get later is not covered at all. After the guard has come, no driver can be loaded, and by the code (not tried) no new BPF program either. A real layer has to check a driver's signature itself and then let its pages run, and the same for each BPF program and each trampoline. `check` knows how code may *change*; nothing here knows which *new* code is right.

An attacker who points the page tables at a changed copy of a *constant* (reading needs no right to run), or at another place that the kernel may run, was not tried, and this layer would not notice (inferred).

## What upstream has, and what TGOS can switch on today (E-578)

[survey-2.md](survey-2.md) has the list with sources; a second reading and the review opened them again. In short:

- **Upstream has not come closer.** What was prepared for Linux 7.5 has neither the attributes nor VM planes. The attributes' last version is of 2 November, and it cannot forbid a page to the kernel alone.
- **Nobody publishes a full rule** for the kernel's changes of its own code. Microsoft's own kernel for such a layer leaves out static calls, the function tracer, kprobes and compiled BPF programs. TGOS's kernel uses all of them.
- **An anti-cheat has refused a Linux guest by now**: Easy Anti-Cheat for Linux v2, "Cannot run under Virtual Machine" (one person's report, an Arm guest on an Arm Mac), and Epic writes that its client part does not support virtual machines. All upstream work makes the gaming PC such a guest.
- **No setting gives what memory integrity gives.** What is on is on already, where the processor has it; what could be added is small and needs a trial with games first.

## What this does not show

- **Nothing about a normal PC.** The layer needs Linux to be a guest. All of it ran in VMs, on processors that a cloud gave, and E-577 on a computed one.
- **Nothing about drivers' code.** The layer looks at the code from the kernel file only. The code of a loaded driver can still be changed with `seal` and `check`, and changes there were not watched. With `guard`, a switch that turns inside a loaded driver would stop the VM (read in `seal.c`, not tried).
- **`guard` never ran under a whole TGOS**, only in the tiny guest.
- **Nothing about games**, graphics cards, sleep on a real PC, or Secure Boot of such a layer. For those there are only other people's reports ([survey.md](survey.md)), and no measurement of a game under any such layer on Linux was found.
- **Not the best layer possible.** The first one guards places in memory, the last one also decides what may run (E-577). None of them watches the page tables, keeps the control registers, or knows a driver's code.
- **Not every attack.** Seven kinds were chosen, one of each. No attack was made against the layer itself, against KVM or QEMU, or through a device's direct memory access.
- A stopped VM is a crude answer: whoever breaks into the kernel can still switch the PC off that way.

## Files

- [survey.md](survey.md): what exists, with sources.
- `emulated/`: the first runs, in a machine without `/dev/kvm`: a computed PC with an AMD processor (QEMU's TCG) and KVM inside it ([nested.sh](../../lab/kernel-layer/nested.sh)). They show what happens, never how fast.
  Each row's `how` was added by hand. Left out: two runs of `bench` that had no end in time, and a kprobe on a function that this kernel does not have.
  `guard.jsonl`: E-577, all of it in such a computed PC.
  `after-review.jsonl`: twelve cases once more with the tools as the second review left them, the smaller list of named places included (fourteen runs that ended, all as in the tables). Two more starts of the guest failed before its kernel's first line. Two rows say
  `stopped: internal-error` although the layer's own word stands beside it: with this KVM, QEMU has other words for a refused write, and `run.py` knew them only afterwards. Before that, the released kernel as the computed PC's own did not bring the guest to its start in two tries (stopped after 9 and 4 minutes, cause not looked for).
- [survey-2.md](survey-2.md): E-578.
- `github/`: the runs on GitHub's machines, with a real processor's virtualization. [machines.txt](github/machines.txt) names the machine, the run and the commit of the tools for each file. `small-vm.jsonl` and `small-vm-2.jsonl`: each run of E-571. `consoles-1.txt` and `consoles-2.txt`: what the guest and QEMU
  said in the first round of each (first and second round of `machines.txt`). `cost.jsonl` and `cost-2.jsonl`: E-573. `whole-1.txt`, `whole-2.txt` and `whole-2-audit.json`: E-572. `small-vm-3.jsonl` to `small-vm-5.jsonl` and `cost-3.jsonl` to `cost-5.jsonl`: E-575. In `small-vm-3.jsonl` the hook's attack without a layer says `worked: false`; its `after` shows that it did, and `run.py` was repaired after it. The `whole-3` files: E-576. The `.writes` files: what the audit saw, one page write for each line, from the first round. They are the AMD machine's; the later rounds' and the Intel machine's were the same in number, and the tracer's lists (16,201 or 16,202 lines each) stayed in GitHub's logs.
- The tools: [lab/kernel-layer/](../../lab/kernel-layer/), the words `kernel-layer` and `kernel-layer-whole` in `lab/github/request.txt`, and `tests/test_kernel_layer.py`, which tries the seal on a process's own memory.
