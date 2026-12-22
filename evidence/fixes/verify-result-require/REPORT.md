# Review of 0683b22 (verify-result --require-met / --require-pass)

Existing and new tests: 93 passed. My extra tests: /tmp/e261/review/test_review.py (3 passed).

## Findings

1. MEDIUM - `--require-pass PM-1 --require-pass K-10` (the documented R10 form) accepts a result whose TPM is not trusted.
   `log_bound` (service.py:868) depends on the quote and PCR digest only, not on the EK chain, so K-10 and PM-1 can pass
   with `TPM-1 = fail` and `hardware_trust = untrusted`. A software TPM with a self-made EK can produce a consistent
   log and quote, and so the pin.
   Shown: test_tpm1_fail_still_passes_require_pass signs a result with PM-1 pass, K-10 pass, TPM-1 fail, verdict not_met,
   trust untrusted. Exit 0, output "required: PM-1 pass, K-10 pass ... signed verdict: not_met, hardware_trust: untrusted".
   The author's own real-verifier test shows the same on a VIRTUAL TPM (exit 0 for the pins, exit 1 only with --require-met).
   That is a sound reading of "check X passes", but the help text, the "required:" line and threat-model R10 read as
   "unchanged release". Fix: say so in the help, docs and the "required:" line (for example "TPM not required"), and
   state that a relying party also needs `--require-pass TPM-1` (pass means physical, virtual is warn) or `--require-met`.
   Optionally add a `--require-physical` flag, or have --require-pass refuse when `hardware_trust` is not "physical"
   unless a flag allows it.

2. LOW - `--require-met` does not mean "unchanged release". The verdict is "met" on a general/developer boot too (K-10 is
   n/a, and PM-1 is not in VERDICT_CHECKS, checks.py:1761-1762; the tests confirm PM-1 warn there). The message "verdict
   met on a physical TPM" is accurate. The help and docs should not let it stand in for the PM-1/K-10 pins.

3. LOW - the CHECK_ID usage error and the order of exits. Option validation (exit 2) comes before the "no key pinned"
   exit 5 and before the signature test. This matches how the other flags behave, so it is consistent, not a bug.

4. LOW (cosmetic) - `{state!r:.40}` cuts the repr, which can leave an unbalanced quote or bracket, for example
   `'xxxx...` or `['x']`. It is bounded, so no unbounded text reaches the output. Seen: a list-valued trust prints
   "'met' on ['x']". Fine.

## Sound (checked)

- Q1 shapes. `strict_json_loads` refuses duplicate keys (evidence.py:80-86), non-finite numbers and unpaired surrogates.
  So the signed view is the one read. Comparison is exact `==` on a str: look-alike or whitespace ids ("K-10 ", "k-10",
  Cyrillic K) match nothing, so the count is 0 and the check is refused. A non-string or unhashable id (dict, list) does
  not crash: I ran `{"id": {"a":1}}` next to a real K-10, and the run exited 1 cleanly for the other problem.
  Status True, 1, "Pass", "" and None are all refused (the test parametrisation, and `!= "pass"`).
  `checks` that is not a list, entries that are not dicts, and a `verdicts` that is not a dict all become "not met", never
  a crash and never a pass. Two entries with one id (even with a second one failing) are refused. A basis of None or "" is
  refused. ASCII-only regex: `[0-9]` does not match other Unicode digits, and `fullmatch` allows no trailing newline.
- Q2 false refusal. Every real check id matches `[A-Z]{1,6}-[0-9]{1,3}` (CPU-1, IO-1/2, K-1..11, MB-1/2, PM-1/2, SB-1..4,
  TPM-1, VIRT-1). In remote mode (the verifier's) runtime-only passes are turned into unknown (checks.py:1728-1731),
  and the other bases are "measured", "tpm", "measured+attester-reported". "measured+runtime" is produced only in local
  mode (K-2 `implied` needs mode != remote; IO-1 and K-8 use it only when not remote), so no genuine verifier result
  fails on its basis. A pass on a measured check whose log is unbound is downgraded to unknown by the verifier
  (checks.py:1713, 1742), so the signed status is already honest. The test on the real Verifier's 0.1.8 output agrees.
  Caveat: a result from a local `tgos status` is not a signed verifier result, so it is out of scope.
- Q3 unchanged behaviour. Without the options, `require_pass` is `[]`, `_requirement_problems` adds nothing, `required`
  is empty, and the output and exit codes are the same (test_without_a_requirement_the_exit_code_still_means_only_authentic;
  the 93 tests pass). `dict.fromkeys` de-duplicates a repeated option only, so a repeat cannot hide a miss.
- Q4. Untrusted values (state, trust, status, basis) are cut to 40 characters by `!r:.40`. `repr` escapes newlines and
  control characters, so file text cannot forge extra output lines. The requested id comes from the caller and is
  validated. The ones that are not bounded are pre-existing (the challenge `!r`, `subject` values), and are not part of this change.
- Signature, pin and lifetime are tested before any requirement is read (cli.py:318-328), so a requirement cannot
  replace them, and a forged or expired result gives exit 1 with the requirements as well.
- Exit codes: a requirement not met gives 1, bad input 2, no pin 5. This matches section 7 and the epilog.
