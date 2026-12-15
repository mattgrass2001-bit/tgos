# Independent review of the genuine 0.1.8 vectors change (KI-28, last part)

Reviewer run on the uncommitted working tree. Nothing in the repository was edited except this folder.
All results are VIRTUAL (lab VM, OVMF + swtpm). I ran the nine touched test files once:
`677 passed, 3 skipped` (the 3 skips are older, unrelated tests: lab-only grub packages, `grub2-script-check`).
I did not run the author's planted-fault script. Helper: `dump_checks.py` in this folder prints every non-PASS check
of the four vectors (from the repository's `tests/` folder: `PYTHONPATH=../src python3 ../evidence/fixes/vectors-0.1.8/review/dump_checks.py`).

Short answer: I could not break the claim. I found no high or medium problem. Five low findings follow.

## What I checked and confirmed

* The new names are really collected. `--collect-only` over the eight walking files shows 39 test ids with `0.1.8`.
  The `GENUINE` list in `test_protocol_hardening.py:50` is built from directories, so the new vectors enter it by themselves.
* Copies are exact: `diff -r tests/vectors/tgos-0.1.8-general evidence/M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-general` prints nothing, and the provenance test compares bytes of all 51 files per mode.
* Verdicts are right and for the right reasons (output of `dump_checks.py`):
  * 0.1.8 protected: `met_on_virtual_tpm`. Only TPM-1 warn, VIRT-1 warn, MB-3 unknown and PM-2 n/a are not PASS. K-10 (the published kernel and initrd digests of 0.1.8) is PASS and counted, so the 0.1.8 protected case does depend on the 0.1.8 reference list. The result is the same as for the 0.1.1 vector, check by check.
  * 0.1.8 general: `not_met`, failing K-2, K-3, K-4, IO-1 (no `lockdown=`, no `kexec_load_disabled`, no `intel_iommu=on` on the measured line), K-5 unknown. Same as the 0.1.1 general vector. PM-1 warn, K-10 n/a, PM-2 n/a.
  * `test_policy_honesty.py` runs each case twice, once with `virtualization="none"`, so the virtual-TPM state comes from the EK certificate chain and not from the attester's word. Good.
* Privacy: no personal data found.
  * Text scan (`/home/`, `/var/home`, e-mail, MAC, `ata-`, `wwn-`, `BEGIN CERTIFICATE`) over both directories: the only e-mail hits are the security contact addresses of Red Hat and Universal Blue (shortened by the author so that the repository's privacy scan stays clean), vendor contacts inside the public Red Hat PK/KEK and Universal Blue MOK certificates.
  * `strings` over `eventlog.bin` and `ima.bin` found no user, home or serial strings. The EFI boot entries (`mok/Boot000*`) hold only "Fedora", "UEFI Misc Device", "BootManagerMenuApp", "EFI Firmware Setup" and `\EFI\fedora\shimx64.efi`.
  * The EK certificate `ek-rsa-cert.der`: issuer `CN = swtpm-localca`, subject `CN = unknown`, a 9-byte serial (written out in the reviewer's draft, left out here for the privacy scan). It is a software-TPM certificate from the lab CA, not a real PC's EK. `ak.priv` (224 bytes) is the lab VM's swtpm AK blob, same kind as the 0.1.1 vector's.
  * `runtime.txt` holds the VM's filesystem and boot UUIDs and the ostree deployment hash. These belong to the lab VM, and the 0.1.1 vectors already carry the same kind of value. Not personal.
* The bootentries test compares real bytes: 4 consecutive events (`[ y = y -a -f ...mmx64.efi ... ]`, the whole `menuentry TGOS does not start` text including its body, `[ -z  ]`, `set fallback=tgos-enroll-key`) equal what `grub_measures(key_part(system))` generates from the current code. The event before is the `(ostree:1)` General entry (index 39 in the log), the event after is `load_video` (index 44). Because the whole entry body is compared, any edit to the generated key entry makes it fail.

## Findings

### RV18-1 (low) The 0.1.8 protected verdict is passed without PM-2 and IO facts, and the docstrings do not say so everywhere
The 0.1.8 protected boot is `met_on_virtual_tpm` while PM-2 is `n/a` ("not reported; cannot be proven remotely", `dump_checks.py` output) and no IOMMU group facts exist. `test_policy_honesty.py` (docstring of `test_e2e_genuine_tgos_image_vectors_keep_their_verdicts`) names the IO-1 gap but not PM-2. `tests/test_vectors_0_1_8.py` says only "Everything here is VIRTUAL". Nothing is wrong in the code, and the 0.1.1 case behaves the same, but the sentence "the genuine 0.1.8 protected boot is met" could be read as covering the runtime enforcement. It does not.
Fix: add one sentence to the module docstring of `tests/test_vectors_0_1_8.py`: "The capture has no agent runtime report, so PM-2 is n/a, IO-1 says IOMMU groups were not reported and MB-3 is unknown; the protected verdict is met_on_virtual_tpm on the measured boot only."

### RV18-2 (low) Stale docstring in test_policy_honesty.py
`tests/test_policy_honesty.py` (docstring of the parametrized test, line about "kernel 7.3.5-ogc3.1.fc45") still describes only the 0.1.1 image, although the parametrization now covers 7.3.6-ogc4.1 as well. Same pattern in `tests/test_bootpath_anchor.py`'s docstring of `test_genuine_tgos_vectors_are_on_the_accepted_path` if it still names only 7.3.5 (the assertion itself was fixed to read the kernel from `runtime.txt`).
Fix: write "kernel 7.3.5-ogc3.1 (0.1.1) and 7.3.6-ogc4.1 (0.1.8)".

### RV18-3 (low) Silent filtering in test_protocol_hardening.py can drop a vector without a failure
`@pytest.mark.parametrize("vm", [v for v in GENUINE if v in EXPECTED_VERDICT and (VEC / v / "runtime.txt").exists()])` (line 188) drops a name quietly if the directory or its `runtime.txt` goes missing. Likewise `test_policy_honesty.py` has `if not (...eventlog.bin).exists(): pytest.skip(...)`. Today the new provenance test `test_the_copies_are_the_release_runs_capture` fails when a copy is missing, so the loss would still be seen, but only there. It is a guard, not a vacuous test, yet it hides the very thing KI-28 wants to keep.
Fix: add a one-line test next to `EXPECTED_VERDICT`: `assert {"tgos-0.1.8-protected", "tgos-0.1.8-general"} <= set(GENUINE)`, and drop the `pytest.skip` for the 0.1.8 names (or use a plain assert for them).

### RV18-4 (low) The mode check in test_vectors_0_1_8.py reads the unmeasured /proc/cmdline
`test_the_vectors_are_a_7_3_6_boot_in_their_mode_with_a_verified_quote` asserts `tgos.mode={mode}` against the line of `runtime.txt` (attester-reported), not against the measured `kernel_cmdline` event it has just parsed (`measured[0]`). The verdict tests would catch a mismatch (the mode marker is read from the measured line: PM-1 "Measured boot entry marker tgos.mode=general"), so nothing is unprotected, but the provenance test does not show that the measured line and the runtime line agree. Also it does not check that `quiet rhgb` are on the measured line, only on `/proc/cmdline`.
Fix: assert `f"tgos.mode={mode}".encode() in measured[0]` and `b" quiet rhgb" in measured[0]`.

### RV18-5 (low) Coverage gap: the older genuine-vector tests were not extended
These files still read only `tgos-dev-protected` / `tgos-dev-general`: `test_bootpath_r4.py`, `test_dbx_verdict.py`, `test_image_runtime.py`, `test_mok_owner_guid.py`, `test_round4c.py`, `test_verdict_r4b.py`, `test_audit_policy.py`, `pm2_support.py` (grep of `tgos-dev-protected\|tgos-dev-general`). In `test_verdict_r4.py` only the general 0.1.8 vector was added; the protected one is not in the PM-2 tests (this is fair, the 0.1.8 capture has no runtime report). The claim "the genuine 0.1.8 boots are read by the unit tests" is true for the verdict path, the quote path (`test_protocol_hardening.py`, `test_vectors_core.py`, `test_audit_verifier.py` walk the directory), K-10, dbx and PCR 8. It is not true for these eight files. The author's docs should say "the end-to-end verdict tests listed", not "all tests".
Fix: either state the list in the records, or add the 0.1.8 names where the test would be a one-word change (`test_dbx_verdict.py`, `test_mok_owner_guid.py`).

## Points that are not findings but should be stated honestly

* The end-to-end tests in `test_policy_honesty.py`, `test_bootpath_anchor.py`, `test_verdict_r4.py` use `test_ima_seal.harness`, a `SimTPM` that signs the vector's PCRs with its own AK and EK chain. They judge the genuine event log, IMA list, MOK variables and quoted PCR values, not the genuine quote signature. The genuine quote is exercised only in `test_protocol_hardening.py` (`QNTPM`, qualified signer enforced) and in the walking quote tests. The docstrings should not say "the genuine quote was verified end to end" for the former. I found no such sentence.
* The new PCR 8 test shows that GRUB 2.12-83 measured those four lines in the VM, on a boot where GRUB's `lockdown` was `y` and `fw_path` was `(hd0,gpt2)/EFI/fedora` (the `GRUB_ENV` constants match the capture, since the first condition line `[ y = y -a -f (hd0,gpt2)/EFI/fedora/mmx64.efi ... ]` is equal). It does not show that GRUB honours `set fallback=` (KI-46: the entry is measured, but nobody has seen the fallback taken), nor what happens on a PC where `mmx64.efi` is absent (the line would then differ and the entry would not be added; the test covers only the "present" branch). The docstring already names KI-46; the second limit is not named.
* The test depends on `evidence/M5/0.1.8/handoff-8c/vectors-7.3.6` staying in the tree (only the provenance test reads it). That is intended.

## Verdict

The claim holds. The 0.1.8 vectors are genuine copies, contain no personal data (the only identity-like strings are vendor addresses in public certificates, the lab software TPM's certificate and the lab VM's UUIDs), are really collected by every parametrization the author lists, and give the expected verdicts for the right reasons: protected is `met_on_virtual_tpm` on measured parameters, with TPM-1 and VIRT-1 warning, K-10 passing against the 0.1.8 list, and PM-2 n/a and MB-3 unknown because there is no agent runtime report; general is `not_met` on K-2, K-3, K-4 and IO-1 only. The new PCR 8 test is a strong, byte-exact comparison. The remaining items are low: three wording or guard improvements (RV18-1, -2, -3), one provenance check that reads the wrong line (RV18-4), and a list of older test files that still use only the 0.1.1 vectors (RV18-5), which the records should state instead of implying full coverage.
