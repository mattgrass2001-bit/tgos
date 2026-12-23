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


def cases(tmp_path, *what, broken="", works=" bench.none "):
    """`run.sh cases WHAT` where each program of the lab is a stand-in that says its name and works, but for BROKEN: that one works only when it is asked for WORKS."""
    repo, w = tmp_path / "repo", tmp_path / "w"
    for f in ("layer/nothing.none.1.txt", "layer/nothing.audit.1.writes", "layer-whole/a.json"):
        (w / f).parent.mkdir(parents=True, exist_ok=True)
        (w / f).write_text("its own words\n")
    text = (REPO / "lab/github/run.sh").read_text()
    disk = next(line for line in text.splitlines() if line.startswith("if [[ -d /var/tgos ]]; then W="))
    executable(repo / "lab/github/run.sh", text.replace(disk, f"W={w}"))
    for f in PROGRAMS:
        executable(repo / f, f"echo {f} \"$@\"\n" + (f"[[ \" $* \" == *'{works}'* ]]\n" if f == broken else ""))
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


@pytest.mark.parametrize("works", [" --rounds 1 ", "neither"], ids=["the attacks", "nothing"])
def test_the_words_of_the_runs_are_there_also_when_a_measurement_fails(works, tmp_path):
    said = cases(tmp_path, "kernel-layer", "1", broken="lab/kernel-layer/run.py", works=works)
    assert said.returncode != 0 and "its own words" in said.stdout, said.stdout + said.stderr


@pytest.mark.parametrize("full, kept", [(False, ["kept.tar"]), (True, [])], ids=["there is room", "the disk is full"])
def test_half_of_a_part_is_not_kept(full, kept, tmp_path):
    """Each later machine would unpack it, fail and hand it on, until none is left. With 2 the next one takes the part before (.github/workflows/lab-long.yml)."""
    repo, w, folder = tmp_path / "repo", tmp_path / "w", tmp_path / "kept"
    executable(repo / "lab/github/run.sh", (REPO / "lab/github/run.sh").read_text().replace("/var/tgos", str(w)).replace("\n  machine\n", "\n"))
    executable(repo / "lab/long-run.py", f"touch {w}/part/state.json\n")
    executable(tmp_path / "bin/tar", '[[ $3 != -c* ]] || echo "what there was room for" >"$4"\n' + ("[[ $3 != -c* ]] || exit 2\n" if full else ""))
    for f in (w / "lab/x", w / "ovmf/x", folder / "kept.tar"):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("")
    done = subprocess.run(["bash", repo / "lab/github/run.sh", "part", folder, "pc", "5", "168"], env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}, capture_output=True, text=True, timeout=60)
    assert (done.returncode, [f.name for f in folder.iterdir()]) == (2 if full else 0, kept), done.stdout + done.stderr
