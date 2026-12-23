# E-215: one appraisal's output stays small however many events a log holds (KI-112)

In a cloud container on `dev` after PR 110 (`bd612c0`), 2026-12-15. UNIT.

## The fault

KI-112 (found by the independent review of E-155): MB-2 and K-1 named each PCR 4 firmware action and boot attempt after
the kernel one by one, and MB-2's evidence listed every boot application's logged path whole. Root on an attester can send
such a log to a verifier (evidence up to 32 MiB), which runs the same checks and signs the result. The independent review
of this change found the same growth in SB-2 and in the verifier's own `boot.authorities` (RB112-1). Measured on the code
before the change ([output-size.txt](output-size.txt), [output-size.py](output-size.py), the local path of `tgos status`):

| Log | Checks before | Checks after |
|---|---|---|
| the protected lab log, nothing appended (51 KB) | 10,964 B | 11,010 B |
| 20,000 "Returning from EFI Application" actions in PCR 4 (2.4 MB) | 19,329,729 B (MB-2 10.3 MB, K-1 9.0 MB) | 12,700 B |
| 99,885 PCR 4 applications with empty paths (7.2 MB) | 411,204 B | 11,782 B |
| one PCR 4 application with a 300,059-character path (0.65 MB) | 311,683 B | 11,934 B |
| 20,000 PCR 7 events that cannot be evaluated (1.6 MB) | 1,409,842 B | 13,190 B |
| 98,000 unparseable PCR 7 authorities with distinct names (11.5 MB) | 4,986,681 B (SB-2 5.0 MB) | 11,863 B |

The verdict is `not_met` in every row, before and after. The real Verifier's signed result for these logs is under 24 KB
after the change (`test_the_verifiers_signed_result_stays_small`); before it, the review measured 4,990,753 bytes for
the last row.

## The change

- `measured.named(items, what, limit)` shows a list of per-event texts: texts that differ only in their event numbers
  (`#123`) are one kind, named once by its first text with "(and N more like it)"; at most `LISTED_NAMED` (20) kinds, each
  cut to `ITEM_LIMIT` (1,024) characters; one more item counts the events of the other kinds. Display only.
- MB-2: its detail's anomaly and boot-path parts and its evidence `anomalies`, `boot_path.problems` and
  `pcr9_consistency` use it; `boot_apps` lists the first 20 paths, each cut to `TEXT_LIMIT` (256), and `boot_apps_total`
  counts them all.
- K-1: its detail's reasons, its evidence `boot_path.problems`, `pcr9_consistency` and `db_authorities`.
- SB-2: its detail's authority names and its evidence `unknown`, `option_rom` and `spdm_device_authorities`; new
  `authorities_total`.
- The verifier's result: `boot.authorities`.
- A logged device path is cut to `TEXT_LIMIT` in the three texts that name an application (before shim, the first-stage
  loader, the second stage).

Every decision still reads the whole lists: a check's status, the verdict and the remediation (chosen from the whole
queue of problems) do not change. A control test shows the same remediation for one appended action and for 20,000.

## Tests and proof

- `tests/test_output_bounds.py`, 30 tests: six floods, locally and remotely, keep the checks under 20 KB and every string
  under 6 KB with the verdict `not_met`; the real Verifier's signed result stays under 24 KB for each flood; counts are
  kept (`boot_apps_total`, `authorities_total`, "(and 19,999 more like it)"); a different problem after a flood is still
  named; a long path before or after shim is cut in every text; `named()` itself.
- [On the code before the change](tests-on-old-code.txt): 29 of the 30 fail; the one that passes is the control
  `test_control_the_remediation_does_not_change_with_the_size_of_a_flood`.
- [Planted faults](planted-faults.py) ([output](planted-faults.txt)): 19 faults, all caught; F16 to F19 came with the
  review's finding.
- Whole suite: 5137 passed, 64 skipped.

## Review

An independent reviewer who did not write the change ([report](review/REPORT.md), its probe scripts beside it):

- **RB112-1 (high), fixed:** SB-2 and `boot.authorities` still grew with every PCR 7 authority event (98,000 events: a
  4.0 MB SB-2 check and a 5.0 MB signed result). Both use `named()` now.
- **RB112-2 (medium), fixed:** the tests did not flood PCR 7 authorities or run the verifier. Two authority floods and a
  test of the real Verifier's signed result were added.
- **RB112-3 (low), fixed:** the bounds were loose (64 KiB, 4,096 characters). They are 20 KB, 24 KB and 6 KB now.
- **RB112-4 (low), fixed:** nothing showed that the decisions read the whole lists. The control test above does that for
  the remediation; the status and the verdict are asserted in every flood test.
- **RB112-5 and RB112-6 (informational):** `named()` counts correctly, and the grouping merges only texts that differ in
  their event numbers; the reviewer could not hide a problem behind junk kinds, because `measured.py` already folds many
  events into one problem.

About 60 other floods of the review (every other PCR, 1 MB texts, a huge kernel command line, 20,000 IMA entries of 500
characters) kept the checks under 16 KB on the first version of the change already.

## What it does not show

- Not measured: the EK chain in `platform.ek_chain` (bounded by the trust store), the attester-reported runtime fields
  (bounded by the evidence limits), and the time a 100,000-event log takes (about one second here).
- A hidden problem is possible in principle when more than 20 kinds of text come before it; the verdict and the
  remediation still read it, only its text is counted instead of named.
- Nothing ran on a PC or in the lab.
