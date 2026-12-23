"""lab/github/run.sh: a program that fails makes the job on GitHub red. Nobody reads a green job's log for the word FAILED (E-723)."""
import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROGRAMS = ("lab/kernel-layer/run.py", "lab/kernel-layer/whole.py", "lab/kernel-layer/probe/build.sh", "lab/edge-cases.py", "lab/install-cases.py", "lab/key-cases.py")


def executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + text)
    path.chmod(0o755)


def cases(tmp_path, *what, broken=""):
    """`run.sh cases WHAT` where each program of the lab is a stand-in that says its name and works, but for BROKEN."""
    repo, w = tmp_path / "repo", tmp_path / "w"
    for f in ("layer/nothing.none.1.txt", "layer/nothing.audit.1.writes", "layer-whole/a.json"):
        (w / f).parent.mkdir(parents=True, exist_ok=True)
        (w / f).write_text("its own words\n")
    text = (REPO / "lab/github/run.sh").read_text()
    disk = next(line for line in text.splitlines() if line.startswith("if [[ -d /var/tgos ]]; then W="))
    executable(repo / "lab/github/run.sh", text.replace(disk, f"W={w}"))
    for f in PROGRAMS:
        # of the two runs of kernel-layer/run.py only the attacks fail: what the layer costs is measured all the same
        executable(repo / f, f"echo {f} \"$@\"\n" + ("[[ \" $* \" == *\" bench.none \"* ]]\n" if f == broken else ""))
    executable(tmp_path / "bin/python3", '[[ $1 != -m ]] || { echo "1 passed"; exit 0; }\nexec "$@"\n')
    executable(tmp_path / "bin/podman", "")
    return subprocess.run(["bash", repo / "lab/github/run.sh", "cases", *what], env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}, capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("what, program", [
    (["kernel-layer", "1"], "lab/kernel-layer/run.py"), (["kernel-layer-whole"], "lab/kernel-layer/whole.py"), (["installs", "all"], "lab/install-cases.py"),
    (["keys", "all"], "lab/key-cases.py"), (["updates", "all"], "lab/edge-cases.py"), (["full-disk"], "lab/edge-cases.py")], ids=lambda x: x[0] if isinstance(x, list) else "")
def test_a_program_that_fails_makes_the_job_red(what, program, tmp_path):
    good = cases(tmp_path / "good", *what)
    assert good.returncode == 0 and program in good.stdout, good.stdout + good.stderr
    bad = cases(tmp_path / "bad", *what, broken=program)
    assert bad.returncode != 0 and program in bad.stdout, bad.stdout + bad.stderr
    assert what[0] != "kernel-layer" or "bench.seal" in bad.stdout and "its own words" in bad.stdout, "the measurements after it are lost"
