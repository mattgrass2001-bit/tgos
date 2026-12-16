# Image definitions for bootc-image-builder (installer ISO only)

`lab/image-iso.sh` builds the installer ISOs with the pinned bootc-image-builder. That program is image-builder 89.0.0: the
binary in the pinned image says `main.version=89.0.0`. For an ISO (`cmd/image-builder/bib_legacy.go`, `manifestForISO`) it
takes the packages of the installer's own system (Anaconda, the installer's kernel, firmware) from the image type
`bootc-rpm-installer` of the distribution that the payload names: `tgos-45` is not known, so it takes `fedora-45` from the
payload's `ID_LIKE`. That list has `linux-firmware` and the Wi-Fi firmware. It does not have `amd-gpu-firmware`,
`intel-gpu-firmware` or `nvidia-gpu-firmware`, although Fedora's own installer platform in the same file has all three
(`x86_64_installer_platform`, `firmware:`). So the installer has the graphics drivers and none of their firmware (KI-06,
E-229).

This folder holds image-builder v89.0.0's own definition files (`data/distrodefs/` of
[osbuild/image-builder](https://github.com/osbuild/image-builder) at tag `v89.0.0`, Apache-2.0, the same licence as TGOS):
the four files of the root, `fedora/imagetypes.yaml` and `bootc-generic/imagetypes.yaml`. Each was compared with the pinned
binary and is byte for byte a part of it (E-270). The only change is four lines in `fedora/imagetypes.yaml`, which add four
firmware packages to `bootc-rpm-installer`: three marked `# TGOS (KI-06)` for the graphics firmware (E-270), and one marked
`# TGOS (KI-118)` for MediaTek's Wi-Fi firmware, `mt7xxx-firmware` (E-272). `UPSTREAM.sha256` holds the SHA-256 of
each file without those lines and the digest of the pinned image; `tests/test_installer_firmware.py` checks both.

`lab/image-iso.sh` gives this folder to the ISO builds (not to the lab's disk image) through image-builder's own switch for
it, `IMAGE_BUILDER_EXPERIMENTAL=yamldir=...`. With the switch, image-builder reads every definition from here and none of
its own copies:
- `*.yaml` in this folder: the list of distributions, read in sorted order, the same four files as in the binary;
- `[^_]*.yaml` and `_shared.yaml` in the folder of the chosen distribution: `fedora/` has only `imagetypes.yaml`, as in the
  binary;
- the binary also has folders for other distributions (`eln-11`, `rhel-7` to `rhel-10`, `rhivos-2`, `rhivos-core-2`).
  They are left out here, because a TGOS or Bazzite payload never selects them; if one were selected, the build would stop
  with an error instead of using other definitions.

The script stops unless the build's log has image-builder's line "using experimental override dir" (it prints it only
with `--log-level`, which the script gives). After the build, `tools/installer-firmware-check.py` checks the ISO itself:
both the initrd and install.img must have the graphics firmware, and install.img MediaTek's Wi-Fi firmware. That dracut then puts the firmware into the initrd as well is
THEORETICAL: it adds the declared firmware of each driver that it puts there, and the 0.1.8 initrd already has the five
graphics drivers. No ISO has been built with this folder yet, so the result is **[UNTESTED]** until the lab's first build;
the check stops that build if the firmware is not there. *Later, 2026-12-16:* the lab's first build passed, with the firmware in both
the initrd and install.img ([record](../../../evidence/fixes/installer-firmware/lab/README.md)).

**When the pinned bootc-image-builder changes,** this folder must change with it, and the unit test fails until it does.
Take the new version's files, put the four lines in again, write the new `UPSTREAM.sha256` with the new digest, and run
`evidence/fixes/installer-firmware/defs-in-binary.sh` against the new binary. Without that, the build would use the old
definitions with a new program. If a newer version has the four packages itself, delete this folder and the switch in
`lab/image-iso.sh`.
