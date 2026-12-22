# KI-77 on the development PC: core dumps, memory pressure and the DualSense touchpad, 2026-12-16 (E-117, E-118, E-119)

KI-77 holds three points of E-112 that no one had looked at on a PC. This folder is what was seen on the development PC
(TGOS 0.1.7, Protected Gaming Mode, Radeon RX 9070 XT, 30.8 GiB of RAM) on 2026-12-16, without root unless said, plus what three
researchers found in public sources ([research.md](research.md); each claim was checked by a skeptic).

| Point | Level | In one line |
|---|---|---|
| (a) core dumps, E-117 | **PHYSICAL**: one real game crash read from the journal, and a test with a made-up crashing program | Steam games run with no core size limit. A real game's core was 1.86 GiB and took 3.4 s. A 3 GiB test core took about 4.3 s whole and 2.6 s cut at 2 GiB; the cut cores had no usable stack trace. A running Vulkan program did not stutter in either case. Windows games under Proton usually leave no core at all (source reading, not tested). |
| (b) memory pressure, E-118 | **PHYSICAL** reading of the settings; nothing run | `systemd-oomd` acts only on a slice whose full memory stall stays above 80 % for 20 s, and then kills one app's scope below it. Nothing kills on swap use. zram is 15.4 GiB. No OOM kill of any kind is in the journal since 2026-12-10. A test that runs out of memory was not made: the owner's 8 GB rule forbids it, and oomd would choose among his own apps. |
| (c) the DualSense touchpad, E-119 | **PHYSICAL** reading of the installed program; no controller | `ds-inhibit` switches off a PlayStation touchpad's kernel input device only while a process named `steam` holds the controller open; then the desktop and every program that reads it through the kernel get nothing from it. With Steam closed it is never switched off. No PlayStation controller was connected to this PC since 2026-12-10 (journal). |

**An incident during the test (a).** systemd-coredump keeps about 4 GiB of cores (plus the newest one) and deletes the
oldest first (systemd v262.1, `coredump-vacuum.c`). The test's cores pushed eight older cores out
([coredump-vacuum.txt](core-dumps/coredump-vacuum.txt)). Six were the owner's: three of a desktop app, one of a browser,
Xwayland's crash of 2026-12-14 (KI-82) and last night's Civilization VI crash. Two were the test's own: a trial crash of
0.25 GiB made by hand 26 s before the first run, and the first `full` run's core. The six journal entries, with their stack
traces, are still there. The test did not check that limit first. The owner was told. The remaining test cores were then
deleted with `sudo rm`, one by one by process id. [run-crash-test.sh](core-dumps/run-crash-test.sh) now refuses to start while
the store holds any core; that check was added after the run.

## (a) Core dumps (E-117)

### A real crash: Civilization VI, 2026-12-15

The native Linux build of Civilization VI, started by Steam, crashed with SIGSEGV at 23:09:43 local time. From the journal
([civ6-crash.txt](core-dumps/civ6-crash.txt)):

- `COREDUMP_RLIMIT=18446744073709551615`, which means the game ran with **no core size limit**. E-112 had not checked this
  for Steam games.
- The process held 4.6 GiB of address space and 1.56 GiB of memory (VmRSS). Its core was 2,001,707,008 bytes
  (**1.86 GiB**) unpacked and 389 MiB on disk, with zstd at 4.9:1. It was measured with `zstd -dc | wc -c` before the core
  was removed.
- systemd-coredump took **3.36 s** (wall clock): 3.20 s of CPU time and a memory peak of 2.1 GiB. systemd 262 first copies the
  whole core into a temporary file and then compresses it into a second one, so that peak is probably mostly the page cache of
  those files; this was not checked.
- With D-052's limit (2 GiB) this core would have been kept whole: 1.86 GiB is less than 2 GiB.

### A test: a 3 GiB program that crashes while vkcube runs

**Method.** [run-crash-test.sh](core-dumps/run-crash-test.sh) ran `bench/gameperf.py` with vkcube as in E-128:
- immediate presentation, MangoHud's limiter at 240 fps, the 8 GB cap, no monitor connected;
- every DP and HDMI connector read `disconnected`, and KWin had seen no input for a minute before the run;
- Steam was running. Whether a lab VM was running was not checked; the 1-minute load before the runs was 0.6 to 2.6.

In each run, [crash-hog.py](core-dumps/crash-hog.py) started 12 s after vkcube. It wrote 3 GiB of memory (about 1.2 s), made so
that it compresses about 5:1 like the real core above, and then called `abort()`, about 13.5 s after the start and 8.5 s into the
log of 30 s. There were three variants, 5 rounds each,
alternating, from 13:31 to 13:41 UTC:

- `none`: no crash.
- `full`: the whole core. The 0.1.7 PC has no core limit file, so systemd copies up to 32 GiB.
- `cut`: the program set its own `RLIMIT_CORE` to 2 GiB first. systemd copies at most
  `MIN(RLIMIT_CORE, MAX(ProcessSizeMax, ExternalSizeMax))`, so this cuts the core as D-052's file on `dev` would. The file
  itself is not on this PC.

**What systemd-coredump did** ([dumps.md](core-dumps/dumps.md), read from the journal by
[collect-dumps.py](core-dumps/collect-dumps.py)):

| | full (5 crashes) | cut at 2 GiB (5 crashes) |
|---|---|---|
| core unpacked | 3.07 GiB | 2.00 GiB, marked `COREDUMP_TRUNCATED=1` |
| on disk (zstd) | 618 MiB | 403 MiB |
| time from the kernel's hand-off to "dumped core" | 3.77 to 5.16 s (mean 4.31) | 2.45 to 2.89 s (mean 2.57) |
| systemd-coredump's CPU time | 3.6 to 4.9 s | 2.3 to 2.8 s |
| its memory peak (first crash of each kind lower) | 950 MiB to 3.6 GiB | 1.9 to 2.4 GiB |
| frames in the journal's stack trace | 17 | 1, `n/a`: no usable stack |

**vkcube during the dump:** no hitch in any of the 15 runs. The slowest frame was 4.45 to 6.5 ms.
[compare-none-full.md](core-dumps/compare-none-full.md) and [compare-full-cut.md](core-dumps/compare-full-cut.md) both say
**no difference found** on every headline metric. The largest change was the 1 % low, +0.5 % with p 0.032, below the rule's
guard. So on this PC, a dump of 3 GiB did not hold up a program that draws 240 frames a second. The PC has 24 CPU threads and
an NVMe drive; per dump systemd-coredump used about one thread and wrote about 3 GiB to a temporary file and 0.6 GiB compressed
(how much of it reached the disk before the file was deleted was not measured). On a smaller PC, or for a bigger core, it may
not leave that much room; that was not tested. The desktop itself was not watched (no monitor).

The cut cores show D-052's cost on a PC too: each journal entry of a cut core has a stack trace of one frame, `n/a`, where the
whole cores have 17 ([dumps.md](core-dumps/dumps.md)).

### What the research adds ([research.md](research.md), first part)

This is source reading of Wine 9.0 and 10.0 and of Valve's Proton 9 and 10, not tested.

- A crash in a Windows game's own code under Wine or Proton normally leaves **no Linux core**. Wine catches the signal and
  turns it into a Windows exception. Unless the game handles it, the process ends with `_exit()` and the exception's code
  as its status. abort() in Wine's C runtime ends with status 3.
- A crash in native code that Wine calls (Mesa, the Vulkan driver) on a thread that Wine created is turned into an error
  return the same way.
- A core is written when the crash happens on a thread that Wine did not make, such as a driver's own worker thread. Wine's
  handler faults again there, and the kernel kills the process. Proton issue #10343 (2026-11) shows such a core of
  `wine64-preloader`.
- Neither the Proton script nor Wine changes `RLIMIT_CORE`. pressure-vessel's source could not be read.

So the "game under Proton could hold far more than 2 GiB" of item 14 mostly does not reach systemd-coredump at all. Native
games, like Civilization VI, do.

### Not shown

- That D-052's limit removes the freeze of the Fedora thread, or whether that freeze happens on this PC at all: a running
  Vulkan program did not stall, but the desktop was not watched.
- A core over 4 GiB, a PC with less memory, a spinning disk, a monitor connected, or a real game running during a dump.
- That the 2 GiB file on `dev` behaves as the test's per-process limit does. By the source (E-112) it should; it was not
  booted here.

## (b) Memory pressure (E-118)

Read on the PC ([settings.txt](memory/settings.txt)); nothing was changed.

- **systemd-oomd** is active, with Fedora's `systemd-oomd-defaults` 262.1. It watches `system.slice` and every slice of the
  user manager (`app.slice`, `background.slice`, and so on). It acts when the slice's full memory stall stays above **80 %**
  for **20 s**. The 60 % default of `oomd.conf` is overridden for these slices.
- **No unit has `ManagedOOMSwap=kill`.** By the research, Fedora removed the swap rule in 2022 because it killed GNOME on small
  swap. It moved the pressure limit from 50 % to 80 % in 2023 because users found oomd too eager. Fedora 46's rawhide
  package puts a swap rule back on the user's `app.slice` (262.2-7.fc46, 2026-11). That is not in Fedora 45.
- **How oomd picks** (research, systemd v262 source): only if memory was reclaimed in the slice in the last 30 s, it picks among
  the leaf cgroups below the slice under pressure, so one app's scope, leaving out a unit marked `omit` and putting one marked
  `avoid` last. It chooses the one whose memory is being reclaimed fastest (pgscan), then the biggest, and kills it whole, at
  most once every 15 s.
- **zram:** 15.4 GiB of zstd swap. Bazzite's `/etc/systemd/zram-generator.conf` says `min(ram / 2, 16384)`; Fedora's own
  file, which is overridden, says `min(ram, 8192)`. There is no other swap. `vm.swappiness` is 10, from the active tuned
  profile `throughput-performance-bazzite`. `dmemcg-booster` runs in both its system and its user service.
- **History:** no kill by systemd-oomd and no kernel OOM kill in the journal, which holds 10 boots since 2026-12-10. At the
  time of reading, 8.6 GiB was in zram, and the PSI line showed no memory stall over the last 10 s and 0.11 % over 5
  minutes. An hour earlier, a reading that was not kept had shown a full stall of about 2.4 % (avg10).

**Why no test was run.** A freeze at full memory needs all 30.8 GiB of RAM and most of the 15.4 GiB of zram used. The owner's
standing rule keeps work on this PC under 8 GB. A smaller test inside one scope would still add its stall to `app.slice`'s.
If `app.slice` passed 80 % for 20 s, oomd would choose among all its apps: Steam, the browser, the owner's other programs. The
owner's programs must not be stopped. So the values were read, and a choice of other values is still open (KI-77 b).

## (c) The DualSense touchpad (E-119)

Read on the PC ([facts.txt](ds-inhibit/facts.txt)). The installed program is `ds-inhibit-0.0.git.7588.352f6387.dirty.3od9c2-2`,
a Python script of 173 lines, BSD-2-Clause, by Valve. By the research it is upstream `ec968e76`, v0.1.1 with a fixed first
line.

**What it does, by its source:**
- It watches `/dev/hidraw*`.
- For a node whose HID driver is `sony` or `playstation`, it finds the node's input devices that have a mouse handler: the
  touchpad.
- Each time a process opens or closes the node, it looks at which processes hold it open. If one of them is named exactly
  `steam`, it writes `1` to each such device's `inhibited` file in sysfs; otherwise `0`.
- An inhibited input device sends its events to no input handler of the kernel (Documentation/input/input-programming.rst): not
  to libinput and so not to the desktop pointer, not to a game that reads `/dev/input/event*`, not to `/dev/input/mice`. The
  controller's `/dev/hidraw` node is not touched: Steam, and a game that reads the controller that way (SDL's HIDAPI), still get
  the touchpad.
- A failure mode, by reading only: if a process ends while the script walks `/proc`, `os.listdir` or `open` raises an error that
  ends the service, and the unit has no `Restart=`. Then nothing is switched off until the next boot. Not seen in the journal.

**So:**
- While Steam runs and holds the controller, the touchpad's kernel device is off for every program, whoever started the game:
  Steam, Lutris, Heroic or a terminal. Steam itself may still turn the touchpad into a mouse through its own controller
  settings; that is Steam's choice, not the kernel's, and was not checked.
- With Steam closed, it is never off. Then the touchpad moves the desktop pointer and acts as a mouse in a game. The forum post
  of 2024 describes that.
- The research found no newer upstream version that changes this. Valve's Rust port in `steamos-manager` has the same rule.
  There is no upstream issue about games started without Steam.

**On this PC:** the service is enabled and running. Its journal holds only start and stop lines over 10 boots, so no PlayStation
controller was connected since 2026-12-10. None is bound now, so nothing could be tried with a device.

**Not shown:** that Steam opens a DualSense's node in every case while it runs. The research found no source that says when
Steam opens or closes it. The touchpad itself was not seen.

## Files

| File | What it is |
|---|---|
| [core-dumps/](core-dumps/) | `crash-hog.py`, `vkcube-with-crash.sh`, `run-crash-test.sh` (the test; its guard added afterwards), `collect-dumps.py` and `dumps.md` (what systemd-coredump did, the stack traces, the trial crash), the three gameperf groups `none/`, `full/`, `cut/` with the raw logs in `raw-logs.tar.xz` (owner and group 0 in its headers), `compare-*.md` and `.json`, `run-output.txt`, `civ6-crash.txt` (the real crash), `coredump-vacuum.txt` (the 4 GiB limit and what it removed) |
| [memory/settings.txt](memory/settings.txt) | oomd, zram, swap, sysctl, PSI, the journal's OOM history |
| [ds-inhibit/facts.txt](ds-inhibit/facts.txt) | The package, the script's checksum and key lines, the unit, the journal |
| [research.md](research.md) | The three research answers, every claim with its source, and what could not be found |

Host name, boot and machine ids, home paths, the owner's account name, the names of his other programs and devices, and an
upstream author's e-mail address are replaced. `tools/redact.py` was run on this folder.

## Review

Two reviewers who did not write this change checked it, each finding checked by a skeptic: one against the journal and the raw
data (and privacy), one for the method, the scripts and the claims against systemd's, Wine's and the kernel's sources. 22
findings were confirmed and 1 was unclear (some were found by both); all were acted on. The main ones: the incident's count (eight cores, six of them the
owner's, and a trial crash that was not recorded), 10 boots and not 11, 4.9:1 and not 5.1:1, binary units, that an inhibited
touchpad is cut off only from the kernel's input handlers (Steam and hidraw readers still get it), that systemd-coredump writes
the whole core to a temporary file first, that the cut cores lost their stack traces, the missing guard in the test script, and
that the evidence weakens D-052's reason rather than supports it.
