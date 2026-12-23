# Final review of TGOS 0.1.8, part A (attestation, policy, verifier, status readers)

Reviewer: an independent reviewer who wrote none of this code. Tree: `3e08846`, in a private worktree (`/tmp/review-A`). Range:
`git diff 335cd30 3e08846`, this part only: `src/tgos/tpm/`, `src/tgos/policy/`, `src/tgos/verifier/`, `src/tgos/evidence.py`,
`src/tgos/eventlog/`, `src/tgos/agent/`, `src/tgos/cli.py`, `src/tgos/status/` (new: `tpminfo.py`, `ekroca.py`,
`boardinfo.py`) and `data/tpm-roots/README.md`. We read the whole diff of these files and the records behind it (D-040 to
D-043, D-066, KI-90, the audit's reviews). We ran the whole unit suite, the audit's test files, and six small scripts of our own
(in `/tmp/review-A-scratch`, outside the repository). The repository was not changed. Nothing ran on real hardware or in a VM:
every result here is **UNIT** or **THEORETICAL**.

## Verdict

**Ready**, for this part. We found no critical, high or medium fault in the code. We found three low ones (A-1 to A-3): two are
records that no longer say what is true, one is a strict parse that may refuse a real EK certificate (THEORETICAL).

**One condition before the tag, not new, but not a formality.** No real TPM has yet been accepted by 0.1.8's verifier. The only
PHYSICAL run of 0.1.8's EK rules (E-140, candidate 2) refused the development PC's Intel PTT (KI-90). The fix (D-066) is UNIT
only, on certificates rebuilt from a table of the real chain. E-140's walk stopped at the first CA from the TPM (the PTT CA). So
the Kernel CA, the ROM CA and the stored `ODCA 2 CSME P_MTP PCH 00003145 Issuing CA` have never been judged by the new rules on
their real bytes: unknown critical extensions, keyUsage encoding, path length with three TPM CAs below, and D-043's dates. The
table in `evidence/fixes/ki90/README.md` records basicConstraints, keyUsage and EKU, not which extensions are critical. The
PHYSICAL re-check with a candidate that has the fix (roadmap, task text at `docs/roadmap.md:45`; KI-90's record, "step one
before a tag") must give `met` with `hardware_trust: physical` before 0.1.8 is tagged. If it does not, the release ships a
verifier that refuses the one real PC it was ever tried on.

## Findings

### A-1 (low): the trust store's README states EKU chaining without the KI-90 exception

- **Where:** `data/tpm-roots/README.md:41` and `:58`.
- **Problem:** the README says "An intermediate that has an EKU must name `tcg-kp-EKCertificate` (`2.23.133.8.1`) or
  `anyExtendedKeyUsage`". Since D-066 that is not the rule: `2.23.133.8.12` also counts, but only in a chain that ends at a key
  in `INTEL_ON_DIE_ANCHOR_KEYS` (`src/tgos/tpm/ekcert.py:71`, check at `:945`). The README does not mention D-066, KI-90 or the
  table. It also does not say that the table is tied to three files in `physical/intel/`. The test that guards the table,
  `tests/test_audit_ekcert.py:1116` (`test_ki90_the_pinned_on_die_keys_are_those_of_the_stored_intel_anchors`), lists the three
  file names by hand. So a `tools/tpm_roots.py import-trustedtpm` refresh that adds a new Intel On-Die anchor (an `ODCA CA3`)
  passes every test, and every PTT behind it gets `not_met`. This fails closed, as D-066 accepts, but the person who refreshes the
  store is not told.
- **Proof:** `grep -n "8\.12\|D-066\|KI-90" data/tpm-roots/README.md` prints nothing. The stored On-Die anchors are recognisable
  by name: their subjects are `OU=OnDie CA Root Cert Signing`, `OU=ODCA CA2 CSME Intermediate CA`, `OU=ODCA CA2 OSSE
  Intermediate CA` (our survey `/tmp/review-A-scratch/pathlen_survey.py`).
- **Fix:** add one sentence to the README's "What the verifier checks" paragraph: "Exception (D-066, KI-90): `2.23.133.8.12`,
  the purpose of Intel's on-die PTT CAs, counts only in a chain that ends at a key of `INTEL_ON_DIE_ANCHOR_KEYS`
  (`src/tgos/tpm/ekcert.py`); a new Intel On-Die anchor needs its key added there, with a test." In the test, also derive the
  set from the store (every anchor under `physical/intel` whose subject OU starts with `OnDie CA` or `ODCA CA`) and assert it
  equals the table, so a refresh that adds one fails the test.

### A-2 (low): three records still say the PHYSICAL re-check of the EK rules is only "needed"

- **Where:** `docs/status.md:60-61` and `:113`; `docs/security-invariants.md:290` (INV-08, Level). These files are outside the
  list given for this review, but they describe this part.
- **Problem:** all three say that 0.1.8's EK rules "need a PHYSICAL re-check on that PC". The re-check ran (E-140): candidate 2
  refused the PC (KI-90), and the fix (E-141, D-066) is UNIT only. `docs/known-issues.md:41` (KI-90) and `DEVELOPMENT.md` (E-140,
  E-141) have it; the status table does not. CLAUDE.md asks that status.md is updated when a fact about the current state changes.
  A reader of status.md would not know that the only PHYSICAL result of 0.1.8's verifier is a refusal.
- **Proof:** `grep -n "need a PHYSICAL re-check on that PC" docs/security-invariants.md docs/status.md` finds the lines;
  `grep -n "KI-90\|E-140" docs/status.md` finds nothing.
- **Fix:** in those three places write, for example: "E-140 ran it: candidate 2 refused the PC's chain (KI-90). Fixed at UNIT
  level (D-066); the PHYSICAL re-check with the fix is open."

### A-3 (low, THEORETICAL): a leaf keyUsage with a set "unused" bit is refused, although it cannot hide `keyCertSign`

- **Where:** `src/tgos/tpm/ekcert.py` `_key_usage()` (the `ValueError("keyUsage sets a bit its encoding marks as unused")`),
  reached for the EK certificate through `_ca_constraints()` in `_leaf_profile_problems()`.
- **Problem:** in 0.1.7 the leaf's keyUsage was never read for a non-strict certificate. In 0.1.8 a keyUsage whose BIT STRING
  has a non-zero unused-bits count with a bit set in that unused region makes the whole leaf "extensions unreadable", so TPM-1
  fails and the verdict is `not_met`. Example: `03 02 07 20` (keyEncipherment, but the count says 7 unused bits). That encoding is
  not DER, but EK certificates are already known to be non-strict (Intel's encoded `cA=FALSE` is why the raw reader exists). No
  real EK leaf is stored, so whether any vendor writes this is not known. Refusing gains nothing: the check only asks whether
  bit 5 or 6 is set.
- **Proof (UNIT; that a real vendor writes it: THEORETICAL):** a test EK certificate (EKU `2.23.133.8.1`, Infineon's maker id,
  the TPM's EK, signed by a test anchor classed `physical`), once with keyUsage `03 02 05 20` and once with `03 02 07 20`, through
  `validate_ek_certificate`:

  ```
  leaf keyUsage 03020520: ok=True trust=physical problems=[]
  leaf keyUsage 03020720: ok=False trust=untrusted problems=['EK certificate extensions unreadable: keyUsage sets a bit its encoding marks as unused']
  ```
- **Fix:** for the leaf, read every bit that is set, also in the unused region, as set (fail-safe for keyCertSign and cRLSign),
  and keep the strict reading for intermediates, where the 401 stored values all pass. Or leave it and record it in KI-62 as a
  possible false refusal.

## What I tried that found no fault

- **Relabelled PCR 7 events (SB-1, INV-06).** `/tmp/review-A-scratch/relabel_fuzz.py`, through the real `Verifier.appraise` on
  the genuine `fc45-generic` vector (`met_on_virtual_tpm` as the honest baseline). (1) Every genuine PCR 7 event relabelled to each
  of the 37 other event types and one unknown type: 333 logs, all `not_met`. (2) A boot whose shim logged one extra, unknown
  `MokListRT` authority, with the TPM's PCRs and IMA's `boot_aggregate` of that real boot, uploaded under each of 38 labels: all
  `not_met` (SB-2 and K-1 fail; `EV_NO_ACTION` fails MB-1). Output: `/tmp/review-A-scratch/relabel_fuzz.txt`.
- **KI-90 walk (ekcert.py).** The exception in `_issuer_problems()` and the check after the walk read the same EKU, for strict and
  pinned non-strict CAs. Every exit that sets a trust also sets `final_anchor`, the lenient branch included. A CA restricted to
  `8.12` under any other anchor is refused; the leaf still needs `2.23.133.8.1`. The anchors are matched by public key, so a
  virtual anchor with Intel's key only gives `virtual`. Stored data: the 19 ODCA and 5 first-generation On-Die issuing CAs have no
  `pathLenConstraint`, so three TPM CAs below them fit; only `IFX_TPM_RootCert_008` (expired 2018, known) and
  `IFX_TPM_EK_Root_CA` (2030-10-24) of the 52 anchors expire before 2031 (`anchor_expiry.py`).
- **Commands that `tgos status` sends to the TPM (rule 5).** A fake Infineon TPM recorded them (`tpm_commands.py`):
  `GetCapability` (twice), `NV_ReadPublic 0x01C00002`, `NV_Read 0x01C00002` with the password handle `TPM_RS_PW` and an empty
  password. All are reads; no object, session or handle is created. `NV_Read` runs only if the index has `TPMA_NV_AUTHREAD` and
  `TPMA_NV_NO_DA`, so a refused read cannot count towards a lockout. `ekroca` runs only for a separate Infineon chip, never on the
  development PC's Intel PTT. The certificate is not stored or printed, and error texts carry no certificate bytes. `boardinfo` reads only
  `/sys` files (board maker and model, BIOS version and date, PCI ids, 64 bytes of DMAR/IVRS); no serial, UUID or asset tag. The
  results go to `/run/tgos/status.json` (0644). Nothing is sent, and none of it identifies one PC.
- **Verdict and exit codes.** `tpminfo` and `boardinfo` are read after the verdict and never change it (`cli.py:99-100`). Both
  catch every exception. `cmd_attest` now maps any exception to exit 2, never 1. `eac_v2_verdict` is an allowlist (`pass`, `warn`,
  `n/a`).
- **Strict JSON and base64 (evidence.py).** A property check: every `b64encode` output of 0 to 299 bytes is accepted (1,500
  tries), and no non-canonical mutation of one character is accepted. A key twice, `1e999`, `NaN`, a lone surrogate and nesting
  100,000 deep are refused with a `ValueError`.
- **Verifier input.** Certificate size limits are checked before parsing. Sent to the real HTTP handler, a session request with
  `ek_chain: [null]`, `ek_chain: [7]`, `ek_certificate: 5` or a non-ASCII `ek_certificate` got a 400 each time, and the server
  went on answering. `canonical(body)` now runs before the session is used up.
  The quote's bank check refuses non-SHA-256 banks before `_consume`. `first_matching_pcr_value` gives the same index as the old
  loop, and `verify_quote` recomputes the full digest afterwards. The walk's worst CPU cost (0.52 s) was measured by the audit's
  reviewer; we did not repeat it.
- **User-visible texts.** We checked AMD's PA-420 page: it names `3.*.0.*` as affected and `3.*.2.*` and `6.*` as fixed, as
  `tpminfo` says. The ROCA figures (140.8 CPU-years, 20,000 to 40,000 USD) and faulTPM's (2 to 3 hours, under 200 USD) match the
  papers as we remember them. The faulTPM note marks its conclusion as TGOS's own, untested. No text tells anyone how to deceive
  an anti-cheat. A two-digit BIOS year reads as 19YY and is then refused below 1980, so it gives "date not given", not a false
  warning.
- **Tests run.** Whole suite: 3,382 passed, 19 skipped, 1 failed
  (`tests/test_everyday_tweaks.py::test_a_file_that_cannot_be_removed_is_an_error_not_a_success`: the user `nobody` cannot read
  this container's virtualenv, so it is an environment fault and outside this part). The audit's and the firmware-flaw test files
  (`test_audit_ekcert`, `test_audit_verifier`, `test_audit_policy`, `test_audit_cmdline`, `test_ekcert_intel_odca`,
  `test_firmware_flaws`): 721 passed. `evidence/audit-2026-12-15/review/ekcert/`: 16 passed, 2 failed, as its README says.

## What I did not review

- `image/`, the dashboard (`src/tgos/dashboard/`), `src/tgos/games.py`, `tools/` (including the Windows pre-check that imports
  `tpminfo`), `packaging/` (for example whether `tgos-status.service` allows `/dev/tpmrm0`): the other reviewer's part.
- The ports of systemd, dracut and kmod in `cmdline.py` (D-040) against their sources. Two review rounds did that. We checked
  only that the new K-6 code adds findings and never removes one (`k6_findings`), and that its loops are linear.
- The Secure Boot policy changes (SB-2 roles, SB-3 vendor_db, RP-1) against real firmware other than the recorded logs. E-140
  shows them passing on the development PC's 0.1.7 boot. A firmware that measures a PCR 7 configuration variable outside
  `PCR7_CONFIGURATION`, or that verifies a driver with a Microsoft CA after shim started, would fail SB-2 (THEORETICAL; none
  is recorded).
- Real EK chains of AMD fTPM, Infineon, Nuvoton, STMicro and Pluton under the new rules: none is stored or seen (KI-68).
- The Activision, ST and Linux kernel sources behind the other firmware notes; we fetched only AMD's PA-420.
- A long fuzzing run, timing on the verifier, and anything that needs a TPM, a VM or the lab.
