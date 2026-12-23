# KI-62 residual: a DICE layer CA without the EK purpose (E-210, D-105)

Level: **UNIT**. Every certificate in the tests is built in code with throw-away keys. Nothing was run on a TPM, in the
lab or on a real PC. Experiment row: E-210 in [DEVELOPMENT.md](../../../DEVELOPMENT.md). Decision:
[D-105](../../../docs/decisions.md#d-105). Known issue: [KI-62](../../../docs/known-issues.md).

## What was open

The independent review of the EK checks (E-095, finding RE-1) added EKU chaining: an intermediate whose extended key
usage restricts it to other purposes cannot issue an EK certificate. A DICE Embedded CA with the purpose
`tcg-dice-kp-eca` was the reviewer's case. One residual stayed open: a DICE layer CA (`cA=TRUE`, `keyCertSign`) with
**no** EKU still issued EK certificates. Its key belongs to the firmware layer it certifies. Whoever runs that layer
could certify any key as an "EK" under a physical anchor, and the verifier would say `met`
([D-042](../../../docs/decisions.md#d-042), accepted risk 1). The record of the review said where the danger of a fix
lay: the per-device CAs of a DICE-based PTT are not stored and may carry TcbInfo, so a blunt rule could refuse genuine
chains ([ekcert.md](../../audit-2026-12-15/fixes/ekcert.md), "Not closed").

## What the evidence says about real chains

- No stored certificate carries a DICE extension: not one of the 54 anchors, the 341 intermediates (334 strict, 7
  non-strict), or the vector certificates, the Intel DICE files included. The test
  `test_control_ki62_no_stored_certificate_carries_a_dice_extension` keeps this true.
- None of the 54 stored anchors has an EKU. 142 stored intermediates have none (135 strict, 7 non-strict). They cannot
  be told apart from a DICE layer CA without DICE evidence, so that part of the residual stays open.
- The development PC's Intel PTT sends three on-die CAs (ROM CA, Kernel CA, PTT CA), each with the EKU `2.23.133.8.12`
  only ([KI-90 record](../ki90/README.md)). Their chain ends at `ODCA CA2 CSME Intermediate CA`, a key of Intel's On-Die
  CA. Under that anchor the new rule gives at most a warning, never a refusal.
- Intel's DICE hierarchy: `physical/intel/Intel_DICE_SubCA_CAID343_1_001.cer` is an anchor below the DCP DICE Global
  Root. The two stored product CAs below it (`intermediates/intel/DICE_CSME_NVL_P_0000463?_001.cer` and `..._4647_...`)
  carry no EKU and no DICE extension.
- The TCG DICE Certificate Profiles (version 1.2, public-review draft) give every DICE CA profile an EKU (an ECA names
  `tcg-dice-kp-eca`), which EKU chaining already refuses. Open DICE marks its extension `1.3.6.1.4.1.11129.2.1.24`
  critical, which EK-5 already refuses. The case left is a CA that does not follow either profile.

## The rule

A CA in the path is a **DICE layer CA** if its certificate carries DICE evidence: an extension in TCG DICE's arc
`2.23.133.5.4.` (TcbInfo `.1`, UEID `.4`, MultiTcbInfo `.5` and the rest), Open DICE's extension, or a key purpose in
TCG DICE's arc (for instance `tcg-dice-kp-eca` next to `anyExtendedKeyUsage`, review RK-1). A DICE layer CA may issue
EK certificates only if its EKU names `tcg-kp-EKCertificate` (`2.23.133.8.1`), or if the chain ends at one of Intel's
own anchors: the three keys of Intel's On-Die CA (`INTEL_ON_DIE_ANCHOR_KEYS`, D-066) or Intel's DICE SubCA
(`INTEL_DICE_ANCHOR_KEYS`, by the SHA-256 of its public key). There it gives a warning. The DCP DICE Global Root is not
exempt: it certifies other licensees. Code: `src/tgos/tpm/ekcert.py`, `_dice_extensions`, `_dice_layer`,
`_intel_firmware_anchor` and the end of `_validate_ek_certificate`. Every CA of the path is judged, from the TPM, from
the store, or a hash-pinned non-strict one (its new field `dice`). The leaf is not judged by this rule: a DICE-based
TPM's EK certificate may carry a UEID.

## Tests

`tests/test_audit_ekcert.py`, section "KI-62 residual (E-210, D-105)", and the RE-1 test that used to accept the
residual on purpose (now `test_ki62_re1_residual_a_dice_ca_without_any_eku_cannot_issue`).

- On the code before the change (77a65b6): 26 tests fail, 15 controls pass
  ([tests-on-77a65b6.txt](tests-on-77a65b6.txt)). The end-to-end test through the real `Verifier` is among the failures:
  before the change such a chain gave `met`.
- After the change: `tests/test_audit_ekcert.py` and `tests/test_ekcert_intel_odca.py`, 163 passed; the whole suite
  passed (see E-210).

## Independent review (af9327a)

A reviewer who did not write the change reviewed it adversarially ([REPORT.md](review/REPORT.md), its tests
[test_ki62_review.py](review/test_ki62_review.py), its fault runner [faults.py](review/faults.py)). Verdict: good,
with small fixes. No bypass of the rule as stated, the anchor key hash checked with openssl, and no known chain newly
refused.

| Finding | What | Done |
|---|---|---|
| RK-1 (low) | A CA whose EKU is `[tcg-dice-kp-eca, anyExtendedKeyUsage]` and that has no DICE extension still issued | Fixed: DICE key purposes in the EKU are DICE evidence. `test_rk1_*` fail on af9327a ([review-tests-on-af9327a.txt](review-tests-on-af9327a.txt)) |
| RK-2 (medium, tests) | 6 of 24 planted faults survived, three of them security faults: an exemption whenever the store holds any Intel anchor (the real store always does), by label, or for the DCP root in the walk only | The review's tests are in the suite as `test_kill_rk2_*`; the walk test uses each stored Intel anchor's real key hash |
| RK-3 (low, design) | The SubCA exemption covers every Intel product below it, not only CSME | The scope is written in D-105 and in the code's comment; not narrowed (see D-105, rejected alternative 3) |
| RK-4 (info) | A layer CA that marks TcbInfo critical is refused by EK-5 under Intel's anchors too | Recorded in D-105; `test_control_ki62_a_critical_tcbinfo_is_refused_under_intels_anchor_too` |
| RK-5 (records) | Records missing (the commit was work in progress); a wrong count in a docstring | Records written; the count corrected (142 intermediates and 54 anchors without an EKU) |
| RK-6 (info) | Message wording | Each CA is named with its evidence by name and OID, "no extended key usage" or "an extended key usage without tcg-kp-EKCertificate", and "each is" for several |

The review's planted-fault score: 18 of 24 with the change's own tests, 24 of 24 with the review tests
([faults-suite.txt](review/faults-suite.txt), [faults-suite-plus-review.txt](review/faults-suite-plus-review.txt)).

## Planted faults after the fixes

[planted-faults.py](planted-faults.py) applies 29 faults to the fixed `ekcert.py`, one at a time, with
`PYTHONDONTWRITEBYTECODE=1` and `__pycache__` removed before each run: the review's 24 adapted to the fixed code, two
for RK-1 (EKU purposes not counted; every purpose counted), and three for the messages. **29 of 29 are caught**
([planted-faults.txt](planted-faults.txt)). The first run caught 28: a warning that named no anchor survived, and the
test of the warning now asks for the anchor's label.

## Not shown, and what stays open

- **Residual (accepted, THEORETICAL):** a CA with neither an EKU nor DICE evidence looks like any EK issuing CA and still
  issues (`test_control_ki62_residual_a_ca_without_an_eku_or_a_dice_extension_still_issues`). Whoever holds a DeviceID
  key can also sign the next layer's CA certificate without DICE evidence; if the maker's DeviceID certificate carries
  none either, nothing in the path is marked. Layers marked only by name (Intel's "ROM CA", "Kernel CA") or by DMTF
  SPDM OIDs are not detected.
- **Below Intel's anchors** every DICE layer CA is trusted as Intel's, whatever Intel product it belongs to, and the
  security version in TcbInfo is not read (as with D-066's "SVN 01").
- **A genuine DICE TPM of another DCP licensee**, or of any other maker, whose EK issuer carries a TcbInfo without the EK
  purpose would now be refused: `not_met`, never a false `met`. None is stored or seen.
- **Real chains:** whether the development PC's on-die CAs carry a DICE extension (and so get the new warning) is not
  recorded; their full extension lists are not in the repository. A PHYSICAL run would show it. AMD fTPM, Pluton and
  discrete TPM chains with CAs from the TPM are not shown either.
