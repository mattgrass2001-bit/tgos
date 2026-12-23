# A virtual machine that does not say so (E-690 to E-693)

TGOS's result `met` has to mean a real PC. Two cases were open and untried (KI-42):

1. A virtual machine that `systemd-detect-virt` does not report. The PC's own check, `tgos status`, asked nothing else.
2. A virtual machine that is given a real TPM, the security chip of the PC it runs on. Its certificate is genuine, so the verifier's certificate check has nothing to object to.

Decisions: [D-355 and D-356](../../docs/decisions.md#d-355). Code: [`virtual.py`](../../src/tgos/policy/virtual.py) (what counts and what it means) and
[`virtsigns.py`](../../src/tgos/status/virtsigns.py) (what is read on the PC). Tests: [`test_virtual_signs.py`](../../tests/test_virtual_signs.py).

**Level: VIRTUAL and UNIT.** No real chip was handed to a virtual machine, and nothing here ran on the development PC. This page says what the check does and what it cannot do. It is no guide to hiding a virtual machine, and we hid none
(below).

## The result

| Case | Before | Now | Level |
|---|---|---|---|
| systemd reports no virtual machine, `tgos status` | TPM-1 passes, no VIRT-1; the verdict could be `met` | TPM-1 and VIRT-1 warn; at most `met_on_virtual_tpm` | the checks VIRTUAL, the verdict UNIT |
| The same machine, judged by a verifier | `met_on_virtual_tpm`: the TPM's certificate is no chip maker's | the same | UNIT; the certificate check itself VIRTUAL in every release run |
| A real chip that the PC around the machine started first, as every PC's firmware does | `not_met`: the chip already holds that PC's start, so the machine's log does not give the chip's values | the same | VIRTUAL with a software TPM that stayed switched on; UNIT for the verifier |
| A real chip that only the machine started, with the usual firmware for virtual machines | `met` | `met_on_virtual_tpm`: the start-up log that the chip signs names that firmware | UNIT |
| A real chip, and a machine that also says `kvm` or another name about itself | `met`, with a remark in VIRT-1 | `met_on_virtual_tpm` | UNIT |
| A real chip that nothing else started, and a machine changed so that it shows none of the signs | `met` | **`met`, still open** ([below](#what-stays-open)) | THEORETICAL |

## What counts as a sign

Each sign is something that a virtual machine's program or firmware puts there. One is enough. A sign only takes away: with one, TPM-1 and VIRT-1 warn and the verdict is at most `met_on_virtual_tpm`. No sign is never called "this is a real PC".

| Sign | Where it is read | Where it is known from |
|---|---|---|
| The firmware names itself as one for virtual machines: `edk2-` and a date, `GCE Virtual Firmware`, or EDK II's bare release number or no version together with the two addresses at which OVMF unpacks itself | the first event of the start-up log. PCR 0 covers it, so a remote verifier does not have to believe the PC | the 132 logs of our own lab (`edk2-20261117-…`), Ubuntu's OVMF 2024.02 (E-691), 21 published logs of virtual machines |
| The processor says that a hypervisor runs below the system | `/proc/cpuinfo` | [`virt.c`](https://github.com/systemd/systemd/blob/main/src/basic/virt.c), which reads the same bit |
| The ACPI tables name their maker: `BOCHS` (QEMU), `VBOX`, `VMWARE`, `VRTUAL` (Hyper-V), `PRLS` (Parallels), `XEN`, `BHYVE`, `FIRECK`, `CLOUDH`, `CROSVM`, `ACRN` | `/sys/firmware/acpi/tables` | the sources of QEMU 11.1.4, VirtualBox 7.2.24, Xen 4.20.4, FreeBSD 15.1, Firecracker, cloud-hypervisor, crosvm and ACRN; published tables of [Hyper-V](https://gist.github.com/Manouchehri/cf05767abe0d7e4afcfcd22d442bf5f3), [VMware](https://gist.github.com/Manouchehri/9f34c105a439fe554d9dfeab59a75064) and [Parallels](https://bugs.archlinux.org/attachments/26407/7608/dmesg.log) |
| ACPI devices `QEMU0001`, `QEMU0002`, `QEMUVGID`, `VMBUS` | `/sys/bus/acpi/devices` | QEMU's source; Linux' driver for Hyper-V |
| PCI devices of QEMU (`1b36`, `1234:1111`, the subsystem `1af4:1100`), VirtualBox (`80ee`), VMware (`15ad`), Xen (`5853`), Parallels (`1ab8`), Hyper-V's screen (`1414:5353`) | `/sys/bus/pci/devices` | [pci.ids](https://pci-ids.ucw.cz/), QEMU's source |
| The TPM says that it is IBM's program (`IBM`, `SW`), which swtpm runs | the question that `tgos status` asks the TPM anyway | libtpms 0.10.2 |

A TPM that is a program is no proof of a virtual machine: a program can also stand in for the chip of a real PC. The rows therefore say "there are signs of a virtual machine". That it costs `met` is right in both cases.

## Real PCs must not get a sign

A false alarm would take `met` from an honest player. So we looked at what real PCs show. All of it is published by others, and none of it is copied here.

| What | How many real PCs | With a sign |
|---|---|---|
| ACPI tables, [linuxhw/ACPI](https://github.com/linuxhw/ACPI) | 717 (and one virtual machine, found) | 0 |
| PCI devices, [linuxhw/LsPCI](https://github.com/linuxhw/LsPCI), mostly from 2024 and 2025 | 1,298 (and two virtual machines, both found) | 0 |
| Start-up logs in the test data of [go-eventlog](https://github.com/google/go-eventlog), [go-tpm-tools](https://github.com/google/go-tpm-tools), [go-attestation](https://github.com/google/go-attestation), [tcglog-parser](https://github.com/canonical/tcglog-parser), [tpm2-tools](https://github.com/tpm2-software/tpm2-tools), [tpm2-tss](https://github.com/tpm2-software/tpm2-tss), [keylime](https://github.com/keylime/rust-keylime) and [sbctl](https://github.com/Foxboron/sbctl) | 14, and 23 of virtual machines, of which 21 are found | 0 |

Which logs come from real PCs is our reading of the makers' names in them; most projects do not say. The samples hold few AMD desktops of the last two years (13 with AM5) and no start-up log of one. "0 of 1,298" is not "no real PC has it".

These look like a sign and are none, because real PCs have them. The tests hold their shapes:

- **Firmware parts at low addresses.** A Dell server has one at address 0, two ThinkPads have one at 155 MiB. MSI boards with the free firmware Dasharo log their only part at 8.6 MiB, where OVMF's lie too. Our first rule, "below 16 MiB", would have accused them. Only
  OVMF's two exact addresses together count now, and only beside a version that OVMF writes.
- **A firmware without a version.** Dell laptops and Dasharo have that.
- **A log that does not give the TPM's values.** This happens on real PCs (an MSI laptop, a Gigabyte board with Pluton, the Framework 13 with AMD). MB-1 fails there as before, and nothing calls the PC a virtual machine.
- **Other people's names.** `GOOGLE` in a Chromebox's tables, `PTLTD` and `PTL` in 34 real PCs', `MSFT` in Surface PCs' and as the maker of the Pluton TPM, `xCG fTPM` in a real Chromebook's TPM, the chipset `8086:29c0` that QEMU imitates (18 real desktops of the 1,298), and virtio's vendor id
  `1af4`, which some network cards show to a real server.
- **An empty owner's key (PK)** of Secure Boot: a real server has that.
- **Programs for virtual machines that are installed on the PC.** We do not look for them. They say nothing about the PC they are installed on.

## The runs (E-691)

[`two-starts.py`](two-starts.py) starts two small virtual machines, one after the other, with the kernel of Bazzite's base, UEFI firmware and one software TPM. The first is an ordinary one. For the second the TPM stays switched on with
the first start still in it: a chip that a PC hands to a virtual machine is in that state. In each, `tgos status` runs once with systemd's real answer and once with a stand-in for `systemd-detect-virt` that says "none".

**No virtual machine was disguised for this.** What the check says about a machine that systemd does not report depends on systemd's answer alone, so changing the answer is enough. The lab's rule stays: no hidden hypervisor bit, no
borrowed names ([`lab/lib.sh`](../../lab/lib.sh)).

| | The code before ([old.txt](runs/old.txt)) | Now ([new.txt](runs/new.txt)) |
|---|---|---|
| First start, systemd says `qemu` | TPM-1 warns | TPM-1 warns, and VIRT-1 names the signs |
| First start, systemd says `none` | **TPM-1 passes, VIRT-1 is missing** | TPM-1 warns; VIRT-1 names six kinds of signs |
| The TPM was handed on | MB-1 fails: PCR 0 to 7 and 9 do not fit the log | the same |
| The TPM was handed on, systemd says `none` | MB-1 fails; **TPM-1 passes, VIRT-1 is missing** | MB-1 fails; TPM-1 and VIRT-1 warn |

These small systems have no Secure Boot and no TGOS boot chain, so their verdict is `not_met` either way. The step from `met` to `met_on_virtual_tpm` is UNIT: the tests take a start that meets everything and change only what the sign is.
With the code before, 46 of the 71 tests fail; the ones about the verdict fail because it said `met`.

To repeat it: unpack a base with `tools/unpack-base.py`, then `python3 -I evidence/virtual-signs/two-starts.py BASE TREE`. It needs QEMU, OVMF and swtpm, no root, and about 90 seconds.

## A real server's log that TGOS could not follow (E-693, KI-396)

While looking for false alarms we found one of another kind. Some processors measure the firmware themselves before it runs (H-CRTM). PCR 0 then starts at 4 instead of 0. TGOS followed only the log entry that says where PCR 0 starts, and a server
with a Hygon processor has no such entry. For its log TGOS computed `2162942d…`, and the machine's PCR 0 was `15f4e6ca…` (both SHA-1, from the tests of tpm2-tss 4.2.3). MB-1 would have failed on an honest machine. Now the
measurement itself is enough, and the value fits. `tpm2_eventlog` and our own second reader, `tools/check-evidence-files.py`, still start at 0 for such a log. No PC for games is known to do this.

## What stays open

**A real chip that only the virtual machine starts, in a machine that shows none of these signs (KI-395).** Everything the chip signs is then what that machine told it. No check on the PC and no question to the chip can tell this from a real PC, because a TPM's
certificate says that the chip is genuine and not which PC it sits in. It takes a chip that the PC's own firmware did not start, or that was started anew while the PC ran. Attacks of the second kind on separate chips are published
([2018](https://www.usenix.org/conference/usenixsecurity18/presentation/han), [2024](https://mkukri.xyz/2024/06/01/tpm-gpio-fail.html), [2025](https://arxiv.org/abs/2608.14736)). For TPMs inside the processor we found none; that is not a proof that there is none.

What could settle it is not in TGOS's hands:

- **A platform certificate**, in which the PC's maker signs which chip belongs to which PC. The TCG has a format for it. We found it for business PCs and servers, and for no board that is sold to players.
- **A start that the processor itself measures again later** (D-RTM; on Intel TXT, on AMD SKINIT). Upstream Linux does not have what is needed for it.
- **The game service's own rule**, for example to accept only TPMs inside the processor. TGOS's signed result names the TPM's maker (`platform.tpm_manufacturer`), so a service can decide that.

A real chip in a virtual machine has to be tried before version 1.0 says anything about it with a level above UNIT ([6.7](../../docs/release-criteria-1.0.md#limits-that-09-names)). The development PC's chip is not used for that.

A related case is another one: a second, clean PC that answers in place of the first (threat model [R6](../../docs/threat-model.md)).
