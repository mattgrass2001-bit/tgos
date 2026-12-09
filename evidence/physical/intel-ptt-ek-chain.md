# Physical TPM evidence: Intel PTT EK certificate provenance (2026-12-02)

**Scope — read carefully.** This validates one link of the attestation design on *physical* hardware: that the TGOS
verifier (`src/tgos/tpm/ekcert.py`) establishes the provenance of a genuine TPM's endorsement key through the
manufacturer PKI. It is **not** a physical-hardware platform attestation of TGOS: the development PC boots Windows,
so Linux measured boot, PCR quotes and Protected Gaming Mode on physical hardware remain untested (see
`DEVELOPMENT.md`, open tasks). Virtual-TPM results elsewhere in `evidence/` are labelled virtual.

## Platform
- Development host: Intel Core Ultra 7 270K Plus, Gigabyte Z890 board, Intel PTT (firmware TPM).
- `Get-Tpm`: ManufacturerIdTxt `INTC`, firmware `700.19.1005.2175`, TPM ready.

## Method (read-only)
1. `Get-TpmEndorsementKeyInfo -HashAlgorithm Sha256` (elevated): EK certificate + EK public key.
2. Python over Windows TPM Base Services (`tbs.dll`) issuing only `TPM2_GetCapability`, `TPM2_NV_ReadPublic`,
   `TPM2_NV_Read` (index auth, empty password): NV indices `0x01C00002` (RSA-2048 EK cert, 911 B),
   `0x01C0000A` (ECC P-256 EK cert), `0x01C00016` (ECC EK cert, high range), and the TCG EK chain indices
   `0x01C00100`/`0x01C00101` (2048 + 123 B = 3 concatenated DER certificates). Nothing was written to the TPM.
3. Followed Authority-Information-Access URLs from the on-die ROM CA to Intel's PKI (`tsci.intel.com/content/OnDieCA/certs/…`).
4. Second, independent source: Microsoft's TPM trust package `TrustedTpm.cab`
   (https://go.microsoft.com/fwlink/?linkid=2097925), SHA-256 `df1693d826ba89967f3cbf96d6b3fdcf6ff25c2f802032355b636bb93fa4a96b`,
   Authenticode **Valid** (signer *Microsoft Corporation*, issuer *Microsoft Code Signing PCA 2024*, timestamped),
   package dated 17-Nov-2026. Intel's root, CA2 intermediate and 00003145 issuing CA are **byte-identical** in both sources.
5. Validated with the shipping verifier code; raw output: [intel-ptt-ek-chain-run.txt](intel-ptt-ek-chain-run.txt).

## Results
| Certificate | Result |
|---|---|
| RSA-2048 EK (NV 0x01C00002) | `ok=True`, `trust=physical`, key matches the TPM's EK |
| ECC P-256 EK (NV 0x01C0000A) | `ok=True`, `trust=physical`, key matches |
| ECC EK, high range (NV 0x01C00016) | `ok=True`, `trust=physical`, key matches |

Chain (all signatures verified): EK → *ODCA 2 CSME MTP PCH SVN 01 PTT CA* (on-die, from TPM NV) → *SVN 01 Kernel CA*
(on-die) → *ODCA 2 CSME MTP PCH ROM CA* (on-die) → *ODCA 2 CSME P_MTP PCH 00003145 Issuing CA* (Intel PKI) →
*ODCA CA2 CSME Intermediate CA* (anchor in Microsoft's set; itself issued by *OnDie CA Root Cert Signing*,
SHA-256 `beb40bb7…fc24`). TCG attributes: manufacturer `id:494E5443` (INTC), model `MTP`, version `id:02BC0013`.

Negative controls (all rejected): empty trust store → `untrusted`; lab (virtual) CA only → `untrusted`; the genuine
Intel certificate presented with a different key → key mismatch; on-die ROM CA withheld → no path to an anchor.

## Engineering findings (fixed)
1. **On-Die-CA chains live in the TPM.** Intel PTT's per-chip issuing CAs are not published; they are stored in the
   TCG chain NV indices. The agent now sends them as `ek_chain`; the verifier treats them as *untrusted* path
   material that must still end at a configured anchor with every signature verified.
2. **Real TPM PKI is not strict DER.** Intel's OnDie root (and many Nuvoton roots) encode `ecdsa-with-SHA384` with
   NULL parameters; Intel's EK certificates encode `BasicConstraints cA=FALSE` (a DER-forbidden DEFAULT).
   pyca/cryptography rejects both. TGOS now (a) accepts non-strict *anchors* by extracting only subject, key and
   validity (anchors are trusted by pinning, never by self-signature), and (b) reads SAN/EKU/BasicConstraints
   from the signed TBS bytes when strict extension parsing fails, with a warning in the result. Signatures are
   always verified over the original bytes. Seven intermediates in Microsoft's set still cannot be used
   (non-strict, not anchors): chains through them fail closed.

## Privacy
EK certificates and on-die CA certificates are unique to one chip, so they identify a machine. They were kept
in the session scratch area and are **not** stored in this repository; only Intel's shared PKI certificates are
(`data/tpm-roots`). The verifier never sends EK data anywhere.
