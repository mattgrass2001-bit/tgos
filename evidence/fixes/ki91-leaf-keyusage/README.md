# KI-91: a leaf keyUsage with a bit set in the unused region (E-212)

Fixed on `dev` on 2026-12-15 for 0.1.9 (unreleased), in a cloud container. Level: UNIT (made-up certificates).

**Finding** (0.1.8's final review, [A-3](../real-pc/final-review-2/A.md)): an EK certificate whose keyUsage BIT STRING sets a
bit in the region its unused-bits count marks unused, for example `03 02 07 20` (keyEncipherment, with 7 unused bits
claimed), was refused as "extensions unreadable", so TPM-1 failed and the verdict was `not_met`. That encoding is not DER,
but EK certificates need not be strict DER (Intel's encode a DEFAULT `cA=FALSE`). Refusing it gained nothing: the leaf's
keyUsage is read only to refuse keyCertSign (bit 5) and cRLSign (bit 6).

**Fix** (`src/tgos/tpm/ekcert.py`): `_key_usage(v, every_set_bit=False)`. With `every_set_bit` a bit in the unused region
counts as set instead of raising. `_ca_constraints(exts, leaf=True)` asks for it, and only `_leaf_profile_problems()`, which
judges the EK certificate itself, passes `leaf=True`. Every CA, strict or lenient, keeps the strict reading. A set bit can
only add keyCertSign or cRLSign, so it can only add a refusal.

**Tests** (`tests/test_audit_ekcert.py`, section KI-91, and `test_ek4_a_leaf_keyusage_with_an_unused_bit_set_gives_a_result_not_an_exception`,
which replaces the `ku-unused-bit-set` case of the malformed-extension test): on the code before the fix 6 fail and the 2
controls pass ([output](tests-on-123a5d4.txt)). Planted faults: 5 of 5 caught ([script](planted-faults.py),
[result](planted-faults.txt)).

**Independent review** ([report](review/REPORT.md), [its tests](review/test_ki91_review.py)): no critical, high or medium
finding; no way found to turn a refusal into an acceptance. RK91-1 (the strict-CA control checked only the word "unused"):
it now also names the CA and checks that the trust is not physical. RK91-2 (wording): the docstring now says that only
made-up certificates were used and that no vendor is known to write this. RK91-3 (an expectation chosen by test id): that
case is its own test now.

**Not shown:** a real certificate with such a keyUsage; none is stored or known.
