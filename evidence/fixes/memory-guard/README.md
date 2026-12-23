# E-670 to E-673: in Protected Gaming Mode no program reads another one's memory, an administrator's program included

2026-12-23, [D-345](../../../docs/decisions.md#d-345), [D-346](../../../docs/decisions.md#d-346), [D-347](../../../docs/decisions.md#d-347), [D-348](../../../docs/decisions.md#d-348), [KI-385](../../../docs/known-issues.md), for the version after 0.1.10.

## What was open

A cheat reads the game's memory: where the other players stand, for example. On Linux a program does that with `ptrace`, `process_vm_readv`, `/proc/PID/mem` or `pidfd_getfd`. The kernel's module Yama decides who may
(`kernel.yama.ptrace_scope=1`, on the measured command line of Protected Gaming Mode since 0.1.1): a program may read programs that it started itself, and programs that name it. That left three gaps, all seen on the kernel of the base of 0.1.10 (VIRTUAL,
[output](vm/small-pc-kernel-7.3.9.txt), the lines `before:`):

1. **An administrator's program reads every program.** Yama asks whether the reader has the right `CAP_SYS_PTRACE`, and root has it.
2. **An administrator can switch the rule off** with one command, and the verdict of a remote verifier stays `met`. The setting on the running PC is only reported by the PC itself.
3. **For a game in a container the rule did not hold at all.** Steam starts most games in a container, which has a user namespace of its own. The person who made a user namespace has every right inside it, `CAP_SYS_PTRACE` too, and Yama asks for the right inside the
   namespace of the program that is read. So every program of the same person, without any administrator, reads such a game, attaches to it and takes its open files, with `ptrace_scope=1`. We had written that Protected Gaming Mode refuses that. For a program outside a container it does
   (E-386, N-08a), and for a game that Steam starts it did not. This is how Linux is made, not a fault of Steam or Bazzite.

## What it is now

**The guard.** Four small programs in the kernel, of the kind "BPF LSM", on the group that holds every process. The initramfs puts them in at every start in Protected Gaming Mode, before any program of the installed system runs.

| Program for the kernel's question | What it does |
|---|---|
| `ptrace_access_check`: may this program get at that one's memory? | Yes only where Yama's own rule for programs without rights says yes: it started the other one, the other one named it (Wine's programs name Wine's server), or it traces it already. Both must belong to the same account. No right and no setting changes that. Questions that show no more of a program than its start (its command line and environment), its map and its open files (`PTRACE_MODE_READ`) are left as they were, because crash reports and `lsof` ask them |
| `sb_kern_mount`: may this file system be mounted? | Not debugfs, the kernel's folder for debugging. AMD's graphics driver shows root the memory that the card uses in two files there, so also a game's pictures and data, and the lockdown lets files through that can only be read. Drivers still put their files there; nobody can look at them. Nothing on the system misses it: systemd has not mounted it in Protected Gaming Mode since 0.1.9 ([D-129](../../../docs/decisions.md#d-129)) |
| `bpf`: a command for BPF programs | Nobody takes the guard out |
| `bpf_prog_load`: a new BPF program | Nobody puts a program beside the guard that could turn its no into a yes, or one that answers in place of the kernel's check |

There is one exception: a service of root with the name `easyanticheat_eos.service`, which is the name of Easy Anti-Cheat's service. We do not know whether it reads the game's memory itself, and we do not take it apart to find out.

**The record of the start says whether the guard is in.** After putting it in, the initramfs tries it: root's own program tries to read another one's memory. The answer goes into the security chip as the last field of the start's word, `guard=on` or `guard=off` (`tgos-posture:v3`), before any program
of the installed system could change anything. A verifier that finds `guard=off` in a word it trusts fails **PM-2**, which counts. After the start nobody can switch the guard off, so the yes cannot outlive it.

**One word more on the kernel's command line.** `proc_mem.force_override=ptrace`: with the value of Bazzite's kernel, `always`, a program that may write to another one's memory through `/proc/PID/mem` (its own included) also changes what is marked read-only there: the game's own code. With `ptrace` only a
debugger that is attached does. It is the kernel's own default since Linux 7.1.

## What an administrator can still do

The guard closes the direct ways. It does not make a game's memory a secret from the person who owns the PC. Whoever is an administrator of the PC can still:

1. **load a program of their own into the kernel (BPF) that reads memory, or let the kernel's tracing tools (uprobes, `perf`) copy pieces of it.** That is allowed for root, and it has to be: Easy Anti-Cheat for Linux is made of such programs, and so are parts of systemd and the schedulers of the system. The
   guard leaves no record of them. An anti-cheat sees them in the kernel's list of loaded programs (`bpftool prog list`), and has to look there itself.
2. **be the program that starts the game**: a line in Steam's launch options, a library in `LD_PRELOAD`, a changed file of Proton, Steam or the game. What has started a game may read it, and what is loaded into it need not ask. An anti-cheat can check the game's files and what is loaded into it.
3. **get at the memory after the kernel has put it elsewhere**: push it into the PC's own compressed swap memory (zram) or a swap file and read that, or end the game and read its memory image from the crash report.
4. **take the name of Easy Anti-Cheat's service** for a service of their own. The exception is for the name, because a new version of that program must keep working.
5. **run a Windows program beside the game in the same Proton folder.** It asks Wine's server, which the game has named. That is how Windows programs work with each other.
6. **use what the game shares by itself**: pieces of memory that it shares with the graphics driver or with other programs are files, and root opens them. What the graphics card draws can be recorded, as every program for screen videos does.
7. **start General Mode**, where the guard is not in. The verifier's answer is then no.
8. **use a flaw in the kernel.** Updates bring the repairs of the flaws that are known.

None of these needs a flaw but the last, and every one of them leaves the verifier's yes in place, except number 7. So the sentence "the anti-cheat itself has to watch for that" stays true for them. What changed: the ordinary ways, which every ready-made memory reader uses, are closed for every account of the PC, and stay closed
until the next start.

**What a verifier has to look at.** The verdict `met` alone does not say that the guard was in: a start of 0.1.9 or 0.1.10 has none, and it still gives `met`. The guard was in when K-13's facts in the signed result say `memory_guard: true`. A verifier that accepts only versions with the guard gets the same from the verdict,
because there `guard=off` fails PM-2.

## What a player notices

- **A debugger (`gdb -p`, `strace -p`, `gcore`) does not attach to a running program in Protected Gaming Mode, with `sudo` neither.** Start the program from the debugger, or start General Mode.
- Other tools that look into programs which they did not start lose that part, with `sudo` too. By their names in the base's programs, not tried: `lsfd`, `lsns`, a part of `nsenter`, `peekfd`, `pldd`, `criu` and Python's remote debugging. Tools for AMD's graphics cards that read debugfs (`umr`) find nothing.
- Tools that read a running game (automatic splits, overlays that read the game's values) do not find it in Protected Gaming Mode, with `sudo` neither. For games in Steam's container some of them worked before.
- Whoever starts something with BPF programs on cgroups of the kind "LSM" cannot take them out again before the next start (systemd 261's `RestrictFileSystemAccess=` and the like use another kind).

## What was tried

**On the base's own kernel in a small VM** (E-670, VIRTUAL, `lab/memory-guard-vm.py`, [output](vm/small-pc-kernel-7.3.9.txt)): kernel 7.3.9-ogc1.1 with its lockdown on, Python and the guard, and nothing else. Twelve kinds of programs try four ways into another program's memory and one question that stays allowed, before the
guard is in, after it, and with Yama's setting at 0. Then root tries to get the guard out: it takes each program out by its number, puts one in its place, puts others beside it, answers in place of the kernel's check, switches the kernel's tracing off, and takes the file system of the groups away. All 275 answers are the expected ones.
What the attempts were, and what each answered, is in the output.

**`proc_mem.force_override=ptrace`** (E-672, VIRTUAL, the lines `read-only memory:` in the same output): a program that writes to its own read-only memory through `/proc/self/mem` gets an error, and a debugger that follows a program writes to that program's. [Without the word](vm/small-pc-without-the-word-of-d-347.txt) both write.

**debugfs** (E-673, VIRTUAL, the lines `debugfs` in the same output): before the guard root mounts it with `mount(2)`, with the newer calls (`fsopen`, `fsconfig`) and with mounts of its own (a mount namespace); with the guard all three give "EPERM", and tracefs, a folder of its own, is mounted as before. The guard sees only new
mounts, so its trial also looks whether the PC's first process has debugfs already, and then says that the guard is not in; that was tried too. That AMD's driver has the two files is read in the source of Linux 7.3.9 (`amdgpu_ttm.c`: `amdgpu_vram` and `amdgpu_iomem`, both only readable, so that
`debugfs_locked_down()` lets them through); no VM here has such a card.

**The rule itself** (UNIT, `tests/test_memory_guard.py`): the guard's instructions run in a small model of the kernel. Each of 25 changes to them, one at a time, makes a test fail.

**On a whole system** (VIRTUAL): a developer build of `dev` with this change over it, installed in a VM of the lab on GitHub's machines (`lab/edge-cases.py`), Protected Gaming Mode unless it says otherwise.

| What was tried | What came out |
|---|---|
| `memory-of-games` ([output](vm/memory-of-games.txt)) | The guard is in, and PCR 11 says so. A program of the same person and one of root do not reach the memory of a game, on its own and in a container; they still see its map. A service of root with the name of Easy Anti-Cheat's reads it. Root mounts no debugfs. A crash is reported with its stack, a debugger runs what it starts, and root's debugger does not attach to a program that runs. In General Mode the guard is not in, and root reads the game |
| `a-protected-start-judged-by-two-verifiers` ([output](vm/a-protected-start-judged-by-two-verifiers.txt)) | The initramfs measures one word of version 3 with `guard=on`, and K-13 of a verifier reads it. With no IOMMU the same start fails, for that reason |
| `windows-games-and-the-guard-of-the-memory` ([output](vm/windows-programs-and-eac-service.txt)) | Proton (GE-Proton11-19) draws with Direct3D 9, 10, 11 and 12, and one Windows program reads and writes another one's memory through Wine's server. Easy Anti-Cheat's own setup program puts its service in, the service runs, and it goes out again. No game with Easy Anti-Cheat was played: that needs an account and a real graphics card |
| `steam-and-a-windows-program-start` ([output](vm/steam-and-a-windows-program.txt)) | Steam's client opens its sign-in window, `umu-run` starts a 64-bit and a 32-bit Windows program in Steam's container, and Podman runs a container. This run was made before debugfs was added to the guard |
