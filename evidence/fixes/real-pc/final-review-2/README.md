# Second final review of 0.1.8 (HANDOFF-0.1.8.md, step 10), 2026-12-15

**Level: UNIT, some points THEORETICAL.** Two independent reviewer agents, which wrote none of the code, reviewed the change
since the first final review ([REVIEW-2026-12-15.md](../REVIEW-2026-12-15.md), tree `335cd30`) up to candidate 3,
`3e08846`, in a cloud container, without VMs or a TPM. Their reports are kept as written, apart from one public e-mail
address in B.md, now written without its domain. Their scripts are in [A-scratch](A-scratch/) and [B-scratch](B-scratch/).
The copies of greenboot's source and of the image roots that they built are left out.

| Part | Scope | Verdict | Report |
|---|---|---|---|
| A | `src/tgos/tpm`, `policy`, `verifier`, `evidence.py`, `eventlog`, `agent`, `cli.py`, `status`, `data/tpm-roots` | **Ready**: no critical, high or medium finding | [A.md](A.md) |
| B | `image/` (root-run helpers, units, udev rules, `just` recipes, build checks, installer), `data/`, `packaging/`, `games.py`, the dashboard | **Ready**: no critical or high finding; B-1 (medium) to fix before the release run | [B.md](B.md) |

## What was done about each finding

| Finding | Severity | Done |
|---|---|---|
| A, condition | - | The PHYSICAL re-check of the EK rules with the fix of KI-90: done, `met` and `physical` (E-142, [record](../../../physical/ek-rules-2026-12-15.md)). |
| A-1 | low | Fixed: `data/tpm-roots/README.md` names the exception of D-066 and the files that `INTEL_ON_DIE_ANCHOR_KEYS` is tied to. |
| A-2 | low | Fixed: `docs/status.md` and `docs/security-invariants.md` name E-140 to E-142 instead of "needs a re-check". |
| A-3 | low | Recorded as [KI-91](../../../../docs/known-issues.md) (fails closed); fixed on `dev` for 0.1.9 by E-212 ([record](../../ki91-leaf-keyusage/README.md)). |
| B-1 | medium | Fixed: `image/build/build.sh` installs `usr/lib/greenboot/green.d/*` with 0755 and stops the build if the hook is not executable; `tests/test_failed_updates.py::test_every_file_kept_executable_is_installed_executable` runs build.sh's own `case` over every file kept executable in git (fails on the old line with `0644 ./usr/lib/greenboot/green.d/50-tgos-failed-updates`). Before this fix, D-036 and KI-55 did nothing in a built image. |
| B-2 | low | Recorded as [KI-92](../../../../docs/known-issues.md); fixed on `dev` after the release (E-172, [record](../../review-2-followups/README.md)). |
| B-3 | low | Recorded as [KI-93](../../../../docs/known-issues.md); fixed on `dev` after the release (E-171, [record](../../review-2-followups/README.md)). |
| B-4 | low | Passed to the thread that owns the dashboard's games page (a tooltip that stops mid-sentence, `src/tgos/dashboard/app.py`). Text only. |
| B-5 | low | Passed to the games thread (`data/games/anticheat-test-environments.yaml` and a default note in `src/tgos/dashboard/model.py` still say that Fortnite has no recorded run; E-122 recorded it). Text only; it says less than is shown, not more. |
| B-6 | low | Corrected in [D-061](../../../../docs/decisions.md#d-061): the wait at a shutdown can last about 165 s, about 285 s with the removal. |
