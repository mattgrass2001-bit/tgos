"""IMA mem at verifier level: parts C and D of evidence/fixes/round4/protocol/memory_bound.py (the protocol engineer's script and
method: peak RSS increase of parse_request_json + appraise in a fresh process) on the pre-round-4b tree and on this one. D is the
worst case that set the verifier's memory bound: 300,000 minimal entries (MAX_IMA_ENTRIES). usage: python3 -B ima_mem_appraisal.py"""
import importlib.util
import os
import sys

spec = importlib.util.spec_from_file_location("memory_bound", "/srv/tgos-lab/repo/evidence/fixes/round4/protocol/memory_bound.py")
mb = importlib.util.module_from_spec(spec)
argv, sys.argv = sys.argv, sys.argv[:1]
spec.loader.exec_module(mb)
for label, tree in (("pre-r4b", "/srv/tgos-lab/snap/pre-r4b-20261204"), ("now", "/srv/tgos-lab/repo")):
    os.environ["PYTHONPATH"] = f"{tree}/src"
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    for what, code, arg in (("D: 300,000 minimal entries", mb.CHILD_D, "300000"), ("C: honest IMA list of ~8 MiB", mb.CHILD_C, str(8 * mb.MIB))):
        before, after, size, out = mb.child(code, f"{tree}/tests", arg)
        print(f"{label:8} {what:30} body {size / mb.MIB:5.1f} MiB: peak RSS increase {after - before:4.0f} MiB (baseline {before:.0f})  {out}")
