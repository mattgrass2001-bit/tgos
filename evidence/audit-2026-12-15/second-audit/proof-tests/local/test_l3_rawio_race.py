"""L-3: a task that exits during PM-2's scan is counted as a live CAP_SYS_RAWIO holder.

`collectors.rawio_holders` reads a task's status first, and only then its user namespace. A process of an ordinary user in
its own user namespace (`unshare -U`, bwrap, browser and Steam sandboxes) has every capability, bit 17 included, in that
namespace; the scan leaves it out once it has read the namespace. If the task exits in between, readlink() fails with ENOENT,
the namespace becomes "unreadable" and the task is counted as a holder in the INITIAL namespace: PM-2 FAILs, the local
verdict is not_met, and the agent reports the same fact, so remote PM-2 fails too. An unprivileged program that keeps
starting and ending such tasks makes this likely on every run. The fake /proc below reproduces the kernel's view: the task's
directory is gone when readlink runs.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

import tgos
from tgos.status import collectors

REPO = Path(tgos.__file__).resolve().parents[2]
INIT_NS = "user:[4026531837]"
CHILD_NS = "user:[4026532999]"


def _stat(pid: int, comm: str, flags: int = 0x400100, start: int = 5000) -> str:
    rest = ["S", "1", str(pid), str(pid), "0", "-1", str(flags)] + ["0"] * 12 + [str(start)] + ["0"] * 30
    return f"{pid} ({comm}) " + " ".join(rest) + "\n"


def _status(comm: str, cap: str) -> str:
    return (f"Name:\t{comm}\nState:\tS (sleeping)\nCapInh:\t0000000000000000\nCapPrm:\t{cap}\nCapEff:\t{cap}\n"
            f"CapBnd:\t{cap}\nCapAmb:\t0000000000000000\n")


def _proc(root: Path, pid: int, comm: str, cap: str, ns: str | None) -> Path:
    d = root / "proc" / str(pid)
    (d / "task" / str(pid) / "ns").mkdir(parents=True)
    (d / "ns").mkdir()
    (d / "stat").write_text(_stat(pid, comm))
    (d / "task" / str(pid) / "status").write_text(_status(comm, cap))
    if ns:
        os.symlink(ns, d / "ns" / "user")
        os.symlink(ns, d / "task" / str(pid) / "ns" / "user")
    return d


@pytest.fixture
def fake_root(tmp_path):
    _proc(tmp_path, 1, "systemd", "000001fffffdffff", INIT_NS)           # after the drop: no bit 17 in PID 1
    return tmp_path


def test_l3_a_user_namespace_task_that_exits_during_the_scan_is_counted_as_a_holder(fake_root, monkeypatch):
    victim = _proc(fake_root, 4242, "sandbox-helper", "000001ffffffffff", None)   # full caps, in ITS OWN namespace
    real_readlink = os.readlink

    def racing_readlink(path, *a, **kw):
        if str(path).endswith("4242/task/4242/ns/user"):
            shutil.rmtree(victim)                       # the task ended after its status was read: /proc no longer has it
            raise FileNotFoundError(2, "No such file or directory", str(path))
        return real_readlink(path, *a, **kw)

    monkeypatch.setattr(collectors.os, "readlink", racing_readlink)
    holders, total, error = collectors.rawio_holders(str(fake_root))
    assert error is None
    assert total == 0 and holders == [], (
        f"a task that no longer exists was counted as a live CAP_SYS_RAWIO holder in the initial user namespace: {holders}")


def test_l3_control_a_live_task_whose_namespace_cannot_be_read_still_counts(fake_root, monkeypatch):
    """Control (passes, and must keep passing after a fix): EACCES on a task that is still there fails closed."""
    _proc(fake_root, 4243, "mystery", "000001ffffffffff", None)
    real_readlink = os.readlink

    def denied(path, *a, **kw):
        if str(path).endswith("4243/task/4243/ns/user"):
            raise PermissionError(13, "Permission denied", str(path))
        return real_readlink(path, *a, **kw)

    monkeypatch.setattr(collectors.os, "readlink", denied)
    holders, total, error = collectors.rawio_holders(str(fake_root))
    assert total == 1 and holders[0]["pid"] == 4243 and holders[0]["user_ns"] == "unreadable"


def test_l3_control_a_live_task_in_its_own_namespace_is_left_out(fake_root):
    """Control (passes): with its namespace readable, the same task is not a holder."""
    _proc(fake_root, 4244, "sandbox-helper", "000001ffffffffff", CHILD_NS)
    holders, total, error = collectors.rawio_holders(str(fake_root))
    assert (holders, total, error) == ([], 0, None)
