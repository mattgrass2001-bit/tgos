# The independent review of KI-250's and KI-251's fixes (2026-12-22)

A reviewer who had not written the fixes tried to break them in a worktree of its own: it read ostree's source, wrote probes against the program and put single old files back. It
reported one blocker, six things to fix and four notes. No crash and no wrong verdict was found, but the message said false things in several
states. All eleven were handled before the merge:

| | Finding | What became of it |
|---|---|---|
| F1 | The records that the decisions cite did not exist yet | this folder, and E-450 to E-452 |
| F2 | ostree leaves its mark also for errors after the boot menu was written; then "could not install the last update" was told while the update ran | nothing is told for ostree's clearing-up errors, nor when another version runs than at the last healthy start |
| F3 | On a system in another language the C library's "no space" is not English, so a full `/boot` was not recognised | the words are taken from the C library in the system's language |
| F4 | `/boot` was blamed when the disk was full, and also when it is no partition of its own | the one with less room is named; a `/boot` on the disk is the disk |
| F5 | "is full" stayed after room was made, and stood beside "0.1.9 is loaded" | "was full", and with an update loaded again: "The next restart tries it with what is loaded now." |
| F6 | "Updates try it again every day" is false with the daily update off, and for a package installed by hand | the notice says both |
| F7 | An unexpected error here would have stopped the older notices | nothing here can stop them; tested with four kinds of error |
| F8 | The reason can be lost without a trace | 30 s instead of 10 s for the journal, a line in the journal when it cannot be read, and the gaps are named in [D-210](../../docs/decisions.md#d-210) |
| F9 | A vaguer notice won when greenboot named a version that is no longer there | the known reason is told |
| F10 | `fallback="TITLE WITH SPACES tgos-enroll-key"` would have broken an owner's own `fallback` | only greenboot's `1` is changed |
| F11 | Old wording in KI-115, the guide, `image/README.md` and the status page; the dashboard's few lines had no test | corrected; the lines moved into `UpdatesView.news`, with a test |

Checked by the reviewer and found right: each new test's file fails on the old code; lines of another start, forged lines, control characters and very long reasons do no harm; without a
journal or with `systemctl` missing the older notices are still written; nothing in `src/tgos` reads `set fallback=`, and no verdict changes.
