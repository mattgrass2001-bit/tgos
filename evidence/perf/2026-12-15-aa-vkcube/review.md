# Independent review of E-128: both rounds

Two rounds on 2026-12-15, each by reviewers who did not write the change, run as one workflow per round. Every finding went
to a skeptic who tried to refute it by running or reading again what it rested on. The reviewers worked in scratch folders
and changed nothing in the repository. Verdicts: C = confirmed, R = refuted. Severity as the reviewer gave it.

## Round 1: three reviewers (the code fix; the numbers against the raw logs, with their own code; the method and the wording)

| ID | Sev. | Finding | V. | What was done |
|---|---|---|---|---|
| C1-1 | fault | The two-pass scrub (general pattern, then `HOME`) left the name of a `HOME` below `/home/GROUP/NAME`, or with a space or a colon; `dev` removed it | C | One pass, `HOME` first (round 2 finished it) |
| C1-2 | fault | `display_path` run from `/`, `/var` or `/home` wrote `home/NAME/...` as a relative path (there before this change) | C | Fixed, test, planted fault R05 |
| C1-3 | nit | `/export/home/NAME` came out as `/export~`; the new test failed with a temporary folder below a home-like path | C | One pass; checked with such a folder |
| C1-4 | nit | The "longer first" order of `HOME` and its resolved form was tested only through the PC's `/srv` link | C | Test with a `HOME` that resolves to its own parent; planted fault S06g |
| C1-5 | nit | The general pattern ate the quote or comma after a name | C | `_NAME` no longer ends in punctuation; tests; S06e |
| R1-1 | blocker | **The 12 tar headers of `raw-logs.tar.xz` held the PC's local account name** (owner and group); the branch was pushed | C | Archive rebuilt without owner names; branch squashed and force-pushed (round 2 found the squash had not been done yet when the record said so) |
| R1-2 | fault | "Nobody was using the PC" rested on an idle check six minutes before the run | C | Reworded to what was seen |
| R1-3 | fault | "The slowest frame differs because of one run of A" was wrong: without it p is still 0.039 | C | Rewritten |
| R1-4 | nit | "Within 0.002 %" and "0.015 %" were rounded down | C | Corrected (round 2 went further) |
| R1-5 | nit | "Every connector" read disconnected: the writeback connector reads `unknown` | C | "Every DP and HDMI connector" |
| R1-6 | nit | The load was "the same" in both groups: 2.69 against 2.54 | C | Both means given |
| R1-7 | nit | The run's `bench/` tree was no longer the one of the commit carrying the folder | C | Reworded |
| M1 | fault | The explanation of the rows without a verdict was incomplete: `A` had the first and the last run; MangoHud's CPU load rose at the end | C | Rewritten |
| M2 | fault | Rule 4 let a PHYSICAL run with no monitor stand for what players see | C | Rule 4 amended; D-054 points to it |
| M3 | fault | The run cannot tell which definition MangoHud 0.8.4 uses for its average | **R** | The skeptic showed it can: the mean of the `fps` column was 240.05 or more in 6 runs, MangoHud printed 240.0 |
| M4 | fault | The probe numbers had no evidence file; the measurement document gave a cause for the 20 fps | C | Probes made again and kept in `probes/`; cause left open |
| M5 | fault | The setup record holds no driver and no MangoHud version; the versions in the README are not in the folder | C | Said in the README, KI-79 and section 3.3 (round 2 corrected the cause) |
| M6 | fault | The `bench/` tree sentence | C | Same as R1-7 |
| M7 | nit | "Nobody at the PC" | C | Same as R1-2 |
| M8 | nit | 1.0 % against 1.0 % hid that the change (0.95 %) was below the noise guard; only the 1 % low could differ | C | Said |
| M9 | nit | `docs/brief-coverage.md` still said frame times were never measured with a graphics card | C | Updated |
| M10 | nit | "Only a TGOS session" shows the two faults: it is Fedora Atomic's link and the Steam package | C | Reworded |

21 confirmed, 1 refuted. A reviewer re-ran both probes (19.7 fps with FIFO, 28,998 fps uncapped, 12.9 MB per 5 s) and
recomputed every number of the record from the raw logs; all matched.

## Round 2: two reviewers (the fixes in the code; the record and the archive)

| ID | Sev. | Finding | V. | What was done |
|---|---|---|---|---|
| C2-1 | fault | A full stop after `HOME` (end of a sentence) kept a nested home's name, and a folder named after `HOME` (`HOME-games`) kept it too; `dev` removed both | C | `HOME` takes the rest of a name, but not a final full stop; tests; S06d |
| C2-2 | nit | A home's name with a quote, comma or bracket inside was cut there and its tail recorded | C | `_NAME` stops only at the end of a name; test; S06i |
| C2-3 | nit | `display_path` still wrote other people's homes, `/run/media/NAME` and a `HOME` that is not the person's own as relative paths | C | Now decided by the scrub; tests; R05, R06 |
| C2-4 | nit | No test for the usual case (a short relative path from inside the home) or for `HOME=/` | C | Tests; R06, S06h |
| C2-5 | nit | "Their order no longer decides anything" was wrong for a `HOME` that resolves to its own parent | C | Reworded; test; S06g |
| R2-1 | blocker | The record said the branch was squashed; five commits on it still held the old archive | C | Squashed and force-pushed before the pull request; checked with `git rev-list` |
| R2-2 | fault | The missing driver and version line was blamed on MangoHud; the harness never asks for MangoHud's versioned log (`log_versioning`) | C | Reworded everywhere; `log_versioning` noted as [UNTESTED] in KI-79 |
| R2-3 | fault | A merge with the newer `dev` keeps a sentence that says 0.8.4 was never run, and conflicts in three files | C | Rebased; the sentence now names E-128 |
| R2-4 | nit | The larger variation is 1.005 %, so 1.01 %, not 1.00 % | C | Corrected |
| R2-5 | nit | Without `A`'s first and last run, the average's p falls to 0.019: dropping runs moves p both ways | C | Said |
| R2-6 | nit | Section 3.2 advised a warm-up for the ends of the session, which was not shown to help | C | Reworded |
| R2-7 | nit | D-054 and rule 4 disagreed | C | D-054 amended |
| R2-8 | nit | The evidence index left out `probes/` and the run script | C | Added |
| R2-9 | nit | The count of findings could not be checked from the repository | C | This file |
| R2-10 | nit | "Within 0.003 %" for the average is below the resolution of MangoHud's one decimal | C | "The same to its one decimal" |
| R2-11 | nit | "The fix as merged" on an unmerged branch; "they fail on dev's code (5 tests)" counted two older tests | C | Reworded |

16 confirmed. One reviewer briefly wrote two scratch files into another reviewer's scratch folder and moved them out; nothing
in the repository was touched.
