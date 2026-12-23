# E-386: in General Mode too, a program attaches only to programs that it started

2026-12-22, [D-244](../../../docs/decisions.md#d-244), [KI-213](../../../docs/known-issues.md), for the version after 0.1.10. **Seen:** VIRTUAL: 14 of 14 checks. **On a PC in General Mode: [UNTESTED].**

## What was open

The kernel's module Yama decides which program may attach to which: read and write its memory, follow its steps, copy its open files with `pidfd_getfd`. With `kernel.yama.ptrace_scope = 0` every program may do that to the other programs of the same person. With 1 it may do it to programs that
it started itself, and to one that names it.

1 is the kernel's default, and [Fedora's since Fedora 45](https://fedoraproject.org/wiki/Changes/Restrict_ptrace_by_default). But Fedora's package `yama-ptrace-enable` sets 0 for the sake of debuggers. `elfutils` recommends it, and so it came into Bazzite.

Protected Gaming Mode has 1 on its measured command line, in force since 0.1.1 ([D-006](../../../docs/decisions.md#d-006), E-029). General Mode had 0. So there any program of the person, for example a mod's helper or a game from an unknown source, could read what the browser holds in memory, or
write into it.

## What it is now

- `/usr/lib/sysctl.d/60-tgos-attach.conf` sets 1 in every mode. It comes after `10-default-yama-scope.conf` in the order of names.
- `image/build/sysctl-check.py` stops the build when a file of the base sets one of TGOS's kernel settings again after TGOS's own file.
- The PC owner's file of the same name in `/etc/sysctl.d` counts in General Mode only. TuneD reads the files in `/etc/sysctl.d` again when it goes to Performance or Power Saver, and it does not know the `-` with which `tgos-protected-sysctl` wrote the measured values down.
  So the PC owner's 0 would have come back in Protected Gaming Mode, and PM-2 would have failed. The unit writes each value in both ways now.

**What it does not do.** A program can still read the files of the same person, the browser's folder among them, and change what the person starts next. It can also stop or end another program, and see its environment and open files in `/proc`, for which the kernel asks for less. A sandbox
(Flatpak) is the answer to that. This setting takes away the way that leaves no file behind and needs no restart of the other program.

## Who attaches

A search of the base's programs and libraries for the calls behind it (`ptrace`, `process_vm_readv`, `process_vm_writev`, `pidfd_getfd`), by what each file imports:

| File | With 1 |
|---|---|
| `gdb`, `pldd`, `peekfd`, `eu-stackprof`, `criu`, Python's `_remote_debugging` and the libraries `libdw` and `libunwind-ptrace`: debuggers and tools that look into a running program | their own programs, or with `sudo` |
| `lsfd`, `lsns`, `nsenter`: lists of open files and namespaces | show less of programs that they did not start, or fail there |
| `stress-ng`, a test program; `eu-strip`, `eu-nm` and others of `elfutils`; `libpython3.15` | import the calls; they work on files or on their own programs |
| Go and Rust programs such as `podman`, `tailscale`, `cardwired`, `scx_*`, and `libseccomp` | hold the names only, in tables of system calls |

What people install themselves, found by the reviewer in the programs' sources or help:

| Program | What it does | Without 0 |
|---|---|---|
| LibreSplit (automatic splits for speedruns), tosu (an overlay for osu!), Dolphin Memory Engine | read a running game's memory; the last changes it, too | they do not find the game. The last two tell their users to give the program the right `cap_sys_ptrace` |
| Mumble's positional audio | reads the game for where the player stands | the voice comes from no direction |
| `winetricks dotnet30` | warns when the value is not 0, because of an old fault of Wine | the warning; whether the fault is still there was not tried |

The PC owner's file brings all of them back in General Mode. In Protected Gaming Mode they had the same limits before.

Wine reads and writes the memory of its Windows programs through its server, which they name. It works with 1 and not with 2 ([test](../../M7/compat/ptrace-scope-wine-xproc-ab.txt), VIRTUAL). Everything that was played or tried in Protected Gaming Mode since 0.1.1 ran with 1, on the development PC too
(PHYSICAL: Fortnite, [E-122](../../../DEVELOPMENT.md)).

## In a VM

The case `programs-that-read-each-other` of `lab/edge-cases.py` (VIRTUAL, on GitHub's machines, 2026-12-22). One program keeps a word in its memory, and another program of the same person, which did not start it, opens `/proc/PID/mem`:

| | This change on the base of 0.1.10 ([output](vm/new-base.txt), 14 of 14) | 0.1.8 ([output](vm/0.1.8.txt), 1 of 11 failed) |
|---|---|---|
| Protected Gaming Mode | value 1, refused | value 1, refused |
| General Mode | value 1, refused | **value 0, it reads** |
| General Mode, root | it reads | it reads |
| General Mode, `gdb` on a program that it starts itself | works | works |
| General Mode with the PC owner's 0 in `/etc/sysctl.d` | value 0, it reads | the same |
| Protected Gaming Mode with the PC owner's 0 | value 1, refused | value 1, refused |
| The same after TuneD went to Performance and read the PC owner's file again | value 1, refused | not asked: this step came with the review, after the run on 0.1.8 |

Not shown: a PC, a real browser as the program that is read, the programs of the tables above, and TuneD's profile Power Saver.

## The independent review

An independent reviewer checked the change on 2026-12-22, by reading, with the unit tests and with faults planted in a copy. The first VM had not ended by then. What it found, and what changed:

- The PC owner's file would have lowered the value in Protected Gaming Mode as well, through TuneD. Repaired as above, with a test on a model of TuneD, and the VM case goes to Performance.
- The package had its old name here, and Fedora's default was given as 0.
- Four programs that read a running game, and the warning of `winetricks`, were missing.
- The sentences said that a program reads "its own programs only". Signals, `/proc` and crash dumps are other ways, and Yama does not close them.
- "Since its first version" was wrong: 0.1.0 measured 1 and ran with 0.
- Nothing stopped a later file of the base from setting 0 again. `sysctl-check.py` does now.
- Three faults in the VM case went unnoticed by its tests. The stand-in now also has a PC on which the value and the memory do not agree, and one on which the PC owner's file wins.
