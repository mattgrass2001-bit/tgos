"""Everyday annoyance 2 of docs/linux-annoyances.md: "gamemoderun %command%" in Steam's launch options stops a game from starting when the image has no
program of that name. TGOS ships one that starts the program unchanged. UNIT: the script is run with bash here; nothing was started in Steam."""
from __future__ import annotations

import os
import re
import signal
import stat
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SHIM = FILES / "usr" / "bin" / "gamemoderun"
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
    """`gamemoderun -h` must not be read by bash's exec as an option of exec."""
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
    assert "LD_PRELOAD" in with_shim and with_shim["LD_PRELOAD"] == ""      # no GameMode library is put in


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


# --- settings in front of the program, which GameMode's own script takes (KI-573) -----------------------------------------------------------------

def test_settings_behind_gamemoderun_reach_the_program():
    """`gamemoderun MANGOHUD=1 PROTON_USE_WINED3D=1 %command%`, a line from guides, tried to start a program called MANGOHUD=1."""
    done = run("TGOS_A=1", "tgos_b=x y=z", "TGOS_C=", "sh", "-c", 'echo "$TGOS_A|$tgos_b|${TGOS_C-unset}|$1"', "game", "D=2")
    assert (done.returncode, done.stdout) == (0, "1|x y=z||D=2\n"), done.stderr      # what stands behind the program is the program's
    assert "starting sh without it" in done.stderr


def test_a_program_whose_path_has_an_equals_sign_still_starts(tmp_path):
    for name in ("a=b", "1=2"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "game").write_text("#!/bin/sh\necho started $TGOS_A\n")
        (folder / "game").chmod(0o755)
        assert run(str(folder / "game")).stdout == "started\n"
        assert run("TGOS_A=1", str(folder / "game")).stdout == "started 1\n"


@pytest.mark.parametrize("name", ["before", "x", "i", "game", "args"])
def test_no_variable_of_the_player_is_lost_to_one_of_the_script(name):
    show = [sys.executable, "-c", f"import os; print(os.environ.get({name!r}))"]
    assert run(*show, env={**ENV, name: "mine"}).stdout == "mine\n" == run(f"{name}=mine", *show).stdout


@pytest.mark.parametrize("before", ["1A=2", "=/opt/a=b/none", "/opt/a=b/none"])
def test_a_first_word_that_is_neither_a_setting_nor_there_is_left_out(before):
    r = run("/bin/echo", "played", env={**ENV, "GAMEMODERUNEXEC": before})
    assert (r.returncode, r.stdout) == (0, "played\n"), r.stderr


def test_a_language_that_is_not_installed_does_not_stop_the_game():
    """bash says so on standard error, and a closed pipe there would end the script."""
    read, write = os.pipe()
    os.close(read)
    try:
        r = subprocess.run([str(SHIM), "LC_ALL=xx_XX.utf8", "/bin/echo", "played"], env=ENV, stdout=subprocess.PIPE, stderr=write, text=True, timeout=30)
    finally:
        os.close(write)
    assert (r.returncode, r.stdout) == (0, "played\n")


def test_settings_alone_are_no_program():
    done = run("TGOS_A=1")
    assert done.returncode == 2 and done.stdout == "" and "no program" in done.stderr


def test_the_command_that_gamemode_puts_before_the_game_is_put_there():
    probe = ("sh", "-c", 'echo "$TGOS_A|$TGOS_B"')
    for before, printed in (("env TGOS_A=1", "1|\n"), ("TGOS_A=1 TGOS_B=2", "1|2\n"), ("", "|\n"), ("no-such-program-of-tgos -x", "|\n")):
        done = run(*probe, env={**ENV, "GAMEMODERUNEXEC": before})
        assert (done.returncode, done.stdout) == (0, printed), (before, done.stderr)
    assert run("TGOS_B=3", *probe, env={**ENV, "GAMEMODERUNEXEC": "env TGOS_A=1"}).stdout == "1|3\n"


# --- what the person is told ---------------------------------------------------------------------------------------------------------------

def test_it_says_on_standard_error_that_gamemode_is_not_used():
    done = run("true")
    assert done.returncode == 0 and done.stdout == ""
    assert "GameMode is not part of TGOS" in done.stderr and "true" in done.stderr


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
    assert done.stdout == "" and done.stderr.startswith("usage: gamemoderun")


def test_steams_launch_line_works_with_the_real_command_line_of_a_game():
    """Steam runs `gamemoderun <game> <options>` for the line `gamemoderun %command% -windowed`."""
    done = run("sh", "-c", 'echo "$@"', "game", "-windowed", "-novid")
    assert done.stdout == "-windowed -novid\n" and done.returncode == 0


# --- the file and the build ------------------------------------------------------------------------------------------------------------------

def test_the_file_is_a_bash_script_and_the_build_installs_it_as_a_program():
    assert SHIM.read_text().startswith("#!/usr/bin/bash\n")
    assert stat.S_IMODE(SHIM.stat().st_mode) & 0o111, "the image file must be executable"
    assert SHIM.relative_to(FILES).as_posix() == "usr/bin/gamemoderun"


def step3(root: Path, ctx: Path) -> subprocess.CompletedProcess:
    """Run build.sh's step 3 (the loop that installs image/files) with every absolute target moved below `root`."""
    build = (REPO / "image" / "build" / "build.sh").read_text()
    start = build.index('(cd "$CTX/image/files" && find . -type d -name __pycache__ -prune -o -type d -print)')
    end = build.index('install -D -m 0644 "$CTX/image/README.md"')
    block = build[start:end]
    block = block.replace('"/$d"', '"$ROOT/$d"').replace('"/${f#./}"', '"$ROOT/${f#./}"')
    assert block.count("$ROOT") == 5, block                     # two for folders (test and make), three for files (two tests and install)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", block], env={**ENV, "CTX": str(ctx), "ROOT": str(root)}, capture_output=True, text=True, timeout=60)


def fake_context(tmp_path: Path) -> Path:
    ctx = tmp_path / "ctx"
    (ctx / "image" / "files" / "usr" / "bin").mkdir(parents=True)
    (ctx / "image" / "files" / "usr" / "bin" / "gamemoderun").write_text(SHIM.read_text())
    (ctx / "image" / "files" / "usr" / "bin" / "tgos").write_text("#!/bin/sh\n")
    (ctx / "image" / "files" / "etc").mkdir()
    (ctx / "image" / "files" / "etc" / "other.conf").write_text("x\n")
    return ctx


def test_the_build_installs_the_shim_as_a_program_when_the_base_has_none(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    done = step3(root, fake_context(tmp_path))
    assert done.returncode == 0, done.stderr
    installed = root / "usr" / "bin" / "gamemoderun"
    assert installed.read_text() == SHIM.read_text() and stat.S_IMODE(installed.stat().st_mode) == 0o755
    assert stat.S_IMODE((root / "etc" / "other.conf").stat().st_mode) == 0o644


def test_the_build_replaces_an_older_one_of_its_own(tmp_path):
    """Found in the lab (E-965): it builds on a finished TGOS image, so the old stand-in stayed, and the case failed on it."""
    root = tmp_path / "root"
    (root / "usr" / "bin").mkdir(parents=True)
    old = root / "usr" / "bin" / "gamemoderun"
    old.write_text("#!/usr/bin/bash\n# TGOS: starts the given program as it is.\nexec \"$@\"\n")
    done = step3(root, fake_context(tmp_path))
    assert done.returncode == 0 and old.read_text() == SHIM.read_text() and "NOTE" not in done.stdout
    assert all((REPO / f"image/files/usr/bin/{x}").read_text().splitlines()[1].startswith("# TGOS: ") for x in ("gamemoderun", "game-performance"))


def test_the_build_leaves_a_real_gamemoderun_of_the_base_alone(tmp_path):
    root = tmp_path / "root"
    (root / "usr" / "bin").mkdir(parents=True)
    real = root / "usr" / "bin" / "gamemoderun"
    real.write_text("#!/bin/sh\n# the real GameMode\n")
    real.chmod(0o755)
    done = step3(root, fake_context(tmp_path))
    assert done.returncode == 0, done.stderr
    assert real.read_text() == "#!/bin/sh\n# the real GameMode\n"
    assert re.search(r"NOTE: the base ships /usr/bin/gamemoderun", done.stdout)
    assert (root / "usr" / "bin" / "tgos").exists() and (root / "etc" / "other.conf").exists()      # everything else is installed
