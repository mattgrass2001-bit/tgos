# The base of `dev` moves to Bazzite testing-45.20261229 with kernel 7.3.9-ogc2.1 (E-1179)

2026-12-30. `dev` stood on Bazzite 45.20261221, the base of 0.1.10. [D-619](../../../docs/decisions.md#d-619) says why it takes one of Bazzite's `testing` builds: the kernel in it lets KWin leave the
color conversion of HDR to the display hardware of a Radeon card, and with HDR on nearly every game stutters without that ([KI-695](../../../docs/known-issues.md)).

**Level.** UNIT: files and package lists were read and compared, and the steps of the image build ran on the unpacked desktop base. No image was built on GitHub, and no virtual or real PC started one, when this was written.
Whether games are smoother is not shown by anything here.

| | 45.20261221 | testing-45.20261229 |
|---|---|---|
| Desktop | `ghcr.io/ublue-os/bazzite@sha256:f4657136…` | `ghcr.io/ublue-os/bazzite@sha256:1356d2a4d86880443bbce11f007f884801be51effe2218feaf55b9672ad98fd3` |
| NVIDIA (open modules) | `ghcr.io/ublue-os/bazzite-nvidia-open@sha256:04f56e1b…` | `ghcr.io/ublue-os/bazzite-nvidia-open@sha256:13e89167f9cac7169756527a992e74024b0833f77ea19aa787c693362d5bc662` |
| Kernel | 7.3.9-ogc1.1 | 7.3.9-ogc2.1, built without `CONFIG_DRM_AMD_COLOR_STEAMDECK`; `amdgpu.ko` holds `dm_plane_init_colorops` and `drm_plane_create_color_pipeline_property`, and no `AMD_PLANE_LUT3D` |
| Mesa | 26.3.2 | 26.3.3 |

The desktop edition has a later build of the same day, testing-45.20261229.1. It is not taken, because NVIDIA's edition has none, and both editions stay the same Bazzite. Both images have Universal Blue's signature: the payload for each digest was checked with
`lab/ublue-os.pub` (OpenSSL, "Verified OK"). The build checks it again with its own rule.

| File | What it holds |
|---|---|
| `new-base.txt` | What `tools/new-base.py 0.9.0 --tag testing-45.20261229` with the kernel project's records of 2026-12-29 printed. It ended with 0. Folders of the machine are replaced: `RECORDS`, `KERNELFILES`, and the checkout's own path is left out |
| `packages-desktop.txt`, `packages-nvidia.txt` | Every package that differs, from the two package databases, by `lab/compare-bases/rpmdiff.py` |
| `files-desktop.txt.xz`, `files-nvidia.txt.xz` | Every file that differs, came or went, with changes of mode, owner, link and extended attributes, by `filediff.py`. Left out are the lines of the two kernels' own folders `usr/src/kernels/` and `usr/lib/modules/*/kernel/`, which are all replaced; `data/reference/kernel-modules.json` has the modules |
| `filediff.py` | Compares two images by the layers that they do not share, without unpacking them |
| `changed-settings.diff` | The differences in twenty files that are settings or scripts |
| `build-on-the-base.txt` | What the steps of the image build printed on the unpacked desktop base ([below](#the-steps-of-the-image-build)) |
| `inside.sh` | How they were run: an overlay over the unpacked base as the root, without a network |
| `compare-bases/` | What the lab's comparison of the bases said on one of GitHub's machines ([below](#the-labs-comparison)): the twelve files of its sections, as the job wrote them. Its lists of every module and package of the four bases are left out (3 MB; `packages-*.txt` here has the differences). The job's own archive of all of it has the SHA-256 `686ca2ae2f6bfe180a0bdfc82c0f61046a1626c3073fcfa044286e2bc98a8078` and stands in the job's log |

## What changed, and what it means

49 of 2,451 packages differ in the desktop edition and 50 of 2,483 in NVIDIA's (one more, NVIDIA's own module, built for this kernel). One went, `perl-AutoLoader`; none came. In files NVIDIA's edition changes as the desktop's does, and in its five modules besides.

| Change | What it means for TGOS |
|---|---|
| **Kernel 7.3.9-ogc1.1 to 7.3.9-ogc2.1** | The reason for the move. It has the same signing certificate ([below](#the-way-back)). Its config fits what K-10 and the kernel guards rest on (`kernel-check`, `modules-check`). It is still 7.3.9: 783 published flaws are repaired in newer kernels, as many as with the kernel before. What it lacks is in [KI-776](../../../docs/known-issues.md) |
| Mesa 26.3.2 to 26.3.3 | Repairs the frame pacing with Anti-Lag 2 ([KI-696](../../../docs/known-issues.md)). Every game compiles its shaders again at its first start |
| `bazzite-updater` 1.5.1 to 1.5.2 | **It stopped the build.** Its page Settings has a line more where our look changes it, so `originals.py` found no fitting file. The patch takes the line out now. Its new configuration has `allowChangingAutoUpdates=false`, which hides the switch "Automatic updates", while the page Updates tells a person whose updates are off that the switch is in Settings. `image/build/update-source.py` sets it to `true`, so the switch stays as before |
| Drivers for wheels and capture cards (`hid-hori`, `hid-tmff2`, `logitech-trueforce`, `sc0710`) | Newer versions. The rules for the wheels passed the build's check |
| `selinux-policy` 45.33 to 45.34 | Fedora's update; the build added TGOS's changes to it |
| HDMI-CEC: `cec-monitor.service`, `cec-control`, three udev rules | New. With a CEC device of the kernel, a television that goes to standby suspends the PC ([KI-776](../../../docs/known-issues.md)) |
| `bpfrag`, `cardwire`, `cockpit-podman`, `fzf`, `apr`, `onnxruntime`, `tesseract`, `sos`, `stress-ng`, `kernel-tools`, some Perl and Python packages | Nothing that TGOS changes or reads |
| bootupd's record names GRUB 2.12-84 | The base before named 2.12-83 although it carried 2.12-84 ([KI-275](../../../docs/known-issues.md)). The build has nothing to correct |

**The same builds in both bases:** KWin 6.8.4-3 and Plasma 6.8.4, Qt 6.12.1-1, Xwayland 26.0.99.903, gamescope, `linux-firmware`, `libdrm`, systemd, dracut, GRUB 2.12-84, shim 16.1-7, bootupd 0.3.2-1, bootc, ostree, rpm-ostree, PipeWire, greenboot. So `packaging/look/build/packages.txt` and
`packaging/console/settings/packages.txt` fit unchanged, and so does a KWin that is built for the base before.

`packaging/apps/choose.sh`, run on this base with the network, chose the same 22 packages with the same checksums; only the line with the base's name changed in `packaging/apps/rpms.txt`.

## The steps of the image build

The three `RUN` steps of `image/Containerfile` ran one after the other on the unpacked desktop base, in an overlay without a network: the compiled parts of the look and of console mode, the packages, and `image/build/build.sh`. The first run stopped at System Updater (above). With the repair each step ended with 0:

- The four parts of the look were compiled, and every library that they need is in the base.
- All checks of `build.sh` passed, among them those that read the base's own files (`root-programs`, `udev-check`, `dbus-check`, `polkit-check`, `sockets-check`, `sysctl-check`, `rollback-check`, `homebrew-owner`). `own-name`: 105 texts changed, 0 not found. `quiet-start`: 10 of 10. No `NOTE`.
- TGOS's initramfs was built for the new kernel and records the security state.
- The gate for the boot files: "7.3.9-ogc2.1.fc45.x86_64 kernel named by base-kernels.json (D-572)", "9 entries … 0 problems".
- `bootc container lint`: 14 checks passed, 1 skipped.

What this run is not: podman's build, NVIDIA's edition, or an image. `tools/unpack-base.py` does not keep set-user-ID bits, file capabilities and some links; they were put back from the package database and the layers before the run, and the sizes and the digest of the initramfs are not those of GitHub's build.

## The lab's comparison

The line `bases compare-bases 0.1.10` ran `lab/compare-bases/compare.sh` on one of GitHub's machines on 2026-12-30, after the change was on `dev` (run 52665169905): the two bases of 0.1.10 against the two of this change, mounted from the registry by their digests.
What it names, by the list of [Changing the base](../../../docs/build-and-test.md#changing-the-base):

- **No driver went:** no "only old" and no "hardware ids gone". Of 92,724 functions of the kernel 2 are only in the old one and 20 only in the new one; none of them has a name that TGOS watches, and the functions for the IOMMU, Yama and lockdown are the same machine code.
- **The kernel's signature:** `sbverify` says "Signature verification OK" for both editions' kernel with Universal Blue's certificate from `data/wellknown-keys`, and "failed" with Fedora's and Microsoft's, as for the old kernel. The modules' signer is the same key.
- **The boot loader's record:** "RECORD IS BEHIND" stands for the two old bases only. The new ones name GRUB 2.12-84 themselves.
- **The lines that `tgos why` reads:** 59 of 59 texts are in the new kernel.
- **TGOS's rules for the kernel's command line** give no finding on the words that the new bases bring.
- **Published flaws:** Linux 7.3.9 has 786 by the kernel project's records of 2026-12-29, for the old build as for the new one.

The job ended with an error, and that was a fault of the comparison and not of the base: "STOPS THE BUILD: 1 of these results", for the bases of 0.1.10 as well as for the new ones. The comparison ran the build's check for programs that take a protected kernel parameter away
on Bazzite's hardware setup as the base ships it, while the build rewrites one line of it first (`image/build/build.sh`, step 6f, [D-243](../../../docs/decisions.md#d-243)). `lab/compare-bases/bazzite_sim.py` now runs that step from `build.sh` itself before it judges
(`tests/test_compare_bases_sim.py`; tried on this base's own file: one finding before the step, none after). The build's own check passed on this base on GitHub.

The same line ran once more with the repaired comparison ([run 52674269266](https://github.com/mattgrass2001-bit/tgos/actions/runs/52674269266), job `bases`), and the job ended without an error. For each of the four bases it says
"build.sh step 6f on the copy of /usr/libexec/bazzite-hardware-setup: ok" and "0 finding(s)" on the copy that the build checks ([its section](compare-bases/bazzite-second-run.txt)). The other sections came out as in the first run,
but for their first line and for warnings of that machine's podman. The archive's SHA-256 in that job's log is `8a133da7d2cd7b6b0cd6fb59114f958b5327e4e27a7681c648f47d28d2c07ba1`.

## The way back

Read, not tried. The case: a PC runs the developer build `dev-g00708f6` (kernel 7.3.9-ogc1.1) and keeps 0.1.10 pinned; it loads a build on this base and starts it once. Can both older entries still start and open the encrypted disk?

1. **What the disk's key hangs on.** `ujust setup-luks-tpm-unlock` binds it to PCR 7 and PCR 14 (`image/files/usr/libexec/luks-enable-tpm2-autounlock`, `PCRS = "7+14"`; [D-269](../../../docs/decisions.md#d-269) point 4), with a PIN as the usual way. PCR 7 holds Secure Boot's
   keys and lists and the certificates that verified shim, GRUB and the kernel; PCR 14 the keys that were enrolled on the PC. The kernel file, the initramfs and the kernel's line are in PCRs 4, 8 and 9, which the key does not use. The passphrase opens the disk in any case.
2. **The new entry gives the same two values.** Both kernels carry one signature with the same certificate (Universal Blue's, SHA-256 fingerprint `4E:5C:68:47…9E:70:D1`), so the certificate that is measured is the same. shim and GRUB are the same files: under
   `usr/lib/efi` nothing but the mode of one folder differs (`files-desktop.txt.xz`). So the new entry should open the disk with the PIN, too.
3. **The older entries measure what they measured.** Nothing was found in the new image that changes the firmware's variables or the enrolled keys (read: bootupd, shim, GRUB and the file of keys), and each entry has its own kernel, initramfs and `/etc`.
4. **bootupd leaves the boot loader alone.** It compares versions only (`can_upgrade_to`, [model.rs](../../boot-loaders/e472/bootupd-0.3.2-source/model.rs) line 34, the version in both bases). `dev-g00708f6` has the record `2.12-84` and `16.1-7` already, corrected by its build ([D-230](../../../docs/decisions.md#d-230)), and this base has
   the same, so bootupd has nothing to bring ([the PC's state as 0.1.10 recorded it](../../M5/0.1.10/real-pc/start-1/boot-loader.txt)). A PC whose EFI partition still has GRUB 2.12-83 would take 2.12-84 from either build.
5. **What the first start writes.** `/usr/libexec/bazzite-hardware-setup` runs once more, because its number went from 93 to 95 and the image's branch from `stable` to `testing`. It writes to the new entry's own `/etc`. It calls `rpm-ostree kargs` and restarts only when a kernel parameter
   for the PC's hardware is missing; the conditions for that are the same in both bases (`changed-settings.diff`), and a PC on `dev-g00708f6` has been through them. One of them is read anew at each run: with the kernel's clock source `hpet` or `acpi_pm` it adds `tsc=directsync`. Such a restart puts a second entry of the new build
   in the place of `dev-g00708f6` (below). `/usr/libexec/bazzite-user-setup` (58 to 59) notes its number in the home folder, which all entries share, so it runs again after each change of version; its
   change is about HDMI-CEC only. Mesa keeps its caches by the driver's build. Nothing was found that writes something to `/var` or the home folder that an older entry could not read. KWin's part, which is a change of its own, was not looked at here.

**What can still go wrong with the way back:**

- `dev-g00708f6` is not pinned. It stays as the second entry only until the next update is loaded, or rpm-ostree writes a local change (a kernel parameter, a package, also the one of Bazzite's hardware setup at the first start), while the new build runs. After that 0.1.10, which is pinned, is the only older entry and the line to pick.
  `sudo ostree admin pin booted`, after the new build is loaded and before the restart, keeps it ([how](../../../docs/install-and-recovery.md)); **[UNTESTED]** in this order. Before the restart, `cat /sys/devices/system/clocksource/clocksource0/current_clocksource` should print `tsc`.
- A PC with added packages gets its updates through rpm-ostree, which refuses an image with an older date. If `dev` goes back to the base of 2026-12-21, such a PC does not take that build unless `IMAGE_DATE_FLOOR` in `lab/bases.sh` is set. The boot menu is not touched by that.
- If the new kernel does not start, or a start ends before greenboot's check passes, GRUB and greenboot go back by themselves as with any update; that was not tried with this kernel. A start that reaches the check without a picture counts as good and stays the default ([KI-10](../../../docs/known-issues.md)):
  restart, pick the second line within the five seconds of the boot menu, and run `ujust tgos-updates back` there.
- The two entries that the step took out of the list of boot files were those of 0.9.0's first candidate, not of a base (KI-776 (f)).

A review read this section against the files of both bases and the sources of bootupd, greenboot, ostree and rpm-ostree, with a second reader for each finding: nothing that stops a start or a way back, and the two points above about the second entry and a start without a picture.

## What was not shown

- A build on GitHub, a start, and the disk's key with a real TPM.
- The kernel's third table for K-6 (`param-effects`), a sweep in virtual PCs. The unit tests ask for it before a version with this kernel is released, not for a developer build.
- The lab's own comparison of the bases (`compare-bases`), and the VM cases that [Changing the base](../../../docs/build-and-test.md#changing-the-base) names.
