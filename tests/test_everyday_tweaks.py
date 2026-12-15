"""Everyday annoyances 6, 10 and 11 of docs/linux-annoyances.md: three opt-in fixes that a person turns on with `ujust tgos-tweaks` (a Bluetooth headset that drops to call quality,
sound that pops after a pause, a cursor that flickers). Each is one file in the person's own settings folder. UNIT: the helper program is run with Python and the recipe with
`just` (when it is installed); WirePlumber, KWin and systemd were not started, so that the files do what they say is [UNTESTED]."""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
HELPER = FILES / "usr" / "libexec" / "tgos" / "tgos-tweak"
JUST = FILES / "usr" / "share" / "ublue-os" / "just" / "60-custom.just"
BT = "wireplumber/wireplumber.conf.d/60-tgos-bluetooth-keep-quality.conf"
SOUND = "wireplumber/wireplumber.conf.d/60-tgos-sound-no-idle-suspend.conf"
CURSOR = "environment.d/99-tgos-software-cursor.conf"
FILE_OF = {"bluetooth-headset": BT, "sound-idle": SOUND, "software-cursor": CURSOR}


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    h.mkdir()
    return h


def env_of(home: Path, **extra) -> dict:
    e = {"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)}
    e.update(extra)
    return e


def tweak(home: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(HELPER), *args], capture_output=True, text=True, env=env or env_of(home), timeout=30)


def tree(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() or p.is_symlink())


def code(path: Path) -> list[str]:
    """The lines of a settings file without comments and blank lines."""
    return [l.strip() for l in path.read_text().splitlines() if l.strip() and not l.strip().startswith("#")]


# --- what the files say -------------------------------------------------------------------------------------------------------------------

def test_every_tweak_writes_exactly_one_file_and_nothing_else(home):
    for name, rel in FILE_OF.items():
        done = tweak(home, name, "on")
        assert done.returncode == 0, done.stderr
        assert tree(home) == [".config/" + rel], name
        assert stat.S_IMODE((home / ".config" / rel).stat().st_mode) == 0o644
        assert tweak(home, name, "off").returncode == 0
        assert tree(home) == []


def test_bluetooth_file_turns_off_only_the_autoswitch(home):
    tweak(home, "bluetooth-headset", "on")
    lines = code(home / ".config" / BT)
    assert lines == ["wireplumber.settings = {", "bluetooth.autoswitch-to-headset-profile = false", "}"]


def test_sound_file_sets_a_timeout_of_zero_for_both_directions(home):
    tweak(home, "sound-idle", "on")
    lines = code(home / ".config" / SOUND)
    text = "\n".join(lines)
    assert lines[0] == "monitor.alsa.rules = [" and lines[-1] == "]"
    assert text.count("session.suspend-timeout-seconds = 0") == 1
    assert re.findall(r'node\.name = "([^"]+)"', text) == ["~alsa_output.*", "~alsa_input.*"]      # "~" makes it a pattern; Bazzite's own rule for the Deck matches the same way
    assert "update-props" in text and "matches = [" in text and "actions = {" in text
    # brackets and braces balance
    assert text.count("{") == text.count("}") and text.count("[") == text.count("]")


def test_cursor_file_is_one_variable_for_the_user_session(home):
    tweak(home, "software-cursor", "on")
    assert code(home / ".config" / CURSOR) == ["KWIN_FORCE_SW_CURSOR=1"]


def test_every_file_names_its_way_back_and_carries_the_mark(home):
    for name, rel in FILE_OF.items():
        tweak(home, name, "on")
        first = (home / ".config" / rel).read_text().splitlines()[0]
        assert first.startswith("# Written by `ujust tgos-tweaks`") and f"ujust tgos-tweaks {name} off" in first


def test_the_cost_is_written_in_each_file_and_said_when_it_is_turned_on(home):
    for name, rel in FILE_OF.items():
        done = tweak(home, name, "on")
        assert "Cost" in done.stdout, name
        assert "Cost" in (home / ".config" / rel).read_text(), name


# --- turning on and off -------------------------------------------------------------------------------------------------------------------

def test_list_shows_the_state(home):
    out = tweak(home).stdout
    for name in FILE_OF:
        assert re.search(rf"^\s+{name}\s+off\s", out, re.M), out
    tweak(home, "sound-idle", "on")
    out = tweak(home, "list").stdout
    assert re.search(r"^\s+sound-idle\s+on\s", out, re.M) and re.search(r"^\s+bluetooth-headset\s+off\s", out, re.M)


def test_on_twice_and_off_twice_change_nothing_the_second_time(home):
    tweak(home, "sound-idle", "on")
    p = home / ".config" / SOUND
    old = os.stat(p).st_mtime_ns
    again = tweak(home, "sound-idle", "on")
    assert again.returncode == 0 and "already" in again.stdout and os.stat(p).st_mtime_ns == old
    tweak(home, "sound-idle", "off")
    gone = tweak(home, "sound-idle", "off")
    assert gone.returncode == 0 and "already" in gone.stdout


def test_status_is_the_default_and_says_what_it_does(home):
    s = tweak(home, "bluetooth-headset").stdout
    assert "bluetooth-headset: off" in s and "Complaint:" in s and "Cost:" in s and "File:" in s
    assert tree(home) == []                                       # looking writes nothing
    tweak(home, "bluetooth-headset", "on")
    assert "bluetooth-headset: on" in tweak(home, "bluetooth-headset", "status").stdout


def test_it_says_what_to_do_for_the_change_to_take_effect(home):
    assert "systemctl --user restart wireplumber" in tweak(home, "bluetooth-headset", "on").stdout
    assert "log out and in" in tweak(home, "software-cursor", "on").stdout
    tweak(home, "sound-idle", "on")
    assert "systemctl --user restart wireplumber" in tweak(home, "sound-idle", "off").stdout


def test_it_changes_files_only_and_starts_no_program(home, tmp_path):
    """No restart of WirePlumber, no administrator password, no log-out: a stand-in for each of them records a call, and none is called."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "called"
    for prog in ("systemctl", "pkexec", "sudo", "loginctl", "pactl", "wpctl", "kquitapp6", "qdbus", "busctl"):
        (bin_dir / prog).write_text(f'#!/bin/sh\necho "$0 $*" >> {log}\nexit 0\n')
        (bin_dir / prog).chmod(0o755)
    env = env_of(home, PATH=f"{bin_dir}:{os.environ['PATH']}")
    for name in FILE_OF:
        assert tweak(home, name, "on", env=env).returncode == 0
        assert tweak(home, name, "off", env=env).returncode == 0
    assert not log.exists(), log.read_text()


def test_the_settings_folder_follows_xdg_config_home_when_it_is_absolute(home, tmp_path):
    cfg = tmp_path / "cfg"
    tweak(home, "software-cursor", "on", env=env_of(home, XDG_CONFIG_HOME=str(cfg)))
    assert tree(cfg) == [CURSOR] and tree(home) == []


def test_a_relative_xdg_config_home_is_ignored_as_the_specification_says(home, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    done = subprocess.run([sys.executable, "-I", str(HELPER), "software-cursor", "on"], capture_output=True, text=True, cwd=work, timeout=30,
                          env=env_of(home, XDG_CONFIG_HOME="relative/dir"))
    assert done.returncode == 0, done.stderr
    assert tree(work) == [] and tree(home) == [".config/" + CURSOR]


def test_without_a_home_it_refuses_instead_of_writing_somewhere(tmp_path):
    done = subprocess.run([sys.executable, "-I", str(HELPER), "sound-idle", "on"], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "LC_ALL": "C"},
                          cwd=tmp_path, timeout=30)
    assert done.returncode != 0 and "no settings folder" in done.stderr and tree(tmp_path) == []


# --- files that are not ours ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("action", ["on", "off"])
def test_a_file_of_the_same_name_that_it_did_not_write_is_never_touched(home, action):
    p = home / ".config" / SOUND
    p.parent.mkdir(parents=True)
    p.write_text("# my own\nmonitor.alsa.rules = []\n")
    before = p.read_bytes()
    done = tweak(home, "sound-idle", action)
    assert done.returncode == 1 and "did not write" in done.stderr
    assert p.read_bytes() == before
    assert "not touched" in tweak(home, "sound-idle").stdout


@pytest.mark.parametrize("action", ["on", "off"])
@pytest.mark.parametrize("target_holds", ["somebody else's text", "our own text"])
def test_a_link_is_never_followed_or_replaced(home, tmp_path, action, target_holds):
    """Even a link to a file that holds exactly our text (a settings manager can make one): it is not ours to replace or remove."""
    if target_holds == "our own text":
        other = tmp_path / "other-home"
        other.mkdir()
        tweak(other, "software-cursor", "on")
        text = (other / ".config" / CURSOR).read_text()
    else:
        text = "keep me\n"
    target = tmp_path / "elsewhere"
    target.write_text(text)
    p = home / ".config" / CURSOR
    p.parent.mkdir(parents=True)
    p.symlink_to(target)
    done = tweak(home, "software-cursor", action)
    assert done.returncode == 1 and p.is_symlink() and target.read_text() == text


@pytest.mark.parametrize("action", ["on", "off"])
@pytest.mark.parametrize("how", ["a line added", "another text", "mark on a later line", "other line ends", "not text", "empty"])
def test_a_file_that_is_not_exactly_ours_is_left_alone_also_when_it_has_our_mark(home, action, how):
    """`off` once removed a file whose first line was our mark, with the lines that somebody had added to it."""
    p = home / ".config" / BT
    p.parent.mkdir(parents=True)
    scratch = home.parent / "scratch"
    scratch.mkdir()
    tweak(scratch, "bluetooth-headset", "on")
    ours = (scratch / ".config" / BT).read_bytes()
    data = {"a line added": ours + b"MY_SETTING = 1\n", "another text": ours.replace(b"false", b"true"), "mark on a later line": b"# mine\n" + ours,
            "other line ends": ours.replace(b"\n", b"\r\n"), "not text": b"\xff\xfe\x00" + ours, "empty": b""}[how]
    p.write_bytes(data)
    done = tweak(home, "bluetooth-headset", action)
    assert done.returncode == 1 and "Nothing changed" in done.stderr
    assert p.read_bytes() == data
    assert "not touched" in tweak(home, "bluetooth-headset").stdout


@pytest.mark.parametrize("action", ["on", "off"])
def test_a_folder_or_a_pipe_at_the_path_is_left_alone_and_does_not_hang_it(home, action):
    p = home / ".config" / CURSOR
    p.parent.mkdir(parents=True)
    os.mkfifo(p)
    done = tweak(home, "software-cursor", action)                    # the helper's timeout is 30 s: a read of the pipe would hang
    assert done.returncode == 1 and stat.S_ISFIFO(p.lstat().st_mode)
    p.unlink()
    p.mkdir()
    (p / "keep").write_text("x")
    done = tweak(home, "software-cursor", action)
    assert done.returncode == 1 and (p / "keep").read_text() == "x"


def test_a_link_in_the_path_below_the_settings_folder_is_not_written_through(home, tmp_path):
    """A settings manager makes `wireplumber.conf.d` a link into its own tree: the helper does not write there."""
    managed = tmp_path / "managed"
    managed.mkdir()
    (home / ".config" / "wireplumber").mkdir(parents=True)
    (home / ".config" / "wireplumber" / "wireplumber.conf.d").symlink_to(managed)
    for action in ("on", "off"):
        assert tweak(home, "sound-idle", action).returncode == 1
        assert tree(managed) == []


def test_the_settings_folder_itself_may_be_a_link(home, tmp_path):
    """A dotfiles setup makes `~/.config` a link; that is the person's own folder and is used as it is."""
    real = tmp_path / "dotfiles"
    real.mkdir()
    (home / ".config").symlink_to(real)
    assert tweak(home, "software-cursor", "on").returncode == 0 and tree(real) == [CURSOR]
    assert tweak(home, "software-cursor", "off").returncode == 0 and tree(real) == []


def test_off_removes_only_its_own_file_and_leaves_the_folder_and_the_files_beside_it(home):
    d = home / ".config" / "wireplumber" / "wireplumber.conf.d"
    d.mkdir(parents=True)
    (d / "50-mine.conf").write_text("wireplumber.settings = {}\n")
    tweak(home, "sound-idle", "on")
    tweak(home, "bluetooth-headset", "on")
    assert tweak(home, "sound-idle", "off").returncode == 0
    assert tweak(home, "bluetooth-headset", "off").returncode == 0
    assert tree(home) == [".config/wireplumber/wireplumber.conf.d/50-mine.conf"]
    assert (d / "50-mine.conf").read_text() == "wireplumber.settings = {}\n"


def test_list_does_not_call_a_foreign_file_off(home):
    p = home / ".config" / SOUND
    p.parent.mkdir(parents=True)
    p.write_text("mine\n")
    out = tweak(home).stdout
    assert re.search(r"^\s+sound-idle\s+\?\s", out, re.M), out


def test_a_relative_home_is_refused(tmp_path):
    work = tmp_path / "work"
    (work / "rel").mkdir(parents=True)
    done = subprocess.run([sys.executable, "-I", str(HELPER), "sound-idle", "on"], capture_output=True, text=True, cwd=work, timeout=30, env={"PATH": os.environ["PATH"], "HOME": "rel"})
    assert done.returncode == 1 and "no settings folder" in done.stderr and tree(work) == [], done


def load_helper():
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("tgos_tweak_under_test", str(HELPER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_a_file_of_an_earlier_version_is_known_by_its_whole_text(home, monkeypatch, capsys):
    mod = load_helper()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    p = home / ".config" / BT
    p.parent.mkdir(parents=True)
    old_text = "# Written by `ujust tgos-tweaks` (tweak bluetooth-headset). An older text.\nwireplumber.settings = {}\n"
    p.write_text(old_text)
    assert mod.main(["bluetooth-headset"]) == 0 and "not touched" in capsys.readouterr().out          # unknown text: not ours
    monkeypatch.setattr(mod, "EARLIER", {"bluetooth-headset": (old_text,)})
    assert mod.main(["bluetooth-headset"]) == 0 and "older version" in capsys.readouterr().out
    assert mod.main(["bluetooth-headset", "on"]) == 0 and code(p)[1] == "bluetooth.autoswitch-to-headset-profile = false"
    p.write_text(old_text)
    assert mod.main(["bluetooth-headset", "off"]) == 0 and not p.exists()


def test_a_write_that_fails_halfway_leaves_no_temporary_file(home, monkeypatch):
    mod = load_helper()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    def broken(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(mod.os, "replace", broken)
    assert mod.main(["software-cursor", "on"]) == 1
    assert tree(home) == []


def test_off_of_a_file_that_a_parallel_run_removed_is_not_an_error(home, monkeypatch, capsys):
    mod = load_helper()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert mod.main(["software-cursor", "on"]) == 0
    real = Path.unlink

    def gone(self, *a, **k):
        real(self, *a, **k)
        raise FileNotFoundError(str(self))
    monkeypatch.setattr(Path, "unlink", gone)
    assert mod.main(["software-cursor", "off"]) == 0 and "already" in capsys.readouterr().out


def test_the_temporary_file_is_made_beside_the_target_so_that_another_temp_folder_does_not_matter(home, tmp_path):
    """A temporary file in /tmp (a memory file system on many PCs) cannot be moved over a file in the home folder."""
    other = Path("/dev/shm")
    if not other.is_dir() or other.stat().st_dev == home.stat().st_dev:
        pytest.skip("no second file system to put the temporary folder on")
    done = tweak(home, "software-cursor", "on", env=env_of(home, TMPDIR=str(other)))
    assert done.returncode == 0, done.stderr
    assert tree(home) == [".config/" + CURSOR]


# --- as another user: the cases that root cannot show ---------------------------------------------------------------------

def readable_dir() -> Path:
    d = Path(tempfile.mkdtemp(prefix="tweaks-user-"))
    d.chmod(0o755)
    shutil.copy(HELPER, d / "tgos-tweak")
    (d / "tgos-tweak").chmod(0o755)
    return d


NOBODY = ["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups"]


def why_not_as_nobody(*cmd: str) -> str | None:
    """None when this process can run CMD as another user (65534); otherwise the reason. It needs root and setpriv, and the program, its interpreter and the files it reads must
    be readable by that user: a Python in a root-only folder, a root-only temporary folder or a container without the right to change user all end here, and the test is skipped
    with the reason instead of failing for a cause that is not the code's."""
    if os.geteuid() != 0:
        return "needs root, to act as another user"
    if shutil.which("setpriv") is None:
        return "setpriv is missing, to act as another user"
    try:
        done = subprocess.run([*NOBODY, *cmd], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"cannot act as another user here: {e}"
    return None if done.returncode == 0 else f"cannot act as another user here: {(done.stderr or done.stdout).strip()[:200]}"


def as_nobody(d: Path, home: Path, *args: str) -> subprocess.CompletedProcess:
    why = why_not_as_nobody(sys.executable, "-I", "-c", "import sys; open(sys.argv[1]).read()", str(d / "tgos-tweak"))
    if why:
        pytest.skip(why)                                           # the caller's `finally` removes the folder
    return subprocess.run([*NOBODY, sys.executable, "-I", str(d / "tgos-tweak"), *args], capture_output=True, text=True,
                          env=env_of(home), timeout=30)


def test_a_file_that_cannot_be_removed_is_an_error_not_a_success():
    d = readable_dir()
    try:
        home = d / "home"
        (home / ".config" / "environment.d").mkdir(parents=True)
        home.chmod(0o777)
        for sub in ((home / ".config"), home / ".config" / "environment.d"):
            sub.chmod(0o777)
        assert as_nobody(d, home, "software-cursor", "on").returncode == 0
        for sub in (home / ".config" / "environment.d", home / ".config"):
            os.chown(sub, 0, 0)                                    # the folder belongs to root now: nobody cannot remove a file in it
            sub.chmod(0o755)
        why = why_not_as_nobody(sys.executable, "-I", "-c", "import os, sys; sys.exit(1 if os.access(sys.argv[1], os.W_OK) else 0)", str(home / ".config" / "environment.d"))
        if why:                                                    # on some file systems another user may change a folder of root anyway
            pytest.skip(f"the folder of root can be written by another user here: {why}")
        done = as_nobody(d, home, "software-cursor", "off")
        assert done.returncode == 1 and "Nothing changed" in done.stderr
        assert (home / ".config" / CURSOR).exists()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_file_that_cannot_be_removed_is_an_error_not_a_success_for_any_user(home, monkeypatch, capsys):
    """The same fault without a second user, so that it is tried as root too (in the cloud container and in the lab, where the tests run as root): the removal itself is refused."""
    mod = load_helper()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert mod.main(["software-cursor", "on"]) == 0
    target = home / ".config" / CURSOR
    capsys.readouterr()

    def refused(self, *a, **k):
        raise PermissionError(13, "Permission denied", str(self))
    monkeypatch.setattr(Path, "unlink", refused)
    assert mod.main(["software-cursor", "off"]) == 1
    err = capsys.readouterr()
    assert "Nothing changed" in err.err and "Turned off" not in err.out
    assert target.exists()


@pytest.mark.parametrize("args", [[], ["sound-idle"], ["sound-idle", "on"], ["sound-idle", "off"]])
def test_a_folder_that_cannot_be_searched_is_reported_not_a_traceback(args):
    if os.geteuid() != 0 or shutil.which("setpriv") is None:     # before the chown below, which only root may do
        pytest.skip("needs root and setpriv, to act as another user")
    d = readable_dir()
    try:
        home = d / "home"
        (home / ".config" / "wireplumber").mkdir(parents=True)
        home.chmod(0o777)
        (home / ".config").chmod(0o777)
        (home / ".config" / "wireplumber").chmod(0)
        os.chown(home / ".config" / "wireplumber", 65534, 65534)
        done = as_nobody(d, home, *args)
        assert "Traceback" not in done.stderr, done.stderr
        if args[1:] in (["on"], ["off"]):
            assert done.returncode == 1
    finally:
        (d / "home" / ".config" / "wireplumber").chmod(0o755)
        shutil.rmtree(d, ignore_errors=True)


def test_an_own_folder_that_cannot_be_searched_is_not_off(home):
    """The same as the user, without root: in Python 3.15 (the image's) Path.exists() answers False for a path in a folder that cannot be
    searched, and the old helper took the file for absent: `off` said "off already" and exited 0 (the release run of candidate 3, 2026-12-15)."""
    if os.geteuid() == 0:
        pytest.skip("root can search any folder")
    wp = home / ".config" / "wireplumber"
    wp.mkdir(parents=True)
    try:
        wp.chmod(0)
        for action in ("on", "off"):
            done = tweak(home, "sound-idle", action)
            assert "Traceback" not in done.stderr, done.stderr
            assert done.returncode == 1 and "Nothing changed" in done.stderr, (action, done.returncode, done.stdout, done.stderr)
        status = tweak(home, "sound-idle")
        assert status.returncode == 0 and "sound-idle: off" not in status.stdout, status.stdout
        listing = tweak(home)
        assert re.search(r"^\s+sound-idle\s+\?\s", listing.stdout, re.M), listing.stdout
    finally:
        wp.chmod(0o755)


def test_a_failed_write_leaves_no_half_file_and_says_so(home):
    (home / ".config").mkdir()
    (home / ".config" / "wireplumber").write_text("a file where the folder should be\n")
    done = tweak(home, "sound-idle", "on")
    assert done.returncode == 1 and "Nothing changed" in done.stderr
    assert tree(home) == [".config/wireplumber"]


# --- wrong use -----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("args", [["nope"], ["sound-idle", "maybe"], ["sound-idle", "on", "extra"], ["on"]])
def test_wrong_use_is_status_2_and_writes_nothing(home, args):
    done = tweak(home, *args)
    assert done.returncode == 2 and "usage" in done.stderr and tree(home) == []


# --- the recipe -------------------------------------------------------------------------------------------------------------------------

def recipe_dir() -> Path:
    """The recipe file and the helper in a folder that every user can read, with the helper's path made absolute (the image's path does not exist here)."""
    d = Path(tempfile.mkdtemp(prefix="tweaks-just-"))
    d.chmod(0o755)
    helper = d / "tgos-tweak"
    shutil.copy(HELPER, helper)
    helper.chmod(0o755)
    text = JUST.read_text()
    assert "/usr/libexec/tgos/tgos-tweak" in text
    (d / "t.just").write_text(text.replace("/usr/libexec/tgos/tgos-tweak", str(helper)))
    (d / "t.just").chmod(0o644)
    (d / "sound-idle").write_text("")                              # just starts recipes in the folder of its file: a glob in a typed word would find this name
    return d


def run_recipe(d: Path, home: Path, *args: str, as_nobody: bool) -> subprocess.CompletedProcess:
    cmd = ["just", "--justfile", str(d / "t.just"), "tgos-tweaks", *args]
    if as_nobody:
        cmd = ["setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", *cmd]
    return subprocess.run(cmd, capture_output=True, text=True, env=env_of(home), timeout=60)


needs_just = pytest.mark.skipif(shutil.which("just") is None, reason="just is not installed (pip install rust-just)")


@needs_just
@pytest.mark.skipif(os.geteuid() != 0, reason="only root is refused")
def test_the_recipe_refuses_root(home):
    d = recipe_dir()
    try:
        done = run_recipe(d, home, "sound-idle", "on", as_nobody=False)
        assert done.returncode == 1 and "not as root" in done.stdout + done.stderr and tree(home) == []
    finally:
        shutil.rmtree(d, ignore_errors=True)


@needs_just
def test_the_recipe_passes_what_is_typed_as_data_not_as_shell():
    d = recipe_dir()
    nobody = os.geteuid() == 0
    why = why_not_as_nobody(shutil.which("just"), "--justfile", str(d / "t.just"), "--summary") if nobody else None
    if why:
        shutil.rmtree(d, ignore_errors=True)
        pytest.skip(f"the recipe cannot be run as a user from root: {why}")
    try:
        home = d / "home"                                          # inside the readable folder: pytest's own temporary folders are closed to other users
        home.mkdir()
        home.chmod(0o777)
        marker = d / "pwned"
        for hostile in (f"x; touch {marker}", f"$(touch {marker})", f"`touch {marker}`", f'x" ; touch {marker} ; "'):
            done = run_recipe(d, home, hostile, as_nobody=nobody)
            assert done.returncode == 2 and "usage" in done.stderr, hostile
            assert not marker.exists(), hostile
        for typed in (("sound-*",), ("sound idle",), ("sound-idle", "on off"), ("sound-idle", "o*")):
            done = run_recipe(d, home, *typed, as_nobody=nobody)       # one word each, never split and never expanded
            assert done.returncode == 2 and "usage" in done.stderr, typed
        assert not (home / ".config").exists()
        done = run_recipe(d, home, "sound-idle", "on", as_nobody=nobody)
        assert done.returncode == 0 and "Turned on" in done.stdout, done.stderr
        assert (home / ".config" / SOUND).exists()
        listing = run_recipe(d, home, as_nobody=nobody)
        assert listing.returncode == 0 and re.search(r"sound-idle\s+on\s", listing.stdout)
        assert run_recipe(d, home, "sound-idle", "off", as_nobody=nobody).returncode == 0
        assert not (home / ".config" / SOUND).exists()
    finally:
        shutil.rmtree(d, ignore_errors=True)


# --- the image --------------------------------------------------------------------------------------------------------------------------

def test_the_helper_is_a_python_program_that_the_build_checks_and_installs_as_executable():
    text = HELPER.read_text()
    assert text.startswith("#!/usr/bin/python3 -I\n")
    compile(text, str(HELPER), "exec")
    build = (REPO / "image" / "build" / "build.sh").read_text()
    assert "/usr/libexec/tgos/tgos-tweak" in build                  # in the loop of step 8 that parses every helper
    assert "./usr/bin/*|./usr/libexec/*) mode=0755" in build


def test_the_recipe_is_in_the_gaming_group_and_does_not_use_privilege():
    text = JUST.read_text()
    m = re.search(r'\[group\("gaming"\)\]\n\[no-exit-message\]\ntgos-tweaks \$NAME="" \$ACTION="":\n((?:    .*\n|\n)+)', text)
    assert m, "the recipe tgos-tweaks is missing or changed its form"
    body = m.group(1).split("\n# ", 1)[0]
    assert "pkexec" not in body and "sudo" not in body and "{{" not in body
