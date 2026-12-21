# Review: `--require-min-release` (wip/require-min-release)

Tests: `test_verify_result_release.py` and `test_verify_result_require.py`: 110 passed. I edited nothing. I also probed `_release_floor_problem` directly with odd inputs.

## Verdict
I found no way to make a result pass the floor when it should not. There are no high findings. The medium findings are a rule that is easy to over-read, a test gap, and missing records. `src/tgos/cli.py` line numbers are from the working tree.

## What I tried and found sound
- **Release names.** `RELEASE.fullmatch` uses explicit `[0-9]`, so there are no Unicode digits. There is no trailing-newline hole, because `"0.1.9\n"` is rejected (probed). Leading zeros, spaces, `v`, suffixes and `"0.1"` are all rejected.
- **Number size.** Each part is limited to 4 digits, so `int()` cannot hit a huge number. A 5-digit part in a result is ignored, which fails closed. A very long string costs only one cheap `fullmatch`.
- **Types.** Every non-str, non-list, non-dict case falls through to "names no release" (probed with dicts, lists, None, ints and a list-valued status or basis). `max()` over `(tuple, name)` pairs can't raise, because a tuple of ints is always comparable.
- **Number order.** `0.1.10` is ranked above `0.1.9`.
- **K-10 count.** `len(found) != 1` covers zero and duplicates.
- **Basis.** The `TPM_BOUND_BASES` test is correct, and `'PASS'` is refused.
- **Status and evidence disagree.**
  - Producer side: `checks.py:762-769` sets `matched` only when `f.ok`, and only then returns PASS. A `fail` K-10 carries `matched: None`.
  - Floor side: the floor needs a valid status, a valid basis and a valid match, and all three come from the signed bytes. A signer that wrote `pass` with no match is refused.
- **Order of checks.** The floor value is validated (exit 2) before the file is read. Signature, lifetime and pin errors (1 and 5) come before `_requirement_problems`, so a bad signature never reaches the floor. The tests show 5 for a missing pin and `SIGNATURE INVALID` after tampering.
- **TPM note.** With only `--require-min-release`, the output says "does not ask for the TPM". With both options it says "do not". With `--require-met` the note is gone, and `--require-met` still makes the run exit 1 on a virtual or `not_met` result.
- **Builds from this PC.** The release list of a locally built image is `["image build …"]` (`bootfiles.py:645-665`). That is not a release name, so the floor refuses it. This is the right direction (closed).

## Findings

### MEDIUM-1: "any listed release at or above the floor counts" is easy to over-read (`cli.py` ~269-292, help at ~496-499)
The rule is correct for what K-10 proves, which is the kernel and initrd file digests. If 0.1.8 and 0.1.9 shipped identical files, a PC booting 0.1.8 has the same kernel and initrd as 0.1.9. Refusing it would be wrong, because the kernel is not older.

Two consequences:
1. The floor is not "the PC runs release ≥ VERSION". A PC on the 0.1.8 userland, with the same kernel and initrd as 0.1.9, passes. The help says "so a PC started from an older release's files is refused". That is true only if the older release's files are not also in the floor release. Suggested wording: "…the kernel and initrd were published in VERSION or a later release (a PC whose files an older release shares with VERSION also passes; it does not check the userland or the deployment, K-11)". Say that userland-only fixes are not covered. The threat is a known-vulnerable *kernel*, and the floor is exactly that, so keep the help honest about it.
2. The check only sees the verifier's reference list. If the verifier's `boot-files.json` is stale (entry lists `["0.1.8"]` only, though 0.1.9 reused the files), a good PC is refused. That fails closed, which is acceptable. The reverse, a withdrawn or wrongly extended `releases` list, would admit an old kernel. So "release names are the verifier's words" in the test docstring is the whole trust base, and the signature does not make the list right. Mention this in the decision record. Not a code bug.

### MEDIUM-2: Test gap: order of `releases` (`tests/test_verify_result_release.py`)
Every positive case lists the latest release last, or alone. A mutation that takes `releases[-1]`, or `releases[0]` for the older-but-fine direction, would pass nearly everything. Add `(["0.1.9", "0.1.8"], "0.1.9")` as accepted and `(["0.1.8", "0.1.7"], "0.1.9")` as refused. Also add `["dev", "0.1.8"]` refused and `["0.1.9", {"x": 1}]` accepted (junk next to a valid name is ignored). Right now the junk-name test covers only all-junk lists, plus `["0.1.9", "dev"]` accepted.

### MEDIUM-3: Records missing (CLAUDE.md "Record it")
The diff and docstrings cite D-131 and E-266. `grep` finds no `require-min-release` in `docs/`, `README.md` or `DEVELOPMENT.md`, and there is no D-131 or E-266 row yet. An untracked `evidence/fixes/require-min-release/` exists; I did not read it. The change also needs:
- a `docs/decisions.md` record, which should state the any-listed-release rule from MEDIUM-1;
- a `DEVELOPMENT.md` section 4 row;
- the `docs/status.md` wording;
- a threat-model note on the BYOVK rollback, saying that withdrawal covers only verifiers that update their list;
- confirmation that these numbers come from this thread's coordinator block.

The docstring says the tests FAIL on dev ea38a34, which is fine for the option test. Also show that the floor tests fail on old code with no argparse shortcut; "argparse exits 2" would make every test fail trivially, including those that expect 2. So show one case that fails for a real logic reason, for example by temporarily making `max` into `min`.

### LOW-1: Tests don't cover the other TPM-bound bases (`TPM_BOUND_BASES`)
Only `measured` is accepted in the tests. A mutation that restricts the check to `== "measured"` would pass. Add `tpm` and `measured+attester-reported` as accepted. Also test `basis` missing or a list.

### LOW-2: The option does not say it needs K-10 the same way `--require-pass` does, and duplicates collide
With `--require-pass K-10 --require-min-release X` and a K-10 present twice, the output carries two nearly identical "K-10 is in the result 2 times" messages (different tails). Not wrong, only noisy. `_release_floor_problem` ignores a K-10 that fails for the first reason; fine.

### LOW-3: Long "older than" message (`cli.py` ~288)
`', '.join(n for _, n in sorted(known))` prints every well-formed name. A signed result with thousands of valid `N.N.N` names produces a huge line. The signature limits who can do this, and `bootfiles.py:104` limits each name to 64 characters but not the count. Cap it at, say, the latest 3 names plus "(and N more)". Also `latest[0] < _release(floor)`: `_release(floor)` is parsed again in every call; it cannot be `None` because `cmd_verify_result` has already rejected it, but a direct caller of `_requirement_problems(…, min_release="x")` would get a `TypeError`. Parsing once and passing the tuple, or guarding, avoids that.

### LOW-4: Exit 2 for a bad floor happens before reading the file
`cmd_verify_result` prints "cannot check FILE: --require-min-release …" and exits 2. That matches `--require-pass`, so it is consistent. Nothing to fix.

## Unsure
- I did not run the full test suite or the link check; only the two files named. The new help text and any doc edits should go through `tools/linkcheck.py`.
- I did not check whether the real `boot-files.json` has any entry with more than one release name today. If none has, the any-listed-release rule is untested against real data; the real-verifier test covers 0.1.8 only (VIRTUAL vectors, so the evidence level should say so).
- Whether `matched.releases` is ever sorted or de-duplicated by the producer does not matter to the code, which sorts and takes the maximum itself.
