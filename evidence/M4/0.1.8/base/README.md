# TGOS 0.1.8: the new Bazzite base, compared with the old one

The move: TGOS 0.1.7 is built on Bazzite 45.20261125 (kernel 7.3.5-ogc3.1). TGOS 0.1.8 is to be built on Bazzite 45.20261207
(kernel 7.3.6-ogc4.1), desktop and NVIDIA (open modules). This folder holds the lab evidence of the plan's steps 2 and 3
(2026-12-10, VIRTUAL lab, nothing booted).

| File | What it holds |
|---|---|
| `identity.txt`, `logs/*.txt`, `tools/*.sh` | Step 2: the four bases pulled by digest; Universal Blue's signature checked. |
| `diff.txt` | Step 3: old against new base, for everything TGOS depends on. Every statement with its command and output. |
| `logs/compare/` | Step 3: the full output, one file per section, plus package lists, module signers and kernel diffs. |
| `tools/compare/` | Step 3: the scripts. `compare.sh` runs them all. |

Run step 3 again (read-only, about 1.5 minutes):

```sh
MSYS_NO_PATHCONV=1 wsl.exe -d tgos-lab -u root --exec bash -c 'cd /srv/tgos-lab/repo/evidence/M4/0.1.8/base/tools/compare && bash compare.sh'
```

## What was compared

The old and new bases, desktop and NVIDIA, read with `podman image mount` and `podman run --rm --network=none`:

1. The boot chain: shim, MokManager, fallback and GRUB. sha256, Authenticode (the project's `tools/refvalues.py`), signers,
   and whether `data/reference` lists them.
2. Keys: the Universal Blue certificate, the kernel's signature (`sbverify`), the keys built into the kernel, the signer of every module.
3. The kernel: version, the whole configuration, the machine code of every function, and Linux 7.4's AMD IOMMU change bf5bdfd1f8d4.
4. Kernel parameters: `/usr/lib/bootc/kargs.d`, `bazzite-hardware-setup`, every script that runs `rpm-ostree kargs`, and what TGOS's
   K-6 rules say about the new words.
5. User space: every package; bootc, ostree, rpm-ostree, systemd, dracut, uupd, podman, buildah, skopeo.
6. Bazzite's parts that TGOS replaces or checks: ujust recipes, greeting and tips, uupd, update timers, policy.json, the Portal and the
   updater. TGOS's build steps `update-source.py`, `rollback-check.py`, `gen-kargs.py` and `branding.py` were run against each base.
7. The build tools of GitHub's build (the desktop base) against the lab's, and the image labels.

## What changed

- Not changed: shim, MokManager, fallback, GRUB (all in `data/reference` already); the Universal Blue kernel key; the kernel
  configuration options TGOS reads, `CONFIG_LSM` included; bootc, ostree, rpm-ostree, bootupd, dracut; policy.json, the updater's
  config, the rollback helper, the recipes that `rollback-check.py` allows; the five NVIDIA modules and their signer.
- Kernel 7.3.6-ogc4.1: 3 configuration options changed, none of them for security. 1289 of 92403 functions changed their instructions
  (not counting moved addresses and offsets). The AMD IOMMU change of Linux 7.4 is not in it: all 103 AMD IOMMU driver functions have the
  same machine code as before.
- New: both new bases ship `/usr/lib/bootc/kargs.d/10-bazzite-plymouth.toml` with `quiet rhgb`. K-6 counts neither word.
- New: `ujust check-anticheat --unset-kargs` removes `lockdown=integrity`, `iommu.passthrough=0`, `intel_iommu=on` and
  `sysctl.kernel.kexec_load_disabled=1` from the next boot. These are TGOS protected parameters.
- uupd 1.5.10: its configuration moved from `/etc/uupd` to `/usr/lib/uupd`; the effective settings are the same. `uupd-manual.service`
  no longer restarts on failure.
- systemd 262.1 -> 262.2, podman 6.2.0 -> 6.2.1, selinux-policy 45.24 -> 45.28, NVIDIA driver 620.73.04 -> 620.85.02.

## What it means for the move

- No new shim, GRUB, MokManager or key. `data/reference` and `data/wellknown-keys` need at most a provenance note for the new image.
  Users keep their enrolled Universal Blue key.
- The build steps run here pass on the new bases (the reference check: "missing: 0"; rollback-check: 0 findings after
  update-source.py). GitHub's tools now have the lab's podman version.
- Decide about `quiet rhgb`: keep it (and expect it on every 0.1.8 boot line, test vector and lab log) or remove Bazzite's file in the
  build.
- Decide about `check-anticheat --unset-kargs`: document it, override the recipe, or check for it.
- The kernel tables (plan steps 6 to 9) still have to be made for 7.3.6-ogc4.1; nothing seen here changes lockdown, module
  signatures, kexec, the command-line parser or the IOMMU default domain.
- Nothing here booted: the release run has to show the new words on the boot line and the daily update with uupd 1.5.10.
