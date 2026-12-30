# The base of `dev` moves to Bazzite testing-45.20261229 with kernel 7.3.9-ogc2.1 (E-1179)

2026-12-30. `dev` stood on Bazzite 45.20261221, the base of 0.1.10. [D-619](../../../docs/decisions.md#d-619) says why it takes one of Bazzite's `testing` builds: the kernel in it lets KWin leave the
color conversion of HDR to the display hardware of a Radeon card, and with HDR on nearly every game stutters without that ([KI-695](../../../docs/known-issues.md)).

**Level.** UNIT for the comparison: files and package lists were read and compared, and the steps of the image build ran on the unpacked desktop base. VIRTUAL for the rest: GitHub built both editions on this base with every check
([run 52668310352](https://github.com/mattgrass2001-bit/tgos/actions/runs/52668310352), the developer build `dev-g0170cc4`), and VMs on GitHub's machines started the desktop edition of that build for the kernel's cases ([below](#the-cases-in-a-virtual-pc)); NVIDIA's edition was started in none.
No real PC had started it when this was written. Whether games are smoother is not shown by anything here.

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
| `vm-cases/` | What the cases printed that ran in VMs on GitHub's machines ([below](#the-cases-in-a-virtual-pc)): each case's own record, cut out of its job's log and named by run and job |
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
- **The kernel's signature:** `sbverify` says "Signature verification OK" for both editions' kernel with Universal Blue's certificate from `data/wellknown-keys`, and "failed" with Fedora's and Microsoft's, as for the old kernel. The 33 modules that Universal Blue adds (38 in NVIDIA's edition) are signed by the same Universal Blue key. The kernel's own 5,101 modules are signed by the new kernel's build-time key, which is another one than the old kernel's, as each kernel build makes its own ([keys.txt](compare-bases/keys.txt), section 2d). The first form of this section said that the modules' signer is the same key, which a review found wrong for those 5,101.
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

## The kernel's third table

[D-127](../../../docs/decisions.md#d-127) asks for three tables of each kernel in `tests/fixtures/kernel/`. Two came with the base move. The third holds every command-line word that changed a protection when the kernel was started with it, and needs the sweep: one start of the bare kernel for each of 4805 words and each kind of IOMMU. It ran on December 30, 2026, in VMs on GitHub's machines (VIRTUAL: emulated VT-d and AMD-Vi), in two parts for each kind ([run 52665169905](https://github.com/mattgrass2001-bit/tgos/actions/runs/52665169905), jobs `sweep-7.3.9-intel-1`, `sweep-7.3.9-intel-2`, `sweep-7.3.9-amd-1`, `sweep-7.3.9-amd-2`).

- **One part ran twice.** In the first run of `sweep-7.3.9-amd-2`, one of the 16 starts without an extra word had the state `kaslr: off`, the others `on`, so that part did not compare this state, and `param_sweep.py --merge` refuses parts that compare different states. We did not loosen that rule. The part ran again ([run 52674269266](https://github.com/mattgrass2001-bit/tgos/actions/runs/52674269266), the job of the same name) and merged. Why one start in 16 had it off was not looked into.
- **The result.** [The table](../../../tests/fixtures/kernel/param-effects-7.3.9-ogc2.1.fc45.x86_64.tsv): 150 words changed a protection state, a gating check rejects 85 of them on the protected line, and 65 are accepted with a reason. [The comparison with the table of 7.3.9-ogc1.1](../real-pc/kernel/compare-7.3.9-ogc1.1.fc45.x86_64-7.3.9-ogc2.1.fc45.x86_64.txt): 158 words changed a state on the old kernel, 150 on the new one, the same 150 on both, and none is judged otherwise.
- **Eight words were not shown on a processor where they do something.** They concern the processor's own protections alone (`spectre_v2=eibrs,lfence`, `spectre_v2_user=off`, `nospec_store_bypass_disable=off` and five more, listed in the comparison). GitHub gives each job a machine, and the machines have different processors. In this sweep the eight ran on one without enhanced IBRS and without the store-bypass protection, where they change nothing. The policy judges a word by its name and not by the kernel, so the two that it rejects are rejected with this kernel too ([tests/test_param_effects.py](../../../tests/test_param_effects.py) asks the policy about every word of every table).
- **One word stopped the table's maker, and showed a flaw in it.** `vmscape=force` tells the kernel to look for the VMSCAPE flaw "even on unaffected processors" (the kernel's own list of parameters). Without the word every machine of the sweep says "Not affected". With it, the machine whose processor offers IBPB says "Mitigation: IBPB before exit to userspace", and the machines without IBPB say "Vulnerable", to a flaw they do not have. No protection that was there is lost, and the table says so in the word's own reason now. The flaw: where both kinds of IOMMU changed the same state, `report.py` judged the second machine's value alone. In the table of 7.3.9-ogc1.1 the first machine said "Vulnerable" and the second had the mitigation, and the word was accepted as "still active (not 'Vulnerable')". `report.py` judges both values now, and a word without a reason of its own stops the run when either machine says "Vulnerable". Two tests show it; the first fails with the old `report.py`, and the test over all tables failed on the old table. That table's one line was corrected by hand, to the same verdict with the new reason, because the sweep behind it is not kept. No other line of the four tables had this fault.
- **What is kept.** The merged sweeps are 19 MB each and stay out of the repository, as before. Each part is in its job's log, compressed with xz and in base64, between two lines that name it, as long as GitHub keeps the log. Their SHA-256, as the logs print them: `sweep-intel-1-of-2.json` `6b79c5a983db1b02848c179e9f952e121d4d5b4afced0ad61d29e759d224097c`, `sweep-intel-2-of-2.json` `e91677e5c5339df930eebc4c6abef90f9107443b7c8acf873ad87b0ab2192ab0`, `sweep-amd-1-of-2.json` `2349680eea8b4b05cee19e6731ded2d35e13ba8cb1a2fabe15d29d1d22014873`, `sweep-amd-2-of-2.json` of the second run `4f8ced5ba48343201f492dcd98c76bd6192c5488716122ad455a094fb88a205a` (of the first run, not used: `63da167b8a641f39a6cd6336d5ba69ada9f2040406b8c24103994cac3eb0daa9`).

## The cases in a virtual PC

[Changing the base](../../../docs/build-and-test.md#changing-the-base) asks for three cases when the kernel is new. They ran on December 30, 2026, on the developer build `dev-g0170cc4` (GitHub's build of this base with KWin's change, `sha256:cbb47f3b…0c20`), in VMs on
GitHub's machines ([run 52674269266](https://github.com/mattgrass2001-bit/tgos/actions/runs/52674269266), job `base-vm`). Level VIRTUAL: an emulated PC with an emulated TPM and no real graphics card.

| Case | Result | Record |
|---|---|---|
| `kernel-parts-that-no-game-needs` | PASS, 28 of 28 checks | [record](vm-cases/run-52674269266-base-vm-kernel-parts-that-no-game-needs.txt) |
| `memory-of-games` | PASS, 34 of 34 | [record](vm-cases/run-52674269266-base-vm-memory-of-games.txt) |
| `a-usb-device-waits-until-the-pc-is-unlocked` | FAIL, 45 of 46: the check "the PC slept" | [record](vm-cases/run-52674269266-base-vm-a-usb-device-waits-until-the-pc-is-unlocked.txt) |

**The sleep that did not happen is not the new base's.** The kernel said "Freezing user space processes failed after 20.004 seconds (1 tasks refusing to freeze, wq_busy=0)" and then the same after 20.007 seconds, `systemd-sleep` gave up with "Device or resource busy", and the PC stayed awake. Every later check of the case
passed, and nothing was lost. To see whether the base did it, the same case ran nine more times, and two other cases with a sleep once each
(runs [52679195433](https://github.com/mattgrass2001-bit/tgos/actions/runs/52679195433) and [52683328478](https://github.com/mattgrass2001-bit/tgos/actions/runs/52683328478)):

| Build | Base | The PC slept | Did not | Jobs |
|---|---|---|---|---|
| `dev-g0170cc4` | testing-45.20261229, kernel 7.3.9-ogc2.1 | 4 | 2 | slept: `usb-new-2`, `usb-new-3`, `usb-new-4`, `usb-new-5`; did not: `base-vm`, `usb-new-1` |
| `dev-gc090059`, the build before the change | 45.20261221, kernel 7.3.9-ogc1.1 | 3 | 1 | slept: `usb-old`, `usb-old-2`, `usb-old-4`; did not: `usb-old-3` |

On `dev-g0170cc4`, `fifty-sleeps` passed with [all fifty sleeps](vm-cases/run-52679195433-sleeps-new-fifty-sleeps.txt) (7 of 7 checks), and `a-new-sd-card-waits-until-the-pc-is-unlocked` passed with its sleep
([17 of 17](vm-cases/run-52679195433-card-new-a-new-sd-card-waits-until-the-pc-is-unlocked.txt)). The records of all ten runs are in `vm-cases/`.

What blocks the sleep is named by the two last failing runs, for which `lab/edge-cases.py` prints the kernel's lines about the first task that would not stop, and for the last one also the journal's lines of its program. The task is a thread (`pool-13`, `pool-17`) of a program that waits for an answer through FUSE (`request_wait_answer`): `pool-13` for the answer to a write (called from `fuse_direct_write_iter`), `pool-17` for the answer to a rename (called from `fuse_rename_common`);
the program of `pool-17` was started by the account's `systemd --user`. In [the run on the older build](vm-cases/run-52683328478-usb-old-3-a-usb-device-waits-until-the-pc-is-unlocked.txt) the journal names that program by its process id: `python3`, which pulls
`app/org.mozilla.firefox/x86_64/stable` from Flathub into `/var/tmp/flatpak-cache-…`. That is the image's own first download of a browser (`/usr/libexec/tgos/web-browser --by-itself`, [D-531](../../../docs/decisions.md#d-531)), which starts after the first sign-in on a new PC.
In that run three tasks would not stop; the record has the task line of the first alone, and the kernel's lines show a FUSE rename and two FUSE writes. A person's installation for all accounts writes through Flatpak's `revokefs-fuse` (in that run the journal shows the mount under `/var/tmp/flatpak-cache-…` go when the pull has ended; [an older record](../../M4/0.9.0/cases/a-card-that-comes-back-at-once-cards-8.txt) names such mounts as `fuse.revokefs-fuse`),
and the kernel cannot stop a task that waits for a FUSE answer when the program that answers was stopped first.
The case asks for its sleep between two and a half and three minutes after the new PC's start, while Firefox is still coming (in the last run its download ended 230 seconds after the start). So a sleep fails only when a request through FUSE is under way at the moment the kernel stops the tasks, the count of the table is chance, one in four against two in six, and the fault is older than this base: [KI-779](../../../docs/known-issues.md).
For [the run on the new build](vm-cases/run-52679195433-usb-new-1-a-usb-device-waits-until-the-pc-is-unlocked.txt) the program's name was not printed yet. Its one task is of the same kind and waits in a FUSE write, with the call trace that two of the three tasks of the run on the older build have, and the kernel's lines come ten seconds earlier after the start (185 s and 206 s against 195 s and 216 s). The first failing run printed none of it.
Whether one of the fifty sleeps or the SD card's fell into that download is not in their records.

Not shown: any of this on a real PC, and a sleep during another Flatpak installation that a person starts from the Store, which writes the same way. The request for the reruns also named `sleep-with-a-loaded-update`, which a run on a published build cannot do, since it needs an update that the lab makes; its job `card-new` ended with an error for that reason, and its record is not kept.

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

- A start on a real PC, and the disk's key with a real TPM. A start of NVIDIA's edition anywhere.
- A sleep and a wake on a real PC with this kernel. In VMs the sleeps above are the kernel's `s2idle` on emulated hardware.
- The way back: it was read, not tried.
