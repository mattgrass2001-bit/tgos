# Independent review of the update-path fixes (E-152), 2026-12-15

The reviewer tried to break the first round of the update-path fixes (branch `local/fix-updates` at `b8e9f8d`; the record is
[../../fixes/updates.md](../../fixes/updates.md)). Verdict: **needs fixes**. The answers are in the record's
[Review](../../fixes/updates.md#review) section.

**Level: UNIT.** The reviewer ran everything in a cloud container, with node in place of polkitd and without a VM, polkitd,
rpm-ostree, bootc or SELinux. The upstream sources were read, not run.

## Findings

| Id | Severity | Finding |
|---|---|---|
| RU-1 | medium | Two actions left to the base's yes still let a desktop program keep updates from the next start without a password: `rpm-ostree upgrade --lock-finalization` (action `upgrade`) and the downloads of `repo-refresh` (`DownloadUpdateRpmDiff`). Suggested fix: ask for `upgrade` and `repo-refresh` too |
| RU-2 | low, new in E-152 | A crafted key file stops `tgos-update-rule` before it repairs the policy: a FIFO at a key path hangs the oneshot unit for ever (uupd waits behind it), a sparse 1 TiB file raises `MemoryError`, which is not an `OSError`, and an `insecureAcceptAnything` rule survives. A FIFO at `policy.json` hangs too (older than E-152). Precondition: root |
| RU-3 | test gaps | Three planted faults survived the tests of E-152: `polkit-check.py` always exits 0; a link at TGOS's rule passes the check; a key write that fails is not counted (then "signed" and exit 0) |

## Files

The reviewer's files, as the reviewer left them. Only absolute paths are replaced: `<review>` is the reviewer's folder,
`<worktree>` the branch's checkout, `<node-tools>` a folder of node modules in that container.

| File | What it is |
|---|---|
| [tests/test_review_updates.py](tests/test_review_updates.py) | RU-1 and RU-2: a FIFO and a sparse terabyte at a key path; the node harness for `upgrade` and `repo-refresh`; a control |
| [tests/test_review_gaps.py](tests/test_review_gaps.py) | RU-3: one test for each surviving fault |
| [repro-results.txt](repro-results.txt) | Those tests on `b8e9f8d` (3 fail) and on `cf58885` |
| [mutants.py](mutants.py), [mutants-result.txt](mutants-result.txt) | 28 planted faults on `b8e9f8d`: 25 caught, 3 survived (RU-3) |
| [es5check.js](es5check.js) | Parses the rule with acorn (ECMAScript 5) and esprima, and runs it for 15 actions and three kinds of session |

The upstream sources that the reviewer read (rpm-ostree 2026.3, bootc 1.17.1, ostree, uupd 1.5.10, ostree-ext) are not copied
here. [update_path_source.py](../../fixes/update_path_source.py) downloads them at their tags and checks the facts that the answer to
RU-1 rests on ([output](../../fixes/update-path-source.txt)). The reviewer's copies are byte-identical, except
`ostree-sysroot-deploy.c`, which is from another ostree version.

## How the files were used in the answer

- The two test files are ported to [tests/test_audit2_updates_review.py](../../../../../tests/test_audit2_updates_review.py): the
  repository is found from the test file, and the check of the sources moved to `update_path_source.py`.
- `mutants.py` cannot run unchanged on the answer: its 20th fault names a line that the answer changed. Its 28 faults are the
  first group of [updates_mutants_round2.py](../../fixes/updates_mutants_round2.py), 8 of them adapted to the new code
  ([output](../../fixes/updates-mutants-round2.txt)).
- On the answer, the reviewer's own tests, run unchanged from the branch's checkout, give 7 passed.

## Round 2

The second review (of `528ce63`, verdict needs fixes, minor) is in [round2/](round2/): its tests (`test_review_round2.py`), planted faults
(`mutants2.py`, [result](round2/mutants2-result.txt)), the upstream sources it read, and its findings RU2-1 to RU2-3. The answers are in the record's
[Review](../../fixes/updates.md#round-2-of-the-review-ru2-1-to-ru2-3) section.
