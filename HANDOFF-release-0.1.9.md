# Hand-off: the release of 0.1.9

Written by the release thread on 2026-12-22, 08:30 UTC. This file says what is left before 0.1.9 is released and in which order.
The rules and commands are in [docs/build-and-test.md](docs/build-and-test.md#a-release); this file links to them and does not
repeat them. Delete it when 0.1.9 is released.

## Where it stands

**2026-12-22, 21:00 UTC: steps 1 to 6 are done.** Candidate 4 (`eae9c50b`) passed the release run, and its interactive ISO an
installation by hand (E-286, VIRTUAL). The commit that brings these records into `dev` gets the tag `v0.1.9`. What is left, in order:
the lists for K-10, K-11 and K-12 on `dev`, the development PC's start on the published 0.1.9 ([D-140](docs/decisions.md#d-140),
[D-226](docs/decisions.md#d-226)), `stable`, the update tests against GitHub, `main`, the release page with the ISO's four parts, `iso.yml`.
The text below is older.

- **Code:** `dev` at or after `44da939` holds what 0.1.9 has so far. It includes the shown check SB-5 and the fixed GRUB on the GRUB list
  (E-381, `87e7b650`; the image itself keeps 2.12-83, [D-225](docs/decisions.md#d-225)), tracefs on protected starts (KI-228, `672b188`), one attestation key per verifier (D-182, `ca72ef4`) and
  the desktop's share of graphics memory (KI-245, `4d19dd0`). PR 228 (KI-250, KI-251, `a9a7836`), PR 243 (KI-230,
  `fec1ff47`), PR 245 (KI-252, KI-253, `565a0e2`), PR 248 (posture word v2, D-216, `e902c0f7`), PR 246 (KI-231, `033a7b00`),
  PR 250 (KI-260, D-217, `366fb07a`), PR 252 (D-218, `9855188f`) and PR 249 (KI-254, D-214, `6525fdd9`) are in too. Still open: PR 200 (D-135's documents).
- **`main`:** it has no commit that `dev` lacks since PR 232 merged it in, so the release can bring `main` forward to the tagged
  commit.
- **Lab:** the batch of 2026-12-22 ran on the development PC and stopped at 11:28 UTC. Cases A to I have their records on `dev`,
  in a VM (VIRTUAL). The edge cases of the 1.0 list run on GitHub's machines now (`lab/github/`), not on the PC. The release run
  is planned for the lab window of 2026-12-22, 14:10 to 21:30 UTC.
- **Release notes:** draft in [release/notes-0.1.9.md](release/notes-0.1.9.md). Its placeholders are in capitals with dashes.

## Steps, in order

1. **Choose the commit** of `dev` and push it as `release/0.1.9-candidate-2` (the first candidate, `f241ead5`, lacks KI-254's fix) ([D-065](docs/decisions.md#d-065),
   [what starts what](docs/build-and-test.md#what-starts-what)). The build must be at or after `6525fdd9`, which has every pull request named
   above.
2. **Done:** the version is raised to 0.1.9 ([the image and the ISOs](docs/build-and-test.md#the-image-and-the-isos), item 1).
3. **Done:** the TPM makers' revocation lists were added again on 2026-12-22 ([files](evidence/fetched/tpm-crls-2026-12-22/README.md), [before the run](docs/build-and-test.md#before-the-run)).
4. **List 0.1.9's boot files and kernel modules** before the release build: build both images once, mount them, `add --root`,
   `verify`, commit ([publishing a version](docs/build-and-test.md#publishing-a-version), the paragraphs before step 1). The lab
   host needs Python's zstd module or the `zstd` program.
5. **The release run:** `bash lab/release-all.sh --from m6-protected-0.1.8` ([the run](docs/build-and-test.md#the-run)). New
   since 0.1.8 in it: the deployments for K-11 (E-284) and the check that no service starts again and again (E-285).
6. **Checks for 0.1.9 that no script makes yet.** Each goes into the release run's records:
   1. [D-140](docs/decisions.md#d-140), step 1: step 1 of the
      [counting case](evidence/fixes/count-next-starts/README.md#lab-case-for-the-release-thread-e-273-lab-virtual) on the
      release build. The start is counted (grubenv and PCR 8's log), and `tgos attest` gives K-10's pass and `met_on_virtual_tpm`.
   2. SB-5 and the EFI partition's GRUB (the audit thread's case): update a VM from 0.1.8 to the release, restart twice, and
      record `sudo bootupctl status` and SB-5 after each start. Expected: GRUB stays 2.12-83 and SB-5 warns at every start
      ([D-225](docs/decisions.md#d-225)), and `bootloader-update.service` ends without a failure. The results go to the audit thread. `journalctl -b -u bootloader-update.service` must not say "was not updated" (D-179's room check), and
      `findmnt /boot/efi` must show the EFI partition. Record too whether the VM's db holds Microsoft UEFI CA 2023 (`tgos status`, D-080) and
      `journalctl -b -u bootloader-update.service`. The lab's OVMF holds that certificate (KI-73), so this VM takes bootupd's own
      path; the case without it is step 11.
   3. After a login on the installed VM, `systemctl --user status tgos-desktop-vram` is active (KI-245; in a VM without a
      graphics card's memory it says "Nothing to do").
   4. The build's log names GRUB 2.12-83 and shim 16.1-7, as in 0.1.8 ([D-225](docs/decisions.md#d-225)).
   5. PR 228 is in the build: the fallback stage attests after the new PCR 8 lines of a start with a loaded update.
   6. A full disk's fix ([D-178](docs/decisions.md#d-178)): after a login on the installed VM, `lsattr -d ~/.cache` and
      `sudo lsattr -d /var/lib/plasmalogin/.cache` show the attribute `C`, and `sudo ausearch -m avc -ts boot`, not filtered,
      shows no denial for `chattr`. Expected from the image's policy (`xdm_t`, `unconfined_t`) **[UNTESTED]**. The results go to
      the 1.0 edge-case thread.
   7. Whether 0.1.9's entries in `data/reference/boot-files.json` may get `pins_deployment: true` ([D-115](docs/decisions.md#d-115),
      [D-121](docs/decisions.md#d-121)). Only from this run's own records: on a protected start of the release build the initrd
      measured the `composefs-verity` word, and a protected start stopped when the deployment was changed. Set it by hand, with
      a link to those records, before the list is published ([publishing a version](docs/build-and-test.md#publishing-a-version),
      step 4). The 0.1.9 image carries its own list without it, because the flag comes after the build. So its own
      `tgos status` still shows K-11 and K-13 as unknown, and only a verifier that reads the published list can judge them.
      On the first protected start judged with the flag, record K-11's and K-13's status. It is the first time K-13 judges a
      real word. Until then K-13 stays **[UNTESTED]**.
   8. KI-232 (the 1.0 edge-case thread's, VIRTUAL, cause unknown): if a start waits about 90 s with "Job
      dev-zram0.device/start running", keep that start's whole journal (`journalctl -b -o short-monotonic`) and send it to that
      thread. It was seen once in several hundred starts, at a new version's first start; 0.1.8's lab saw a similar wait (KI-23).
   9. KI-252's link ([D-212](docs/decisions.md#d-212)): on the installed VM, `ls -l /etc/motd.d/boot-status` shows a link to
      `/run/motd.d/boot-status`, and that file holds greenboot's line of this start. `sudo ausearch -m avc -ts boot -i` and
      `sudo journalctl -b -k --grep "avc:  denied"`, both kept whole, show no denial that names `motd` or `boot-status`
      **[UNTESTED]** with SELinux. The results go to the recovery thread (the owner's update and recovery edge cases).
   10. Posture word v2 ([D-216](docs/decisions.md#d-216)): `lsinitrd` of the TGOS initramfs lists `amdgpu.ko`, and on a protected
       start `journalctl -b -u tgos-measure-deployment` shows `tgos-posture:v2;`. Record K-13's status. The results go to the
       audit thread.
   11. **Before the tag:** the case a-firmware-without-the-2023-certificate on GitHub's machines (the 1.0 edge-case thread) on a
       developer build at or after `366fb07a` ([D-217](docs/decisions.md#d-217), KI-260): the image's GRUB on the EFI partition in place of an older one, the unit's
       journal with bootupd's static-config migration, `ostree config get sysroot.bootloader` before and after, and on the next
       protected start K-10 and the count. Its result fills RELEASE-RUN-KI260-LEVEL. If K-10 or the count fails there, 0.1.9 is
       not tagged with PR 250. The first half passed on `366fb07a` (VIRTUAL): 2.12-81 became 2.12-83, and the next protected start gave K-10's pass and
       `met_on_virtual_tpm`. Left: a PC with an older installation's boot menu, and a counted start.
   12. The mark for fs-verity ([D-214](docs/decisions.md#d-214)): on the installed VM, two to five minutes after a start, `ls -l` of the running
       deployment's `.ostree.cfs` shows a `t` in its mode and `journalctl -u tgos-verity-migrate` says "marked"; `systemctl status
       tgos-verity-migrate.path` is active. The first start of an update from 0.1.8 or of a new installation is measured as `composefs` (K-11: not
       pinned), and a protected start after the mark as `composefs-verity`. So step 7 above needs the second protected start.
   13. **A gate** (KI-261, [D-220](docs/decisions.md#d-220)): the case `what-a-program-can-make-the-kernel-load` on the release build itself (GitHub's machines, without `on-this-checkout`)
       passes: no program makes the kernel load `tls`. The build's log has the line `modules-check: no program can make the kernel load ...`.
7. **Records:** experiment row E-286 (the release thread's block), `evidence/M5/0.1.9/`, [docs/status.md](docs/status.md), and
   the notes' placeholders.
8. **Publishing** ([publishing a version](docs/build-and-test.md#publishing-a-version)):
   - The owner said on 2026-12-22 that 0.1.9 may be released once it passes all relevant tests and is stable. So the tag waits for steps 5 to 7,
     and `stable` also for the next point.
   - Step 5 there needs the owner, too: the development PC runs the published 0.1.9 and gives K-10's pass and `met` on a counted
     protected start before `stable` moves ([D-140](docs/decisions.md#d-140)). It has added packages, so D-140's
     `rpm-ostree rebase` applies.
   - The ISO comes in four parts: 0.1.9's ISO with the graphics firmware was 6,685,982,720 bytes in E-283, too big for three parts
     under 2 GiB. The guide's §2 on `main` needs four parts in every line, then `python3 -I .github/scripts/guide-join.py check`.
9. **Bring `main` to the release** ([branches](docs/build-and-test.md#branches)).

## Open points of the release notes

- KI-260: RELEASE-RUN-KI260-LEVEL becomes "VIRTUAL, a VM with the 2011 certificates only" if step 6.11 holds.
- SB-5: 0.1.9 keeps GRUB 2.12-83 ([D-225](docs/decisions.md#d-225)); the notes say so. Step 6.2 checks it.
- D-135's `met` on a PC: only after step 8's PC start. Until then the notes say nothing about it.
- The IMA line (D-133): lab case G of 2026-12-22 started with `ima_policy=critical_data` (VIRTUAL, `c49ddf4`; records merged in PR 239). The device-mapper part stays from the kernel's source.
- The `<uuid>` line has limits that it does not name: a configuration variable in PCR 1 is still sent whole, the verifier's stored
  evidence still holds the UUIDs, and no real firmware log was tried.
- K-11 and K-13: the notes say "shown and not counted" and nothing more until step 6.7's first judged start.
- KI-229 (full disk): keep UNIT unless step 6.6 holds; its result may raise the login screen's part to VIRTUAL.
- Raise a level only from the release run's own record. The build record that the notes link, `evidence/M4/0.1.9/iso/artifacts.txt`,
  must be on `main` before the page is published.
