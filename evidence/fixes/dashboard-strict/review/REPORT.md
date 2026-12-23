# KI-69, report of the independent test

Verdict: needs_fixes (no critical issue; one real crash path remains, one silent fallback, test gaps)

1. MAJOR - build_model still raises on strict-JSON input: a huge integer.
   strict_json_loads accepts ints up to 4300 digits. float() of one raises OverflowError.
   - model.py:1109 `gen = float(gen)` (meta.generated_at): a status with `meta.generated_at = 10**400` makes build_model raise
     OverflowError. Shown with /tmp/ki69-review/ov.py. The old code raises too (old line 1063), so the fix did not close it.
   - model.py:922 `float(meta["boot_time"])` (signed result, no reset_count, no boot_id): OverflowError. Shown with ov2.py.
   - model.py:891 and 898 are guarded or safe (issued_at and expires_at with 10**400 gave "ok" in ov2.py).
   Fuzz: /tmp/ki69-review/fuzz.py (35,520 mutations of every path of every status capture and of re-signed results, 17 odd values)
   gave 0 exceptions on the new code and 11 crash sites on the old. fuzz2.py (huge/odd numbers) found only the two above.
   Fix: wrap in a helper `_finite(v)` that returns a float or None for int/float (catch OverflowError, reject non-finite), and use it
   at 1109 and 922; also use it for issued_at (891) so it follows the same rule as pick_attestation's issued().
   Add a test with 10**400 in meta.generated_at and meta.boot_time.

2. MAJOR (fail-safe, visibility) - an unreadable latest.json is silently replaced by the older embedded result.
   sources.py:238-240: `inp.attestation_error = err if inp.attestation is None else ""`. If latest.json fails the strict read
   but the status embeds a result, the embedded one is shown and the "is unreadable" message is dropped. Shown with
   /tmp/ki69-review/ga.py (testing mode, latest.json with a duplicate key): `embedded used: embedded in the status snapshot |
   attestation_error: ''`. This predates the fix (malformed JSON did the same), but KI-69 widens the set of inputs that hit it, and the
   task was "fail safe" with a visible message. The status path does show its error (status_error notice).
   Fix: when `err` is set, add it to inp.source_notes (or attestation_error plus a Notice), whatever pick_attestation returns.
   Same for sources.py:242 and 244: the run-record read drops its error (`_`), so a refused attest-last.json shows no last run and
   no message (ga.py "testing mode: attest_run= None").

3. MINOR - real captures are not refused. 1260 JSON files under tests/fixtures and evidence/ parsed strictly
   (real.py); the 419 signed results among them all pass _result_shape_problem (0 shape problems); none that looks like a status
   or result was refused by the strict reader. The four dashboard test files plus test_dashboard_strict.py: 102 passed.

4. MINOR - lenient readers left: none in the sense of json.loads/base64 (grep of src/tgos/dashboard: no json.loads, no b64decode).
   Leftovers that are not strictly "read leniently":
   - model.py:891 `float(r.get("issued_at"))` accepts a string or bool ("nan", "inf", True) from a signed result, while pick_attestation
     now accepts only finite int/float. Cosmetic and signed, but it feeds same_boot at 922 (`issued_at >= boot_time`), so a signed
     "inf" would give same_boot=True in the no-reference branch. Not more trust than before, but inconsistent. Same fix as 1.
   - helper.py cmd_attest: `signed["result"]["verdicts"][...]["state"]` into the run record is not type-checked
     (inside a try/except Exception, so no crash, but a non-str state is written into attest-last.json).
   - app.py/__main__.py only json.dumps; no readers. app.py needs GTK; we read it, found no `.get` chain on file data beyond
     `lr.get(...)` at 599-601 where `lr` comes from the last-run record (a dict from read_root_json; values go through str()).

5. Fail-safe direction: no case found where the new code shows more trust. Odd shapes give usable=False, status "fail" and a
   headline; a refused verdict gives UNREADABLE/unknown; non-canonical base64 keys give "wrong-key"/"not a base64 key"
   (fail). pick_attestation: a result with a string issued_at now ranks as older than any numeric one, so it can lose to the embedded
   result, never win. Only item 2 shows an empty-ish replacement.

6. Test quality. 38 of 39 new tests fail on the old code. The one that passes there is
   test_every_real_capture_still_reads, which is meant to pass on both. We planted 28 faults in a copy (plant.py). SURVIVED:
   - read_json / read_root_json size re-check after read (sources.py): no test with a file over MAX_JSON.
   - attest output read leniently (actions.py interpret_attest `_strict_object` -> json.loads): no test sends NaN/duplicate-key
     attest output (only shape tests). Add one next to the refresh tests.
   - helper `exc.read(MAX_ERROR_BODY)` -> `exc.read()`: no bound test.
   - issued() accepting nan/inf: equivalent mutant (strict JSON cannot produce one); not a gap.
   - dropping the `verdicts` shape check and dropping the "failing" copy in build_attestation: covered by the eac check
     (equivalent), only the message differs.
   CAUGHT: both readers, issued bool/str, _b64 non-str and lenient, build_verdict list check, shape checks for verifier, platform,
   eac, boot, quote, clock, checks, eac failing, refresh lenient, attest unsafe walk, attest error non-str, helper status lenient,
   helper error body lenient and non-str.

7. Wording: accurate and plain. "The status's verdict is not readable (failing is not a list of check ids), so it is not shown. Use
   Refresh..." and "The attestation result has an unexpected shape (...) - ignored." do not overclaim. Note: "failing" in the
   first message is a key name, fine. Refusal text from strict_json_loads is bounded (a 2 MB duplicate key gave an 81-char
   message; refresh outcome 142 chars). interpret_attest, run via fz3.py (about 2,000 outputs x 3 argvs x 4 run records), raised 0 times.
