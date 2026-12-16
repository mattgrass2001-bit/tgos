# E-231: the deployment-pinning prototype (D-115, PROTOTYPE) in a lab VM, steps 1 to 4 (VIRTUAL, 2026-12-16)

The VM case of [HANDOFF-pinning-prototype.md](../../../HANDOFF-pinning-prototype.md), on the prototype exactly at
**d1476ef4278b03dbe4253516673189795fb90612** (PR 130's head when it was fetched with `git fetch origin refs/pull/130/head`; the
branch `claude/project-thread-sai1d1` had been deleted). Level: **VIRTUAL**. **Stopped at step 4, as the HANDOFF says:** the image has
no `fsverity` program, so the migration cannot run as written. Steps 5 to 7 (protected boots, reproducibility, attacks) were not run.

## Step 1: the build (question 1)

[e231-build.sh](e231-build.sh), [e231-build.log](e231-build.log): `lab/image-build.sh --tag localhost/tgos:pin-d1476ef` from a
worktree of the lab's clone at d1476ef (that commit's own `lab/image-build.sh`), 88 s. Image `f957842770a4...`, digest
`sha256:284a0ac66917...`. `localhost/tgos:dev`, `dev-e4595a8`, `dev-bca03ec`, `dev-ca69862` and `0.1.7-lab` kept their ids (the log
shows them before and after).

- The build's reports from the image's `/usr/share/tgos/build/` are in [from-image/](from-image/):
  [initramfs-reproducible.txt](from-image/initramfs-reproducible.txt), [initramfs-tgos.txt](from-image/initramfs-tgos.txt),
  [initramfs-tgos.log](from-image/initramfs-tgos.log), [boot-files.txt](from-image/boot-files.txt),
  [initramfs-programs.txt](from-image/initramfs-programs.txt).
- **Question 1, no:** the base's own dracut command, run again before any TGOS change, gives `cd7455b3223b...`; the base's initramfs
  is `25cacde12b1d...` ([initramfs-reproducible.txt](from-image/initramfs-reproducible.txt)).
- TGOS's initramfs with `tgos-pin` is `4742f54a8fe6...`. The image's file and the build's record name the same digest
  ([initramfs.txt](initramfs.txt), the lab's new `initramfs.txt`), and the image's own `boot-files.json` lists it
  ([boot-files.txt](from-image/boot-files.txt): "5 entries ...; 0 problems"). `lab/image-build.sh` warned that the boot payload
  differs from the base in `/usr/lib/modules/7.3.6-ogc4.1.fc45.x86_64/initramfs.img` only.
- **`bootc container lint` passed** with `enabled = verity` in the image's `/usr/lib/ostree/prepare-root.conf`: "Checks passed: 14",
  "Checks skipped: 1" ([bootc-container-lint.txt](bootc-container-lint.txt)).
- **No `fsverity` program:** `fsverity-utils` is not installed ([initramfs-programs.txt](from-image/initramfs-programs.txt):
  "absent: fsverity"). `composefs-info`, `mkcomposefs`, `sha256sum` and `systemd-pcrextend` are there.
- The image's `kargs.d` adds `systemd.tpm2_measured_os=1` to the protected entry.

## Steps 2 to 4 in the VM ([e231-vm.sh](e231-vm.sh), [e231-vm.log](e231-vm.log))

`tgos-dev` reverted to its snapshot `m6-protected-0.1.8` (Secure Boot, a software TPM), with the lab's trust rule for
`registry.tgos.lab:5000/tgos` and without its daily timer. The image was served there as `tgos:e231` (`sha256:018f39fa74cc...`),
signed with the lab's update key, as `lab/count-starts-test.sh` does.

- **Step 2, the switch:** `bootc switch --enforce-container-sigpolicy` took **585 s** ("Deploying...done (3 minutes)").
  [before-restart.txt](before-restart.txt) (collect-boot.sh on the running 0.1.8): the new deployment's `.ostree.cfs` was written at
  the switch, 56,352,768 bytes, sha256 **`1072df524bf2...`** (0.1.8's were 45 MB); the repository has no `[ex-integrity]` section; the
  running 0.1.8 boot has PCR 11 all zeros.
- **Step 3, the first start in General mode** (GRUB's `next_entry=tgos-general-0`; `tgos-bootentries-finalize` had written that entry
  for the new deployment at the shutdown: "tgos-general-0 <- ostree-2.conf"): 41 s from the restart to a running system, finalization
  included; `ostree-finalize-staged` took 3 min 26 s of wall clock on the switch's shutdown. [general-first-boot.txt](general-first-boot.txt):
  `tgos.mode=general`; `/` is composefs, "composefs: mounted successfully (verity=false)"; **PCR 11 all zeros** (replay and
  `tpm2_pcrread`); `tgos-measure-deployment` skipped ("unmet condition check ConditionSecurity=measured-os") and `tgos-pin-config`
  skipped (not protected). The verdict is `not_met` with K-3, K-4 and IO-1 failing, as on any General boot.
- **The new protected entry carries `systemd.tpm2_measured_os=1`** (`/boot/loader/entries/ostree-2.conf`, the deployment of the
  switch); the old 0.1.8 entry (`ostree-1.conf`) does not. So a PC that updates from 0.1.8 gets the parameter on the new protected
  entry from the image's `kargs.d` (seen in a VM; a protected boot with it was not run).
- **Step 4, the migration:** `fsverity` is absent in the running system too, and so is `fsverity-utils`. The objects have no fs-verity:
  of 500 objects read with the kernel's `FS_IOC_MEASURE_VERITY` (read-only), 0 have it; 443 answer ENODATA (`/sysroot` is btrfs, which
  supports fs-verity: ENODATA means "not enabled"), 56 ENOENT (most likely symlink objects, which `open` follows), 1 ENOTTY. collect-boot.sh's own count needs
  the program, so its "with fs-verity: 0" says nothing by itself. **Stopped here.**

## What this means for the open questions

- **Question 3 (migration):** as built, an existing PC cannot switch fs-verity on: no program, and the repository does not do it at
  deploy time. Another way is needed (for example `FS_IOC_ENABLE_VERITY` from a small tool, or `fsverity-utils` in the image).
- **Protected boot after an update without the migration:** not run. With `enabled = verity` in the initrd and no fs-verity on the
  objects, this is what a PC that updates would meet on its next protected boot (THEORETICAL until run).
- **The audit thread's questions** (the word between `enter-initrd` and `leave-initrd`; a protected boot when the measurement cannot
  run, without a TPM and with attack 7d; how long a boot without a TPM waits) and PR 138's condition for `pins_deployment` (the word
  lands in the initrd and a failed measurement stops a protected boot) **need protected boots: not answered yet.**

## Not shown

Steps 5 to 7; a PC.
