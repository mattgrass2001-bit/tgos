# Fourth audit of the verdict code (2026-12-16)

The [third audit](../audit-2026-12-16/README.md) attacked `dev` at `cd9ac0a`. Its fixes changed the code again: K-10's
reading of GRUB's `initrd` command (PR 142, E-245, [KI-147](../../docs/known-issues.md)) and the TPM identity rules
(PR 143, E-246, [D-123](../../docs/decisions.md#d-123)). The third audit found high faults, so these changes were attacked
in turn, and nothing else. Two independent auditors attacked `dev` at `5d3df91` (E-250), each with one part:

- **Part A**, the TPM side (`src/tgos/tpm/structures.py`, `ekcert.py`, `src/tgos/verifier/service.py`):
  [findings](part-a/findings.md), [proof tests](part-a/proof-tests/), [measurements](part-a/measurements/). On `5d3df91`
  4 failed and 7 passed (the controls; [output](part-a/proof-tests-on-5d3df91.txt)).
- **Part B**, K-10 (`src/tgos/policy/measured.py`, `bootfiles.py`, `checks.py`): [findings](part-b/findings.md),
  [proof tests](part-b/proof-tests/). On `5d3df91` 8 failed and 4 passed (the controls;
  [output](part-b/proof-tests-on-5d3df91.txt)).

Everything here is **UNIT**: a cloud container without a TPM, a VM or the lab. The verifier's code ran; the TPM's key
operations were simulated. What GRUB does was read in Fedora 45's GRUB source (rhboot `fedora-45`); what was not read
there is marked THEORETICAL. The proof tests are kept as they ran; they name the auditors' working copies
(`/tmp/audit4/part-a/repo`, `/tmp/audit4/part-b/repo`).

## Findings

Severity as in the first audit: **critical** gives a false `met` or `met_on_virtual_tpm`; **high** makes a check pass that
should fail, or stops the verifier for everyone; **medium** and **low** change no verdict.

| Id | Severity | Where | What | State |
|---|---|---|---|---|
| B4-1 | critical (a false `met`; THEORETICAL on GRUB's side) | `bootfiles.initrd_command_problem` (its premise), K-10 | KI-147's rule assumes that GRUB reads a file after the kernel's command line only inside a command it measured. GRUB's graphical menu breaks this: with `gfxterm` and the variable `theme` set, the menu code opens the theme file (measured into PCR 9, no PCR 8 command). A failing `initrd`, the menu drawn again with the published initrd as the "theme", and an entry that runs no command line boot the kernel with no initrd, while K-10 passes. | Fixed (UNIT), [record](../fixes/audit4/README.md); [KI-149](../../docs/known-issues.md), [D-124](../../docs/decisions.md#d-124) |
| B4-2 | low | `bootfiles.initrd_command_problem` | An `initrd` argument on GRUB's `memdisk` or `proc` device was accepted, though GRUB never measures files there. | Fixed (UNIT), same record |
| A4-1 | low (CPU) | `ekcert._slow_key` | The A-2 cost rule ignored only costly RSA keys: a TPM-supplied chain certificate with a 10,000-bit DSA key cost about 11 ms per check, 0.72 s per request. | Fixed (UNIT), same record |
| A4-2 | low (CPU) | `Verifier.create_session` | An L-1 area with an even modulus got the whole chain walk before `make_credential` refused it, with no session created, so the per-address session limit never counted it. | Fixed (UNIT), same record |
| A4-3 | low (only in `report` mode) | `structures.check_endorsement_key`, D-123 | The L-1 rule checks the area the client sends. Only the quote's qualifiedSigner ties it to the TPM's key, so in `report` mode one TPM's H-1 key presented in an L-1-shaped area gets a second pseudonym. `tgos verifier` enforces the check and refuses it. | Fixed (UNIT), same record |

The independent review of the fixes found one more critical way around them (RA4-1, GRUB's rescue mode); see the
[record](../fixes/audit4/README.md#review).

Each part also lists what it tried that held ("checked and sound") and what it could not confirm.
