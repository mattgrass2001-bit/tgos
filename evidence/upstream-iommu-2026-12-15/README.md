# Two kernel patches for the IOMMU, tried in QEMU (E-109, 2026-12-15)

Verification level: **VIRTUAL**. Every run was in QEMU 8.2.2 without KVM (TCG), in a cloud container. Nothing ran on a
real PC, on an AMD IOMMU or on TGOS's own kernel. The patches and the cover letter are in
[docs/upstream/patches/iommu-2026-12-15/](../../docs/upstream/patches/iommu-2026-12-15/); what they are for and how they
would be sent: [docs/upstream/iommu-lockdown-and-measurement.md](../../docs/upstream/iommu-lockdown-and-measurement.md).
Decision: [D-097](../../docs/decisions.md#d-097).

## Setup

- **Kernel:** mainline v7.4-rc7 (`0c2bc7e77f8a`), x86_64 defconfig with the changes in
  [kernel-config.sh](kernel-config.sh): Intel IOMMU, the lockdown LSM, IMA, the TPM TIS driver, e1000e and lock
  debugging (`PROVE_LOCKING`). Built three times: without the patches, with patch 1 only, and with both. GCC 13.3.
- **Machine:** [run.sh](run.sh): q35, 2 CPUs, 1 GiB, `-device intel-iommu,intremap=off`, an e1000e network card.
  [run-tpm.sh](run-tpm.sh) adds swtpm as a TPM 2.0 on `tpm-tis`.
- **Test:** the initramfs runs [initramfs-init.sh](initramfs-init.sh) with busybox. It unbinds e1000e from its device
  (group 2), then writes `identity`, `auto`, `DMA-FQ`, `DMA` and `identity` again to the group's type file, and prints
  the result and the type after each write. Then it prints the lockdown messages and the IMA log.
  [decode-ima.py](decode-ima.py) turns the IMA records into text. [replay-pcr10.py](replay-pcr10.py) replays the
  IMA log and compares the result with the TPM's PCR 10.
  Runs A to D used the script without its last block (the whole IMA log and PCR 10), which was added for run E.

## Results

| Run | Kernel | Command line (besides the console) | Writes: identity, auto, DMA-FQ, DMA, identity | IMA records `iommu-state` |
|---|---|---|---|---|
| [C](run-C-unpatched-lockdown.log) | v7.4-rc7, unpatched | `intel_iommu=on iommu.passthrough=0 iommu.strict=1 lockdown=integrity ima_policy=critical_data` | all accepted: the group ends as `identity` under lockdown | none |
| [A](run-A-patched-lockdown.log) | both patches | the same | refused (EPERM, "unrestricted device DMA is restricted"), refused, accepted, accepted, refused | 3: boot (`DMA`), after `DMA-FQ`, after `DMA` |
| [B](run-B-patched-nolockdown.log) | both patches | the same without `lockdown=integrity` | all accepted, as before the patch | 6: boot and one per write; the last shows `identity`, the current type |
| [D](run-D-patched-noiommu.log) | both patches | `iommu.passthrough=0 iommu.strict=1 lockdown=integrity ima_policy=critical_data`, no IOMMU device | the device has no group; nothing written | 1: every device `group=none`, `pci_devices_without_group=6` |
| [E](run-E-patched-lockdown-tpm.log) | both patches | as A, with swtpm | as A | 3, as A; the replayed IMA log matches the TPM's PCR 10 |
| [F](run-F-patch1-only-lockdown.log) | patch 1 only | as A | as A | none (patch 2 is missing) |

No run logged a lockdep report, a warning or a BUG. `scripts/checkpatch.pl` finds one error per patch, the missing
`Signed-off-by`, which only the person who sends a patch may add. A `W=1` build of the changed files gives no warnings.

Run C is the test on the old code: on unpatched v7.4-rc7 the kernel accepts `identity` under `lockdown=integrity`,
and the IMA log holds only the boot aggregate and `kernel_version`.

## A fault found by the test, and fixed

The first version of patch 2 had no sequence number. In run B with that version, IMA refused two records
(`audit ... op=measuring_critical_data ... errno=-17`). IMA logs a record only once, so the switch back to `DMA` and
then back to `identity` was not recorded. The last record showed `DMA-FQ` while the group was `identity`, so a
verifier would have read the wrong state. Each record now starts with `seq=<n>`, and records are taken under a mutex.
The runs above are of the fixed version: run B has six records, and its last one shows `identity`.

## Not shown

- Real hardware, AMD's IOMMU, ARM's SMMU, a Thunderbolt or other hotplugged device. A device added after boot gets no
  record until the next write to a type file.
- SELinux's lockdown hook, which can decide per domain. Only the lockdown LSM was tried.
- A full IMA policy, such as one that a distribution loads from user space. The record at boot is logged only if the
  policy is in force at the end of the initcalls (`ima_policy=critical_data` or a built-in rule).
- Whether the maintainers accept the approach. Nothing was sent.
