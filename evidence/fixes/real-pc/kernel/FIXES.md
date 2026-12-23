# Needs applied: part "kernel" (TGOS 0.1.8, 2026-12-15)

The kernel part had no independent test: none was planned (HANDOFF-0.1.8.md §3). This file has only the section that the other parts'
`FIXES.md` end with. The part's record is [README.md](README.md), the report [REPORT.md](REPORT.md).

## Needs applied, 2026-12-15

Applied in the documentation step of 0.1.8 (HANDOFF-0.1.8.md §6 step 4), in a cloud container without a VM or a lab, or found
already applied by the other parts' work. Line numbers are those after that step. Everything here is UNIT (tests in that
container) or a change of comments.

From the part's [report](REPORT.md#needs-from-others-documents-lab-scripts-release-test):

| Need | State |
|---|---|
| `src/tgos/policy/measured.py`, comments that call 7.3.5-ogc3.1 "the TGOS kernel" | Done by the status part (`0428f97`): `measured.py:1139-1140`, `:1170-1171`, `:1194-1197` and `:1269` name both kernels, 7.3.5-ogc3.1 for 0.1.7 and 7.3.6-ogc4.1 for 0.1.8. Lines 44 and 1164 still say "v7.3.5": they cite the Linux source that was read, which is right as it stands |
| `src/tgos/policy/checks.py`, lines 112 and 1295 | Done by the status part (`0428f97`): `checks.py:112` and `:1295` |
| `tests/test_round4c.py`, the cover tests over every fixture, and a 7.3.6 case | Done: `tests/test_round4c.py:372-374` read every `early-words-*.tsv` and `userspace-keys-*.tsv`, and both cover tests run once per fixture (`:377-378`, `:416-417`). The new case for `userspace-keys-tgos-0.1.8.tsv` needed one more value form, `=4K@0xfe000000:5` (`:424-426`), because `virtio_mmio.device` counts only a device at an address. The AMD iGPU test has a 7.3.6 case already (`:288`). The test that compares the early-words fixture with the kernel itself (`:432`) runs for every fixture, but only where the lab has the kernel (`/srv/tgos-lab/kernels`): here it was skipped. Run in the lab: HANDOFF-0.1.8.md §6 step 8 |
| `tests/test_param_effects.py`, both fixtures | Done: `tests/test_param_effects.py:79` reads every `param-effects-*.tsv`, and the test that every word that lost a protection is rejected or explained runs once per fixture (`:94`) |
| `tests/test_bootpath_r4b.py`, the 7.3.6 initcalls | Done before this step (`35c2bb0`): `KERNELS` at `tests/test_bootpath_r4b.py:263` reads every `initcalls-*.tsv`, and three tests run once per kernel |
| `tests/test_release_judge.py`, 7.3.6 | Confirmed and added: `lab/release_judge.py` names no kernel version (searched for "7.3"), so 7.3.6 is judged as 7.3.5 was. `tests/test_release_judge.py:178-179` adds a 7.3.6 line to the build-evidence case; the 7.3.5 vectors stay for 0.1.7 |
| `tests/test_verdict_r4b.py`, 7.3.6 in the release lists | Done before this step (`35c2bb0`, comment `0428f97`): `tests/test_verdict_r4b.py:237-239`, `:453` and `:467` |
| `tests/test_bootentries.py`, a staged update from 7.3.5 to 7.3.6 | Done by the menu part (`a96daf3`): `tests/test_bootentries.py:38` and the test at `:627` |
| `data/wellknown-keys/index.json`, the kernel of the 0.1.8 base | Done before this step (`35c2bb0`): `data/wellknown-keys/index.json:250-251`, with the vmlinuz hash and the `sbverify` result of E-060 |
| Boot vectors of a 7.3.6 start (`tests/vectors/tgos-dev-*`, `tests/fixtures/release-judge/`) | Deferred to the release run, HANDOFF-0.1.8.md §6 step 8: they can only be taken from a built 0.1.8 image in a VM |

Runs in the cloud container (Python 3.14): `tests/test_round4c.py`, `tests/test_param_effects.py` and
`tests/test_release_judge.py` together, 184 passed, 2 skipped (the kernel-match tests, no lab kernels). The same three files
with 0.1.7's `src/tgos/policy/cmdline.py` (`5c9b454`): one test fails, the new case for `userspace-keys-tgos-0.1.8.tsv`
(`virtio_mmio.device` was not counted before 0.1.8). The new 7.3.6 cases of the early words and of the parameter effects pass
on the old code too: 0.1.7's code already gives every word of the 7.3.6 tables a decision. They guard against a later change,
they do not show a fault of 0.1.7 ([compare](compare-7.3.5-ogc3.1.fc45.x86_64-7.3.6-ogc4.1.fc45.x86_64.txt)).
