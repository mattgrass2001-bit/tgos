# The cases of the 1.0 list on the base of 0.1.10

`lab/edge-cases.py` on GitHub's machines, with a virtual TPM (VIRTUAL). Each file is the output of one case; what a case does stands in its description
(`python3 lab/edge-cases.py list`, and the text above each case). Which requirement it belongs to is in [the 1.0 list](../../../../docs/release-criteria-0.9.md).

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
| [`what-a-program-can-make-the-kernel-load`](release-build/what-a-program-can-make-the-kernel-load.txt) | D-221 | 22 of 22. None of the 89 closed modules came for a program without root that asked for 219 aliases. 80 of them came with the lines taken away; for the other nine no request is known, so their absence says nothing |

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

### The two cases that the lab had stopped, and six more

[Run 51259738932](https://github.com/mattgrass2001-bit/tgos/actions/runs/51259738932), 2026-12-23, on the same developer build.

| Case | Row of the list | Result |
|---|---|---|
| [`the-worst-possible-tuesday`](release-build/the-worst-possible-tuesday.txt), five rounds | 11.4 | 45 of 45. In each round the PC slept in the middle of an update on a nearly full disk with a busy memory, over the updater's lock against sleep, then the network and the power went out. The version before started healthy, and the next good update arrived |
| [`steam-and-a-windows-program-start`](release-build/steam-and-a-windows-program-start.txt) | D-221, D-222 | 9 of 9. Steam showed its sign-in window and still ran a minute later, a 64-bit and a 32-bit Windows program ran with Proton, and so did a container. No program asked for `io_uring`, and no closed module was loaded. Nobody signed in, and no game was started |
| [`services-go-and-come`](release-build/services-go-and-come.txt) | 7.2, 7.4, 7.14 | 6 of 6 |
| [`the-dashboard-ends`](release-build/the-dashboard-ends.txt) | 7.1 | 5 of 5 |
| [`a-device-after-the-check`](release-build/a-device-after-the-check.txt) | 7.7 | 4 of 4 |
| [`general-mode-chosen-and-taken-back`](release-build/general-mode-chosen-and-taken-back.txt) | 7.9 | 5 of 5 |
| [`a-slow-disk`](release-build/a-slow-disk.txt), 8 MB per second | 7.12 | 3 of 3. The start took 2 minutes and 13 seconds and passed its check |
| [`checks-under-load`](release-build/checks-under-load.txt) | 7.13 | 2 of 2 |

### The installer

[Run 51261949267](https://github.com/mattgrass2001-bit/tgos/actions/runs/51261949267), 2026-12-23, `lab/install-cases.py`: an installer ISO was made from the same developer build with
`lab/image-iso.sh`, and used on empty and on filled disks. It is not the ISO that is published. Each installed PC started healthy, and `tgos status` said `met_on_virtual_tpm`.

| Case | Row of the list | Result |
|---|---|---|
| [`two-equal-disks`](release-build/two-equal-disks.txt) | 3.1 | 10 of 10. The disk that was not chosen is byte for byte as before |
| [`a-nearly-full-efi-partition`](release-build/a-nearly-full-efi-partition.txt) | 3.2, KI-230 | 11 of 11. With 3 MB and 12 MB free the installer stopped before it changed a file there and said why; with 40 MB it installed, and Windows' own files stayed as they were; only the fallback loader `EFI/Boot/bootx64.efi` became TGOS's (KI-130) |
| [`the-stick-is-pulled-out`](release-build/the-stick-is-pulled-out.txt) | 3.3 | 10 of 10. The installer stopped with an error twice, and the next try worked on the half-written disk |
| [`bitlocker-on-the-other-disk`](release-build/bitlocker-on-the-other-disk.txt) | 3.5 | 9 of 9. The disk with BitLocker is byte for byte as before, also after three starts |
| [`a-german-keyboard-and-an-encrypted-disk`](release-build/a-german-keyboard-and-an-encrypted-disk.txt) | 5.3 | 4 of 4 |
| [`installed-again-over-itself`](release-build/installed-again-over-itself.txt) | 11.10 | 18 of 18. The files at home and the disk with games stayed, nothing of the first system's settings did |

### The installer of the release run itself

[Run 51403511908](https://github.com/mattgrass2001-bit/tgos/actions/runs/51403511908), 2026-12-23: the ISO for people that candidate 4's release run made (E-509, SHA-256 `89598fa0...`, the one in
[release/](../../../../release/tgos-45.20261221-tgos.0.1.10-x86_64-installer.iso.sha256)) went through two of the cases above. The ISO of candidate 3 (`d80dbdb2...`, not published) had passed them too, with 10 and
11 checks ([run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51289633271)); the cases ask a little more since.

| Case | Row of the list | Result |
|---|---|---|
| [`two-equal-disks`](the-installer/two-equal-disks.txt) | 3.1 | 13 of 13 |
| [`a-nearly-full-efi-partition`](the-installer/a-nearly-full-efi-partition.txt) | 3.2, KI-230 | 13 of 13 |

### The published 0.1.10

[Run 51418187879](https://github.com/mattgrass2001-bit/tgos/actions/runs/51418187879), 2026-12-23: a VM installed with the image `:0.1.10` as GitHub signed it (`221fb451...`). The cases are those of a
branch of `dev` that is newer than 0.1.10.

| Case | Row of the list | Result |
|---|---|---|
| [`a-restart-past-a-lock`](published/a-restart-past-a-lock.txt) | [KI-286](../../../../docs/known-issues.md) | 5 of 5. While a program held a lock against restarts, `systemctl reboot` was refused to root, also with `--check-inhibitors=no`. `systemctl start --job-mode=replace-irreversibly reboot.target` restarted the PC all the same, as a full restart |
| [`what-a-program-can-make-the-kernel-load`](published/what-a-program-can-make-the-kernel-load.txt) | D-221 | 26 of 27. The closed modules stayed closed. The check that failed asks for a guard that only the version after 0.1.10 has ([D-264](../../../../docs/decisions.md#d-264)) |

### The NVIDIA edition

[Run 51285707149](https://github.com/mattgrass2001-bit/tgos/actions/runs/51285707149), 2026-12-23: a VM installed with the developer build of the NVIDIA edition of the same
commit (`g9fc421a`, image id `1836c76d...`). It has no NVIDIA card, so `nvidia-cdi-refresh` of the base fails at each start, five times in a row and then no more, as in every such VM since 0.1.4 (E-050).

| Case | Row of the list | Result |
|---|---|---|
| [`to-the-other-edition-with-an-update-pending`](release-build/to-the-other-edition-with-an-update-pending.txt) | 2.10 | 7 of 7. With an update of the NVIDIA edition loaded, the desktop edition was asked for. It ran, the NVIDIA version was the way back, and the desktop edition's next update arrived |

### A PC without a version to go back to

[Run 51307149813](https://github.com/mattgrass2001-bit/tgos/actions/runs/51307149813), 2026-12-23, on the same developer build, right after its installation.

| Case | Row of the list | Result |
|---|---|---|
| [`a-single-version-that-fails-its-check`](release-build/a-single-version-that-fails-its-check.txt) | 1.3 | 4 of 4. The only version failed its check, and it still started each of the three times it was started by hand afterward |

### Hardware that changes or fails

[Run 51293511482](https://github.com/mattgrass2001-bit/tgos/actions/runs/51293511482), 2026-12-23, on the developer build of the desktop edition. Every check passed, as on the older base. Three answers differ, and none of the differences is known to come from the new base:
systemd gave the NFS folder up after 45 seconds, its own limit, where the lab had set a longer one before; in one start the system itself came from the copied disk, which had not been seen before (E-410,
KI-231); and both of the identical PCs passed K-10, because the list of boot files names this build.

| Case | Row of the list | Result |
|---|---|---|
| [`the-cloned-disk-is-connected-too`](release-build/the-cloned-disk-is-connected-too.txt) | 3.6 | 7 of 7. Six starts and an update with both disks, and one start without the copy. In two of the six starts `/boot` came from the copy, and in one the system did ([KI-231](../../../../docs/known-issues.md), known) |
| [`another-tpm`](release-build/another-tpm.txt) | 3.7, 6.3 | 3 of 3 |
| [`the-memory-changes`](release-build/the-memory-changes.txt) | 3.8, 3.11 | 9 of 9. An update loaded with 6 GB started with 3 GB, and the next one loaded there without swap |
| [`a-disk-with-read-errors`](release-build/a-disk-with-read-errors.txt) | 3.9 | 5 of 5. The kernel saw the errors, the PC went on, and the next start without them was healthy |
| [`a-usb-hub-goes`](release-build/a-usb-hub-goes.txt) | 3.10 | 6 of 6 |
| [`twelve-more-disks`](release-build/twelve-more-disks.txt) | 3.12 | 3 of 3 |
| [`another-language`](release-build/another-language.txt), German and Turkish | 5.4 | 8 of 8 |
| [`two-controllers-with-the-same-ids`](release-build/two-controllers-with-the-same-ids.txt) | 5.11 | 5 of 5 |
| [`a-network-folder-that-is-not-there`](release-build/a-network-folder-that-is-not-there.txt) | 5.15 | 4 of 4. The desktop's target was reached after 15 seconds; systemd gave the NFS folder up 45 seconds after it had begun |
| [`two-identical-computers`](release-build/two-identical-computers.txt) | 11.3 | 19 of 19 |
| [`a-firmware-update-that-loses-the-settings`](release-build/a-firmware-update-that-loses-the-settings.txt) | 11.8 | 6 of 6. With Secure Boot off `tgos status` said `not_met` and named it, and with Secure Boot on again it passed as before |

### Old boot menus and old certificates

[Run 51294392117](https://github.com/mattgrass2001-bit/tgos/actions/runs/51294392117), 2026-12-23, on the developer build of the desktop edition. The PC of three of these cases has a boot menu that ostree
still writes, as Fedora's image-based systems had until 2024. Two of them end as failed, on the same checks as on the older base (E-420, E-423): bootupd 0.3.2 cannot follow that menu's link (KI-233), and it cannot read the note that 0.4.1 has written (KI-234). The base of 0.1.10 has the same bootupd.

| Case | Belongs to | Result |
|---|---|---|
| [`an-old-boot-menu-and-the-2011-certificates`](release-build/an-old-boot-menu-and-the-2011-certificates.txt) | [KI-233](../../../../docs/known-issues.md) | 17 of 20. Starts, an update, an update that never starts and the way back worked, and K-10 passed each time. The three others are KI-233: bootupd stopped at the link, so GRUB stayed old (SB-5 warned) and the menu was not moved |
| [`an-old-boot-menu-and-a-newer-bootupd`](release-build/an-old-boot-menu-and-a-newer-bootupd.txt) | KI-233, KI-234 | 10 of 11. bootupd 0.4.1, put over the image's for one session, brought GRUB 2.12-84 and moved the menu. At the next start 0.3.2 could not read its note: this is KI-234 |
| [`an-old-boot-menu-and-new-kernel-arguments`](release-build/an-old-boot-menu-and-new-kernel-arguments.txt) | KI-233 | 13 of 13 |
| [`a-firmware-without-the-2023-certificate`](release-build/a-firmware-without-the-2023-certificate.txt) | KI-260 | 11 of 11. GRUB 2.12-81 became 2.12-84 at the first start, and SB-5 and K-10 passed at the next |

### The network, a release at the wrong moment, and the walk through the files

[Run 51298797575](https://github.com/mattgrass2001-bit/tgos/actions/runs/51298797575), 2026-12-23, on the developer build of the desktop edition.

| Case | Belongs to | Result |
|---|---|---|
| [`a-month-without-the-internet`](release-build/a-month-without-the-internet.txt) | 2.8, 5.12 | 10 of 10 |
| [`another-network-card-in-the-middle`](release-build/another-network-card-in-the-middle.txt) | 2.9 | 2 of 2. The first card went after 376 MB of the update, and it arrived over the second one |
| [`a-release-during-a-download`](release-build/a-release-during-a-download.txt) | 2.13 | 3 of 3 |
| [`others-while-the-files-get-fs-verity`](release-build/others-while-the-files-get-fs-verity.txt), on a disk that writes 15 MB per second | [KI-270](../../../../docs/known-issues.md) | 3 of 3. The walk took 7 minutes. A login took 1.76 seconds at worst meanwhile, and another program's write 0.99 |

### Update keys that change

[Run 51299797124](https://github.com/mattgrass2001-bit/tgos/actions/runs/51299797124), 2026-12-23, `lab/key-cases.py`: ten small versions on the same developer build, with four keys that were made for this run (three of them sign, the fourth is only shipped as a spare).

| Case | Row of the list | Result |
|---|---|---|
| [`the-main-key-is-lost`](release-build/the-main-key-is-lost.txt) | 9.4, 9.5 | 9 of 9 |
| [`a-key-is-revoked-while-its-update-is-loaded`](release-build/a-key-is-revoked-while-its-update-is-loaded.txt) | 9.6 | 12 of 12. After the next version, an update signed with the revoked key was refused |
| [`an-old-key-signs-along`](release-build/an-old-key-signs-along.txt) | 9.7 | 9 of 9 |
| [`off-during-two-changes-of-keys`](release-build/off-during-two-changes-of-keys.txt) | 9.7 | 9 of 9. The newest version was refused until the version between was installed by its number, as the guide says |
| [`the-registry-answers-with-old-or-wrong-data`](release-build/the-registry-answers-with-old-or-wrong-data.txt) | 9.8, 9.1 | 16 of 16. A version without a signature and one with another version's signature were refused. An older version with a good signature is accepted ([KI-11](../../../../docs/known-issues.md), known) |

### Why three cases ran again

Three more cases of run 51228708127 did not pass there. Two failed for reasons in the lab: `the-worst-possible-tuesday` (explained below; that run printed polkit's refusal), and
`steam-and-a-windows-program-start`, where the VM ended Steam ten seconds after the command that had started it, because nothing kept the person's services running after the login
ended. The lab keeps them now, and both passed in the second run above. The third, `a-failed-version-comes-again-at-the-shutdown`, stopped before its first step: the
VM did not run the version that the case begins with, although that version had been loaded and the VM restarted. This is [KI-284](../lost-update/README.md). It ran later on its own ([E-507](../../../fixes/failed-updates/README.md)): on 0.1.10 a version that failed can start again there, which is repaired for the version after it.

## On the developer build of `6294a11e`

This build has the whole base (kernel 7.3.9, GRUB 2.12-84), but it still called itself 0.1.9, and it lacked the repairs that came afterward
(KI-235 for full disks, TGOS's icon). [Run 51196414541](https://github.com/mattgrass2001-bit/tgos/actions/runs/51196414541), 2026-12-22 and 23. The outputs are in [earlier-build/](earlier-build/): 22 cases. 21 passed. One failed for a reason outside TGOS, `the-worst-possible-tuesday`, below.

Four more answers of this run are not counted, because the run was asked wrongly or a case did not know 0.1.9:

| Case | What it said | Why |
|---|---|---|
| `a-new-grub-with-the-update`, both variants, from 0.1.9 | GRUB 2.12-84 arrived, SB-5 and K-10 passed; then `ujust tgos-updates back` did not go back | Both versions were called 0.1.9, so the command could not tell which one is newer, said so and changed nothing. It runs again on a build that is called 0.1.10 |
| `an-old-version-loads-one-that-hangs`, from 0.1.9 | the update stopped at its four starts, then 0.1.9 started by itself, stayed, and took the next version | The case expected what 0.1.8 does: five starts, and a person who chooses the older version. It knows both now |
| `a-single-version-that-fails-its-check` | "this PC has more than one version" | It needs a PC without an update, and stood in a line with updates |

### Why the worst possible Tuesday failed

Five times the PC was to be sent to sleep in the middle of an update, although the updater holds a lock against sleep, and five times it stayed awake
([output](earlier-build/the-worst-possible-tuesday.txt), 40 checks passed, 5 failed). The power loss, the network that goes and the update that breaks off were
as expected in every round, and so was the next good update.

The case asks for the sleep as root with `systemctl suspend --check-inhibitors=no`. systemd asks polkit whether the caller may ignore the locks, also for root.
Until UPower 1.91.5 (the base of 0.1.9) UPower's own rule said yes for every program of root. Since 1.91.6 (the base of 0.1.10) it says yes to
`upower.service` alone, and nobody can type the password that polkit then asks for. This was read in both bases
(`/usr/share/polkit-1/rules.d/org.freedesktop.upower.rules`); the words of the refusal are not in this output. Nothing was found that this changes for a player: UPower may still
send the PC to sleep at an empty battery, and a sleep that a person asks for never ignored the locks. A script that runs as root and used `--check-inhibitors=no`
is refused now while a program holds a lock. The case now installs systemd's own example of such a rule for the time of the test.
