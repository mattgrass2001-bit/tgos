# Review of the records (case H)

An independent reviewer (Opus) checked the README against the raw files, D-176 and the code; a second agent (Sonnet)
tried to refute each point.

| # | Point | Verdict | Done |
|---|---|---|---|
| 0 | The README quoted "tracefs not found", which no record holds; the consoles show "Failed to start cardwired.service" | confirmed | Corrected |
| 1 | "No restart" in step 5 without the time watched | confirmed | The windows are given (about 8, 24, 29 and at least 22 s), with the lines that show it |
| 2 | Limits missing: no power cut or reset, path B, `tgos_left`, no control without PR 219, one run each | confirmed | All listed; path A named |
| 3 | Step 4: "already 0.1.8 first" hid how it happened | unsure | Written out with greenboot's lines |
| 4 | Step 1 cited a file that shows the count cleared, and left out the files with the facts | confirmed | The right files and times; the uncounted gaps given |
| 5 | Step 5's single version and R1–R3 rested on files not linked; start 1's -2 was inferred | confirmed | Linked; the inference said |
| 6 | Step 3's "why" did not match the code path, and 0.1.8's id was in an unlinked file | confirmed | Reworded; linked |
| 7 | "Reviewed before the run" had no record, and "written before the run" could not be checked | confirmed | [review-scripts.md](review-scripts.md); the script's hash and time against the run's start |
