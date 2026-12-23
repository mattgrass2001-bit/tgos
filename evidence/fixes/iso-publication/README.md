# Publishing the installer ISO of 0.1.8 (D-100)

It was decided on 2026-12-15 to publish the installer ISO ([D-100](../../../docs/decisions.md#d-100)). This folder records how
it was done and checked.

## The file

The interactive ISO that the release run of 0.1.8 built and recorded, `tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso`, is 6,214,385,664 bytes
with SHA-256 `84d4999516961606bf7b9a962fd7936f8fd8a6a849fe54b363fc2c32f206a2a2`
([build record](../../M4/0.1.8/iso/artifacts.txt), committed in the release run before the tag `v0.1.8`;
[`release/`](../../../release/tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.sha256)). It is to be published unchanged; no ISO
is built again, because ISOs are not reproducible (KI-40). The release run installed only the unattended lab ISO, built from the
same image; this file itself had never been installed before E-208.

## The check before the attestation (UNIT, cloud container)

`.github/scripts/iso-check.sh`, run by `.github/workflows/iso.yml` on `main`, downloads the parts of the release, joins them in
order and compares the SHA-256 with `release/` and with the release run's record at the tag. Only then does the workflow attest.

- `tests/test_iso_check.py`: 25 tests with a stand-in `gh` that answers with JSON shaped like GitHub's and applies the real
  `jq` filters. Without the script, 24 of them fail; the one that passes reads the workflow file ([output](old-code.txt)).
- 13 planted faults in the script, all caught ([mutate.py](mutate.py), [output](mutants.txt)). Among them: the parts joined in
  the order a file list sorts them (`part10` before `part2`), a missing part, a failed download, the release run's record not
  compared, the record of the unattended lab ISO taken, and wrong `jq` filters.
- An independent review found the script and the workflow sound and stopped the first version for its documents
  ([review](review.md)).
- The workflow test checks that the job runs only on `main`, has only `contents: read`, `id-token: write` and
  `attestations: write`, reads no secret, pins every action by its commit, and does not put the tag input into the shell line.

Not shown here: a run of the workflow on GitHub, and `gh attestation verify` on the result. Both come after the publication
(E-209).

## Publication (E-209)

- **The upload.** The lab PC, with GitHub's `gh` signed in as the project's account `mattgrass2001-bit`, created the release `v0.1.8` as a draft, uploaded the three parts and `SHA256SUMS`, checked the
  draft's four assets against `SHA256SUMS`, and published it on 2026-12-16 at 00:57:24 UTC as a prerelease. The tag stayed
  on `44c552c`. The steps and times are in [publication.txt](../../M4/0.1.8/iso/publication.txt). Before the upload the file was
  installed by hand once in a lab VM (E-208, VIRTUAL, [record](../../M5/0.1.8/iso-by-hand/README.md)).
- **What GitHub serves** ([release-and-run.txt](published/release-and-run.txt)): three parts of 2,071,461,888 bytes and
  `SHA256SUMS`, each with GitHub's own SHA-256 equal to the line in `SHA256SUMS`.
- **The signature.** `iso.yml` ran by hand on `main` at `c8f53b1` (run 49688295856): "the 3 published parts joined give
  `84d49995...`, the SHA-256 that the release run of v0.1.8 recorded", then GitHub's attestation (Sigstore's public instance,
  Rekor log index 4428890545, [attestation 81964254](https://github.com/mattgrass2001-bit/tgos/attestations/81964254)).
- **The guide's commands on the download** ([linux-join.txt](published/linux-join.txt),
  [attestation-verify.txt](published/attestation-verify.txt)): the parts downloaded without signing in, joined with the
  guide's `cat` line, and checked with its pinned `sha256sum -c` line: "OK", 6,214,385,664 bytes. `gh attestation verify` with
  the guide's flags exited 0; its statement names the ISO and `84d49995...`, signed by `iso.yml` on `refs/heads/main` from a
  `workflow_dispatch`. Two controls failed as they should: a changed file (no attestation) and another signer workflow.
  This ran in a cloud container, not on a PC and not in the lab.
- **Not shown:** the Windows lines (`copy /b`, `Get-FileHash`) and the macOS line (**[UNTESTED]**); an installation of a PC
  from the published file. *Later, 2026-12-16:* the Windows and macOS lines ran on GitHub's machines (E-271,
  [record](../guide-join/README.md)).

## Follow-up

One file on another host would be easier for players than three parts; it needs an account of the maintainer's (D-100, rejected
alternative 1).
