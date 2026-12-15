# E-226: the installer puts Windows' time back into the clock chip after an installation that stopped (KI-51)

Level: **UNIT**. Seen only with the stand-ins of `tests/test_installer.py`. Anaconda's error path has not run with this section
(**[UNTESTED]** in a VM).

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
   with Windows is Windows' local time taken for UTC. Without Windows, Anaconda's UTC is right.
2. If the clock section has run (Anaconda has opened its log `/mnt/sysroot/root/tgos-ks-clock.log`), or this section has run
   (`/run/tgos-clock-onerror-ran`), it writes nothing. Found while testing: run a second time, without chronyd, the code can take a
   clock that came from the network for one that nobody knows and write UTC over the right local time (a chip that was in UTC
   already when the installer started).
3. It notes its own run.

Its log is `/tmp/tgos-ks-clock-onerror.log` in the installer. Like the clock section, it never ends with an error.

## Tests and planted faults

- 9 new tests (with their cases) in `tests/test_installer.py`: an installation that stopped after Anaconda's step, with and without
  the network time; an error before Anaconda's step or Quit; no Windows; an error after the clock section; a second run; a chip that
  cannot be set; the section's options and its code equal to the clock section's. All 9 fail on the old `clock.ks`
  ([old-code.txt](old-code.txt)). Three of them (before Anaconda's step, no Windows, after the clock section) fail there only because
  the old code says nothing: it wrote nothing in those cases either.
- 15 planted faults, every one caught ([mutants.txt](mutants.txt), harness [mutants.py](mutants.py)).
- The whole suite passed (see the pull request).

## What the lab can run (VIRTUAL)

`lab/beside-windows-test.sh` already appends lab sections to the ISO's kickstart, among them an `%onerror` that powers the VM off.
TGOS's `%onerror` comes earlier in the file, so it runs first. Two cases:

- **An error after Anaconda's step:** in the lab copy of the kickstart, put `%post --erroronfail` / `exit 1` / `%end` right before
  the line `%post --nochroot --log=/mnt/sysroot/root/tgos-ks-clock.log`, and let the lab's `%onerror` print
  `/tmp/tgos-ks-clock-onerror.log`, `cat /sys/class/rtc/rtc0/{date,time}` and `date -u` to the serial console. Expected: "the chip
  says ... now, as the new system expects it", and the chip about the zone's offset away from `date -u` when the VM's zone is not UTC.
- **An error before Anaconda's step:** `%pre --erroronfail` / `exit 1` / `%end` at the end of the kickstart. Expected: "the new system
  does not take the clock chip for local time: the chip is left as it is", and no `hwclock` in `/tmp/program.log`.

## Not shown

- Anaconda's real error path with this section, Quit in the graphical installer, and a real clock chip (**[UNTESTED]**).
- A failure inside `ConfigureTimezoneTask`, after Anaconda's step and before `/etc/adjtime` says `LOCAL`: then this section writes
  nothing and the chip keeps UTC (THEORETICAL; one file write).
- No independent review yet (see the pull request).
