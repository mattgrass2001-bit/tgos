# Ready-made addresses past the IOMMU (ATS), 2026-12-23

E-645, [D-333](../../docs/decisions.md#d-333), [KI-374](../../docs/known-issues.md). For the version after 0.1.10.

With ATS (Address Translation Services, a part of PCI Express) a card asks the IOMMU for an address once and then sends ready-made addresses, which the IOMMU passes on without a check. AMD's IOMMU specification
(48882, revision 2.62) says so in public. A card that is made for cheating can claim ATS.

## What holds in which PC

| PC | Protected Gaming Mode | How it is known |
|---|---|---|
| AMD processor | Refused. `amd_iommu=force_isolation` makes the driver ignore what a card offers | The source of 7.3 and 7.4 (`iommu_init_device()`, `pdev_enable_cap_ats()`). Not seen running: QEMU's AMD IOMMU lacks a feature that the driver asks for, so ATS stays off there without the word too |
| Intel processor, the firmware lists no slot (no ATSR table) | Refused for every card in a slot | The source (`dmar_ats_supported()`). The development PC is such a PC (PHYSICAL, 0.1.9's kernel 7.3.6: "No ATSR found") |
| Intel processor, the firmware lists the slot. How many PCs that are is not known; we assume mostly servers and workstations | **Allowed: open** | VIRTUAL, the base's kernel 7.3.9: ATS is on for a card in a slot ([output](small-vm-output.txt), "Intel, the protected line") |

## Why `pci=noats` is not on the line

`pci=noats` refuses ATS to every device of every PC, and in the VM it did. It was planned for the protected line. But some devices inside Intel processors need ATS, and their firmware says so (table SATC, flag `ATC_REQUIRED`).
Intel's maintainer of the driver wrote on 2024-09-04 that `pci=noats` can then lead to a failure to start, above all with a graphics device, and proposed a repair
([mailing list](https://lkml.indiana.edu/hypermail/linux/kernel/2409.0/04210.html); his example is a Meteor Lake PC). The repair is in the source of neither 7.3 nor 7.4. The development PC's firmware lists such a device ("SATC flags: 0x1").
Its slots are closed without the word. So the word would add nothing there, and it could cost the picture.

What happens on such a PC with `pci=noats` was not tried **[UNTESTED]**.

## The judge

IO-1 did not ask for `amd_iommu=force_isolation`, so a start on an AMD PC without the word passed, with ATS on. Now the check fails without it. Every version of TGOS since 0.1.6 has the word on its line, so no PC that TGOS set up is
refused. Which processor a remote PC has is only its own word, so the word is asked for on every line there. A PC that judges itself and has an Intel processor does not need it. On an Intel PC the check passes and says what is not shown.

`tests/test_ats.py` (UNIT, on the event log of a lab VM). On the code before the change 15 of its 18 tests fail. Four faults were put into the new code, and the tests noticed each ([list](planted-faults.txt)).

## What this does not show

- An AMD PC with a card that claims ATS. No AMD PC was available.
- That a card in an Intel PC whose firmware lists its slots sends no ready-made addresses. The firmware's table says which PCs these are. The initrd could write that into its record ([roadmap](../../docs/roadmap.md), task 16).
- NVIDIA's closed driver parts, and the speed of a card in an Intel PC with and without ATS.

The VM: `tools/run.py` with `tools/guest.py` as its first program, QEMU without KVM, as they ran. Their paths are those of the machine that ran them.
