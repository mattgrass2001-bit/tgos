"""Planted faults for E-214 (KI-28): each is applied to a COPY of src/, and the tests that read the 0.1.8 vectors run
against it, once with the tests whose names do not mention 0.1.8 and once with only those that do (the 0.1.8 cases: E-214's
new tests and parametrizations, and test_boot_files.py's test_the_genuine_protected_boot_of_0_1_8_passes of E-211).
The control F0 fails one test in the first run: test_boot_files.py::test_the_verifier_reads_its_own_list asserts the list's
path inside the repository, and the copy of src/ reads it through the copy's data/ link. Every other failure is the fault's.
python3 -I evidence/fixes/vectors-0.1.8/planted-faults.py REPO_ROOT"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CMD, MEAS, BE = "src/tgos/policy/cmdline.py", "src/tgos/policy/measured.py", "src/tgos/bootentries.py"
FAULTS = [
    ("F0 unchanged copy (control)", CMD, "DANGEROUS = {\n", "DANGEROUS = {\n"),
    ("F1 K-6 counts the base's rhgb (KI-25)", CMD, "DANGEROUS = {\n",
     'DANGEROUS = {\n    "rhgb": (lambda v: True, "a graphical boot"),\n'),
    ("F2 K-6 counts the base's quiet", CMD, "DANGEROUS = {\n",
     'DANGEROUS = {\n    "quiet": (lambda v: True, "fewer messages"),\n'),
    ("F3 PCR 8: a foreign boot word anywhere in a command, also inside a menuentry's body", MEAS,
     "        elif word in GRUB_FOREIGN_BOOTS:\n",
     "        elif body is not None and set(body.split()) & GRUB_FOREIGN_BOOTS:\n            word = 'chainloader'\n"),
    ("F4 the key entry's text drifts from what 0.1.8's GRUB measured", BE,
     "Take a photo of the steps:", "Take a picture of the steps:"),
    ("F5 the key entry's fallback id changes", BE, 'set fallback={KEY_ENTRY_ID}', 'set fallback=x{KEY_ENTRY_ID}'),
]
TESTS = ["tests/test_vectors_0_1_8.py", "tests/test_bootentries.py", "tests/test_protocol_hardening.py",
         "tests/test_policy_honesty.py", "tests/test_bootpath_anchor.py", "tests/test_verdict_r4.py",
         "tests/test_round4_protocol.py", "tests/test_boot_files.py", "tests/test_vectors_core.py",
         "tests/test_audit_verifier.py", "tests/test_secure_boot_dbx.py"]
NEW = "0.1.8 or 0_1_8"


def run(repo: Path, src: str, select: str) -> str:
    env = dict(os.environ, PYTHONPATH=src, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "-rf", "-k", select,
                        *TESTS], cwd=repo, env=env, capture_output=True, text=True, timeout=1800)
    lines = r.stdout.strip().splitlines() or ["(no output)"]
    failed = [line.split(" ", 1)[1].split(" - ")[0] for line in lines if line.startswith("FAILED ")]
    return "\n".join([lines[-1], *("        " + f for f in failed)])


def main(repo: str) -> int:
    repo = Path(repo).resolve()
    for name, rel, old, new in FAULTS:
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(repo / "src", Path(tmp) / "src", ignore=shutil.ignore_patterns("__pycache__"))
            os.symlink(repo / "data", Path(tmp) / "data")
            target = Path(tmp) / rel
            text = target.read_text()
            if text.count(old) != 1:
                print(f"{name}: NOT APPLIED")
                continue
            target.write_text(text.replace(old, new))
            before = run(repo, f"{tmp}/src", f"not ({NEW})")
            after = run(repo, f"{tmp}/src", NEW)
            print(f"{name}\n    without the 0.1.8 cases: {before}\n    only the 0.1.8 cases:    {after}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
