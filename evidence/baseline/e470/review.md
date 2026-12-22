# Review of E-470 (TGOS baseline 1), ba168ea1 against 1b7b2f97

No virtual TPM path to `met` found through the real verifier. Fix RB-1 to RB-3 before release, because the criteria cannot change afterwards.
Probes: /tmp/scratch470/review-tests/ (probe.py, mut.py, tree/tests/test_zz_probe.py).

## Findings

**RB-1, high: the real verifier signs `met` while its own checks report tampering.** `src/tgos/policy/baseline.py:58-77`; MB-3 is appended at `verifier/service.py:979`.
Repro (test_zz_probe.py): genuine protected boot, physical anchor, reported /proc/cmdline differs from the measured one, virtualization=kvm, cpu_flags without SMEP/SMAP/UMIP, selinux=permissive. Result: MB-3 fail ("kexec or tampering"), CPU-1 fail, K-7 fail, VIRT-1 warn, baseline `met`, no reasons.
Leaving attester-only checks out as required passes is right, but D-023 lets reports add failures, and here they add none.
Fix: in judge(), a `fail` in MB-3, K-7 or CPU-1 (absent or unknown allowed) makes it not_met. Decide VIRT-1 `warn` on a physical TPM (self-declared VM) too. Otherwise D-215 and the note must say the baseline ignores these.

**RB-2, medium: `--require-baseline` accepts a result whose signed `hardware_trust` is not physical.** `src/tgos/cli.py:329-337`.
Repro (probe.py): checks meet v1, signed state met, `hardware_trust` = "virtual", "untrusted" or absent: exit 0, printing "required: TGOS baseline 1 met ... hardware_trust: virtual". `--require-met` refuses this. The honest verifier cannot produce it; a faulty or other verifier can, which is what the client-side re-judging is for.
Fix: also require `verdicts.hardware_trust == "physical"`, with a test.

**RB-3, medium: no test stops the client's own judgement from accepting a virtual TPM.** `cli.py:334`.
Planted `if own["state"] != "met":` changed to `== "not_met":` survives test_baseline.py and test_verify_result_require.py (438 passed). Then signed `met` over TPM-1 `warn` passes. The planted-fault tool changes this line only together with line 329.
Fix: test signed `met` over checks with TPM-1 warn, expect exit 1.

**RB-4, medium: "published TGOS release" overclaims.** `baseline.py:18, 78`; help text in cli.py.
K-10 covers the kernel and initrd only. K-11 (deployment) is not counted, so a changed or different deployment with a released kernel and initrd meets v1. Any listed release passes, however old. SB-5 (GRUB lacking fixes) is not counted either.
Fix: say "the kernel and initrd of a published TGOS release (any version; not the deployment)" and point to `--require-min-release`.

**RB-5, low: "a version never changes" is only true of the ids and allowed states.** `baseline.py:5-7`.
What each check asks moves with the verifier: `minimum_sbat`, K-6 word lists, boot-files and shim/GRUB allowlists, well-known keys. Say so.

**RB-6, low: SB-1 passes when the platform key was not checked.** `baseline.py:62`; `checks.py` SB-1.
With `pk_unread` (more than 16 entries, or unparseable) SB-1 is `pass` with "was not checked for a test key", so v1 is met without the PKfail test. By code reading, not run.
Fix: require no `evidence.platform_key.not_read`, or document it.

**RB-7, low: the signed version check accepts `true` and `1.0`.** `cli.py:329`.
probe.py: both exit 0. No criterion is bypassed. Fix: `type(signed.get("version")) is not int or ...`.

**RB-8, low: the signed note is narrower than the code.** `baseline.py:79-80`.
"SB-2 only about a device's option ROM" omits SPDM authentication (the comment at :63 has both).

**RB-9, low: other planted changes survive.** (mut.py)
- `signed.get("version", version) != version` (a signed verdict without a version is accepted).
- `isinstance(d.get("id"), str)` changed to `is not None` (an id of `[]` would crash judge()).
- The number regex accepting `\d` (non-ASCII digits).
- `"note": ""`.
Add one test each.

**RB-10, low: `_baseline_lines` prints verifier strings raw.** `cli.py:158`.
`str(m)[:12]` can carry terminal escape bytes, also from an unauthenticated result; the number of keys is unbounded. By code reading. Use `_short`, or print only ids matching CHECK_ID.

## Checked, nothing found

- Duplicate, missing, non-dict or lookalike ids; non-string status or basis; non-list `checks`: all fail closed. strict_json_loads is still used for the file.
- `--require-baseline` values: ASCII only, unknown number exits 2; pinned key, signature and lifetime still apply.
- Virtual anchor gives `met_on_virtual_tpm` and is refused; a local TPM-1 (basis `runtime`) cannot meet it; MB-1 log gap or missing IMA seal cannot.
- Reachability on physical hardware: judge() on `evidence/physical/attest-dev-2026-12-16/attest-protected.cleaned.json` gives `met`, no reasons. The 0.1.8 first-start result lacks only K-10 (older verifier). SB-4 passed there (2025021800). A PC with SbatLevel 2021030218 (seen in lab runs) or a PKfail key would not meet v1, as designed. A handheld relying on the exemption (IO-1 n/a) cannot meet it either; worth a line in D-215.
- No criterion is unreachable remotely: each can give an allowed state on an allowed basis.
- EAC v2 verdict computation and exit codes without `--require-baseline` are unchanged. Agent, dashboard and older verify-result ignore the new key (read, plus tests).
- test_edge_attestation, test_verify_result_require, test_baseline: 438 passed, 41 skipped. Planted-fault tool on a copy: 35/35 caught.
- /tmp/wt-470 not edited.
- Not done: full test suite, cross-version run against an actual older release, a rerun of old-code.txt.
