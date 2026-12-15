"""Run `tgos games` as an ordinary user in Protected Gaming Mode, on a made-up Steam library of four games (E-108).

Usage, from the repository's root: PYTHONPATH=src python3 evidence/games-trust-display/cli-demo.py [--details]
The library is written to a new temporary folder that stands in for HOME; nothing of this PC is read but the game list.
"""
import os
import sys
import tempfile

GAMES = {2807960: "Battlefield 6", 1172470: "Apex Legends", 252950: "Rocket League", 730: "Counter-Strike 2"}

home = tempfile.mkdtemp(prefix="tgos-games-demo-")
apps = os.path.join(home, ".local/share/Steam/steamapps")
os.makedirs(apps)
for appid, name in GAMES.items():
    with open(os.path.join(apps, f"appmanifest_{appid}.acf"), "w", encoding="utf-8") as f:
        f.write(f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"universe"\t\t"1"\n\t"name"\t\t"{name}"\n'
                f'\t"StateFlags"\t\t"4"\n\t"installdir"\t\t"x"\n}}\n')
os.environ["HOME"] = home
os.geteuid = lambda: 1000                       # `tgos games` refuses root (D-045)

from tgos import games as G                     # noqa: E402

G.current_mode = lambda *a, **k: "protected"    # what /proc/cmdline would say on a Protected Gaming Mode boot
from tgos.cli import main                       # noqa: E402

sys.exit(main(["games", *sys.argv[1:]]))
