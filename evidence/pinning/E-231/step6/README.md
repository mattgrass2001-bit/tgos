# E-231 step 6: does a fresh install of the same pinning image give the same `.ostree.cfs` as an updated PC? (2026-12-16; the fresh side a lab build fact, the updated side VIRTUAL)

The research note's question 2: K-11's published list works only if every PC that deploys a release's image gets the same
`.ostree.cfs`, so that a release can publish one digest per image. [e231-step6.sh](e231-step6.sh), [e231-step6.log](e231-step6.log).

- **Fresh side, a lab install to a disk image (a lab build fact: the image was never started):** `localhost/tgos:pin-d1476ef` installed by the lab's own bootc-image-builder path,
  `lab/image-iso.sh --qcow2` with `--out` into a new folder and `EVID` set ([image-iso.log](image-iso.log),
  [image-iso-evidence/](image-iso-evidence/)): 1005 s. dev's `lab/image-iso.sh` (750f390) was used because the prototype's own (d1476ef)
  has no `--out` and would have written into the released 0.1.8 folder; its qcow2 type is bootc-image-builder's install of the image,
  which the TGOS scripts change only by the lab login (the lab SSH key is left out of the copied config). The build's manifest summary
  labels its two inline files "kickstart written to the ISO"; for a qcow2 they are the config's `customizations.files` (the sshd and
  sudoers lines), not a kickstart. The qcow2 was converted to a
  sparse raw file and its fourth partition, **btrfs**, mounted read-only (`ro,rescue=nologreplay`, a loop with an offset, inside the
  lab container; no host disk named) ([fresh-partitions.json](fresh-partitions.json)).
- **Updated side (VIRTUAL):** `tgos-dev` from the offline snapshot `e231-migrated` (0.1.8 switched to `registry.tgos.lab:5000/tgos:e231`,
  then case B's migration), started; the booted e231 deployment's `.ostree.cfs` copied out over ssh.

## Result

| | Fresh install ([fresh-deployment.txt](fresh-deployment.txt), [fresh-commit.txt](fresh-commit.txt)) | Updated VM ([updated-deployment.txt](updated-deployment.txt)) |
|---|---|---|
| origin | `ostree-image-signed:docker://localhost/tgos:pin-d1476ef` | `ostree-image-signed:docker://registry.tgos.lab:5000/tgos:e231` |
| ostree commit | `5c1329afe75283ce...` | `b015ea757fa96f5f...` |
| ContentChecksum | `4040a5e892c59948...` | `4040a5e892c59948...` |
| commit metadata keys | `ostree.container.image-config`, `ostree.importer.version`, `ostree.manifest`, `ostree.manifest-digest`; no `ostree.composefs.digest.v0` | the same four, the same absence |
| `.ostree.cfs` | 56,352,768 bytes, **sha256 `1072df524bf22c626472168b65e2a8aad2cfa80dc57fdb0e679e7388f51b7225`** | 56,352,768 bytes, **the same sha256** |

**The two `.ostree.cfs` are byte for byte the same**, although the commits differ: the commit checksum covers the commit's metadata,
while the content checksum and the composefs image are the same. Which metadata value differs was not recorded (only the key names
were printed); the two images' manifest digests differ (the local image `sha256:284a0ac66917...`, step 1; the registry copy
`sha256:018f39fa74cc...`, step 2), and `ostree.importer.version` may differ too (the fresh install was imported by the image's own bootc,
the updated VM's by 0.1.8's). `composefs-info dump` of both: 274,578 entries each, no line differs, the same paths in the same order
([dump-diff-summary.txt](dump-diff-summary.txt), [dump-diff.txt](dump-diff.txt) is empty). It is also the digest that the initrd
measured in case A and step 5 (`1072df524bf2...`).

## What bootc's install does about fs-verity (the same fresh image, read-only; [e231-step6b.sh](e231-step6b.sh), [e231-step6b.log](e231-step6b.log))

- The bootc-image-builder log (in the lab, `bib-qcow2-lab-20261216T190557Z.log`) shows the stage `org.osbuild.bootc.install-to-filesystem`;
  it has no line about fs-verity.
- The root filesystem is btrfs.
- The repository config has `[ex-integrity] fsverity=true`.
- FS_IOC_MEASURE_VERITY (read-only): the config file itself has fs-verity; all 200 of a random sample of 200 (seed 231) of the 223,135
  regular objects have fs-verity (the other 222,935 were not checked); the deployment's `.ostree.cfs` has fs-verity.

So a `bootc install-to-filesystem` of this image (bootc-image-builder's qcow2), not started, has fs-verity on the config file, on the
sampled objects and on `.ostree.cfs`, and the setting on. bootc 1.17.1's install calls `ensure_verity` when the image's
`prepare-root.conf` asks for verity, and that function enables fs-verity on every regular object, sets `ex-integrity.fsverity = true`
and enables fs-verity on the config file as its "done" flag ([excerpt](bootc-1.17.1-source.txt), read from bootc's source, not traced
in this run). TGOS's users install from the ISO, whose Anaconda deploys with `ostreecontainer` and does not run bootc's install
(`image/installer/protected-kargs.ks`); whether such an install has fs-verity was not checked, so this record does not show that
fresh installs need no migration. An install onto a filesystem without fs-verity (for example xfs) was not tried.

The raw image survived step 6's own cleanup through a hard link made by hand during step 6 (to `/srv/tgos-lab/work/e231-step6-keep/`,
between 19:22:46 and 19:23:55 UTC, named only in e231-step6b.sh's header); step 6b read it read-only and deleted it at 19:24:28.

Not shown: a start of the fresh install; an ISO install (Anaconda's `ostreecontainer`), its `[ex-integrity]` setting and its objects
**[UNTESTED]**; every object of the fresh install measured (only a sample); whether CI can compute the `.ostree.cfs` digest from the image
alone (question 2's last part) **[UNTESTED]**; a second fresh install (on another day or machine); an install from the published
registry image; the NVIDIA image; a PC.
The disk image and the copies were deleted after the run.

An independent review of the step 6 and step 8 records found 9 points, all confirmed and changed ([review](../review-step6-step8.md)).
