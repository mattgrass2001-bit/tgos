# RV18-5 independent review (E-248, tests only)

Reviewed worktree /tmp/wt-rv185 (HEAD 3fbabbc; origin/dev 33f947a). Scratch copies under /tmp/rv185-review/ (repo, base, v1, v2, mf, pf). Nothing in /tmp/wt-rv185 was changed.
All results are UNIT on VIRTUAL vectors.

## Verdict
The claim holds. I found no weakened assertion, no 0.1.1 input changed, no import-time binding that leaves a 0.1.8 case on 0.1.1 data, no remaining fixed event number in a case that now runs on 0.1.8, and no privacy hit. The counts match. I found only low-severity record problems (a placeholder, two statements without saved evidence, one wording overreach) and one observation about what the planted faults prove.

## Checks

1. Weakening: none.
   - `git diff origin/dev -- tests/` is 1002 lines. I normalised PROT, vector and R.VM to one token and compared every removed line with the added lines. The unmatched removed lines are only: def/decorator signatures (a `vector` parameter added), defaults `= GENUINE*` changed to `= None` and resolved at call time, `PROTECTED_LINE` replaced by `PROTECTED_LINES`/`fake["line"]`, `_preshim`/`_spdm_boot` gained `vm=PROT`, and one pair of index literals: `events[37 - 1]` and `replace={37: ...}` became `gi = interp(raw).boot_apps[1].index` (GRUB is #37 in both vectors; checked: PCR 4 events end [31, 37, 89] in 0.1.1 and [31, 37, 97] in 0.1.8).
   - No `assert` was removed or loosened. No assertion was made conditional. The only removed `assert` lines are the two `local_checks(PROT, ...)` lines, replaced by the same assertion with `vector`.
   - Test ids: I collected both trees (467 base, 607 new). Mapping `[0.1.1]`/`[0.1.1-x]`/`[x-0.1.1]` back to the old ids gives exactly the base set (no missing, no extra). The 0.1.1 cases are the same cases under new ids.
   - Counts, my own runs: base (origin/dev archive) 464 passed, 3 skipped; new 604 passed, 3 skipped. Per file base to new: 48 to 82, 87 to 152, 95 to 98 (2 skipped), 221 to 252, 13 to 20 (1 skipped). The total is +140. The README's table matches. The "12 / 38 / 3 / 11 test functions" counts match my AST count of tests that take the `vector` fixture or parameter.
   - Of the 141 ids containing "0.1.8", one is the older `test_cover_every_userspace_key_has_a_decision[userspace-keys-tgos-0.1.8.tsv]`; the README says this ("141 selected: 140 new and one older").

2. Vacuity: the 0.1.8 cases read 0.1.8 data.
   - v1: one byte flipped in tests/vectors/tgos-0.1.8-protected/eventlog.bin. Result: 63 failed, 541 passed; all 63 failures have id 0.1.8, none 0.1.1.
   - v2: line 2 of 0.1.8 runtime.txt replaced. Result: 4 failed (test_image_runtime sysctl cases), all 0.1.8, none 0.1.1.
   - Import-time bindings: `test_audit_policy.py` defaults are now None (resolved at call); `GENUINE`, `VECTOR`, `PROT`, `GENUINE_MOKLIST` are monkeypatched by the `vector` fixture; `vfy` depends on `vector`. The helpers imported from other modules take the log or vm as an argument: `G.kernel_authority(raw)`, `G.esl`, `G.crafted`, `G.variable`, `S.rewrite`, `S.tcg_event` carry no vector name. `G.boot_with`/`G.local` (which read G's own VECTOR) are not called from test_audit_policy. `test_verdict_r4`'s `VM`/`VEC` are read at call time inside `remeasure`, `runtime_txt`, `appraise_vector`, and the fixtures patch them. `_long_text_boots()` is called at collection only for its keys.
   - An AST scan for tests that use `raw_log(`, `R.VM`, `PROT`, `appraise_vector`, `appraise_line`, `runtime_txt`, `remeasure`, `GENUINE`, `local_checks`, `honest(`, `_preshim`, `_spdm_boot`, `vfy` or `ostree` but do not take `vector`/`fake` lists only: the three `ostree` tests in test_verdict_r4b (argv only, they use `cs.appraise`); the `fc45-mokmanager`/`fc45-uki`/`fc45-generic` tests; `test_d4bp1_control_sha_check_on_is_honest` (argv only). All are correctly left out.

3. Coverage: no unexplained omission. Remaining 0.1.1-only uses of PROT/`tgos-dev-protected`: the default `vm=PROT` and `PROTECTED` constants, and docstrings.

4. Fixed event indices: none left in a case that runs on 0.1.8. The remaining literals (37, 38, 104, 31) are in the `fc45-mokmanager` cases, or in `test_boot_problem_remediation_covers_every_problem_kind` (strings only, no vector).

5. Planted faults.
   - Rerun of `planted_faults.py`: output matches planted-faults.txt line for line except the timings (control 141 passed; F1 2 failed, F2 1, F3 2, F4 3, F5 11, F6 42, F7 1; the same test ids).
   - My own faults, run on all five files in full (`/tmp/rv185-review/myfaults.py`):
     - G1 `measured.py`: a PCR 4 marker after the kernel is not treated as post-boot (`if False and bp.kernel ...`). Caught: 2 failed, 1 id 0.1.1 and 1 id 0.1.8 (`test_ff3_6_guards`).
     - G2 `measured.py`: `if shim_pos:` changed to `if False:` (applications before shim ignored). Caught: 10 failed, 5 on 0.1.1 and 5 on 0.1.8, same test functions.
     - G3 `cmdline.py`: `iommu_weakening` returns []. Caught only by 12 unparametrised round4c tests (`test_d4bp7_*`, argv only), by neither vector. Expected: this rule is not vector-dependent. Not a finding.
     - G4 `measured.py`: `mb.kernel_loads != 1` dropped from the GRUB-path guard. Caught by nothing on either vector (604 passed). This is a pre-existing gap and not caused by this change; it is a candidate for a separate test.
   - No fault was caught by 0.1.1 only and missed by 0.1.8.

6. Records: accurate, with the points in RR-1 to RR-4 below. The counts (464 to 604, 3 skipped, 140) are confirmed. `33f947a` is origin/dev. "Kernel at PCR 4 #97, 8 more PCR 8 lines" is confirmed (PCR 8: 43 events in 0.1.1, 51 in 0.1.8; post-kernel PCR 7 #90/#98; last PCR 8 #91,#92/#99,#100).

7. Privacy: the grep over `git diff origin/dev`, `git diff` (tracked records) and `evidence/fixes/rv18-5/` (read directly) gives no match.

## Findings

RR-1 (low, record). The E-248 row in DEVELOPMENT.md contains the literal placeholder `Whole suite WHOLE_SUITE.` (`grep -rn WHOLE_SUITE` finds it at line 249). The README's "Whole suite: see the E-248 row" points to it. Fix: fill in the whole-suite count before the commit (it must be a number the author has run; I ran only the five files, 604 passed, 3 skipped).

RR-2 (low, record). The README says "Eight cases were also run once with the attack's change left out, and each failed", and "before the import-time defaults ... were fixed, its 0.1.8 cases failed on 0.1.1's event number (#90 instead of #98)". Neither has a saved output under evidence/fixes/rv18-5/. Fix: save the output, or drop or mark these as unrecorded. The vacuity result in item 2 above could replace them (a scripted corruption of the 0.1.8 eventlog: 63 of 140 fail, none of 0.1.1).

RR-3 (low, wording). "Seven of seven are caught ... each caught by the 0.1.8 cases alone" and E-248 "No rule that catches an attack on 0.1.1 lets it through on 0.1.8" read stronger than the evidence. F2 and F7 are vector-independent K-6 word faults, and they are caught by exactly one 0.1.8 case each (the through-the-verifier test); they show that the 0.1.8 case runs the K-6 path, not that a vector-specific rule is guarded. Also, about 77 of the 140 new cases still pass when the 0.1.8 eventlog is corrupted, because their expected result is already FAIL or not_met; they guard against a rule passing an attack on 0.1.8, which is the claim, but a corrupted log also makes them pass. Fix: say "for the cases that were tested" and add that F2 and F7 are not vector-specific; optionally add a planted fault that depends on the 0.1.8 shape (for example a rule keyed on the kernel event position).

RR-4 (low, record). The README says the 0.1.8 cases "needed no expected value of their own" and also that GRUB is found by content: true, but `test_ff3_6_guards` now has a hand-built `parametrize` with `v.values[0]` and an extra `None` vector for the UKI case; correct but harder to read. Optional: split the UKI case into its own test.

RR-5 (info, pre-existing). G4 above (a dropped `kernel_loads != 1` condition is caught by no test on either vector). Outside this change.

No high or medium findings.
