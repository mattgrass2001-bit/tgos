# E-226: the installer puts Windows' time back into the clock chip after an installation that stopped (KI-51)

Level: **UNIT**. Seen only with the stand-ins of `tests/test_installer.py`. Anaconda's error path has not run with this section
(**[UNTESTED]** in a VM). *Later, 2026-12-15:* both lab cases ran once in a VM (E-206, VIRTUAL, [record](vm-e206/README.md)): an error
after Anaconda's clock step put local time into the chip, and after an error before it the section wrote nothing (its own line). Both
in the unattended ISO's non-interactive text mode.

## The gap

Anaconda 45.30 writes the clock chip in its own step (`ConfigureHardwareClockTask`, `hwclock --systohc --local`). Its own system has
no time zone, so that step writes UTC. Then it writes `LOCAL` into the new system's `/etc/adjtime` (`ConfigureTimezoneTask`, right
after, `pyanaconda/modules/timezone/timezone.py:254-266`). TGOS's clock section (`image/installer/clock.ks`, `%post --nochroot`)
writes the chip again, in local time, much later. An installation that stops in between left UTC in the chip of a PC with Windows,
and Windows showed a wrong time (KI-51, THEORETICAL, installer prover F3).

## The change

`clock.ks` gets an `%onerror` section. Anaconda runs `%onerror` outside the new system after a fatal error and when somebody quits
the installer (45.30: `pyanaconda/exception.py:240-253` `_run_kickstart_scripts`; `pyanaconda/core/util.py:629-647` `ipmi_abort`,
called by the graphical Quit at `pyanaconda/ui/gui/__init__.py:900`; `pyanaconda/modules/runtime/scripts/runtime.py`: every script
type but `%post` runs with the root `/`). pykickstart's `%onerror` takes `--log`, `--interpreter` and `--erroronfail`, and no
`--nochroot` (`pykickstart/sections.py`, `OnErrorScriptSection`).

The section runs the clock section's code, line for line (a test compares them), after three lines:

1. If the new system's `/etc/adjtime` does not say `LOCAL`, it writes nothing. Before Anaconda's step (an early error, or Quit) nobody
   has written the chip: TGOS's `%pre` keeps the kernel out of it. Written then, it would get the installer's clock, which on a PC
   with Windows is Windows' local time taken for UTC. When Anaconda chose UTC (it found no Windows), its UTC is right. This takes the
   image to bring no `/etc/adjtime` of its own: TGOS's files have none; the Bazzite base was not checked (review F1). The lab's
   automatic installation says `LOCAL` itself (`timezone Europe/Berlin` without `--utc`; Anaconda looks for no Windows there), so
   there the section writes local time, as the clock section does (review F2).
2. If the clock section has run (Anaconda has opened its log `/mnt/sysroot/root/tgos-ks-clock.log`), or this section has run
   (`/run/tgos-clock-onerror-ran`), it writes nothing. Found while testing: run a second time, without chronyd, the code can take a
   clock that came from the network for one that nobody knows and write UTC over the right local time (a chip that was in UTC
   already when the installer started).
3. It notes its own run.

Its log is `/tmp/tgos-ks-clock-onerror.log` in the installer. Like the clock section, it never ends with an error.

## Tests and planted faults

- 7 new tests, 13 cases, in `tests/test_installer.py`: an installation that stopped after Anaconda's step, with and without the
  network time, in both installers; an error before Anaconda's step or Quit; no Windows; an error after the clock section; a second
  run; a chip that cannot be set; the section's options and its code equal to the clock section's; and pykickstart's reading of the
  whole kickstart (outside the new system, never fatal; skipped where pykickstart is not installed, as in the cloud and CI). All 13
  cases fail on the old `clock.ks` ([old-code.txt](old-code.txt)). Three of them (before Anaconda's step, no Windows, after the clock
  section) fail there only because the old code says nothing: it wrote nothing in those cases either.
- 15 planted faults, every one caught ([mutants.txt](mutants.txt), harness [mutants.py](mutants.py)), with pykickstart absent.

## The review

An independent review (Sonnet) said "ready", with 5 low findings ([review.md](review.md)). It checked the claims about Anaconda
45.30 and pykickstart in their sources, parsed both kickstarts with pykickstart, walked each path, and planted faults of its own.

| Finding | Answer |
|---|---|
| F1 the check takes `LOCAL` in `/etc/adjtime` for proof that Anaconda's step ran; an image's own `adjtime` would break that | Written down in `clock.ks` and above. Not hardened with a file time: chronyd can step the clock back after the `%pre`, which would make Anaconda's file look older |
| F2 "without Windows UTC is right" holds for the interactive installer only | Reworded; the test of a stopped installation runs on both installers |
| F3 `old-code.txt` named a test that was renamed, and another base | Made again on 723e853 |
| F4 no test parses the kickstart with pykickstart | Added, skipped where pykickstart is missing; it passed with pykickstart 3.78 |
| F5 an old `tgos-ks-clock.log` kept from an earlier installation would skip a needed write | Named under "Not shown"; the chip then keeps UTC, as before this change |

## What the lab can run (VIRTUAL)

`lab/beside-windows-test.sh` already appends lab sections to the ISO's kickstart, among them an `%onerror` that powers the VM off.
TGOS's `%onerror` comes earlier in the file, so it runs first. Two cases:

- **An error after Anaconda's step:** in the lab copy of the kickstart, put `%post --erroronfail` / `exit 1` / `%end` right before
  the line `%post --nochroot --log=/mnt/sysroot/root/tgos-ks-clock.log`, and let the lab's `%onerror` print
  `/tmp/tgos-ks-clock-onerror.log`, `cat /sys/class/rtc/rtc0/{date,time}` and `date -u` to the serial console. Expected: "the chip
  says ... now, as the new system expects it", and the chip about the zone's offset away from `date -u` when the VM's zone is not UTC.
- **An error before Anaconda's step:** `%pre --erroronfail` / `exit 1` / `%end` at the end of the kickstart. Expected: "the new system
  does not take the clock chip for local time: the chip is left as it is", and no `hwclock` in `/tmp/program.log`.
  *Later (E-206):* a failing `%pre` runs no `%onerror` at all in 45.30: it ends Anaconda before its error handler exists (read in the
  sources, THEORETICAL). The lab case used `%pre-install` instead. `/tmp/program.log` cannot tell the cases apart: Anaconda's own
  write of the chip is not logged there ([record](vm-e206/README.md)).

## Not shown

- Quit in the graphical installer, a failing `%pre`, and a real clock chip (**[UNTESTED]**). Anaconda's error path after a failing
  `%post` and `%pre-install` in non-interactive text mode: seen in a VM (E-206, VIRTUAL). The same in the graphical installer of the
  interactive ISO, and a chip on local time when the installer starts: not run.
- A failure inside `ConfigureTimezoneTask`, after Anaconda's step and before `/etc/adjtime` says `LOCAL`: then this section writes
  nothing and the chip keeps UTC (THEORETICAL; one file write).
- An earlier installation's `/root/tgos-ks-clock.log` on a kept `/var` (review F5): the section would then write nothing, and the chip
  keeps UTC, as without this change.
