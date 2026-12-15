# Microsoft's dbx list in the verdict (E-155, D-078, KI-111)

2026-12-15, **UNIT**. Made in a cloud container without firmware, a TPM or a real PC, on `dev` at `76dd150`. No firmware ran a
revoked program for this, and no real PC booted with the change.

## What changed

Before this change the verdict did not look at Microsoft's list of revoked boot programs. K-1 judged the boot path by the shim
and GRUB allowlists and the kernel's place, and the firmware's dbx was only shown ([D-081](../../docs/decisions.md#d-081)). A PC
whose dbx is stale or empty still starts a revoked, validly signed program. If one was measured where K-1's other rules let it
stand (in the kernel's place, as a PCR 2 driver, or as a shim, MokManager or GRUB build revoked after it was allowlisted), the
verdict stayed `met` or `met_on_virtual_tpm`.

- `src/tgos/policy/measured.py`: `DBX_REVOKED` maps each Authenticode SHA-256 of both tables of `src/tgos/status/dbxlist.py`
  (`X64`, 291 hashes; `X64_OPTIONAL`, 154 hashes; 445 in all) to its table and the date Microsoft added it. `interpret()` calls
  `_dbx_revoked()`, which records every PCR 2 and PCR 4 extension whose SHA-256 digest is on it in `MeasuredBoot.dbx_revoked`.
  It reads the digest, never the logged type, skips `EV_NO_ACTION` records (they are never extended) and is not limited to the
  bound PCRs (a hit can only add a failure; without a bound log MB-1 fails anyway). `dbx_problems()` turns each hit into a problem
  that names the PCR, the event, the digest, the table, the date added, the list's date and its source, and says if the shim or
  GRUB allowlist lists the digest. An empty `DBX_REVOKED` gives one problem: no boot is accepted. `tgos_boot_path()` adds these
  problems first, before any early return, so K-1 fails on every boot path, and MB-2 also fails on a GRUB boot.
  `boot_problem_remediation()` has two new texts.
- `src/tgos/policy/checks.py`: a K-1 pass says which list it was judged against. K-1's evidence has `dbx_list`: `date`, `source`,
  `entries` and `revoked` (each hit with `pcr`, `event`, `sha256`, `list`, `added`).
- The verifier (`src/tgos/verifier/service.py`) runs the same `interpret()` and `evaluate()`. The agent sends evidence, never a
  list, so the verifier's own copy of `dbxlist.py` decides a remote verdict, and the signed result names its date.
- `tools/gen-dbx-list.py`: before it writes the module, it reads `data/reference/shim-allowlist.json` (shims and their
  MokManagers) and `data/reference/grub-allowlist.json`. If Microsoft's list revokes one of those builds, it stops and names each
  digest and its allowlist entry. The entry must be removed on purpose first. An allowlist it cannot read also stops it.
- `src/tgos/status/dbxlist.py` was made again by the generator: only its docstring changed (two lines say that the verdict uses
  it); `python3 tools/gen-dbx-list.py --json tests/fixtures/secureboot-dbx/dbx_info_msft_latest.json --check` says it is current.
  `src/tgos/status/sbcerts.py`: its docstring says the same.

## Choices

- **K-1, not a new check id.** A new id in `VERDICT_CHECKS` would change [D-009](../../docs/decisions.md#d-009), the dashboard
  and every stored result. A revoked program on the boot path is part of "the boot path is TGOS's".
- **The optional hashes count.** They are 151 Windows boot managers signed under Windows Production PCA 2011 and three GRUB files.
  None is on TGOS's boot path, so an honest TGOS boot loses nothing.
- **PCR 2 and PCR 4, by digest.** Event types are not covered by the digest. PCR 2 holds the drivers firmware loads; two entries of
  Microsoft's list are Intel files named `HfiPcieGen3`, which look like such a driver (a guess from the name).
- **Not the PC's dbx.** A stale or empty dbx is the case this is for. D-081's comparison is still shown only.
- **Dual boot.** On the one physical PC, TGOS's PCR 4 held only shim, GRUB and the kernel
  ([result](../physical/first-start-2026-12-10/attest-protected.cleaned.json), E-064). A Windows boot manager that ran and
  returned before shim already failed K-1 (FF3-6); now the detail also names it as revoked. No honest verdict seen so far changes.

## Tests

`tests/test_dbx_verdict.py`, 33 tests. They use the lab's vectors (`fc45-generic` re-measured for the protected command line,
`tgos-dev-protected`, `fc45-mokmanager`, `fc45-uki`) and change only the digest of single events. Local appraisals run like
`tgos status` on a real and a virtual TPM; remote ones use the real `Verifier` with a simulated TPM (`test_bootpath_r4.honest`).

- 1 data control: no allowlisted shim, MokManager or GRUB is on either table.
- 6: the generator stops for an allowlisted shim, MokManager or GRUB on the required or the optional table.
- 1: the verdict's table is both of Microsoft's tables (445 entries).
- 3 controls: the honest protected boot keeps `met` (local), `met_on_virtual_tpm` (local, KVM) and `met` (remote, physical TPM).
- 6: a revoked program in the kernel's place is `not_met` (local real TPM, local virtual TPM, remote; `X64` and `X64_OPTIONAL`).
- 1: a pass names the list; K-1's evidence `dbx_list` has 445 entries and no hit.
- 3: an allowlisted shim, an allowlisted GRUB (a local allowlist file) and an allowlisted MokManager that Microsoft revoked fail,
  and the detail says the allowlist is out of date.
- 1: a Windows boot manager before shim is named as revoked.
- 5: a PCR 2 driver, a PCR 2 driver relabelled as a firmware blob, a kernel relabelled as a driver, an application after the
  kernel and a UKI started by shim are found by digest.
- 1 control: a revoked digest in an `EV_NO_ACTION` record changes nothing.
- 1 control: the genuine protected vector is `met_on_virtual_tpm` at the verifier.
- 2: the verifier refuses a revoked program on a virtual TPM (`not_met`, never `met_on_virtual_tpm`), for both tables.
- 1: the verifier's own list counts: with a newer copy that revokes the allowlisted GRUB 2.12-83, the same honest evidence is
  `not_met`.
- 1: an empty list fails closed.

On the old code (`76dd150`, only the test file added): **27 fail, 6 pass**, and the 6 are the controls (1 data control, 5 verdict
controls) ([output](tests-on-old-code.txt)). Each failure is for the reason the test names. On this change: 33 pass. Whole suite:
4111 passed, 63 skipped ([output](whole-suite.txt)).

## Planted faults

[planted-faults.py](planted-faults.py) plants 19 faults, one at a time, in a copy of the working tree and runs the new tests:
**19 of 19 caught** ([output](planted-faults.txt)). Among them: only `X64` counts; digests in upper case; the SHA-1 bank; PCR 2 not
scanned; a scan by logged type; `EV_NO_ACTION` counted; the scan never called; revocations judged only on the GRUB path; an empty
list that does not fail closed; a detail without the list's date and source; K-1 skipping revocations on a virtual TPM; K-1's
evidence without the hits; the verifier dropping the hits; the generator's guard removed, reading only the shim allowlist, or
ignoring MokManagers.

## The lab's logs

[lab-logs.py](lab-logs.py) reads every TCG log in `tests/vectors/` and `evidence/` (91 logs, all from lab VMs with OVMF): 91 PCR 2
drivers, 264 PCR 4 applications, and none on Microsoft's list ([output](lab-logs.txt)). So the change gives none of them another
verdict.

## Not shown

- No real PC booted with this change, and no firmware ran or refused a revoked program. That a firmware measures a program it
  then refuses is read in shim 16.1's source (`verify.c` measures before it verifies) and assumed for firmware; not seen.
- The logs with revoked programs are made by changing digests in lab logs. No real revoked binary was measured.
- That `HfiPcieGen3` is a driver loaded through PCR 2 is a guess from its name.
- The list is a snapshot as of 2026-12-01. A later revocation counts only after the list is made again and a new TGOS and, for
  remote verdicts, a new verifier are deployed ([KI-111](../../docs/known-issues.md)).
- Only Authenticode SHA-256 hashes are used: Microsoft's revoked certificate (Windows Production PCA 2011), Windows' version floors
  (SVN) and `EFI_CERT_X509_SHA256` entries are not judged. A program the firmware starts without measuring it is not seen.
- Not reviewed by an independent prover yet.
