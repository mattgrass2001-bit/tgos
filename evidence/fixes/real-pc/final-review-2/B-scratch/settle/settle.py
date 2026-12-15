"""tgos-failed-updates settled() at a shutdown with a fake clock: rpm-ostree status takes its full 30 s timeout's worth of time but answers
(a transaction is always running), and systemctl is-system-running takes 10 s. How long does `after` keep the shutdown waiting?"""
import importlib.machinery, importlib.util, json
p = "/tmp/review-B/image/files/usr/libexec/tgos/tgos-failed-updates"
spec = importlib.util.spec_from_loader("f", importlib.machinery.SourceFileLoader("f", p)); f = importlib.util.module_from_spec(spec); spec.loader.exec_module(f)
now = [0.0]
f.time.monotonic = lambda: now[0]
f.time.sleep = lambda s: now.__setitem__(0, now[0] + s)
def status():
    now[0] += 29.9
    return {"transaction": ["upgrade", "uupd"], "deployments": []}
def stopping():
    now[0] += 9.9
    return True
f.status, f.stopping, f.log = status, stopping, lambda p, m: print(f"  log <{p}> at t={now[0]:.1f}s: {m[:90]}")
f.settled()
print(f"settled() returned after {now[0]:.1f} s (D-061: 'up to 120 s, plus one question to rpm-ostree (at most 30 s)')")
