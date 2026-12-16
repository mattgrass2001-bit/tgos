# E-228: the first-start report can record the endorsement key's template, never the key

The audit's [D-123](../../../docs/decisions.md#d-123) has the verifier accept only the TCG RSA 2048 endorsement key of template
L-1. D-123 says that no real TPM's EK public area has been recorded, so on real hardware its check is **[UNTESTED]**. The
audit asked that the next run of `tools/first-start-report.py` on the development PC record what `check_endorsement_key`
says about the key that the agent makes. It should record the template's fields, and never the key. Level: **UNIT**.
Nothing has run on a PC or in a VM yet.

## How to run it

The same as E-225 ([README](../first-start-report/README.md)), with one flag, from a copy of this repository at or after this
change:

```
sudo python3 -I tools/first-start-report.py --ek-template [OUTDIR]
```

Without the flag the report is the read-only one of E-225 and makes no key. It adds one line under "Not done by this report".

## What the flag does

1. The other checks run first. Then the report works out the output folder, which without OUTDIR is named after the version
   it read. If that folder cannot be written, nothing further happens and no key is made (review F3).
2. `tpm2_getcap -T device:/dev/tpmrm0 properties-variable` must show `endorsementAuthSet: 0`, `ehEnable: 1` and
   `inLockout: 0`, each once. If it does not, the report makes no key, tries no password, and the row is NOT SEEN.
3. The report looks for `check_endorsement_key` (D-123) in `src/tgos/tpm/structures.py` of this checkout, then in the installed
   version's. It loads the file by its path under a name of its own. 0.1.8's file has no such function, so with only 0.1.8 the
   row is NOT SEEN and no key is made.
4. The report runs `tpm2_createek -T device:/dev/tpmrm0 -c ek.ctx -G rsa -u ek.pub -R` once. That is the agent's own call
   (`src/tgos/agent/agent.py`, `prepare_keys`), plus the kernel's resource manager (`-T`) and tpm2_createek's own flush (`-R`).
   It runs in a new, empty temporary folder that only root can read. The folder is deleted afterwards, also when the report
   is stopped with Ctrl+C, SIGTERM or SIGHUP during the call. tpm2_createek's standard output is dropped unread.
5. The report parses ek.pub with `parse_public` and records only the template's fields, one per line, in
   `raw/tpm-ek-template.txt`: type, nameAlg, objectAttributes (hex and names), authPolicy, symmetric, scheme, keyBits, the
   exponent as written (read at its own offset, because `parse_public` turns 0 into 65537), the area's length and the
   modulus's length in bits. It then records `check_endorsement_key`'s answer. The row is PASS when the answer is "accepted:
   template L-1", FAIL when the key is refused, and NOT SEEN when tpm2_createek fails or its area cannot be read.

The modulus, ek.pub, ek.ctx, the key's Name and any other digest of the area identify the TPM, so they are never written
(CLAUDE.md rule 4). An ECC area, which `-G rsa` should never give, is reported up to its authPolicy and no further.

## What the TPM gets

These are read in tpm2-tools 5.8, the version in the image; the files are in [sources/](sources/).
- `tpm2_getcap` sends TPM2_GetCapability.
- `tpm2_createek` first opens one HMAC session each for the owner hierarchy, the endorsement hierarchy and the key, all with
  empty passwords. A plain password becomes an HMAC session unless `-z` is given: `lib/tpm2_auth_util.c`, "A hmac session will
  be created". Each session costs one TPM2_GetCapability of the algorithms and one TPM2_StartAuthSession.
- It then sends TPM2_CreatePrimary in the endorsement hierarchy, authorized through that hierarchy's session, and
  TPM2_ContextSave of the key.
- Last, it sends TPM2_FlushContext of the key (`-R`, `lib/tpm2.c` `tpm2_context_save`) and of the three sessions
  (`lib/tpm2_session.c`).
- The kernel's resource manager adds its own context commands around each command, and flushes whatever the connection
  leaves when it closes.

What this means for the TPM:
- "ek.ctx" is not a number, so tpm2_createek never calls TPM2_EvictControl, and the key gets no persistent handle
  (`tools/tpm2_createek.c`).
- Without `-t`, nothing in the TPM's NV memory is read: the template comes from tpm2-tools' own table for "rsa".
- The agent makes the same transient key at every attestation (E-142 and E-146 on the development PC).
- No authorization can fail, because the precheck saw empty passwords. The reference TPM also exempts every permanent handle
  except TPM_RH_LOCKOUT from the dictionary-attack counter (reviewer's reading of ms-tpm-20-ref, `IsDAExempted`).

## Tests and checks

- 56 new tests in [tests/test_first_start_report.py](../../../tests/test_first_start_report.py), in the section
  "--ek-template". They run on a made-up PC with stand-ins for the TPM's answers.
- A differential test (review F2): two keys of the same template, made up so that they differ only in the modulus (or, for
  ECC, in the point), give byte-identical folders, standard output and error output. This covers an accepted key, two
  refused RSA templates and an ECC key. So no function of the key, such as a digest, a piece or a fingerprint, reaches the
  folder or the terminal.
- A real public area from the lab's vTPM, `tests/vectors/fc45-generic/ek.pub` (VIRTUAL, swtpm), passes as L-1.
- [Old code](old-code.txt): the 56 new tests and the 3 old usage cases, whose usage line changed, fail on the tool as it was
  on `dev` at de9f3e1. The 139 others pass.
- [Planted faults](mutants.txt): 36 of 36 caught. They include the reviewer's 3 surviving faults and the faults for findings
  F3 to F5. `python3 evidence/fixes/first-start-ek-template/mutants.py` runs them again in about two minutes.

## Review

An independent review (Opus, which had the code and the tpm2-tools sources but not this README) said "not ready". It found
2 medium and 3 low findings, and no blocker. All are answered in [review.md](review.md). The reviewer found the change safe
for the owner's TPM and found no leak of the key in the code as written. The faults were in the docstring's list of TPM
commands and in gaps in the tests.

## Not shown

- A run on a real TPM. The development PC's Intel PTT is the intended one, at its next first-start report (E-205's baseline
  had no such row). Until then, D-123's "on real hardware **[UNTESTED]**" stands.
- A run in a VM with swtpm through the report itself. The vTPM vectors were made by the agent's own call in the lab, not by
  this report.
- How long TPM2_CreatePrimary of an RSA 2048 key takes on the PC's TPM. The report allows two minutes, as for every command.
