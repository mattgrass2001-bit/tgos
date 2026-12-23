# The second look: what is new, what others check, and what TGOS can switch on (2026-12-23)

Four parts, read on 2026-12-23. For each part a second reading opened the sources again and corrected the list, and what that reading added was opened again in the review of this record. This is the corrected list, cut down to what decides something ([D-286](../../docs/decisions.md#d-286)). Nothing in this file was run,
except where it says so. "read", "second hand" and "inferred" mean the same as in [survey.md](survey.md), which this file continues. Mail that went only to the KVM list may be missing: its archive does not open for programs.

## Has upstream moved?

| What | Source | Of | How |
|---|---|---|---|
| The KVM changes prepared for Linux 7.5 hold none of the parts that D-285 waits for: no no-write or no-execute attribute, no VM planes, no filter for the control registers. The header knows only `KVM_MEMORY_ATTRIBUTE_PRIVATE`. On 2026-12-22 the changes were not in Linus Torvalds' tree yet | `kvm.git`, tag `kvm-7.5-1` (`0211550540aa`), `include/uapi/linux/kvm.h` line 1677 | 2026-12-21 | read, twice |
| Version 4 of the attributes was posted, 45 patches. One reply by a person was found (David Woodhouse, on the documentation, 2026-11-09), the others are from test robots | <https://lkml.iu.edu/2611.0/03774.html> ; <https://lkml.iu.edu/hypermail/linux/kernel/2611.1/05269.html> | 2026-11-02 | read |
| Its "no execute" means the kernel **and** programs. A right for the kernel alone "will require a non-contiguous bit. But that's something left for later" | <https://lkml.iu.edu/2611.0/04257.html> | 2026-11-02 | read |
| Somebody else asked for that split, for a Linux guest whose kernel does not help: without it the kernel can copy its code to an unprotected page. No answer was found | <https://lkml.iu.edu/hypermail/linux/kernel/2610.1/07050.html> | 2026-10-11 | read |
| Microsoft's own layers for Linux guests on Hyper-V use the split (MBEC) | `microsoft/litebox` `ddd6de05`, `litebox_platform_lvbs/src/mshv/vsm.rs` | 2026-12-22 | read |
| pKVM for x86: unchanged. Intel only, nothing of it was found posted for the kernel itself, and no protection of the host kernel's own code | `intel-staging/pKVM-IA`, branch `pkvm-v7.3` (`94435707125d`) | 2026-12-22 | read |
| No usable new layer for an ordinary PC was found. GhostRing, a hobby project of two days in April 2026, was run by its author only inside Hyper-V | <https://github.com/bauratynov/GhostRing> | 2026-04-18 | read |

## How do others check the kernel's own changes of its code?

| What | Source | Of | How |
|---|---|---|---|
| Microsoft's LiteBox compares a change of a static key with a table that the guest's kernel hands over at the end of its start. A comment says "TODO: support other patching methods". No comparison of that table with the signed kernel file was seen | `microsoft/litebox` `ddd6de05`, `litebox_service_heki/src/` (`handlers.rs`, `mem_integrity.rs`) | 2026-12-22 | read |
| Microsoft's kernel leaves the other kinds out: static calls, ftrace, the function tracer, kprobes and the BPF compiler are only built "if !HEKI" | tag `rolling-lts/lpg-innovate/6.6.96.1`, `arch/x86/Kconfig` | 2025-08-06 | read |
| HEKI v2 opens the page while the kernel writes and does not look at the bytes. It needs a kernel without jump labels | `heki-linux/linux`, `heki-v2`, `arch/x86/mm/heki.c` | 2023-11-12 | read |
| BlueRock's usual build asks mainly *who* writes: the functions that change code lie in a protected region with fixed ways in. For a static key it also checks the entry and the place, for BPF programs the place. Its strict setting switches ftrace, kprobes and the BPF compiler off | `bedrocksystems/linux-bhv-patches` `534b19da` | 2026-03-16 | read |
| No public rule was found for what a static call may point at, for ftrace, or for BPF programs. TGOS's kernel uses all three | concluded from the rows above | 2026-12-23 | inferred |
| New code comes to the kernel by a second way, not only by changes of old code: modules, BPF programs, ftrace's and kprobes' trampolines are written first and made executable then | Linux 7.3, `mm/execmem.c`, `kernel/bpf/core.c`, `kernel/module/main.c` | v7.3 | read |

## What do anti-cheats say?

| What | Source | Of | How |
|---|---|---|---|
| Epic's eight requirements for Linux name no hypervisor and no memory integrity. Epic does not say that their absence is accepted, only "much closer to par with Windows" | <https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2> | 2026-10-14 | read |
| **Easy Anti-Cheat's Linux module refused a Linux guest:** "208, Cannot run under Virtual Machine". Fedora 45 for Arm in a VM on an Arm Mac that did not hide itself, with Secure Boot, a software TPM and lockdown; the x86 programs, the module among them, were translated inside the guest (FEX). The launcher did not accept the VM's IOMMU either, and the author went on past that. One person's report with a picture. Epic does not support Linux on Arm at all, and for this module on an x86 PC no report was found | <https://github.com/MarkWatney04/fortnite-linux-vm-m1> | 2026-12-12 | read |
| Easy Anti-Cheat's older way, through Proton, differs from game to game: Wildgate refused a Bazzite guest with a passed-through card, while the same person's other games with it ran there; VRChat says that it does not support Linux guests | <https://steamcommunity.com/app/3504780/discussions/0/685241653181599534/> ; <https://feedback.vrchat.com/bug-reports/p/virtual-machines-outright-blocked-on-linux-guests> | 2025-12-28; 2025-12-01 | read |
| Epic's developer page: the client part "does not support virtual machines (VM)" | <https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces> | undated | read |
| FACEIT lists "Using the Anti-Cheat on a virtual machine or cloud gaming service" among the things that lead to a ban | <https://support.faceit.com/hc/en-us/articles/360015788779-What-is-deemed-to-be-a-cheat> | 2025-10-23 | second hand |
| On ordinary Windows PCs the makers of 5 of the 124 listed titles ask for memory integrity, for some accounts, modes or playlists: VALORANT, League of Legends and Teamfight Tactics (single accounts; the pages name no title), Counter-Strike 2 on FACEIT, Dark and Darker (two modes). Rainbow Six Siege's season page lists it for Legend Division, and whether it is enforced is not confirmed. Battlefield 6 and REDSEC list it and do not enforce it | the makers' pages, among them <https://support.riotgames.com/riot/penalties/error-van-restriction-5> and <https://www.ubisoft.com/en-us/game/rainbow-six/siege/news-updates/seasons/splitfire> | 2026-12-23 | read; FACEIT second hand |
| In one case a maker that asks for it on Windows let Linux in: IRONMACE made the two modes of Dark and Darker playable on Linux again ten days after its rule had shut them there. It does not say what it checks on Linux. Whether they are open today was not checked; [an article of 2026-11-25](https://gamingpcguru.com/dark-and-darker-on-linux-status/) mentions undated reports that they are not. An act, not a written acceptance | Steam news of app 2016590 | 2026-05-08 | read |

## What can TGOS switch on today that covers a part of it?

**Nothing found gives what memory integrity gives.** Every protection below is part of the kernel. It makes it harder to get in, and falls once somebody is in: whoever writes the kernel's memory can switch lockdown, the module check and SELinux off, because these switches are ordinary data
(read in the kernel's symbol table and source, not tried). Where no other source is named, a row was read in this kernel's own `config` and in the source of Linux 7.3.

| Protection | State in TGOS's kernel (`7.3.9-ogc1.1.fc45`) | What follows |
|---|---|---|
| Code and constants read-only, and new code never writable and executable at once | on | nothing to do |
| Indirect jumps only to marked places (IBT) | on, where the processor has it: Intel Core from Tiger Lake on, without Rocket Lake. No AMD processor up to Zen 5 has it; Zen 6 was not looked up | on those AMD processors this kernel checks no indirect jump. kCFI would, but it needs a kernel built with Clang, or a later GCC (version 18 of the patches is of 2026-12-17) |
| Return addresses of the kernel (shadow stack) | does not exist in Linux on a PC (x86-64); first patches in October 2026 (<https://lwn.net/Articles/1102274/>). Windows has it with memory integrity, off by default | wait |
| Fixed bits of the control registers, LASS, FRED | on, where the processor has them. `vsyscall=emulate` on the command line switches LASS off (`arch/x86/entry/vsyscall/vsyscall_64.c`) | TGOS's check K-6 accepts that word on 2026-12-23, although `clearcpuid=lass`, which does the same, counts there |
| Memory cleared when it is handed out, separate and random caches, random stack offset, slab merging off | on by the kernel's config | nothing to do |
| `proc_mem.force_override=ptrace` | off: this config keeps the old value, which the kernel project itself changed in 7.1 | protects programs, not the kernel: only a debugger may then write over read-only memory through `/proc/PID/mem`. A program can no longer do it to its own memory either, which some compilers that make code while they run have used. The sources of Wine and Proton do not need the old way. One trial with Proton, gdb and a game with Easy Anti-Cheat first **[UNTESTED]** |
| `page_alloc.shuffle=1`, `init_on_free=1`, `vsyscall=none` | off | only with a measurement in games first; the gain is small. `page_alloc.shuffle` cost one database test 7 % in its own commit message. `init_on_free` costs the most and may cause stutter when a game frees much memory. `vsyscall=none` ends very old 64-bit programs; the kernel's trace event `vsyscall:emulate_vsyscall` shows beforehand whether a game is one |
| `pci=noats` | off | belongs to the protection from devices: a card may otherwise send ready-made addresses past the IOMMU's check ([a mail on it](https://lkml.iu.edu/hypermail/linux/kernel/2303.0/00641.html)). Whether a graphics driver needs it was not found |
| `debugfs=off`, `bdev_allow_write_mounted=0`, `slab_debug=FZ`, `nosmt`, `lockdown=confidentiality` | off | left off: each breaks something that is needed, or costs too much for what it gives |

A list of settings such as `kernel-hardening-checker` counts 138 missing ones for this kernel. Most need another kernel or are only words for what is on already, and at least one is wrong: it looks for `RANDOM_KMALLOC_CACHES` by its old name.
