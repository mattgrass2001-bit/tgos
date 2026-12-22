# E-376: a release can withdraw one of its own kernel modules (UNIT, source read)

In a cloud container on `dev` after E-375 (`bdae974`), 2026-12-22. Decision [D-134](../../../docs/decisions.md#d-134),
requirement `TGOS-REV-1` (BattlEye's `BE-3`, Windows's driver blocklist `WIN-6`). No module is withdrawn.

## The change

- A kernel's entry in `data/reference/kernel-modules.json` may carry `withdrawn_modules`: the SHA-256 of a module's file,
  and of a compressed module's contents, each with the reason. The reader (`src/tgos/policy/kernelmodules.py`) skips an
  entry whose withdrawal it cannot read (not an object, a key that is not a SHA-256, an empty or overlong reason) or that
  has a key it does not know; K-12 then judges nothing, as for every unreadable part (review RK12-3 of E-374).
- The union of lists for a kernel keeps every withdrawal: no list can take back another's, also not by naming the same
  bytes under another path.
- `judge()` names an entry whose digest is withdrawn, or whose `init_module` record holds withdrawn contents, as
  withdrawn, with its path and the reason, before it asks whether a list names it. Such an entry is firm only before
  anything leaves the result open, as an unknown one.
- K-12 fails on a firm withdrawn module, says `unknown` and names it after an opener, names the others also when it
  fails for another reason, and says what to do.
- `tools/kernelmodules.py withdraw --kernel K [--module PATH] --reason TEXT` writes the digests the entry gives the path
  (without `--module`, it withdraws the kernel's whole list). It refuses a path the list does not name, a reason that is
  empty, longer than 300 characters or not printable ASCII, and a second withdrawal. `verify` refuses a withdrawn digest
  that is no module of the entry. `add` keeps withdrawals, says so when it lists a new build of a withdrawn module (which
  is not withdrawn), and, like `withdraw`, refuses a file with a key it does not know.

## Why the kernel cannot refuse it ([sources.txt](sources.txt), Linux v7.3)

- A module's signature is checked by `pkcs7_verify()`, which consults blocked certificates only. No file hash is looked
  up in the kernel's blocklist on that path.
- IMA looks up a file's hash in the blocklist (`ima_check_blacklist`) only for a rule that appraises the file. The
  architecture policy under Secure Boot adds a module appraisal rule only for a kernel built without module signatures;
  Fedora's kernel has them.
- `ima_policy=secure_boot` adds module appraisal with the blocklist, but checks each module's signature against the `.ima`
  keyring (`modsig_verify`), which does not hold the key that signs Fedora's modules. Every module would be refused.
- `module_blacklist=` refuses a module by name, after the file was read and IMA recorded it, and a fixed build too.
- The blocklist is filled from dbx, MOK's deny list (`MokListXRT`) and the kernel's build. From user space only a key
  built into the kernel can sign an addition.

## Review

An independent review (Sonnet, [review/REPORT.md](review/REPORT.md), its tests in
[review/test_review.py](review/test_review.py)) found eight points, all taken:

- RW76-1 (high): the first version withdrew a path, so a fixed build of the module that a later release lists for the
  same kernel would have failed too. Withdrawals are now digests.
- RW76-2: another list could name the withdrawn bytes under another path and hide the withdrawal. Digests fix it too.
- RW76-3, RW76-4: K-12's text named entries after an opener as if they were firm (also, older, for unknown entries), and
  named no withdrawn module after an opener when the check failed for another reason.
- RW76-5: reasons were cut at 80 characters, though the tool takes 300.
- RW76-6: an entry with a misspelled key lost its withdrawal without a word, and `add` deleted it.
- RW76-7, RW76-8: a missing file in this record, and D-134's source lines (`modsig_verify`, `module_blacklist=`).

Of the reviewer's six tests, the one about another path is written for the first format (path keys) and fails by its
format; `tests/test_module_withdrawal.py::test_rw76_2_*` tests the same with digests. The other five pass.

## What was shown (UNIT)

- `tests/test_module_withdrawal.py` (43 tests). On the genuine 0.1.8 protected start (VIRTUAL), withdrawing `fuse.ko`
  (entry 1) turns K-12 from `warn` into `fail`, naming the entry, the path and the reason; the verdict stays `met`. The real
  verifier gives the same over its own list. A module the start did not load changes nothing. A module loaded from memory
  is withdrawn by the same path, compressed or not. After a loaded IMA policy, or with `ima_policy=tcb` on the line, a
  withdrawn module leaves K-12 `unknown`; an opener appended after the kernel's entries does not cover one. A fixed build
  at the same path is not withdrawn. 300 withdrawn entries keep the result under 64 KiB, and a reason or path with control
  characters is shown cleaned.
- On the code before the change (`bdae974`) 42 of the 43 tests fail ([old-code.txt](old-code.txt)); the one that passes
  only states which module the genuine start loaded first.
- Planted faults: 28 of 28 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).
- The whole suite: [suite.txt](suite.txt).

## Not shown

- No module is withdrawn, so no real start has met a withdrawal. A lab start with a withdrawn module on a test list would
  show only what the tests show.
- Refusing the module when it loads. A BPF LSM program that hashes modules is a candidate for later (D-134, alternative 4).
