# Hand-off: the everyday programs (D-530 to D-534)

Unfinished. Nothing here merges into `dev` before the review is complete, a run on a simulated PC has passed, and its pictures match the rest of the new look.

**State on 2026-12-24.** The five programs, Firefox on a new PC, the hiding and the pinned lists are done ([packaging/apps/README.md](packaging/apps/README.md),
[the record](evidence/everyday-programs/README.md)). A second review gave two of its four lists. The first (image and tidying) is repaired, except the point about Kate below. The second (words, tests,
looks) is half done. Two lists, the browser on a new PC and files and accounts, were not finished and have to be run again.

**The last commit is a work in progress.** `open-installer`, `web-browser`, `small-window`, the two `zz.tgos.*.desktop` files and the drawing of `edit-clear` are changed, but only checked for syntax. `tests/test_look_apps.py`,
`tests/test_edge_cases_lab.py` and `lab/edge-cases.py` still name the old window titles ("This program is packed for another Linux", "This program is for Windows", "Programs come from the Store", "This file belongs to a
Windows program", "Add a Program") and fail until they follow. The whole suite was stopped about half way, before this commit; `tests/test_why_game.py::test_what_a_player_reads_is_written_down` failed in it and has to be looked at.

## Left from the second list

1. Calculator: `edit-clear` is the backspace shape now. Missing: a test that it differs from `dialog-cancel`, and a picture of the Calculator.
2. `open-installer`: tests for the new answers (Steam's and Lutris's packages, GeForce NOW, Roblox Studio, Minecraft Dungeons, `.docm`, TGOS's list of games), and that no answer leads to a program the Store hides.
   Check that `tgos-dashboard --page=games` opens the list.
3. The size of the first download is 1.1 GB with NVIDIA graphics: the window says so, `docs/install-and-recovery.md`, D-531 and the record still say 700 MB.
4. `names.py`: Calculator in Japanese (電卓) and Norwegian (Kalkulator), Videos in Greek, Hungarian, Bulgarian and Estonian.
5. Unit tests that run `main()` of `web-browser` and `open-installer` with a stand-in for `gi`, and a check in the build that every program, file and page named in our lists exists. A second review planted 81 faults, and the tests missed 73.
6. Lab: "All apps" holds only the rows in sight, so names have to be collected while scrolling. The hotel page has to come from the lab's host (`10.0.2.2`), because NetworkManager's check does not go to `127.0.0.1`.
   Prove a program by its window's title, not by `pgrep`. The `pkill` line stops its own shell: write `[l]ibexec/tgos/web-browser`.
7. Kate: for an account that used it before, write it down as its choice for text files and keep it in the start menu (`apps-for-this-account`, D-532).

## After that

- The other two lists of the review, then a row for the review (E-1067) and one for the runs (E-1068).
- One run `on-this-build` with `the-everyday-programs-of-a-new-pc`, `typing-japanese-korean-and-chinese`, `packages-of-ones-own-beside-the-everyday-programs`, `a-program-that-crashes` and `the-look-on-the-desktop`, with pictures in light and dark:
  start menu, bar, the five programs, "Web Browser" before and after Firefox is there. An earlier run of the first two cases, on older code, was still waiting for a machine.
- The Store's list of programs that are already here needs `org.kde.koko`, `org.kde.haruna`, `org.kde.elisa`, `org.kde.okular` and `org.kde.kalk`.
- Before the merge: empty `lab/github/request.txt`, fill the State column of `docs/edge-cases.md` (IN-06, UI-26, GL-06, and RR-10, RR-11, RR-34 once they are there), and delete this file.
