"""input-remapper's helper of root opens only pipes that belong to the person, and writes no file (KI-110, D-277): the build's step, and what its change does to modules with the same lines as the base's."""
import hashlib
import importlib.util
import os
import pwd
import re
import socket
import stat
import subprocess
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("remapper_pipes", REPO / "image/build/remapper-pipes.py")
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)
ME = pwd.getpwuid(os.getuid()).pw_name

# The lines that the step changes, as in input-remapper 2.2.1, around a small class of our own
PIPE = '''import json
import os
import time

from inputremapper.configs.paths import PathUtils
from inputremapper.logging.logger import logger


class Pipe:
    def __init__(self, path):
        """Create a pipe, or open it if it already exists."""
        self._transport = None
        paths = (f"{path}r", f"{path}w")

        PathUtils.mkdir(os.path.dirname(path))

        if not os.path.exists(paths[0]):
            self._fds = os.pipe()
            for fd, name in zip(self._fds, paths):
                os.symlink(f"/proc/{os.getpid()}/fd/{fd}", name)
            self.made = self._fds

        # thanks to os.O_NONBLOCK, readline will return b'' when there
        # is nothing to read
        self._fds = (
            os.open(paths[0], os.O_RDONLY | os.O_NONBLOCK),
            os.open(paths[1], os.O_WRONLY | os.O_NONBLOCK),
        )

        self._handles = (open(self._fds[0], "r"), open(self._fds[1], "w"))

    def __del__(self):
        if self._transport:
            self._transport.close()
        for file in self._handles:
            file.close()

    def send(self, text):
        self._handles[1].write(text + "\\n")
        self._handles[1].flush()

    def recv(self):
        return self._handles[0].readline().strip()
'''
READER = '''import os
import subprocess

from inputremapper.ipc.pipe import Pipe
from inputremapper.user import UserUtils


class ReaderService:
    def __init__(self):
        self._results_pipe = Pipe(self.get_pipe_paths()[0])
        self._commands_pipe = Pipe(self.get_pipe_paths()[1])

    @staticmethod
    def get_pipe_paths():
        """Get the path where the pipe can be found."""
        return (
            f"/tmp/input-remapper-{UserUtils.home}/reader-results",
            f"/tmp/input-remapper-{UserUtils.home}/reader-commands",
        )
'''
UTILS = '''import sys
from hashlib import md5


def is_service() -> bool:
    return sys.argv[0].endswith("input-remapper-service")
'''
CONFIG = '''from inputremapper.configs.paths import PathUtils
from inputremapper.user import UserUtils


class GlobalConfig:
    def _save_config(self):
        """Save the config to the file system."""
        if UserUtils.user == "root":
            return

        PathUtils.touch(self.path)
'''
FILES = {rp.PIPE: PIPE, rp.READER: READER, rp.UTILS: UTILS, rp.CONFIG: CONFIG}
AS_READ = {name: hashlib.sha256(text.encode()).hexdigest() for name, text in FILES.items()}


@pytest.fixture
def base(tmp_path):
    """A root folder with the four files, and what Python made of the old ones."""
    here = tmp_path / "root/usr/lib/python3.15/site-packages/inputremapper"
    for name, text in FILES.items():
        (here / name).parent.mkdir(parents=True, exist_ok=True)
        (here / name).write_text(text)
        (here / name).parent.joinpath("__pycache__").mkdir()
        for kind in ("", ".opt-1"):
            (here / name).parent.joinpath("__pycache__", f"{Path(name).stem}.cpython-315{kind}.pyc").write_bytes(b"old")
    (here / "ipc/__pycache__/socket.cpython-315.pyc").write_bytes(b"another file's")
    return tmp_path / "root"


@pytest.fixture
def remapper(base, tmp_path, monkeypatch):
    """The changed files as modules, and the folder of the pipes."""
    assert rp.main(base, AS_READ) is None
    here = base / "usr/lib/python3.15/site-packages/inputremapper"

    class PathUtils:
        @staticmethod
        def mkdir(path):
            os.makedirs(path, exist_ok=True)

        @staticmethod
        def touch(path):
            Path(path).touch()
    logger, user = types.SimpleNamespace(debug=lambda *a: None), types.SimpleNamespace(user=ME, home=str(tmp_path))
    for name, inside in (("inputremapper", {}), ("inputremapper.configs", {}), ("inputremapper.configs.paths", {"PathUtils": PathUtils}), ("inputremapper.logging", {}), ("inputremapper.logging.logger", {"logger": logger}),
                         ("inputremapper.user", {"UserUtils": user}), ("inputremapper.ipc", {}), ("inputremapper.gui", {})):
        module = types.ModuleType(name)
        module.__dict__.update(inside)
        monkeypatch.setitem(sys.modules, name, module)
    for name in FILES:
        full = "inputremapper." + name.removesuffix(".py").replace("/", ".")
        module = types.ModuleType(full)
        monkeypatch.setitem(sys.modules, full, module)
        exec(compile((here / name).read_text(), name, "exec"), module.__dict__)
    folder = tmp_path / "pipes"
    reader = sys.modules["inputremapper.gui.reader_service"].ReaderService
    paths = reader.get_pipe_paths()
    monkeypatch.setattr(reader, "get_pipe_paths", staticmethod(lambda: tuple(str(folder / Path(p).name) for p in paths)))
    return types.SimpleNamespace(Pipe=sys.modules["inputremapper.ipc.pipe"].Pipe, Reader=reader, paths=paths, folder=folder, user=user)


def window(r):
    return tuple(r.Pipe(p) for p in r.Reader.get_pipe_paths())


def watched(monkeypatch) -> list:
    """A list that gets, for each file that is really opened (O_PATH only finds one), whether it is a pipe."""
    opened, really, look = [], os.open, os.fstat

    def opens(path, flags, *more, **others):
        fd = really(path, flags, *more, **others)
        if not flags & os.O_PATH:
            opened.append(stat.S_ISFIFO(look(fd).st_mode))
        return fd
    monkeypatch.setattr(os, "open", opens)
    return opened


def test_the_window_and_the_helper_hear_each_other(remapper):
    results, commands = window(remapper)
    helper = remapper.Reader()
    helper._results_pipe.send("ready")
    assert results.recv() == "ready"
    commands.send("read this keyboard")
    assert helper._commands_pipe.recv() == "read this keyboard"


def test_the_folder_is_in_the_persons_own_part_of_run(remapper):
    assert remapper.paths == tuple(f"/run/user/{os.getuid()}/input-remapper/reader-{kind}" for kind in ("results", "commands"))


def test_root_looks_in_the_folder_of_the_person_and_not_in_its_own(base, remapper, monkeypatch):
    """The helper runs as root: its own number says nothing about the person."""
    monkeypatch.setattr(pwd, "getpwnam", lambda name: types.SimpleNamespace(pw_uid=4242 if name == ME else 0))
    module = types.ModuleType("again")
    exec((base / "usr/lib/python3.15/site-packages/inputremapper" / rp.READER).read_text(), module.__dict__)
    assert {os.path.dirname(p) for p in module.ReaderService.get_pipe_paths()} == {"/run/user/4242/input-remapper"}


@pytest.mark.parametrize("name, by_pkexec, root", [("input-remapper-service", False, True), ("input-remapper-reader-service", False, True), ("input-remapper-reader-service", True, True), ("input-remapper-control", True, True),
                                                   ("input-remapper-gtk", False, False), ("input-remapper-control", False, False)])
def test_what_runs_as_root_for_a_person_saves_nothing(remapper, name, by_pkexec, root, tmp_path, monkeypatch):
    """input-remapper saves the names of the keys and its settings in the person's settings folder, unless `is_service` says yes."""
    monkeypatch.setattr(sys, "argv", [f"/usr/bin/{name}"])
    monkeypatch.setenv("PKEXEC_UID", "1000") if by_pkexec else monkeypatch.delenv("PKEXEC_UID", raising=False)
    assert sys.modules["inputremapper.utils"].is_service() is root
    remapper.user.user = "somebody"                                                                         # the tests run as root on some machines
    config = sys.modules["inputremapper.configs.global_config"].GlobalConfig()
    config.path = str(tmp_path / "config.json")
    config._save_config()
    assert os.path.exists(config.path) is not root


def test_root_itself_saves_no_settings_as_before(remapper, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["/usr/bin/input-remapper-gtk"])
    monkeypatch.delenv("PKEXEC_UID", raising=False)
    remapper.user.user = "root"
    config = sys.modules["inputremapper.configs.global_config"].GlobalConfig()
    config.path = str(tmp_path / "config.json")
    config._save_config()
    assert not os.path.exists(config.path)


def test_the_helper_makes_nothing_itself(remapper):
    with pytest.raises(FileNotFoundError):
        remapper.Reader()
    assert not remapper.folder.exists()
    remapper.folder.mkdir()
    with pytest.raises(FileNotFoundError):
        remapper.Reader()
    assert list(remapper.folder.iterdir()) == []


@pytest.mark.parametrize("kind", ["results", "commands"])
@pytest.mark.parametrize("end", ["r", "w"])
@pytest.mark.parametrize("what", ["a file", "a link to a file", "a link to a device", "a folder", "a socket", "a link to nothing"])
def test_the_helper_opens_nothing_but_a_pipe(remapper, kind, end, what, tmp_path, monkeypatch):
    kept = window(remapper)
    place, file = remapper.folder / f"reader-{kind}{end}", tmp_path / "a-file-of-root"
    file.write_text("only root may change this")
    a_socket = tmp_path / "socket"
    listening = socket.socket(socket.AF_UNIX)
    monkeypatch.chdir(tmp_path)                                                           # a socket's path has to be short
    listening.bind("socket")
    place.unlink()
    {"a file": lambda: place.write_text("only root may change this"), "a link to a file": lambda: place.symlink_to(file), "a link to a device": lambda: place.symlink_to("/dev/zero"), "a folder": place.mkdir,
     "a socket": lambda: place.symlink_to(a_socket),
     "a link to nothing": lambda: place.symlink_to(tmp_path / "nothing")}[what]()
    opened = watched(monkeypatch)
    with pytest.raises(FileNotFoundError if what == "a link to nothing" else PermissionError):
        remapper.Reader()
    assert all(opened)                                                             # not opened and closed again, either: a device can do something when it is opened
    listening.close()
    assert file.read_text() == "only root may change this" and not (tmp_path / "nothing").exists()
    assert kept


def test_the_helper_opens_no_pipe_of_another_account(remapper, monkeypatch):
    kept = window(remapper)
    really = pwd.getpwnam
    monkeypatch.setattr(pwd, "getpwnam", lambda name: types.SimpleNamespace(pw_uid=really(name).pw_uid + 1))
    with pytest.raises(PermissionError, match=f"is not a pipe of {re.escape(ME)}"):
        remapper.Reader()
    assert kept


def test_what_is_swapped_after_the_look_is_not_opened(remapper, tmp_path, monkeypatch):
    """The folder is the person's, so the link can change at any time: what is opened is what was looked at."""
    kept = window(remapper)
    file, really = tmp_path / "a-file-of-root", os.fstat
    file.write_text("only root may change this")

    def swaps(fd):
        said = really(fd)
        for place in remapper.folder.iterdir():
            place.unlink()
            place.symlink_to(file)
        return said
    opened = watched(monkeypatch)
    monkeypatch.setattr(os, "fstat", swaps)
    with pytest.raises(PermissionError):                                           # the first end is still the window's pipe, the second one is seen
        remapper.Reader()
    assert opened == [True] and kept


def test_no_file_stays_open_when_the_helper_refuses(remapper, tmp_path):
    kept = window(remapper)
    (remapper.folder / "reader-resultsr").unlink()
    (remapper.folder / "reader-resultsr").symlink_to(tmp_path)
    before = len(os.listdir("/proc/self/fd"))
    for _ in range(3):
        with pytest.raises(PermissionError):
            remapper.Reader()
    assert len(os.listdir("/proc/self/fd")) == before and kept


def test_what_python_made_of_the_old_files_goes(base):
    assert rp.main(base, AS_READ) is None
    assert [f.name for f in sorted(base.rglob("*.pyc"))] == ["socket.cpython-315.pyc"]


@pytest.mark.parametrize("change, says", [
    (lambda here: (here / rp.PIPE).write_text(PIPE + "# new\n"), "ipc/pipe.py has changed: read it again"),
    (lambda here: (here / rp.READER).write_text(READER + "# new\n"), "gui/reader_service.py has changed: read it again"),
    (lambda here: (here / rp.UTILS).write_text(UTILS + "# new\n"), "utils.py has changed: read it again"),
    (lambda here: (here / rp.CONFIG).write_text(CONFIG + "# new\n"), "configs/global_config.py has changed: read it again"),
    (lambda here: (here / rp.READER).unlink(), "gui/reader_service.py is not there"),
    (lambda here: here.rename(here.parent / "another"), "input-remapper is there 0 times"),
    (lambda here: (here.parents[2] / "python3.16/site-packages/inputremapper").mkdir(parents=True), "input-remapper is there 2 times"),
], ids=["new pipes", "a new reader", "another file", "new settings", "no reader", "no input-remapper", "two of them"])
def test_the_build_stops_at_files_that_nobody_has_read(base, change, says):
    here = base / "usr/lib/python3.15/site-packages/inputremapper"
    change(here)
    before = {f: f.read_bytes() for f in base.rglob("*") if f.is_file()}
    assert says in rp.main(base, AS_READ)
    assert before == {f: f.read_bytes() for f in base.rglob("*") if f.is_file()}


@pytest.mark.parametrize("name, n", [(name, n) for name, changes in rp.CHANGES.items() for n in range(len(changes))])
def test_the_build_stops_when_a_place_is_gone(base, name, n):
    old = rp.CHANGES[name][n][0]
    file = base / "usr/lib/python3.15/site-packages/inputremapper" / name
    file.write_text(file.read_text().replace(old, ""))
    now = {**AS_READ, name: hashlib.sha256(file.read_bytes()).hexdigest()}
    assert "has no single place for a change" in rp.main(base, now)


def test_the_build_ends_when_the_step_does():
    """The base's files are not here, so the step stops, with an exit code that build.sh does not pass over."""
    lines = (REPO / "image/build/build.sh").read_text().splitlines()
    assert lines.count('python3 "$CTX/image/build/remapper-pipes.py"') == 1 and any(re.match(r"set -\w*e", line) for line in lines)
    done = subprocess.run([sys.executable, REPO / "image/build/remapper-pipes.py", REPO / "tests/vectors"], capture_output=True, text=True)
    assert done.returncode == 1 and "input-remapper is there 0 times" in done.stderr
