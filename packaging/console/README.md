# Console mode: its files

What [console mode](../../docs/console-mode.md) is made of. The image build runs `install.sh`, as it does for every folder here. **A version without console mode is a build without this folder:** the desktop starts as Plasma's own units say, nothing else refers to it, and the code in `src/tgos/console` then lies there unused.

| File | What it is |
|---|---|
| `qml/Main.qml` | The window: a sheet of 1920 by 1080 points, scaled to the screen. Every press comes in here, whether from a controller or a keyboard, and goes to what is on top |
| `qml/Intro.qml`, `Dial.qml`, `dial.frag` | The ring on the way in and out: the first window, which is there while `Main.qml` is being made, the ring, and how it is drawn. `install.sh` translates the drawing for the graphics card with the base's `qsb-qt6` |
| `qml/Home.qml`, `Library.qml`, `GamePage.qml`, `Starting.qml` | The home screen, every installed game, the page of one game, and what stands there between Play and the game |
| `qml/Scene.qml`, `Backdrop.qml`, `Name.qml` | The picture of a game and its name, which stay while the home screen, the page of the game and its start take each other's place |
| `qml/Hints.qml`, `Hint.qml`, `Sign.qml` | What the buttons do now, at one place for all pages, lists and questions. Each says its own in `hints` |
| `qml/Menu.qml`, `Question.qml`, `Choice.qml`, `Typing.qml`, `Toast.qml`, `Leaving.qml` | What lies over them: the menu, a question, a list to choose from, the keyboard, a short notice, the PC on its way to off |
| `qml/Scrim.qml`, `Panel.qml` | What the menu and the settings have in common over a program: the shade toward the panel, and its ground |
| `qml/Over.qml` | The menu over a running game, and all that opens from it, in a window of its own that takes no keys, so the game stays the window in use ([D-616](../../docs/decisions.md#d-616)). `Main.qml` moves its contents there and back |
| `qml/Above.qml` | The short notice once more, in a window of its own that lies over a running game for as long as the notice shows ([D-608](../../docs/decisions.md#d-608)). Loaded only while no desktop is there |
| `qml/Meter.qml`, `Sensors.qml`, `pictures.js` | The performance overlay over a game, in a window of its own, what it reads from KDE's sensors, and the script that counts the game's pictures. The script runs in KWin ([D-618](../../docs/decisions.md#d-618)). Whatever changes in the overlay changes once a second |
| `qml/Switcher.qml`, `Card.qml`, `Own.qml`, `Icon.qml` | What is open, side by side: holding the center button brings it. `Own.qml` is the icon of a program, sharp at every size |
| `qml/Notices.qml`, `News.qml` | The notices that have to be told on the television, and KWin's question about programs that do not close. `News.qml` shows those that wait, from the menu |
| `qml/Settings.qml`, `*Page.qml`, `Page.qml`, `Rows.qml` | The settings, a file for each page, and the list that most of them are |
| `qml/Wifi.qml`, `Joining.qml`, `Pairing.qml` | What goes on when a page of the settings is left: the networks in reach, an attempt to join one (the Wi-Fi and the cable have one each), and adding a controller or headphones |
| `qml/Windows.qml`, `Pad.qml`, `Service.qml`, `Sound.qml`, `Session.qml`, `Calm.qml` | The ways to the system: KDE's list of windows, the controller, our service, sound, power, reduced motion. Each is loaded on its own, so one that fails takes nothing else along |
| `qml/Look.qml`, `lines.js`, `Line.qml` | Colors, corners, the sizes of letters and the times of movements, and the line drawings ([Lucide](https://lucide.dev), `LICENSE.lucide`) |
| `qml/Pointer.qml`, `Press.qml`, `arrow.py` | The arrow of the mouse: there only while the mouse is used. `Press.qml` is what the mouse does to anything that can be pressed: every button has one, and none has a `MouseArea` of its own. `arrow.py` draws the arrow at the build ([D-630](../../docs/decisions.md#d-630)). Over a game the arrow is the game's, and KWin hides it ([`pointer.py`](../../src/tgos/console/pointer.py), [D-631](../../docs/decisions.md#d-631)) |
| `qml/Spring.qml`, `Nudge.qml` | The movements. A spring can turn around at any moment and keeps its speed at every refresh rate; a nudge answers a press that leads nowhere |
| `settings/` | The page "Console Mode" in Settings, a plugin for KDE's System Settings ([D-606](../../docs/decisions.md#d-606)). `main.qml` is what it shows, `page.cpp` what its switches do. The image build compiles it with the parts of the look ([how](../look/README.md#the-compiled-parts)); its own list, `packages.txt`, names what that needs besides |
| `launcher.py.in` | `/usr/bin/tgos-console`, the two services' programs, `tgos-console-shell`, and `tgos-console-settings`, which reads and changes the two switches for the page in Settings |
| `tgos-console-mode.service` | Runs console mode in the desktop's place and brings the desktop back however it ends, except after the first crash in ten minutes ([D-459](../../docs/decisions.md#d-459), [`shell.py`](../../src/tgos/console/shell.py)) |
| `tgos-console-again.service` | Opens it again then. The desktop waits meanwhile, by the same drop-in as after signing in |
| `sign-in.sh`, `tgos-console-first.service`, `first.conf` | Starting in console mode after signing in: a few lines before the session starts look for the switch, the unit opens console mode, and the drop-in on Plasma's unit keeps the desktop waiting |
| `tgos-console-button.service` | Waits for the center button of a controller on the desktop, and opens console mode when it is held for three seconds ([`button.py`](../../src/tgos/console/button.py)). What it shares with the program that reads the controllers while console mode is open is in [`devices.py`](../../src/tgos/console/devices.py), and what of a controller is console mode's alone in [`own.py`](../../src/tgos/console/own.py) |
| `org.tgos.ConsoleService.service`, `tgos-console.service` | The session bus starts the service when the screens ask for it |
| `controllers.py`, `LICENSE.sdl` | Takes SDL's list of controllers out of the base at the build, for [`buttons.py`](../../src/tgos/console/buttons.py), and stops the build when it isn't found |
| `check.py` | Stops the build when the base lacks something that console mode needs |

To look at it on an installed TGOS: `tgos-console`, which takes the desktop's place, or with the screens of a checkout and in a window over the desktop, `TGOS_CONSOLE_SCREENS=$PWD/packaging/console/qml/Main.qml tgos-console`. With `list=file:///absolute/path/games.json` it shows that list instead of this PC's games
(`PYTHONPATH=src python3 -m tgos.console.library > games.json` writes one, and `QML_XHR_ALLOW_FILE_READ=1` has to be set). The arrow keys, Enter, Escape, X, Y and M stand for the controller, and Tab for holding its center button.

**Every change to a screen gets a case in [`lab/console/screens.qml`](../../lab/console/screens.qml):** which buttons somebody presses, what opens and closes meanwhile, and what has to come of it. `python3 lab/console/screens.py` runs them on a PC with Qt, without a screen and without touching anything of that PC. `lab/console/pc` has the
stand-ins for KDE's parts; with `--kde` the pages open with the real ones. A case in which console mode is meant to end sets `ends = 1`.

Its tests: `tests/test_console.py`, `tests/test_console_service.py`, `tests/test_console_shell.py`, `tests/test_console_button.py`, `tests/test_console_settings.py`, `tests/test_console_screens.py`, `tests/test_console_pictures.py`, `tests/test_console_pointer.py`, `tests/test_pad.py`, `tests/test_library.py`; `bench/consoleperf.py` for speed, on the PC it runs on; and the lab cases `the-console-mode-in-the-desktops-place`, `the-console-mode-with-a-controller`, `the-center-button-opens-the-console-mode`, `random-presses-in-the-console-mode` and `the-console-mode-answers-at-once` ([`lab/edge-cases.py`](../../lab/edge-cases.py)) for the installed system.
