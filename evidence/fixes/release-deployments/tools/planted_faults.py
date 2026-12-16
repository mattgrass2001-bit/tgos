"""E-284: plant one fault at a time in lab/release_judge.py and lab/record-deployments.sh and run
tests/test_release_deployments.py; every fault must make a test fail. It changes the files in place and puts them back:
do not commit while it runs. From the checkout: python3 evidence/fixes/release-deployments/tools/planted_faults.py"""
import os, subprocess, sys
from pathlib import Path
W = Path(__file__).resolve().parents[4]          # the checkout
J = W / "lab/release_judge.py"
S = W / "lab/record-deployments.sh"
orig_j, orig_s = J.read_text(), S.read_text()
muts = [
 (J, 'build == "release"', 'True'),
 (J, 'ver == new and ', ''),
 (J, 'image in DEPLOYMENT_IMAGES and ', ''),
 (J, 'and not d.get("problem")', ''),
 (J, '_HEX64.fullmatch(cfs) is not None', 'True'),
 (J, 'd.get("booted") is True', 'd.get("booted")'),
 (J, 'len(booted) != 1', 'len(booted) < 1'),
 (J, 'and len(values) == 1', 'and len(values) >= 1'),
 (J, 'len(seen) >= want', 'True'),
 (J, 'want = need.get(image, 1)', 'want = 1'),
 (J, 're.search(r"^\\[", text, re.M)', 're.search(r"\\[", text)'),
 (J, 'not n.isdigit() or int(n) < 1', 'not n.isdigit()'),
 (S, 'sudo python3 -I "$d/deployments.py" read\'', 'sudo python3 -I "$d/deployments.py" read; exit 0\''),
 (S, '|| rc=$?', '|| true'),
 (S, 'trap "rm -rf -- \\"\\$d\\"" EXIT; ', ''),
 (J, 'except RecursionError:', 'except ZeroDivisionError:'),
 (J, 'and len(values) == 1', 'and len(values) <= 2'),
 (S, '<"$REPO/tools/deployments.py"', '</dev/null'),
]
results = []
for f, a, b in muts:
    src = f.read_text()
    if src.count(a) != 1:
        results.append(("NOT APPLIED", a)); continue
    f.write_text(src.replace(a, b))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_release_deployments.py"],
                           cwd=W, env={"PYTHONPATH": "src", "PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=300)
        results.append(("caught" if r.returncode != 0 else "SURVIVED", a))
    finally:
        J.write_text(orig_j); S.write_text(orig_s)
for r in results: print(*r)
