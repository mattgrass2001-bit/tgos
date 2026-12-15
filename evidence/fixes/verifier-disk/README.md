# The development verifier's disk use is bounded (E-217, D-108)

**Level: UNIT.** In a cloud container on `dev`, 2026-12-15. Threat model section 4.5, "D: fill the verifier's disk".

## What was wrong

`tgos verifier` kept every appraised evidence body (up to 32 MiB as sent) and every signed result in `<state>/results/`,
and wrote a line to `<state>/audit.jsonl` for every session, appraisal and refused request. Nothing limited either. A
software TPM with its own CA is enough to get sessions and appraisals, and a refused request needs nothing: one client
address stored 1.6 GiB in 30 s in round 4b ([measurement](../round4b/protocol/psess_appraisal_load.txt)).

## What changed

In `src/tgos/verifier/service.py` and `src/tgos/cli.py` ([D-108](../../../docs/decisions.md#d-108)):

- `ResultStore` keeps `<state>/results/` under `STORE_LIMIT` (1 GiB; `tgos verifier --store-limit MiB`). It counts the
  directory when the verifier starts and removes the oldest files first. A file it cannot remove stays counted; if no
  room can be made, nothing is written. An evidence body larger than the whole limit is not kept, and nothing is removed
  for it.
- The audit record of each appraisal says whether its evidence and its result are still kept (`evidence_stored`,
  `result_stored`).
- `audit.jsonl` is renamed to `audit.jsonl.1` before a line would take it past `AUDIT_LIMIT` (64 MiB), and `AUDIT_KEEP`
  (3) old files are kept. Every audit field is cut to 300 characters and 10 list items.
- `GET /v1/verifier` names the limits (`store_limit`, `audit_log`), and the start line prints them.

The appraisal itself, its checks and its verdict are unchanged.

## Evidence

- `tests/test_verifier_disk.py`, 20 tests: 12 attestations under a 400 KiB limit stay under it and keep the newest;
  files from before a restart are counted and the oldest goes first; a body larger than the limit is not kept and
  removes nothing; the store's own rules (a rewrite counted once, a failed write, a file removed or made unremovable by
  someone else, no room); the audit log rotates, each file stays under its limit, also for 400 refused HTTP requests;
  one audit line stays small whatever a client sent; the limits in `GET /v1/verifier`; `--store-limit` in MiB, and a bad
  value is a usage error. All 20 fail on the code before ([tests-on-old-code.txt](tests-on-old-code.txt)).
- [planted-faults.py](planted-faults.py): 23 faults, each in one place of a copy of `src/`; all 23 caught, and the
  control passes ([planted-faults.txt](planted-faults.txt)).
- [disk-use.py](disk-use.py): 40 honest attestations, each padded to about 2 MiB, then 3,000 refused requests through the
  real HTTP front end ([disk-use.txt](disk-use.txt)):

  | | `results/` | audit files |
  |---|---|---|
  | before (limits not in the code) | 80 files, 87,801,880 bytes | 1 file, 436,680 bytes |
  | after, limit 32 MiB and 64 KiB | 31 files, 32,943,994 bytes (limit 33,554,432) | 4 files, 242,216 bytes (limit 4 × 65,536) |

- Independent review: [review/REPORT.md](review/REPORT.md) (five lows fixed, one recorded).
- The whole unit suite passes (see the E-217 row in DEVELOPMENT.md).

## What this does not show

- Only in-process and over loopback in one container (UNIT), not with the lab's verifier unit or on a separate machine.
- Other writers on the same file system can still fill it. CPU and memory per client are limited by the other limits
  of [attestation-protocol.md](../../../docs/attestation-protocol.md#21-limits), not by this change. A public verifier
  still needs a proxy with its own limits ([KI-31](../../../docs/known-issues.md)).
