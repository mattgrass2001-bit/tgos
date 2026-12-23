# E-471: version 2 of the posture word names the devices of identity groups (D-216, KI-210)

Made in a cloud container on `dev` after E-470 (3e9b25e), 2026-12-22. Everything here is **UNIT**. No PC and no lab VM
has started with an initrd that measures version 2. The script ran in a sandbox, with a `/sys` and a `/proc` that the
tests write as Linux lays them out.

## Why

From Linux 7.4 (commit `bf5bdfd1f8d4`) the AMD IOMMU driver puts the GPU of an AMD APU into an `identity` domain,
whatever `amd_iommu=force_isolation` says. IO-1 exempts that group from the agent's report. Version 1 of the posture word
(E-377) counted the groups by type and named no device, so K-13 would have failed every APU PC on 7.4. A test kept every
released kernel before 7.4 ([KI-210](../../../docs/known-issues.md)). Linux 7.4 was at rc7 on 2026-12-22.

## What was built

- `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-measure-deployment.sh` measures `tgos-posture:v2`. After version
  1's fields it adds `kernel=`, `mem_encrypt=` and `identity=`. For an APU's GPU on Linux 7.4 the word ends:

  `...;no_group=none;kernel=7.4.0-ogc5.1.fc45.x86_64;mem_encrypt=0;identity=1002.0300.1022.ivhd.f.amdgpu.1`

  Each device is `vendor.class.bridge.iommu.removable.driver.drm`. The fields are read the way the agent reads them
  (`status/collectors.py` `iommu_group_identity`). Groups are separated by `,`, and a group's devices by `+`.
- The script writes `?` when a field is too long or too many: more than two identity devices, a count over 9999, a list
  of security modules over 96 characters, a kernel release over 48 characters. The word therefore stays at 512
  characters or fewer (502 at most).
- Where an AMD display device in an identity group has no card yet, the script waits for the card before it reads the
  state. The wait lasts at most five seconds (`GPU_WAIT=50`, review RV471-2). Every other PC reads at once.
  A device with no driver at all counts as waiting. So on Linux 7.4 and later an APU's PC that starts with `nomodeset`,
  or whose `amdgpu` refuses the GPU or is missing, waits the full five seconds at every protected start, and K-13 says
  `unknown` (the release thread's review of PR 248). Linux 7.3 translates the APU's GPU under `amd_iommu=force_isolation`
  (KI-210), so nothing waits there.
- `src/tgos/policy/posture.py` reads versions 1 and 2. It rejects a version 2 word whose devices do not fit its count of
  identity groups. `judge()` exempts a group as IO-1 does, with one more rule: the GPU's driver must have registered a
  card (`drm` 1).
- `src/tgos/policy/checks.py`: K-13 takes `amd_iommu=force_isolation` and `mem_encrypt=` from the measured command line,
  and shows the devices and the exemption. K-13 is still shown and not counted.
- The rules are in [D-216](../../../docs/decisions.md#d-216).

## Results

- `tests/test_posture.py` has 322 tests: 117 from before, adjusted to version 2, and 205 new ones. Together with
  `tests/test_pin_initrd_scripts.py`, 438 tests pass.
- `test_k13s_exemption_is_io1s_on_the_same_sys` and `test_k13s_exemption_is_io1s_with_several_groups` write one `/sys`.
  The real script reads it and K-13 judges the word. The agent's collector reads the same `/sys` and IO-1 judges its
  report. The comparison covers 16 device variants, 5 kernel and CPU-flag cases, and 5 layouts with several groups. K-13
  never exempts a group that IO-1 does not.
- [old-code-new-tests.txt](old-code-new-tests.txt): on the old code (3e9b25e), 260 of the 438 tests fail. Every
  version 2 test fails there except three kinds:
  - the tests that a word must not be read (`test_v2_a_word_whose_identity_devices_do_not_fit_is_not_read`), because the
    old verifier reads no version 2 word at all;
  - `test_v2_a_long_but_healthy_word_from_the_script_is_read`, because the old script's version 1 word passes it too;
  - the KI-210 guard, because no released kernel is 7.4 or later.
- [planted-faults-run1.txt](planted-faults-run1.txt): the first run caught 41 of 43 planted faults. Two tests were added
  for the two it missed (a group of the GPU and an unbound function; a version 1 word without `force_isolation`).
  [planted-faults.txt](planted-faults.txt) is the full run after the review: see its last line
  ([tools/planted_faults.py](tools/planted_faults.py)).
- [review.md](review.md): an independent review (Sonnet) of the change before the review's fixes. Its probe is
  [review-probe.py](review-probe.py). All six points were taken:
  - **RV471-1:** with more identity devices than the word names, every group became `unknown`, so a PC with passthrough
    in effect no longer failed. Now one group is `unknown` and the others fail. Test:
    `test_v2_too_many_identity_devices_to_name_leave_one_group_unread_and_the_others_fail`.
  - **RV471-2:** nothing orders the reading after the GPU driver's probe, so most APU PCs might be `unknown`. Now the
    script waits up to five seconds where an AMD display device in an identity group has no card yet. D-216 and KI-210
    say that this is untested. Tests: `test_v2_the_script_waits_a_bounded_time_for_an_apus_gpu_card`,
    `test_v2_a_card_that_comes_during_the_wait_is_read`, `test_v2_every_other_pc_reads_at_once`.
  - **RV471-3:** this record and the E-471 row were missing at the time of the review.
  - **RV471-4:** an unread kernel release was decided before memory encryption and another driver. Now those rule the
    exemption out first. Test: `test_v2_what_rules_the_exemption_out_is_decided_before_an_unread_kernel`.
  - **RV471-5:** the comparison with IO-1 covered only one group. The test with several groups was added.
  - **RV471-6:** nits. The bridge test was simplified. K-13 now names the case of an exemption without `force_isolation`
    on its own terms. The script no longer claims when the kernel clears the `sme` flag. D-180 and KI-210 now point to
    version 2.

## Not shown

- No PC has measured version 2. A lab VM did later the same day (VIRTUAL, [E-475](../e475/README.md)), without an `identity` group. E-377's lab VM measured version 1 (VIRTUAL,
  [../e377/vm/README.md](../e377/vm/README.md)). Its two words are still read (`test_v1_the_words_a_lab_vm_measured_are_still_read`).
- No real AMD APU on Linux 7.4 has been judged. Whether amdgpu has registered the card when the initrd reads the state,
  or within the five seconds, is not known **[UNTESTED]**.
- Whether the initramfs's `amdgpu` loads before `tgos-measure-deployment` runs is not known. Where the initramfs has no
  GPU driver, an APU PC on 7.4 loses five seconds at every protected start.
- The Linux 7.4 rule itself was read in source by review DV-R08 (round 4b, `evidence/fixes/round4b/review-summary.md`).
  It was not read again here: git.kernel.org refused this container (403).
- The release thread reviews the `image/` part.
