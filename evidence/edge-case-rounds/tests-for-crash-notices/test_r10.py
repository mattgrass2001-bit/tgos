from test_why_program import *
from test_why_program import pc, quiet, firefox
for n in [n for n in list(globals()) if n.startswith("test_")]:
    del globals()[n]
def test_kde_wired(firefox, monkeypatch, capsys):
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    folder = firefox.home / ".cache/drkonqi/application-not-responding"; folder.mkdir(parents=True)
    f = folder / "firefox.0123abcd.100.1797000000.json"; f.write_text("{}"); os.utime(f, (NOW - 1, NOW - 1))
    assert firefox.check(dump(sig=6, code=-6)) == [] and firefox.saved() == [] and "ended from outside" in capsys.readouterr().out
def test_together_days(pc, monkeypatch):
    out = []
    for day in range(5):
        monkeypatch.setattr(X.time, "time", lambda day=day: NOW + day * 86400 + 5)
        rows = three(pc)[:2]
        for r in rows:
            for k in ("COREDUMP_TIMESTAMP", "__REALTIME_TIMESTAMP"): r[k] = str(int(r[k]) + day * 86400 * 10**6)
        out.append([(p.title, X.LAST_TIME in p.summary) for p in pc.check(*rows)])
    print("\n@@ together", out)
def test_card_days(firefox, monkeypatch):
    out = []
    for day in range(5):
        t = NOW + day * 86400
        monkeypatch.setattr(X.time, "time", lambda t=t: t + 5)
        out.append([(p.title, X.LAST_TIME in p.summary) for p in firefox.check(*[kernel(x, t - 5 + i) for i, x in enumerate(HANG)], dump(at=t))])
    print("\n@@ card", out)
