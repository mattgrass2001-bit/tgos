# Updates and recovery on test PCs in the cloud (E-450 to E-455, D-210 to D-214, KI-250 to KI-254)

The cases of sections 1, 2 and 11 of [release-criteria-0.9.md](../../docs/release-criteria-0.9.md), tried on 2026-12-22 on a cloud machine without
KVM. The tools are in [lab/cloud](../../lab/cloud/README.md). Two kinds of PC were used:

- **The soft PC (UNIT, with the real programs).** A disk with TGOS installed by the image's own `bootc install`. The real systemd, greenboot,
  bootc, rpm-ostree, ostree, uupd and NetworkManager of the image run on it in namespaces, with this machine's kernel. GRUB is the
  simulation that was compared with the real one in [E-352](../edge-cases-1.0/README.md#the-real-grub). A power loss is a copy of the disk at one moment. There
  is no Secure Boot, TPM, SELinux or desktop; [pc.py](../../lab/cloud/pc.py) lists everything that is not real.
- **The whole PC (VIRTUAL).** QEMU computes every instruction: firmware, Secure Boot, GRUB, TGOS's kernel, the TPM and the desktop.
- **The same VM as in the lab (VIRTUAL, E-453),** on GitHub's machines, which have KVM ([below](#on-githubs-machines-e-453-virtual)).

Nothing here ran on a real PC, and a power loss here loses no write that the disk had confirmed. What a real disk does is not shown.

## What was found and fixed

| Issue | Fault | Found by |
|---|---|---|
| KI-250 | With a full `/boot`, the daily update loaded the same version every day, "successfully", and it never arrived. Nobody was told | case 2.3 |
| KI-251 | A BIOS update that forgets the keys, while a TGOS update was pending: the help for the kernel's key did not open by itself | cases 1.6 and 1.8 together |
| KI-252 | On a disk without a free block greenboot's start-up check ended before it began. After four such starts the PC left a version that works | case 2.2 in a VM (E-453) |
| KI-253 | An update loaded in such a start got too few starts, and when it never started, updates loaded it again and again | the same |
| KI-254 | An update that works did not start, and was skipped, when it was loaded before every file had fs-verity | cases 1.1, 2.8 and 2.12 in VMs (E-453); [its own record](../fixes/verity-mark/README.md) |

## The soft PC's cases (E-450, UNIT)

One pass over all 30 cases with the final code, on 2026-12-22: all passed. A case ends well when the PC comes to its login in a version that can work, greenboot's check has
passed there, and that version is also the next start. Nobody chooses anything in the boot menu unless the case says so; a start that never ends is ended with the
reset button, as a person would do. The parts that TGOS adds ran in the versions under test, with KI-250's fix.

| Case | What happens | Checks that held | Output |
|---|---|---|---|
| 1.4, 7.9 | The first start of an update is General mode. It counts, and the start after it is protected | 6 | [text](out/soft/general-right-after-the-update.txt) |
| 1.4, 1.1 | The same with an update that fails its check: the PC goes back and stays protected | 5 | [text](out/soft/general-first-for-an-update-that-fails.txt) |
| 1.12, 1.1 | An orderly power-off 0 to 7 s after systemd began, nine times; then four times in a row, which takes the update back (D-112) | 19 | [text](out/soft/power-button-in-the-first-start-of-an-update.txt) |
| 1.1, 1.7 | The power goes at every moment from the restart into a good update to the end of its first start | 2, 35 cuts | [text](out/soft/every-moment-of-kernel.txt) |
| 1.1, 1.7 | The same with an update that never starts | 2, 44 cuts | [text](out/soft/every-moment-of-hang.txt) |
| 1.1, 1.7 | The same with an update that starts and fails its check | 2, 81 cuts | [text](out/soft/every-moment-of-fails.txt) |
| 1.1, 1.7 | As above, and a second cut in the first 7 s of the start after it | 2, 42 cuts | [text](out/soft/every-moment-of-kernel-and-again.txt) |
| 1.1, 1.7 | The same with an update that never starts | 2, 53 cuts | [text](out/soft/every-moment-of-hang-and-again.txt) |
| 1.1, 1.7 | The same with an update that fails its check | 2, 82 cuts | [text](out/soft/every-moment-of-fails-and-again.txt) |
| 1.1, 1.7 | Cuts at random moments over several starts, with an update that never starts | 15 | [text](out/soft/cuts-with-a-broken-update.txt) |
| 1.1, 1.7 | The same with a good update | 12 | [text](out/soft/cuts-with-a-good-update.txt) |
| 1.1, 2.1 | Cuts at random moments of the daily update | 15 | [text](out/soft/cuts-while-the-update-loads.txt) |
| 1.3 | The version before fails its check too, when the PC goes back to it | 6 | [text](out/soft/neither-version-passes.txt) |
| 1.5 | The older version is chosen in the menu during the count | 6 | [text](out/soft/older-version-chosen-while-the-way-back-is-pending.txt) |
| 2.1 | The network goes at 99 % of the new piece, then a restart, a power loss, or a server that falls silent | 12 | [text](out/soft/network-goes-at-99-percent.txt) |
| 2.2, 5.8 | No room, 50 MB or 700 MB left when the update comes | 15 | [text](out/soft/full-disk.txt) |
| 2.2, 1.7 | The disk fills up after the update is loaded | 7 | [text](out/soft/full-disk-at-the-restart.txt) |
| 2.3 | `/boot` has no room for the new kernel | 7 | [text](out/soft/full-boot-partition.txt) |
| 2.3, 2.8 | The same for two days: the person is told, and with room the update arrives | 15 | [text](out/soft/full-boot-partition-for-days.txt) |
| 2.4 | The daily update, `bootc upgrade` and `rpm-ostree upgrade` at the same moment | 3 | [text](out/soft/three-updaters-at-once.txt) |
| 2.5 | A layered package owns a file that the update brings | 17 | [text](out/soft/an-extra-package-does-not-fit.txt) |
| 2.6 | From 0.1.6 straight to the newest version, then on | 6 | [text](out/soft/five-versions-skipped.txt) |
| 2.8, 11.9 | No answer, errors, no such address, for days, with a restart each day | 15 | [text](out/soft/the-registry-is-gone.txt) |
| 2.9 | The network card goes in the middle of a download, and another one comes | 2 | [text](out/soft/another-network-card-in-the-middle.txt) |
| 2.10 | The NVIDIA edition has loaded its next update, and now the desktop edition is asked for | 6 | [text](out/soft/to-the-other-edition-with-an-update-pending.txt) |
| 2.11, 11.6 | Update, back, an extra package, the update again, in the order of case 11.6 | 10 | [text](out/soft/zombie-update.txt) |
| 2.13 | A newer version is published while the PC loads the one before | 3 | [text](out/soft/a-release-during-a-download.txt) |
| 11.1, 2.6 | The signing key changes once, then twice, while the PC is off | 14 | [text](out/soft/forgotten-while-the-key-changed.txt) |
| criterion | Ten updates, each with a way back | 40 | [text](out/soft/ten-updates-and-ways-back.txt) |
| combined | Random lives: updates that work and do not, packages, full disks, lost networks, restarts, power losses, in any order | 39 | [text](out/soft/random-lives.txt) |
| combined | The same with other random numbers (seed 2), after the pass | 60 | [text](out/random-lives-seed-2.txt) |

337 of the power losses are copies of the disk that were taken while the PC restarted: whenever `/boot` had changed, and at least every 1.5 seconds. Each was started, and
restarted once more. In three of the six cases the power went out a second time, within 7 seconds of the start after the first cut.

What went wrong during the pass were faults of the test programs, and the cases ran again after the repair: the power button's signal came before systemd listened for signals,
a mount of one PC lived on in the namespace of another PC's program, and one case was stopped by mistake. An earlier pass with the first version of the fix (PR 219's code
and KI-250's) had begun 16 cases: 9 passed, 3 ended early through such faults, and 4 were stopped for the final code. No case of either pass left a PC that did not come back.

## A start without a free block (E-454, UNIT)

The first round of these cases in full VMs (E-453) had one with 0 bytes free at a start. greenboot's check failed there, with the PC in order otherwise. greenboot's source says why: its first act is to
write a line for the login, and it ends when it cannot ([main.rs](../fixes/boot-counting/sources/v0.16.6-main.rs), `health_check`). The btrfs of a soft PC still finds room for one line when it is
full, so there the file refuses every change (`chattr +i`), which gives greenboot the same kind of error. A small btrfs filled to the last block shows the error itself (`tests/test_greenboot_motd.py`).

| Case | What happens | Without the fix | With it | Output |
|---|---|---|---|---|
| 2.2, 5.8, 1.7 | An update that works has arrived; from then on greenboot cannot write its line | The check fails at four starts, and the fifth runs the version before (KI-252) | Five starts without room for a file all pass; a login over ssh shows the line once; the next update arrives | [text](out/soft/no-room-for-greenboots-line.txt) |
| 2.2, 1.1 | One such start, then room again, and in the same session an update that never starts | The update gets three starts and not four. The version before runs again, but the update is not on the list, so the next daily update loads it again (KI-253) | Four starts, then the version before; the login says that the update did not finish starting, and updates skip it | [before](out/soft/a-broken-update-after-a-start-without-a-check-before.txt), [after](out/soft/a-broken-update-after-a-start-without-a-check.txt) |

In the second case the soft PC's image had the program without the fix; for "after" the new `tgos-failed-updates` was mounted over it before the restart.

## On GitHub's machines (E-453, VIRTUAL)

[lab/edge-cases.py](../../lab/edge-cases.py) runs each case in a whole PC in a VM: firmware with Secure Boot, a TPM, GRUB, TGOS's kernel, SELinux. GitHub's machines for public
repositories have `/dev/kvm`, so the cases ran there and not on the development PC ([how](../../docs/build-and-test.md)). The versions under test are made in the machine from the newest
developer build. An "update" is the same system with one more layer, and some of them are broken on purpose. The builds: `fec1ff4`, `8a7ca19`, and `6525fdd9`, which has the fixes of
KI-252 to KI-254; for the row of KI-10 `d6b0eb74`, the first one with the version 0.1.9. Four cases ran with KI-254's fix before it had a build, with the fix's files over the newest one: the broken update, the extra package, the sleeps and the ten updates.

| Case | What happens | What the PC did | Output |
|---|---|---|---|
| 1.1, 1.7 | An update that works is loaded and the PC restarts. The power goes 3 to 42 s after that, up to three times in a row; five rounds | Came back by itself each time with a passed check, four times in the update. The cut after 3 s came before the update was in the boot menu | [text](out/vm/cuts-with-a-good-update.txt) |
| 1.1, 1.7 | The same with an update that never starts | Ends in the version before each time, in five rounds. When the first cut came 6 s after the restart was asked for, the update was not in the boot menu yet. Before KI-254's fix the first round stood still, with neither a login nor the emergency shell for ten minutes | [text](out/vm/cuts-with-a-broken-update.txt), [before](out/vm/cuts-with-a-broken-update-before.txt) |
| 1.3 | An update never starts, and the version before fails its check | Rests in the version that starts, and is healthy once its check passes | [text](out/vm/neither-version-passes.txt) |
| 1.4 | General mode is chosen before the first start of an update, and taken back | As chosen; the update is counted and stays | [text](out/vm/general-right-after-the-update.txt) |
| 1.5 | The older version is chosen in the boot menu after two stopped starts of an update | The older version runs and stays | [text](out/vm/older-version-chosen-while-the-way-back-is-pending.txt) |
| 1.10, 11.5 | The clock chip says 2001, then 2035, and nothing sets the clock | Both starts pass the check; `tgos status` and the update work | [text](out/vm/wrong-clocks.txt) |
| 1.12 | The power button at nine moments of a start | In the first 25 s nothing listens to it, and the start goes on; later the PC shuts down. The next start is an ordinary one | [text](out/vm/power-button-at-every-stage.txt) |
| 2.1 | The network goes at 99 % of an update's last piece, then a restart | The version that ran; the next daily update arrives | [text](out/vm/network-goes-at-99-percent.txt) |
| 2.2, 5.8 | 700 MB, 50 MB and nothing free on the disk, with a restart each | The version that ran each time. In the last start a file of one line had no room when greenboot's check began: the check passes, and the update arrives with room again. `fec1ff4`, before the fix, failed its check (KI-252) and took the next update back (KI-253) | [text](out/vm/full-disk.txt), [before](out/vm/full-disk-before.txt) |
| 2.3 | Not a byte free on `/boot` when the update has to be written there | The version that ran, with the reason in the journal; with room again the update arrives | [text](out/vm/full-boot-partition.txt) |
| 2.4 | The daily update, `bootc upgrade` and `rpm-ostree upgrade` at the same moment | One loaded update, which runs | [text](out/vm/three-updaters-at-once.txt) |
| 2.5 | The new base has a package that does not go with one the person added | The update is refused on both days, the PC keeps its version with the package, and `ujust tgos-updates status` says that the last update failed; without the package the update arrives | [text](out/vm/an-extra-package-does-not-fit.txt) |
| 2.8, 5.12 | No internet, no name server and no registry, while the clock goes on 31 days | The PC starts as usual twice, a daily update that cannot ask for anything fails in between, and the first update after that arrives. Before KI-254's fix that update did not start. | [text](out/vm/a-month-without-the-internet.txt), [before](out/vm/a-month-without-the-internet-before.txt) |
| 2.6, 11.1 | 0.1.6 and 0.1.8, with a clock in 2001, take the newest build. Then an update that never starts, and one that works | Straight to the newest; back from the broken one after four starts; the next one runs | [0.1.6](out/vm/from-0.1.6-to-the-newest.txt), [0.1.8](out/vm/from-0.1.8-to-the-newest.txt) |
| 2.6 | 0.1.6 and 0.1.8 load an update that never starts (KI-10). After five starts that stopped, a person chooses the older version in the boot menu | The old versions do not count such starts, so the PC does not come back by itself. The chosen version stays after the next restart, and the next version arrives and runs | [0.1.6](out/vm/from-0.1.6-one-that-hangs.txt), [0.1.8](out/vm/from-0.1.8-one-that-hangs.txt) |
| 2.9 | The network card goes in the middle of a download; a second one is there | The update goes on over the other card and is loaded six minutes later | [text](out/vm/another-network-card-in-the-middle.txt) |
| 2.10 | The NVIDIA edition with its next update loaded; then the desktop edition is asked for | The desktop edition runs, the NVIDIA version that ran is the way back, and the desktop's updates arrive | [text](out/vm/to-the-other-edition-with-an-update-pending.txt) |
| 2.12 | Three sleeps with a loaded update, then the restart | The update stays loaded and starts. Before KI-254's fix it did not start | [text](out/vm/sleep-with-a-loaded-update.txt), [before](out/vm/sleep-with-a-loaded-update-before.txt) |
| 2.13 | A newer release comes during the download | The newest one runs | [text](out/vm/a-release-during-a-download.txt) |
| 2.11, 11.6 | An update, General mode, a package added and removed, all taken back; the update, back by hand, and the update again | Every step as asked, and healthy | [text](out/vm/zombie-update.txt) |
| 11.3 | A copy of the disk, with a saved attestation, runs in a second PC at the same time | For the verifier they are two PCs, and the original stays the one it was; the saved result does not count in the copy, because it counts only in the start that saved it, on any PC (E-723); both take the same update. The verifier refuses both for K-10 only: its list names the initramfs of released versions, not of a developer build | [text](out/vm/two-identical-computers.txt) |
| release criterion | Ten updates by `bootc upgrade`, each with a way back by `ujust tgos-updates back` | Each of the 20 restarts ends in the version asked for, with a passed check | [text](out/vm/ten-updates-and-ways-back.txt) |

In the VMs a power loss is a QEMU that is killed, and a sleep is suspend-to-idle for a minute. `tgos status` cannot say `met` in a VM (exit code 3).

## A BIOS update that forgets everything, while a TGOS update is pending (E-451, VIRTUAL)

The disk of a soft PC on which an update had been loaded and the shutdown was over became the disk of a whole PC ([vm-disk.sh](../../lab/cloud/vm-disk.sh)). Its firmware
had a factory's variable store: Microsoft's keys, Secure Boot on, no boot entry, and no trace of the TGOS kernel's key. [key-screen.py](../../lab/cloud/key-screen.py) was
the person at the keyboard.

- **The boot entry comes back by itself.** The firmware starts `\EFI\BOOT\BOOTX64.EFI`, "Boot Option Restoration" makes the entry "Fedora" again and restarts the PC (all
  runs).
- **Before the fix** ([text](out/bios-reset-before.txt)): GRUB tried the update, then the version before, both with "bad shim signature", said "Failed to boot both
  default and fallback entries." and [stayed in the menu](pictures/before-the-menu-stays.png) without a word of help.
- **Now** ([text](out/bios-reset.txt)): after both versions [the entry that helps](pictures/now-the-entry-opens.png) opens by itself. The person let the blue screen's ten
  seconds pass, chose "Continue boot", waited again, pressed Esc, looked up the key and said No, and waited once more. After each of the six the PC
  restarted and the help opened again. The seventh time the key was enrolled from the disk, and GRUB started TGOS's kernel.
- greenboot had counted the six starts. From the fifth on GRUB tried the version before first, so that one started once the key was there.
- "View key 0" shows [what the guide says](pictures/view-key-0.png), with the letters as capitals.

The first run of the fix had `fallback="${fallback} tgos-enroll-key"` for every value. The final code does it for greenboot's `1` only (review, F10) and was seen with one
visit ([text](out/bios-reset-final-code.txt)).

Then the version before had [its first start](out/bios-reset-the-start.txt) with this firmware, 52 minutes long under emulation. It was "degraded": services whose own time
limits are shorter than this emulation needs. What the case is about went right:

- greenboot's check passed. It saw that GRUB had gone to the other version and made that one the default.
- The notice says that the update did not start (`count_ended`), the list of skipped versions names it, and the count is over.
- The next restart was an ordinary one: GRUB started its first entry, now the version before.

So a good update is skipped here only because the key was missing for more than four starts. The next update comes as usual (D-211, "Not solved").

## A new installation on a PC that had TGOS before (case 11.10, VIRTUAL)

The disk of a new installation, with new partition ids, and the firmware's variables of the PC above: its boot entry "Fedora" for a partition that no longer exists, and
the enrolled key ([text](out/reinstalled.txt), E-452).

- The firmware drops the old entry and starts `\EFI\BOOT\BOOTX64.EFI`, which writes a new one and restarts the PC.
- GRUB starts TGOS's kernel at once. The key screen does not come, because the key is still enrolled.
- The start was followed to `rpc_pipefs.target`, after all local file systems, and then stopped, to free the machine for the other cases. The login was not awaited.

Not shown: a kept `/home`, which a person has to choose in the installer, and a kept TPM (this VM had a new one; nothing in TGOS is sealed to it).

## The review

An independent review tried to break both fixes before the merge: [review.md](review.md).
