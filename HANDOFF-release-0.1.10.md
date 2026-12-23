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

- **The base is on `dev`** since 2026-12-22, 22:34 UTC (pull request 260, `6294a11e`). 0.1.9 is released (`stable` moved the same day at 22:05 UTC), and the work on it needs nothing more from
  `dev` on the old base.
- **Branches in it:** `wip/base-45.20261221` (E-479) and `wip/closed-rare-modules` (E-480, D-221, and E-481, D-222: `io_uring` only for root; Steam and Windows programs through a Proton were
  seen to run with it in a VM).
- **Its own work** (E-500): bootupd's record, the programs with root's rights, HORI's keyboard ([record](evidence/M4/0.1.10/base/reviews.md), [D-230](docs/decisions.md#d-230) to [D-234](docs/decisions.md#d-234)).
- **The notes** are drafted in [release/notes-0.1.10.md](release/notes-0.1.10.md). The warning about ASUS boards stays at their top ([KI-276](docs/known-issues.md)).
- **Waiting for the same moment, on their own:** `wip/lying-report-vm` (E-475 to E-477, D-219).
- **Not in it, for the version after it:** `wip/ask-first` (E-482 to E-486 and E-488: more closed modules, the mainboard's bus, passwords before root acts for a program). It is reviewed and seen in VMs, and it changes what
  people notice: a disk with a rare file system, OpenRGB, a VPN with IPsec. 0.1.10 already brings a new kernel and a new GRUB that everybody should take soon, and if a PC goes back to the version before, both are lost
  with it. So the two do not travel together. It goes into `dev` once the candidate of 0.1.10 is pinned on a branch of its own.

## Steps, in order

1. **Look once more for a better base** ([D-233](docs/decisions.md#d-233); last looked at 2026-12-23 10:54 UTC: 45.20261221 is still the newest stable one, and the testing one has 7.3.9 too): the kernel that Bazzite's stable has on that day (`build.py` in its repository names it) against `b8aedefa151e`
   ("usb: pci-quirks", the freeze of KI-276) and the fixes of 7.3.10 (KI-278). If a stable Bazzite has both, compare it and take it; otherwise go on with 45.20261221. At the same time look for `hid-fanatecff` in its packages (KI-277).
2. **Done:** pull request 260 is merged. The push of its merge to `dev` gives the first developer builds on the new base. The gentler walk ([D-238](docs/decisions.md#d-238), E-487) is in it.
   Pull request 267 ([KI-235](docs/known-issues.md): the journal of a start on a full disk) is in it since 2026-12-23. TGOS's icon in Plasma's list of icons (E-522) comes with the version's own pull request, 269.
3. **The cases of the 1.0 list that touch the base again**, on GitHub's machines with that developer build, because a result counts for the
   version that it was seen with ([release-criteria-0.9.md](docs/release-criteria-0.9.md)): the count of starts, power cuts, a full disk,
   sleep, both updates across the base (from 0.1.8 and from 0.1.9), the installer. The cases `a-new-grub-with-the-update` and
   `a-new-grub-with-the-update-and-the-2011-certificates` are in `lab/edge-cases.py` now; they start from a published version ("from-0.1.9", "from-0.1.8").
4. **Done:** the version is raised to 0.1.10 ([the image and the ISOs](docs/build-and-test.md#the-image-and-the-isos), item 1). `TGOS_RELEASED` in `image/Containerfile` is 2026-12-23; correct it if the release run is later.
5. **Done, unless the pin is later than 2026-12-24:** the TPM makers' revocation lists ([before the run](docs/build-and-test.md#before-the-run)). Fetched again on 2026-12-23: every
   file is the same as on 2026-12-22, so `data/tpm-roots/revoked.json` stays ([record](evidence/fetched/tpm-crls-2026-12-22/README.md)).
6. **Done:** the version's boot files and kernel modules ([publishing a version](docs/build-and-test.md#publishing-a-version)), at the second attempt. TGOS's own initramfs of both
   editions was first read from the developer builds of `6294a11e`, which still called themselves 0.1.9. The initramfs holds that number, so the list was wrong and the release run failed
   (E-505, [the difference](evidence/M4/0.1.10/second-trial/initramfs.txt)). The digests now come from the builds of `9fc421af`, and the images of the release run have the same ones. Bazzite's own
   initramfs, which stood there for the base change, is no longer listed for 0.1.10, because 0.1.10 never ships it.
7. **Done:** the release run of candidate 4 (`release/0.1.10-candidate-4`, `9647aeef`) passed every step on 2026-12-23 (E-509), [run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51347325272). Candidate 3 (`3b7be172`) passed every step on 2026-12-23 (E-506), and so did the three tests after it. It is not published: on its code an update was gone after 2 of 64 restarts
   ([KI-284](docs/known-issues.md), E-508). Candidate 4 adds the repair of that and the one of Homebrew's programs (KI-324), and nothing else that goes into the images. How a run is started: from the snapshot of 0.1.9, on GitHub's machines: a line `0.1.9` in `lab/github/release.txt` on the candidate's branch
   ([how](docs/build-and-test.md#the-release-run-on-githubs-machines)). It makes the run and, on a second machine, the three tests below, so it needs no hours on
   the development PC. If that does not work, in the lab: `bash lab/release-all.sh --from m6-protected-0.1.9`. Plan about four hours: 0.1.9's took 3 h 15 min of work. 0.1.9 goes through all its files
   two minutes after each start until it is done (KI-270), so if a login or an attestation is slow in the update or the fallback stage, look first at `tgos-verity-migrate` in the VM's journal.

   In the lab, **after the whole run**, one after the other and never beside it, because they revert `tgos-dev` too: greenboot is a new version (0.16.7), and the way back was seen only with builds of the
   branch ([list](evidence/M4/0.1.10/base/reviews.md#what-the-vms-showed)). Name the image, since without a name they take another one. Each output must name `greenboot-0.16.7`.

   ```
   bash lab/count-starts-test.sh --from m6-protected-0.1.10 localhost/tgos:0.1.10
   bash lab/updates-back-test.sh --from m6-protected-0.1.10 localhost/tgos:0.1.10
   bash lab/rpmostree-shutdown-test.sh --from m6-protected-0.1.10 localhost/tgos:0.1.10
   ```
8. **Done: checks that the run does not make**, with the developer build of `9fc421af`, whose content is candidate 3's but for the build's name and the corrected list. What candidate 4 changes was tried again on a build of its own (E-508) ([what was seen](evidence/M4/0.1.10/cases/README.md); all VIRTUAL). For item 4: the start itself loads none of the closed modules, and `tls` is one of them ([output](evidence/M4/0.1.10/cases/release-build/what-a-program-can-make-the-kernel-load.txt)). For item 6: the pictures of E-522 in [DEVELOPMENT.md](DEVELOPMENT.md).
   1. A VM that comes from the published 0.1.9, and one that comes from 0.1.8 without 0.1.9 between: after the first start
      `sudo bootupctl status` names GRUB 2.12-84, and at the next protected start SB-5 and K-10 pass.
   2. The case `what-a-program-can-make-the-kernel-load` on the release build.
   3. The journal of each VM run has no line "FILE CORRUPTED" (KI-279). With this kernel one would be a real finding. The cases of `lab/edge-cases.py` print the count
      for each start.
   4. `lsmod | grep -w tls` prints nothing after a start on a PC without one of the network cards that need it.
   5. `full-disk` and `the-login-screen-on-a-full-disk --rounds 10` on the release build: the change for full disks (KI-235) was seen in VMs with the old base only.
   6. TGOS's icon in the menu or in a notice, in a picture of a VM with the release build (E-522).
9. **Publishing** ([the steps and commands](docs/build-and-test.md#publishing-a-version)). The tag and `stable` each need the maintainer's word ([D-140](docs/decisions.md#d-140)). It was given on 2026-12-23
   for the case that KI-284 does not show again. It did, and it is repaired in candidate 4: candidate 4 passed its release run (E-509), and no update was lost in 176 restarts with the repair (E-508). So the tag may be made. The start on the development PC still comes before `stable`. In this order:
   1. the unit tests on the final commit of the release line: `tests.yml` runs only for a pull request, so open one from the records' branch into `release/0.1.10-candidate-4`, and close it when the tag is there;
   2. the tag `v0.1.10` on that commit. The release line takes this file, the notes and the records from the pull request that follows #288, and nothing that goes into the images.
       0.1.10 is signed as 0.1.9 was, with GitHub's secret `TGOS_SIGNING_KEY`, which stays until 0.1.10 is on `stable` ([D-360](docs/decisions.md#d-360));
   3. on `dev`: the lists for K-10, K-11 and K-12;
   4. the start on the development PC, which gives the sentence PC-START in the notes. The page's text comes from the notes with it, so from a later commit than the tag, as for 0.1.9;
   5. `stable`, then the update test `published-0.1.9` in `lab.yml`;
   6. the release page: a draft with the four parts and a `SHA256SUMS`, then public ([the commands of 0.1.8](evidence/M4/0.1.8/iso/publication.txt)). The installer is the artifact `installer` of run 51347325272, which
      **GitHub deletes two weeks after the run**; it cannot be built again bit for bit (KI-40);
   7. `main`: merge the tag, not `dev`, into a branch from `main`, and open a pull request, as for 0.1.9 (#266). Ten documents conflict with main's later wording; `9e5d8c05` on `dev` solved the same rewrite. Merge the tag into `dev` too;
   8. `iso.yml` on `main`, which needs the public page and the checksum file on `main`;
   9. the guide's section 2 names the new installer: a pull request of its own into `main`, which starts `guide-join.yml` on the published parts.
10. **After `stable` has moved:** the guide's way out for 0.1.8 ([install-and-recovery.md](docs/install-and-recovery.md), §7.4) says "until
   0.1.10"; [KI-261](docs/known-issues.md) gets its last line; decide whether the kernels 7.3.5 and 7.3.6 are withdrawn from the lists
   ([changing the base](docs/build-and-test.md#changing-the-base), last paragraph). A withdrawn kernel gives `not_met` to every PC that has
   not updated yet, so not on the first day.
