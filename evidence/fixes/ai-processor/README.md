# The AI processor belongs to root and the group `render` (E-551; D-272; KI-319)

2026-12-23, for the version after 0.1.10.

New processors have a part for AI calculations, the NPU (AMD's Ryzen AI, Intel's Core Ultra). The kernel shows it as `/dev/accel/accel0`. We went through the device files that the base opens to every program, and compared them with the kernel's
own list of published flaws. This one stood out: many flaws, and no use on this system.

## What was found

- systemd's `50-udev-default.rules` of the base says `SUBSYSTEM=="accel", GROUP="render", MODE="0666"`: everybody may use it. (The 0666 is Fedora's choice at the build.)
- No program of the base opens it. We looked for the name `accel/accel` in the programs and libraries, and for packages with "npu", "xrt", "xdna", "openvino", "onnx" and "level-zero" in their names. Only QEMU's emulators for other
  processors hold the name. Two packages fit: `intel-npu-firmware`, which the driver loads, and `onnxruntime`, which FFmpeg's filters need. Its parts
  for these devices (OpenVINO, VitisAI) are files of their own that the base does not have.
- The kernel's CVE records ([source](https://git.kernel.org/pub/scm/linux/security/vulns.git), as of 2026-12-22; a flaw is counted when its repair changed a file of the driver):

| Part | Device | Published flaws | of them in 2026 |
|---|---|---|---|
| `amdxdna`, AMD's AI processors | `/dev/accel/accel0` | 40 | 37 |
| `intel_vpu`, Intel's | `/dev/accel/accel0` | 20 | 10 |
| `amdkfd`, calculations on AMD's graphics cards | `/dev/kfd` | 104 | 67 |

  `/dev/accel` is also the place for two families of AI cards for servers, Qualcomm's (`qaic`) and Intel's (`habanalabs`). Among AMD's flaws: a write past the end of a command's memory (CVE-2026-23288), memory used after it was freed (CVE-2026-139774, CVE-2026-72093), and a crash that any user of the device can cause (CVE-2026-74716).
- **None of those for the first two is open in kernel 7.3.9** by the records ([tool](../../../tools/kernel-flaws.py)). One of `qaic` is open there (CVE-2026-157564), which matters only on a
  PC with such a card. So on a gaming PC this closes no hole that is known today. It takes away a place where new ones keep being found.

## What was done

`72-tgos-ai-processor.rules` sets the mode 0660 for the group `render`. In udev a later rule wins, and the same way was seen to work in a VM for the two devices of [E-387](../virtual-machine-devices/README.md). Nobody is in the group `render` until the PC's owner
puts them there; how is in the file and in the [help](../../../docs/when-something-goes-wrong.md). Intel's guide for its driver asks for the same: ["To access the NPU device, the user must be in the `render` or `video` group"](https://github.com/intel/linux-npu-driver/blob/main/docs/overview.md).

`image/build/udev-check.py` now reads every rule for this device too. It stops the build when TGOS's rule is missing, is hidden, or is undone by another.

## What was left alone

- `/dev/kfd`. It has more flaws, and people do use it on a gaming PC: Blender, video editors, local AI on an AMD card.
- `/dev/dri/*`: every game draws through it.
- The drivers stay loaded. Whatever a flaw does before a program asks for anything is not changed.

## Seen

| What | Level | How |
|---|---|---|
| The rule gives the device to root and `render`; thirteen ways to undo it stop the build, and rules about keyboards, scanners and graphics cards do not | UNIT | `tests/test_ai_processor.py` |
| On the unpacked base 45.20261221 the check finds nothing with TGOS's rule, and systemd's own rule without it | The base's files, not a running system | `udev-check.py --root` |
| A PC with an AI processor | **[UNTESTED]** | The VMs have none |

## Review

An independent reviewer compared the numbers with the kernel's records and tried rules of their own on the build's check. The numbers were right. What was found and changed:

- The check passed over rules that name the device by its driver, its place on the PCI bus, its kind (`accel_minor`) or an attribute that only the driver has. These differ from model to model, so each counts as "may be this device" now.
- This page and the decision said that containers reach the device as before once a person is in the group. Podman without root drops the groups of a person; the [help](../../../docs/when-something-goes-wrong.md) names the option that keeps them.
- `qaic` and `onnxruntime` were missing above.
