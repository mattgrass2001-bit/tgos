# Review of E-270 (KI-06): graphics firmware in the installer ISO

**Verdict: not ready.** There are 3 medium and 8 low findings, and no high one. The code does what it claims. What is
missing is the records, part of the evidence chain, and a guard against a silent drift of the definitions. Each fix is small.

## What I checked, and what held

- **Byte-for-byte check repeated.** I ran `defs-in-binary.sh` again in a new, empty folder. Its output is identical to
  `defs-in-binary.txt`. Separately, the six files of GitHub tag `v89.0.0`, `data/distrodefs/`, give exactly the sums in
  `UPSTREAM.sha256`. The only diff is the three marked lines. All 7 files in `sources/` are identical to upstream v89.0.0.
- **The override works as assumed.** `distrodefs.go` embeds `*.yaml */*.yaml`. The binary embeds 4 root files: `eln`,
  `fedora`, `rhel` and `rhivos`. That is the same set and the same sorted order as the folder, so distro matching is
  unchanged. Under `fedora/` it embeds only `imagetypes.yaml`, and there is no `_shared.yaml`. The payload's os-release
  (`tgos-45`, then `bazzite-45`, then `fedora-45`) still resolves to `fedora/`. The only effective change is the three packages.
- **The log check is right.** `loader.go:50` prints `WARNING: using experimental override dir %q` through olog. The
  `--log-level` value is free text: any value that is not empty sends olog to stderr (`bib_main.go:413-414`). The pinned
  image's ENTRYPOINT is `/usr/bin/bootc-image-builder`, which I read from its config blob. `--log-level` is a persistent flag
  of the root command, and cobra's `Find` takes it before `build` (`bib_cmd.go:68-80`), so `build` is not injected twice.
  stderr goes into `$logf`.
- **The qcow2 call is unchanged.** I ran the old `bib()` and the new one with a stub `podman`. The qcow2 argv is identical.
- **Tests:** 73 passed and 1 skipped (no `zstd` program here). The full suite gave 6168 passed and 56 skipped. The mutants
  gave 43 of 43, the same output as `mutants.txt`. The link check gave 0 broken links.
- **dracut (reasoned, not seen).** The 0.1.8 initrd already has `amdgpu`, `radeon`, `i915`, `xe` and `nouveau` (E-229).
  That fits osbuild's dracut stage with `--no-hostonly` and the `drm` module. `dracut-install` copies each module's
  `MODULE_FIRMWARE` files that exist, `.xz` and `.zst` included. So with the packages installed, the firmware should go into
  the initrd. The lorax `runtime-cleanup.tmpl` on lorax's master branch removes no graphics firmware. I did not read
  Fedora 45's lorax version. That nouveau's GSP file names match the packaged versions is likely but not shown. The tool
  enforces the result, so a miss fails the build and is never silent.

## Medium

**M1. The records are missing, and the README claims more than was shown.**
- `D-114` and `E-270` are cited in `lab/image-iso.sh:28`, `tools/installer-firmware-check.py:2`,
  `tests/test_installer_firmware.py:1` and `image/installer/bib-defs/README.md:13`. Neither exists on `dev`.
- These documents are not updated:
  - the KI-06 row in `docs/known-issues.md:70`
  - `docs/status.md`
  - the "Installer runtime packages" bullet in `image/README.md` (about lines 198-203), which describes this exact mechanism
  - `docs/build-and-test.md`, for the new `unsquashfs` need and the evidence files
  - the "Not done" section of `evidence/fixes/installer-gpu-firmware/README.md`
- `evidence/fixes/installer-firmware/` has no README.
- `README.md:20-21` says as a fact: "The firmware is then in the initrd as well, because dracut adds the firmware of every
  driver that it puts there." No ISO has been built with the folder.

*Fix:* write the E-270 row and D-114, and update the KI-06 row and the documents above. Mark the dracut sentence as
expected (THEORETICAL) until the lab's first build shows it. The ISO is **[UNTESTED]** in a VM and on a PC.

**M2. The evidence leaves out the code that bootc-image-builder actually runs.** `sources/` has `bootc.go` and
`bootc_imagetype.go`, but the anaconda-iso build uses neither:
- `bib_main.go:146-149` returns into `manifestForLegacyISO` before `defs.NewBootc`, so `bootc-generic-1` is never loaded.
- That function is in `cmd/image-builder/bib_legacy.go` (v89.0.0, sha256
  `d7922311a3adec58bc5232596f6b8d0fb48ae2eb0306faefb0a83b2ed2e5b731`).
- Its `manifestForISO` takes the package list: `defs.NewDistroYAMLFrom(defs.BuiltinLoader(), ...)`, then
  `bootc-rpm-installer`, then `["installer"]`, then `img.ExtraBasePackages` (lines 264-276 and 324).
- Its lorax templates come from `bootcdistro.LoraxTemplates` (line 371), not from the YAML's `installer_config`.

I fetched the file, and the conclusion holds. *Fix:* add `bib_legacy.go` to `sources/` and `SHA256SUMS`. Cite it as the
path. Say that `bootc.go`, `bootc_imagetype.go` and `bootc-generic/` are not on that path.

**M3. Nothing ties the folder to the pinned digest.** Someone may change `BIB=` (`lab/image-iso.sh:42`) and leave the
folder alone. Then image-builder 89's definitions run with a new binary. Upstream changes to the installer list, which may
include these packages, are dropped without a word. Only a schema change fails, through `KnownFields(true)`. The README asks
for a manual step, and no test enforces it. *Fix:* write the digest into the header of `UPSTREAM.sha256`. Add a unit test
that it equals the `BIB=` line, so a change of digest fails the tests until `defs-in-binary.sh` is run again.

## Low

**L1. When the definitions were not read, the ISO keeps its release name.** In `lab/image-iso.sh:192`, the build dies
without moving the ISO aside, unlike the firmware path (line 196). Started at step 4, `lab/release-all.sh` takes the newest
`*-LAB-unattended.iso`, so it would install an unchecked ISO. *Fix:* rename to `.FAILED-firmware-check` before both `die`s.

**L2. A comment names a check that does not exist.** The comment at `lab/image-iso.sh:183` says "the release judge names
it", but `lab/release_judge.py` reads neither `bib-defs-*.sha256` nor `installer-firmware-*.txt`. *Fix:* drop the claim,
or have the judge require the files and `RESULT: PASS`.

**L3. Some unreadable input exits 1 ("missing") instead of 2.** Line 346 does not catch these errors:
- `struct.error`, from a short rpm header
- `zlib.error`, from damaged gzip
- `compression.zstd.ZstdError`
- `sqlite3.Error` from `connect` at line 242, which is outside the `try`

The lab still stops, but the exit-code contract breaks. *Fix:* catch these, or `Exception`, and exit 2.

**L4. The PASS rule is weak.** One file per family is enough. `tu10x` (line 47) holds `typec/ccg_*`, the firmware of the
USB-C controller (`ucsi_ccg`), not nouveau's, so it alone can make "nvidia (discrete)" pass. Also, the rpm parser was only
seen on a real rpm database in the FAIL case, where an empty result looks the same. *Fix:*
- drop `tu10x` from the regex
- print "rpm database: N packages" and require more than 0
- optionally require `nvidia/*/gsp/` and `amdgpu/gc_12_0_1_*`, the card of E-062

**L5. The extraction can fail on xattrs.** `unsquashfs` without `-no-xattrs` (line 232) exits 2 on non-fatal xattr errors
(its own help says so), and the tool then reports "could not be checked". In `tgos-lab` (`label=disable`, `--cap-add=ALL`)
it probably works. The tool needs only the bytes. *Fix:* add `-no-xattrs`.

**L6. Memory.** `initrd_names` holds the whole blob and the whole decompressed archive at once. A 420 MB xz initrd gave
1.2 GB max RSS here. A 270 MB initrd should take about 0.8-1 GB. That is fine in the 8 GiB lab after bib has exited.
Streaming with `LZMADecompressor(max_length=...)` is optional.

**L7. Size has not been stated or measured.**
- The 0.1.8 ISO is 6,214,385,664 bytes. Three 2 GiB parts hold 6,442,450,944 bytes, which leaves 228 MB.
- The packages add about 143 MB to install.img. xz files do not shrink in a squashfs.
- The initrd gains roughly 100-140 MB, from 127 MB to about 250-270 MB.
- So the release will probably need a fourth part.
- A larger initrd means a slower load through the firmware's USB driver, and more RAM briefly at early boot. The lab
  install VM has 6 GiB, so that is fine there.

*Fix:* record the measured sizes in KI-06 and D-114, and tell whoever publishes about the part count.

**L8. README precision.**
- `README.md:28`: image-builder also reads `<defs_path>/_shared.yaml` (`loader.go:330-331`).
- `README.md:12`: the binary also embeds `eln-11/*.yaml` (7 files), `rhel-7`, `rhel-8`, `rhel-9`, `rhel-10`, `rhivos-2`
  and `rhivos-core-2`, which this folder leaves out. That is harmless, because only `fedora/` is reached.

*Fix:* say both. Have `defs-in-binary.sh` list the embedded names, so that the omission is shown and not just assumed.

## Not found

No personal data. The scan hits only upstream strings: `/var/home` in `bootc_imagetype.go` and `/root/anaconda-ks.cfg`.
The evidence names only file basenames and the public release URL. `--stock` builds get the definitions too. That is
harmless, and it is worth one sentence in D-114.
