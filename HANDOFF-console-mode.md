# Console mode: what is left

State of 2026-12-24, 23:40 UTC. Work paused here on purpose. Nothing of this is on `dev`, and nothing may merge until the list below is done. This file goes away with the merge.

**Where it stands.** A review found 52 problems, and a second check confirmed all of them. The repairs are written for all but the test gaps. They are **not proven yet**: the unit tests of the repairs are missing,
and no lab run has seen this code. What was tried, in the base's real KWin 6.8.4 in a container (VIRTUAL, made-up games): quitting closes only the game and leaves a browser open; a game started inside a store;
a game that never opens; one that hangs, with "Force quit"; a password window in between; a game opened outside of console mode.

**Left, in this order**

1. `tests/test_console.py`, `tests/test_pad.py`: 8 tests fail because the behavior changed on purpose (games start through the service, HDR and VRR ask too, the signal `Kind`). Update them.
2. A test for each repair, shown to fail on the old code (`9dd2df07`): the picture's way back (tried again, HDR, VRR, wrong screen name, a timer that fires during a second change), `updates()`, `security()`, `unit()`, `stop()`,
   `play()` only from the service's own list, `left_out`, `stranger()`, the signs of each maker, Start, the watch on `/dev/input`, `service.main()` and `pad.serve()` with a stand-in for the lock.
   Also one for the QML files: no `id` may have the name of a property in the same file. An `id: early` hid the property `early`, so "Quit Hades?" read "Hades is still starting".
3. `lab/console/monkey.qml`: the new states `sure` and `leaving`. `lab/edge-cases.py`, cases D-450 and D-451: the stand-in launcher is installed as `steam.desktop` now, "Desktop" asks first, the service's log is read by its unit,
   turning off and restarting, a controller that is plugged in while the console is open, another program that stays open.
4. Look at every page once more: settings, Wi-Fi, Bluetooth, TV and picture, typing, long names, the signs of PlayStation and Nintendo controllers.
5. A lab run of this branch, the performance test with 5 starts, long runs with random presses.
6. The new `docs/console-mode.md` (with the short list of what only a real PC can answer), decisions D-450 onward, rows E-890 onward, `evidence/console-mode/`, known issues KI-525 onward, `docs/roadmap.md` section 18.
7. A review and an attack by someone who has not seen it, then the merge.

**A limit to write down:** a program that already runs as the same person can take the service's place, so the page Security is only as trustworthy as the person's own session. The remote check is what counts.
