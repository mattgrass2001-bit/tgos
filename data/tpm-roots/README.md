# TPM manufacturer trust store (physical TPMs)

Used by the verifier to decide whether an Endorsement Key certificate proves a **physical** TPM:

```
tgos verifier --trust-physical-dir data/tpm-roots/physical \
              --physical-intermediates-dir data/tpm-roots/intermediates ...
```

- `physical/<vendor>/` — trust anchors (54 files: AMD fTPM, Atmel, Infineon, Intel PTT incl. On-Die CA, Microsoft,
  NationZ, Nuvoton, Qualcomm, STMicro; two of the AMD ones come from outside the package, see "Sources"). Everything here is a PHYSICAL anchor; lab/virtual CAs never belong here.
- `intermediates/<vendor>/` — vendor intermediate CAs (377 files; 36 of them from outside the package, see "Sources") used only to build paths to an anchor.
- `index.json` — per-file SHA-256, subject, encoding notes, and the source package provenance.

**Source:** Microsoft TrustedTpm package (https://go.microsoft.com/fwlink/?linkid=2097925), SHA-256
`df1693d826ba89967f3cbf96d6b3fdcf6ff25c2f802032355b636bb93fa4a96b`, Authenticode signature verified Valid on
2026-12-02 (signer Microsoft Corporation / Microsoft Code Signing PCA 2024), package updated 17-Nov-2026.
Intel On-Die CA certificates were cross-checked byte-for-byte against Intel's PKI (tsci.intel.com) via a real
Intel PTT chain — see `evidence/physical/intel-ptt-ek-chain.md`.

**Sources of anchors from outside the package (since 0.1.9; [D-044](../../docs/decisions.md#d-044), [record](../../evidence/audit-2026-12-15/fixes/ki68.md)).**
The package ships the 36 AMD fTPM intermediates but not their roots. Two roots named `CN=AMDTPM` were fetched on
2026-12-15 over plain HTTP from the intermediates' AIA URLs (`http://ftpm.amd.com/pki/aia/264D39A23CEB5D5B49D610044EEBD121`,
RSA-2048, SHA-256 `67bd2472a546751caca5f358a78f80727531671338960a9bcfdfbe6a34d0c6a1`; `.../23452201D41C5AB064032BD23F158FEF`,
ECC P-256, SHA-256 `14aac9fd58471a612afd75d8c0955daf99f091b1863702f9e0d4113faf234f9d`; raw files in
[evidence/fetched/amd-ftpm-aia-2026-12-15/](../../evidence/fetched/amd-ftpm-aia-2026-12-15/README.md)) and are stored in
`physical/amd/`. The transport proves nothing. They are trusted because each is self-signed, its key verifies 18 package
intermediates (RSA root: the `AMD-fTPM-RSA-*` ones, ECC root: the `AMD-fTPM-ECC-*` ones). The first two together are the
trust argument: a self-signature under a key that signed package intermediates can only be made by the holder of that key.
(The RSA root's key id is named publicly; that is corroboration only, as the key id is the authority key id of the
intermediates.) As anchors, the roots admit every CA their keys signed, also one the TPM sends in its own chain, not only
the 36 in the package, and revocation is not checked ([D-044](../../docs/decisions.md#d-044)). Their `index.json` entries carry their own `source` (URL, fetch date, check, the intermediates they verify). UNIT:
one genuine AMD fTPM EK certificate, which its owner published, reaches the RSA root (E-910, [record](../../evidence/fixes/honest-pcs/README.md)); no AMD chip was tried.

**Refresh:** download the CAB, verify its Authenticode signature on a trusted system, then
`python3 tools/tpm_roots.py import-trustedtpm TrustedTpm.cab --sha256 <hash> --signature-note "<what you checked>"`.
The import deletes `physical/` and `intermediates/` and rewrites `index.json`, so it first saves every anchor that has its
own `source` (and every such intermediate) and then adds each again through the checks of `add-anchor` (then `add-intermediate`) against the new package; one whose bytes no
longer match its pinned hash, or whose key verifies no package intermediate anymore, is dropped and printed (`DROPPED ...`).
**Sources of intermediates from outside the package (since 0.1.9; E-232, [record](../../evidence/fixes/tpm-intermediates/README.md)).**
The package lacks newer issuing CAs of Infineon (OPTIGA TPM 2.0 CAs 059 to 087, ECC Manufacturing CA 021) and ST (STSAFE
CAs 20 and 21, `STM TPM ECC384 Intermediate CA 03 for CISCO`). A discrete TPM rarely stores its issuing CA in its NV indices
and the verifier fetches nothing, so without them such a TPM found no path. The 30 were fetched on 2026-12-16 from
`pki.infineon.com`, `sw-center.st.com` and `secure.globalsign.com`, and each matches the SHA-256 fingerprint that a second
source lists (loicsikidi/tpm-ca-certificates v0.11.2). They add no trust: each is issued by an anchor stored from the
package, which already admits any CA it signed when a TPM sends it. Their `index.json` entries carry their own `source`
(URL, fetch date, check, `issued_by`, `listed_sha256`). UNIT: no real EK certificate under them has been checked.
For version 0.9 six RSA issuing CAs of AMD's fTPMs came in the same way (E-915, [KI-548](../../docs/known-issues.md), raw files in
[evidence/fetched/amd-ftpm-aia-2026-12-24/](../../evidence/fetched/amd-ftpm-aia-2026-12-24/README.md)): `ZP`, `CZ`, `ST` and `TPMINTRM`, which the
package lacks, and a second key of `RV` and `SSP`. AMD's ECC issuing CAs of the same families are not stored, because the verifier takes RSA 2048 endorsement keys only.

To store a new root from outside the package:
`python3 tools/tpm_roots.py add-anchor FILE --vendor V --url URL --fetched YYYY-MM-DD [--note TEXT]`; it refuses a certificate
that is not self-signed, not a CA, already stored, or whose key verifies no package intermediate. To store an issuing CA
from outside the package:
`python3 tools/tpm_roots.py add-intermediate FILE --vendor V --url URL --fetched YYYY-MM-DD [--sha256 FINGERPRINT] [--note TEXT]`;
it refuses a certificate that is self-issued, carries DICE evidence, fails the verifier's own issuer rules on the fetch
date, is already stored, does not match the fingerprint, or that no stored anchor (valid on the fetch date) issues. The
import keeps these too, after the anchors, through the same checks. If the import fails part way, it puts the trust set
back as it was. `list` shows them.

**Revocations (since 0.1.9; E-237, [D-119](../../docs/decisions.md#d-119), [record](../../evidence/fixes/tpm-revocation/README.md)).**
`revoked.json` (format `tgos-tpm-revocations/1`) lists the certificates that their issuers revoked, read from the makers'
CRLs. The verifier reads it from the trust set that covers `--trust-physical-dir` and `--physical-intermediates-dir`,
without a flag, says at start how many entries it has, and refuses a path through a certificate it names (the EK
certificate, a stored intermediate, one the TPM sends, or a pinned non-strict one); an anchor it names is not used.
An entry is the certificate's serial number, its issuer's key and, when a stored CA of the CRL's issuer name holds that
key, that name. A list that exists but cannot be read, or has a key that is not known, refuses every EK certificate.
A root that signed itself is withdrawn by removing every copy of its file (one is stored in two folders), any other CA only by this list, because a TPM can send that CA's certificate in its own
chain. That holds for the seven CAs in `physical/` that another stored root signed, too. A word in `index.json` withdraws nothing, and `tgos verifier` says so at its start. The list of 2026-12-22, made again for 0.1.9, comes from
122 CRLs fetched from the addresses the stored certificates name and the issuing CAs' own CRL addresses (raw files and
addresses: [evidence/fetched/tpm-crls-2026-12-22/](../../evidence/fetched/tpm-crls-2026-12-22/README.md)): 96 stored,
182 entries, the same certificates as in the first list of 2026-12-16. Of the stored CAs only Nationz's first certificates of its CAs 001 to 003 are revoked, and their re-issues
under the same keys are not, so no path changes. Gaps: [KI-145](../../docs/known-issues.md).
To add or refresh a CRL: `python3 tools/tpm_roots.py add-crl FILE --url URL --fetched YYYY-MM-DD`. It stores the CRL's
entries in place of the earlier ones from the same address and key. It refuses a CRL that no stored CA's key signed, a
delta, indirect or reason-partitioned CRL, an unknown critical extension, a CRL dated after its fetch, an older CRL than
the stored one from that address, the same CRL again, an issuer key that is neither RSA nor EC, and a CRL with an
empty list where RFC 5280 asks for at least one element (so that the list does not depend on the `cryptography` release).
One encoding defect is read: NULL parameters after an ECDSA algorithm (Intel's On-Die root CRL, like the On-Die root
itself), when both algorithm fields name the same algorithm, the copy without them parses strictly, and the signature
verifies over the CRL's original bytes; its record says so under `encoding` (E-239). `import-trustedtpm`
leaves `revoked.json` as it is; run `add-crl` again after an import, and before each release.

**Encoding note:** some anchors are not strict DER (e.g. Intel's OnDie root, many Nuvoton roots). They are
loaded leniently as anchors (subject + key + validity only); certificates issued under them are verified
cryptographically as usual. A non-strict *intermediate* is used only if `index.json` pins exactly that file (path and
SHA-256) as a lenient intermediate AND its signature verifies over its original to-be-signed bytes with a configured
anchor that is byte-for-byte its issuer (same algorithm inside and outside the TBS, BasicConstraints cA=TRUE; validity
checked per chain). Today that covers Intel's `OnDie_CA_CSME_Intermediate.cer` (the only issuer of the Tiger Lake,
Emmitsburg and Mule Creek Canyon On-Die issuing CAs) and six STMicro intermediates that also have strict twins
(review FF3-2, `tgos.tpm.ekcert.TrustStore.verify_lenient`). Any other non-strict intermediate, and every non-strict
certificate a TPM supplies in its EK chain, is ignored and never trusted; chains that need it fail closed. The *endorsement
certificate itself* may have one of three known defects since version 0.9 ([D-465](../../docs/decisions.md#d-465)): a name in another order (Nuvoton),
"critical: no" in writing (Intel) and times without seconds (AMD).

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
`tools/tpm_roots.py` would drop one. (`tools/tpm_roots.py` keeps the anchors that have their own `source`.)

Since 0.1.9 (UNIT; [D-105](../../docs/decisions.md#d-105)) a CA that carries DICE evidence and whose EKU does not
name `tcg-kp-EKCertificate`, also one with no EKU, issues EK certificates only in a chain that ends at Intel's On-Die CA
or Intel's DICE SubCA (there with a warning). A certificate that a TPM sends is ignored with a warning if its key is not
RSA with the exponent 65537 and at most 4096 bits, or EC on P-256, P-384 or P-521.

**What the stored set does not cover.**
- The 42 AMD fTPM intermediates in `intermediates/amd` name the issuer `CN=AMDTPM`. Since 0.1.9 their paths
  reach the two AMD roots above ([KI-68](../../docs/known-issues.md)), in copied paths and, for the issuer `TPMINTRM`, with one genuine
  certificate. The RSA root expires on 2039-10-23 and the ECC root on 2041-01-01, while the
  42 intermediates run to 2042-2049: after those dates these paths stop reaching an anchor unless AMD publishes renewed roots.
- `intermediates/` holds `IFX_TPM_EK_Intermediate_CA_01`, which expired on 2025-10-20 (`_CA_02` expires on 2026-12-21; it chains to the valid anchor `IFX_TPM_EK_Root_CA`). A
  certificate it issued while it was valid passes with a warning (D-043); one dated after it expired is refused, so the
  stored chain check's copied path (dated yesterday) is still refused. The anchor `IFX_TPM_RootCert_008` expired on
  2018-11-20 and is still refused.
- The DICE hierarchy is anchored at both Intel's DICE SubCA and DCP's global root `DCP_DICE_Global_RootCA.cer`. Removing the
  root, so that only Intel's SubCA anchors it, would change no stored path but would refuse other DCP licensees' TPMs, and
  the next `tools/tpm_roots.py import-trustedtpm` would bring the root back; not done ([D-042](../../docs/decisions.md#d-042)).
- Of the 439 stored certificates (54 anchors, 377 intermediates, 8 in the test vectors), all critical extensions are on the
  known list, and the 224 CA certificates that carry an EKU all name the EK purpose. Genuine certificates that
  their owners published reach the stored roots with these checks (E-910, UNIT): of an AMD fTPM, an Intel PTT, two Infineon models
  (SLB 9665, SLB 9670) and two STMicro models (ST33HTPHAHB4, ST33HTPHAHD4). No genuine certificate of a Nuvoton TPM 2.0 was found; their paths pass in copies only.
- AMD's Pluton factory CAs (`DFID0001`, `008A0F00`, `00A60F11`) are not issued by a stored root, so such a TPM has no path.
