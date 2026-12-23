# The cases of the 1.0 list on the base of 0.1.10

`lab/edge-cases.py` on GitHub's machines, with a virtual TPM (VIRTUAL). Each file is the output of one case; what a case does stands in its description
(`python3 lab/edge-cases.py list`, and the text above each case). Which requirement it belongs to is in [the 1.0 list](../../../../docs/release-criteria-1.0.md).

## On the developer build of 0.1.10

The developer build of `9fc421af` (tag `g9fc421a`; image id of the desktop edition `6717a56f5867...`). The images that 0.1.10 is to be published with come from the same
sources of the system. They differ from it in the build id (`BUILD_ID` in `os-release`, `image-info.json`, a label of the image), in the list of boot files that a verifier
reads (E-505), and in the build's report about that list. [Run 51228708127](https://github.com/mattgrass2001-bit/tgos/actions/runs/51228708127), 2026-12-23, outputs in [release-build/](release-build/).

| Case | Row of the list | Result |
|---|---|---|
| [`a-new-grub-with-the-update`](release-build/a-new-grub-with-the-update.txt), from 0.1.9, with both of Microsoft's certificates in the firmware | KI-275 | 17 of 17 checks. GRUB went from 2.12-83 to 2.12-84 at the update's first start, SB-5, K-1 and K-10 passed, `ujust tgos-updates back` went back to 0.1.9, which left the newer GRUB in place, and the next update arrived |
| [the same](release-build/a-new-grub-with-the-update-and-the-2011-certificates.txt) with the certificates of 2011 only | KI-275, KI-260 | 17 of 17 |
| [`an-old-version-loads-one-that-hangs`](release-build/an-old-version-loads-one-that-hangs.txt), from 0.1.9 | 2.6, 1.1 | 10 of 10. The update stopped at each of its four starts, then 0.1.9 started by itself, stayed, and took the next version |
| [`full-disk`](release-build/full-disk.txt) | 2.2, 5.8 | 22 of 22, with 700 MB, 50 MB and 0 bytes free |
| [`the-login-screen-on-a-full-disk`](release-build/the-login-screen-on-a-full-disk.txt), ten rounds | 5.8, KI-229, KI-235 | 61 of 61. The login screen opened in ten of ten starts without a free block |
| [`the-desktop-on-a-full-disk`](release-build/the-desktop-on-a-full-disk.txt) | 5.8 | 15 of 15. KDE Connect and the start picture crash while the disk is full; the desktop opens |
| [`fifty-sleeps`](release-build/fifty-sleeps.txt) | 7.3 | 7 of 7. The PC slept and woke 50 times, `tgos status` answered as before after each tenth, and an ordinary start followed |
| [`sleep-with-a-loaded-update`](release-build/sleep-with-a-loaded-update.txt) | 2.12 | 7 of 7. The update was still loaded after three sleeps, and started |
| [`sleep-while-a-flatpak-is-installed`](release-build/sleep-while-a-flatpak-is-installed.txt) | 5.7 | 7 of 7. The download went on after the sleep, and Flatpak found nothing to repair |
| [`what-a-program-can-make-the-kernel-load`](release-build/what-a-program-can-make-the-kernel-load.txt) | D-221 | 22 of 22. None of the 89 closed modules came when a program without root asked for it |

### From 0.1.8 to the same build

A PC that skipped 0.1.9 gets 0.1.10 in one step. [Run 51245713898](https://github.com/mattgrass2001-bit/tgos/actions/runs/51245713898), 2026-12-23: a VM installed with
the published image of 0.1.8 took the same developer build. 0.1.8 has GRUB 2.12-83 and kernel 7.3.6.

| Case | Row of the list | Result |
|---|---|---|
| [`an-old-version-takes-the-newest`](release-build/from-0.1.8-an-old-version-takes-the-newest.txt), with a clock in 2001 | 2.6, 11.1 | 14 of 14. The update loaded and started while the clock chip said 2001, and passed its check. An update that never starts stopped at its four starts, the PC came back by itself, and it took the version after that |
| [`an-old-version-loads-one-that-hangs`](release-build/from-0.1.8-an-old-version-loads-one-that-hangs.txt) | 2.6, 1.1 | 10 of 10. 0.1.8 does not come back by itself (KI-10): the broken update was started five times, then the older version was chosen in the boot menu. It stayed, and took the next version |
| [`a-new-grub-with-the-update`](release-build/from-0.1.8-a-new-grub-with-the-update.txt), with both of Microsoft's certificates in the firmware | KI-275 | 17 of 17. The same steps and answers as from 0.1.9 |
| [the same](release-build/from-0.1.8-a-new-grub-with-the-update-and-the-2011-certificates.txt) with the certificates of 2011 only | KI-275, KI-260 | 17 of 17. Back in 0.1.8 `bootloader-update.service` fails at each start, as it did there before: this is KI-260, repaired since 0.1.9. The newer GRUB stays in place |

None of the 27 readings of the new kernel's starts in these outputs shows a line `FILE CORRUPTED!` (KI-279) or a read error. The starts are read again and again as the case goes on, so
the number of starts is smaller.

### What did not pass

Three more cases of run 51228708127 did not pass, and run again. Two failed for reasons in the lab: `the-worst-possible-tuesday` (its answer is explained below, and this run printed
polkit's refusal), and `steam-and-a-windows-program-start`, where the VM ended Steam ten seconds after the command that had started it, because nothing kept the person's services running after the login
ended. The lab keeps them now. Two Windows programs ran with Proton in the same case. The third, `a-failed-version-comes-again-at-the-shutdown`, stopped before its first step: the
VM did not run the version that the case begins with, although that version had been loaded and the VM restarted. This is KI-284. The case says nothing about KI-283 yet.

## On the developer build of `6294a11e`

This build has the whole base (kernel 7.3.9, GRUB 2.12-84), but it still called itself 0.1.9, and it lacked the repairs that came afterwards
(KI-235 for full disks, TGOS's icon). [Run 51196414541](https://github.com/mattgrass2001-bit/tgos/actions/runs/51196414541), 2026-12-22 and 23. The outputs are in [earlier-build/](earlier-build/): 22 cases. 21 passed. One failed for a reason outside TGOS, `the-worst-possible-tuesday`, below.

Four more answers of this run are not counted, because the run was asked wrongly or a case did not know 0.1.9:

| Case | What it said | Why |
|---|---|---|
| `a-new-grub-with-the-update`, both variants, from 0.1.9 | GRUB 2.12-84 arrived, SB-5 and K-10 passed; then `ujust tgos-updates back` did not go back | Both versions were called 0.1.9, so the command could not tell which one is newer, said so and changed nothing. It runs again on a build that is called 0.1.10 |
| `an-old-version-loads-one-that-hangs`, from 0.1.9 | the update stopped at its four starts, then 0.1.9 started by itself, stayed, and took the next version | The case expected what 0.1.8 does: five starts, and a person who chooses the older version. It knows both now |
| `a-single-version-that-fails-its-check` | "this PC has more than one version" | It needs a PC without an update, and stood in a line with updates |

### Why the worst possible Tuesday failed

Five times the PC was to be sent to sleep in the middle of an update, although the updater holds a lock against sleep, and five times it stayed awake
([output](earlier-build/the-worst-possible-tuesday.txt), 40 checks passed, 5 failed). The power cut, the network that goes and the update that breaks off were
as expected in every round, and so was the next good update.

The case asks for the sleep as root with `systemctl suspend --check-inhibitors=no`. systemd asks polkit whether the caller may ignore the locks, also for root.
Until UPower 1.91.5 (the base of 0.1.9) UPower's own rule said yes for every program of root. Since 1.91.6 (the base of 0.1.10) it says yes to
`upower.service` alone, and nobody can type the password that polkit then asks for. This was read in both bases
(`/usr/share/polkit-1/rules.d/org.freedesktop.upower.rules`); the words of the refusal are not in this output. Nothing was found that this changes for a player: UPower may still
send the PC to sleep at an empty battery, and a sleep that a person asks for never ignored the locks. A script that runs as root and used `--check-inhibitors=no`
is refused now while a program holds a lock. The case now installs systemd's own example of such a rule for the time of the test.
