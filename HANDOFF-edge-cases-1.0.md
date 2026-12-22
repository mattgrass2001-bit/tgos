# Hand-off: edge cases for 1.0 (paused by the owner, 2026-12-22 03:59 UTC)

Branch `claude/project-thread-lhfsxk`, not merged, no pull request yet. Rows E-350 to E-354, D-175, D-176, KI-200 to KI-209, KI-225, KI-226.

**State.** The faults of the second review are fixed in `tgos-failed-updates`, `collectors.tpm_answers` and `lab/edge-cases.py`. The tests of the files
that changed passed one by one. The whole suite has **not** run since these fixes (before them: 8,007 passed on a0bc96f1).

**Left:**

1. `evidence/edge-cases-1.0/tools/faults.py 38 39 ...` to the end: stopped by hand after fault 37, none survived so far
   (`evidence/edge-cases-1.0/out/faults-partial.txt`). Then one file `out/faults.txt`, and the number of faults in the README, D-176's record and E-352.
2. The disk password's prompt for 90 minutes: stopped by hand after 47 minutes, no result. Run `tools/password_prompt.py` again, save
   `out/password-prompt.txt`. Until then "90 minutes" in docs/status.md and in case 1.2 of docs/release-criteria-1.0.md is **not** shown.
3. Fill `PLACEHOLDER-GRUB` (240 starts, no difference: `out/grub-real.txt`) and `PLACEHOLDER-PROMPT` in the README, `PLACEHOLDER-353` in DEVELOPMENT.md.
4. New numbers of the walk in the README, E-352 and docs/status.md: `out/recovery-walk-old.txt` (without `--wide`: 665 of 19,272 stuck) and
   `out/recovery-walk-new.txt` (with `--wide`). They have other sets of cases: compare the same ones. What is left in the new one: a cut between the two
   writes of `back` (limit (e) of D-176), and a broken version that is chosen by hand again and again (limit (a); its text must also name
   the case "an update that fails, then a good one").
5. Random histories (`tools/histories_d176.py`) again with this program.
6. Whole suite, link check, privacy scan, draft pull request to `dev`. The verifier's part goes to the audit thread, `image/` and the VM cases
   (`lab/edge-cases.py`, untested) to the release thread.
