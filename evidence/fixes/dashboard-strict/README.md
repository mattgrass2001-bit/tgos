# The dashboard reads results strictly and fails safe (KI-69, E-104)

2026-12-15, cloud container, level **UNIT**. No lab VM and no real PC ran the dashboard with this change.

## What was wrong

Since the audit's fixes (E-094, E-095), `tgos status`, `tgos verify-result` and the agent read a result with
`evidence.strict_json_loads` (one value per key, finite numbers, no `NaN` or `Infinity`, no unpaired surrogate, deep
nesting refused) and read keys with `evidence.strict_b64decode` (only the spelling that `base64.b64encode` writes). The
dashboard still used plain `json.loads` and `b64decode(validate=True)` ([KI-69](../../../docs/known-issues.md)). It could
show a file that `tgos status` calls unreadable. With a pinned `VERIFIER_PUBLIC_KEY` in another spelling of the same bytes,
the dashboard called a result "Signed by the pinned verifier key", while `tgos status` said that the signature does not
verify and the agent refused the key. A signed result or a local verdict with a part of another type (for example
`platform: true` or `failing: 5`) stopped the window with an exception instead of being shown as unreadable.

## What changed (`src/tgos/dashboard/`)

| Where | Now |
|---|---|
| `sources.py` `read_json`, `read_root_json` | Read the bytes, check the size again after the read, then `parse_json_object`: strict UTF-8 and `strict_json_loads`. A refusal is "`<path>` is unreadable: `<reason>`". |
| `sources.py` `pick_attestation` | `issued_at` counts only as a finite number (`model.finite_number`); text such as `"1e999"` no longer makes a result the newer one. |
| `sources.py` `gather` | When `latest.json` is unreadable and the older result in the status snapshot is shown, a notice says so. An unreadable or refused run record (`attest-last.json`) gets a notice too. Both were silent before. |
| `model.py` `_b64` | `strict_b64decode`, and only for text. |
| `model.py` `build_verdict` | A verdict whose `failing`, `not_evaluated` or `unverified` is not a list of check ids is shown as UNREADABLE, with the reason. |
| `model.py` `_result_shape_problem` | A signed result whose `verifier`, `platform`, `verdicts`, EAC v2 verdict, `boot`, `quote`, the quote's `clock`, `checks` or the verdict's `failing` has another type is ignored with "unexpected shape (...)", never half read. |
| `model.py` `finite_number` | `generated_at`, `boot_time` and `issued_at` are read as finite numbers. Strict JSON keeps integers of up to 4300 digits, and `float(10**400)` raised `OverflowError` (found by the review). |
| `actions.py` | The output of `pkexec tgos status --json` and `pkexec tgos attest` is read strictly, and the attest output is walked without `.get` on a value that may not be an object. |
| `notice.py` (the login notice, E-135) | Reads the verdict's lists as `build_verdict` does: a list of another shape names no check (a text was read letter by letter, a number raised), and the notice that the start is not met still comes. |
| `helper.py` | The root helper reads `tgos status --json` strictly, so output that is not strict becomes an error snapshot with its reason. A verifier's refusal is read up to 64 KiB, strictly, and only a text `error` goes into the run record; otherwise the body's first 300 characters, decoded with U+FFFD for bad bytes. |

## What was checked

- **Tests:** [`tests/test_dashboard_strict.py`](../../../tests/test_dashboard_strict.py), 55 tests. On the code before the
  fix, 53 fail and 2 pass: the control that every real capture still reads, and one login-notice case that the old code
  handled too (a list of lists) ([tests-on-old-code.txt](tests-on-old-code.txt)).
  The whole suite: [unit-tests.txt](unit-tests.txt).
- **Real data is not refused:** every status capture and attestation result in `tests/fixtures/` and `evidence/` (lab VMs,
  0.1.0 to 0.1.7, and the first real PC's captures of 2026-12-10) reads strictly. All 419 signed results among them pass the
  shape check.
- **Fuzzing:** [fuzz.py](fuzz.py) changes 1 to 3 parts of the real captures to odd values that strict JSON allows
  (including `10**400`), reads each as the dashboard reads a file and builds the model. Re-signed results with a pinned
  test key reach the deep parts. Final run: 42,000 cases, nothing raised ([fuzz-runs.txt](fuzz-runs.txt)). Before the
  shape check, the re-signed runs raised at 8 places in `model.py`.
- **Independent review** (a reviewer that did not write the fix): verdict needs_fixes, no critical finding
  ([review/REPORT.md](review/REPORT.md)). Fixed after it: huge integers in `generated_at` and `boot_time` (major), an
  unreadable `latest.json` or run record replaced without a word (major), `issued_at` as text, and three test gaps (the
  size check after the read, strict attest output, the bounded refusal read). The reviewer's own scripts were in a
  temporary folder and are not kept; its fuzzing (35,520 cases) found no exception in the new code and 11 places in the old.
- **Planted faults:** 34 single changes to a copy of the fixed code (before the `notice.py` change). 32 are caught; the 2
  that survive are equivalent ([planted-faults.txt](planted-faults.txt)).

## Not changed

- No verdict changes. The signature check that the dashboard calls (`verify_result_signature`) was already strict.
- The root helper's `cmd_attest` writes the agent's verdict `state` into the run record without a type check (inside a
  `try`; no crash). The agent reads the verifier's answer strictly since E-095.
- `app.py` needs GTK and was not run here. The reviewer read it and found no crash path on file data.
