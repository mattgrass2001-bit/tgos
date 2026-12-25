# Hand-off: the everyday programs (D-530 to D-534)

**State on 2026-12-25.** They are in `dev`, with unit tests: the five programs, Firefox on a new PC, the answers for installers, the hiding, the pinned lists, and the repairs of the first half of a second review
([packaging/apps/README.md](packaging/apps/README.md), [the record](evidence/everyday-programs/README.md)). Both editions of the image build with them. Until the points below are done, they are in no released version ([KI-477](docs/known-issues.md)).

## Left

1. The run on a whole build. For `lab/github/request.txt`:

   ```
   evening on-this-build the-everyday-programs-of-a-new-pc
   words on-this-build typing-japanese-korean-and-chinese a-program-that-crashes
   layers on-this-build packages-of-ones-own-beside-the-everyday-programs the-look-on-the-desktop
   ```

   GitHub's run 51708549331 has the same cases on an earlier state (`48df9573`). Its pictures (start menu, bar, the five programs, "Web Browser" before and after Firefox is there, light and dark) have to be looked at beside the other parts of the look.
2. The other half of the review: the browser on a new PC, and files and accounts from before.
3. The results of both into the record, a row E-1068, and the levels in D-530 to D-534 and `docs/status.md`. Take the mark off the typing step in `docs/when-something-goes-wrong.md` only if that step was tried.
4. The State column of `docs/edge-cases.md` for RR-10, RR-11 and RR-34, once those rows are there.
5. The buttons "Show ..." of `open-installer` and **Open the Store** in the browser's window open a program's page with `appstream://ID`. On a virtual PC whose Store had just been opened for the first time that address led to the page "Explore" and not to
   the program. Try it there, and `bazaar --search-for=NAME` as the other way.
6. Then take the everyday programs out of KI-477 and delete this file.
