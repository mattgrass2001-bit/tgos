# A judge that is harder to fool (E-640 to E-642, E-644)

Four ways in which the verdict could say yes without knowing it, and what the version after 0.1.10 does about each. Decisions: [D-330](../../docs/decisions.md#d-330),
[D-331](../../docs/decisions.md#d-331), [D-332](../../docs/decisions.md#d-332). Known issues: KI-370 to KI-373 in [known-issues.md](../../docs/known-issues.md).

**Level: UNIT.** The real verifier and policy engine judged event logs of lab VMs (VIRTUAL) and changed copies of them. The published initrds were read from the registries. One line comes from
the development PC (PHYSICAL, below). No PC and no VM was started for this.

| | Up to 0.1.10 | After it |
|---|---|---|
| **E-640**, a start without `tgos.mode=protected` | Nothing compared its kernel and its initrd with the lists: K-10 said `n/a`, and the verdict was `met` with a changed initrd or an old signed kernel | K-10 is `unknown`, so the verdict is `not_met`, on every system |
| **E-641**, "the IOMMU is on", "the BPF LSM is active" | Remotely, the option on the measured line and the PC's own report were enough for IO-1 and K-5. Root writes that report | The record that the initrd writes into PCR 11 decides, on a line with `systemd.import_credentials=no`. An initrd that writes none (0.1.6 to 0.1.8) is believed until 2027-01-21 |
| **E-642**, a GRUB with published flaws (2.12-81, 2.12-83) | K-1 accepts it, SB-5 warns | The same, and K-1 can refuse it from a day on. **The day is 2027-01-22** (set on 2026-12-23, after this record): 30 days after a stable version with GRUB 2.12-84 at the earliest ([roadmap](../../docs/roadmap.md), task 14) |
| **E-644**, `vsyscall=emulate` on the line | K-6 accepted it, and refused `clearcpuid=lass`. Since Linux 7.3 both switch off LASS, which keeps the kernel from reading a program's addresses by mistake and the reverse | K-6 refuses both |

For E-644 we read the kernel's source, `vsyscall_setup()` in `arch/x86/entry/vsyscall/vsyscall_64.c`: v7.3 calls `setup_clear_cpu_cap(X86_FEATURE_LASS)` when the mode is `emulate`, v6.18 has no such line. Nobody tried it on a
running kernel **[UNTESTED]**.

## What was checked

- **Which initrds write the record.** [initrd-reads.txt](initrd-reads.txt): the initrds of 0.1.9 (both variants) and those listed for 0.1.10 hold the program and start it; those of 0.1.6 to 0.1.8 do not. The tool reads
  that from the file, so the list is not a claim by hand. `python3 -I tools/bootfiles.py verify`: 8 entries, 0 problems.
- **What a real PC writes.** [real-pc-word.txt](real-pc-word.txt): the initrd of 0.1.9 on the development PC wrote a word that meets every point. So this PC, with an Intel processor, is not refused by the stricter rule.
- **The new tests fail on the old code.** [old-code-new-tests.txt](old-code-new-tests.txt).
- **Planted faults.** [planted-faults.txt](planted-faults.txt): the program [planted_faults.py](tools/planted_faults.py) puts one mistake at a time into the code; the tests have to notice each.
- **The whole suite.** [suite.txt](suite.txt).
- **A second review**, [review.md](review.md).

## What this does not show

- **Which system files run.** The kernel and the initrd are known, the files in `/usr` are not: K-11 shows them and does not count ([KI-314](../../docs/known-issues.md)).
- **A device that the IOMMU leaves out.** When the record names a PCI device without an IOMMU group, IO-1 still passes and says so. The firmware's table of an honest PC can leave a device out; how many do is not known.
- **Devices that appear after the initrd looked** (a Thunderbolt dock plugged in later) are not in the record. Protected Gaming Mode keeps them in the IOMMU's care, but no measurement says so.
- **A verifier older than this** still says `met` in the first two cases. The verifier decides, not the PC.
- **A GRUB with flaws passes until the day is set.** Code that runs in such a GRUB could also write the records that the other checks read.
- **A PC with an AMD processor, one with the NVIDIA edition, a laptop:** no record of a real one was read.
