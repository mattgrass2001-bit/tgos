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


def test_file_and_folder_names_are_renamed_too(tmp_path):
    """On 2026-12-10 nine evidence files still carried the old user name in their names: the contents pass never looked at names."""
    d = tmp_path / "ev" / "run__mnt_c_Users_OldName_x"
    d.mkdir(parents=True)
    (d / "top__OldName__Lab-Box.txt").write_text("nothing to change", encoding="utf-8")
    (tmp_path / "ev" / "plain.txt").write_text("plain", encoding="utf-8")
    r = run(tmp_path / "ev", "lab-box", "--user", "oldname", "--names-file", tmp_path / "missing")
    assert r.returncode == 0 and "2 file or folder names to rename" in r.stdout and d.exists()
    r = run(tmp_path / "ev", "lab-box", "--user", "oldname", "--names-file", tmp_path / "missing", "--write")
    assert "2 file or folder names renamed" in r.stdout
    assert sorted(p.relative_to(tmp_path / "ev").as_posix() for p in (tmp_path / "ev").rglob("*")) == [
        "plain.txt", "run__mnt_c_Users_user_x", "run__mnt_c_Users_user_x/top__user__lab-pc.txt"]


def test_a_short_name_is_refused(tmp_path):
    names = tmp_path / "redact-names"
    names.write_text("ab\n", encoding="utf-8")
    r = run(tmp_path, "lab-box", "--user", "newname", "--names-file", names)
    assert r.returncode != 0 and "['ab']" in r.stderr


def test_without_a_names_file_the_option_alone_counts(tmp_path):
    (tmp_path / "a.txt").write_text("someone", encoding="utf-8")
    r = run(tmp_path, "lab-box", "--user", "someone", "--names-file", tmp_path / "missing")
    assert r.returncode == 0 and "1 with 1 places to change" in r.stdout and "(1 user name(s))" in r.stdout
