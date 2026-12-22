# E-258: the deployment pin built into the image (D-115)

Cloud container, `dev` at `2b0cec5`, 2026-12-16. UNIT here; the lab VM runs behind it are E-231 (VIRTUAL, the release
thread's [records](../E-231/README.md)). The change is [D-115](../../../docs/decisions.md#d-115) as built, after the prototype (`d1476ef`, PR 130,
closed) and the lab's answers ([note](../../../research/deployment-pinning.md#what-the-lab-vm-answered-e-231-virtual-2026-12-16)).

## What changes

| Part | Change |
|---|---|
| `image/build/build-initramfs.sh`, `image/build/build.sh` 7c | TGOS builds its own initramfs: Bazzite's dracut procedure plus `tgos-pin`. dracut's log goes to `/var/tmp` (a tmpfs during the build) and is deleted; the image keeps one line, the file's SHA-256 (`initramfs-tgos.txt`), which the build log prints too. The prototype's section 0 (rebuilding the base's initramfs) is gone. |
| `image/build/build.sh` start and 8b | The boot-payload fingerprint leaves out `initramfs.img`. The image's own `boot-files.json` gets the build's initramfs as `image build VERSION` (`bootfiles.own_initramfs_entries`), only for a kernel the list holds for the image and that no entry withdraws, and only when the list lacks that initramfs. |
| `99tgos-pin/tgos-pin-config.sh` | On `tgos.mode=protected` starts, asks for `enabled = verity` only when the deployment's `.ostree.cfs` has fs-verity (`lsattr`'s V flag, `FS_VERITY_FL`); otherwise keeps the initramfs's `enabled = yes`. |
| `99tgos-pin/tgos-measure-deployment.sh`, its unit | Measures the word into PCR 11 on `tgos.mode=protected` starts, with `SYSTEMD_FORCE_MEASURE=1`. `--graceful` only where the firmware has no TPM 2.0 (no ACPI TPM2 table). |
| `99tgos-pin/tgos-pcrphase-initrd.conf`; `systemd-pcrphase-sysinit.service.d`, `systemd-pcrphase.service.d` | systemd's PCR 11 barriers run on `tgos.mode=protected` starts only, in place of `ConditionSecurity=measured-os`, and measure with `SYSTEMD_FORCE_MEASURE=1`. systemd's measured-OS mode stays off, so `systemd-tpm2-setup` and the other measured-os units never run (review B1). |
| `99tgos-pin/tgos-pcr-cap.sh`, `tgos-pcr-cap.conf` | Before every initrd shell: `tgos-emergency` into PCR 11. Where the command line names `tgos.mode=protected` once quotes and backslashes are taken out (RB1-1, [second review](../review-b1/README.md)) and the firmware has a TPM 2.0, the shell does not start if that fails; elsewhere it is tried. Exports `SYSTEMD_FORCE_MEASURE=1`. |
| `image/files/usr/libexec/tgos/tgos-verity-migrate`, its unit | Two minutes into every start, by its timer, after greenboot's check and `tuned` (E-263): if the booted `.ostree.cfs` lacks fs-verity or the repository lacks `ex-integrity.fsverity`, set it to `maybe`, switch fs-verity on for each object without ostree's sysroot lock (in a mount namespace of its own), then run `ostree admin post-copy` for the rest and the composefs images. Idle I/O, nice 19, `MemoryHigh=512M`. If post-copy leaves the image without fs-verity, the deployment is written to `/var/lib/tgos/verity-migrate-tried`, and post-copy does not run again until the next deployment. |
| `image/files/usr/lib/ostree/prepare-root.conf` | The image asks for `verity` at deploy time, so ostree writes every file's digest into `.ostree.cfs`. |
| `image/build/build.sh` 1 | No package is downloaded: `e2fsprogs` (`lsattr`, in the base) instead of `fsverity-utils` (review B2). |
| `src/tgos/policy/checks.py` K-11 | Asks for the whole word `tgos.mode=protected` in systemd's own reading of the line (`systemd_reads_protected`), not for `systemd.tpm2_measured_os`. |
| `lab/image-build.sh`, `lab/release_judge.py` | The build evidence gains `initramfs.txt`; `judge_build` accepts a change below `/usr/lib/modules` only for the one kernel's `initramfs.img`, and only when the image's file has the digest the build recorded. |
| Documents | INV-17, D-115, KI-151, R10, the release steps (`build-and-test.md`), the guide's recovery row, the roadmap, the note's lab answers. The prototype's hand-off file is removed. |

Not taken, with the reasons in D-115: `CrashAction=reboot` (a restart loop in E-231 C), `rd.shell=0` and
`rd.emergency=reboot`.

## Evidence

| File | What |
|---|---|
| [old-code-new-tests.txt](old-code-new-tests.txt) | The new and changed test files on `dev` `24f0820`, before the change. `test_own_initramfs.py` 11 failed; `test_pin_initrd_scripts.py` 33 of 34 failed; `test_verity_migrate.py` cannot be collected (no helper); `test_release_judge.py` 1 failed (the D-115 case; its refusals pass there, as nothing is accepted); `test_deployment_pin.py` 16 failed (K-11's new rule); `test_k10_initrd_command.py` 1 failed (its control now needs no measured-OS word). |
| [review-fixes-old-code.txt](review-fixes-old-code.txt) | The tests for the independent review's points on the change before them (`fb45b6b`): 14 cap cases (RP-2), 5 migration cases (RP-3) and 4 judge cases (RP-5) failed. |
| [release-review-old-code.txt](release-review-old-code.txt) | The tests after the release thread's review, on PR 167's first head (`3b886e6`): 27 initrd-script cases, 3 migration and build cases, 10 K-11 cases and the K-10/K-11 control failed. |
| [planted-faults.txt](planted-faults.txt) | 33 of 33 planted faults caught ([tools/planted_faults.py](tools/planted_faults.py)), 7 of them for the independent review's fixes and 15 for the release thread's. |
| [suite.txt](suite.txt) | The whole unit suite after the change. |

`tests/test_pin_initrd_scripts.py` runs copies of the two initrd scripts in a sandbox. A fake `systemd-pcrextend` stands
in, and a file stands in for the ACPI TPM2 table. Measured with and without a TPM; a failed measurement; the cap on
protected, General and last-word-wins command lines; the cap's failure.

## Review

An independent review (Sonnet, "review this change" brief, [report](review/REPORT.md), [its tests](review/test_rp.py)) found
no high-severity problem. Its points:

| Point | What | Done |
|---|---|---|
| RP-1, medium, not confirmed | `ostree config set` on the read-only `/sysroot` might fail, and the unit then at every start | Not a fault: `ostree config` on the system repository remounts `/sysroot` writable in a mount namespace of its own (ostree 2026.4, `src/ostree/ot-main.c` `parse_repo_option_and_maybe_remount`, read in source), and in E-231 B5 (VIRTUAL) it ended with exit 0 on the read-only `/sysroot` without a remount by hand. The unit itself has not run on a started image (see below). The program's text says so. |
| RP-2, low | The cap read `systemd.tpm2_measured_os` as written only; systemd also takes `-` for `_`, quotes, and values in any case | Fixed: the cap is strict wherever the line names the word at all, in any spelling and with any value, so wherever K-11 can pass. New tests check each spelling, and that every line K-11's own reading takes as on makes the cap strict. |
| RP-3, low/medium | A filesystem whose answer reads as "missing" reruns the whole post-copy at every start | Fixed for every cause: after a post-copy that leaves the image without fs-verity, the deployment is written down and left until the next one. Its premise for ext4 does not hold: without its feature ext4 answers EOPNOTSUPP (Linux `fs/ext4/ioctl.c`), which the program reads as "unsupported" and runs nothing; xfs has no such call (ENOTTY). The reviewer's RP-3 test asks that post-copy never run, even at the first start; the ported tests let the first run happen and refuse the second. |
| RP-4, low | No shell before udev made `/dev/tpmrm0` on a measured start with a TPM 2.0 | Intended (fail closed): [KI-151](../../../docs/known-issues.md). |
| RP-5, low | `judge_build` kept the last of several digest lines | Fixed: exactly one `image:` and one `record:` line, both well formed. That the record sits in the image remains: `judge_build` compares the image with its own build's note, and K-10 judges the initramfs by `boot-files.json`. |

## Review of the image parts (release thread, on PR 167's first head `3b886e6`)

| Point | What | Done |
|---|---|---|
| B1, blocker | `systemd.tpm2_measured_os=1` switches systemd's measured-OS mode on, and in systemd v262 that also starts `systemd-tpm2-setup-early` and `systemd-tpm2-setup`: an SRK at 0x81000001 and an EK at 0x81010001 made persistent where none is, NV indexes for NvPCRs. E-231's protected starts ran both units (software TPM). On a TPM that Windows shares that breaks [CLAUDE.md](../../../CLAUDE.md) rule 5. | Confirmed in v262's source (`src/tpm2-setup/tpm2-setup.c`, the unit files), and wider: `systemd-pcrproduct` (an NvPCR), `systemd-tpm2-clear` (behind `factory-reset.target`), and in an initrd that carried them `systemd-pcrosseparator` (PCRs 0-7, 9, 12-14) and `systemd-pcrnvdone` (PCR 9). Fixed by keeping the mode off: the word is gone from the protected entry; drop-ins run the three PCR 11 barriers on `tgos.mode=protected` starts with `SYSTEMD_FORCE_MEASURE=1` (read first by `efi_measured_os()`), as does `tgos-measure-deployment`; K-11 asks for the whole word `tgos.mode=protected` in systemd's reading. Not yet run: the lab's step 8b compares the TPM's persistent handles and NV indexes before and after a protected start. Never exposed: no release and no PC outside the lab VM had the word. |
| B2, build failure | `fsverity-utils` was installed at build time, but the image is built without network, and a download would tie the release digest to a mirror | Confirmed: both image checks of `3b886e6` failed at `dnf -y install fsverity-utils` (could not resolve the mirror). `tgos-pin-config` reads `FS_VERITY_FL` with `lsattr` (e2fsprogs, in the base; btrfs and ext4 report it); nothing is downloaded. |
| M1 | `bootc install` of an image whose `prepare-root.conf` says `enabled = verity` gives every object fs-verity and sets `ex-integrity.fsverity = true` (bootc 1.17.1, read in source by the release thread), so it fails on xfs or on ext4 without `verity` | Written into D-115's consequences and the install guide (custom partitioning), **[UNTESTED]**. |

Not shown: an image built from this change (the image checks of its pull request build one; the lab's VM runs used the
prototype's image, with the fs-verity migration done by hand); a physical PC. The note's question 2 was answered by the lab's E-231 step 6 (VIRTUAL) after this record was written.
