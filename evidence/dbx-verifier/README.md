# Microsoft's dbx list in the verdict (E-155, D-078, KI-111)

2026-12-15, **UNIT**. Made in a cloud container without firmware, a TPM or a real PC, on `dev` at `76dd150`. No firmware ran a
revoked program for this, and no real PC booted with the change. An independent review found no false `met` and asked for fixes;
they are in the [Review](#review) section.

## What changed

Before this change the verdict did not look at Microsoft's list of revoked boot programs. K-1 judged the boot path by the shim
and GRUB allowlists and the kernel's place, and the firmware's dbx was only shown ([D-081](../../docs/decisions.md#d-081)). A PC
whose dbx is stale or empty still starts a revoked, validly signed program. If one was measured where K-1's other rules let it
stand, the verdict stayed `met` or `met_on_virtual_tpm`. Those places are a PCR 2 driver, and a shim, MokManager or GRUB build
that Microsoft revoked after TGOS allowlisted it.

The kernel's place was mostly covered already. Every entry of Microsoft's list that names a signer (416 of 445) names Microsoft
UEFI CA 2011 or Windows Production PCA 2011; 29 name none. shim verifies such an image with the firmware's `db` and logs that CA
in PCR 7 after its SbatLevel, and K-1 already refused that (`wrong_role` in `checks.py`, from audit finding SB-2, or "not
well-known" for PCA 2011). This is read in shim's source and `checks.py`, not seen on a boot. The tests below put revoked
digests in the kernel's place without that PCR 7 event, so they test the new rule on its own.

The change:

- `src/tgos/policy/measured.py`: `DBX_REVOKED` maps each Authenticode SHA-256 of both tables of `src/tgos/status/dbxlist.py`
  (`X64`, 291 hashes; `X64_OPTIONAL`, 154 hashes; 445 in all) to its table and the date Microsoft added it. `interpret()` calls
  `_dbx_revoked()`, which records every PCR 2 and PCR 4 extension whose SHA-256 digest is on it in `MeasuredBoot.dbx_revoked`.
  It reads the digest, never the logged type, skips `EV_NO_ACTION` records (they are never extended) and is not limited to the
  bound PCRs (a hit can only add a failure; without a bound log MB-1 fails anyway). `dbx_problems()` makes one problem for each
  distinct revoked digest: it names the first event that carries it and how many do, the table, the date added, the list's date
  and its source, and says if the shim or GRUB allowlist lists the digest. It names at most 8 digests and counts the rest in one
  more problem (RX-4). An empty `DBX_REVOKED` gives one problem: no boot is accepted. `tgos_boot_path()` adds these
  problems first, before any early return, so K-1 fails on every boot path, and MB-2 also fails on a GRUB boot.
  `boot_problem_remediation()` has two new texts.
- `src/tgos/policy/checks.py`: a K-1 pass says which list it was judged against. K-1's evidence has `dbx_list`
  (`measured.dbx_evidence()`): `date`, `source`, `entries`, `revoked` (at most 8 distinct digests, each with `pcr` and `event` of
  its first event, `sha256`, `list`, `added` and `events`), `revoked_digests` and `revoked_events` (RX-4).
- The verifier (`src/tgos/verifier/service.py`) runs the same `interpret()` and `evaluate()`. The agent sends evidence, never a
  list, so the verifier's own copy of `dbxlist.py` decides a remote verdict, and the signed result names its date.
- `tools/gen-dbx-list.py`: before it writes the module, it reads `data/reference/shim-allowlist.json` (shims and their
  MokManagers) and `data/reference/grub-allowlist.json`. If Microsoft's list revokes one of those builds, it stops and names each
  digest and its allowlist entry. The entry must be removed on purpose first. An allowlist it cannot read whole also stops it,
  with a message that names the file (RX-3).
- `src/tgos/status/dbxlist.py` was made again by the generator: only its docstring changed (two lines say that the verdict uses
  it); `python3 tools/gen-dbx-list.py --json tests/fixtures/secureboot-dbx/dbx_info_msft_latest.json --check` says it is current.
  `src/tgos/status/sbcerts.py`: its docstring says the same.

## Choices

- **K-1, not a new check id.** A new id in `VERDICT_CHECKS` would change [D-009](../../docs/decisions.md#d-009), the dashboard
  and every stored result. A revoked program on the boot path is part of "the boot path is TGOS's".
- **The optional hashes count.** They are 151 Windows boot managers signed under Windows Production PCA 2011 and three GRUB files.
  None is on TGOS's boot path, so an honest TGOS boot loses nothing.
- **PCR 2 and PCR 4, by digest.** Event types are not covered by the digest. PCR 2 holds the drivers that firmware loads from
  option ROMs and `Driver####` entries. Whether any entry of Microsoft's list is such a driver is not known: the list names files,
  companies and CVEs, not what kind of image each is. (The first version of this record took two Intel entries named
  `HfiPcieGen3` for drivers. They list GRUB's BootHole CVEs, so they are more likely GRUB builds; record item 5 of the review.)
- **Not the PC's dbx.** A stale or empty dbx is the case this is for. D-081's comparison is still shown only.
- **Dual boot.** On the one physical PC, TGOS's PCR 4 held only shim, GRUB and the kernel
  ([result](../physical/first-start-2026-12-10/attest-protected.cleaned.json), E-064). Its PCR 2 drivers are not in the
  repository's evidence: that result holds no event log. So no change of its verdict is expected from PCR 4, and PCR 2 is not
  known. A Windows boot manager that ran and returned before shim already failed K-1 (FF3-6); now the detail also names it as
  revoked. None of the lab's logs changes its verdict.

## Tests

`tests/test_dbx_verdict.py`, 33 tests (the review's tests are [below](#review)). They use the lab's vectors (`fc45-generic` re-measured for the protected command line,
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
4111 passed, 63 skipped ([output](whole-suite.txt)). The review's fixes changed 9 cases of 3 tests of this file: K-1's evidence now
has the keys of RX-4.

## Planted faults

[planted-faults.py](planted-faults.py) plants 19 faults, one at a time, in a copy of the working tree and runs the new tests:
**19 of 19 caught** ([output](planted-faults.txt)). The review found 8 more that these tests missed; see [Review](#review). Among them: only `X64` counts; digests in upper case; the SHA-1 bank; PCR 2 not
scanned; a scan by logged type; `EV_NO_ACTION` counted; the scan never called; revocations judged only on the GRUB path; an empty
list that does not fail closed; a detail without the list's date and source; K-1 skipping revocations on a virtual TPM; K-1's
evidence without the hits; the verifier dropping the hits; the generator's guard removed, reading only the shim allowlist, or
ignoring MokManagers.

## The lab's logs

[lab-logs.py](lab-logs.py) reads every TCG log in `tests/vectors/` and `evidence/`, and the logs embedded as base64 in evidence
JSON. All are from lab VMs with OVMF. There are 97 files that are logs, but only 61 distinct ones, and 12 embedded logs add 3 more:
64 distinct logs. Their PCR 2 holds 1 distinct driver digest (64 events) and their PCR 4 7 distinct application digests (186
events). None is on Microsoft's list ([output](lab-logs.txt)), so the change gives none of them another verdict. (The first
version counted copies: "91 logs, 91 PCR 2 drivers, 264 PCR 4 applications"; record item 1 of the review.)

## Not shown

- No real PC booted with this change, and no firmware ran or refused a revoked program. That a firmware measures a program it
  then refuses is read in shim 16.1's source (`verify.c` measures before it verifies) and assumed for firmware; not seen.
- The logs with revoked programs are made by changing digests in lab logs. No real revoked binary was measured.
- Which entries of Microsoft's list are drivers that firmware would measure in PCR 2 (see Choices).
- The PCR 2 drivers of the physical PC (its event log is not in the repository's evidence).
- That shim logs the `db` CA in PCR 7 when it verifies an image in the kernel's place with it (read in shim 16.1's source).
- The list is a snapshot as of 2026-12-01. A later revocation counts only after the list is made again and a new TGOS and, for
  remote verdicts, a new verifier are deployed ([KI-111](../../docs/known-issues.md)).
- Only Authenticode SHA-256 hashes are used: Microsoft's revoked certificate (Windows Production PCA 2011), Windows' version floors
  (SVN) and `EFI_CERT_X509_SHA256` entries are not judged. A program the firmware starts without measuring it is not seen.
- Output size: MB-2 and K-1 still name events after the kernel one by one, and MB-2's evidence lists every boot application's
  logged path in full. That is older than this change ([KI-112](../../docs/known-issues.md)).

## Review

An independent reviewer read `c033cc0` and tried to break it. Verdict: needs fixes (small). No false `met` in the code. The
reviewer's files are in [review/](review/README.md). What each finding changed:

- **RX-1 (medium, a test gap).** "Whatever its logged type" was tested with three types. The review planted a scan that skips
  `EV_IPL`, `EV_COMPACT_HASH` and `EV_POST_CODE` (R1), and one that reads PCR 2 only for driver and firmware-blob types (R2).
  Both gave a false `met` (`met_on_virtual_tpm` in a VM), and all 33 tests passed. The code was right; no change there. New:
  `test_rx_any_logged_type_is_looked_up`, 24 cases (12 types, in the kernel's place and as the PCR 2 driver).
- **RX-2 (low, test gaps).** Six more planted faults passed the tests: `X64_OPTIONAL` ignored in PCR 2 (R3), only the first hit
  recorded (R4), events whose data contradicts the digest skipped (R5), hits filed as PCR 9 label consistency (R6), the empty
  list's remediation removed (R7), and an unreadable allowlist skipped by the generator (R8). No code change. New:
  `test_rx_optional_table_counts_in_pcr2`, `test_rx_every_hit_is_reported`,
  `test_rx_relabelled_as_action_with_contradicting_data_is_still_looked_up`,
  `test_rx_revocation_is_a_tpm_bound_problem_not_a_label`, `test_rx_empty_list_has_its_own_remediation`,
  `test_rx_generator_stops_on_an_unreadable_allowlist`.
- **RX-3 (low).** `tools/gen-dbx-list.py` stopped with a `TypeError` or `KeyError` traceback on an allowlist whose `entries` is
  not a list, or on an entry without `authenticode_sha256`. It did stop. Now it stops with "cannot read the allowlist FILE: ..."
  when `entries` is not a list, an entry or MokManager is not an object or has no digest, a digest is not a string of 64
  hexadecimal digits, or `mokmanager` is not a list. Before, a digest that is not one was accepted without a word. New: 7 cases
  of `test_rx_generator_stops_on_an_unreadable_allowlist`, and `test_control_the_generator_reads_both_real_allowlists_whole`.
- **RX-4 (low).** K-1 made one problem per hit, with no cap and the logged device path whole, and each one was written three
  times: in K-1's detail, K-1's evidence and MB-2's evidence. 20,000 appended events with one revoked digest (a 1.5 MB log) gave
  a 10 MB K-1 detail and 33 MB of checks; at the parser's cap of 100,000 events, 165 MB. Now `dbx_problems()` and
  `dbx_evidence()` group the hits by digest, name at most 8 digests (`DBX_NAMED`), each once, with its first event and the
  number of events that carry it, count the rest in one more problem, and cut the device path to 256 characters. The count
  alone is a problem, so the verdict stays `not_met` for any number of hits. Sizes ([output](output-size.txt)):

  | Case | `c033cc0`: K-1 detail, checks JSON | Fix: K-1 detail, checks JSON |
  |---|---|---|
  | One revoked digest appended 20,000 times (the review's `amp.py`) | 10,169,440 characters, 33,109,664 bytes | 792 characters, 93,969 bytes |
  | The same, 99,890 times (the parser's cap) | 50,833,451 characters, 165,487,398 bytes | 792 characters, 413,529 bytes |
  | All 445 digests of the list appended once each | 229,989 characters, 760,435 bytes | 4,509 characters, 28,572 bytes |
  | One revoked image with a device path of 300,059 characters | 300,736 characters, 1,513,844 bytes | 954 characters, 314,720 bytes |

  What is left in the fix's sizes is older code: MB-2's evidence lists every boot application's logged path, whole. The review
  also measured older code alone: 20,000 appended "Returning from EFI Application" actions give 19 MB of checks, because MB-2
  and K-1 name each one. Both are recorded as [KI-112](../../docs/known-issues.md), not fixed here. New: `test_rx4_*`, 6 tests.
- **Record items.** (1) "91 logs, 91 PCR 2 drivers, 264 PCR 4 applications" counted copies, and twelve logs embedded as base64
  in evidence JSON were not read: [The lab's logs](#the-labs-logs) now gives distinct counts (64 logs, 1 PCR 2 digest, 7 PCR 4
  digests, no hit), and `test_rx_lab_logs_have_no_hit_including_base64_embedded_logs` keeps it. (2) The gap in the kernel's
  place was overstated: see [What changed](#what-changed); E-155, D-078 and INV-11 are corrected. (3) "No change expected" on
  the physical PC rested on PCR 4 only: said in Choices, E-155, D-078 and docs/status.md. (4) D-078's "an honest TGOS boot is not
  affected" now also names a revoked program that the firmware measured and then refused. (5) The `HfiPcieGen3` entries are no
  longer D-078's example of a PCR 2 driver.

Tests: [tests/test_dbx_verdict_review.py](../../tests/test_dbx_verdict_review.py), 49 tests: the reviewer's, ported (the
generator test widened for RX-3), and the RX-3 control and RX-4 tests. On `c033cc0` 36 pass, as expected for gap tests and
controls, and 13 fail: the 7 new generator cases and the 6 RX-4 tests. The 9 changed cases of `tests/test_dbx_verdict.py` fail
there too, for the new evidence keys ([output](review-tests-on-c033cc0.txt)). On the fix both files pass: 82 tests.

Planted faults on the fix: the first round's 19 (P1-P19), the review's 9 (R1-R9) and 9 for the fixes (N1-N9), one at a time:
**37 of 37 caught** ([script](planted-faults-review.py), [output](planted-faults-review.txt)). R1-R8 still pass the first tests
and are caught by the review's; R9 is caught by the first tests only. P15, P19 and R9 edit the new code where it moved.

Whole suite on the fix: 4160 passed, 63 skipped ([output](whole-suite-review.txt)). The fixes were not reviewed again.
