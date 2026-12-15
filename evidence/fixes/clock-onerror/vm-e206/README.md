# E-206: the clock section's `%onerror` in a lab VM (KI-51, E-226, VIRTUAL)

The two lab cases that E-226's record names ([record](../README.md#what-the-lab-can-run-virtual)), each run once on 2026-12-15 in a
new lab VM `clock-onerror`, with `lab/beside-windows-test.sh`. Level: **VIRTUAL**, one run per case. **RESULT: PASS, 11 checks**
([e206.log](e206.log)).

## The setup

- **The installer:** an unattended LAB ISO built from `dev` at e4595a8, which holds PR 119 (E-226), by `lab/image-iso.sh
  --iso-unattended` ([e206-build.sh](e206-build.sh), [e206-build.log](e206-build.log), [iso-artifacts.txt](iso-artifacts.txt)):
  image `f618923e2c89...`, ISO sha256 `25786998dcd7...`, Anaconda 45.30. The ISO's kickstart has the clock section's `%onerror`
  at line 117, after its `%post` at line 73.
- **The disk:** `beside-windows-test.sh ... clean`: an EFI partition, Microsoft's reserved partition, NTFS "Windows", 100 GB free, a
  recovery partition. The EFI partition was made by [e206.sh](e206.sh): a test file where Windows' boot loader would be, no Microsoft
  software. The installer keeps all partitions and installs into the free space.
- **The clock:** the lab's kickstart says `timezone Europe/Berlin` (UTC+1 in December) without `--utc`, so Anaconda writes `LOCAL`
  into the new system's `/etc/adjtime`. QEMU starts the VM's chip on UTC (no `-rtc` option).
- **What prints the result:** both cases add a `%onerror` to the kickstart, after TGOS's (file order) and before the lab's own,
  which powers the VM off. It prints to the serial console: the section's log `/tmp/tgos-ks-clock-onerror.log`, the chip and
  `date -u` read together, the new system's `/etc/adjtime` and zone, which marks exist, and the hwclock lines of `/tmp/program.log`.

The script was reviewed before its first run ([review-script.md](review-script.md)). The review found three real points, and all
three were changed before the run. The main one: in Anaconda 45.30 a failing `%pre` ends Anaconda before its error handler exists,
so **no `%onerror` runs at all**. That is read in the sources (`pyanaconda/kickstart.py`, `AnacondaKSScript.run`; `bin/anaconda`:
the `%pre` scripts run before the display and the exception handler are set up), not run (THEORETICAL). It is harmless for the
chip, because nobody has written it at that point. So case B fails in `%pre-install` instead. That section runs after the disks
are set up and before the payload and Anaconda's clock step, and it fails the same way as a `%post`.

## Case A: an error after Anaconda's clock step

`%post --erroronfail` / `echo E206-INJECTED-FAILURE-A` / `exit 1` / `%end`, right before the clock section's `%post`, in a copy of
the ISO. The installer ran for 1191 s and stopped at that section. Its mark is in the script logs, and the clock section's log
`/mnt/sysroot/root/tgos-ks-clock.log` does not exist. The block from the serial console ([caseA-serial.txt](caseA-serial.txt)):

```
TGOS: the new system takes the clock chip for LOCAL, its time zone is Europe/Berlin
TGOS: now the installer's clock says 2026-12-15 23:52:40 UTC and the chip says 2026-12-15 23:52:40
Leap status     : Normal
TGOS: is the installer's clock right? it comes from the network
TGOS: the chip says 2026-12-16 00:52:40 now, as the new system expects it
--- read together: chip 2026-12-16 00:52:40 | date -u 2026-12-15 23:52:40 | chip seconds 1797382360 | date seconds 1797378760
--- the new system's /etc/adjtime: 0.0 0 0.0 0 LOCAL
--- the new system's /etc/localtime: ../usr/share/zoneinfo/Europe/Berlin
--- /run/tgos-clock-onerror-ran: /run/tgos-clock-onerror-ran
```

The section found `LOCAL`, took the network's time, and wrote local time into the chip: **3600 s ahead of `date -u`**, Berlin's
offset in December. Before that the chip said UTC, as Anaconda's step leaves it.

## Case B: an error before Anaconda's clock step

`%pre-install --erroronfail` / `echo E206-INJECTED-FAILURE-B` / `exit 1` / `%end`, appended to the kickstart. The installer stopped
after 95 s ([caseB-serial.txt](caseB-serial.txt)):

```
TGOS: the new system does not take the clock chip for local time: the chip is left as it is
--- read together: chip 2026-12-15 23:54:33 | date -u 2026-12-15 23:54:34 | chip seconds 1797378873 | date seconds 1797378874
--- the injected failure ran: A 0, B 1
```

The new system had no `/etc/adjtime` yet. The section wrote nothing, and the chip stayed on UTC: 1 s from `date -u`.

## What `/tmp/program.log` shows, and what it cannot

In both cases the only hwclock lines are Anaconda's read of the chip at its start: `hwclock --hctosys --localtime`, right after the
`%pre` sections. In this VM that read failed: `select() to /dev/rtc to wait for clock tick timed out`, return code 1. No
`hwclock --systohc` line is there in either case. But case A shows that this proves nothing. Anaconda's clock step ran there
(`/etc/adjtime` says `LOCAL`, which Anaconda writes right after it), and still no line was logged. Anaconda's modules log to the
installer's journal, which these runs did not read. So "no hwclock line after the `%pre`" in case B is true, but it does not tell
the two cases apart. Case B stands on the section's own line, the missing `/etc/adjtime`, and the untouched chip.

## Not shown

- A failing `%pre` (no `%onerror` runs: read in the sources only), Quit in the graphical installer, and a real clock chip.
- Anaconda's own write of the chip in the installer's journal (see above). In this VM it changes nothing anyway, because the chip
  is on UTC before it.
- The branch in which nobody knows the installer's clock (no network time). The [installer record](../../real-pc/installer/no-network.txt)
  has it for the clock section; this `%onerror` runs the same code, but that branch was not run here.
- A PC (PHYSICAL).
