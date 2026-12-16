# E-242: system credentials on the protected and the General entry, in a lab VM (KI-146, D-122, E-241, VIRTUAL)

The lab case of E-241's record ([record](../README.md#lab-case-e-242-virtual-for-the-release-thread)), on `localhost/tgos:dev`
built from `dev` at 750f390 (image `c999b500dcc9...`, served to the VM as `sha256:4ece4dc17840...`). Level: **VIRTUAL**, one run,
2026-12-16 14:45 to 15:13 UTC ([e242.log](e242.log), [e242.sh](e242.sh)). The script was reviewed before its first run, and its
5 points were changed ([review-script.md](review-script.md)). A first run was stopped when the owner restarted the PC
([e242-run1-stopped-by-restart.log](e242-run1-stopped-by-restart.log)); this run started again from the beginning.

**RESULT: 20 of 21 checks ok.** The one that failed found a wrong message of TGOS's kernel-parameter step, not a credential that
got through (below).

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
| 4a: 0.1.8 to the dev image on bootc's path | before the restart the entries are 0.1.8's; after it the new protected entry (`ostree:0`) has `systemd.import_credentials=no`, the old one and both General entries have no such word; the new General entry has the new deployment's `ostree=` path | 2 of 2 |
| 2: the protected entry with the credential | `/proc/cmdline` has the word and `tgos.mode=protected`; systemd says "systemd.import_credentials=no is set, skipping importing of credentials." twice, in the initrd (1.66 s) and after it (4.64 s); "Unit tgos-cred-probe.service could not be found."; no `/run/credentials/@system` and no `/run/systemd/generator.early`; K-6 pass, verdict `met_on_virtual_tpm` | 7 of 7 |
| 3: the General entry of the same deployment, the same credential | `tgos.mode=general`, no word, no notice; the unit loaded from `/run/systemd/generator.early/tgos-cred-probe.service` ("generated") and ran ("Finished tgos-cred-probe.service"); `/run/credentials/@system` holds `systemd.extra-unit.tgos-cred-probe.service` and `systemd.unit-dropin.multi-user.target` | 5 of 5 |
| 4b: 0.1.8 with `cowsay` layered, the daily update to the dev image | 0.1.8 from the lab registry with `cowsay` layered; uupd took rpm-ostree's path ("Using rpm-ostree fallback as system driver"); after the restart the dev image runs with `cowsay`, `/proc/cmdline` has the word, the new protected entry has it and the new General entry does not | 6 of 7 |

## The failed check: a wrong message on rpm-ostree's path

The script expected TGOS's step after the daily update (`tgos-update-kargs`, 0.1.8's, which ran the update) to log that it added the
word ("... changes TGOS's kernel parameters; they were changed on its boot entry as bootc would have done it (+...)"). It logged
instead:

> the loaded update 45.20261207-tgos.0.1.8 went away while its kernel parameters were changed; nothing is loaded from this run

That is not what happened: after the restart the dev image ran, and its protected entry had the word. So the change was made and
the update stayed loaded; the message (an error, level 3) and, by its code, the step's exit status 1 are wrong. In 0.1.8's code the step asks
rpm-ostree for the *staged* deployment again after `rpm-ostree kargs`, and reports "went away" when there is none or its checksum
differs. In this run `rpm-ostree status` after the update showed no staged deployment, so `rpm-ostree kargs` seems to have
written the update as an ordinary pending deployment, no longer "staged" (read from the printed status; the cause was not traced
further). `dev` at 750f390 has the same code (`image/files/usr/libexec/tgos/tgos-update-kargs`, lines 240 to 247). A PC with a
layered package, as the development PC is, takes this path at every update that changes TGOS's kernel parameters. No known-issue
number yet.

## What this shows and what it does not

- Shown (VIRTUAL): with the word, systemd imports no credential, in the initrd and after it, and a unit given by the firmware's
  OEM strings does not exist on the protected boot; without it (General) the same credential adds and starts the unit. Both update
  paths put the word on the new protected entry only.
- Not shown: a real PC's firmware strings; `systemd.set_credential` on the command line, qemu's fw_cfg, the initrd's `/.extra` and
  the ESP's credentials (only SMBIOS was given; systemd's source reads all of them after the same check); the wrong message's cause.
