"""Everyday annoyance 15 of docs/linux-annoyances.md: "game-performance %command%" (a CachyOS program that guides copy) in Steam's launch options stops a game from
starting when the image has no program of that name. TGOS ships one that starts the program unchanged. UNIT: the script is run with bash here; nothing was started in Steam,
and no power profile was ever asked for."""
from __future__ import annotations

import os
import re
import signal
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SHIM = FILES / "usr" / "bin" / "game-performance"
ENV = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
# What bash itself puts into the environment of a program that a script starts (the script text sets none).
BASH_ADDS = {"PWD", "SHLVL", "_", "OLDPWD"}


def run(*args: str, env: dict | None = None, stdin: str = "", cwd=None, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(SHIM), *args], capture_output=True, text=True, input=stdin, env=env if env is not None else ENV, timeout=20, cwd=cwd, **kw)


def direct(*args: str, env: dict | None = None, cwd=None, **kw) -> subprocess.CompletedProcess:
    """The same program started without the shim: the baseline."""
    return subprocess.run(list(args), capture_output=True, text=True, env=env if env is not None else ENV, timeout=20, cwd=cwd, **kw)


# --- what the program sees ---------------------------------------------------------------------------------------------------------------

def test_it_starts_the_program_and_hands_on_its_output_and_exit_status():
    done = run("sh", "-c", "echo out; echo err >&2; exit 7")
    assert done.returncode == 7
    assert done.stdout == "out\n"
    assert "err\n" in done.stderr


def test_arguments_arrive_unchanged_spaces_quotes_and_all():
    awkward = ["a b", "c'd", 'e"f', "$HOME", "*", "-n", "", "g\nh", "--", "-h", "--version"]
    done = run(sys.executable, "-c", "import sys; print(repr(sys.argv[1:]))", *awkward)
    assert done.returncode == 0
    assert done.stdout.strip() == repr(awkward)


def test_a_program_name_that_looks_like_an_option_is_still_a_program():
    """`game-performance -h` must not be read by bash's exec as an option of exec."""
    done = run("-h")
    assert done.returncode == 127 and "invalid option" not in done.stderr


def test_standard_input_passes_through():
    assert run("cat", stdin="in\n").stdout == "in\n"


def test_the_environment_is_unchanged_apart_from_what_bash_adds():
    env = {**ENV, "TGOS_PROBE": "kept", "LD_PRELOAD": "", "HOME": "/nonexistent-home", "LD_LIBRARY_PATH": "/x:/y", "DRI_PRIME": "0"}
    probe = [sys.executable, "-c", "import json, os; print(json.dumps(dict(os.environ)))"]
    import json
    with_shim = json.loads(run(*probe, env=env).stdout)
    without = json.loads(direct(*probe, env=env).stdout)
    assert set(without) <= set(with_shim)
    assert set(with_shim) - set(without) <= BASH_ADDS, set(with_shim) - set(without)
    assert {k: v for k, v in with_shim.items() if k in without} == without
    assert "LD_PRELOAD" in with_shim and with_shim["LD_PRELOAD"] == ""


def test_the_program_replaces_the_script_it_is_the_same_process(tmp_path):
    """exec: the game is the process Steam started, so a signal sent to it reaches the game and no orphan is left behind."""
    pid_file = tmp_path / "pid"
    proc = subprocess.Popen([str(SHIM), "sh", "-c", f'echo $$ > {pid_file}; sleep 30'], env=ENV, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if pid_file.exists() and pid_file.read_text().strip():
                break
            subprocess.run(["sleep", "0.05"])
        assert int(pid_file.read_text()) == proc.pid
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=10) == -signal.SIGTERM
    finally:
        proc.kill()
        proc.wait()


def test_signal_dispositions_the_working_directory_and_the_umask_are_the_programs_own(tmp_path):
    probe = ["sh", "-c", "grep -E '^(SigIgn|SigBlk):' /proc/self/status; pwd -P; umask"]
    kw = dict(cwd=tmp_path, preexec_fn=lambda: (os.umask(0o027), signal.signal(signal.SIGHUP, signal.SIG_IGN)))
    assert run(*probe, **kw).stdout == direct(*probe, **kw).stdout
    assert "0027" in run(*probe, **kw).stdout and str(tmp_path.resolve()) in run(*probe, **kw).stdout


def test_a_program_that_does_not_exist_ends_like_the_shell_ends_it():
    done = run("/nonexistent/program-of-tgos")
    assert done.returncode == 127


# --- what the person is told ---------------------------------------------------------------------------------------------------------------

def test_it_says_on_standard_error_that_it_is_not_part_of_tgos():
    done = run("true")
    assert done.returncode == 0 and done.stdout == ""
    assert "not part of TGOS" in done.stderr and "true" in done.stderr


def test_a_closed_standard_error_does_not_stop_the_game():
    """A launcher that closes the read end of stderr must not kill the script with SIGPIPE before it starts the game."""
    r, w = os.pipe()
    os.close(r)
    try:
        done = subprocess.run([str(SHIM), "sh", "-c", "echo started"], stdout=subprocess.PIPE, stderr=w, text=True, env=ENV, timeout=20)
    finally:
        os.close(w)
    assert done.returncode == 0 and done.stdout == "started\n"


def test_without_a_program_it_prints_the_usage_and_fails():
    done = run()
    assert done.returncode == 2
    assert done.stdout == "" and done.stderr.startswith("usage: game-performance")


def test_steams_launch_line_works_with_the_real_command_line_of_a_game():
    """Steam runs `game-performance <game> <options>` for the line `game-performance %command% -windowed`."""
    done = run("sh", "-c", 'echo "$@"', "game", "-windowed", "-novid")
    assert done.stdout == "-windowed -novid\n" and done.returncode == 0


# --- it asks nothing of any daemon and changes nothing ---------------------------------------------------------------------------------------

def test_the_script_does_not_talk_to_a_power_daemon_or_change_a_setting():
    code = "\n".join(line for line in SHIM.read_text().splitlines() if not line.lstrip().startswith("#"))
    for word in ("powerprofilesctl", "tuned", "busctl", "dbus", "sysctl", "/sys/", "/proc/", "cpupower", "sudo", "pkexec", "systemd-inhibit", "timeout"):
        assert word not in code, word
    rest = re.sub(r"[0-9]?>&[0-9]", "", code)
    assert ">" not in rest, rest        # no file is written; the usage line and the note go to standard error


def test_a_power_profile_client_on_the_path_is_never_called(tmp_path):
    """The script must not call a `powerprofilesctl` even when there is one: it would flip the profile (tuned-ppd switches TuneD profiles for a hold)."""
    log = tmp_path / "calls"
    fake = tmp_path / "bin" / "powerprofilesctl"
    fake.parent.mkdir()
    fake.write_text(f"#!/bin/sh\necho \"$@\" >> {log}\nexit 0\n")
    fake.chmod(0o755)
    env = {"PATH": f"{fake.parent}:{os.environ['PATH']}", "LC_ALL": "C"}
    assert run("true", env=env).returncode == 0
    assert not log.exists()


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
    assert block.count("$ROOT") == 5, block   # two for folders (test and make), two for files (test and install)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", block], env={**ENV, "CTX": str(ctx), "ROOT": str(root)}, capture_output=True, text=True, timeout=60)


def fake_context(tmp_path: Path) -> Path:
    ctx = tmp_path / "ctx"
    (ctx / "image" / "files" / "usr" / "bin").mkdir(parents=True)
    (ctx / "image" / "files" / "usr" / "bin" / "game-performance").write_text(SHIM.read_text())
    (ctx / "image" / "files" / "usr" / "bin" / "gamemoderun").write_text("#!/usr/bin/bash\n# stand-in\n")
    (ctx / "image" / "files" / "usr" / "bin" / "tgos").write_text("#!/bin/sh\n")
    (ctx / "image" / "files" / "usr" / "bin" / "game-performance2").write_text("#!/bin/sh\n# another file whose name starts alike\n")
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
    assert re.search(r"NOTE: the base ships /usr/bin/game-performance;", done.stdout)
    assert (root / "usr" / "bin" / "gamemoderun").exists(), "the other stand-in is not affected"
    assert (root / "usr" / "bin" / "game-performance2").exists(), "a file whose name only starts alike is installed"
    assert (root / "usr" / "bin" / "tgos").exists() and (root / "etc" / "other.conf").exists()


def test_a_real_gamemoderun_is_still_left_alone_and_game_performance_is_still_installed(tmp_path):
    root = tmp_path / "root"
    (root / "usr" / "bin").mkdir(parents=True)
    (root / "usr" / "bin" / "gamemoderun").write_text("#!/bin/sh\n# real\n")
    done = step3(root, fake_context(tmp_path))
    assert done.returncode == 0, done.stderr
    assert (root / "usr" / "bin" / "gamemoderun").read_text() == "#!/bin/sh\n# real\n"
    assert (root / "usr" / "bin" / "game-performance").read_text() == SHIM.read_text()
    assert re.search(r"NOTE: the base ships /usr/bin/gamemoderun;", done.stdout)
