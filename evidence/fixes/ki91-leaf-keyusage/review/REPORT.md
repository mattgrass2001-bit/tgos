# Review of the KI-91 change (leaf keyUsage read bit by bit)

Reviewer: independent. No git state was changed. Only this directory was written.

## What I checked
- The diff of `src/tgos/tpm/ekcert.py` and `tests/test_audit_ekcert.py`.
- Every use of `_key_usage`, `_ca_constraints` and `_extension_map` in `src/`.
- Edge values of the BIT STRING with a script and with new tests.
- Test runs.

## Callers
- `_key_usage` has one caller: `_ca_constraints`.
- `_ca_constraints` has three callers.
  - `ekcert.py:372`, the lenient intermediate: default, strict.
  - `ekcert.py:895`, `_strict_issuer_problems` for every pool intermediate: default, strict.
  - `ekcert.py:776`, `_leaf_profile_problems`: `leaf=True`.
- `_leaf_profile_problems` has one caller, and it passes the EK certificate (`chain[0]`). Nothing outside `ekcert.py` calls any of these.
- So an intermediate, a lenient intermediate or an anchor never gets the lenient reading.
- The leaf is read by `_extension_map` on its TBS bytes only. The `cryptography` parse is not used for keyUsage, so the leaf is not judged twice in different ways.

## Can a refusal turn into an acceptance wrongly?
No. I found no such path.
- With the flag, the bit count `used` is `(len-1)*8`, which is at least as large as before. The set of bits read can only grow. Only bits 5 and 6 matter, and they can only add a refusal.
- Only the first nine bits are read, as before. Bits 9 and up are undefined and are still ignored.
- The malformed forms still raise: `v[s] > 7`, an empty BIT STRING, and a one-byte BIT STRING with a non-zero unused count. For the leaf this gives "extensions unreadable", which refuses. It fails closed.
- Trailing bytes after the BIT STRING still raise (`_single`).
- A two-byte value with unused count 7 now reads all 8 bits of the data byte. Each single bit 0..7 is tested in my tests, in one-byte and two-byte forms.

## Findings
- RK91-1 (note): the strict-CA control test in the diff passes, but it checks only the message text "unused". It does not show that the strict path is the one reached for a lenient intermediate. Low value. Suggested fix: none needed. The source count check in my test (`leaf=True` appears once) covers it.
- RK91-2 (note): the docstring says "EK certificates are known not to be strict DER". That claim is general. KI-91 itself is a single finding with no stored real certificate that has this encoding. Say so in the known-issues row, so that it does not read as seen on real hardware. This is the CLAUDE.md rule on overclaiming. The test is VIRTUAL (synthetic certificate) only.
- RK91-3 (note): `test_ek4_malformed_extensions_give_a_result_not_an_exception` now picks its expectation from `request.node.callspec.id`. That works, but it is brittle if the id is renamed. A separate test or a parameter column would be sturdier. Low.

No critical, high or medium findings.

## Tests
- `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_audit_ekcert.py tests/test_review_regressions.py`: 185 passed.
- My extra file `test_ki91_review.py`: 22 passed. It covers empty and zero values, all 8 single bits, bits beyond 9 being ignored, malformed forms still refused, and that `leaf=True` appears exactly once in the source.
- I did not run the mutation check that the new tests fail on the old code. The diff's own tests claim it. I did not re-verify it.

## Could not check
- Real EK certificates with this encoding. None was available, so the fix is VIRTUAL level only.
- The full test suite and the other documents that mention KI-91 (status, known-issues wording).
