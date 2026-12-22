# Review: E-377 posture word and K-13 (origin/dev...72609f7a)

Ran test_posture, test_pin_initrd_scripts, test_deployment_pin: 334 passed (bash 5.2). No shellcheck here. No edits to the worktree.

## Findings

1. **K-13 will very likely FAIL on every AMD PC with a healthy IOMMU** (significant; fairly sure, not seen on AMD hardware here).
   `tgos-measure-deployment.sh` counts every entry of /sys/bus/pci/devices without `iommu_group` (the `no_group` loop);
   `posture.py` judge() makes any non-zero count bad ("the IOMMU does not translate their DMA").
   On AMD-Vi the root complex 00:00.0 and the IOMMU's own function 00:00.2 commonly have no group. Sources:
   [kernel patch](https://lkml.iu.edu/hypermail/linux/kernel/1602.2/05730.html) (00:00.0 not IOMMU-covered on some systems),
   [a user's group listing](https://forum.level1techs.com/t/fixed-some-devices-dont-have-iommu-groups/119359) (00:00.0 and 00:00.2 ungrouped).
   Demo: `test_amd_no_group.py` (all other devices translated -> K-13 FAIL, no_group=2).
   The IOMMU function does not sit behind itself, so the FAIL text is wrong for it. Possible fix: record addresses or
   class of ungrouped devices, or exclude class 0806 (IOMMU) and 0600 (host bridge); check on a real AMD PC first.
   Intel VT-d normally groups all devices (the dev PC's count was not checked for ungrouped devices).

2. **"A device that appears later gets the kernel's default type, which the measured command line sets" is not true in general**
   (checks.py posture_check PASS detail; posture.py module docstring; the doc claim, not the logic). Sure from the source.
   `iommu_get_default_domain_type()` (drivers/iommu/iommu.c ~1879) asks each driver's `def_domain_type()` /
   `ops->default_domain` first; a non-zero answer (e.g. IDENTITY quirks) overrides `iommu_def_domain_type`. So a hot-plugged
   device, or a new SR-IOV VF (no CAP_SYS_RAWIO needed to create it), can get a type the
   command line did not set. It could also have no group at all. Untrusted (external) PCI devices are forced to DMA.
   Reword to: "a device that appears later gets the type the kernel and its IOMMU driver choose; the word does not cover it".

3. **Minor: a missing/unlistable directory reads as 0 / `none`, not `?`** (script's three glob loops). Missing
   /sys/bus/pci/devices gives `no_group=0`, which passes that field. `test_a_system_without_the_directories_gives_zero_and_none`
   codifies this, against the header's "`?` for what cannot be read". Theoretical on a real kernel (IOMMU fields then FAIL anyway).

4. **Note (compatibility):** a verifier without this change gets an E-377 initrd's sequence as K-11 FAIL ("an initrd without
   TGOS's module"), because words[1] is the posture word. Not counted in the verdict. Worth a line in the decision record.

5. **Trivial:** `["enter-initrd", posture, "leave-initrd", ...]` still fails K-11, but the reason says "an initrd without
   TGOS's module" (deployment.py, after stripping the word). 

## Test gaps
- No AMD-shaped sysfs (ungrouped 00:00.0/00:00.2): finding 1 is invisible to the tests; the fake devices are all grouped by default.
- No K-13 case for the K-6-fails or systemd-does-not-read-protected preconditions (shared helper, so covered indirectly by K-11's tests).

## Checked and sound
- Shell: quoting; `set +f`/`set -f` (the function runs in a `$(...)` subshell); `set -u` with the empty associative array;
  globs match the sysfs symlink entries; an empty or failed `type` read gives groups=`?`; worst-case word length is under 512
  and matches the verifier's regex.
- Formats: lockdown_read (bracketed label), lsm_read (comma list, no newline), the six strings of iommu_group_show_type.
- "Stays true": lockdown only rises (lock_kernel_down); LSM list fixed; sig_enforce one-way; kexec_load_disabled accepts only 1;
  the group type store needs CAP_SYS_ADMIN and CAP_SYS_RAWIO. (The latch stops loading, not executing an already loaded
  image; only the pinned initrd has run at that point.) module_sig_check falls back to lockdown as the code says. The lockdown
  file exists only when the lockdown LSM is enabled, so `lockdown=` on the command line with the LSM off reads `?`, not a false level.
- K-11 without a posture word: judge() is unchanged apart from the new fields; the word is accepted only at index 1.
  pcr11_reading() is the same precondition logic K-11 had.
- K-13 PASS/FAIL/UNKNOWN branches and AFTER_LOCK/LOCK_MISSING match the script's order. It is not in the verdict.
- The personal-data grep over the diff found nothing.
