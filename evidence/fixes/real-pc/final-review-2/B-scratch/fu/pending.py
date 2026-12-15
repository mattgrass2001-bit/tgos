"""B-2: a change loaded by hand (rpm-ostree install foo, not yet restarted) goes with a listed version that the daily update loads.
The stand-in is tests/test_failed_updates.py's PC, extended by one rule of rpm-ostree (THEORETICAL, from its documented behaviour):
an upgrade builds on the pending deployment, so the new one carries the pending deployment's requested packages."""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/tmp/review-B/tests")
import test_failed_updates as T

class PC(T.PC):
    def update(self, digest, version):
        pending = next((d for d in self.deps if d.get("staged")), None)
        super().update(digest, version)
        new = next((d for d in self.deps if d.get("staged")), None)
        if pending is not None and new is not None and new is not pending:
            new["requested-packages"] = list(pending["requested-packages"])

m = T.module()
with tempfile.TemporaryDirectory() as t:
    m.STATE = Path(t) / "failed-updates.json"; m.BEFORE = Path(t) / "run"; m.logged = []
    m.log = lambda p, msg: m.logged.append((p, msg))
    A, B = "sha256:" + "a" * 64, "sha256:" + "b" * 64
    m.STATE.write_text(json.dumps({"format": m.FORMAT, "entries": [{"digest": B, "failed_at": "2026-12-14T00:00:00Z"}]}))
    by_hand = T.dep("0.1.8", A, staged=True, checksum="c" * 64); by_hand["requested-packages"] = ["foo"]   # sudo rpm-ostree install foo
    pc = PC([by_hand, T.dep("0.1.8", A, booted=True)])
    m.run, m.ask = pc.run, pc.ask
    print("pending before the update:", [(d["version"], d["requested-packages"]) for d in pc.deps if d.get("staged")])
    m.main(["x", "before", "uupd"]); pc.update(B, "0.1.9"); m.main(["x", "after", "uupd"])
    print("pending after the update: ", [(d["version"], d["requested-packages"]) for d in pc.deps if d.get("staged")])
    for p, msg in m.logged: print(f"  journal <{p}>: {msg[:160]}")
