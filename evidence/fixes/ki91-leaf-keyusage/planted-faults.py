"""Planted faults in KI-91's fix (E-212): each is applied to a COPY of src/ and the KI-91 tests of
tests/test_audit_ekcert.py run against it. python3 -I evidence/fixes/ki91-leaf-keyusage/planted-faults.py REPO_ROOT"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

E = "src/tgos/tpm/ekcert.py"
FAULTS = [
    ("P0 unchanged copy (control)", "def _key_usage(", "def _key_usage("),
    ("P1 the leaf is read strictly again", "    ca, _, ku, _ = _ca_constraints(exts, leaf=True)", "    ca, _, ku, _ = _ca_constraints(exts)"),
    ("P2 CAs read every set bit too", "every_set_bit=leaf) if OID_KEY_USAGE", "every_set_bit=True) if OID_KEY_USAGE"),
    ("P3 unused bits not counted for the leaf", "used = (e - s - 1) * 8 - (0 if every_set_bit else v[s])", "used = (e - s - 1) * 8 - v[s]"),
    ("P4 no refusal of unused bits at all", "and not every_set_bit:\n        raise", "and False:\n        raise"),
    ("P5 only the first byte read for the leaf", "range(min(used, 9))", "range(min(used, 8))"),
]


def main(repo: str) -> int:
    repo = Path(repo).resolve()
    for name, old, new in FAULTS:
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(repo / "src", Path(tmp) / "src", ignore=shutil.ignore_patterns("__pycache__"))
            os.symlink(repo / "data", Path(tmp) / "data")          # the data the code reads beside src/
            target = Path(tmp) / E
            text = target.read_text()
            if text.count(old) != 1:
                print(f"{name}: NOT APPLIED ({text.count(old)})")
                continue
            target.write_text(text.replace(old, new))
            env = dict(os.environ, PYTHONPATH=f"{tmp}/src", PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "--no-header",
                                "-k", "ki91 or ek4_a_leaf_keyusage", "tests/test_audit_ekcert.py"],
                               cwd=repo, env=env, capture_output=True, text=True, timeout=600)
            last = [ln for ln in r.stdout.splitlines() if ln.strip()][-1]
            first = next((ln.split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED")), "")
            print(f"{name}: " + (("CAUGHT by " + first.replace("FAILED ", "")) if r.returncode else "passes: " + last))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
