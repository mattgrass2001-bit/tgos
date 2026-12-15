"""Own mutants of the 0.1.8 status code; each must make the part's tests fail."""
import shutil, subprocess, sys, os
SRC = "new"; WORK = "mut"
M = [
 ("helper.py", "time.monotonic() - began < WAIT_LIMIT", "time.time() - began < WAIT_LIMIT", "wall clock for the limit"),
 ("helper.py", "began = time.monotonic()", "began = time.time()", "wall clock start (mixed clocks)"),
 ("helper.py", "    waited_for = left = still_counted(recorded) if recorded else set()\n", "    waited_for = left = set(recorded)\n", "wait for recorded without asking PM-2's scan"),
 ("helper.py", "left = still_counted(left)", "left = still_counted(recorded)", "re-scan all recorded each step"),
 ("helper.py", "doc.get(\"result\") != \"ok\"", "False", "ignore the result field"),
 ("helper.py", "type(h.get(\"starttime\")) is int", "True", "accept a record without starttime"),
 ("helper.py", "out[h[\"pid\"], h[\"starttime\"]]", "out[h[\"pid\"], h.get(\"starttime\")]", "(paired with the above)"),
 ("helper.py", "return p.stdout.strip() in (\"initializing\", \"starting\")", "return p.returncode != 0", "non-zero exit of is-system-running counts as starting"),
 ("helper.py", "    snap = build_snapshot()\n    write_atomic(Path(args.output), snap)\n", "    snap = build_snapshot()\n    write_atomic(Path(args.output), snap)\n    waited = wait_for_earlier_processes() or waited\n", "wait after the snapshot too"),
 ("helper.py", "WAIT_LIMIT = 15.0", "WAIT_LIMIT = 60.0", "limit 60 s"),
 ("measured.py", "warnings.filterwarnings(\"ignore\", message=\"Parsed a serial number which wasn't positive\")", "warnings.simplefilter(\"ignore\")", "silence every warning"),
 ("measured.py", "    with warnings.catch_warnings():\n        warnings.filterwarnings(\"ignore\", message=\"Parsed a serial number which wasn't positive\")\n        return x509.load_der_x509_certificate(der)", "    warnings.filterwarnings(\"ignore\", message=\"Parsed a serial number which wasn't positive\")\n    return x509.load_der_x509_certificate(der)", "filter left in place for the whole process"),
]
paths = {"helper.py": "src/tgos/dashboard/helper.py", "measured.py": "src/tgos/policy/measured.py"}
for i, (f, a, b, what) in enumerate(M):
    if what.startswith("(paired"):
        continue
    shutil.rmtree(WORK, ignore_errors=True); shutil.copytree(SRC, WORK, ignore=shutil.ignore_patterns("evidence"))
    p = os.path.join(WORK, paths[f]); s = open(p).read()
    assert s.count(a) == 1, (what, s.count(a))
    s = s.replace(a, b)
    if what == "accept a record without starttime":
        s = s.replace(M[i + 1][1], M[i + 1][2])
    open(p, "w").write(s)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_dashboard_helper.py",
                        "tests/test_dashboard_packaging.py", "tests/test_certificate_reading.py"], cwd=WORK,
                       env=dict(os.environ, PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1"), capture_output=True, text=True)
    last = [l for l in r.stdout.splitlines() if "passed" in l or "failed" in l][-1:]
    print(f"{'CAUGHT' if r.returncode else 'MISSED'}: {what}: {last}")
