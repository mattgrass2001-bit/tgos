# A version is released only when its kernel has been examined (E-256, D-127)

UNIT, in a cloud container on `dev` at `7ad3a1e`, 2026-12-16. Nothing here booted a kernel or touched a PC.

## The gap

K-6 is a reject list: a command-line word TGOS has not reviewed passes. Its completeness rests on three examinations of the
kernel, kept as fixtures in [tests/fixtures/kernel/](../../../tests/fixtures/kernel/):

| fixture | what it holds | tests that read it |
|---|---|---|
| `early-words-<kver>.tsv` | words the kernel looks up outside its parameter tables, read from its machine code | `test_round4c.py`, `test_policy_honesty.py` |
| `initcalls-<kver>.tsv` | its initcalls, for `initcall_blacklist=` | `test_bootpath_r4b.py` |
| `param-effects-<kver>.tsv` | every word that changed a protection when the kernel was booted with it (VIRTUAL sweep) | `test_param_effects.py`, `test_policy_honesty.py` |

Each of those tests runs over the fixtures that exist (`glob`). On the protected entry, K-10 accepts every kernel of
`data/reference/boot-files.json` that is not withdrawn (D-106); it matches the PCR 4 digest and does not read `releases`.
So a base change could list a new kernel, and its command line would be judged with lists made for an older kernel, while
every test passed.

Shown on the old code: a copy of `dev` at `7ad3a1e` with a made-up kernel `7.4.1-ogc1.1.fc45.x86_64` listed for both
images and for release 0.1.8 (no fixtures) fails no test about K-6 or its fixtures: of 6,494 tests, 6,480 pass, 12 fail
only because they pin the list's size (4 entries, which a base change updates with the list), and 2 of
`test_update_source.py` fail in that `/tmp` copy with the original list too ([old-code-suite.txt](old-code-suite.txt)).
The new test fails on that copy with `7.4.1-ogc1.1.fc45.x86_64 (0.1.8): no early-words-..., initcalls-..., param-effects-... in kernel/`
([old-code-new-test.txt](old-code-new-test.txt)).

## The rule ([tests/test_examined_kernels.py](../../../tests/test_examined_kernels.py))

- Every entry that is not withdrawn has the three fixtures for its kernel, unless every release it names is a version
  (`N.N.N`) that `release/tested-images.json` does not hold yet. So a base change can land on `dev` before the lab sweeps
  the new kernel, but the version cannot be added to `tested-images.json` without them. An entry with no release name, or
  a name that is not a version, is held to the rule (review RK-1).
- The fixtures were made from the listed kernel, as far as their headers tell: the early-words header names exactly one
  vmlinuz SHA-256, and it is every entry's `vmlinuz_sha256` for that kernel; the initcalls header names the same
  System.map SHA-256 as the early-words header; the param-effects header names the kernel's version as a whole word.
- A missing, linked, empty, cut-off (fewer than 20 early words, 500 initcalls or 50 parameter effects) or malformed fixture
  fails, and so does a `kernel_version` that cannot name a file.

Today: the 7.3.5-ogc3.1 kernel (0.1.6, 0.1.7) and the 7.3.6-ogc4.1 kernel (0.1.8) pass. Their headers name the listed
vmlinuz digests (`4da7444c0b19...` and `bdf8e89daa15...`).

## Checks

- Planted faults: 18 of 18 caught ([planted-faults.txt](planted-faults.txt), made by
  [tools/planted_faults.py](tools/planted_faults.py), which weakens one line of the rule at a time in a copy of the test
  file).
- Whole suite on the new tree: see [suite.txt](suite.txt).
- Independent review (Sonnet): [review/REPORT.md](review/REPORT.md). What came of it:

| id | finding | what was done |
|---|---|---|
| RK-1 (medium) | an entry with no `releases`, or with a name that is not a version (`"0.1.9 "`, `"v0.1.8"`), skipped the rule while K-10 accepts it | fixed: only an entry whose every name is an untested `N.N.N` waits; seven tests |
| RK-2 (medium) | developer builds accept an unexamined kernel; nothing makes the tag wait for a green unit-test run | documented: D-127's consequences, and step 1 of "Publishing a version" now says to wait for the unit tests |
| RK-3 (low) | "made from that kernel" rests on the headers; the param-effects name matched as a prefix (`fc45` inside `fc455`) | fixed the prefix match (test); the docstring and D-127 say the binding is by header, and the content check runs in the lab only |
| RK-4 (low) | a kernel rebuilt under the same version fails with a message that does not say what to do | the message now says that a rebuilt kernel needs new fixtures |
| RK-5 (low) | a malformed entry raised `KeyError`; a stale comment in `test_policy_honesty.py` | entries are read with `.get` and an unusable `kernel_version` is a problem line; the comment is corrected |

## What this does not cover

- The keys the image's user space reads (`userspace-keys-*.tsv`) are per image version, not per kernel; 0.1.6 and 0.1.7
  have no table of their own (0.1.1's stands for them). Not covered by this rule.
- The fixtures still have the sweep's limits (threat model, section 5): one word per boot, virtual hardware, no TPM.
- Developer builds accept a kernel the lab has not swept yet.
