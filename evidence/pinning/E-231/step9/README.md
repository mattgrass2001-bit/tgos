# E-231 step 9: an ISO install of the same pin build (VIRTUAL, 2026-12-16)

The users' install path: Anaconda's `ostreecontainer` from the ISO, which does not run bootc's own install (step 6). The LAB unattended
ISO of `localhost/tgos:pin-c4ebea4` (step 8b's build), made with c4ebea4's `lab/image-iso.sh --iso-unattended --out` into a new folder
(248 s, 6,952,390,656 bytes; never published, deleted after the run; [image-iso.log](image-iso.log), [iso-evidence/](iso-evidence/)),
installed into a **new** lab VM `e231-iso` with an empty 64 GB disk and a fresh software TPM, Secure Boot on. **VIRTUAL**, one run,
20:24 to 20:48 UTC. [e231-9.sh](e231-9.sh), [e231-9.log](e231-9.log); the script was reviewed with step 8b's
([review](../review-scripts-8b-9.md)).

## Before the first start: the installed disk, read offline and read-only ([3-installed-disk.txt](3-installed-disk.txt))

The installer powered the VM off after 1011 s. The disk, converted to a raw copy and its btrfs root mounted read-only
(`ro,rescue=nologreplay`, a loop with an offset; the copy deleted afterwards):

- The repository config has **no `[ex-integrity]` section** (only `[core]`, `[sysroot]`, a `remote "default"` to the installer's
  `/run/install/repo/container`), and the config file has no fs-verity.
- **No object has fs-verity: every regular object was measured** (`FS_IOC_MEASURE_VERITY`, read-only): `.file` 172,207, `.dirtree`
  50,621, `.dirmeta` 90, `.commit` 259, all ENODATA; 17,477 symlinks.
- The deployment's `.ostree.cfs`: no fs-verity; 56,356,864 bytes; **sha256 `c7268343576567c2a2dc9eaf1a842601094dd3ca8d083049e4a3bbeafc3b94ed`**.
- The origin: `ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable` (the installer's update source).

| | ISO install (step 9) | Update from 0.1.8 (step 8b) |
|---|---|---|
| ostree commit (deployment folder) | `9625af2768605b05...` | `aaaff1499c35798b...` |
| `.ostree.cfs` sha256 | **`c7268343576567c2a2dc9eaf1a842601094dd3ca8d083049e4a3bbeafc3b94ed`** | **`c7268343576567c2a2dc9eaf1a842601094dd3ca8d083049e4a3bbeafc3b94ed`** |
| fs-verity before the first start | none, on any object or the image | none (0.1.8's objects; the new ones too, no setting) |

**The ISO install and the update give the same `.ostree.cfs`**, although their commits differ (question 2 on the ISO path).

## The starts

| | 4. First start (after MokManager), protected ([4](4-first-start.txt)) | 6. Protected, after the migration ([6](6-protected-after.txt)) |
|---|---|---|
| it came up | yes | yes |
| `tgos-pin-config` | "...has no fs-verity yet (tgos-verity-migrate has not finished): composefs without fs-verity on this start"; prepare-root "verity=false" | (fs-verity required); prepare-root "verity=true" |
| `/` | without `verity=require` | **`verity=require`** |
| PCR 11 | `enter-initrd`, **`tgos-deployment:composefs:cfs-sha256:c7268343...`**, `leave-initrd`, `sysinit`, `ready`; replay = PCR 11 | `enter-initrd`, **`tgos-deployment:composefs-verity:cfs-sha256:c7268343...`**, `leave-initrd`, `sysinit`, `ready`; replay = PCR 11 |
| PCR 0-7 and 9 from the firmware log | all equal | all equal |
| persistent handles / NV indexes | `0x81010001`, `0x81010016` / `0x1C00002`, `0x1C00016`, `0x1C08000`; no SRK key file | the same |
| measured-OS units | `systemd-tpm2-setup-early`, `systemd-tpm2-setup`, `systemd-pcrproduct` skipped (`measured-os`), `systemd-pcrnvdone` skipped | the same |
| K-11 | fail, not counted: mode `composefs` | fail, not counted: "no published list names the deployment c7268343..."; mode `composefs-verity` |
| verdict | `met_on_virtual_tpm` | `met_on_virtual_tpm` |

The VM's TPM is a fresh one (`vm-create.sh`); its two persistent handles and three NV indexes come from the lab's TPM setup, as in step 8b.

**tgos-verity-migrate** ([5-migration.txt](5-migration.txt)): started 9.1 s into the first start; "ex-integrity.fsverity = maybe (was
unset)", post-copy, "done; the next protected start mounts the deployment with fs-verity required"; 1 min 4 s of wall clock, 20.4 s of
CPU, 2 GB memory peak; afterwards `fsverity=maybe` and the `V` flag on `.ostree.cfs`. In the start after it: "the deployment's files
have fs-verity already". **A protected start during the migration was not possible**: it had ended before the script asked
([4b-not-possible.txt](4b-not-possible.txt)).

## PR 172's deployment record

`lab/record-deployments.sh e231-iso` and `release_judge.py deployments --to 0.1.8` from PR 172's worktree (cdcac1d), on the VM started
again after the run ([deployments-run.log](deployments-run.log)): [deployments.json](deployments.json) names the booted deployment
`9625af27...0`, `tgos` 0.1.8, build id `dev-20261216`, `cfs_sha256` `c7268343576567c2...`, the same as the `sha256sum` in that start;
the VM's `/tmp/tmp.*` folders: 0 before and after; the judge FAILs on the build id only ([release-judge-deployments.txt](release-judge-deployments.txt)).

## What this means

An ISO install, like an update, leaves every object without fs-verity, so its first protected start is not pinned and goes on
(the change's design), and `tgos-verity-migrate` pins it from the next start. The installed `.ostree.cfs` equals the updated PC's, so
one digest per image holds for the two paths tried (an update and an ISO install of the same image). Not shown: a protected start
interrupted by the migration; the interactive ISO; the NVIDIA image; a PC; an install from the published registry image.
