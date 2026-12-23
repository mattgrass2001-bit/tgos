# E-214: the genuine boot vectors of 0.1.8's kernel 7.3.6 in the unit tests (KI-28)

In a cloud container on `dev` after PR 107 (`fadc7a5`), 2026-12-15. UNIT on VIRTUAL vectors. Nothing in `src/` changed.

## What was done

The release run of 0.1.8 captured two genuine boots of the release candidate's image in the lab VM `tgos-dev` (OVMF and a
software TPM, kernel 7.3.6-ogc4.1, once in Protected Gaming Mode and once in General mode;
[capture record](../../M5/0.1.8/handoff-8c/README.md#the-736-boot-vectors-virtual)). Until now no test read them, apart from
K-10's own test, which read the protected one from `evidence/`.

- The two folders are copied unchanged to `tests/vectors/tgos-0.1.8-protected` and `tests/vectors/tgos-0.1.8-general` (51 files
  each). The 0.1.1 vectors on kernel 7.3.5 (`tgos-dev-protected`, `tgos-dev-general`) stay, so that the older tests keep their
  numbers.
- Every test that walks `tests/vectors` now reads them too: the core tests (replay, quote, forged events and command lines,
  Secure Boot in PCR 7), the quote tests of `test_audit_verifier.py` and `test_protocol_hardening.py`, and the dbx tests.
- The end-to-end verdict tests name them: `test_protocol_hardening.py` (the enforcing verifier with the genuine quote),
  `test_policy_honesty.py`, `test_bootpath_anchor.py` (the boot path shim, GRUB 2.12-83, kernel), `test_verdict_r4.py` (the
  general boot) and `test_round4_protocol.py` (the evidence documents).
- `test_boot_files.py` (K-10) reads the protected one from `tests/vectors`.
- New `tests/test_vectors_0_1_8.py`: the copies equal the capture byte for byte; each vector is a 7.3.6 boot in its mode
  with a verified quote, whose measured line is its `/proc/cmdline`; the protected line adds only the base's `quiet rhgb`
  (KI-25) to 0.1.1's; and the parametrizations that filter by a list carry both names.
- New test in `test_bootentries.py`: the suite's model of what GRUB measures for the key entry (`grub_measures`) equals the
  four PCR 8 events that Fedora's GRUB 2.12-83 really measured in the 0.1.8 boot, byte for byte, between the last General
  entry and the default entry's own commands. The key entry's code is the same on `dev` as in 0.1.8.

## Results

- **The genuine 0.1.8 boots keep their verdicts through `dev`'s code:** protected `met_on_virtual_tpm` (TPM-1 and VIRT-1
  warn, MB-3 unknown, PM-2 n/a, K-10 pass against 0.1.8's list), general `not_met` (K-2, K-3, K-4 and IO-1 fail), the same
  as the 0.1.1 vectors check by check (review, `review/dump_checks.py`).
- Whole suite: 5036 passed, 64 skipped before the review's fixes; the touched files pass after them.
- [Planted faults](planted-faults.py) ([output](planted-faults.txt)): five faults, each caught by the 0.1.8 cases. K-6
  counting the base's `rhgb` or `quiet`, and a PCR 8 check that finds `chainloader` inside a menuentry's body, fail the
  genuine 0.1.8 protected boot. The key entry's text or fallback id drifting from what 0.1.8's GRUB measured fails the new
  PCR 8 test. Each of the five is also caught by an older test with written data (for example
  `test_honest_protected_lines_keep_k6_and_the_verdict[rhgb]`), so what the change adds is the genuine boot of the released
  kernel, not a new kind of fault. The control run fails one test in both runs, `test_the_verifier_reads_its_own_list`,
  which asserts the list's path inside the repository; the script runs a copy of `src/`.

## What it does not show

- Everything is VIRTUAL: a lab VM with a software TPM. No physical boot of 0.1.8 is in the tests.
- The capture has no report of the agent and no IOMMU facts: PM-2 is n/a, and the protected verdict rests on what the log
  and the quote prove.
- The end-to-end verdict tests re-sign the vector's PCRs with the test's software TPM; the genuine quote's signature is
  checked by the tests that walk `tests/vectors` and by `test_protocol_hardening.py`.
- Older tests that change one event of a genuine log (`test_bootpath_r4.py`, `test_audit_policy.py`, `test_round4c.py`,
  `test_verdict_r4b.py`, `test_image_runtime.py`) started from the 0.1.1 vector only. Since the review (RV18-5),
  `test_mok_owner_guid.py` runs every test on both protected boots, and the remote tests of `test_dbx_verdict.py` run on
  both, with 0.1.8's kernel event (97). Since E-248 the five files run their protected cases on both boots too
  ([record](../rv18-5/README.md)).
- The PCR 8 test shows the branch where `mmx64.efi` and the key file are present. It does not show that GRUB honours
  `set fallback=` (KI-46).

## Review

An independent reviewer who did not write the change ([report](review/REPORT.md)): it could not break the claim, found no high
or medium problem, and five lows. RV18-1 (the docstrings did not say that PM-2 is n/a), RV18-2 (a stale docstring), RV18-3
(a list filter could drop a vector quietly: a test now asserts both names) and RV18-4 (the mode check read `/proc/cmdline`:
it now reads the measured line) are fixed. RV18-5 (older tests still read only 0.1.1) is recorded above; the two one-word cases it named were extended afterwards, and the other five files in E-248. Privacy: the
reviewer found nothing personal in the copied vectors; the only e-mail addresses are vendor contacts inside the public Red
Hat and Universal Blue certificates, and the EK certificate is the lab's software TPM CA's.
