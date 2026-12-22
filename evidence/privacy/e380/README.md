# E-380: `tgos attest` keeps one attestation key per verifier (D-182, TGOS-PRIV-1)

UNIT, in a cloud container on `dev` after E-379, 2026-12-22. tpm2-tools are faked; no TPM, no PC and no VM was used.

## Question

The agent kept one AK in `/var/lib/tgos` and used it with every verifier. Each verifier names the TPM by its own
pseudonym, but every result named the same AK (`subject.ak_name`). Can the agent keep an AK for each verifier without
breaking a relying party that pins a PC's AK, two runs at once, or the state directory's modes?

## What was built

- `src/tgos/agent/agent.py`:
  - `verifier_identity()`: the scheme, the host (lower case, no final dot, an IP address in its short form, a name
    outside ASCII in IDNA), the port (the scheme's default when none is named) and the path (escapes of unreserved
    characters decoded, other escapes in upper case, dot segments removed, no trailing slash). User info is dropped.
  - `ak_home()`: `/var/lib/tgos/aks/` and the first 32 hex digits of SHA-256 over `tgos-ak-per-verifier-v1`, a NUL byte
    and that identity.
  - `prepare_keys(w, home)`: makes `aks/` and the home with mode 0700 (also when they exist with a looser mode) and leaves
    the state directory's own mode; holds a lock of the home (`ak.lock`) while it loads or makes the AK. Without a home it
    uses the AK in the state directory itself, as before (the lab's malicious agent calls it that way).
  - `attest()` passes `ak_home(verifier)`.
- `src/tgos/evidence.py` `verifier_url_problem()`: a URL with a query, a fragment or a port that is no number is refused,
  before the TPM is used.

## Results

- `tests/test_ak_per_verifier.py`: 44 tests pass. On the old code (dev `c49ddf4`) 38 fail; the 6 that pass are the
  spellings of one verifier and the shared AK without a home, which one AK for everything also gives
  ([old-code.txt](old-code.txt)).
- Two verifiers get two AKs, and each keeps its AK for the next session; five spellings of one verifier keep one AK; six
  changes of scheme, port, path or host make another. The shared AK of older versions is neither used nor removed. A key
  that no longer loads is replaced for its verifier only. Three runs at once for a new verifier make one AK. The key
  directories are 0700 under a umask of 022 and under a state directory of mode 0755.
- [planted-faults.txt](planted-faults.txt): 25 of 25 planted faults caught ([tools/planted_faults.py](tools/planted_faults.py)).
  Dropping the host's `.lower()` was left out as a fault: `urlsplit` gives the host in lower case already, so that change
  changes nothing.
- Test stubs of `prepare_keys` in five older test files take the new argument.
- The whole unit suite: see [suite.txt](suite.txt).

## Review

An independent reviewer (Sonnet, "review this change") read the first version. Eight points:

- **RA80-1 (recorded):** a signed result still carries values that link two verifiers' results: the TPM's clock with its
  reset and restart counters (`quote.clock`; an AK in the endorsement hierarchy does not hide them), the digests over PCR
  0 to 9 in `boot.boot_seal`, the TPM's firmware version, the kernel's line and the authorities. D-182 and the documents
  say that results are not unlinkable. An AK under the storage hierarchy stays planned (protocol §12).
- **RA80-2 (recorded):** verifiers that compare what they were sent also have the EK certificate, the PCR values and event
  digests, the MOK lists and the IMA list.
- **RA80-3 (taken):** two first runs for one verifier made two AKs, and their file operations could interleave. The load
  or creation now holds a lock of the verifier's directory; a test runs three at once.
- **RA80-4 (taken):** a query or a fragment was dropped from the identity, so `?tenant=1` and `?tenant=2` shared an AK.
  Such URLs are now refused (the agent appends the protocol's paths, so they never worked). Two verifiers behind one URL
  share an AK: recorded in D-182.
- **RA80-5 (taken, one limit recorded):** a final dot, IPv6 spellings, a host outside ASCII, percent escapes and dot
  segments made a new AK. They are normalised now. An IPv4 address in a short form (`127.1`) stays its own verifier.
- **RA80-6 (taken):** the documents: INV-19, protocol §3, §5.2 and §12, `TGOS-PRIV-1`, D-181's consequence, the threat
  model, the install guide's note on `/var/lib/tgos`, the lab suite's note, and these records.
- **RA80-7 (taken):** TGOS's tmpfiles rule makes `/var/lib/tgos` 0755. The agent no longer claims it is 0700: it makes
  `aks/` and each home 0700, also when they exist already, and leaves the state directory's mode. A test starts from 0755.
- **RA80-8 (taken):** tests for two runs at once, a query or a fragment, IPv6 spellings, a 0755 state directory and a
  umask of 022.

## Not shown

- No run on a TPM: that `tpm2_createak` and `tpm2_load` work with blobs in the new directories, and how long the first
  attestation to a new verifier takes, are **[UNTESTED]**.
- The dashboard's attestation goes through the same `attest()`; it was not run.
- The AK Name in a PC's results changes once, at its first attestation with this version.
