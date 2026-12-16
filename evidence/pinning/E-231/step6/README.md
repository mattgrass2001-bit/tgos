# E-231 step 6: does a fresh install of the same pinning image give the same `.ostree.cfs` as an updated PC? (2026-12-16)

The research note's question 2: K-11's published list works only if every PC that deploys a release's image gets the same
`.ostree.cfs`, so that a release can publish one digest per image. [e231-step6.sh](e231-step6.sh), [e231-step6.log](e231-step6.log).

- **Fresh side, a lab install to a disk image:** `localhost/tgos:pin-d1476ef` installed by the lab's own bootc-image-builder path,
  `lab/image-iso.sh --qcow2` with `--out` into a new folder and `EVID` set ([image-iso.log](image-iso.log),
  [image-iso-evidence/](image-iso-evidence/)): 1005 s. dev's `lab/image-iso.sh` (750f390) was used because the prototype's own (d1476ef)
  has no `--out` and would have written into the released 0.1.8 folder; its qcow2 type is bootc-image-builder's install of the image,
  which the TGOS scripts change only by the lab login (the lab SSH key is left out of the copied config). The qcow2 was converted to a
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

**The two `.ostree.cfs` are byte for byte the same**, although the commits differ: the commit checksum covers the commit's metadata
(the image reference and manifest digest differ between a local image and the signed registry copy), while the content checksum and the
composefs image are the same. `composefs-info dump` of both: 274,578 entries each, no line differs, the same paths in the same order
([dump-diff-summary.txt](dump-diff-summary.txt), [dump-diff.txt](dump-diff.txt) is empty). It is also the digest that the initrd
measured in case A and step 5 (`1072df524bf2...`).

## What bootc's install does about fs-verity (the same fresh image, read-only; [e231-step6b.sh](e231-step6b.sh), [e231-step6b.log](e231-step6b.log))

- The bootc-image-builder log (in the lab, `bib-qcow2-lab-20261216T190557Z.log`) shows the stage `org.osbuild.bootc.install-to-filesystem`;
  it has no line about fs-verity.
- The root filesystem is btrfs.
- The repository config has `[ex-integrity] fsverity=true`.
- FS_IOC_MEASURE_VERITY (read-only): the config file itself has fs-verity; a sample of 200 of the 223,135 regular objects: all 200 have
  fs-verity; the deployment's `.ostree.cfs` has fs-verity.

So a fresh install of an image whose `prepare-root.conf` says `enabled = verity` already has every object, the composefs image and the
repository config with fs-verity, and the setting on; only PCs that update need case B's migration. That bootc does this because of
`enabled = verity` (bootc 1.17.1's install code, `crates/lib/src/install.rs` line 1079) was read in its source by the release thread while reviewing PR 167, not run here. An install onto a filesystem
without fs-verity (for example xfs) was not tried.

Not shown: a second fresh install (on another day or machine); an install from the published registry image; the NVIDIA image; a PC.
The disk image and the copies were deleted after the run.
