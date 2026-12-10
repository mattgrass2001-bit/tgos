"""lab/pty-drive.py: answers a script's questions in a real terminal (lab/handoff-setup-test.sh, E-061)."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

DRIVE = Path(__file__).resolve().parents[1] / "lab" / "pty-drive.py"
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="pseudo-terminals: Linux")
SCRIPT = 'read -r -p "Name? [Y/n] " n; read -r -s -p "Secret: " s; echo; echo "hello $n, ${#s} characters"; [ -t 0 ] && echo "a terminal"; exit 7'


def test_questions_are_answered_and_a_secret_from_the_environment_is_not_shown():
    env = dict(os.environ, PW="abc-secret")
    r = subprocess.run([sys.executable, str(DRIVE), "20", r"Name\? \[Y/n\]=>Ada", "Secret:=>$PW", "--", "bash", "-c", SCRIPT],
                       capture_output=True, text=True, env=env, timeout=60)
    assert "hello Ada, 10 characters" in r.stdout and "a terminal" in r.stdout
    assert "abc-secret" not in r.stdout and r.stdout.rstrip().endswith("exit: 7")


def test_a_program_that_waits_is_stopped():
    r = subprocess.run([sys.executable, str(DRIVE), "2", "--", "bash", "-c", 'read -r -p "never answered " x'],
                       capture_output=True, text=True, timeout=60)
    assert "never answered" in r.stdout and r.stdout.rstrip().endswith("exit: killed after 2 s")
