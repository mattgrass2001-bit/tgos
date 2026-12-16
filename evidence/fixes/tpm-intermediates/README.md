# Newer TPM issuing CAs from the makers' own addresses (E-232)

**Level: UNIT.** No real EK certificate of an Infineon or ST TPM was checked. What is shown: the stored trust set now
holds 30 issuing CAs that it lacked, each is issued by an anchor TGOS already stored, and a copied path through such a
CA gives `trust=physical` once the CA is stored and a false `not_met` before.

## Why

The project's survey of related work (`docs/related-projects.md`, [PR 127](https://github.com/mattgrass2001-bit/tgos/pull/127), open) asked to compare
the AMD roots of `tpm-trust` with ours for [KI-68](../../../docs/known-issues.md). The comparison used the CA bundle that
`tpm-trust` reads, [loicsikidi/tpm-ca-certificates](https://github.com/loicsikidi/tpm-ca-certificates) v0.11.2 (commit
`39f742e1`, [source-commit.txt](source-commit.txt)). It lists every certificate with its maker's URL and SHA-256
fingerprint.

- **Roots:** the bundle's 29 roots are all keys TGOS already stores (27 identical certificates; the two `AMDTPM` roots of
  [D-044](../../../docs/decisions.md#d-044) with the same key in another encoding). **No AMD root is missing.**
  [compare-roots-before.txt](compare-roots-before.txt).
- **Intermediates:** of the bundle's 147, 30 have keys TGOS did not store
  ([compare-intermediates-before.txt](compare-intermediates-before.txt)): Infineon OPTIGA TPM 2.0 RSA and ECC CAs 059,
  066, 071, 074, 075, 077, 078, 081, 084, 085, 086 and 087, Infineon OPTIGA ECC Manufacturing CA 021, ST's STSAFE TPM RSA
  and ECC Intermediate CAs 20 and 21, and `STM TPM ECC384 Intermediate CA 03 for CISCO`. They date from 2017 to 2026;
  most are from 2023 to 2026, newer than Microsoft's TrustedTpm package that TGOS imports.
- All 30 are issued (exact issuer name and signature) by an anchor that TGOS already stores from the package
  ([chain-missing-before.txt](chain-missing-before.txt)).

The agent sends only the certificates the TPM keeps in its NV indices `0x01C00100` to `0x01C001FF`
(`src/tgos/agent/agent.py`, `read_ek_chain`). Intel PTT keeps its chain there; discrete TPMs mostly do not, and the
verifier fetches nothing (no AIA). So an EK certificate issued by one of these 30 CAs found no path: TPM-1 failed closed,
`not_met`, on a genuine TPM.

## What changed

- `tools/tpm_roots.py add-intermediate FILE --vendor V --url URL --fetched YYYY-MM-DD [--sha256 FP]` stores a CA from
  outside the package only if:
  - it is one strict X.509 certificate, not self-issued, without DICE evidence ([D-105](../../../docs/decisions.md#d-105));
  - the verifier's own issuer rules (`ekcert._strict_issuer_problems`, below 0, on the fetch date) find no problem:
    BasicConstraints `cA=TRUE`, `keyCertSign`, an EKU that allows EK certificates, no unknown critical extension, valid;
  - it is new: not stored by hash, not under a stored anchor's key, and not the same key, subject, issuer and dates as a
    stored intermediate (a copy renewed under its old key is accepted, review RI-3);
  - it matches `--sha256` when given (a second source's fingerprint);
  - a stored PHYSICAL anchor whose bytes match `index.json` issues it and is valid on the fetch date (review RI-4);
  - the fetch date is a real date, not after today (RI-1, RI-2), and the URL is an http(s) address.
- Its `index.json` entry has its own `source`: URL, fetch date, check, `issued_by`, `listed_sha256`, note.
- `import-trustedtpm` keeps such entries of both kinds: it adds the anchors back first, then the intermediates, each
  through its own checks, and prints `kept ...` or `DROPPED ...`. A malformed entry is dropped, not a crash (RI-1). If the
  import fails after it began to rewrite the trust set, the trust set is put back as it was (RI-1).
- 30 files under `data/tpm-roots/intermediates/infineon/` and `.../stmicro/`, fetched on 2026-12-16 from
  `pki.infineon.com`, `sw-center.st.com` and `secure.globalsign.com` (GlobalSign runs ST's TPM ECC root). Every file's
  SHA-256 equals the fingerprint the bundle lists: [fetch-2026-12-16.json](fetch-2026-12-16.json). The transport proves
  nothing. The trust argument is the signature of a stored anchor.

**No trust is added.** An anchor already admits any CA it signed when a TPM sends that CA. The stored copy only lets the
verifier find the path when the TPM does not send it. The number of anchors is unchanged (a test checks it).

## Results

- [compare-intermediates-after.txt](compare-intermediates-after.txt): the bundle has no key TGOS lacks. 
  [chain-missing-after.txt](chain-missing-after.txt) is empty.
- `tests/test_tpm_intermediates_supplementary.py`: 77 tests. 75 fail on `origin/dev` (3a87015). The 2 that pass there
  check nothing on the old data: the URL test loops over no entries, and the anchor-count test compares a set with itself.
  The end-to-end test builds a throw-away anchor, issuing CA and EK certificate. Before the CA is stored, the verifier
  gives `untrusted`. After `add-intermediate` it gives `trust=physical` with no problem.
- `tests/test_tpm_roots_supplementary.py`: two filters now count only anchors with their own source, because
  intermediates carry one too. The tests still mean what they meant (review RI-6).
- Planted faults: 30 of 30 caught ([planted-faults.txt](planted-faults.txt), [script](tools/planted_faults.py)).
- Independent review (Sonnet, 2026-12-16): nothing serious, no way found to widen trust. Stored intermediates take the
  same strict path as those a TPM sends. Findings RI-1 to RI-4 were fixed with tests. RI-1 covered a bad date being a
  crash, a restore crash after the rewrite, and a lost trust set. RI-2 covered a fetch date in the future. RI-3 covered a
  renewed copy under the same key being refused. RI-4 covered an expired issuing anchor. RI-5 and RI-6 are nits; no
  change.

## Limits

- No real EK certificate of such a TPM has been checked (PHYSICAL is missing). Which PCs carry these TPMs was not
  surveyed.
- The bundle is a second source for the fingerprints. It is not an authority: a maker's server and the bundle could both
  be wrong. That changes nothing here, since each CA must verify under a stored anchor.
- Revocation is not checked, as for every CA in the set.
- The tool ties a CA only to an anchor, not to another stored intermediate. That is enough for all 30.

## Tools

- [compare_sets.py](tools/compare_sets.py) compares two certificate sets by DER and by key. It uses a small DER walker,
  because some makers' certificates do not parse strictly.
- [chain_missing.py](tools/chain_missing.py) lists the bundle's certificates whose keys TGOS lacks, and which stored
  anchor issues each one.
- [fetch_listed.py](tools/fetch_listed.py) fetches those certificates from the URLs the bundle lists and compares their
  fingerprints.
