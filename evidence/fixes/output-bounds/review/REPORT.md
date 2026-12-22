# Independent review of the KI-112 change (named(), MB-2 and K-1 bounds)

Reviewer: independent, read-only on the repository except this folder. All results are UNIT (no real PC, no real firmware).
Scripts in this folder (run from the repository root, with `PYTHONPATH=src:tests`):
`probe_checks.py` (about 60 hostile logs, sizes of every check), `test_probe_verifier.py` (the real Verifier's signed result),
`probe_sb2.py`, `probe_certs.py` (SB-2 growth), `probe_hide.py`, `probe_hide2.py` (can a problem be hidden).

Tests run: `tests/test_output_bounds.py tests/test_dbx_verdict.py tests/test_dbx_verdict_review.py tests/test_bootpath_r4.py
tests/test_verdict_r4b.py tests/test_bootpath_anchor.py`: 421 passed, 2 skipped. The whole suite was not run.

## Summary

The claim "the output is bounded for any log" is false. MB-2 and K-1 are fixed, but SB-2 still names every PCR 7 authority
event, and the verifier's `boot.authorities` field lists every certificate. One flood of 98,110 events (a 10.5 MB log, well
under the 32 MiB evidence limit) gives a 4.0 MB SB-2 check and a 5.0 MB signed result. No decision is affected by the
change, and the grouping is sound. The tests do not cover SB-2, so they cannot show the claim.

## Findings

### RB112-1 (high): SB-2 still grows with the number of PCR 7 authority events

What I saw. `evaluate()` builds SB-2's detail from `names`, one entry for every certificate and every non-certificate
authority in `mb.authorities`, and its evidence from `unknown`, `option_rom` and `spdm_device_authorities`
(src/tgos/policy/checks.py:930-960). None of these is grouped or counted. The same flood that KI-112 describes for PCR 4
works in PCR 7 with `EV_EFI_VARIABLE_AUTHORITY` events.

Evidence (measured with the helpers of tests/test_dbx_verdict.py):

- `probe_sb2.py`: 100 events give a 5.4 KB SB-2; 1,000 give 51 KB; 5,000 give 263 KB; 20,000 give 1.08 MB.
- 98,000 appended unparseable authority events (`varname("V", b"z")`): log 10.5 MB, 98,110 events, **SB-2 4.0 MB**.
- The real Verifier (`test_probe_verifier.py`, `honest()` of tests/test_bootpath_r4.py): 98,000 events give a **4,990,753 byte
  signed result**, of which `check SB-2` is 4,976,285 bytes. 20,000 events give 1,092,753 bytes. Local mode and remote mode
  are the same. The verdict is `not_met`, as it should be.
- One genuine certificate with a long subject (30 attributes of 64 characters, 4,745 bytes, cut to 256 characters in the
  text), logged 3,000 times: `probe_certs.py` prints SB-2 = 1.7 MB from a 14.6 MB log, about 570 bytes per event, for any
  number of identical events. Identical certificates are not even grouped.
- The same flood fills `result["boot"]["authorities"]` (src/tgos/verifier/service.py:758-763), one name per certificate
  event, no cap. Its size was not measured separately, but it grows the same way (one name of up to 256 characters per event).

Why it matters. This is the same defect as KI-112 in another check, reachable by root on an attester through the same path,
and the verifier signs the result. The agent's 4 MiB refusal (KI-102) is exceeded by the 98,000 event case.

Suggested fix. Use `measured.named()` for the SB-2 names (`"; ".join(measured.named(names, "authorities"))`), the three
evidence lists, and `boot.authorities` in service.py. `named()` as written groups by text with `#N` removed, so identical
authority names collapse into "(and N more like it)". Add an `authorities_total` count to the evidence. `unknown` is a list
of subjects: dedupe it the same way. Keep `st` computed from the whole lists (it is now).

### RB112-2 (medium): tests/test_output_bounds.py does not test the claim it states

The module docstring says "what one appraisal writes stays bounded however many events a log holds", and the header of the
change says the output is bounded for any log. The four floods in `floods()` are all PCR 4 or PCR 7 `EV_EFI_ACTION` events
and long PCR 4 paths. There is no flood of authority events, no flood of distinct certificates, no check of the verifier's
own fields (boot, notes, IMA), and the assertion `len(text) < BOUND` runs on the `checks` only. A test of the verifier's
signed result (the thing KI-112 is about) is missing: all tests call `T.appraise()`, which does not run service.py.

Suggested fix. Add to `floods()` a PCR 7 authority flood (98,000 events) and a repeated-certificate flood, and add one test
that runs `honest()` of tests/test_bootpath_r4.py on a flood and bounds `len(json.dumps(result))`. Then RB112-1 would have
been found by the tests. Keep these tests small in time: the 98,000-event log takes a few seconds.

### RB112-3 (low): the bound in the tests is loose

`BOUND = 64 * 1024` is six times the real result (11 to 15 KB in my runs) and `longest < 4 * ITEM_LIMIT` allows 4,096
characters where a cut item is at most about 1,050. A regression that doubled every list would pass. Suggested fix: bound
the checks JSON by about 20 KB for these floods and the longest string by `ITEM_LIMIT + 40`. This is a tightening, not a
bug.

### RB112-4 (low): no test shows that the decisions read the whole lists

I read the diff for decisions (point 2) and found none that reads a capped list: `named()` returns a new list and never
changes `mb.anomalies`, `boot_path.problems` or `consistency`; `queue`, `mb2_remedy` and `k1_remedy` still read the whole
lists (checks.py:845, 860, 1112-1113 and the `next(...)` for `k1_remedy`); nothing in src/ reads
`evidence["boot_apps"]` (grep over src/, bench/, tools/: only tests and the dashboard fixtures, which only display it).
That is by reading. The tests only assert `FAIL` and `not_met`; none asserts that `remediation` is the same with and
without the flood, which is the decision most likely to be broken by a later edit that passes the capped list to the
choice. Suggested fix: one test that compares `c["MB-2"].remediation` and `c["K-1"].remediation` for a flood of 20,000
actions and for one action; they must be equal.

### RB112-5 (low): `named()` returns limit+1 items and `limit` is a count of kinds

For `limit=4` and `limit=3` the MB-2 text shows up to 4 or 3 kinds plus one "and N more ..." item. That is correct and
matches the old `[:4]` plus an honest count. Nothing to fix, but the docstring could say "plus one counting item". I list it
so the author does not take it for a miss.

### RB112-6 (low, informational): paths of grouping (point 3)

- Different problems merged by mistake: the key replaces only `#\d+`. Two problems that differ in anything else (a digest,
  a path, a word, a PCR number written as "PCR 4") stay two kinds. Texts that differ only in an event number are merged on
  purpose, and the first text names its own event number. The cost is that the numbers of the other events are not shown.
  One case could matter: a text that contains two event references with a meaning (for example "after the kernel (#103)").
  Events with different referenced numbers merge. I found no text where this hides a different problem class, only the
  location of later events of the same class.
- A path or name that contains `#<digits>` (for example `\EFI\x#1` and `\EFI\x#2`) merges too. Both are attacker-chosen,
  and the attacker gains nothing: the first one is shown in full (cut).
- Pushing the important problem past the 20-kind limit: `probe_hide.py` and `probe_hide2.py`. 25 distinct junk texts after
  the kernel do not make 25 kinds: measured.py already folds them into one problem ("26 PCR 4 boot application(s) after the
  kernel ... (#111, #112, #113)"). 30 distinct revoked digests give 11 problems in the whole list (measured.py groups them
  too), all 11 are named, and the flood kind is named as well. In K-1's detail 8 of the 30 digests are named (an older cap
  of the dbx part, not this change). I could not make a real problem fall into the "and N more problems" item in MB-2 or
  K-1. If it did, the verdict stays `not_met` and the remediation still comes from the whole list; the hidden text would be
  a second or later problem of a log that already fails, so it would cost the reader detail, not the decision.

## Other floods that stay small (point 1)

`probe_checks.py` runs about 60 logs in local and remote mode. All of these keep the total of all checks below 16 KB:
20,000 distinct actions in each of PCR 0-3, 5, 6, 9-13 and 15; 1 MB actions in PCR 4, 7, 8, 14; 20,000 distinct or equal
PCR 8 and PCR 9 events; 20,000 PCR 14 MOK events; 20,000 separators (standard and not); 20,000 PCR 2 and PCR 4 applications
with distinct digests (before shim, between shim and GRUB, after the kernel); 20,000 PCR 4 drivers; one PCR 7 driver-config
event with 1 MB data; a PCR 7 name of 500,000 characters; a 1 MB kernel command line event; 20,000 distinct PCR 4 actions
before shim (14.5 KB). In the verifier's own result (`test_probe_verifier.py`): a huge kernel command line, 20,000 PCR 8
events, and 20,000 IMA entries with 500-character names each give 15 KB. Largest per-check values were K-1 3.4 KB and
MB-2 5.1 KB (1,000 distinct PCR 14 events).

Not tested, so not claimed: a long list of MOK entries (SB-3 is capped by `SB3_LISTED` and `MAX_SIGNATURE_ENTRIES` by
reading), the EK certificate chain (`platform.ek_chain`; it comes from a chain the verifier validated, so it is bounded by
the trust store, by reading only), the IOMMU/runtime fields (attester-reported, K-5 and others; `iommu_groups`,
`rawio_holders` etc. are bounded by the evidence limits, not by this change), and quadratic time on a 100,000 event log.

## Other observations

- `measured.cut()` is applied to `a.path` in the K-1 and MB-2 texts that name an application (measured.py:619, 1223,
  1269 and checks.py:1076): I found no remaining uncut `a.path` in a text. Verified for a path before shim and between shim
  and GRUB (the tests do this too).
- Existing fixtures (`tests/fixtures/status-*.json`) show `boot_apps` without `boot_apps_total`: they are static inputs of
  the dashboard and pass. Anything that compares `evidence["boot_apps"]` to the full list for a log with more than 20
  applications will now differ; none exists in src/.
- Docs: KI-112's row still says "Open, measured". When RB112-1 is fixed, say that SB-2 was part of the same defect, and
  record the SB-2 measurement (98,110 events, 4.0 MB) next to evidence/dbx-verifier/output-size.txt.

## Verdict

The change does what it says for MB-2 and K-1: the lists are grouped and capped, the decisions still read the whole lists
(by reading the diff, and by 421 passing tests), grouping does not merge different problems in a harmful way, and I could not
hide a problem behind junk kinds. But KI-112 is not closed: SB-2 and the verifier's `boot.authorities` field still grow with
every PCR 7 authority event, giving a 4.0 MB check and a 5.0 MB signed result from a 10.5 MB log, and the new tests are
blind to it because they never flood PCR 7 authorities or run the verifier. Fix RB112-1 (apply `named()` to SB-2 and to
`boot.authorities`) and add the matching flood tests (RB112-2) before calling the bound "for any log"; until then KI-112 should
stay open for this part.
