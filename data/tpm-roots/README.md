# TPM manufacturer trust store (physical TPMs)

Used by the verifier to decide whether an Endorsement Key certificate proves a **physical** TPM:

```
tgos verifier --trust-physical-dir data/tpm-roots/physical \
              --physical-intermediates-dir data/tpm-roots/intermediates ...
```

- `physical/<vendor>/` — trust anchors (52 files: AMD fTPM, Atmel, Infineon, Intel PTT incl. On-Die CA, Microsoft,
  NationZ, Nuvoton, Qualcomm, STMicro). Everything here is a PHYSICAL anchor; lab/virtual CAs never belong here.
- `intermediates/<vendor>/` — vendor intermediate CAs (341 files) used only to build paths to an anchor.
- `index.json` — per-file SHA-256, subject, encoding notes, and the source package provenance.

**Source:** Microsoft TrustedTpm package (https://go.microsoft.com/fwlink/?linkid=2097925), SHA-256
`df1693d826ba89967f3cbf96d6b3fdcf6ff25c2f802032355b636bb93fa4a96b`, Authenticode signature verified Valid on
2026-12-02 (signer Microsoft Corporation / Microsoft Code Signing PCA 2024), package updated 17-Nov-2026.
Intel On-Die CA certificates were cross-checked byte-for-byte against Intel's PKI (tsci.intel.com) via a real
Intel PTT chain — see `evidence/physical/intel-ptt-ek-chain.md`.

**Refresh:** download the CAB, verify its Authenticode signature on a trusted system, then
`python3 tools/tpm_roots.py import-trustedtpm TrustedTpm.cab --sha256 <hash> --signature-note "<what you checked>"`.

**Encoding note:** some anchors are not strict DER (e.g. Intel's OnDie root, many Nuvoton roots). They are
loaded leniently as anchors (subject + key + validity only); certificates issued under them are verified
cryptographically as usual. A non-strict *intermediate* is used only if `index.json` pins exactly that file (path and
SHA-256) as a lenient intermediate AND its signature verifies over its original to-be-signed bytes with a configured
anchor that is byte-for-byte its issuer (same algorithm inside and outside the TBS, BasicConstraints cA=TRUE; validity
checked per chain). Today that covers Intel's `OnDie_CA_CSME_Intermediate.cer` (the only issuer of the Tiger Lake,
Emmitsburg and Mule Creek Canyon On-Die issuing CAs) and six STMicro intermediates that also have strict twins
(review FF3-2, `tgos.tpm.ekcert.TrustStore.verify_lenient`). Any other non-strict intermediate, and every non-strict
certificate a TPM supplies in its EK chain, is ignored and never trusted; chains that need it fail closed.

**What the verifier checks on a path (since 0.1.8, UNIT; [D-042](../../docs/decisions.md#d-042), [record](../../evidence/audit-2026-12-15/fixes/ekcert.md)).**
Every intermediate, strict or pinned non-strict, must be valid now, or must have expired after it issued the certificate
below it ([D-043](../../docs/decisions.md#d-043): then it is used with a warning; one that is not yet valid, or expired
before that certificate's `notBefore`, is refused; a renewed copy that the TPM sends is used instead of an expired stored
one), keep its `pathLenConstraint` (self-issued certificates do not count) and have
`keyCertSign` (no keyUsage extension means it may sign). A critical extension that TGOS does not know makes a certificate
unusable; the known ones are basicConstraints, keyUsage, extendedKeyUsage, subjectAltName, certificatePolicies and six
that restrict nothing here. An intermediate that has an EKU must name `tcg-kp-EKCertificate` (`2.23.133.8.1`) or `anyExtendedKeyUsage` (EKU chaining; one
with no EKU is not restricted). One exception ([D-066](../../docs/decisions.md#d-066), KI-90): `2.23.133.8.12`, the purpose of
Intel PTT's on-die CAs, counts only in a chain that ends at a key listed in `INTEL_ON_DIE_ANCHOR_KEYS`
(`src/tgos/tpm/ekcert.py`): the keys of `physical/intel/OnDie_CA_RootCA_Certificate.cer`, `ODCA_CA2_CSME_Intermediate.cer`
and `ODCA_CA2_OSSE_Intermediate.cer`. A refresh that adds another Intel On-Die anchor must add its key there, with a test;
otherwise every PTT behind it is refused (fails closed). The leaf must be an EK certificate (see [D-042](../../docs/decisions.md#d-042)). Anchors are
a pinned name and key; their own constraints are not read. For a pinned non-strict intermediate, path length, keyUsage
and critical extensions are read from its signed TBS bytes. `index.json` has no per-anchor purpose, and
`tools/tpm_roots.py` would drop one.

**What the stored set does not cover.**
- 36 AMD fTPM intermediates in `intermediates/amd` name the issuer `CN=AMDTPM`, and no stored anchor has that name, so
  those paths do not reach an anchor ([KI-68](../../docs/known-issues.md)).
- `intermediates/` holds `IFX_TPM_EK_Intermediate_CA_01`, which expired on 2025-10-20 (`_CA_02` expires on 2026-12-21). A
  certificate it issued while it was valid passes with a warning (D-043); one dated after it expired is refused, so the
  stored chain check's copied path (dated yesterday) is still refused. The anchor `IFX_TPM_RootCert_008` expired on
  2018-11-20 and is still refused.
- The DICE hierarchy is anchored at both Intel's DICE SubCA and DCP's global root `DCP_DICE_Global_RootCA.cer`. Removing the
  root, so that only Intel's SubCA anchors it, would change no stored path but would refuse other DCP licensees' TPMs, and
  the next `tools/tpm_roots.py import-trustedtpm` would bring the root back; not done ([D-042](../../docs/decisions.md#d-042)).
- Of the 401 stored certificates (52 anchors, 341 intermediates, 8 in the test vectors), all critical extensions are on the
  known list, and the 199 CA certificates that carry an EKU all name the EK purpose. No real AMD fTPM or discrete TPM
  (Infineon, STMicro, Nuvoton) chain has been seen with these checks: their intermediates pass in copied paths only.
