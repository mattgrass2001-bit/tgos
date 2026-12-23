# E-481: io_uring only for root, and the longest address randomization

2026-12-22, [D-222](../../../docs/decisions.md#d-222), for the version after 0.1.9. **Seen:** UNIT, and SDL3 in a cloud container. **In a VM (VIRTUAL):** both settings, Steam's start and Windows programs in a Proton ([below](#in-a-vm)). **On a PC: [UNTESTED].**

## Why io_uring

`io_uring` is a way to read, write and send without waiting: a program puts orders into memory that it shares with the kernel. Every program can use it, also inside a sandbox that allows the call.

- The kernel project published 26 records of flaws in its code in 2025 and 47 in 2026 ([list](io-uring-flaws.txt)). Not every one gives a program more rights.
- It also makes other flaws usable. The public program "PinTheft" (May 2026) turns a miscounted page of the module `rds` into a changed root program, with
  [io_uring's fixed buffers](https://www.openwall.com/lists/oss-security/2026/05/19/6). TGOS closes `rds` since E-478; the next one may come from a part that is open.
- [Google](https://security.googleblog.com/2023/06/learnings-from-kctf-vrps-42-linux.html) said in 2023 that 60 % of the programs that broke its test kernel used `io_uring`. It turned it off on ChromeOS and on
  its servers, and Android's apps cannot reach it. RHEL 9 ships with it off, [a report of 2026](https://red.anthropic.com/2026/cvd/findings/ANT-2026-PVD37V09) says.

`kernel.io_uring_disabled = 1` leaves it to programs with `CAP_SYS_ADMIN` and to one group of users (`kernel.io_uring_group`). The value 2 would take it from them too. A service that runs as a user of its own, such as libvirt's `qemu`, loses it.

## Who uses it

| Where | What was found | Without it |
|---|---|---|
| The image's base ([files that hold the word](base-files.txt)) | `libSDL3`, `libuv`, `libdex-1` (used by Bazaar), `libev`, `libfuse3` (only with the option `-o io_uring`), `systemd-vmspawn`, `qemu-ga`, `stress-ng`; the others hold only the name, for example in a table of system calls or in the kernel's types for BPF | SDL3, libuv and libev: tried, below. libdex's source goes on with POSIX AIO. MariaDB names it in its help, but the base's build uses `libaio`. `systemd-vmspawn` asks its QEMU first. `qemu-ga` runs as root |
| Steam's client of 2026-10-21 (version 1792618285), 16 packages with 11,310 files ([result](steam-client.txt)) | only `libSDL3` 3.4.14 in the Steam runtime | as above |
| Containers | Podman's own filter refuses the call in an ordinary container. `distrobox` and `toolbox` make containers without that filter | programs in distrobox and toolbox had it and lose it, as they would outside |
| Virtual machines | QEMU's own loop goes on without it. A disk that is set to `io='io_uring'` does not. virt-manager and GNOME Boxes do not set that by themselves (read in their sources) | such a machine does not start and says so; `io='native'` or `'threads'` works |
| Wine 11.23 (its sources, 12,488 files) and Valve's public runtime "sniper" of 2026-12-09 (8,436 files), read by the reviewer | nothing in Wine; `libSDL3` 3.4.22 in the runtime | as above |
| Ghostty, a terminal that some install | since 1.2.0 it [chooses between io_uring and epoll](https://ghostty.org/docs/install/release-notes/1-2-0) | an older one does not start |

SDL3 is the library that games use for files, windows and controllers. The base's own `libSDL3` (3.4.22) read all 5,000,000 bytes of a file under every value, as root and as another user, and used the interface only
where it was allowed ([output](sdl3.txt), [program](tools/sdl-load.c)). `libuv` 1.52.1 asked for a file's size under every value, and it too used the interface only where it was allowed; `libev` takes `epoll` in every case ([output](libuv-libev.txt), [program](tools/uv-ev.c)). All of it ran on the
container's kernel 6.18, not on the image's.

**Not known:** Valve's own Proton, the games themselves, and what Flatpak, Lutris and Heroic download. Valve gives its Proton only to signed-in accounts, so its files were not read; the
one that `umu-run` fetches was tried ([below](#in-a-vm)). A search found `io_uring` in Wine only in experiments outside the main line
([one](https://nine7nine.github.io/Wine-NSPA/io_uring-architecture.gen.html)), which go on without it. A program that calls the kernel by number and names the interface nowhere is not found this way.

## The longest address randomization

The kernel puts a program's libraries and memory at a random place, so that an attack has to guess. Its default draws from 2^28 places; `vm.mmap_rnd_bits = 32` draws from 2^32, the most that x86-64 allows. Large files that the kernel maps in steps of 2 MB get less of it in both
cases, but also 16 times as much as before. No cost in speed is known; it was not measured here. Ubuntu [proposed the maximum in 2023](https://lists.ubuntu.com/archives/kernel-team/2023-October/146337.html) and has it since
its kernel 6.5.0-25, for 32-bit programs too. Programs built with the [address sanitizer of an old compiler](https://llbit.github.io/posts/2024-03-19-aslr-asan-problem.html)
crashed there at the start; these are test builds of developers. 32-bit programs keep the default, because the maximum could take 256 MB of the 4 GB that an old game has.

## In a VM

On images built from this change on the base with kernel 7.3.9 (2026-12-22, GitHub's machines, VIRTUAL).

- **The settings** ([output](../closed-modules/wider/vm/case-7.3.9.txt) of `what-a-program-can-make-the-kernel-load`). A user gets no ring ("not permitted"), root gets one, and a 64-bit program starts at one of 2^32 places. With the kernel's
  own values in `/etc/sysctl.d` the user gets a ring and the places are 2^28. After a restart without those files the image's values hold again.
- **Programs** ([output](vm/steam-and-proton-7.3.9.txt) of `steam-and-a-windows-program-start`; that image had 142 closed modules, those of D-223 and D-224 too). Steam's client opened its window,
  asked for an account, and still ran a minute later. `umu-run` fetched the Proton `UMU-Proton-11.0-2e` with Valve's runtime of 2026-12-09, and a 64-bit and a 32-bit Windows program each copied a file of 200 MB with it. Both copies were equal to the
  file. In Proton and its runtime `libSDL3` uses `io_uring`, and `libaudit` and `libseccomp` hold its name in their lists of system calls. The kernel wrote down every request for
  the interface, and nobody made one. No program was ended by the kernel.

No game was started, and nobody was signed in to Steam.

## What was looked at and left alone

- **Already on in the base's kernel 7.3.9** (its `config`): cleared memory for new objects, hardened and shuffled free lists, separate slab caches, checked lists and copies, a random offset of the kernel's stack, no `TIOCSTI`. BPF is closed to
  programs without root, and `userfaultfd` handles only their own faults.
- **`net.core.bpf_jit_harden=2`**: makes the packet filters that every program can load slower, for a small gain. It needs a measurement first. (Measured since: the value 1 is set, [E-548](../kernel-settings/README.md).)
- **`user.max_user_namespaces=0`**: would close the way to most flaws of nftables and traffic control, but Flatpak, Steam's own containers and the browsers' sandboxes need user namespaces.
- **`perf_event_paranoid=3`**: the mainline kernel does not know the value.
- **`proc_mem.force_override=ptrace`**: a program could no longer write to its own read-only memory through `/proc/self/mem`. Wine writes to other processes through that file; whether always as their tracer was not checked. Left for later. *(Answered in E-578 from the source, not run: Wine and Proton 11 first write in another way. Only when that is refused do they attach as the tracer and use this file, and when that write fails they write as the tracer directly.)*

## The independent review

A reviewer who had not seen the work read the two settings, the record and the VM case. It found no program of an ordinary gaming PC that breaks, and eight points. All were taken in:

| Point | What was wrong |
|---|---|
| 1 | The way back. The files said that an empty file in `/etc/sysctl.d` restores the kernel's value. dracut copies the image's `sysctl.d` into the initrd, which sets the value before `/etc` is there. The file must name the value. The same was wrong for the line disciplines of [D-221](../../../docs/decisions.md#d-221) |
| 2 | The VM case read `vm.mmap_rnd_bits` as a user, but only root may read it. The case's dry test had hidden that |
| 3, 4 | distrobox, toolbox and virtual machines were missing or described wrongly |
| 5 | MariaDB was named as a user of the interface |
| 6, 8 | Six sentences said more than was shown |
| 7 | The version of GCC's thread sanitizer |

## Tools

`tools/io-uring.py` counts the flaws and reads Steam's packages; nothing in them is run. `tests/test_closed_modules.py` holds the two settings, and the VM case `what-a-program-can-make-the-kernel-load` asks the kernel for a ring as a user and as root.
