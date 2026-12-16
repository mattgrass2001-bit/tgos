# 0.1.8 staged on the development PC, not started (E-148, PHYSICAL, 2026-12-15 13:48 UTC)

As the owner chose on 2026-12-15 ("Publish, then move stable": stage it on the PC with no restart), after GitHub's `stable` had moved
to 0.1.8 (13:45 UTC). **The PC was not restarted. 0.1.8 is staged for its next start and has not been seen running there.** *Later, 2026-12-16:* the
owner restarted the PC at 14:42 UTC and 0.1.8 started ([E-280](first-start-0.1.8-2026-12-16/README.md), PHYSICAL).

**Before.** The PC ran 0.1.7 (`45.20261125-tgos.0.1.7`, digest `sha256:2f3b5121...`, Protected Gaming Mode) from
`ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable`, not held. It has a locally installed package and four requests
of packages the image already holds (E-069), so bootc calls it incompatible and its updates take `rpm-ostree upgrade`. A deployment
was already staged: the same 0.1.7 image, with two kernel arguments more than the running start, `amdgpu.runpm=0` and
`amdgpu.ppfeaturemask=0xFFF7FFFF` (a workaround for the screen that stays dark after sleep, staged before 0.1.8 had its fix). The
running start has no `amdgpu` argument.

**What was done.** `sudo rpm-ostree upgrade`, the way the PC's daily update takes:

- "Pulling manifest: ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable", "Importing: ... (digest:
  sha256:f02beaea5abbe18fb79657f3aa23b8f1a8ecaf6edfc7a9f42f4219ee3829ae73)", 103 layers (3.1 GB), "Staging deployment...done".
  The digest is the one that the lab's release run tested and GitHub signed (`release/tested-images.json`,
  [github-publish.txt](../M4/0.1.8/github-publish.txt)).
- The PC's own package and requests were carried over; the output lists 329 upgraded or downgraded package lines (some twice), one package removed and three added by the new base.
- The new staged deployment replaced the staged 0.1.7 one; the running 0.1.7 stays as it is and is the way back in the boot menu.

**After** (`rpm-ostree status -v`, `rpm-ostree kargs --deploy-index=0`): index 0, staged, `45.20261207-tgos.0.1.8`, digest
`sha256:f02beaea...`, origin `ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable`. Its kernel arguments hold all fifteen
of 0.1.8's protected arguments, as listed in that deployment's own `/usr/lib/bootc/kargs.d/10-tgos-protected.toml` (`lockdown=integrity`
to `tgos.mode=protected`). They also hold the two `amdgpu` arguments of the deployment that was staged before.

**Then, at 13:58 UTC:** `sudo rpm-ostree kargs --deploy-index=0 --delete=amdgpu.runpm=0`, which made the staged deployment again
from the staged 0.1.8 with that one argument less (0.1.8 has its own fix for the dark screen, D-055, which needs runtime power
management). Checked afterwards: index 0 is still staged, `45.20261207-tgos.0.1.8`, digest `sha256:f02beaea...`; its kernel
arguments hold the fifteen protected ones and `amdgpu.ppfeaturemask=0xFFF7FFFF`, and no `amdgpu.runpm=0`; index 1 is the running
0.1.7 (digest `sha256:2f3b5121...`) with no `amdgpu` argument, as before. Undo: `sudo rpm-ostree kargs --deploy-index=0
--append=amdgpu.runpm=0`.

**Not shown:** the start of 0.1.8 on this PC, its verdict and attestation there, and whether the screen comes back after sleep
with 0.1.8's fix.

Left out: the PC's disks (`root=` and `boot=` UUIDs), deployment checksums, and which package the owner installed.
