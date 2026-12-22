# The independent review (2026-12-22)

A reviewer who had not written the change (an agent with a checkout of its own) read the diff, compared the old and the new program
on 80,000 generated inputs, ran 6,000 generated PC histories, drove the real window under Xvfb with scripted answers, and put 84
faults into the code. No high finding. Its findings and what came of them:

| No. | Finding | Result |
|---|---|---|
| UP-1 (medium) | With 0.1.8 started from the boot menu, the first button on the page restarted into 0.1.9, the version just left; the question named no version | Fixed: no restart button while the running version is the one to keep, and the question names what starts |
| UP-2 (medium) | "Later" after going back: if the daily update loads a newer version before the restart, that one starts, and the version gone back to is no longer on the PC (read in ostree's source) | The page and the question say to restart before the next daily update; the limit itself is [KI-180](../../../docs/known-issues.md) |
| UP-3 (medium) | "TGOS was updated ... you can go back" was promised where the page then says no (after a hold, between images, with one version on the PC) | Fixed: the notice says that the page tells whether the PC can go back |
| UP-4 (medium) | After 0.1.9, back to 0.1.8 (which notes nothing) and then 0.1.10, the notice named 0.1.9 as the version before | Fixed: a noted version that is no longer on the PC is not used |
| UP-5 (low) | "updated" is told at one start only; without a login to the desktop at that start it is never told | Kept, named in D-156 |
| UP-6 (medium) | The page was not read again by Refresh, by a notice's click with the page on the screen, or when a running update ended | Fixed: all three; every 15 s while an update runs |
| UP-7 (low) | After greenboot went back, the page offered to skip a version that updates skip already | Fixed: "There is nothing to do" |
| UP-8 (low) | An answer to a question while a measurement ran did nothing, silently | Fixed: no measurement starts behind a question, and a busy window says so |
| UP-9 (low) | A read that began before going back could show the old state afterwards | Fixed: it is dropped and the page read again |
| UP-10 (low) | A double click opened two questions | Fixed |
| UP-11 (low) | A restart was offered while an update ran | Fixed |
| UP-12 (low) | "Cannot be told" was shown as "an update runs" | Fixed |
| UP-13 (low) | A wrong heading when only the list could not be written | Fixed: "Going back did not finish", then the program's words |
| UP-14 (low) | The text of `status` changed for two damaged files: a list that is `null` is now called damaged; `update-source.json` that is no object ended without the running version | The first kept (it is true); the second fixed |
| UP-15 (low) | Wording: the autostart entry's comment, "two versions" in the password window, a held PC's line | Fixed |

What held in the reviewer's runs: `back`, `back-now` and `record` gave the same output, exit code, list, boot order and commands as
before on all generated inputs, apart from the new kind `updated`. In 1,063 runs of `back-now` it did what the page had said. The
polkit action matches only `back-now` (read in pkexec's source), and needs an administrator's password as before.

Not checked by the reviewer: a real rpm-ostree, greenboot, polkit or logind, KDE's windows, libadwaita after 1.5, an image build.
The fixes were checked with the tests and faults of the [record](README.md#tests), not by a second review.
