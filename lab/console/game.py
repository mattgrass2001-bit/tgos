"""Shows game.qml as a window with the name that Steam's games have: game.py NAME [small] [stubborn] [shy]. LAB ONLY. The image has no program that shows a QML file, so the console mode's own way is used."""
import sys
from pathlib import Path

sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.console import app  # noqa: E402

app.APP = sys.argv[1]
app.beware = lambda: None
app.show(Path(__file__).with_name("game.qml"), sys.argv[2:])
