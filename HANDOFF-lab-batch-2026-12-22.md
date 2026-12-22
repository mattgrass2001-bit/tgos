# Hand-off: the lab batch of 2026-12-22 (cases A to G), paused

The owner asked for the PC to himself at 03:59 UTC on 2026-12-22. The lab work stopped then. Nothing of the lab runs:
no VM, no software TPM, no build.

## Done

- The lab build of `dev` at `c0e5c10` (`localhost/tgos:pin-c0e5c10` in the lab container); its GitHub image run passed.
- The base: `tgos-dev` updated from 0.1.8 to `c0e5c10`, migrated, pinned; the VM snapshot `c0e-ready`.
- Case A (E-370): 20 protected starts, all `composefs-verity:`. Records merged into `dev` as PR 212
  (`evidence/fixes/status-torn-reads/vm/`).

## Stopped in the middle

Case C (KI-186), on `c0e5c10`: the partial records are in
[evidence/fixes/real-systemd/vm-ki186/run-1-paused/](evidence/fixes/real-systemd/vm-ki186/run-1-paused/).

- C1 is done: `hello` layered on the snapshot `cb3-ready`; the older deployment with it is `c887ba23…`.
- C2 is done: the build loaded by `rpm-ostree rebase`, the failing check for its starts, 2 minutes, `poweroff`.
- C3 had just begun. The update's first start answered at 03:39:04 (deployment `59e94322…`).
- The batch was stopped at 03:59. The script's EXIT trap stopped the VM with `lab/vm-stop.sh --force` (a hard stop).
- C3's records are not kept, so case C must run again from the start: `caseC.sh` reverts `cb3-ready` itself.

## Left

They are in this order, on `c0e5c10` unless said otherwise. The scripts are installed in `/srv/tgos-lab/run/` in the
lab container, and are copied in [evidence/fixes/real-systemd/vm-ki186/](evidence/fixes/real-systemd/vm-ki186/)
(`caseC.sh`, `queued-scripts/`). Each script had an independent review before the run, and its findings are applied.

1. Case C (KI-186) again: `SHA=c0e5c108132d308fe13e95c2cfae3f00226c7358 caseC.sh`.
2. Case E (keep-version, PR 207): `SHA=… SNAP=c0e-ready caseE.sh`.
3. Case D (updates page, PR 189): `SHA=… SNAP=c0e-ready caseD.sh`. It builds a lab-only 0.1.9 version in a scratch
   worktree. That version is never committed.
4. Case B (E-269 pacing): `SHA=… caseB.sh` (RUNS="P QN QO"). It builds LAB ISOs into the lab's images folder and deletes
   them at its end.
   - The remaining batch: `batch-run.sh` (it runs A, C, E, D, B; remove A from its list).
5. Case F (E-372, PR 210) and case G (E-373, IMA and modules) on a newer build:
   - the newest `dev` that has PR 210, and PR 213 (K-12) if it has merged by then, whose GitHub image run passed;
   - build it with `lab-build.sh`, then `dev-base.sh` with a new snapshot;
   - then `caseF.sh` and `caseG.sh` with that SHA and snapshot;
   - say in the README whether K-12 was in the build.
6. For each case: a new `wip/` branch from `dev`, the records, a README with the commit built, a records review, and a
   report to the coordinator.

The 8 GB cap stays, with one VM at a time.
