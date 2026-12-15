"""Run from the repository's tests/ folder: PYTHONPATH=../src python3 ../evidence/fixes/vectors-0.1.8/review/dump_checks.py
Prints every non-PASS check of the 0.1.8 and 0.1.1 vectors (VIRTUAL, lab vectors), as test_policy_honesty runs them."""
import sys, tempfile, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[4] / "tests"))
import test_ima_seal as seal, test_policy_honesty as ph
import types
class T:  # tiny tmp_path_factory
    def mktemp(self, n): return pathlib.Path(tempfile.mkdtemp(prefix=n))
h = seal.harness.__wrapped__(T())
for vm in ("tgos-dev-protected", "tgos-0.1.8-protected", "tgos-dev-general", "tgos-0.1.8-general"):
    res = seal.appraise(h, vm, seal.raw_log(vm), seal.quoted_pcrs(vm), seal.raw_ima(vm), runtime=ph._tgos_runtime(vm))
    print("==", vm, seal.state(res), res["verdicts"] if "verdicts" in res else "")
    for c in res["checks"]:
        if c["status"] != "pass":
            print("  ", c["id"], c["status"], c.get("basis"), c["detail"][:110])
