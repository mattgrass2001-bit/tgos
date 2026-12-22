# The updates page (PR 189) in a lab VM: the notice, the status, the page, and "Go back" (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM), from the snapshot `c0e-ready`
(`dev` at `c0e5c10`, built in the lab; build facts: [../../status-torn-reads/vm/build/](../../status-torn-reads/vm/build/)),
updated to a **lab-only** 0.1.9 build of the same commit: only `src/tgos/__init__.py` changed, never committed
([run-2/build/lab019-diff.txt](run-2/build/lab019-diff.txt)), served signed at the same address. Run on 2026-12-22. Nothing
here was seen on a PC. Script: [caseD.sh](caseD.sh). Run 1 stopped at the script's own check of `bootc upgrade`'s output
([run-1-stopped/](run-1-stopped/)); run 2 is the case ([run-2/](run-2/), log [run-2/caseD-run2.log](run-2/caseD-run2.log)).

| Step | Seen | |
|---|---|---|
| The update | `bootc upgrade`: "Queued for next boot: … Version: 45.20261207-tgos.0.1.9"; staged digest `sha256:10713dea…`, the one served ([run-2/D1-switch.txt](run-2/D1-switch.txt)) | |
| The first start's notice | `/run/tgos/update-notice.json`: `"kind": "updated", "left": "0.1.8", "now": "0.1.9"`; `tgos --version`: 0.1.9 ([run-2/D1-notice-and-status.txt](run-2/D1-notice-and-status.txt)) | **pass** |
| The next start's notice | `"kind": "none", "left": "", "now": "0.1.9"` ([run-2/D2-notice.txt](run-2/D2-notice.txt)) | **pass** |
| `tgos-failed-updates status --json` as the user | JSON, rc 0: "running": "TGOS 0.1.9", and the address it follows named as not a published one | **pass** |
| `tgos-dashboard --screenshot … --pages updates` in cage | two pictures, [updates-window.png](run-2/D1-shots/updates-window.png) and [updates-full.png](run-2/D1-shots/updates-full.png): "This PC runs TGOS 0.1.9", "Go back to TGOS 0.1.8…" ([run-2/D1-screenshot.txt](run-2/D1-screenshot.txt)) | **pass** |
| `pkexec … back-now DIGEST CHECKSUM` | the prompt "==== AUTHENTICATING FOR org.tgos.updates.back ====" and "Authentication is required to go back to this computer's older TGOS version, or keep it, and skip the newer one"; no password was typed, so it ended at the time limit (rc 124) ([run-2/D1-pkexec.txt](run-2/D1-pkexec.txt)) | **pass** (the text) |
| "Go back" (the button's privileged step, `back-now`, as root) against `ujust tgos-updates back`, each from the snapshot after the update | both: "Done. Restart the computer now: 45.20261207-tgos.0.1.8 … starts", rc 0. The states after each and at the next start differ only in times and boot ids ([run-2/D3-compare.txt](run-2/D3-compare.txt)) | **pass** |

The pictures were looked at: they show the lab's own registry address and nothing personal.

## What this does not show

- Anything on a PC, or a real 0.1.9 release: the version label is the only change.
- The page's "Go back" button clicked in the window: its privileged step was run as root, as the button runs it after
  polkit's prompt.

## Records review (release thread, 2026-12-22)

Each row was checked against its file: the notice of each start, the status JSON, pkexec's text and its exit by the time
limit, and [run-2/D3-compare.txt](run-2/D3-compare.txt), whose only differences are `failed_at` and the boot ids and times.
The two pictures were looked at again: the lab's registry address, no name, no path of a person.
