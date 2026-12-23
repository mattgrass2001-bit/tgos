# E-242: system credentials on the protected and the General entry, in a lab VM (KI-146, D-122, E-241, VIRTUAL)

The lab case of E-241's record ([record](../README.md#lab-case-e-242-virtual-for-the-release-work)), on `localhost/tgos:dev`
built from `dev` at 750f390 (image `c999b500dcc9...`, served to the VM as `sha256:4ece4dc17840...`). Level: **VIRTUAL**, one run,
2026-12-16 14:45 to 15:13 UTC ([e242.log](e242.log), [e242.sh](e242.sh)). The script was reviewed before its first run, and its
5 points were changed ([review-script.md](review-script.md)). An independent review of these records found 9 points, all
confirmed and all changed ([review.md](review.md)). A first run was stopped when the PC was restarted by hand
([e242-run1-stopped-by-restart.log](e242-run1-stopped-by-restart.log)); this run started again from the beginning.

**RESULT: 20 of 21 checks ok.** The one that failed found a wrong message of TGOS's kernel-parameter step, not a credential that
got through (below, [KI-165](../../../../docs/known-issues.md)). Step 4b was also the first run of that step (D-060) with the real
rpm-ostree on a version whose `kargs.d` adds a word.

## The setup

The lab VM `tgos-dev`, reverted to its snapshot `m6-protected-0.1.8` (Secure Boot, a software TPM), following the lab registry
(`registry.tgos.lab:5000/tgos:e242`, signed with the lab's update key) without its daily timer. The credential was given to qemu as
two SMBIOS type 11 strings:
- `io.systemd.credential.binary:systemd.extra-unit.tgos-cred-probe.service=<base64>`: a oneshot unit that runs `/usr/bin/true`;
- `io.systemd.credential.binary:systemd.unit-dropin.multi-user.target=<base64>`: `[Unit] Wants=tgos-cred-probe.service`. An extra
  unit's `[Install]` section is not applied by systemd's generator, so the drop-in pulls the unit into the start (review F0). The
  lab case's README asked for the unit alone; with it alone, "the unit ran" could not have been seen.

## What was seen

| Step | Seen | Checks |
|---|---|---|
| 5: units that use credentials | the image's `kargs.d` has `systemd.import_credentials=no`; 24 units of the base name `ImportCredential`, `LoadCredential` or `SetCredential`: the gettys, `sshd@`, `systemd-firstboot`, the fsck and quotacheck units, `systemd-journald`, `-networkd`, `-network-generator`, `-resolved`, `-sysctl`, `-sysusers`, the tmpfiles units, `systemd-udev-load-credentials`, `systemd-userdb-load-credentials`, `systemd-vconsole-setup`, `systemd-homed-firstboot` (the full list in the log) | listed; which of them a protected boot starts was not listed |
| 4a: 0.1.8 to the dev image on bootc's path | before the restart the entries are 0.1.8's; after it the new protected entry (`ostree:0`) has `systemd.import_credentials=no`, the old one and both General entries have no such word | 2 of 2 |
| 2: the protected entry with the credential | `/proc/cmdline` has the word and `tgos.mode=protected`; systemd says "systemd.import_credentials=no is set, skipping importing of credentials." twice, in the initrd (1.66 s) and after it (4.64 s); "Unit tgos-cred-probe.service could not be found."; no `/run/credentials/@system` and no `/run/systemd/generator.early`; K-6 pass, verdict `met_on_virtual_tpm` | 7 of 7 |
| 3: the General entry of the same deployment, the same credential | `tgos.mode=general`, no word, no notice; the unit loaded from `/run/systemd/generator.early/tgos-cred-probe.service` ("generated") and ran ("Finished tgos-cred-probe.service"); `/run/credentials/@system` holds `systemd.extra-unit.tgos-cred-probe.service` and `systemd.unit-dropin.multi-user.target` | 5 of 5 |
| 4b: 0.1.8 with `cowsay` layered, the daily update to the dev image | 0.1.8 from the lab registry with `cowsay` layered; uupd took rpm-ostree's path ("Using rpm-ostree fallback as system driver"); after the restart the dev image runs with `cowsay`, `/proc/cmdline` has the word, the new protected entry has it and the General entry titled `(ostree:0)` does not | 6 of 7 |

Which General entry belongs to which deployment: the script's listing cut each entry's `ostree=` path at 60 characters. 0.1.8 and the
dev image have the same kernel and initrd, so both deployments have the same boot checksum, and the cut removed the serial (`/0` or
`/1`) that tells them apart. So the listing's check "the new deployment's General entry (same `ostree=` path)" could not tell the
new deployment's General entry from the old one's of the same boot version; it would only have caught a General block from before
the update (another `boot.N`). For 4a, step 3 shows it instead: GRUB's `next_entry=tgos-general-0` started `.../0`, the same
deployment as the protected start of step 2 (both full command lines are in the log). For 4b the General entry was identified by its
title only. A later run should compare the whole `ostree=` value.

## The failed check: a wrong message on rpm-ostree's path (KI-165)

The script expected TGOS's step after the daily update (`tgos-update-kargs`, 0.1.8's, which ran the update) to log that it added the
word ("... changes TGOS's kernel parameters; they were changed on its boot entry as bootc would have done it (+...)"). It logged
instead:

> the loaded update 45.20261207-tgos.0.1.8 went away while its kernel parameters were changed; nothing is loaded from this run

The version in it is the dev update's: the dev image built in the lab carries 0.1.8's version label (45.20261207-tgos.0.1.8), and the
step names the deployment that was loaded before `rpm-ostree kargs`.

That is not what happened: after the restart the dev image ran, and its protected entry had the word. So the change was made and
the update stayed loaded; the message (an error, level 3) is wrong. By its code the step then exits with 1; the drop-in runs it as
`ExecStopPost=-...`, so `uupd.service` still succeeded (exit 0 in the log), and the step did not note the update as followed.

Why it said so is not shown. After `rpm-ostree kargs` the step asks rpm-ostree again for the *staged* deployment and reports "went
away" in two cases (`tgos-update-kargs`, lines 240 to 247): no staged deployment, or a staged one whose checksum differs from the one
read before. The log cannot tell which: the script printed `rpm-ostree status` filtered for a lower-case `staged`, and plain
`rpm-ostree status` prints no such word for a staged deployment (rpm-ostree 2026.3 shows `Staged:` only with `-v`; E-145's full plain
status of a staged update has none either). The three deployments listed fit both cases. No `rpm-ostree status --json` was kept, so
the loaded deployment's `checksum`, `base-checksum`, `staged` and `serial` before and after the call are not known, and the VM has
since been reverted. Either case differs from what E-130's source reading and its test stand-in assume (`tests/test_update_kargs.py`:
staged again, with the same checksum). One reading of rpm-ostree's source, that `rpm-ostree kargs` on a deployment with a layered
package composes the layered commit again (a new checksum, the same base checksum, still staged), would give the second case; this
run neither confirms nor refutes it. A later run should keep `rpm-ostree status --json` before and after the step.

`dev` at 750f390 has the same code. The same code runs at each such update on a PC with local rpm-ostree changes, as the development
PC has, so the message is expected there too **[UNTESTED]** (one VM run, the cause not traced). Filed as
[KI-165](../../../../docs/known-issues.md); `tgos status` was not run after 4b's restart.

## What this shows and what it does not

- Shown (VIRTUAL): with the word, systemd imports no credential, in the initrd and after it, and a unit given by the firmware's
  OEM strings does not exist on the protected boot; without it (General) the same credential adds and starts the unit. Both update
  paths put the word on the new protected entry only.
- Not shown: a real PC's firmware strings; `systemd.set_credential` on the command line, qemu's fw_cfg, the initrd's `/.extra` and
  the ESP's credentials (only SMBIOS was given; systemd's source reads all of them after the same check); which of the 24 units a
  protected start runs; the wrong message's cause; `tgos status` after 4b.
