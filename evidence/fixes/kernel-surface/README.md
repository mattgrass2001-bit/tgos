# E-481: io_uring only for root, and the longest address randomization

2026-12-22, [D-222](../../../docs/decisions.md#d-222), for the version after 0.1.9. **Seen:** UNIT, and SDL3 in a cloud container. **In a VM:** @@VM@@ **On a PC: [UNTESTED].**

## Why io_uring

`io_uring` is a way to read, write and send without waiting: a program puts orders into memory that it shares with the kernel. Every program can use it, also inside a sandbox that allows the call.

- The kernel project published 26 records of flaws in its code in 2025 and 47 in 2026 ([list](io-uring-flaws.txt)). Not every one gives a program more rights, but the list names memory used after it was freed again and again.
- It also makes other flaws usable. The public program "PinTheft" (May 2026) turns a miscounted page of the module `rds` into a changed root program, with
  [io_uring's fixed buffers](https://www.openwall.com/lists/oss-security/2026/05/19/6). TGOS closes `rds` since E-478; the next one may come from a part that is open.
- [Google](https://security.googleblog.com/2023/06/learnings-from-kctf-vrps-42-linux.html) said in 2023 that 60 % of the programs that broke its test kernel used `io_uring`. It turned it off on ChromeOS and on
  its servers, and Android's apps cannot reach it. RHEL 9 ships with it off, [a report of 2026](https://red.anthropic.com/2026/cvd/findings/ANT-2026-PVD37V09) says.

`kernel.io_uring_disabled = 1` leaves it to programs with `CAP_SYS_ADMIN` and to one group of users (`kernel.io_uring_group`), so services of the system keep it. The value 2 would take it from them too.

## Who uses it

| Where | What was found | Without it |
|---|---|---|
| The image's base ([files that hold the word](base-files.txt)) | `libSDL3`, `libuv`, `libdex-1` (used by Bazaar), `libev`, MariaDB, `systemd-vmspawn`, `qemu-ga`, `stress-ng`; the others hold only the name, for example in a table of system calls or in the kernel's types for BPF | SDL3, libuv and libev: tried, below. libdex's source goes on with POSIX AIO. MariaDB's own help says `auto` "to select io_uring and fallback to aio". `systemd-vmspawn` asks its QEMU first. `qemu-ga` runs as root |
| Steam's client of 2026-10-21 (version 1792618285), 16 packages with 11,310 files ([result](steam-client.txt)) | only `libSDL3` 3.4.14 in the Steam runtime | as above |
| Containers of Podman | Podman's own filter does not allow the call | they ran without it before |
| Ghostty, a terminal that some install | since 1.2.0 it [chooses between io_uring and epoll](https://ghostty.org/docs/install/release-notes/1-2-0) | an older one does not start |

SDL3 is the library that games use for files, windows and controllers. The base's own `libSDL3` (3.4.22) read a file of 5,000,000 bytes rightly under every value, as root and as another user, and used the interface only
where it was allowed ([output](sdl3.txt), [program](tools/sdl-load.c)). `libuv` 1.52.1 does the same, and `libev` takes `epoll` in every case ([output](libuv-libev.txt), [program](tools/uv-ev.c)). All of it ran on the
container's kernel 6.18, not on the image's.

**Not known:** Proton and the games themselves. Valve gives Proton only to signed-in accounts, so its files were not read. A search found `io_uring` in Wine only in experiments outside the main line
([one](https://nine7nine.github.io/Wine-NSPA/io_uring-architecture.gen.html)), which go on without it. A program that calls the kernel by number and names the interface nowhere is not found this way.

## The longest address randomization

The kernel puts a program's libraries and memory at a random place, so that an attack has to guess. Its default draws from 2^28 places; `vm.mmap_rnd_bits = 32` draws from 2^32, the most that x86-64 allows. It costs no time.
[Ubuntu's kernels](https://lists.ubuntu.com/archives/kernel-team/2023-October/146337.html) have used the maximum since 2024. Programs built with the [address sanitizer of an old compiler](https://llbit.github.io/posts/2024-03-19-aslr-asan-problem.html)
crashed there at the start; these are test builds of developers. 32-bit programs keep the default, because the maximum could take 256 MB of the 4 GB that an old game has.

## What was looked at and left alone

- **Already on in the base's kernel 7.3.9** (its `config`): cleared memory for new objects, hardened and shuffled free lists, separate slab caches, checked lists and copies, a random offset of the kernel's stack, no `TIOCSTI`. `userfaultfd` and
  BPF are closed to programs without root by default.
- **`net.core.bpf_jit_harden=2`**: makes the packet filters that every program can load slower, for a small gain. It needs a measurement first.
- **`user.max_user_namespaces=0`**: would close the way to most flaws of nftables and traffic control, but Flatpak, Steam's own containers and the browsers' sandboxes need user namespaces.
- **`perf_event_paranoid=3`**: the mainline kernel does not know the value.
- **`proc_mem.force_override=ptrace`**: a program could no longer write to its own read-only memory through `/proc/self/mem`. Wine writes to other processes through that file; whether always as their tracer was not checked. Left for later.

## Tools

`tools/io-uring.py` counts the flaws and reads Steam's packages; nothing in them is run. `tests/test_closed_modules.py` holds the two settings, and the VM case `what-a-program-can-make-the-kernel-load` asks the kernel for a ring as a user and as root.
