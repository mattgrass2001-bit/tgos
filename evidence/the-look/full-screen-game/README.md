# What the desktop draws behind a full-screen game (KI-724)

Measured on 2026-12-29 in a container with the real KWin and Plasma 6.8.4 of the pinned base, without a graphics card, at 60 pictures a second (UNIT). KWin writes down each picture that it makes (`KWIN_LOG_PERFORMANCE_DATA=1`), and the pictures
during the time in question are counted. No real game was played, and nothing here says how many frames a game wins.

| Arrangement | Before the repair | After it |
|---|---|---|
| The ring of a program that starts and never shows a window, 30 s: `bench/uiperf.py alone` | 953 pictures ([ring-before.json](ring-before.json); it was measured while the limit was still 3) | 15 ([ring-after.json](ring-after.json)) |
| A mark that turns without an end, 30 s: [endless-mark.sh](endless-mark.sh) | 1799 ([endless-mark-before.txt](endless-mark-before.txt), "behind the game, later") | 0 ([endless-mark-after.txt](endless-mark-after.txt)) |
| The same mark with a second screen, after the repair only: [two-screens.sh](two-screens.sh) | | 239 in 4 s while the game is on the other screen, 0 in 6 s on the screen of the bar, 240 in 4 s with a small window in front of it ([two-screens-after.txt](two-screens-after.txt)) |

The endless mark is the one of a network that connects. A container has no network to connect, so the file of the panel was changed for these runs: in `org.kde.plasma.volume/contents/ui/main.qml` the mark's `visible: net.sign.connecting` was `true`.
The game is a window of [full.py](full.py), which draws once. The two scripts ran inside the session of the container; `picture`, `windows` and `/run/kit` belong to it and are not in the repository.

## Limits of the repair

- It asks whether a window is in the full-screen state, not how large it is. Behind a game in a borderless window of the screen's size the marks go on.
- The status button writes down which screens are covered. On a bar without that button nothing stands still.
- A notice that stands above the game has its turning mark stopped as well.
