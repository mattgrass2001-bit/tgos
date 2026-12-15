"""Everyday annoyance 15 of docs/linux-annoyances.md: "game-performance %command%" (a CachyOS program that guides copy) in Steam's launch options stops a game from
starting when the image has no program of that name. TGOS ships one that holds the "performance" power profile while the game runs if the system offers it, and
otherwise starts the game as it is. UNIT: the script is run with bash here and a fake `powerprofilesctl`; nothing was started in Steam, and the real
power-profiles-daemon (or TuneD's replacement for it) was never involved."""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SHIM = FILES / "usr" / "bin" / "game-performance"
# What bash itself puts into the environment of a program that a script starts (the script text sets none).
BASH_ADDS = {"PWD", "SHLVL", "_", "OLDPWD"}

# A fake client of power-profiles-daemon. It writes one JSON line per call to $FAKE_LOG and behaves as $FAKE_* say.
FAKE = r'''#!{python}
import json, os, subprocess, sys, time
argv = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps(argv) + "\n")
mode = os.environ.get("FAKE_MODE", "ok")
if argv[:1] == ["list"]:
    if mode == "list-hangs":
        time.sleep(60)
    if mode == "no-performance":
        sys.stdout.write("* balanced:\n    CpuDriver:\tamd_pstate\n\n  power-saver:\n    CpuDriver:\tamd_pstate\n")
    else:
        sys.stdout.write("  performance:\n    CpuDriver:\tamd_pstate\n    PlatformDriver:\tplaceholder\n\n* balanced:\n    CpuDriver:\tamd_pstate\n\n  power-saver:\n    CpuDriver:\tamd_pstate\n")
    sys.exit(0)
if argv[:1] == ["launch"]:
    rest = argv[1:]
    assert "--" in rest, rest
    cmd = rest[rest.index("--") + 1:]
    trial = cmd == ["true"]
    if mode == "launch-refused" or (mode == "trial-refused" and trial):
        sys.stderr.write("Failed to launch: the daemon refused the hold\n")
        sys.exit(1)
    if mode == "trial-hangs" and trial:
        time.sleep(60)
    sys.exit(subprocess.call(cmd))
sys.exit(64)
'''


@pytest.fixture()
def box(tmp_path):
    """A PATH that holds only what the script and the test programs need, and a fake powerprofilesctl next to it (not on PATH yet)."""
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("bash", "sh", "grep", "timeout", "true", "cat", "sleep"):
        real = shutil.which(name)
        assert real, name
        (tools / name).symlink_to(real)
    fake_dir = tmp_path / "fake"
    fake_dir.mkdir()
    fake = fake_dir / "powerprofilesctl"
    fake.write_text(FAKE.format(python=sys.executable))
    fake.chmod(0o755)
    return {"tools": tools, "fake_dir": fake_dir, "log": tmp_path / "calls.jsonl", "tmp": tmp_path}


def env_for(box, *, with_fake: bool, mode: str = "ok", extra: dict | None = None) -> dict:
    path = f"{box['fake_dir']}:{box['tools']}" if with_fake else str(box["tools"])
    return {"PATH": path, "LC_ALL": "C", "FAKE_LOG": str(box["log"]), "FAKE_MODE": mode, **(extra or {})}


def run(*args: str, env: dict, stdin: str = "", cwd=None, timeout: int = 40, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(SHIM), *args], capture_output=True, text=True, input=stdin, env=env, timeout=timeout, cwd=cwd, **kw)


def calls(box) -> list[list[str]]:
    return [json.loads(line) for line in box["log"].read_text().splitlines()] if box["log"].exists() else []


def counting_program(box) -> list[str]:
    """A program that appends one line to a file each time it starts, so a game that starts twice is seen."""
    mark = box["tmp"] / "starts"
    return [sys.executable, "-c", f"open({str(mark)!r}, 'a').write('x\\n'); import sys; sys.exit(0)"], mark


# --- the performance profile is there and the daemon accepts it ------------------------------------------------------------------------------

def test_with_a_performance_profile_the_game_is_started_under_a_hold_of_that_profile(box):
    done = run("sh", "-c", "echo out; echo err >&2; exit 7", env=env_for(box, with_fake=True))
    assert done.returncode == 7 and done.stdout == "out\n" and "err\n" in done.stderr
    seen = calls(box)
    assert seen[0] == ["list"]
    assert seen[1][:5] == ["launch", "-p", "performance", "-r", "TGOS game-performance"] and seen[1][5:] == ["--", "true"]
    assert seen[2][:5] == ["launch", "-p", "performance", "-r", "TGOS game-performance"] and seen[2][5:] == ["--", "sh", "-c", "echo out; echo err >&2; exit 7"]
    assert len(seen) == 3
    assert "starting" not in done.stderr, "nothing is said when the profile is held"


def test_the_game_starts_exactly_once_when_the_profile_is_held(box):
    program, mark = counting_program(box)
    done = run(*program, env=env_for(box, with_fake=True))
    assert done.returncode == 0
    assert mark.read_text() == "x\n"


def test_arguments_arrive_unchanged_spaces_quotes_and_all(box):
    awkward = ["a b", "c'd", 'e"f', "$HOME", "*", "-n", "", "g\nh", "--", "-h", "--version"]
    done = run(sys.executable, "-c", "import sys; print(repr(sys.argv[1:]))", *awkward, env=env_for(box, with_fake=True))
    assert done.returncode == 0 and done.stdout.strip() == repr(awkward)
    assert calls(box)[-1][-len(awkward):] == awkward


def test_standard_input_reaches_the_game_in_both_ways(box):
    assert run("cat", stdin="in\n", env=env_for(box, with_fake=True)).stdout == "in\n"
    assert run("cat", stdin="in\n", env=env_for(box, with_fake=False)).stdout == "in\n"


# --- anything else: the game starts as it is, once -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["no-performance", "trial-refused", "launch-refused"])
def test_a_system_without_the_profile_or_with_a_refusing_daemon_starts_the_game_as_it_is(box, mode):
    program, mark = counting_program(box)
    done = run(*program, env=env_for(box, with_fake=True, mode=mode))
    assert done.returncode == 0
    assert mark.read_text() == "x\n", "the game must start once, not twice and not never"
    assert f"starting {program[0]} as it is" in done.stderr
    assert not any(c[:1] == ["launch"] and c[-1:] != ["true"] for c in calls(box)), calls(box)


def test_no_powerprofilesctl_at_all_starts_the_game_as_it_is(box):
    program, mark = counting_program(box)
    done = run(*program, env=env_for(box, with_fake=False))
    assert done.returncode == 0 and mark.read_text() == "x\n"
    assert "no performance power profile" in done.stderr and f"starting {program[0]} as it is" in done.stderr
    assert calls(box) == []


def test_the_exit_status_and_output_of_the_game_are_the_games_own_without_the_profile(box):
    done = run("sh", "-c", "echo out; echo err >&2; exit 9", env=env_for(box, with_fake=False))
    assert done.returncode == 9 and done.stdout == "out\n" and "err\n" in done.stderr


@pytest.mark.parametrize("mode", ["list-hangs", "trial-hangs"])
def test_a_daemon_that_does_not_answer_holds_the_game_up_for_five_seconds_per_question_not_for_ever(box, mode):
    program, mark = counting_program(box)
    began = time.monotonic()
    done = run(*program, env=env_for(box, with_fake=True, mode=mode), timeout=50)
    took = time.monotonic() - began
    assert done.returncode == 0 and mark.read_text() == "x\n"
    assert 4.5 < took < 20, took
    assert "starting" in done.stderr


def test_a_program_name_that_looks_like_an_option_is_still_a_program(box):
    done = run("-h", env=env_for(box, with_fake=False))
    assert done.returncode == 127 and "invalid option" not in done.stderr


def test_without_a_program_it_prints_the_usage_and_fails(box):
    done = run(env=env_for(box, with_fake=True))
    assert done.returncode == 2 and done.stdout == "" and done.stderr.startswith("usage: game-performance")
    assert calls(box) == [], "no question is asked of the daemon when there is nothing to start"


def test_the_environment_is_unchanged_apart_from_what_bash_adds(box):
    env = {**env_for(box, with_fake=False), "TGOS_PROBE": "kept", "LD_PRELOAD": "", "HOME": "/nonexistent-home", "DRI_PRIME": "0"}
    probe = [sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"]
    with_shim = json.loads(run(*probe, env=env).stdout)
    without = json.loads(subprocess.run(probe, capture_output=True, text=True, env=env, timeout=20).stdout)
    assert set(without) <= set(with_shim)
    assert set(with_shim) - set(without) <= BASH_ADDS, set(with_shim) - set(without)
    assert {k: v for k, v in with_shim.items() if k in without} == without


def test_without_the_profile_the_program_replaces_the_script_it_is_the_same_process(box):
    pid_file = box["tmp"] / "pid"
    proc = subprocess.Popen([str(SHIM), "sh", "-c", f"echo $$ > {pid_file}; sleep 30"], env=env_for(box, with_fake=False), stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if pid_file.exists() and pid_file.read_text().strip():
                break
            time.sleep(0.05)
        assert int(pid_file.read_text()) == proc.pid
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == -signal.SIGTERM
    finally:
        proc.kill()
        proc.wait()


def test_a_closed_standard_error_does_not_stop_the_game(box):
    r, w = os.pipe()
    os.close(r)
    try:
        done = subprocess.run([str(SHIM), "sh", "-c", "echo started"], stdout=subprocess.PIPE, stderr=w, text=True, env=env_for(box, with_fake=False), timeout=20)
    finally:
        os.close(w)
    assert done.returncode == 0 and done.stdout == "started\n"


# --- what the script may touch ---------------------------------------------------------------------------------------------------------------

def test_the_script_asks_the_daemon_for_a_hold_and_changes_nothing_itself():
    text = SHIM.read_text()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    for word in ("sysctl", "/sys/", "/proc/", "cpupower", "tuned-adm", "sudo", "pkexec", "set performance"):
        assert word not in code, word
    # No file is written: the only redirections are to /dev/null and between the standard streams (the usage line and the note go to standard error).
    rest = re.sub(r"[0-9]?>\s*/dev/null|[0-9]?>&[0-9]", "", code)
    assert ">" not in rest.replace("</dev/null", ""), rest
    assert "powerprofilesctl launch" in code and "powerprofilesctl set" not in code, "a hold that ends with the game, never a setting that stays"


# --- the file and the build ------------------------------------------------------------------------------------------------------------------

def test_the_file_is_a_bash_script_and_the_build_installs_it_as_a_program():
    assert SHIM.read_text().startswith("#!/usr/bin/bash\n")
    assert stat.S_IMODE(SHIM.stat().st_mode) & 0o111, "the image file must be executable"
    assert SHIM.relative_to(FILES).as_posix() == "usr/bin/game-performance"


def step3(root: Path, ctx: Path) -> subprocess.CompletedProcess:
    """Run build.sh's step 3 (the loop that installs image/files) with every absolute target moved below `root`."""
    build = (REPO / "image" / "build" / "build.sh").read_text()
    start = build.index('(cd "$CTX/image/files" && find . -type d -name __pycache__ -prune -o -type d -print)')
    end = build.index('install -D -m 0644 "$CTX/image/README.md"')
    block = build[start:end].replace('"/$d"', '"$ROOT/$d"').replace('"/${f#./}"', '"$ROOT/${f#./}"')
    assert block.count("$ROOT") == 3, block
    return subprocess.run(["bash", "-euo", "pipefail", "-c", block], env={"PATH": os.environ["PATH"], "LC_ALL": "C", "CTX": str(ctx), "ROOT": str(root)},
                          capture_output=True, text=True, timeout=60)


def fake_context(tmp_path: Path) -> Path:
    ctx = tmp_path / "ctx"
    (ctx / "image" / "files" / "usr" / "bin").mkdir(parents=True)
    (ctx / "image" / "files" / "usr" / "bin" / "game-performance").write_text(SHIM.read_text())
    (ctx / "image" / "files" / "usr" / "bin" / "gamemoderun").write_text("#!/usr/bin/bash\n# stand-in\n")
    (ctx / "image" / "files" / "usr" / "bin" / "tgos").write_text("#!/bin/sh\n")
    (ctx / "image" / "files" / "etc").mkdir()
    (ctx / "image" / "files" / "etc" / "other.conf").write_text("x\n")
    return ctx


def test_the_build_installs_the_stand_in_as_a_program_when_the_base_has_none(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    done = step3(root, fake_context(tmp_path))
    assert done.returncode == 0, done.stderr
    installed = root / "usr" / "bin" / "game-performance"
    assert installed.read_text() == SHIM.read_text() and stat.S_IMODE(installed.stat().st_mode) == 0o755
    assert (root / "usr" / "bin" / "gamemoderun").exists()
    assert "NOTE" not in done.stdout


def test_the_build_leaves_a_real_game_performance_of_the_base_alone_and_still_installs_the_rest(tmp_path):
    root = tmp_path / "root"
    (root / "usr" / "bin").mkdir(parents=True)
    real = root / "usr" / "bin" / "game-performance"
    real.write_text("#!/bin/sh\n# the base's own\n")
    real.chmod(0o755)
    done = step3(root, fake_context(tmp_path))
    assert done.returncode == 0, done.stderr
    assert real.read_text() == "#!/bin/sh\n# the base's own\n"
    assert re.search(r"NOTE: the base ships /usr/bin/game-performance", done.stdout)
    assert (root / "usr" / "bin" / "gamemoderun").exists(), "the other stand-in is not affected"
    assert (root / "usr" / "bin" / "tgos").exists() and (root / "etc" / "other.conf").exists()


def test_a_real_gamemoderun_is_still_left_alone_and_game_performance_is_still_installed(tmp_path):
    root = tmp_path / "root"
    (root / "usr" / "bin").mkdir(parents=True)
    (root / "usr" / "bin" / "gamemoderun").write_text("#!/bin/sh\n# real\n")
    done = step3(root, fake_context(tmp_path))
    assert done.returncode == 0, done.stderr
    assert (root / "usr" / "bin" / "gamemoderun").read_text() == "#!/bin/sh\n# real\n"
    assert (root / "usr" / "bin" / "game-performance").read_text() == SHIM.read_text()
    assert re.search(r"NOTE: the base ships /usr/bin/gamemoderun", done.stdout)
