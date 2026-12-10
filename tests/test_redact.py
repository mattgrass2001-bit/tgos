"""tools/redact.py: the user names of every PC the project lived on, and the network name, never reach a published file (E-061)."""
import subprocess
import sys
from pathlib import Path

REDACT = Path(__file__).resolve().parents[1] / "tools" / "redact.py"


def run(*args, env=None):
    return subprocess.run([sys.executable, "-I", str(REDACT), *map(str, args)], capture_output=True, text=True, env=env)


def test_names_from_the_option_and_from_the_names_file(tmp_path):
    (tmp_path / "ev").mkdir()
    f = tmp_path / "ev" / "log.txt"
    f.write_text("C:\\Users\\OldName\\x /var/home/newname/tgos on Lab-Box\n", encoding="utf-8")
    names = tmp_path / "redact-names"
    names.write_text("# names of the old PC\noldname\n\n", encoding="utf-8")
    r = run(tmp_path / "ev", "lab-box", "--user", "newname", "--names-file", names)
    assert r.returncode == 0 and "1 with 3 places to change" in r.stdout and "(2 user name(s))" in r.stdout
    assert "OldName" in f.read_text()  # counting only
    r = run(tmp_path / "ev", "lab-box", "--user", "newname", "--names-file", names, "--write")
    assert f.read_text() == "C:\\Users\\user\\x /var/home/user/tgos on lab-pc\n"


def test_a_short_name_is_refused(tmp_path):
    names = tmp_path / "redact-names"
    names.write_text("ab\n", encoding="utf-8")
    r = run(tmp_path, "lab-box", "--user", "newname", "--names-file", names)
    assert r.returncode != 0 and "['ab']" in r.stderr


def test_without_a_names_file_the_option_alone_counts(tmp_path):
    (tmp_path / "a.txt").write_text("someone", encoding="utf-8")
    r = run(tmp_path, "lab-box", "--user", "someone", "--names-file", tmp_path / "missing")
    assert r.returncode == 0 and "1 with 1 places to change" in r.stdout and "(1 user name(s))" in r.stdout
