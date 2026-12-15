# Independent review of D-107: a firmware log gap outside the policy PCRs

Date: 2026-12-15. The reviewer did not write the change. Reviewed: the uncommitted change on top of commit `81e667f`
(`src/tgos/policy/measured.py`, `src/tgos/policy/checks.py`, `src/tgos/eventlog/ima.py`,
`src/tgos/status/collectors.py`, `src/tgos/verifier/service.py`, `tests/test_firmware_log_gap.py`,
`tests/test_firmware_advice.py`).

Level: UNIT. Every test drives the real policy, the real local collector or the real `Verifier` with the simulated TPM
of `tests/test_ima_seal.py`, on the genuine `fc45-generic` vector (a VIRTUAL boot) edited by the tests. Nothing ran on
real hardware.

How to run (from the repository root):

```
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/fixes/firmware-log-gap/review/
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 evidence/fixes/firmware-log-gap/review/rg1_old_vs_new.py
```

The second command also runs on the code before the change: export HEAD's `src/` and `data/` read-only
(`git archive HEAD src data | tar -x -C <dir>`) and set `PYTHONPATH=<dir>/src`.

Result on the change: 8 failed, 44 passed ([review-tests.txt](review-tests.txt)). The 8 failures are RG-1 (6), RG-2 and
RG-4: each of those tests asserts the safe or correctly worded behaviour. The whole unit suite (`tests/`,
`bench/tests/`) passes with the change: 4954 passed, 64 skipped.

## Summary

| Id | Severity | What | Real break or weakness |
|---|---|---|---|
| RG-1 | medium | An event in PCR 0, 1, 3, 5 or 6 that fails MB-2 (and K-1) can be left out of the log; with the gap excused, MB-2 and K-1 then pass | real break of INV-06 for two counted checks; the verdict stays `not_met` |
| RG-2 | low | MB-1's text and `REMEDIATION["log_gap"]` state as fact what the evidence does not show | real overclaim (rule 2), no verdict change |
| RG-3 | low | Two of the author's remote tests never reach the second quote try; the coverage tests cannot see RG-1 | test weakness |
| RG-4 | low | The signed result's `boot_seal.replayed_pcr0_9` holds H(the TPM's PCR 0-9), not a replay | wrong field content |
| RG-5 | low | D-107 is cited but not recorded; INV-06, KI-18, R13 and roadmap task 7 still say the old thing; no real log with a SHA-256 gap was tested | process; must be done before the change lands |
| RG-6 | low | TPM-1 and `quote.ok` now pass when root extends an unread PCR after boot (they failed before) | undocumented behaviour change, not a break |

No finding changes the verdict: in every case tried, MB-1 fails and the verdict is `not_met`.

## RG-1 (medium): a failure in an unread PCR can be left out and turns into a pass

**What.** The comment on `POLICY_PCRS` (`measured.py`) says the policy reads nothing from PCR 0, 1, 3, 5 and 6 "that
can make a check pass (only separator anomalies, which can only add a failure)". That is not so once events in those
PCRs can be left out or replaced. `interpret()` reads three facts from every PCR:

- `separator_errors`: a separator whose data is not zero (the firmware's measurement-error separator);
- `anomalies`: a second `EV_SEPARATOR` in any PCR 0 to 7;
- `unbound_events`: an event whose data contradicts its digest (`tcg.check_all`, any PCR).

MB-2 fails on each of them (`checks.py`, the `problems` list of MB-2), and K-1 fails on any anomaly ("event-log
anomalies (see MB-2)"). Their absence is a pass. Before D-107 a log without such an event did not replay, so the
cascade made MB-2's partners UNKNOWN and the missing seal failed MB-2. With D-107 the attester (remotely) or the
firmware (locally) can leave the event out: the PCR becomes an excused gap, and MB-2 and K-1 pass.

**What I ran.** `truth()` builds a boot whose TPM (PCR 0-9, 14, 10) and IMA `boot_aggregate` hold the protected
`fc45-generic` log with one pre-kernel change in PCR 5. The attester sends the unchanged log, so the event is left out
(or, for the first case, replaced by an ordinary separator). Three changes: an error separator (value 1) in place of
PCR 5's separator; a second PCR 5 separator; a PCR 5 `EV_EFI_ACTION` whose text
is not what was extended. Tests: `test_rg1_remote_...` (the real `Verifier`) and `test_rg1_local_...` (the local
collector), 3 cases each.

**Result** ([rg1-old-vs-new.txt](rg1-old-vs-new.txt)):

| Case | Whole log sent | Event left out, with D-107 | Event left out, before D-107 |
|---|---|---|---|
| error separator in PCR 5 | MB-1 pass, MB-2 fail | MB-1 fail, **MB-2 pass**, quote ok, seal ok | MB-1 fail, MB-2 fail, quote not ok |
| second separator in PCR 5 | MB-2 fail, K-1 fail | **MB-2 pass, K-1 pass** | MB-2 fail, K-1 unknown |
| PCR 5 event text contradicts its digest | MB-2 fail | **MB-2 pass** | MB-2 fail |

All six RG-1 tests fail on the change with, for example, `AssertionError: {'K-1': 'pass', 'MB-2': 'pass'}`. Locally,
`log_gap == (5,)` and the seal is `ok` in every case.

**Real break or weakness.** A real break of INV-06 ("a fact read from the event log counts only if ... the log's replay
equals the TPM's PCR values"; N-09c: no other measured row may claim pass from unbound data) for two counted checks,
MB-2 and K-1, in a signed result. The verdict does not change, because MB-1 still fails. If MB-1 is ever allowed to
warn or pass on a gap (for example after Epic says it accepts such logs), this becomes a verdict break.

**Fix, for the author to choose.** Either (a) with an excused gap, MB-2 is at most UNKNOWN and names the PCRs whose
separators and event data could not be checked, and K-1 does not pass on the absence of anomalies from those PCRs; or
(b) decide (decision record) that separators and event data in PCR 0, 1, 3, 5 and 6 do not bear on MB-2 and K-1 now
that the seal excludes later extensions, and stop reading them for every log, complete or not. Either way the comment on
`POLICY_PCRS` and MB-1's text ("every PCR the policy reads") must say what is read. The RG-1 tests then pass (for (b),
adjust them).

## RG-2 (low): MB-1's text says more than the evidence shows

**What.** With an excused gap, MB-1's detail (`checks.py`, the `gap_excused` branch) and `REMEDIATION["log_gap"]` say:

- "the TPM holds measurements there that the log does not list" and "this is the firmware's log";
- "That is a firmware bug, not a change made after the start, and restarting does not help";
- "IMA's boot_aggregate equals the TPM's own PCR 0-9, so nothing was extended after the kernel started".

The seal proves only that PCR 0 to 9 did not change after IMA took `boot_aggregate`. It does not say who left the
events out. Remotely the log is the attester's: RG-1 shows a complete firmware log with one event removed by the
attester, and the signed result blames the firmware. Locally, a pre-kernel boot application (anything shim or GRUB
starts) or the kernel's handling of the final events table can also cause a gap. A log that lists events the TPM never
received gives the same mismatch, so "does not list" is one cause of several. PCR 14 is outside `boot_aggregate`, so
"nothing was extended" is wider than what the seal shows. "Restarting does not help" has not been tried on any PC
(**[UNTESTED]**).

**What I ran.** `test_rg2_remote_mb1_does_not_blame_the_firmware_for_what_the_attester_left_out` (the RG-1 second
separator case, remote).

**Result.** Fails: all four phrases are in the signed MB-1 detail and remediation.

**Real break or weakness.** A real overclaim (CLAUDE.md rule 2) in a signed result; no status changes. Suggested
wording: "The log does not replay PCR [5]. Every PCR the policy reads replays, and IMA's boot_aggregate equals the
TPM's own PCR 0-9, so PCR 0-9 did not change after the kernel started. The difference was made before the kernel
started; the most likely cause is a firmware that leaves events out of its log." Remotely, add that the log came from
the attester.

## RG-3 (low): tests that do not reach what they claim

**What I ran.** `test_rg3_...` count the calls of `quote.verify_quote` during an appraisal (one in `_admit`, one for
the first try, one more if the second try runs).

**Result.**

- `tests/test_firmware_log_gap.py::test_remote_a_false_value_for_an_unread_pcr_does_not_verify` claims, for PCR 5, the
  replay's value. That equals the replay, so the gate of the second try is closed: 2 calls, the second try never runs.
  It tests the first try only. With a value that is neither the replay's nor the TPM's (or a false PCR 3 next to the
  TPM's PCR 5) the second try runs (3 calls) and fails, as intended; `test_rg3_the_authors_false_value_test_...`
  shows both.
- `test_remote_the_policy_pcrs_never_come_from_the_attester` drops only a PCR 4 event. Every unread PCR replays, so
  again only the first try runs (2 calls). Its title claims more. (`test_remote_a_gap_in_a_policy_pcr_next_to_an_unread_one_is_not_excused`
  does reach the second try.) Its assertion `"K-1" in v["unverified"] + v["failing"]` would also hold if K-1 simply
  failed.
- `test_the_policy_pcrs_cover_every_pcr_the_interpreter_reads` compares `POLICY_PCRS` with `DBX_PCRS` and the keys of
  `_ALLOWED_TYPES`; it would not see a new `ev.pcr == 5` read. `test_the_policy_reads_no_fact_from_the_other_firmware_pcrs`
  only drops events from a log that has no failure in those PCRs, so it cannot see RG-1.
- No test covers RG-6 (TPM-1 and `quote.ok` after a second try that verifies but is not excused).

**Real break or weakness.** Test weakness. The code paths these tests were meant to cover hold (see "What holds").

## RG-4 (low): the signed result calls the TPM's values a replay

**What.** When `check_boot_aggregate` gets `tpm_pcrs`, it stores H(the TPM's PCR 0-9) in `BootSeal.replayed_pcr0_9`
(`ima.py`, documented as "hex H(replayed PCR 0..9) of the TCG event log"). The verifier signs it as
`boot.boot_seal.replayed_pcr0_9`.

**What I ran.** `test_rg4_the_seal_field_replayed_pcr0_9_is_the_replay` (remote, PCR 5 gap).

**Result.** Fails: the field is `cd73e9a2...`, which is H(TPM PCR 0-9); H(replayed PCR 0-9) is `baaa7714...`.

**Real break or weakness.** Wrong content under a field name in a signed result; no decision reads it. Fix: a separate
field (for example `tpm_pcr0_9`), or rename the field and say which values it holds.

## RG-5 (low, process): the records do not follow the change

- D-107 is cited in code, in MB-1's signed text and in `REMEDIATION["log_gap"]`, but `docs/decisions.md` has no D-107.
- INV-06 (`docs/security-invariants.md`) still says that without a replaying log "every other measured row becomes
  UNKNOWN". The change weakens that invariant on purpose; CLAUDE.md rule 3 asks for the decision record and the
  updated invariant.
- KI-18 (`docs/known-issues.md`), R13 (`docs/threat-model.md`, "It is not built in") and roadmap task 7 describe the
  state before the change.
- Roadmap task 7 is "done when logs of real PCs have decided". `public-logs.txt` has no real log with a SHA-256 gap: the
  one public log with a gap (go-attestation `ebs_event_missing_eventlog`) is SHA-1 only, and TGOS refuses it. Every gap
  tested is synthetic. The records must say UNIT (and VIRTUAL vector), not more, and that no PC with a gap has run it.

## RG-6 (low): TPM-1 and quote.ok now pass for a post-boot extension of an unread PCR

**What.** When the second try verifies but the gap is not excused (for example the seal does not hold), the verifier
still uses `qv2` for `quote_ok` and `result.quote.ok`.

**What I ran.** `rg1_old_vs_new.py`, last two cases: root extends PCR 5 (or PCR 8) after boot and sends the whole log.

**Result.** PCR 5 with the change: TPM-1 `warn` (it would be `pass` with a physical anchor), `quote.ok` true, MB-1
fail, seal `mismatch`, `not_met`. PCR 5 before the change: TPM-1 `fail` ("quote ok=False", advice to enable the TPM),
seal `missing`. PCR 8, a policy PCR, with the change: TPM-1 `fail`, `quote.ok` false, seal `missing`, as before.

**Real break or weakness.** Not a break: the quote is genuine and the verdict stays `not_met`; the seal state
(`mismatch`) is more precise than before. But TPM-1 now depends on which PCR differs (PCR 5: warn or pass; PCR 8:
fail), the change description does not mention it, and no test covers it. Record it, and add a test either way.

## What holds

Each of these is a passing test in `test_review_firmware_log_gap.py`.

- **Root after boot** (question 3). Root extends PCR 0, 1, 3, 5 or 6 after boot: alone, with the matching event appended
  to the log, or next to a real firmware gap in another unread PCR. The gap is never excused; the seal is `mismatch`,
  MB-2 fails, SB-1, K-1 and K-6 are UNKNOWN (15 remote cases), and the same locally (5 cases). An IMA list whose
  `boot_aggregate` is forged to H(the TPM's PCR 0-9 after the extension) is not bound to PCR 10: the seal is `missing`.
- **The second quote try** (question 2). A log that forges any policy PCR (2, 4, 7, 8, 9, 14) and also differs in PCR 5
  makes the second try run (3 calls) and fail: the policy PCRs always come from the replay. Bytes moved between the
  adjacent unread PCRs 0/1 and 5/6 are refused by the length check in `quote._pcr_values_in_order`. A quote that leaves
  out PCR 5 or PCR 10 is not excused. By reading: a quote over another bank is refused in
  `_admit` (`usable_banks`). The second try copies only the `sha256` bank; PCR 11 to 13 and 15 come from the attester in both
  tries, as before, and `interpret()` reads PCR 11 only when it is bound (it never is). Planted faults F7 and F17 are
  indeed mutually redundant (with the policy PCRs taken from the replay, the gap can never contain one), and F16 cannot
  change a result (the gate needs the first try's nonce and signature, and `_admit` checked both).
- **MB-1 and the verdict** (question 4). For gaps in PCR 0, 1, 3, 5, 6 and all five together, remote and local: MB-1
  fails, its evidence names the gap, and the verdict is `not_met`. By the code: locally `log_bound` needs no mismatch
  and a gap needs one; remotely `log_bound` needs `not log_gap`.
- **No positive fact from an unread PCR** (question 1). Every record of PCR 2, 4, 7, 8, 9 and 14 copied into PCR 0, 1,
  3, 5 or 6 of a gapped log (relabelled authorities, boot applications, GRUB command lines, MOK events): no check moves
  towards pass. By reading: `_pcr4_applications`, `_preshim_markers`, `tgos_boot_path`, `_pcr8_grammar`,
  `_pcr14_positions`, `_dbx_revoked` (PCR 2 and 4), SB-1 to SB-4, K-1's PCR 7 order, K-10 (`pcr9_digests`), IO-1 (PCR 8
  command line and the PCR 7 "DMA Protection Disabled" note) and K-6 read only PCR 2, 4, 7, 8, 9 or 14. Every order
  comparison by event index is within PCR 4 or within PCR 7; none crosses PCRs. `firmware_version` (from
  `EV_S_CRTM_VERSION` in any PCR) is read by nothing. PM-2 and MB-3 are runtime rows. The dashboard reads only the
  checks and the verdict. The only facts from PCR 0, 1, 3, 5 and 6 are the three in RG-1.
- The second try costs at most one more IMA prefix search per appraisal, and only for a client that passed `_admit`
  (a TPM that activated the session's credential).

## Files

- [test_review_firmware_log_gap.py](test_review_firmware_log_gap.py): the review tests (RG-1 to RG-4 and the holds).
- [conftest.py](conftest.py): loads `tests/conftest.py`'s fixtures for this folder; changes nothing in `tests/`.
- [rg1_old_vs_new.py](rg1_old_vs_new.py) and its output [rg1-old-vs-new.txt](rg1-old-vs-new.txt): RG-1 and RG-6 with
  and without the change.
- [review-tests.txt](review-tests.txt): the run of the review tests on the change.
