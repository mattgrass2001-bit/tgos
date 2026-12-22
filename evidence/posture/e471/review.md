# Review of origin/dev...HEAD (1654eacd)

The two suites you named pass (419 tests). Probe: /tmp/review471/probe.py.

## Findings

1. **Medium-high. posture.py `_identity`, the `p.identity is None` branch: a passthrough PC turns from `fail` into `unknown`.**
With more than 2 identity devices the script writes `identity=?`. On kernel >= 7.4 (or without force_isolation), `_identity` then returns `n` and removes ALL identity groups from `loose`.
Reproduced: `groups=identity:30;kernel=7.4.0;mem_encrypt=0;identity=?` gives `bad=[]`, unread "more than the word names". The same word with 7.3.6 gives bad "30 identity". So passthrough in effect (Intel PCs too) is no longer reported as failing; version 1 failed it. IO-1 fails it.
Fix: only one APU GPU can be exempt, so return at most `MAX_IDENTITY` (or 1) as unread and leave `n - that` in `loose`. A group of 3+ devices that are all GPU-shaped does not occur on real hardware. Better still, have the script name the first 2 devices plus a "more" marker. Add a test with many identity groups; the current test uses 3 and expects `bad == []`.

2. **Medium. KI-210 says "Fixed", but whether the exemption ever takes effect at boot is unmeasured, and nothing orders the read after the GPU probe.**
`tgos-measure-deployment.service` is After= ostree-prepare-root, pcrphase, tpm2.target and rawio-lock only. No udev settle, nothing for DRM. amdgpu loads firmware for seconds; on a fast disk the word may well be read with `drm=0`, or with no driver at all. Then every APU PC on 7.4 gets `unknown` permanently, not `pass`. This is inference, not seen.
D-216 describes the `unknown` case but does not say it may be the normal one.
Fix: say so in KI-210 and D-216 (**[UNTESTED]**: whether the card is registered by then), or keep KI-210 open. A bounded wait only when an APU-shaped identity device has drm=0 would cost other PCs nothing, unlike the rejected alternative 2 as worded.

3. **Medium. The record is missing.** `evidence/posture/e471/README.md` does not exist. D-216 and status.md link to it, and `tools/linkcheck.py` reports 2 broken links, so I expect `tests/test_linkcheck.py` to fail (not run). DEVELOPMENT.md has no E-471 row. `planted-faults-run1.txt` shows 41/43 with no later run saved. I re-ran the two missed faults: both are caught now.

4. **Low. posture.py `_identity`, kernel-unread branch runs before the memory-encryption and driver tests.**
`kernel=?` with an APU-shaped group bound to `vfio-pci`, or with `mem_encrypt=1`, gives `unknown` (reproduced). Both fail whatever the kernel is, and IO-1 fails them.
Fix: apply the memory check and the driver filter first; report the unread kernel only for groups that could otherwise be exempt or pending.

5. **Low. Test gaps.**
- The IO-1 parity test covers one device in one group, and compares only `bool(exempt)`. No parity for mixed groups, several groups, or more than 2 devices (finding 1).
- No script-level case for a non-PCI device in an identity group (AMD IVRS ACPI-HID platform devices have no vendor/class). By reading, it gives `?.?...` and fails, which matches IO-1.
- The longest-word test builds the word by hand, not from the script. I computed 502 characters with a 96-character lsm, so the bound holds today.

6. **Nits.**
- posture.py `apu_gpu_shape`: `d.bridge == "root" or ...` is redundant; `d.bridge not in ("1002", "?")` is enough.
- checks.py exemption text says "Linux 7.4 and later whatever force_isolation" also when the exemption applied on 7.3 without force_isolation. IO-1 words the two cases separately.
- Script comment "The kernel clears the sme flag when SME is not active": as I recall `early_detect_mem_encrypt`, it clears it when the BIOS has not enabled memory encryption, not when the kernel left it inactive (e.g. mem_encrypt=off). Not checked against source. Behaviour matches IO-1 either way.
- D-180 (decisions.md ~5404) still says the word names no device, without pointing to D-216. KI-210's first column still says it in the present tense.

## Checked and found fine

- **Script on sysfs:** symlinked devices, parent-bridge detection (same rule as the collector, including 5-digit domains), iommu and driver links, the `removable` values and a missing file, the drm/ directory, and the first `flags` line with tabs (`vmx flags` ignored). Unreadable or odd values give `?`. I found no `set -u`/`set -f` fault, and nothing that writes an unparseable word within the limits.
- **K-13 vs IO-1:** for the same sysfs state I found no case where K-13 exempts what IO-1 refuses. Vendor, class, bridge, unit, removable, driver, the 7.4 rule, force_isolation and mem_encrypt agree. K-13 is stricter for drm=0 and unread CPU flags.
- **Parser:** the count checks hold for `?`, `none`, `identity:0` and mismatches. `fullmatch` rejects extra or missing fields. `loose["identity"] -= taken` cannot go negative or raise.
- **512 bound:** every variable field is capped (lsm, kernel, counts, classes, devices, driver); fixed enumerations otherwise.
- **Compatibility:** K-11 accepts any `tgos-posture:` word, as D-216 says; v1 words keep their reading.
- **Docs:** other statements match the code and mark version 2 as not measured by any start, apart from findings 2, 3 and 6.

I did not run the whole suite or check any kernel source.
