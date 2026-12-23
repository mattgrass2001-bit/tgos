# E-473: TGOS's evidence as tpm2-tools' files, and a check of them without TGOS's code

Record of E-473 and [D-218](../../../docs/decisions.md#d-218), 2026-12-22. Level: **UNIT**. Everything here ran in a cloud
container (Ubuntu 24.04.5, Python 3.13.18, tpm2-tools 5.6 and swtpm 0.7.3 from Ubuntu's packages, OpenSSL 3.0.13), on `dev`
after E-470. No lab VM, no real PC and no real firmware log apart from the lab vectors in `tests/vectors` (made in lab VMs
with swtpm, so VIRTUAL by origin).

## What was built

- `tools/evidence-files.py BUNDLE.json FOLDER` writes a `tgos-evidence/1` bundle as the files that tpm2-tools reads and
  writes: `ak.pub` and `ek.pub` (TPM2B_PUBLIC), `quote.msg` (TPMS_ATTEST), `quote.sig` (TPMT_SIGNATURE), `quote.pcrs` (the
  layout of `tpm2_quote -o`), `eventlog.bin`, `ima.bin`, the EK certificate as `ek.der` and `ek.pem`, `pcr11.json`,
  `uefi/*.bin`, `attester.json`, `SHA256SUMS` and `README.txt`. It reads the bundle as the verifier does
  (`Evidence.from_json`), refuses what the agent never sends (another PCR selection, a missing or short PCR value, an
  unknown UEFI variable name, a key without its size), and never writes into a folder that is there.
- `tools/check-evidence-files.py FOLDER (--nonce HEX | --nonce-unknown) [--ek-roots PEM] [--ek-intermediates PEM]` checks
  such a folder with `tpm2_checkquote`, `tpm2_eventlog`, `tpm2_print` and `openssl`, and imports no code of TGOS. What it
  computes itself is small and in the file: the TPMS_ATTEST fields it compares, the qualified name, the replay of IMA's
  list and of PCR 11's records. Its lines are listed in D-218; its last line says what the files cannot show.

## Findings

1. **`tpm2_eventlog` refused every firmware log that the agent sends since D-181** (PR 224, on `dev`, unreleased). The
   agent sent a withheld event with empty data. tpm2-tools 5.6 stops at the first boot variable event without the header
   of UEFI_VARIABLE_DATA ("size is insufficient for UEFI variable data"), and equally at an empty firmware blob, image
   load event or H-CRTM event. It reads an empty EV_EFI_VARIABLE_BOOT2, GPT event (with a warning), handoff table,
   platform config flags and event tag. TGOS's own verifier read both. Fixed in `src/tgos/eventlog/tcg.py`: a withheld
   event keeps the smallest data of its type that tpm2-tools reads (`WITHHELD_DATA`), all zeros, or the fixed text
   `HCRTM`. `test_tpm2_tools_reads_the_sent_log_whatever_event_was_withheld` tries every event type that D-181 may
   withhold, in PCR 1 and 5.
2. **`tpm2_checkquote` before tpm2-tools 5.7 takes the PCR numbers from `quote.pcrs`, not from the signed quote**
   ([CVE-2024-29039](https://nvd.nist.gov/vuln/detail/CVE-2024-29039)). The review showed it with swtpm (RE-1): a PC
   whose PCR 4 is wrong extends the good log's PCR 4 into PCR 16, quotes PCR 16 in PCR 4's place, and labels it PCR 4. A
   genuine TPM signs, and the first version of the checker said PASS for the firmware log. The checker now reads the
   signed selection itself and needs the one selection TGOS's agent quotes (sha256, PCRs 0-15), and the folder's README
   says how to check it by hand. TGOS's own verifier labels PCR values by the signed selection (`tpm/quote.py`).

## Results

- `tests/test_evidence_files.py` (160 tests) and `tests/test_firmware_log_privacy.py` (120): all 280 pass.
- On the old `tcg.py` (origin/dev's, the rest as now) 93 of the 280 fail: 85 of the new file, which cannot read the sent
  log, and the 8 privacy tests that name the placeholders ([old-tcg-new-tests.txt](old-tcg-new-tests.txt)).
- The eight lab vectors pass every check, apart from PCR 11 of `fc45-uki`: its stub and systemd extended PCR 11 and the
  vector has no records of them, so the checker fails it, as it should. The bundle of the real agent against a software
  TPM (`tests/softpc.py`) passes every check with the software TPM maker's roots. OpenSSL and TGOS's own EK check
  (`tpm/ekcert.py`) agree on the chain of every vector's EK certificate.
- A changed signature, nonce, PCR value, firmware log digest, IMA entry, attestation key, EK, EK certificate or PCR 11
  record fails at the line that names it.
- The review's findings as tests, run on the checker before the fix (commit `51111ded`):
  [review-tests-on-51111ded.txt](review-tests-on-51111ded.txt). 26 of the 29 selected tests fail there; among the 3 that
  pass are the honest quote of the changed PC (it fails the firmware log on both versions) and the file over the size
  limit (refused on both, but read whole before).
- Planted faults: [planted-faults-run1.txt](planted-faults-run1.txt) (31 of 45, before the tests for what it missed),
  run 2 (43 of 44, on the reviewed commit), [planted-faults-run3.txt](planted-faults-run3.txt) (56 of 59, on the fixed
  checker; the test of the relabelled quote was too weak, and two checks gave one message), and the final run,
  [planted-faults.txt](planted-faults.txt): **60 of 60 caught**. The faults are in
  [tools/planted_faults.py](tools/planted_faults.py), with the ones left out as equivalent and why.

## Review

An independent review ("review this change", Sonnet, 2026-12-22) of commit `51111ded`: [review.md](review.md). Every
finding was taken:

| Finding | What was done |
|---|---|
| RE-1 blocker: the signed PCR selection was never checked (CVE-2024-29039) | The checker parses `quote.msg` itself, needs the selection sha256:0-15, compares magic, type, signer and extraData with `tpm2_print`'s reading, and hashes the printed PCR values against the signed digest. Test: a genuine software TPM's quote of PCR 16 labelled as PCR 4 fails, the honest quote of the same PC passes the quote and fails the firmware log |
| RE-2 blocker: `-q`'s value is read as a file first, and the programs ran in the evidence folder | The programs run on copies in a new private folder, and the checker compares extraData with the nonce itself. Test: a file named like the new nonce that holds the old one |
| RE-3 blocker: the system's CA directory and store were trusted besides `--ek-roots` | `openssl verify -no-CApath -no-CAstore -CAfile ROOTS`. Test: a certificate for the EK's key from a CA in `SSL_CERT_DIR` |
| RE-4: missing parts exited 0 | openssl is required (exit 2 without it); with roots but no certificate, without `ima.bin`, without `SHA256SUMS` or with a file it does not list: FAIL. `ek.der` and `ek.pem` must be the same certificate. PCR 11 without records passes only when PCR 11 was never extended |
| RE-5: IMA passed in part | An entry for another PCR fails; a quoted PCR 10 of zeros (no entry bound) fails |
| RE-6: PASS lines claimed too much | "its public area claims a restricted signing key made in a TPM", "the quote names the attestation key as a child of the EK"; the last line says that a software key under a real EK's name passes every line |
| RE-7: records | This record; the counts above; D-218 and protocol §13 say that event data is not checked against digests |
| RE-8: unbounded reads, links followed | Each file is read once through a file descriptor without following links, and must be a plain file under its limit (64 MiB, IMA 256 MiB). Tests: a link, a FIFO, a sparse 300 MiB file |
| RE-9: weak tests | PCR 11 records with words pass, the real agent's PCR 11 must PASS, tests for RE-1 to RE-8 above |

## Not shown

- No vendor, Keylime or Microsoft Azure Attestation has read the files.
- The files cannot show that a TPM made the quote. A software key that signs a quote of its own making under a real EK's
  name passes every check, also with the right roots. Only a credential activation in the verifier's own session
  (protocol §4) ties the attestation key to the EK's TPM.
- The data of each firmware event is not checked against its digest; PCRs 12, 13 and 15 are not checked.
- Only RSA endorsement keys are compared with their certificate (TGOS's agent makes an RSA EK).
- tpm2-tools 5.7 and later were not run here (CI installs its image's version). Later the same day the checker ran in a lab VM with 5.8 (VIRTUAL, [E-475](../../posture/e475/README.md)). The checker does not rely on the
  difference: it reads the selection itself.
- Not seen on a real PC's firmware log or with a real TPM's quote.

## Files

- [review.md](review.md): the review.
- [review-tests-on-51111ded.txt](review-tests-on-51111ded.txt), [old-tcg-new-tests.txt](old-tcg-new-tests.txt),
  [old-code-new-tests.txt](old-code-new-tests.txt) (the first version of the tests on the old `tcg.py`: 88 of 242 failed).
- [planted-faults-run1.txt](planted-faults-run1.txt), [planted-faults-run3.txt](planted-faults-run3.txt),
  [planted-faults.txt](planted-faults.txt),
  [tools/planted_faults.py](tools/planted_faults.py) (`python3 evidence/attestation/e473/tools/planted_faults.py . [WORD ...]`
  from the repository's root; it puts every file back).
