import sys
from pathlib import Path
sys.path.insert(0, "/tmp/review-A/src")
from tgos.tpm import ekcert as ek
root = Path("/tmp/review-A/data/tpm-roots")
store = ek.TrustStore()
store.add_dir(root / "physical", "physical")
for a in sorted(store.anchors, key=lambda a: a.not_after or 0):
    if a.not_after and a.not_after.year < 2031:
        print(a.not_after.date(), a.label)
