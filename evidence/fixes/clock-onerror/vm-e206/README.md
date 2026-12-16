# E-206: the clock section's `%onerror` in a lab VM (KI-51, E-226, VIRTUAL)

The two lab cases that E-226's record names ([record](../README.md#what-the-lab-can-run-virtual)), each run once on 2026-12-15 in a
new lab VM `clock-onerror`, with `lab/beside-windows-test.sh`. Level: **VIRTUAL**, one run per case. **RESULT: PASS, 11 checks**
([e206.log](e206.log)). Two of the 11 cannot tell a fault in this VM: case B's "no `hwclock --systohc` in program.log" and case B's
"chip within 5 s of `date -u`" (see below). An independent review of these records found 8 points: 7 confirmed and changed, 1 refuted ([review.md](review.md)). Both runs used the unattended ISO's non-interactive text mode, not the graphical installer.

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
- **The lab afterwards:** `localhost/tgos:dev` is now `dev` at e4595a8 (`f618923e...`); the build before it is kept as
  `localhost/tgos:dev-bca03ec`. The ISO is `/srv/tgos-lab/images/e206/tgos-dev-e4595a8-e206-LAB-unattended.iso`
  ([iso-artifacts.txt](iso-artifacts.txt) names the path it had while it was built). Because the dev image calls itself 0.1.8,
  `lab/image-iso.sh` also overwrote the 0.1.8 LAB-unattended ISO's `.osbuild-manifest.json` and rewrote the folder's `SHA256SUMS`.
  At 23:16 UTC `SHA256SUMS` was computed again from the files (the 0.1.8 LAB-unattended ISO: `e80482be...`, as before), the dev
  build's manifest was moved next to the e206 ISO, and the wrong `SHA256SUMS` was kept there too. The 0.1.8 ISO's own full manifest
  is lost; its summary is in [evidence/M4/0.1.8/iso](../../../M4/0.1.8/iso/bib-manifest-summary-iso-unattended.txt).

The script was reviewed before its first run ([review-script.md](review-script.md)). The review found three real points, and all
three were changed before the run. The main one: in Anaconda 45.30 a failing `%pre` ends Anaconda before its error handler exists,
so **no `%onerror` runs at all**. That is read in the sources (`pyanaconda/kickstart.py`, `AnacondaKSScript.run`; `bin/anaconda`:
the `%pre` scripts run before the display and the exception handler are set up), not run (THEORETICAL). It is harmless for the
chip, because nobody has written it at that point. So case B fails in `%pre-install` instead. That section runs after the disks
are set up and before the payload and Anaconda's clock step, and it fails the same way as a `%post`.

## Case A: an error after Anaconda's clock step

`%post --erroronfail` / `echo E206-INJECTED-FAILURE-A` / `exit 1` / `%end`, right before the clock section's `%post`, in a copy of
the ISO. The installer ran for 1191 s and stopped at that section: the installer's error names a kickstart script, and the script's
output below it is `E206-INJECTED-FAILURE-A` ([caseA-serial.txt](caseA-serial.txt), lines 208 to 211). The clock section's log
`/mnt/sysroot/root/tgos-ks-clock.log` does not exist. (The checks' labels say "program.log"; the marks came from the scripts' own
logs, which the check also reads.) Then the text installer ended, `_on_installation_done` raised a `DBusError` ("Message recipient
disconnected"), Anaconda's exception handler ran without Gtk ("Gtk cannot be initialized", lines 252 and 253), and it ran the
`%onerror` sections. Case B took the same path (caseB-serial.txt, lines 207 to 252). The block from the serial console ([caseA-serial.txt](caseA-serial.txt)):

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
offset in December. Before that the chip said UTC. That is what Anaconda's step writes (THEORETICAL here): QEMU started this chip on
UTC, so a write of UTC cannot be seen.

## Case B: an error before Anaconda's clock step

`%pre-install --erroronfail` / `echo E206-INJECTED-FAILURE-B` / `exit 1` / `%end`, appended to the kickstart. The installer stopped
after 95 s, with its mark below the installer's error ([caseB-serial.txt](caseB-serial.txt), lines 207 to 210):

```
TGOS: the new system does not take the clock chip for local time: the chip is left as it is
--- read together: chip 2026-12-15 23:54:33 | date -u 2026-12-15 23:54:34 | chip seconds 1797378873 | date seconds 1797378874
--- the injected failure ran: A 0, B 1
```

The new system had no `/etc/adjtime` yet, and the section says it wrote nothing. The chip read UTC, 1 s from `date -u`. That shows
only that no local time was written: a write of UTC (for example by this code without its `LOCAL` guard, which falls back to UTC)
would read the same in this VM.

## What `/tmp/program.log` shows, and what it cannot

In both cases the only hwclock lines are Anaconda's read of the chip at its start: `hwclock --hctosys --localtime`, right after the
`%pre` sections. In this VM that read failed: `select() to /dev/rtc to wait for clock tick timed out`, return code 1. No
`hwclock --systohc` line is there in either case. But case A shows that this proves nothing. Anaconda's clock step ran there
(`/etc/adjtime` says `LOCAL`, which Anaconda writes right after it), and still no line was logged. Anaconda's Timezone module logs
its `hwclock --systohc --local` to the installer's journal (seen in an earlier lab run:
[new-installer-clock.txt](../../real-pc/installer/new-installer-clock.txt), line 21), which these runs did not read. So "no hwclock line after the `%pre`" in case B is true, but it does not tell
the two cases apart. Case B stands on the section's own line and the missing `/etc/adjtime`.

## Not shown

- A fatal error in the graphical installer, which the interactive ISO for users runs (**[UNTESTED]**): both runs used the unattended
  ISO's `text --non-interactive`, where the exception handler finds no Gtk. Quit in the graphical installer, too.
- A chip on local time when the installer starts, which is Windows' case: QEMU started the chip on UTC, so Anaconda's UTC write and
  an untouched chip look the same. A run with QEMU's `-rtc base=localtime` would show both.
- A failing `%pre` (no `%onerror` runs: read in the sources only), and a real clock chip.
- Anaconda's own write of the chip in the installer's journal (see above). In this VM it changes nothing anyway, because the chip
  is on UTC before it.
- The branch in which nobody knows the installer's clock (no network time). The [installer record](../../real-pc/installer/no-network.txt)
  has it for the clock section; this `%onerror` runs the same code, but that branch was not run here.
- A PC (PHYSICAL).
