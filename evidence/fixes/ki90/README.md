# KI-90: 0.1.8's EKU chaining refused Intel PTT's own EK certificate chain (2026-12-15)

**Levels.** The fault: PHYSICAL, seen on the development PC's Intel PTT with the code of candidate 2 (`ae04419`)
([record](../../physical/ek-rules-2026-12-15.md), E-140). The fix: UNIT, in a cloud container (Python 3.14), with
certificates made by the tests in the shape of the real chain. The fix on the real TPM: not yet shown; it needs the
three-pair attestation of E-140 again with a candidate that has the fix.

## What was wrong

The audit after KI-47 added EKU chaining (review RE-1, E-095, [D-042](../../../docs/decisions.md#d-042)): an intermediate
CA that has an extended key usage must name `tcg-kp-EKCertificate` (`2.23.133.8.1`) or `anyExtendedKeyUsage`, so that a
DICE Embedded CA (EKU `tcg-dice-kp-eca` only) cannot issue an EK certificate. The record said that all 199 stored CA
certificates with an EKU name `2.23.133.8.1`, so no stored path changes. It did not look at the CAs that come from the TPM.

Intel PTT keeps its on-die CAs in the TPM (NV `0x01C00100` and `0x01C00101`; [E-015](../../physical/intel-ptt-ek-chain.md)).
On the development PC, read on 2026-12-15 (only names, constraints and extension OIDs; the certificates stay out of the
repository, D-032):

| Certificate | From | basicConstraints | keyUsage | extendedKeyUsage |
|---|---|---|---|---|
| EK (RSA 2048, ECC P-256, ECC P-384), same issuer | TPM NV | cA FALSE | keyEncipherment (RSA), keyAgreement (ECC) | `2.23.133.8.1` |
| `ODCA 2 CSME MTP PCH SVN 01 PTT CA` | TPM NV | cA TRUE, pathLen 2 | keyCertSign | `2.23.133.8.12` only |
| `ODCA 2 CSME MTP PCH SVN 01 Kernel CA` | TPM NV | cA TRUE, pathLen 3 | keyCertSign | `2.23.133.8.12` only |
| `ODCA 2 CSME MTP PCH ROM CA` | TPM NV | cA TRUE, pathLen 4 | keyCertSign | `2.23.133.8.12` only |
| `ODCA 2 CSME P_MTP PCH 00003145 Issuing CA` | `data/tpm-roots/intermediates/intel/MTP_00003145_ODCA_CA2.cer` | cA TRUE | keyCertSign, cRLSign | none |
| `ODCA CA2 CSME Intermediate CA` (the anchor) | `data/tpm-roots/physical/intel/ODCA_CA2_CSME_Intermediate.cer` | cA TRUE | keyCertSign, cRLSign | none |
| `OnDie CA Root Cert Signing` | `data/tpm-roots/physical/intel/OnDie_CA_RootCA_Certificate.cer` | cA TRUE | keyCertSign, cRLSign | none |

The walk stopped at the first CA from the TPM: "CN=ODCA 2 CSME MTP PCH SVN 01 PTT CA may not issue EK certificates: its
extended key usage names 2.23.133.8.12, neither tcg-kp-EKCertificate (2.23.133.8.1) nor anyExtendedKeyUsage (EKU
chaining)". TPM-1 failed, `hardware_trust` was `untrusted`, and the verdict `not_met`. The same TPM gave `met` with the
verifier of 0.1.7 a minute later.

What `2.23.133.8.12` is defined as was not found. It lies in TCG's arc of key purposes (`2.23.133.8`), but the public
TCG OID registry (version 1.00, revision 0.74, July 2024) lists only `2.23.133.8.1` to `2.23.133.8.5`, and a web search
found nothing else. It is not the DICE ECA purpose (`2.23.133.5.4.100.12`).

## The change

`src/tgos/tpm/ekcert.py`:

- `OID_INTEL_ODCA_EK_ISSUING = "2.23.133.8.12"` and `INTEL_ON_DIE_ANCHOR_KEYS`: the SHA-256 of the SubjectPublicKeyInfo of
  the three stored anchors of Intel's On-Die CA hierarchy (the root, `ODCA CA2 CSME Intermediate CA`, `ODCA CA2 OSSE
  Intermediate CA`).
- `_issuer_problems()`: an intermediate whose EKU names `2.23.133.8.12` is no longer refused by EKU chaining there.
- The walk (`_validate_ek_certificate()`) notes every CA it uses that may issue EK certificates only through
  `2.23.133.8.12` (`_odca_purpose_only()`, for strict intermediates and for pinned non-strict ones). When the chain ends at
  an anchor whose key is not one of `INTEL_ON_DIE_ANCHOR_KEYS`, it adds a problem that names those CAs: "... may issue EK
  certificates only under Intel's On-Die CA ...". So the purpose counts only where Intel chose it.

Unchanged: every other EKU of a CA (also `2.23.133.8.2`, `.3`, `.13`, `2.23.133.8`, `2.23.133.8.12.1` and the DICE ECA
purpose) is refused under any anchor, Intel's included; the leaf must still name `2.23.133.8.1` (EK-1); a CA with no EKU
is still not restricted (the residual of RE-1 stays as it was).

## Tests

`tests/test_audit_ekcert.py`, section "KI-90", 17 tests. `on_die_chain()` builds the chain in the shape of the table above
(three CAs with pathLen 4, 3, 2 and `2.23.133.8.12`). Intel's keys cannot sign test certificates, so the fixture
`as_intel_on_die` adds the test root's key to `INTEL_ON_DIE_ANCHOR_KEYS`.

| Test | Shows |
|---|---|
| `test_ki90_the_pinned_on_die_keys_are_those_of_the_stored_intel_anchors` | the table holds exactly the keys of the three stored On-Die anchors, not the EPID EK root or the DICE roots |
| `test_ki90_the_on_die_ptt_ca_issues_ek_certificates_under_intels_on_die_anchor` (3) | accepted: as on the development PC, the PTT CA alone with the purpose, and with a second purpose |
| `test_ki90_the_on_die_purpose_issues_nothing_under_any_other_anchor` | refused under another physical anchor |
| `test_ki90_no_other_purpose_issues_ek_certificates_even_under_intels_on_die_anchor` (6) | refused: the neighbours of the OID and the DICE ECA purpose |
| `test_ki90_a_dice_embedded_ca_is_still_refused_under_intels_on_die_anchor` | RE-1's attack stays closed under Intel's anchor |
| `test_ki90_the_leaf_still_needs_the_ek_profile` | a leaf with only `2.23.133.8.12` is no EK certificate |
| `test_ki90_a_pinned_non_strict_intermediate_with_the_on_die_purpose` (2) | the same rule on the walk's other way to an anchor |
| `test_ki90_e2e_the_verdict_through_the_real_verifier` (2) | through the real `Verifier`: `met` with TPM-1 PASS under the On-Die anchor, never under another |

On the code of `ae04419`, 8 of the 17 fail: the 5 that expect acceptance (with the development PC's message, "CN=PTT CA
may not issue EK certificates: its extended key usage names 2.23.133.8.12 ..."), the key-table test (no table), and the
2 refusals under another anchor, which look for the new message (the old code refuses there too, with RE-1's message).
The other 9 refusal tests pass there too. [old-and-new.py](old-and-new.py) runs the chain through both versions of `ekcert.py`:
[old-and-new.txt](old-and-new.txt).

## What this does not show

- That the fixed verifier accepts the real chain: only the shape was rebuilt. The PHYSICAL re-check with a candidate that
  has the fix is step one before a tag.
- Other Intel generations: only one PC (TCG model `MTP`) was read. A PTT whose on-die CAs carry another purpose, or
  whose chain ends at an Intel anchor not in the table (a future `ODCA CA3`), is refused: TPM-1 fails, `not_met`, never a
  false `met`. The table is then extended with the new anchor's key and a test.
- What Intel means by `2.23.133.8.12`. The rule takes it as "issues EK certificates" only because the development PC's EK
  certificates are issued under it, and only under Intel's own anchors.
- The CSME security version in the on-die CAs' names ("SVN 01") is not read: a chain from a CSME version whose keys
  leaked would still pass (THEORETICAL, the same as in 0.1.7; D-066).

## Review

The audit's thread, which wrote RE-1, reviewed the fix adversarially at `40c0e2c`: **good, no blocking finding**; its 123
EK tests passed. It checked that the exemption and the check after the walk read the EKU the same way (a malformed EKU is
refused before), that every way out of the walk that sets a trust also sets the anchor that is checked, that only a fully
verified path to a pinned Intel key counts, that RE-1 stays closed (a DICE ECA under Intel's anchors, an `8.12` CA under
another anchor, a non-strict intermediate verified by another anchor), and that the leaf still needs `2.23.133.8.1`. Its
three remarks (the OSSE pin, the SVN, a CA with `8.12` and another purpose) are answered in
[D-066](../../../docs/decisions.md#d-066).
