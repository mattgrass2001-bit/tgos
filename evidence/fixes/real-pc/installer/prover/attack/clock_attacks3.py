import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from clockrig import World, CLOCK_KS
T = CLOCK_KS.read_text()
for name, net in (("F2-no-rtc-network", "Normal"), ("F3-no-rtc-no-network", "Not synchronised")):
    w = World(Path("attack/worlds") / name, skew=0 if net == "Normal" else None)
    w.pre(T)
    for p in (w.w / "rtc0").iterdir():
        p.unlink()
    (w.w / "rtc0").rmdir(); (w.w / "no-hwclock").touch(); (w.w / "chronyd").write_text(net)
    for opts, r in w.post(T):
        print("===", name, "exit", r.returncode); print(r.stdout + r.stderr)
    print("calls:", (w.w / "log").read_text().replace("\n", " ; "))
