"""Review of E-263 (commit ea8e36f). Run from the repository root: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/fixes/verity-unlocked/review/test_review.py
RE263-3, -4, -5 fail on the current code; RE263-6 passes on it and exists to catch a mutant the repo's tests let through."""
import errno
import importlib.machinery
import importlib.util
import os
import subprocess
from pathlib import Path

FILES = Path(__file__).resolve().parents[4] / "image" / "files"
HELPER = FILES / "usr/libexec/tgos/tgos-verity-migrate"
TARGET = "/ostree/boot.1/default/0123abcd/0"


def _module():
    loader = importlib.machinery.SourceFileLoader("tgos_verity_migrate_review", str(HELPER))
    spec = importlib.util.spec_from_loader("tgos_verity_migrate_review", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


m = _module()


def _unit(name):
    text = (FILES / "usr/lib/systemd/system" / name).read_text()
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def test_RE263_3_the_service_is_skipped_when_boot_complete_failed():
    """After= alone orders; it does not stop the migration at a start whose greenboot check failed, when greenboot's way back
    (rollback, reboot) needs the sysroot lock that post-copy then holds. Requires= (with After=) fails the job instead."""
    unit = _unit("tgos-verity-migrate.service")
    gate = [x for x in unit if x.startswith(("Requires=", "Requisite=", "BindsTo="))]
    assert any("boot-complete.target" in g for g in gate), unit


def test_RE263_4_a_walk_that_raises_still_leaves_post_copy_to_run(tmp_path):
    """A directory read error (EIO) in the walk escapes main(): no post-copy, a traceback, exit 1."""
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/cmdline").write_text(f"root=x ostree={TARGET}\n")
    (tmp_path / "run").mkdir()
    (tmp_path / "run/ostree-booted").write_text("")
    objs = tmp_path / "sysroot/ostree/repo/objects/ab"
    objs.mkdir(parents=True)
    (objs / ("c" * 62 + ".file")).write_bytes(b"x")
    calls = []

    def runner(argv):
        calls.append(argv[1:])
        if argv[1:3] == ["config", f"--repo={m.REPO}"] and argv[3] == "get":
            return subprocess.CompletedProcess(argv, 0, "maybe\n", "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    states = iter(["missing", "enabled"])

    def boom(*a, **k):
        raise OSError(errno.EIO, "Input/output error")
    real_listdir = os.listdir
    def listdir(p):
        if isinstance(p, int):
            raise OSError(errno.EIO, "Input/output error")
        return real_listdir(p)
    old = os.listdir
    os.listdir = listdir
    try:
        rc = m.main(tmp_path, runner, lambda p: next(states), sysroot=lambda r: None)
    finally:
        os.listdir = old
    assert ["admin", "post-copy"] in calls and rc == 0


def test_RE263_5_the_object_is_opened_without_becoming_a_controlling_terminal(tmp_path, monkeypatch):
    """A bare repository stores device nodes as `.file` objects. ostree's post-copy does fstatat(AT_SYMLINK_NOFOLLOW) first and
    never opens a non-regular file; the walk opens first. O_NOCTTY (or an fstatat before open) keeps a tty node harmless."""
    d = tmp_path / "d"
    d.mkdir()
    (d / "o.file").write_bytes(b"x")
    dfd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
    seen = []
    real_open = os.open

    def spy(path, flags, *a, **k):
        seen.append(flags)
        return real_open(path, flags, *a, **k)
    monkeypatch.setattr(m.os, "open", spy)
    monkeypatch.setattr(m.fcntl, "ioctl", lambda *a, **k: 0)
    try:
        m.enable_verity(dfd, "o.file")
    finally:
        os.close(dfd)
    assert seen and all(f & os.O_NOCTTY for f in seen), seen


def test_RE263_6_the_object_is_opened_read_only(tmp_path, monkeypatch):
    """Passes on the current code. The repo's tests do not look at the open mode: with O_RDWR in enable_verity all 38 of
    tests/test_verity_migrate.py still pass, although the kernel then answers ETXTBSY (the caller's own writable descriptor)
    for every object, which the walk reads as 'skipped' and hands the whole job back to post-copy under the lock."""
    d = tmp_path / "d"
    d.mkdir()
    (d / "o.file").write_bytes(b"x")
    dfd = os.open(d, os.O_RDONLY | os.O_DIRECTORY)
    import fcntl as _fcntl
    modes = []

    def fake(fd, req, arg, *a):
        modes.append(_fcntl.fcntl(fd, _fcntl.F_GETFL) & os.O_ACCMODE)
        return 0
    monkeypatch.setattr(m.fcntl, "ioctl", fake)
    try:
        assert m.enable_verity(dfd, "o.file") == "enabled"
    finally:
        os.close(dfd)
    assert modes == [os.O_RDONLY]
