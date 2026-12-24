# Window frame, motion and Alt+Tab: what is left (2026-12-24)

This branch holds the window part of the look (D-505 to D-507, KI-620, E-1010 to E-1013). It is not ready for `dev`: the frame is loaded into KWin, and no VM has started a desktop with it yet.
Delete this file with the last commit before the merge.

**Done:** the frame, the motions, Alt+Tab, the outline; two reviews; the repairs of what they and the first eight odd situations found, each tried in the base's own KWin without a VM (level UNIT).
`packaging/look/try-windows.py` finds all ten faults that were planted (a frame that paints nothing, without buttons, with small buttons, or missing; five in the motions, two in Alt+Tab).

**Before any merge, because it could make a PC unusable:** a frame that does not fit the base's KWin ends the desktop as soon as the first window with a frame opens (seen with a wrongly built one). The compile step
checks the libraries and symbols, and `try-windows.py` opens windows, but where the machine has no `/dev/udmabuf` it says "not tried" and only a release is refused. A developer build must be refused too, or get another
way to draw there. And the test that compiles the frame is skipped outside of the image build, which `.github/workflows/tests.yml` does not accept without a named reason.

**Left, in this order:**

1. Records that are older than the code: D-505 still says that the looks' `defaults` name the frame. It stands in `/usr/share/kde-settings/kde-profile/default/xdg/kwinrc` now, which the sign-in screen does not read, and a
   person's own frame survives a change between light and dark. After a visit to a look of KDE's its frame stays until the next login. Also `evidence/look-windows/README.md`, and a row E-1014 for the reviews and repairs.
2. `lab/edge-cases.py`, `the-windows-of-the-look`: slow the motions (`AnimationDurationFactor`) and ask for `activeEffects` after each step, as `try-windows.py` does; a person's own `library=org.kde.breeze` stays after a
   change between light and dark; the preview of Alt+Tab (`/usr/libexec/kwin-tabbox-preview`) opens; `TypeError|ReferenceError|Unknown File|not initialized` in its search of the log. The fake KWin in
   `tests/test_edge_cases_lab.py` (class `Windows`) needs the same.
3. Not tried: windows of X11 programs that resize themselves; whether GitHub's machines have `/dev/udmabuf` (without it the build does not open windows, and `lab/release_judge.py` refuses the release).
4. The rest of the attack with odd situations (known: the shadow blinks when a window loses the keyboard for less than 100 ms; a window that cannot be resized is not in the tests), all unit tests on the final state, then a run on the test PC (`on-this-build`: `the-windows-of-the-look`, `the-look-on-the-desktop`) and its pictures in light and dark.
