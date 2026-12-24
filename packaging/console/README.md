# Console mode: the first screens

A trial of the couch interface that [the plan](../../docs/console-mode.md) describes. **It is in no version of TGOS:** there is no `install.sh` here, so the image build leaves the folder out.

| File | What it is |
|---|---|
| `qml/Main.qml` | The window: a sheet of 1920 by 1080 points, scaled to the screen. Arrow keys, Enter and Escape work; a controller isn't read yet, and no game starts yet |
| `qml/Home.qml` | The home screen: the games that were played last in the bar, the chosen one across the whole screen |
| `qml/Library.qml`, `qml/Cover.qml` | Every installed game on one page, with a tab for each store. Only the rows on the screen exist |
| `qml/Tile.qml`, `qml/Backdrop.qml`, `qml/Plate.qml`, `qml/Hint.qml` | A game in the bar, the picture behind everything, a picture with round corners and a ring, a button of the controller with its meaning |
| `qml/Spring.qml` | The movement: it can turn around at any moment and keeps its speed at every refresh rate |

The list of games comes from [`tgos.console.library`](../../src/tgos/console/library.py): `PYTHONPATH=src python3 -m tgos.console.library > games.json`.

To look at it, with Qt 6.12 and its `qml` program (Fedora: `qt6-qtdeclarative-devel`; the TGOS image doesn't have it):

    QML_XHR_ALLOW_FILE_READ=1 qml qml/Main.qml -- list=file:///absolute/path/games.json

Seen on 2026-12-24 (VIRTUAL): Qt 6.12.1 of the base 45.20261221 in a container without a graphics card, drawn in software, with made-up games, up to 608 of them in the library. Not seen: a graphics card, a
television, a controller, a real library.
