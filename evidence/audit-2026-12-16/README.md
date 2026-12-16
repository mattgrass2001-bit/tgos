# Third audit of the verdict code (2026-12-16)

The [first audit](../audit-2026-12-15/README.md) looked at `dev` at `37794b8`. Since then about 3,000 lines that the
verdict depends on were added: K-10 (the kernel and initrd of a published release, [D-106](../../docs/decisions.md#d-106)),
the firmware-log gap rule ([D-107](../../docs/decisions.md#d-107)), Microsoft's dbx list in K-1
([D-078](../../docs/decisions.md#d-078)), DICE layer CAs ([D-105](../../docs/decisions.md#d-105)), the revocation list
([D-119](../../docs/decisions.md#d-119)), ROCA keys ([D-118](../../docs/decisions.md#d-118)), RSA-only attestation keys
([D-120](../../docs/decisions.md#d-120)), K-11 ([D-121](../../docs/decisions.md#d-121)) and the credential import rule
([D-122](../../docs/decisions.md#d-122)). Each had its own review; none had been attacked as a whole. Two independent
auditors attacked `dev` at `cd9ac0a` (E-245), each with one part:

- **Part A**, the TPM side and the protocol (EK chains, quotes, the verifier's sessions and signed results):
  [findings](part-a/findings.md), [proof tests](part-a/proof-tests/), on `cd9ac0a` 4 failed and 4 passed (the controls;
  [output](part-a/proof-tests-on-cd9ac0a.txt)).
- **Part B**, the measured-boot policy (event logs, K-1, K-6, K-10, K-11, MB-1, MB-2, SB-x, PM-2):
  [findings](part-b/findings.md), [proof tests](part-b/proof-tests/), on `cd9ac0a` 4 failed and 4 passed (the controls;
  [output](part-b/proof-tests-on-cd9ac0a.txt)).

Everything here is **UNIT**: a cloud container without a TPM, a VM or the lab. The verifier's code ran; the TPM's key
operations were simulated. What GRUB, firmware and the kernel do is read from their source or from memory and marked
THEORETICAL. The proof tests are kept as they ran; they name the auditors' working copy (`/tmp/wt-audit3`).

## Findings

Severity as in the first audit: **critical** gives a false `met` or `met_on_virtual_tpm`; **high** makes a check pass that
should fail, or stops the verifier for everyone; **medium** and **low** change no verdict.

| Id | Severity | Where | What | State |
|---|---|---|---|---|
| B-1 | high (a false `met`, THEORETICAL on GRUB's side) | `src/tgos/policy/measured.py` `_initrd_files` | K-10 read `initrd newc:x:<published initrd>` as the published file. A GRUB with `newc:` support gives the kernel an archive holding one file `x`; Fedora's x86_64 EFI GRUB, the one TGOS starts, takes the word as a file name and fails. | Fixed (UNIT), [record](../fixes/k10-initrd-command/README.md); [KI-147](../../docs/known-issues.md) |
| B-2 | high (a false `met`, THEORETICAL on GRUB's side) | `measured.py` `_initrd_files` | K-10 dropped `initrd` arguments that start with `-` (and empty ones). GRUB opens every argument; with `initrd <published> -x` it measures the published file, fails on `-x`, and the kernel starts without an initrd. | Fixed (UNIT), same record |
| B-3 | high (a false `met` with a renamed PCR 9 label, THEORETICAL on GRUB's side) | `measured.py`, `bootfiles.py` | Found while fixing B-1 and B-2: a failing `initrd`, then `cat <published>`; K-10 counted only the last `initrd` command. | Fixed (UNIT), same record |
| A-1 | medium (a ban can be evaded; no verdict changes) | `src/tgos/verifier/service.py` `ek_pseudonym` | One TPM gets one pseudonym per certified EK, not one in total. The development PC's Intel PTT has three certified EKs (RSA 2048, ECC P-256, ECC P-384; [chain](../physical/intel-ptt-ek-chain.md)), so its owner can present three unrelated identities. [attestation-protocol.md](../../docs/attestation-protocol.md) says "One TPM therefore has one pseudonym". | Fixed (UNIT), [record](../fixes/tpm-identity/README.md); [KI-148](../../docs/known-issues.md) |
| A-2 | low (CPU; the verifier keeps serving) | `service.py`, `src/tgos/tpm/ekcert.py` chain walk | A self-issued CA among the request's `ek_chain` certificates makes the walk check it again at every step, and RSA keys with a ~3,060-bit public exponent make each check slow: 96 checks and 0.5 s of CPU for a 30 KB request, before a malformed challenge is refused and before any per-address session limit applies. | Fixed (UNIT), [record](../fixes/tpm-identity/README.md); [KI-148](../../docs/known-issues.md) |
| A-3 | low (no attack shown) | `src/tgos/tpm/structures.py` | The "RSA AK of at least 2048 bits" rule (INV-09) reads the declared key size, not the modulus: a 1024-bit modulus with leading zero bytes passes. | Fixed (UNIT), [record](../fixes/tpm-identity/README.md); [KI-148](../../docs/known-issues.md) |

Each part also lists what it tried that held ("checked and sound") and what it could not confirm.
