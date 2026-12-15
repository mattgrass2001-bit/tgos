"""Planted faults for E-216 (KI-41): each one changes the dashboard's explanation of the basis "attester-reported" in a
copy of src/ and runs the new test on the copy. A fault counts as caught when the test fails.

Run from the repository's root: python3 evidence/fixes/dashboard-legend/planted-faults.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MODEL = "tgos/dashboard/model.py"
NEW = ("so a dishonest attester can hide a problem here. Such a value can add a failure. One check \"\n"
       "                          \"passes on it, PM-2 (Protected Gaming Mode's runtime enforcement): that PASS says only that the \"\n"
       "                          \"attester reported nothing wrong, never that the running state is proven, and the verdict \"\n"
       "                          \"counts it the same as no report (n/a, which the verdict accepts too).")
FAULTS = {
    "F0 control (no change)": NEW,
    "F1 the old sentence": "A verifier uses such a value only to add a failure: it can never make a check pass, and a "
                           "dishonest attester can hide a problem here.",
    "F2 denial in other words": "Such a value cannot make a check pass, except PM-2, which passes on it; the verdict "
                                "counts that the same as no report (n/a).",
    "F3 PM-2 not named": "Such a value can add a failure. One check passes on it: that PASS says only that the attester "
                         "reported nothing wrong, and the verdict counts it the same as no report (n/a).",
    "F4 what the pass is worth left out": "Such a value can add a failure. One check passes on it, PM-2.",
    "F5 'not able to' denial": "Such a value is not able to make any check pass; PM-2 passes on it and the verdict counts "
                               "that the same as no report (n/a).",
}
TEST = "tests/test_verdict_r4.py::test_the_dashboard_legend_does_not_deny_the_remote_pm2_pass"

text = (ROOT / "src" / MODEL).read_text()
assert text.count(NEW) == 1, "the fixed text is not in src/; update NEW"
for name, replacement in FAULTS.items():
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT / "src", Path(tmp) / "src")
        os.symlink(ROOT / "data", Path(tmp) / "data")
        (Path(tmp) / "src" / MODEL).write_text(text.replace(NEW, replacement))
        env = dict(os.environ, PYTHONPATH=str(Path(tmp) / "src"), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TEST], cwd=ROOT, env=env,
                           capture_output=True, text=True)
        failed = r.returncode != 0
        want = name.startswith("F0") is False
        print(f"{name}: test {'FAILED' if failed else 'passed'} -> {'ok' if failed == want else 'NOT CAUGHT'}")
