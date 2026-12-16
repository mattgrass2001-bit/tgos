# E-229: the 0.1.8 installer has the graphics drivers but not their firmware, as 0.1.7's had

KI-06 is about the message "GPU failed to initialize", which appears while the stick starts. The installer's own system has the
graphics drivers but not the firmware that they load. The first real installation saw it with the 0.1.7 ISO
([record](../../physical/first-install-2026-12-10.md), E-062). KI-06 said "[UNVERIFIED]" for whether 0.1.8 changes this.
This record reads the answer from the published 0.1.8 ISO. Level: **read from the published file**. No PC and no VM started
it for this record, and nothing in it was run.

## What was read

[run.sh](run.sh) checks part 3 of [release `v0.1.8`](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.8)
against the release's `SHA256SUMS`. It then finds `images/install.img` through the ISO's directory, which
[isoread.py](isoread.py) reads from part 1 with HTTP ranges. Last, it takes the file out of part 3 and lists it with
`unsquashfs -l`. That file is the system the installer runs: Anaconda and Fedora's kernel. The output is in
[gpu-firmware.txt](gpu-firmware.txt).

## What it shows

- The installer runs Fedora's kernel `7.3.8-300.fc45`, not TGOS's.
- It has the drivers `amdgpu`, `radeon`, `i915`, `xe` and `nouveau`.
- `/usr/lib/firmware` has 3,081 entries, files and folders together. There are none under `amdgpu/`, `radeon/`, `i915/` or `xe/`.
- `nvidia/` holds only firmware for NVIDIA's Tegra chips, which are ARM systems-on-chip, not for graphics cards.
- The firmware packages are Fedora's packages for Wi-Fi, Bluetooth, sound and `linux-firmware`.
- None of Fedora's separate graphics firmware packages is there: `amd-gpu-firmware`, `intel-gpu-firmware` and
  `nvidia-gpu-firmware` are all missing.

So with the 0.1.8 ISO, AMD and Intel graphics drivers find no firmware and give up, as with 0.1.7. On AMD and Intel cards the
installer then stays on the firmware's simple screen. Its pages worked that way with 0.1.7 on the Radeon RX 9070 XT (PHYSICAL,
E-062). For 0.1.8 on a real PC this is THEORETICAL: E-208 installed this ISO in a lab VM, which has no such card. What
`nouveau` does on an NVIDIA card without the firmware was not looked at. The installed TGOS has the firmware
([0.1.7 check](../../handoff/hardware-support-0.1.7.txt)).

## Not done

- No change to the ISO. The message is cosmetic, and adding Fedora's graphics firmware to the installer would make it larger.
- Whether the ISO's build (bootc-image-builder) can add packages to the installer's own system was not looked into.
