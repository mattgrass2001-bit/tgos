# Independent review of the first version (E-109, 2026-12-15)

A separate assistant session, which had not written the patches, reviewed the first two-patch version (the lockdown
gate and the IMA record) against v7.4-rc7. It read the code, built it with other configurations and ran its own QEMU
tests. This file sums up its findings from its report, which is not kept word for word, and says what was done about
each. Two of its logs are kept as [logs/fault-1-first-version-dedup.log](logs/fault-1-first-version-dedup.log) and
[logs/fault-2-first-version-hang.log](logs/fault-2-first-version-hang.log). The tests of the fixed series are in the
[README](README.md).

| Id | Finding | What was done |
|---|---|---|
| H1 | **Possible deadlock.** The record was taken inside the type file's store. Its walk over the PCI devices drops group references; dropping a group's last one removes the group's sysfs files, which waits for the store that is running. Shown with a sleep added to the record and the device removed meanwhile: the writer hung. | The record is taken from a work item. The store, the bus notifier and the other triggers only schedule it. Run I repeats the test with a sleep in the work item: no hang. The stress runs K pass too. |
| H2 | **No build with `CONFIG_PCI=n`**: the per-device function was unused, and `-Werror` failed. | The function is inside `#ifdef CONFIG_PCI`. `W=1` builds with `CONFIG_PCI=n` and with `CONFIG_SECURITY=n` are clean ([build-checks.txt](build-checks.txt)). |
| M1 | **Changes without a record.** A remove and rescan, or a hotplug, changes a group, and nothing was recorded until the next write to a type file. | A record is also taken when a PCI device is added to or removed from the bus or a group, and when an IOMMU is registered or unregistered. Run G. |
| M2 | **Refusing `auto` protects nothing.** `auto` gives the type the group had at boot, which a remove and rescan gives too. | `auto` is allowed. Patch 2's title, changelog and comment, D-097 and the cover letter's questions were changed. |
| M3 | **The documents claimed more than the record shows.** It is PCI only and shows the default domain only; the boot record comes before asynchronous probes end; VFIO's no-IOMMU mode showed as `type=unknown` and was not counted. | The record now counts `pci_devices_untranslated` (no group, no default domain, identity, or a type it does not know) and follows device changes after boot (M1). The changelog, the cover letter and the draft say what it does not show. Run L. |
| M4 | **`default=translated` with no IOMMU at all.** | The header prints the configured type name (`identity`, `DMA` or `DMA-FQ`) and `iommus=<n>`, the number of registered IOMMUs. Run D shows `iommus=0`. |
| M5 | **"TGOS could rely on lockdown instead of the `CAP_SYS_RAWIO` drop" was too strong.** VFIO's no-IOMMU mode is gated only by `CAP_SYS_RAWIO`, and works under lockdown. | D-097, the draft and the threat model say that the drop stays needed. Run L shows the mode under lockdown. |
| M6 | **Error codes changed**: `EINVAL` instead of `EACCES` for an unknown string from a caller without the capabilities, and `EPERM` for `identity` under lockdown. | An unknown string is parsed into -1 and refused with `EINVAL` after the capability check, as before. Only `identity` under lockdown changes (`EPERM`), and the changelog says so. Runs J1 to J3. |
| Low 1 | Writes that change nothing were recorded (about 90,000 records in 90 s). | Only a real change of type is recorded. Run H. |
| Low 2 | A failure of IMA to record is ignored. | Kept, and the changelog says so: the record is evidence for a verifier, not a control. |
| Low 3 | The ABI document of the type file was not updated. | Patch 2 adds the refusal under lockdown to `Documentation/ABI/testing/sysfs-kernel-iommu_groups`. |
| Low 4 | The AI disclosure was only in the cover letter, and the draft said "must" where the kernel's text says "should". | Each changelog says that an AI assistant wrote it. The draft explains the DCO and how to write the cover letter again after `git am`. |
| Low 5 | The tests could not be rebuilt from the repository. | [build-initramfs.sh](build-initramfs.sh), the tests in [tests/](tests/), and `run.sh` takes the initramfs as an argument. |
| Low 6 | The draft's example said three devices were left out; it was four. | The example was replaced. |
| Low 7 | The log of the IMA duplicate fault was not kept. | Kept as fault 1. |
| Low 8 | "When the initcalls end" was loose. | The texts say the iommu core's late sync initcall, which now waits for the record; later devices are covered by M1. |
| Low 9 | The `Link:` tag should name the 2021 patch's own message, and the VFIO maintainer should be in Cc. | The patch's own message id could not be checked from here (lore refused the fetch), so the tag links the thread's review message that asked for the generic reason, which was checked. The draft names the VFIO maintainer for Cc. |
| Low 10 | The cover letter's claim about Epic's requirements had no source. | It links Epic's announcement and its Linux setup article. |

The stress test written for H1 then found a crash that is in unpatched Linux (fault 3 in the README); it became patch 1.
