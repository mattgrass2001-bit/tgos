# E-386: in General Mode too, a program reads the memory of its own programs only

2026-12-22, [D-244](../../../docs/decisions.md#d-244), [KI-213](../../../docs/known-issues.md), for the version after 0.1.10. **Seen:** @@LEVEL244@@. **On a PC in General Mode: [UNTESTED].**

## What was open

The kernel's module Yama decides which program may attach to which: read and write its memory, stop it, take its open files. With `kernel.yama.ptrace_scope = 0` every program may do that to every other program of the same person. With 1 it may do it to programs that it started
itself, and to one that names it. The kernel's default is 1. Fedora's package `elfutils-default-yama-scope`, which Bazzite has, sets 0 for the sake of debuggers.

Protected Gaming Mode sets 1 on its measured command line since its first version ([D-006](../../../docs/decisions.md#d-006)). General Mode had 0. So there any program of the person, for example a mod's helper or a game from an unknown source, could read what the browser holds in memory, or
write into it.

## What it is now

`/usr/lib/sysctl.d/60-tgos-attach.conf` sets 1 in every mode. It comes after `10-default-yama-scope.conf` in the order of names.

**What it does not do.** A program can still read the files of the same person, the browser's folder among them, and can change what the person starts next. A sandbox (Flatpak) is the answer to that. This setting takes away the way that leaves no file behind and needs no restart of
the other program.

## Who attaches

A search of the base's programs and libraries for the calls behind it (`ptrace`, `process_vm_readv`, `process_vm_writev`, `pidfd_getfd`), by what each file imports:

| File | What for | With 1 |
|---|---|---|
| `gdb`, `pldd`, `peekfd`, `eu-stackprof`, `criu`, `libdw`, `libunwind-ptrace`, Python's `_remote_debugging` | debuggers and tools that look into a running program | their own programs, or with `sudo` |
| `lsfd`, `lsns`, `nsenter` | lists of open files and namespaces | show less of other programs, or ask for `sudo` |
| `stress-ng` | a test program | attaches to its own programs |
| Go and Rust programs such as `podman`, `tailscale`, `cardwired`, `scx_*`, and `libseccomp` | hold the names only, in tables of system calls | as before |

Not found this way: what Steam, Flatpak and Lutris download. Wine reads and writes the memory of its Windows programs through its server, which they name. It works with 1 and not with 2 ([test](../../M7/compat/ptrace-scope-wine-xproc-ab.txt), VIRTUAL). Everything that was played or tried in
Protected Gaming Mode so far ran with 1, on the owner's PC too (PHYSICAL: Fortnite, [E-122](../../../DEVELOPMENT.md)).

What a person may notice: a debugger (`gdb -p`, "attach" in an editor) and programs that change a running game's memory need `sudo` in General Mode, as in Protected Gaming Mode.

## In a VM

@@VM386@@

## The independent review

@@REVIEW386@@
