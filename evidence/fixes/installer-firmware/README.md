# E-270: the installer ISO gets Fedora's graphics firmware (KI-06, D-114), and E-272: MediaTek's Wi-Fi firmware (KI-118)

The installer has the graphics drivers but none of their firmware, so they give up and the installer stays on the firmware's
simple screen with the message "GPU failed to initialize" (KI-06; seen with 0.1.7 on a real PC, E-062; read in the published
0.1.8 ISO, [E-229](../installer-gpu-firmware/README.md)). This record finds the cause, changes the ISO build, and adds a check
that stops a build whose ISO lacks the firmware. Level: **UNIT**, and the check run on real files. No ISO has been built with the
change yet: whether the firmware lands in that ISO is **[UNTESTED]** until the lab's first build, which the check stops if it
does not. *Later, 2026-12-16:* the lab's build at dev 750f390 passed the check, with the firmware in both the initrd and install.img
([lab record](lab/README.md)); a real PC and a MediaTek card are still **[UNTESTED]**.

## The cause

`lab/image-iso.sh` builds the ISOs with a pinned bootc-image-builder,
`quay.io/centos-bootc/bootc-image-builder@sha256:851523884a...`. Its program is image-builder 89.0.0 (the version it was built
with, read from the binary: [defs-in-binary.txt](defs-in-binary.txt)). For an ISO it runs `manifestForISO` in
[bib_legacy.go](sources/bib_legacy.go) (lines 258-276 and 324). That function asks for the definitions of the distribution
that the payload's os-release names, then of the names in `ID_LIKE` ([bootc_imagetype.go](sources/bootc_imagetype.go),
`NewDistroYAMLFrom`). `tgos-45` is not known, so it takes `fedora-45`. From there it takes the package list
`bootc-rpm-installer` for the installer's own system. In v89.0.0 that list has `linux-firmware`, Wi-Fi and sound firmware. It
does not have `amd-gpu-firmware`, `intel-gpu-firmware` or `nvidia-gpu-firmware`. Fedora's own installer platform in the same
file (`x86_64_installer_platform`, `firmware:`) has all three ([the file](../../../image/installer/bib-defs/fedora/imagetypes.yaml)).
Since Fedora split them off, `linux-firmware` itself has none of AMD's, Intel's or discrete NVIDIA's graphics firmware.

This version has no setting that adds packages to the installer. It does have a switch that reads every definition from a folder
instead of its own copies: `IMAGE_BUILDER_EXPERIMENTAL=yamldir=DIR` ([loader.go](sources/loader.go) line 49,
[experimental.go](sources/experimental.go)). It says so in its log with `WARNING: using experimental override dir "DIR"`, but
only when `--log-level` or `--verbose` is given; otherwise its log goes nowhere ([olog_var.go](sources/olog_var.go),
[bib_main.go](sources/bib_main.go) lines 409-418, the flag in [bib_cmd.go](sources/bib_cmd.go) line 28). The seven source
files are image-builder's at tag `v89.0.0` (Apache-2.0), with their SHA-256 in [sources/SHA256SUMS](sources/SHA256SUMS).

## The change

- [image/installer/bib-defs/](../../../image/installer/bib-defs/README.md): image-builder v89.0.0's own definition files, the
  four of the root, `fedora/imagetypes.yaml` and `bootc-generic/imagetypes.yaml`, with three lines marked `# TGOS (KI-06)` that
  add the three packages to `bootc-rpm-installer`. [defs-in-binary.sh](defs-in-binary.sh) downloads the layer of the pinned image
  that holds the program (checked against its digest), and finds each file, without TGOS's lines, byte for byte in the binary
  once. The binary's other definition folders (RHEL, ELN, RHIVOS) are left out: a TGOS or Bazzite payload never selects them.
  `UPSTREAM.sha256` also names the pinned digest, and a unit test keeps it equal to `lab/image-iso.sh`'s `BIB=` (review M3).
- `lab/image-iso.sh`: the ISO builds (interactive, the lab's unattended one, `--stock`) get the folder, the switch and
  `--log-level info`. The lab's disk image is built exactly as before. After each ISO build, `check_installer_firmware` does three
  things. If the log lacks image-builder's line, or the check below fails or cannot read the ISO, it renames the ISO to
  `*.FAILED-firmware-check` and stops. Otherwise it writes the SHA-256 of each definition file and of their list to
  `bib-defs-<build>.sha256` in the evidence folder. The check's output goes to `installer-firmware-<build>.txt` in all cases.
  `unsquashfs` is now needed for ISO builds. The release thread agreed to this change of a script that its release run reads.
- [tools/installer-firmware-check.py](../../../tools/installer-firmware-check.py): reads an ISO, or its release parts in
  order, without joining them on disk. It takes `images/pxeboot/initrd.img` and `images/install.img` out into a temporary folder.
  - The initrd: cpio archives, uncompressed or compressed with xz, gzip or zstd, one after the other.
  - install.img: listed with `unsquashfs -lls`, and its rpm database read.
  - Both must have regular firmware files under `amdgpu/`, `radeon/`, `i915/` and `xe/`, and in a folder of a discrete NVIDIA
    chip. Tegra folders and `tu10x` (a USB-C controller's firmware) do not count. install.img's rpm database must have the three
    packages.
  - Exit codes: 0 all there, 1 something missing, 2 not readable. Any other error also gives 2.

## What was seen

- [control-output.txt](control-output.txt), from [control.sh](control.sh):
  - **The published 0.1.8 ISO**, read through its three release parts (each checked against the release's `SHA256SUMS`): exit 1,
    13 things missing. Its rpm database has 919 packages, as E-229 counted with another reader.
  - **A case made from real files**: 0.1.8's own initrd with one more xz archive behind it, holding the names of all 1,155 regular
    files of Fedora 45's three packages (version `20261124-1.fc45`), empty. With it, a small install.img with the same names and an
    rpm database of the three packages' real headers. Result: exit 0, for example 593 files for `amdgpu`, 227 for discrete NVIDIA
    chips. It fails again, exit 1, without `intel-gpu-firmware` in the database, and with 0.1.8's initrd unchanged.
- `tests/test_installer_firmware.py`: 79 tests, 1 skipped where no `zstd` program is installed.
  - The definitions folder: file set, upstream sums, exactly three marked lines in `bootc-rpm-installer` and in Fedora's own
    installer list, the pinned digest.
  - The script's functions, run in bash with stand-ins: the podman call of an ISO build and of the disk image, a log without the
    line, a failing check, a good one and its record.
  - The tool on ISOs, cpio archives, rpm databases and a real squashfs made in the test.
- [old-code.txt](old-code.txt): on dev before the change, with only the new tool added, all 18 tests of the folder and the
  script fail.
- [mutants.txt](mutants.txt): 49 of 49 planted faults caught, 0 void ([mutants.py](mutants.py)).
- Side finding: the 0.1.8 installer has no MediaTek Wi-Fi firmware either, while its `mt7921e` and `mt7925e` drivers are there
  ([mediatek.txt](mediatek.txt)). Filed as KI-118, and added in E-272 (below).

## Review

An independent agent (Opus) tried to break it ([review.md](review.md)). It repeated `defs-in-binary.sh` with the same output,
compared the folder with the tag on GitHub, ran the old and new `bib()` with a stand-in podman (the disk image's call is
identical), and ran the full suite (6,168 passed). Verdict "not ready" over 3 medium and 8 low findings, no high. Answers:

- **M1, records missing, one statement not marked:** D-114, this row and record, KI-06, `image/README.md`,
  `docs/build-and-test.md` and E-229's record are written. The folder's README marks the initrd part THEORETICAL and the ISO
  [UNTESTED].
- **M2, the code that runs for an ISO was not in the evidence:** `bib_legacy.go` is added and cited. `bootc.go` is dropped
  (not on that path); `bootc_imagetype.go` stays for `NewDistroYAMLFrom`.
- **M3, nothing tied the folder to the pinned image:** `UPSTREAM.sha256` names the digest, and a test fails when `BIB=` changes
  without it.
- **L1:** an ISO whose log lacks the line is renamed too.
- **L2:** the comment no longer says that the release judge reads the new evidence. Whether it should is the release thread's
  choice; it has the file names.
- **L3:** every error is now exit 2. That includes a broken or empty rpm database and an error opening the database.
- **L4:** `tu10x` no longer counts. The report prints the rpm database's package count, and an empty database cannot be read.
- **L5:** `unsquashfs -no-xattrs`.
- **L6, memory:** the tool holds the initrd and one unpacked archive in memory; about 1 GB for the expected initrd. That fits in
  the lab and is left as it is.
- **L7, size:** in D-114's consequences.
- **L8:** the folder's README names `_shared.yaml` and the folders that are left out. `defs-in-binary.sh` lists them.

## Not done

- No ISO was built: the cloud has no podman. The lab's first build with the change and a VM run of the ISO are queued with the
  release thread (lab case below). The real proof is a PC with an AMD, Intel or NVIDIA card that shows the installer without the
  message and at the screen's resolution.
- That dracut puts the firmware into the initrd is THEORETICAL: it adds each driver's declared firmware that exists, and the
  0.1.8 initrd already has the five drivers. The check stops the build if not. *Later:* the lab's build has it there (amdgpu 558,
  radeon 148, i915 46, xe 10, NVIDIA 222 files; [lab record](lab/README.md)).
- Upstream: the fix belongs in image-builder's `bootc-rpm-installer`. Nothing is filed; filing is the owner's choice.

## E-272: MediaTek's Wi-Fi firmware (KI-118)

The same folder adds a fourth package, `mt7xxx-firmware`, with one line marked `# TGOS (KI-118)`. Fedora's own installer
platform lists it next to the graphics firmware, and `bootc-rpm-installer` lacks it the same way. Its files cover MediaTek's
MT7921 (its firmware is named MT7961), MT7922 and MT7925 Wi-Fi cards, common on AMD boards, and older MediaTek chips. The RPM
(`20261124-1.fc45`) is 32 MB of already compressed files: about 33 MB more in install.img.

- `tools/installer-firmware-check.py` now also asks install.img for a Wi-Fi firmware file of MT7921, MT7922 or MT7925 under
  `mediatek/`, and its rpm database for the fourth package. Bluetooth firmware and older chips do not count. Any one of the
  three chips' files is enough, and the patch files (`WIFI_MT79xx_patch_mcu_*`) are not counted: the package in the rpm
  database stands for the rest.
- It does not ask the initrd. The published 0.1.8 initrd has no driver of these PCIe cards (`mt7921e`, `mt7925e`), only
  `mt7921s` for SDIO cards ([initrd-wifi.txt](initrd-wifi.txt)). So the cards' drivers load in install.img, where the
  firmware is. The report now names the MediaTek Wi-Fi drivers of each file, so the lab's build shows whether that still
  holds for the next initrd **[UNTESTED]**. *Later:* it does: the lab build's initrd has `mt7921s` only ([lab record](lab/README.md)).
- [control-output.txt](control-output.txt) (rerun with the fourth package): the published 0.1.8 ISO now fails with 15 things
  missing, the two new ones among them. The case from Fedora's real files passes: 4 Wi-Fi files of those three chips (initrd
  without them). It fails without `mt7xxx-firmware`, files and package taken out together.
- Tests: 94, 1 skipped where no `zstd` program is installed. Planted faults: 59 of 59 caught ([mutants.txt](mutants.txt)),
  among them 10 new ones for this change.
- **[UNTESTED]** in a built ISO, and no MediaTek card has been tried: the lab's build below covers it too.
- Review (Sonnet, [review-e272.md](review-e272.md)): "ready after two small record fixes", no high finding. Answered: the initrd statement now rests on
  [initrd-wifi.txt](initrd-wifi.txt) and the report's new driver line (medium); `lab/image-iso.sh`'s header and messages name
  the Wi-Fi firmware; four more cases for the file names; the loose points of the match are written above.

## Lab case for the release thread

On `dev` at or after this change (and E-272), as one VM at a time within the lab's 8 GB. While `dev` still calls itself
0.1.8, `lab/image-iso.sh` refuses to write over the released 0.1.8 files: give it `--out DIR` (PR 151).

1. **Equivalence of the definitions.** Get bootc-image-builder's anaconda-iso manifest with `lab/image-iso.sh`'s `--force-repo`
   arguments twice. Once give it a copy of `image/installer/bib-defs` with the four `# TGOS` lines removed, through the switch.
   Once run it without the switch. The two manifests must be the same, apart from anything that changes between two runs anyway.
   *Correction (E-270's script review):* the pinned builder's `manifest` command has no `--force-repo` (the flag is on `build`
   only, `sources/bib_cmd.go`), and without it a payload with `ID=tgos` finds no repositories; so take each manifest from `build`
   (`--progress verbose`), stopped once it has saved `/output/manifest-anaconda-iso.json`, with scratch output and store folders.
2. **The build.** `lab/image-iso.sh --iso --out DIR` (and `--iso-unattended`). It must pass `check_installer_firmware`.
   Its report names the MediaTek Wi-Fi drivers in the initrd: if `mt7921e` or `mt7925e` is there, dracut should have put their
   firmware there too; say so in the record (E-272). Record the
   sizes of the ISO, `initrd.img` and `install.img` against 0.1.8's (6,214,385,664, 126,701,912 and 1,044,692,992 bytes).
3. **A VM install** of the unattended ISO, as in E-208: the installer starts and installs, `tgos status` afterwards.
4. **Later, on a real PC (owner):** the interactive ISO starts without "GPU failed to initialize" and at the screen's own
   resolution.

*Later, 2026-12-16:* steps 1 to 3 were run (E-283, [lab record](lab/README.md)): A equals B apart from the random FAT volume serial of the
ISO's EFI boot image, and the
positive control with the four lines differs; both ISOs passed `check_installer_firmware` (ISO +7.6 %, initrd.img 269,867,276 bytes,
install.img 1,372,766,208); the initrd's MediaTek driver is `mt7921s` only; the unattended install worked in a VM and `tgos status`
said `met_on_virtual_tpm`. Step 4 is still open.
