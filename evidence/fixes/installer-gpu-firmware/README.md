# E-229: the 0.1.8 installer has the graphics drivers but not their firmware, as 0.1.7's had

KI-06 is about the message "GPU failed to initialize", which appears while the stick starts. The installer's own system has the
graphics drivers but not the firmware that they load. The first real installation saw it with the 0.1.7 ISO
([record](../../physical/first-install-2026-12-10.md), E-062). KI-06 said "[UNVERIFIED]" for whether 0.1.8 changes this.
This record reads the answer from the published 0.1.8 ISO. Level: **read from the published file**. No PC and no VM started
it for this record, and nothing in it was run.

## What was read

[run.sh](run.sh) checks parts 1 and 3 of [release `v0.1.8`](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.8)
against the release's `SHA256SUMS`. Part 1 holds the ISO's directory, and [isoread.py](isoread.py) reads it. Part 3 holds
both files that the installer starts from:
- `images/pxeboot/initrd.img`: the initrd that the installer's kernel starts with. It is one xz-compressed cpio archive, and
  the script lists it with `cpio -t`.
- `images/install.img`: the installer's own system, Anaconda and Fedora's kernel, which the initrd switches into. It is a
  squashfs, and the script lists it with `unsquashfs -l`. [rpmnames.py](rpmnames.py) also reads the package names from its
  rpm database.

The output is in [gpu-firmware.txt](gpu-firmware.txt).

## What it shows

- Both the initrd and install.img have Fedora's kernel `7.3.8-300.fc45`, not TGOS's.
- Both have the drivers `amdgpu`, `radeon`, `i915`, `xe` and `nouveau`.
- The initrd's `/usr/lib/firmware` has 215 entries, none of them for graphics.
- install.img's `/usr/lib/firmware` has 3,081 entries. There are none under `amdgpu/`, `radeon/`, `i915/` or `xe/`, and `nvidia/`
  holds only firmware for NVIDIA's Tegra chips, which are ARM systems-on-chip, not graphics cards.
- install.img's rpm database has 919 packages. The firmware packages among them are for Wi-Fi, Bluetooth, sound and
  `linux-firmware`. Fedora's separate packages `amd-gpu-firmware`, `intel-gpu-firmware` and `nvidia-gpu-firmware` are not
  among them.

So the 0.1.8 installer behaves as 0.1.7's did. Its AMD and Intel graphics drivers find no firmware at either stage and give up,
and the installer stays on the firmware's simple screen. With 0.1.7 its pages worked that way on the Radeon RX 9070 XT
(PHYSICAL, E-062). For 0.1.8 on a real PC this is THEORETICAL: E-208 installed this ISO in a lab VM, which has no such card.
What `nouveau` does on an NVIDIA card without the firmware was not looked at. The installed TGOS has the firmware
([0.1.7 check](../../handoff/hardware-support-0.1.7.txt)).

## Review

An independent check (Sonnet) ran `run.sh` again in a new folder, and its output was byte-identical. It also found no
graphics firmware anywhere else, in install.img or in the initrd. It said "not ready" over 1 medium and 4 low findings, all
answered:
- **Medium:** the first version listed only install.img and still spoke of "the installer". The initrd is now read too.
- **Low:** the package names were not checked by name. They are now looked up in the rpm database.
- **Low:** only part 3 was hashed. Part 1, which holds the ISO's directory, is now hashed as well.
- **Low:** the rows in known-issues.md and in the guide gave no level. They now do.
- **Low, left as it is:** isoread.py does not handle files in several extents, Joliet or Rock Ridge. Neither file needs that.

## Not done

- No change to the ISO. The message is cosmetic, and adding Fedora's graphics firmware to the installer would make it larger.
- Whether the ISO's build (bootc-image-builder) can add packages to the installer's own system was not looked into.
