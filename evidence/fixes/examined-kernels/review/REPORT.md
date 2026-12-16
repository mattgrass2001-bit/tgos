# Review of tests/test_examined_kernels.py (E-256, D-127)

Reviewer: independent. Nothing in the tree was changed except this file. Scripts ran from /tmp-style throwaway code in memory.

Run: `pytest tests/test_examined_kernels.py tests/test_round4c.py tests/test_policy_honesty.py tests/test_param_effects.py tests/test_bootpath_r4b.py` gave 354 passed, 2 skipped.

## Findings

### RK-1 (medium): an entry with an empty or odd `releases` is accepted by K-10 and escapes the rule
K-10 picks a kernel with `BootFilesList.kernels(authenticode)` (src/tgos/policy/bootfiles.py). That function ignores `releases`.
`_entry()` allows a missing or empty `releases` (label then reads "no release named"). The new rule only looks at entries whose
`releases` contains a version in `tested-images.json`. Reproduction (tests helpers, in memory): add two entries for a new kernel
with `releases` set to `[]`, to no key at all, to `["0.1.9 "]` (trailing space), or to `["v0.1.8"]`. `examination_problems()` returns
`[]` for each, while K-10 loads and accepts them (`_entry` returns `releases=()`). Naming `["0.1.8"]` is caught.
Nothing else blocks such an entry: `tools/bootfiles.py verify`, `check_image_root` and `test_every_tested_release_is_listed_for_both_images`
do not require a release name. So the rule is a naming convention, not a gate on what K-10 accepts, and the docstring's first sentence
("every kernel that K-10 accepts ...") is wider than what is enforced.
Fix: flip the rule. Require fixtures for every non-withdrawn entry, except entries whose `releases` is non-empty and whose names
are all "untested" and well-formed (`re.fullmatch(r"\d+\.\d+\.\d+", r)`, so `v0.1.9` and `0.1.9 ` are not exempt). Also add a test that
every entry has a non-empty `releases`, or make `_entry()` reject an empty one.

### RK-2 (medium): the exemption for untested versions leaves a gap that the release procedure does not close by itself
Per docs/build-and-test.md "Changing the base": the entries are added with `--release NEXT_VERSION` in the same commit as the base
change, on `dev`. `NEXT_VERSION` enters `release/tested-images.json` only at step 6 of the release run, committed in "Publishing a
version" step 1. So between those two points:
- every push to `dev` builds and publishes developer images whose verifier list accepts the new kernel with no K-6 completeness check
  (these are labelled untested, and only opt-in PCs follow them, but the verifier code they carry accepts that kernel);
- the gate first fires on the commit that adds `tested-images.json`, that is after the lab release run. A failure there forces
  fixtures to be made late, with the digests already published, and the pressure is to fix in the release commit. Step 1 also says to
  change nothing in `data/` after that commit, and fixtures are under `tests/`, so this is allowed, but it is not written down.
CI (`.github/workflows/tests.yml`) runs the tests on push, but the tag job is not shown to depend on it. I did not confirm that
publishing is blocked when the tests fail. If it is not, a tag can be pushed on a red commit.
Not a hole for a released verifier as long as (a) step 1's commit is green and (b) the tag is pushed from it. It is a hole for
developer builds, and a documented late gate.
Fix: say in docs/build-and-test.md, "Changing the base", that the fixtures are made in the same commit as the base change (the lab
tools already exist), and make the tag workflow need a green `tests` run. Optionally, test that on `main` or a tag, no entry lists a
release absent from `tested-images.json` (the release commit adds both).

### RK-3 (low): "made from that exact kernel" is a claim in a header, not a check of the content
The test reads digests out of comment lines. It never recomputes anything. Reproduction in principle: take any 7.3.6 fixtures, rename
them for a new kernel and edit three header lines to the new vmlinuz digest, the same System.map digest in both headers, and the kernel
name in param-effects. `examination_problems()` returns `[]`. The copied-fixture test only covers a copy without editing the header.
The content check that does exist (`test_cover_early_words_fixture_matches_the_kernel`) skips unless the lab's unpacked kernel is
readable, so in CI it never runs. param-effects is bound only by a substring (`kver` minus `.x86_64` in the header); `7.3.6-ogc4.1.fc45`
would also match inside `7.3.6-ogc4.1.fc455`, and any header that merely mentions the kernel passes. The initcalls fixture is bound
to the vmlinuz only through early-words' System.map digest; nothing ties System.map to the vmlinuz digest.
Fix: state this honestly in the docstring ("the headers name", not "were made from"); match the kernel with word boundaries
(`(?<![\w.])` ... `(?![\w.+~-])`); require the param-effects header to also name the vmlinuz or System.map digest; keep the
lab staleness test, and consider recording the fixtures' own SHA-256 in `boot-files.json` or in a manifest.

### RK-4 (low): one fixture set per kernel_version string
Fixtures are keyed by `kernel_version`. Two entries with the same version string but different vmlinuz (a rebuild under one name) can
never both pass: the second fails with "lists vmlinuz X but the fixtures were made from Y". That is the safe direction, but the
message does not say that a rebuilt kernel needs a new fixture name or a manifest. Low: it fails closed.

### RK-5 (low): `tested` parsing and sloppy edges
`_tested_versions()` returns every top-level key of a dict file when there is no `"versions"` key, so a non-version key (e.g. a future
`"format"`) would become a tested "version". It only widens the rule, so it fails safe. A malformed entry (missing `kernel_version`) gives a
`KeyError` traceback instead of a problem line; K-10 skips such entries, so this is stricter than K-10 but unfriendly. The row-count minimums
(20, 500, 50) are well under the real counts (42, 991, 101/151); that is fine as a floor but a truncated file of 60 percent would still pass.

## Docstring claims against code and fixtures
- "early-words header names the listed vmlinuz SHA-256": true (7.3.5 `4da7444c`, 7.3.6 `bdf8e89d`, both equal the list). Exactly one is required.
- "initcalls header the same System.map as the early-words header": true for both kernels (`8cddfc65...`, `aad6a802...`).
- "A withdrawn entry is refused by K-10 and needs nothing": true. K-10 refuses the kernel if any entry with the same Authenticode digest
  is withdrawn; the test skips per entry, so it can only be stricter. Sound.
- "(a base change on dev) is not held to it": true, but see RK-1 and RK-2: the exemption is wider than that.
- Counts "42 early words, 991 initcalls, 101 and 151 effects": correct.
- "made from that kernel" and the first sentence "every kernel that K-10 accepts for a released version": overstated, see RK-1 and RK-3.
- "Those tests run over the fixtures that exist": true, see below.
- The comment in tests/test_policy_honesty.py line 425 says test_round4c checks only the FIRST fixture. That is stale: test_round4c
  parametrizes over all early-words fixtures (line 388). Harmless, but it is a wrong comment.

## Is each fixture consumed for every kernel (question 2)? Yes
- early-words: `test_round4c.py` parametrizes `EARLY_FIXTURES` (all files); `test_policy_honesty.py` loops all of them too.
- param-effects: `test_param_effects.py` parametrizes `EFFECTS` (all); `test_policy_honesty.py` `EFFECT_FIXTURES` (all).
- initcalls: `test_bootpath_r4b.py` `KERNELS` is parametrized at lines 280, 309, 318, and line 353 loops all.
All are built from `glob`, so a file with the right name is consumed. Caveat: the naming rule of the new test (`<kind>-<kver>.tsv`) is the
same as the glob pattern, so existence implies consumption. Weak points: the initcall tests need only the registrars of the six sysctls and
skip nothing; the early-word staleness test skips outside the lab (RK-3). The `pytest.mark.skipif(not EARLY_FIXTURES)` guards would skip
silently if all fixtures vanished, but the new test then fails.

## Checked and found sound
- Both tests pass; each negative test (missing fixture per kind, wrong vmlinuz, copied fixtures, double header digest, initcalls of another
  build, emptied fixture, malformed row, symlink) matches the code path it names.
- Two entries per kernel (tgos, tgos-nvidia) are grouped by `kernel_version`; each entry's `vmlinuz_sha256` is checked, so one image
  cannot hide behind the other. K-10 matches by Authenticode digest, but that digest is derived from the same file, so checking the
  vmlinuz digest is equivalent in practice. I found no real case of two entries with one kernel_version and different digests that passes.
- The two tested-images shapes (dict of version, `{"versions": ...}`, list of rows) are handled the same way as in tests/test_boot_files.py.
- `withdrawn`: a non-string value makes K-10 skip the entry and the test skip it too; a blank-space string is truthy in both. Consistent.
- Symlinked fixtures are refused. Case of release names is exact on both sides.
- `test_the_rule_reaches_every_tested_release` stops the rule being vacuous.

## Question 4 in one line
The exemption is not a hole for a released verifier if the release commit is green and the tag comes from it (RK-2). It is a hole for
developer builds and for any entry with an empty or malformed `releases` (RK-1), which is the real gap.
