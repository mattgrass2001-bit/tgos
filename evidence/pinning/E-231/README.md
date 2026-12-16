# E-231: the deployment-pinning prototype (D-115, PROTOTYPE) in a lab VM, steps 1 to 4 and case A (VIRTUAL, 2026-12-16)

The VM case of [HANDOFF-pinning-prototype.md](../../../HANDOFF-pinning-prototype.md), on the prototype exactly at
**d1476ef4278b03dbe4253516673189795fb90612** (PR 130's head when it was fetched with `git fetch origin refs/pull/130/head`; the
branch `claude/project-thread-sai1d1` had been deleted). Level: **VIRTUAL**. **Stopped at step 4, as the HANDOFF says:** the image has
no `fsverity` program, so the migration cannot run as written. Steps 5 to 7 (protected boots, reproducibility, attacks) were not run.
Case A (below) then started the new protected entry without the migration, as an updated PC would: **it does not start.**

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

## Case A: the first protected start after the update, without the migration ([a/](a/))

[e231-a.sh](a/e231-a.sh), [e231-a.log](a/e231-a.log). A first run changed nothing ([log](a/e231-a-run1-no-registry.log),
[script](a/e231-a-run1-no-registry.sh)): the lab registry was not running (it runs inside a job's systemd unit and had stopped with
E-242's), the script did not stop when the switch failed, and an answer of the shutting-down system passed as the restart. The second
run starts the registry, stops unless the switch prints "Queued for next boot", checks that the start from the snapshot is General and
runs `sha256:018f39fa74cc...`, and waits for a new boot id.

- The switch again (`tgos-dev` from `m6-protected-0.1.8` to `registry.tgos.lab:5000/tgos:e231`): 595 s. GRUB's
  `next_entry=tgos-general-0`, the shutdown, the offline snapshot `e231-switched` (cases B and later start from it).
- The start from the snapshot: General, the new image, `next_entry` used up. The new protected entry (`ostree-2.conf`, `ostree:0`)
  has `systemd.tpm2_measured_os=1`, 0.1.8's (`ostree-1.conf`) does not.
- **The ordinary restart into the default entry, the new protected one, does not come up**
  ([console](a/serial-of-the-protected-boot.txt), [picture](a/screen-after-10-minutes.png)). In the initrd `ostree-prepare-root` and
  `tgos-measure-deployment` finish; after the switch of root, 3.5 s into the start:
  "systemd[1]: Failed to execute /sbin/init, giving up: Input/output error", "systemd[1]: Freezing execution."
  There was no error of `ostree-prepare-root`, no emergency target, no fallback to another entry and no restart: 20 minutes later
  the screen was the same ([picture](a/screen-frozen-before-reset.png)). greenboot never ran in that start, so it counted nothing
  there, and the start left no journal (the next start's `journalctl --list-boots` has no entry for it).
- **The way back by hand:** a reset (QMP `system_reset`, as a reset button would), and GRUB showed its menu, because the start before
  had not succeeded. The older entry `TGOS (Bazzite-based) (ostree:1)` ([picture](a/wayback-menu.png)) started 0.1.8 in protected
  mode in 21 s: `met_on_virtual_tpm`, greenboot's health check passed ([way-back-older-entry.txt](a/way-back-older-entry.txt)). Whether
  later failed starts would make GRUB choose the older entry by itself was not tried.

**Inside the failing start** ([e231-a-diag.sh](a/e231-a-diag.sh), [e231-a-diag.log](a/e231-a-diag.log); a first try waited for the
wrong text and is kept, [log](a/e231-a-diag-run1-pattern.log)). From `e231-switched` again: the General start, then
`rd.systemd.break=pre-switch-root` added to the new protected entry's options (lab only), then the restart. systemd's breakpoint opened
a root shell on the serial console after `initrd.target` and before `initrd-cleanup`
([initrd-at-pre-switch-root.txt](a/initrd-at-pre-switch-root.txt), the whole [console](a/serial-of-the-diagnosis-start.txt)):

- `/proc/cmdline` has `tgos.mode=protected` and `systemd.tpm2_measured_os=1` (and the added breakpoint word).
- `ostree-prepare-root`: "composefs: mounted successfully (verity=true)". `/sysroot` is an overlay with `verity=require` and
  `datadir+=/sysroot/ostree/repo/objects`. The initrd's `/etc/ostree/prepare-root.conf` says `enabled = verity`; the image's
  `/usr/lib/ostree/prepare-root.conf` says `enabled = yes`.
- **PCR 11 gets two extensions before the switch of root:** the log has `enter-initrd` (`systemd-pcrphase-initrd`, `--graceful`), then
  `tgos-deployment:composefs-verity:cfs-sha256:1072df524bf22c626472168b65e2a8aad2cfa80dc57fdb0e679e7388f51b7225`
  (`tgos-measure-deployment` through `systemd-pcrextend`). Each record's SHA-256 is the SHA-256 of its string, and the replay from
  zeros, `D021D860C685...`, equals PCR 11 read from `/sys/class/tpm/tpm0/pcr-sha256/11` at that moment. The digest in the word is the
  SHA-256 of the switch's `.ostree.cfs` ([before-restart.txt](before-restart.txt)). The breakpoint lies before `initrd-cleanup`,
  which stops `systemd-pcrphase-initrd` (`leave-initrd`), so the word lands between `enter-initrd` and `leave-initrd`.
- Reading `/sysroot/usr/lib/systemd/systemd` and `/sysroot/usr/lib/os-release` fails: "Input/output error". The kernel says
  "overlayfs: lower file '<object>.file' has no fs-verity digest" (two objects).

What case A shows (VIRTUAL, one VM, one run): a PC updated to this prototype, whose objects have no fs-verity, does not start in the
protected entry at all. PID 1 cannot be read, systemd freezes, and nothing runs: no user space, no attestation, no greenboot. A person
gets back only by resetting the PC and choosing the older entry in GRUB's menu. So the real change must give every object of the
deployment fs-verity before its first protected start, or keep the initrd from requiring it until that is done. PCR 11 does get
extensions in such a start, with the word between `enter-initrd` and `leave-initrd`, but nothing runs that could report them.

## Case B: the migration with ostree's own command, and new objects ([b/](b/))

[e231-b.sh](b/e231-b.sh), [e231-b.log](b/e231-b.log), 16:51 to 17:04 UTC, from the offline snapshot `e231-switched`: **15 of 15 checks
ok.** The script was reviewed before its first run together with C's; 16 points, all acted on ([review](review-scripts-b-c.md)).
The method is ostree's, from ostree 2026.4's source ([excerpts](b/ostree-2026.4-source.txt)), not the image's man page, which names
only the section: `ex-integrity.fsverity` is read as yes, no or maybe, and `ostree admin post-copy` does nothing while it is unset;
with it set, post-copy enables fs-verity on every loose regular object (symlinks skipped, "already enabled" accepted) and then on
every deployment's `.ostree.cfs`. The image has ostree 2026.4, bootc 1.17.1, rpm-ostree 2026.3. The Python ioctl loop
([verity.py](b/verity.py)) only measured (`FS_IOC_MEASURE_VERITY`); its fallback to enable was not needed.

| Step | Seen |
|---|---|
| B3, before (General start of the e231 deployment) | 245,935 regular loose objects (187,375 `.file`, 58,105 `.dirtree`, 90 `.dirmeta`, 365 `.commit`) and 17,714 symlinks; none with fs-verity (ENODATA), nor either deployment's `.ostree.cfs`; the repository config has no `[ex-...]` section; btrfs "Used" 15,925,669,888 bytes |
| B4, `ostree admin post-copy` without the setting | exit 0 after 0.7 s; nothing changed (still 0 of 187,375) |
| B5, `ostree config set ex-integrity.fsverity maybe`, then `ostree admin post-copy` | the setting was written on the read-only `/sysroot` (exit 0, no remount; `/sysroot` was `ro` for both post-copy runs); **post-copy: exit 0 after 454.5 s**; then every one of the 245,935 regular objects has fs-verity (algorithm 1, SHA-256), and so do both deployments' `.ostree.cfs` (e231's and 0.1.8's); btrfs "Used" 17,118,593,024 bytes: **+1.19 GB (+7.5 %)** |
| B5b, the rollback after the migration (HANDOFF step 4) | 0.1.8's General entry (`next_entry=tgos-general-1`) started, `sha256:9a5aacfd78cf...`; then e231's General entry again |
| B6, a second deploy with `maybe` (`bootc switch` to `tgos:e231b`, the prototype with one changed file) | 52 s; the 11 objects it added (1 `.file`, 8 `.dirtree`, 2 `.commit`) all have fs-verity, and so does the new deployment's `.ostree.cfs` |
| B7, the setting removed, a third deploy (`tgos:e231c`, replacing the staged e231b) | 41 s; the 11 objects it added and the new `.ostree.cfs` have **no** fs-verity (ENODATA); the setting put back to `maybe` |
| B8 | the staged deployment removed (`rpm-ostree cleanup -p`); nothing staged, the booted deployment is e231 and its protected entry is `ostree:0`, not redeployed; the VM stopped; the offline snapshot `e231-migrated` |

What case B shows (VIRTUAL, one VM, one run): on an updated PC, `ostree config set ex-integrity.fsverity maybe` and `ostree admin
post-copy` switch fs-verity on for every object and every deployment's composefs image, here in 7.6 minutes for 188,000 file
objects and with 7.5 % more space used on the VM's disk. With the setting kept, a later deploy gives its new objects and its
`.ostree.cfs` fs-verity by itself, so the migration is needed once. Without the setting, a deploy's new objects have none, and (case
A) a protected start that requires verity would then fail: the setting must stay. How long it takes on a real PC's disk was not
measured.

## What this means for the open questions

- **Question 3 (migration):** as built, the image has no `fsverity` program and the repository does not do it at deploy time, but
  ostree's own `ex-integrity.fsverity=maybe` and `ostree admin post-copy` do it (case B): once, if the setting is kept.
- **Protected boot after an update without the migration:** case A: it does not start (`/sbin/init`: Input/output error, systemd
  freezes); the way back is a reset and the older entry in GRUB's menu.
- **The audit thread's questions** (the word between `enter-initrd` and `leave-initrd`; a protected boot when the measurement cannot
  run, without a TPM and with attack 7d; how long a boot without a TPM waits) and PR 138's condition for `pins_deployment` (the word
  lands in the initrd and a failed measurement stops a protected boot): case A shows the word between `enter-initrd` and
  `leave-initrd` in the initrd, in a start that fails for another reason. The rest **needs protected starts that come up: not
  answered yet.**

## Not shown

Steps 5 to 7; a PC; what GRUB or TGOS's start counting does after several failed protected starts.
