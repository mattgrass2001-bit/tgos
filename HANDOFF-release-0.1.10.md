# Hand-off: the release of 0.1.10

Written on 2026-12-22, while 0.1.9 was in its release run, and brought up to date that evening, after its tag. This file says what 0.1.10 is, what is done, and what is left, in order.
The rules and commands are in [docs/build-and-test.md](docs/build-and-test.md#a-release); this file links to them and does not repeat
them. Delete it when 0.1.10 is released.

## What 0.1.10 is for

0.1.9 keeps the Bazzite base of 0.1.8 ([D-225](docs/decisions.md#d-225)). 0.1.10 brings the newer one, for two security fixes:

- **kernel 7.3.9**, which has the fix for CVE-2026-145930 ("Dirty Wrap", [KI-261](docs/known-issues.md)). 0.1.9 closes the way to the flaw,
  but not on PCs whose network card needs the module `tls`;
- **GRUB 2.12-84**, Fedora's update with 16 security fixes ([D-183](docs/decisions.md#d-183)). Check SB-5 warns on every PC until it has this GRUB.

It should follow 0.1.9 soon, so nothing goes into it that does not need to be there.

## Where it stands

- **Pull request 260** brings the base and what it needs into `dev`. 0.1.9 is tagged (`v0.1.9`), and its thread needs nothing more from
  `dev` on the old base. If 0.1.9 cannot move `stable` (its first start on the development PC decides, [D-226](docs/decisions.md#d-226)), 0.1.10 is the next version for everybody.
- **Branches in it:** `wip/base-45.20261221` (E-479) and `wip/closed-rare-modules` (E-480, D-221, and E-481, D-222: `io_uring` only for root; Steam and Windows programs through a Proton were
  seen to run with it in a VM).
- **Its own work** (E-500): bootupd's record, the programs with root's rights, HORI's keyboard ([record](evidence/M4/0.1.10/base/reviews.md), [D-230](docs/decisions.md#d-230) to [D-234](docs/decisions.md#d-234)).
- **The notes** are drafted in [release/notes-0.1.10.md](release/notes-0.1.10.md). The warning about ASUS boards stays at their top ([KI-276](docs/known-issues.md)).
- **Waiting for the same moment, on their own:** `wip/lying-report-vm` (E-475 to E-477, D-219).
- **Not in it, for the version after it:** `wip/ask-first` (E-482 to E-486 and E-488: more closed modules, the mainboard's bus, passwords before root acts for a program). It is reviewed and seen in VMs, and it changes what
  people notice: a disk with a rare file system, OpenRGB, a VPN with IPsec. 0.1.10 already brings a new kernel and a new GRUB that everybody should take soon, and if a PC goes back to the version before, both are lost
  with it. So the two do not travel together. It goes into `dev` once the candidate of 0.1.10 is pinned on a branch of its own.

## Steps, in order

1. **Look once more for a better base** ([D-233](docs/decisions.md#d-233); last looked at 2026-12-22 21:27 UTC: 45.20261221 is still the newest stable one, and the testing one has 7.3.9 too): the kernel that Bazzite's stable has on that day (`build.py` in its repository names it) against `b8aedefa151e`
   ("usb: pci-quirks", the freeze of KI-276) and the fixes of 7.3.10 (KI-278). If a stable Bazzite has both, compare it and take it; otherwise go on with 45.20261221. At the same time look for `hid-fanatecff` in its packages (KI-277).
2. **Pull request 260.** The push of its merge to `dev` gives the first developer builds on the new base. The gentler walk ([D-238](docs/decisions.md#d-238), E-487) is in `dev` already.
3. **The cases of the 1.0 list that touch the base again**, on GitHub's machines with that developer build, because a result counts for the
   version that it was seen with ([release-criteria-1.0.md](docs/release-criteria-1.0.md)): the count of starts, power cuts, a full disk,
   sleep, both updates across the base (from 0.1.8 and from 0.1.9), the installer. The two cases `a-new-grub-with-the-update...` are in
   `lab/edge-cases.py` on `wip/base-0110-grub`, because they need functions of pull request 251: bring them here once that one is merged, with the
   changed `images_grub`. In the new base only root may read the folder of GRUB's file (0700), so root's shell has to look for it.
4. **The version:** raise it to 0.1.10 in the places that [the image and the ISOs](docs/build-and-test.md#the-image-and-the-isos), item 1, names.
5. **The TPM makers' revocation lists** again ([before the run](docs/build-and-test.md#before-the-run)).
6. **The version's boot files and kernel modules** from a lab build of both images
   ([publishing a version](docs/build-and-test.md#publishing-a-version)). The base's kernels are listed for 0.1.10 already; TGOS's own initramfs is not.
7. **The release run**, from the snapshot of 0.1.9: `bash lab/release-all.sh --from m6-protected-0.1.9`. Plan about four hours: 0.1.9's took 3 h 15 min of work. 0.1.9 goes through all its files
   two minutes after each start until it is done (KI-270), so if a login or an attestation is slow in the update or the fallback stage, look first at `tgos-verity-migrate` in the VM's journal.

   **After the whole run**, one after the other and never beside it, because they revert `tgos-dev` too: greenboot is a new version (0.16.7), and the way back was seen only with builds of the
   branch ([list](evidence/M4/0.1.10/base/reviews.md#what-the-vms-showed)). Name the image, since without a name they take another one. Each output must name `greenboot-0.16.7`.

   ```
   bash lab/count-starts-test.sh --from m6-protected-0.1.10 localhost/tgos:0.1.10
   bash lab/updates-back-test.sh --from m6-protected-0.1.10 localhost/tgos:0.1.10
   bash lab/rpmostree-shutdown-test.sh --from m6-protected-0.1.10 localhost/tgos:0.1.10
   ```
8. **Checks that the run does not make:**
   1. A VM that comes from the published 0.1.9, and one that comes from 0.1.8 without 0.1.9 between: after the first start
      `sudo bootupctl status` names GRUB 2.12-84, and at the next protected start SB-5 and K-10 pass.
   2. The case `what-a-program-can-make-the-kernel-load` on the release build.
   3. The journal of each VM run has no line "FILE CORRUPTED" (KI-279). With this kernel one would be a real finding.
   4. `lsmod | grep -w tls` prints nothing after a start on a PC without one of the network cards that need it.
9. **Before the notes are published:** both notes, 0.1.9's too, name KI-233 (a PC whose boot menu ostree still writes). Its row, D-196, E-420 and E-423 are only on the branch of pull request 251; they must be on
   `main` by then.
10. **Publishing**, as for 0.1.9: the tag, the lists for K-10, K-11 and K-12, the start on the development PC ([D-140](docs/decisions.md#d-140)),
   `stable`, the ISO, `main`.
11. **After `stable` has moved:** the guide's way out for 0.1.8 ([install-and-recovery.md](docs/install-and-recovery.md), §7.4) says "until
   0.1.10"; [KI-261](docs/known-issues.md) gets its last line; decide whether the kernels 7.3.5 and 7.3.6 are withdrawn from the lists
   ([changing the base](docs/build-and-test.md#changing-the-base), last paragraph). A withdrawn kernel gives `not_met` to every PC that has
   not updated yet, so not on the first day.
