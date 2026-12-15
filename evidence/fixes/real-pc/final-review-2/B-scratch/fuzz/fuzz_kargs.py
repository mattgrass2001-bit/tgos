"""Random update sequences against tgos-update-kargs with the test suite's own rpm-ostree stand-in (tests/test_update_kargs.py PC).
Invariant checked after every apply: a protected word that was on the loaded update's boot entry before the program ran is still
there afterwards, unless the new kargs.d names the same key (another value)."""
import random, sys, types
from pathlib import Path
sys.path.insert(0, "/tmp/review-B/tests")
import test_update_kargs as T

REPO = Path("/tmp/review-B")
PROT_KEYS = None

def run(seed, tmp):
    rnd = random.Random(seed)
    m = T.module()
    m.DEPLOY = tmp / "ostree/deploy"; m.STATE = tmp / "run/tgos"; m.ARCH = "x86_64"; m.PROTECTED_CONF = REPO / "data/protected-kargs.conf"
    m.time = types.SimpleNamespace(sleep=lambda s: None, monotonic=__import__("time").monotonic)
    m.log = lambda p, msg: None
    pk = m.protected_keys()
    pool = T.PROTECTED + [T.LSM_NEW, "iommu.strict=0", "quiet", "splash", "foo=1", "foo=2", "module.sig_enforce=1", "tgos.mode=protected"]
    def rand_kd():
        ws = [w for w in T.PROTECTED if rnd.random() > 0.15]
        if rnd.random() < 0.3: ws = [T.LSM_NEW if w == T.LSM_OLD else w for w in ws]
        ws += rnd.sample(pool, rnd.randint(0, 3))
        files = {T.OURS: T.toml(ws, ["x86_64"])}
        if rnd.random() < 0.3: files["00-base.toml"] = T.toml(rnd.sample(["quiet", "splash", "rhgb", "foo=1"], 2))
        return files
    pc = T.on(m, T.PC(tmp, {T.OURS: T.toml(T.PROTECTED, ["x86_64"])}, T.ROOT + T.PROTECTED))
    for step in range(6):
        unit = rnd.choice(["uupd", "uupd-manual"])
        assert m.main(["x", "before", unit]) == 0
        kd = rand_kd()
        by = rnd.choice(["rpm-ostree", "rpm-ostree", "bootc"])
        d = pc.update(f"v{step}", kd, by=by)
        if rnd.random() < 0.2:                                   # the user changes the loaded update by hand
            pc.run(["rpm-ostree", "kargs", "--unchanged-exit-77", "--append-if-missing=user=1"])
        before_words = list(pc.of(pc.staged()))
        want = T.words(kd)
        m.main(["x", "apply", unit])
        st = pc.staged()
        after = pc.of(st) if st else []
        wantkeys = {m.key(w) for w in want}
        for w in before_words:
            if m.key(w) in pk and w not in after and m.key(w) not in wantkeys:
                return f"seed {seed} step {step} by={by}: protected {w} dropped; before={before_words} after={after} want={want}"
        if rnd.random() < 0.3:                                   # restart into the loaded update
            for x in pc.deps: x["booted"] = False
            st["booted"] = True; st["staged"] = False
            pc.deps = [st] + [x for x in pc.deps if x is not st]
            (m.STATE / "kargs-followed").unlink(missing_ok=True)
    return None

import tempfile
bad = 0
for seed in range(int(sys.argv[1]) if len(sys.argv) > 1 else 300):
    with tempfile.TemporaryDirectory() as t:
        r = run(seed, Path(t))
        if r:
            bad += 1; print(r)
            if bad > 3: break
print("violations:", bad)
