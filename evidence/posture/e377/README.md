# E-377: the start's security state, measured by TGOS's initrd into PCR 11 (D-180, TGOS-MB-4)

Made in a cloud container on `dev` after E-376 (66e74c9), 2026-12-22. Everything here is **UNIT**: no PC and no lab VM
had started with this initrd then. *Later:* a lab VM did (VIRTUAL, [vm/README.md](vm/README.md); see "Not shown"). The script ran in a sandbox with a `/sys` and a `/proc` that the tests write as Linux
v7.3 writes them.

## What was built

- `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-measure-deployment.sh` measures one more word into PCR 11. It
  does so after D-129's check found no process with `CAP_SYS_RAWIO`, and before the deployment word:

  `tgos-posture:v1;lockdown=integrity;lsm=lockdown,capability,...,bpf,...;sig_enforce=N;kexec_load_disabled=1;iommus=2;groups=DMA:3,blocked:1;no_group=none`

  The fields come from `/sys/kernel/security/lockdown` and `lsm`, `/sys/module/module/parameters/sig_enforce`,
  `/proc/sys/kernel/kexec_load_disabled`, `/sys/class/iommu`, the `type` of each `/sys/kernel/iommu_groups/*`, and the
  `class` of each PCI device without `iommu_group`. A field the script cannot read is `?`, and so is a field whose
  directory is missing. A word the script could not make at all is measured as `tgos-posture:unreadable`.
- `src/tgos/policy/posture.py` reads and judges the word. `src/tgos/policy/deployment.py` (K-11) accepts the word right
  after `enter-initrd` and nowhere else.
- `src/tgos/policy/checks.py` adds K-13. It is shown and not counted, and it uses K-11's preconditions through
  `pcr11_reading()`. The dashboard shows K-13 in its "System hardening" group.
- The rules are in [D-180](../../../docs/decisions.md#d-180).

## Results

- `tests/test_posture.py` has 117 tests. Together with `tests/test_pin_initrd_scripts.py` and
  `tests/test_deployment_pin.py`, 358 tests pass.
- [old-code.txt](old-code.txt): on the old code (66e74c9) the new tests cannot be collected, because `posture.py` does
  not exist. With only `posture.py` copied in, 89 of the 116 fail. The 27 that pass test `posture.py`'s own reading. The
  117th test came later: it reads `data/reference/boot-files.json` and fails when a released kernel is Linux 7.4 or later
  (KI-210), so it passes on any code.
- [planted-faults.txt](planted-faults.txt): 38 of 38 planted faults are caught
  ([tools/planted_faults.py](tools/planted_faults.py)). They cover the script, K-11's reading, `posture.py` and K-13.
- [sources.txt](sources.txt): the Linux v7.3 lines behind each claim that a state holds for the rest of the start:
  - `lock_kernel_down`;
  - `lsm_read`;
  - `module_sig_check` and the lockdown reasons;
  - `kexec_load_disabled`;
  - `iommu_group_store_type`;
  - `iommu_get_default_domain_type`.
- The whole suite: [suite.txt](suite.txt).

## Independent review

[review/REPORT.md](review/REPORT.md) is an independent reviewer's report, and
[review/test_amd_no_group.py](review/test_amd_no_group.py) is the reviewer's demonstration. The demonstration shows the
old behaviour, so it fails on the fixed code by design. All five points were taken:

- **RP77-1 (significant).** On AMD PCs the IOMMU's own PCI function and often the host bridge have no IOMMU group, so
  K-13 would have failed on healthy PCs. Devices without a group are now counted by the class they report. Class `0806`
  (the IOMMU) and class `0600` (a host bridge) are accepted. Test:
  `::test_review_rp77_1_an_amd_pcs_iommu_and_host_bridge_without_a_group_are_named_and_accepted`. Nobody has checked
  this on an AMD PC; the review read it in a kernel patch and in a user's listing.
- **RP77-2.** A device that appears later can get a type that its IOMMU driver chooses, not only the command line's
  default. K-13's text and D-180 now say that the word does not cover such a device.
- **RP77-3.** A missing directory read as 0 or `none`; it now reads as `?`. Test:
  `::test_review_rp77_3_a_missing_directory_is_unread_not_empty`.
- **RP77-4.** A verifier from before E-377 reads an E-377 initrd's PCR 11 as K-11 `fail`. This is written down in
  D-180's consequences.
- **RP77-5.** A posture word with no deployment word after it now says so. Test:
  `::test_review_rp77_5_a_posture_word_without_a_deployment_word_says_so`.
- **Test gaps.** The reviewer found that K-13 had no direct test for its K-6 and protected-word preconditions. Tests
  added: `::test_k13_needs_k6`, `::test_k13_needs_systemds_own_protected_word`.

## The release thread's review of the image part

The release thread gave its OK for `image/` and ran the function on its own fake `/sys` trees. It made three notes, all
taken:

1. An empty word, from a function that stopped early, would have made every protected start restart. Such a word is now
   measured as `tgos-posture:unreadable`. Test: `::test_a_posture_function_that_stops_early_is_measured_as_unreadable_and_the_start_goes_on`.
2. The protected entry sets `iommu.strict=1`, so a `DMA-FQ` group shows that strict flushing was not in effect. K-13 now
   counts it as falling short.
3. The word is one reading. Thunderbolt or USB4 tunnels, VMD children and SR-IOV functions that appear later are not in
   it, and nor is a later bind to VFIO. D-180's consequences say so.

## Not shown

- A PC has not measured the word. A lab VM has, on `c49ddf4` (VIRTUAL, [vm/README.md](vm/README.md)): steps 1 and 2
  below are done there, with `iommus=1;groups=DMA:6` and with `iommus=0`. Step 3 is not: `tgos status` gave K-13
  "unknown" in both starts, because the published initrd that K-10 matched has no `pins_deployment: true`. So K-13's own
  verdict, the expected fail at `iommus=0` included, is not shown. K-13's reading of the two words, run outside the VM,
  finds nothing short and "no IOMMU was running". The steps as written before that run:
  1. Read the word in `journalctl -b -u tgos-measure-deployment`.
  2. Read the word in `/run/log/systemd/tpm2-measure.log`, between `enter-initrd` and `leave-initrd`.
  3. Run `tgos status` and look at K-13.
- On an AMD PC: which classes have no group.
- The case of a start with an IOMMU switched off in the firmware, which should give `iommus=0`.
- Devices that appear after the reading (Thunderbolt or USB4 tunnels, VMD children, SR-IOV functions) and later binds to
  VFIO: the word does not cover them.
- A PC with an AMD APU on Linux 7.4 or later: its GPU's `identity` group, which IO-1 exempts, would fail K-13
  ([KI-210](../../../docs/known-issues.md)). TGOS boots 7.3.6, and a test stops a release on a newer kernel until the word
  names the devices of such groups.
