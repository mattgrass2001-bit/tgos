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
   Before that run, repair one step of the first case: after the agreement on the hotel's page it looks 15 seconds later for "Getting Firefox", and a quick download is over by then. It should look every second, take an installed Firefox as well, and remove it again for the steps after it.
2. The rest of the second review. Done on 2026-12-29, in a container with the base's own systemd, NetworkManager and Flatpak and the real download: a new PC without a network, behind a hotel's page, links opened before Firefox is there, ten links at once,
   signing out in the middle. One repair came of it ([the record](evidence/the-look/small-faults.md)), and five rare faults are in [KI-713](docs/known-issues.md). Not tried: a store that is slow or fails, a full disk, two accounts, accounts from before, removing Firefox and adding another browser.
3. The results of both into the record, a row E-1068, and the levels in D-530 to D-534 and `docs/status.md`. Take the mark off the typing step in `docs/when-something-goes-wrong.md` only if that step was tried.
4. The State column of `docs/edge-cases.md` for RR-10, RR-11 and RR-34, once those rows are there.
5. The buttons "Show ..." of `open-installer` and **Open the Store** in the browser's window open a program's page with `appstream://ID`. In the container that was right four times out of four; `bazaar --search-for=NAME` gives only a list of results. One look at it in the run of point 1 is enough ([KI-653](docs/known-issues.md)).
6. Then take the everyday programs out of KI-477 and delete this file.
