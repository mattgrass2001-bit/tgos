# Hand-off: the everyday programs (D-530 to D-534)

Nothing here merges into `dev` before the second review is complete, a run on a simulated PC has passed, and its pictures match the rest of the new look.

**State on 2026-12-25.** The five programs, Firefox on a new PC, the hiding, the pinned lists and the repairs of the first two lists of the second review are done, with unit tests ([packaging/apps/README.md](packaging/apps/README.md),
[the record](evidence/everyday-programs/README.md)). `dev` of 2026-12-25 (with PR 387 and PR 390) is in.

## Left

1. The other half of the review: the browser on a new PC, and files and accounts from before.
2. The run in `lab/github/request.txt` (GitHub's run 51708549331, on `48df9573`, started 2026-12-25 02:20 UTC; the Store's list of programs that are here came after it): the pictures (start menu, bar, the five programs, "Web Browser" before and after Firefox is there, light and dark) have to be looked at beside the other parts of the look.
3. Its results into the record, a row E-1068, and the levels in D-530 to D-534 and `docs/status.md`. Take the mark off the typing step in `docs/when-something-goes-wrong.md` only if that step was tried.
4. `zz.tgos.Installer.desktop` does not name `application/vnd.microsoft.portable-executable`, the kind that some programs give an `.exe` and KDE a `.sys` or `.ocx`. Add it, with a test.
5. Before the merge: empty `lab/github/request.txt`, fill the State column of `docs/edge-cases.md` (IN-06, UI-26, GL-06, and RR-10, RR-11, RR-34 once they are there), and delete this file.
