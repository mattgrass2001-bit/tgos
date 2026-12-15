#!/usr/bin/env python3
"""KI-20: does the old and the new form of test_tgos_run_dir_is_ignored_without_the_testing_flag notice a dashboard that
reads $TGOS_RUN_DIR without the testing flag? Run as root from the repository's root:

    python3 -I evidence/fixes/ki-20/mutants.py NAME=TEST_FILE ...

Each TEST_FILE is a form of tests/test_round4_protocol.py to compare with the checkout's own ("new"), for example
old=<the file before the fix, from `git show`>.
Each case copies src/, tests/ and data/ into a fresh folder, changes src/tgos/dashboard/sources.py there, and runs the one test
with each form of the test file twice: once with no /run/tgos/status.json (GitHub, the lab) and once with a root-owned
snapshot that says met, as a PC that runs TGOS has. It moves an existing /run/tgos/status.json aside and puts it back.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path.cwd()
SNAP = Path("/run/tgos/status.json")
TEST = "test_tgos_run_dir_is_ignored_without_the_testing_flag"

# Each mutant replaces one exact piece of gather() in src/tgos/dashboard/sources.py.
READ_ROOT = "inp.status, err, refusal = read_root_json(STATUS_SNAPSHOT)"
IND = " " * 8
HONOUR = ('testing_dir = Path(env_dir) if (env_run_dir and env_dir) else None',
          'testing_dir = Path(env_dir) if env_dir else None')
MUTANTS = {
    "none (the code as it is)": [],
    "M1 reads TGOS_RUN_DIR without the flag, shown as test data": [HONOUR],
    "M2 reads TGOS_RUN_DIR without the flag, shown as the root helper's file": [
        HONOUR,
        ('inp.status_source, inp.status_path = "testing", str(p)',
         'inp.status_source, inp.status_path = "helper", str(STATUS_SNAPSHOT)')],
    "M3 reads the root-owned file in TGOS_RUN_DIR as if it were /run/tgos": [
        ('inp.status, err, refusal = read_root_json(STATUS_SNAPSHOT)',
         'inp.status, err, refusal = read_root_json(Path(env_dir) / STATUS_SNAPSHOT.name if env_dir else STATUS_SNAPSHOT)')],
    "M4 no notice that TGOS_RUN_DIR is ignored": [
        ('inp.source_notes.append(f"{TESTING_RUN_DIR_ENV} is set but ignored',
         'str(f"{TESTING_RUN_DIR_ENV} is set but ignored')],
    # M5 to M8 came from the independent review of the first fix, which only looked at the snapshot's time.
    "M5 merges the forged checks into this PC's snapshot, keeps the PC's meta": [
        (READ_ROOT, READ_ROOT + "\n" + IND + "_f, _ = read_json(Path(env_dir) / STATUS_SNAPSHOT.name) if env_dir else (None, '')\n"
         + IND + "inp.status = {**_f, 'meta': (inp.status or {}).get('meta', {})} if _f else inp.status")],
    "M6 falls back to TGOS_RUN_DIR when this PC has no snapshot, as the helper's file, with a new time": [
        (READ_ROOT, READ_ROOT + "\n" + IND + "if inp.status is None and env_dir:\n" + IND + "    inp.status, _ = read_json(Path(env_dir) / "
         "STATUS_SNAPSHOT.name)\n" + IND + "    inp.status['meta']['generated_at'] = int(time.time())")],
    "M7 reads TGOS_RUN_DIR instead of /run/tgos, as the helper's file, with a new time": [
        (READ_ROOT, READ_ROOT + "\n" + IND + "if env_dir:\n" + IND + "    inp.status, err = read_json(Path(env_dir) / STATUS_SNAPSHOT.name)\n"
         + IND + "    inp.status['meta']['generated_at'] = int(time.time())")],
    "M8 reads attest-last.json from TGOS_RUN_DIR": [
        ('run, _, _ = read_root_json(ATTEST_RUN)',
         'run, _, _ = read_root_json(ATTEST_RUN) if not env_dir else (read_json(Path(env_dir) / ATTEST_RUN.name)[0], 0, 0)')],
}


def met_snapshot() -> str:
    st = json.loads((REPO / "tests/fixtures/status-dash-fc45-protected-attested.json").read_text())
    st["meta"] = {"format": "tgos-status-snapshot/1", "generated_at": int(time.time()), "euid": 0, "error": "",
                  "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip()}
    return json.dumps(st)


def run(tree: Path, test_file: Path) -> str:
    """PASS or FAIL, and pytest's last line."""
    shutil.copy(test_file, tree / "tests/test_round4_protocol.py")
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                        f"tests/test_round4_protocol.py::{TEST}"], cwd=tree, capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(tree / "src")))
    last = p.stdout.strip().splitlines()[-1]
    return ("PASS" if p.returncode == 0 else "FAIL") if "error" not in last else f"ERROR ({last.strip('= ')})"


def main() -> None:
    forms = [(a.split("=", 1)[0], Path(a.split("=", 1)[1]).resolve()) for a in sys.argv[1:]]
    forms.append(("new", REPO / "tests/test_round4_protocol.py"))
    saved = SNAP.read_bytes() if SNAP.exists() else None
    SNAP.parent.mkdir(exist_ok=True)
    try:
        for name, changes in MUTANTS.items():
            with tempfile.TemporaryDirectory() as tmp:
                tree = Path(tmp)
                for part in ("src", "tests", "data"):
                    shutil.copytree(REPO / part, tree / part)
                src = tree / "src/tgos/dashboard/sources.py"
                text = src.read_text()
                if "import time" not in text:
                    text = text.replace("import os\n", "import os\nimport time\n", 1)
                for old, new in changes:
                    assert text.count(old) == 1, (name, old)
                    text = text.replace(old, new)
                src.write_text(text)
                print(f"mutant: {name}")
                for label, content in (("no /run/tgos/status.json", None), ("a met snapshot of this PC", met_snapshot())):
                    if content is None:
                        SNAP.unlink(missing_ok=True)
                    else:
                        SNAP.write_text(content)
                        os.chmod(SNAP, 0o644)
                    print(f"  {label:27}" + "".join(f"  {n}: {run(tree, f):14}" for n, f in forms))
    finally:
        SNAP.unlink(missing_ok=True)
        if saved is not None:
            SNAP.write_bytes(saved)


if __name__ == "__main__":
    main()
