"""Print the dashboard's publisher and this-PC rows (the view model app.py shows) for the lab's fc45 Protected Gaming Mode capture (VIRTUAL)."""
import json, sys, pathlib
repo = pathlib.Path(sys.argv[1])
from tgos import games as G
from tgos.dashboard.model import Inputs, build_model
st = json.loads((repo / "tests/fixtures/status-dash-fc45-protected-attested.json").read_text())
st["meta"] = {"generated_at": 1796300000.0 - 30}   # a snapshot taken 30 s ago (the capture has no timestamp)
data = G.load_game_list(str(repo / "data/games/games.yaml"))[0]
m = build_model(Inputs(status=st, status_source="helper", games=data, games_path="data/games/games.yaml", library=None, now=1796300000.0))
print("status source: root helper | stale:", m.source.stale, "| virtual machine:", m.platform.is_virtual)
# "| stale:", m.source.stale, "| virtual:", m.platform.is_virtual)
for g in m.games.items:
    if g.id not in ("valorant", "fortnite", "battlefield-6"):
        continue
    print(f"\n== {g.title}")
    for t in g.trust:
        print(f"  Publisher on {', '.join(t.signal_names)}: {t.label}\n    {t.by}, {t.date}: {t.said[:160]}... Source: {t.source}")
        print(f"  This PC, for {', '.join(t.signal_names)}  [{t.this_pc_status}]\n    {t.this_pc} {t.meaning}")
