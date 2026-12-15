# Three kernel patches for the IOMMU, tried in QEMU (E-109, 2026-12-15)

Verification level: **VIRTUAL**. Every run was in QEMU 8.2.2 without KVM (TCG), in a cloud container. Nothing ran on a
real PC, on an AMD IOMMU or on TGOS's own kernel. The patches and the cover letter are in
[docs/upstream/patches/iommu-2026-12-15/](../../docs/upstream/patches/iommu-2026-12-15/); what they are for and how they
would be sent: [docs/upstream/iommu-lockdown-and-measurement.md](../../docs/upstream/iommu-lockdown-and-measurement.md).
Decision: [D-097](../../docs/decisions.md#d-097). The independent review and what was done about it:
[review-REPORT.md](review-REPORT.md).

The series, against mainline v7.4-rc7 (`0c2bc7e77f8a`):

1. `iommu: Check the default domain under the group mutex in store_type` (a fix, `21e151cbdb8b` in the test tree)
2. `iommu: Refuse identity default domains through sysfs under lockdown` (`f05904c10218`)
3. `iommu: Measure the IOMMU state of PCI devices as IMA critical data` (`b18983072dfa`)

The commit ids are those of the test tree, which each log's `kernel:` line names. After the tests, patch 2's `Link:`
tag was changed to a message that could be checked, and the series was exported from that tree (`520979629`,
`28f7c342b`); the code is the same (`git diff` of the two trees is empty). The patches carry no sign-off, so the ids
change again when the sender applies them.

## Setup

- **Kernels** ([kernel-config.sh](kernel-config.sh)): x86_64 defconfig with Intel IOMMU, the lockdown LSM, IMA, the TPM
  TIS driver, e1000e and lock debugging (`PROVE_LOCKING`). Built without the patches, with patch 1 only, with patches 1
  and 2, and with all three. A second configuration adds VFIO with its no-IOMMU mode and the hung-task detector
  ([config-vfio-delta.txt](config-vfio-delta.txt)); runs I, L and the whole-series K runs use it. Run I adds a 3 s
  sleep to the record's work item ([test-only-sleep.diff](test-only-sleep.diff)) to widen a race. GCC 13.3.
- **Machine:** [run.sh](run.sh) `KERNEL INITRAMFS "command line" [on|off]`: q35, 2 CPUs, 1 GiB,
  `-device intel-iommu,intremap=off` (left out with `off`), an e1000e network card. [run-tpm.sh](run-tpm.sh) adds
  swtpm as a TPM 2.0 on `tpm-tis`.
- **Tests:** [build-initramfs.sh](build-initramfs.sh) `TEST OUT.cpio.gz` builds a busybox initramfs whose `/init` is
  [tests/header.sh](tests/header.sh) followed by `tests/TEST.sh`, plus [dropcap.c](dropcap.c) (writes to a file as
  uid 0 without `CAP_SYS_RAWIO`). The header prints the lockdown messages, any lockdep report, warning, BUG, hung task or
  refused IMA record (`errno=-17`), the IMA records, and PCR 10. [decode-ima.py](decode-ima.py) turns the `iommu`
  records of a log into text. [replay-pcr10.py](replay-pcr10.py) replays the IMA log and compares it with the TPM's
  PCR 10.

Command line of every run besides the console: `intel_iommu=on iommu.passthrough=0 ima_policy=critical_data`, with
`iommu.strict=1` in runs A to H and J, and `lockdown=integrity` where the table says so. Runs D and L have no IOMMU
device and no `intel_iommu=on`. The K runs add `loglevel=4`, and the unpatched ones `oops=panic panic=5`, so that the
log ends at the oops.

## Results

"Series" is the kernel with all three patches.

| Run | Kernel | Test | Lockdown | Result |
|---|---|---|---|---|
| [A](logs/run-A-series-lockdown.log) | series | [sequence](tests/sequence.sh): unbind e1000e, write `identity`, `auto`, `DMA-FQ`, `DMA`, `identity` | yes | `identity` refused twice with EPERM ("unrestricted device DMA is restricted"); `auto`, `DMA-FQ`, `DMA` accepted. 3 records: boot, after `DMA-FQ`, after `DMA` |
| [B](logs/run-B-series-nolockdown.log) | series | sequence | no | all accepted, as before the patches. 6 records: boot and one per write; the last shows `identity` and `pci_devices_untranslated=1` |
| [C](logs/run-C-unpatched-lockdown.log) | unpatched | sequence | yes | all accepted: the group ends as `identity` under lockdown. No records |
| [D](logs/run-D-series-noiommu.log) | series | sequence, no IOMMU device | yes | the device has no group. 1 record: `iommus=0`, every device `group=none`, `pci_devices_without_group=6`, `pci_devices_untranslated=6` |
| [E](logs/run-E-series-lockdown-tpm.log) | series | sequence, with swtpm | yes | as A; the replayed IMA log matches the TPM's PCR 10 (`652d831d…`) |
| [F](logs/run-F-fix-lockdown-only-lockdown.log) | patches 1 and 2 | sequence | yes | as A, and no records (patch 3 is missing) |
| [G](logs/run-G-series-rescan.log) | series | [rescan](tests/rescan.sh): write `identity`, remove the device, rescan the bus | no | 2 records before the remove, 3 after it, 4 after the rescan; the last shows the device back as `type=DMA` |
| [H](logs/run-H-series-noop-writes.log) | series | [noop](tests/noop.sh): 200 writes of the current type and 200 of `auto`, then one change | yes | no record from the 400 writes; one from the change |
| [I](logs/run-I-series-race-sleep.log) | series + 3 s sleep | [race](tests/race.sh): write a type, remove the device during the record | no | the write and the remove return at once; no task hangs, no lockdep report |
| [J1](logs/run-J1-series-errcodes-lockdown.log) | series | [errcodes](tests/errcodes.sh): uid 0 without `CAP_SYS_RAWIO` writes each value | yes | `identity` EPERM; `auto`, `bogus`, `DMA-FQ`, `DMA` EACCES; `bogus` with all capabilities EINVAL |
| [J2](logs/run-J2-series-errcodes-nolockdown.log) | series | errcodes | no | all EACCES; `bogus` with all capabilities EINVAL |
| [J3](logs/run-J3-unpatched-errcodes-lockdown.log) | unpatched | errcodes | yes | as J2: the error codes did not change except `identity` under lockdown |
| K, [1](logs/run-K-unpatched-stress-1.log) [2](logs/run-K-unpatched-stress-2.log) [3](logs/run-K-unpatched-stress-3.log) | unpatched | [stress](tests/stress.sh): one task writes `DMA-FQ` and `DMA` in a loop while the device is removed and the bus rescanned 400 times | no | **oops in 3 of 3 runs** within about a second: NULL pointer dereference at `iommu_group_store_type+0x165` |
| K, [1](logs/run-K-fixonly-stress-1.log) [2](logs/run-K-fixonly-stress-2.log) [3](logs/run-K-fixonly-stress-3.log) | patch 1 only | stress | no | 400 cycles, no oops in 3 of 3 runs |
| K, [1](logs/run-K-series-stress-1.log) [2](logs/run-K-series-stress-2.log) [3](logs/run-K-series-stress-3.log) | series | stress | no | 400 cycles, no oops, no hung task, no lockdep report in 3 of 3 runs; about 4,100 records each |
| [L](logs/run-L-series-vfio-noiommu-lockdown.log) | series | [noiommu](tests/noiommu.sh): VFIO's no-IOMMU mode, no IOMMU device | yes | the mode works under lockdown (vfio-pci takes the device, the kernel is tainted). A record follows with the device as `group=0 type=unknown`, `pci_devices_untranslated=6` |

No run logged a lockdep report, a warning, a hung task or a refused IMA record, apart from the oopses of the unpatched
K runs. Builds and checkpatch: [build-checks.txt](build-checks.txt). A `W=1` build of the changed files gives no
warnings, also with `CONFIG_PCI=n` and with `CONFIG_SECURITY=n`. `scripts/checkpatch.pl --strict` finds one error per
patch, the missing `Signed-off-by`, which only the person who sends a patch may add, and for patch 1 a warning that it
does not know the commit in the `Fixes:` tag: the test tree is a shallow clone. That commit, `aa0958570f24` ("iommu: Add
iommu_init/deinit_device() paired functions", 2023-06-05), was fetched from the kernel's GitHub mirror and its diff
read: it added the code that frees the default domain and sets it to NULL when the last device leaves a group. Before
it, the default domain was freed only with the group.

Runs C, J3 and the unpatched K runs are the tests on the old code. Run F shows that the lockdown gate works without
the record. The K runs of patch 1 alone show that the fix by itself stops the oops.

## Faults found by the tests and the review, and fixed

1. **IMA dropped records** (first version of the record). IMA logs a record only once, so a return to an earlier type
   was not recorded and the last record showed the wrong type
   ([log](logs/fault-1-first-version-dedup.log): `errno=-17` twice, 4 records for 6 states). Each record now starts
   with `seq=<n>`.
2. **A hang** (first version, found by the review). The record was taken inside the type file's write; with a sleep
   added there and the device removed meanwhile, the writer hung
   ([log](logs/fault-2-first-version-hang.log): "blocked for more than" messages). The record is now taken from a
   work item; run I is the same test on the new code.
3. **A crash in unpatched Linux** (found by the stress test, runs K). Patch 1 fixes it.
4. **The same crash, made worse by this work** (second version, log not kept). Patch 3's first rework read the group's
   default domain type right after taking the lock, so the race above oopsed on `DMA` writes too. The read now comes
   after patch 1's check.

## Not shown

- Real hardware, AMD's IOMMU, ARM's SMMU, a Thunderbolt or other real hotplug (run G removes and rescans by sysfs).
- SELinux's lockdown hook, which can decide per domain. Only the lockdown LSM was tried.
- A full IMA policy loaded from user space. The boot record is logged only if a policy that measures it is in force
  when the iommu core's late sync initcall runs (`ima_policy=critical_data` or a built-in rule).
- Domains that drivers attach themselves (VFIO or iommufd giving a device to a guest): the record shows the default
  domain only.
- Whether the maintainers accept the approach. Nothing was sent.
