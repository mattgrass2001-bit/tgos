# Can TGOS take systemd's signed TPM reports as input? (E-233)

**Status:** read, not tried (THEORETICAL). Decision: [D-116](../docs/decisions.md#d-116), not now. Written 2026-12-16 from
systemd's v262 manual pages and source.

## The question

systemd 262 can sign a "system report" with the TPM (`systemd-report generate --sign=...`, backend
`systemd-report-sign-tpm2`). The survey of related projects (PR 127) asked whether TGOS should accept such a report as an
input format before it extends its own evidence format.

## What systemd 262 does

Sources: `man systemd-report`, `man systemd-report-sign-tpm2`
([262](https://www.freedesktop.org/software/systemd/man/262/systemd-report-sign-tpm2.html)), and the v262 source files
`src/report/report-sign-tpm2.c`, `src/shared/tpm2-report.c`, `src/shared/tpm2-util.c` and `src/fundamental/tpm2-pcr.h`.

1. **Experimental.** The manual marks `systemd-report` experimental. Signing arrived in 262. `--nonce=` arrived in 263. The
   base of TGOS 0.1.8 has systemd 262.1, so it has no nonce option.
2. **What is signed.** Each signature is made inside one exclusive audit session:
   - a PCR quote;
   - one `TPM2_NV_Certify` per systemd NvPCR;
   - last, `TPM2_GetSessionAuditDigest`, whose qualifying data is the digest of the report.

   The session must still be exclusive at the end, so the parts are one snapshot. The quote's own qualifying data is
   empty (`tpm2_quote(..., qualifying_data=NULL, ...)` in `tpm2-report.c`).
3. **Which PCRs.** The set is fixed: PCRs 0, 1, 2, 3, 4, 5, 7, 9, 11, 12, 13, 14 and 15
   (`pcr_mask` in `report-sign-tpm2.c`). PCR 6 is left out. PCR 10 (IMA) is left out because its log is not included.
   PCR 8 is not in the mask either.
4. **The event log** comes from systemd-pcrlock (`io.systemd.PCRLock.ReadEventLog`).
5. **The signing key.** It is an ordinary restricted signing key, created on first use under the EK
   (`generate_key`). If the TPM has no persistent EK, systemd creates one and makes it persistent at the EK handle
   (`tpm2_get_or_create_ek`, `tpm2_persist_handle`). An optional "voucher" file is attached as proof that the key is
   genuine. Its format is open. Nothing in the report binds the key to the EK certificate.
6. **No verifier.** There is no `verify` command and no documented way to check a report.

## How that fits TGOS's verifier

| TGOS rule | systemd 262 report |
|---|---|
| The quote's nonce binds the session, the secret only the certified TPM recovers, and the relying party's challenge ([INV-07](../docs/security-invariants.md#inv-07)) | No nonce in 262. The report digest is fresh only if the report is, and 262 has no option to put a challenge in it. A report can be replayed. |
| PCRs 0 to 9 and 14 are bound by replaying the firmware log; PCR 10 through the IMA list (`REQUIRED_BOUND_PCRS`, INV-07) | PCRs 6, 8 and 10 are not quoted. PCR 8 holds GRUB's command lines (K-6), and PCR 10 holds the IMA seal. |
| The attestation key is bound to the EK by credential activation, then the EK certificate is checked (TPM-1) | The key's tie to the EK is an unverified voucher. |
| Never create persistent TPM handles on the development PC ([CONTRIBUTING.md](../CONTRIBUTING.md), rule 5) | The first signature may make the EK persistent. |

So a 262 report cannot give `met` under TGOS's rules. It is not a smaller version of TGOS's evidence. It lacks the
freshness and the key binding on which every other check rests.

## What would be worth taking later

- **NvPCR certification.** systemd's NvPCRs (for example the login NvPCR) are certified with `TPM2_NV_Certify`. TGOS's
  quote does not cover NV indices at all.
- **The exclusive audit session.** Everything signed is one snapshot of the TPM. TGOS's agent reads the IMA list after
  the quote and binds it by replay instead.
- **A common format.** If systemd's report becomes the usual way Linux PCs present TPM evidence, a vendor may prefer it
  to TGOS's own format.

A path that keeps TGOS's rules needs systemd 263 or later in the base. First, TGOS's own credential activation proves
that the systemd key is in the same TPM as the EK, and TGOS's verifier issues that proof as the voucher. Then the agent
asks for a report with `--nonce` set to TGOS's nonce. The report would add NvPCR evidence next to TGOS's quote, not replace
it. Before anyone builds that, a lab VM case should check that systemd's key creation does not touch persistent handles
when an EK is already persistent. That check is for a VM, never for the development PC.

## Not shown

Nothing here was run: no report was generated or checked anywhere. The facts are from the source at tag v262 and the
manual pages named above.
