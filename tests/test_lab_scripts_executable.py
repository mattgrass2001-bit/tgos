"""Every script that a lab script starts by its path, as a command, must be executable.

The first release run in the container lab (2026-12-15, 0.1.8) stopped in step 1: lab/release-build.sh starts
"$REPO/lab/image-helper-test.sh" directly, and git kept that file without its executable bit, so bash said "Permission
denied". The old lab ran on a Windows folder, where every file looks executable, so no run before showed it. The test
reads the files' modes on disk (git sets them from its index at checkout, and `git archive` keeps them), not git itself:
in the lab the repository is a worktree whose git folder is not inside the container.
"""
import os
import re
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# A path at the place of a command: at the start of a line or after ; & | ( { ! $( then do, after any VAR=value words.
# "bash $REPO/lab/x.sh", "source ...", "python3 ..." and "< $REPO/lab/x.sh" do not count: they need no executable bit.
_START = r'(?:^|[;&|({!]|\bthen\b|\bdo\b|\$\()\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+)*'
_CALL_REPO = re.compile(_START + r'"?\$\{?REPO\}?/lab/([\w./-]+\.(?:sh|py))\b')
_CALL_SNAP = re.compile(_START + r'"?\$\{?SNAP\}?/lab/([\w./-]+\.(?:sh|py))\b')
_CALL_L = re.compile(_START + r'"?\$\{?L\}?/([\w./-]+\.(?:sh|py))\b')
_L_IS_LAB = re.compile(r'^\s*L="?\$\{?REPO\}?/lab"?(?:;|\s|$)', re.M)


def _scripts():
    return sorted({*ROOT.glob("lab/**/*.sh"), *ROOT.glob(".github/scripts/*.sh")})


def started_by_path():
    """(file, line number, path under lab/) for every command that is a lab script's own path."""
    for f in _scripts():
        text = f.read_text(errors="replace")
        patterns = [_CALL_REPO, _CALL_SNAP] + ([_CALL_L] if _L_IS_LAB.search(text) else [])
        for n, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for p in patterns:
                for m in p.finditer(line):
                    yield f.relative_to(ROOT), n, m.group(1)


def test_the_finder_sees_the_calls_of_the_release_run():
    calls = {(str(f), target) for f, _, target in started_by_path()}
    # the two that stopped the run, and some that always worked: if the pattern stops seeing them, this test is blind
    for f, target in [("lab/release-build.sh", "image-helper-test.sh"), ("lab/release-build.sh", "github-scripts-test.sh"),
                      ("lab/release-all.sh", "release-build.sh"), ("lab/release-all.sh", "image-install-test.sh"),
                      ("lab/release-test.sh", "vm-ssh.sh")]:
        assert (f, target) in calls, (f, target)


def test_the_finder_skips_what_needs_no_executable_bit():
    for line in ['bash "$REPO/lab/x.sh"', 'source "$REPO/lab/bases.sh"', 'python3 "$REPO/lab/x.py"', 'podman run IMAGE bash -s 1 <"$REPO/lab/x.sh"',
                 'echo "see $REPO/lab/x.sh"', '# "$REPO/lab/x.sh"']:
        assert not any(p.search(line) for p in (_CALL_REPO, _CALL_SNAP, _CALL_L)), line
    for line in ['"$REPO/lab/x.sh" a b', '  X=1 "$REPO/lab/x.sh"', 'out=$("$REPO/lab/x.sh")', 'if ! "$REPO/lab/x.sh"; then', 'a && "$L/x.sh"']:
        assert any(p.search(line) for p in (_CALL_REPO, _CALL_SNAP, _CALL_L)), line


def test_every_script_started_by_path_is_executable():
    missing, not_exec = [], []
    for f, n, target in started_by_path():
        path = ROOT / "lab" / target
        if not path.is_file():
            missing.append(f"{f}:{n}: lab/{target}")
        elif not path.stat().st_mode & stat.S_IXUSR or not os.access(path, os.X_OK):
            not_exec.append(f"{f}:{n}: lab/{target}")
    assert not missing, "started but not in the repository: " + "; ".join(missing)
    assert not not_exec, "started by path but not executable (git update-index --chmod=+x): " + "; ".join(sorted(set(not_exec)))
