"""Android's driver binder is for root only (KI-268, D-241): tgos-android-driver, its guard in the kernel, its unit and the build. The guard's instructions run here in a small model of the
kernel's machine; the kernel's own check of them, and a real mount, need a PC (the VM case androids-driver-and-programs)."""
import errno
import importlib.machinery
import importlib.util
import re
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FILES = REPO / "image/files"
PROGRAM, UNIT = FILES / "usr/libexec/tgos/tgos-android-driver", FILES / "usr/lib/systemd/system/tgos-android-driver.service"
TMPFS = 0x01021994


@pytest.fixture
def g(monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = importlib.machinery.SourceFileLoader("tgos_android_driver", str(PROGRAM))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_android_driver", loader))
    loader.exec_module(m)
    return m


def btf(magic=0xEB9F, hook="bpf_lsm_sb_set_mnt_opts", bits=False, member="s_magic"):
    """A kernel's description of its types with one of each kind, and the two structures at other places than any real kernel has them."""
    names, types = b"\0", []

    def name(text):
        nonlocal names
        names += text.encode() + b"\0"
        return len(names) - len(text) - 1

    def kind(number, text="", size=0, count=0, rest=b"", flag=0):
        types.append(struct.pack("<III", name(text) if text else 0, flag << 31 | number << 24 | count, size) + rest)

    def struct_of(text, members, number=4):
        flag = int(bits)
        kind(number, text, 4096, len(members), b"".join(struct.pack("<III", name(m), 1, (32 << 24 if bits else 0) | at * 8) for m, at in members), flag)
    kind(1, "int", 4, rest=bytes(4))
    kind(2)                                                                     # a pointer
    kind(3, rest=bytes(12))
    struct_of("super_block", [("s_magic", 1)], number=5)                        # a union of the same name is not it
    struct_of("super_block", [("s_list", 0), (member, 104), ("s_user_ns", 1128)])
    kind(6, "an_enum", 4, 2, bytes(16))
    kind(13, count=3, rest=bytes(24))
    kind(14, "a_variable", rest=bytes(4))
    kind(15, ".data", count=2, rest=bytes(24))
    kind(17, "a_tag", rest=bytes(4))
    kind(19, "an_enum64", 8, 2, bytes(24))
    struct_of("user_namespace", [("uid_map", 0), ("level", 216)])
    kind(12, "another_function")
    kind(12, hook)
    body = b"".join(types)
    return struct.pack("<HBBIIIII", magic, 1, 0, 24, 0, len(body), len(body), len(names)) + body + names


@pytest.mark.parametrize("bits", [False, True], ids=["plain", "with bit fields"])
def test_the_places_come_from_the_kernels_own_description(g, bits):
    t = g.Btf(btf(bits=bits))
    assert t.functions == {"another_function": 13, "bpf_lsm_sb_set_mnt_opts": 14}
    assert t.structs["super_block"] == {"s_list": 0, "s_magic": 104, "s_user_ns": 1128} and t.structs["user_namespace"]["level"] == 216


def run(code: bytes, memory: dict) -> int:
    """The few instructions of the guard, as Documentation/bpf/standardization/instruction-set.rst describes them. memory: {(what a register points to, offset, bytes): value}."""
    r, at = {1: "ctx"}, 0
    for _ in range(100):
        op, regs, offset, number = struct.unpack_from("<BBhi", code, at * 8)
        dst, src = regs & 15, regs >> 4
        at += 1
        if op in (0x79, 0x61):
            r[dst] = memory[r[src], offset, 8 if op == 0x79 else 4]
        elif op == 0xB7:
            r[dst] = number
        elif op == 0x55:
            at += offset * (r[dst] != number)
        elif op == 0x15:
            at += offset * (r[dst] == number)
        elif op == 0x56:
            at += offset * (r[dst] & 0xFFFFFFFF != number & 0xFFFFFFFF)
        elif op == 0x95:
            return r[0]
        else:
            raise AssertionError(f"instruction {op:#x}")
    raise AssertionError("no end")


@pytest.mark.parametrize("magic, level, before, answer", [
    (0x6C6F6F70, 1, 0, -errno.EPERM), (0x6C6F6F70, 7, 0, -errno.EPERM), (0x6C6F6F70, 0, 0, 0), (TMPFS, 1, 0, 0), (TMPFS, 0, 0, 0),
    (0x6C6F6F70, 0, -errno.EACCES, -errno.EACCES), (TMPFS, 1, -errno.EACCES, -errno.EACCES), (0x6C6F6F70, 1, -errno.EACCES, -errno.EACCES),
], ids=["a program", "a program, deep in namespaces", "root", "another file system", "root, another file system", "root, refused by another guard", "refused by another guard", "refused by both"])
def test_the_guard_refuses_binderfs_in_a_users_namespace_and_nothing_else(g, magic, level, before, answer):
    memory = {("ctx", 0, 8): "sb", ("ctx", 32, 8): before, ("sb", 104, 8): magic, ("sb", 1128, 8): "ns", ("ns", 216, 4): level}
    assert run(g.guard(g.Btf(btf())), memory) == answer


def test_a_magic_number_with_the_highest_bit_is_compared_too(g):
    code = g.guard(g.Btf(btf()), 0x858458F6)                                    # ramfs, for a try on another kernel
    memory = {("ctx", 0, 8): "sb", ("ctx", 32, 8): 0, ("sb", 104, 8): 0x858458F6, ("sb", 1128, 8): "ns", ("ns", 216, 4): 1}
    assert run(code, memory) == -errno.EPERM and run(code, memory | {("sb", 104, 8): 0x6C6F6F70}) == 0


def kernel(g, monkeypatch, tmp_path, blob=None, refuses=None):
    """The program with stand-ins for the kernel's description, for bpf(2) and for the place in /sys/fs/bpf."""
    calls = []
    (tmp_path / "vmlinux").write_bytes(btf() if blob is None else blob)
    monkeypatch.setattr(g, "BTF", tmp_path / "vmlinux")
    monkeypatch.setattr(g, "PIN", tmp_path / "pin")
    monkeypatch.setattr(g.platform, "machine", lambda: "x86_64")

    def bpf(command, attr):
        calls.append((command, attr))
        if command == refuses:
            raise OSError(errno.EPERM, "Operation not permitted")
        return 100 + command
    monkeypatch.setattr(g, "bpf", bpf)
    close = g.os.close
    monkeypatch.setattr(g.os, "close", lambda fd: calls.append(("close", fd)) if fd >= 100 else close(fd))      # (os is everybody's here)
    return calls


def test_what_the_kernel_is_asked(g, monkeypatch, tmp_path, capsys):
    """The offsets are those of union bpf_attr in include/uapi/linux/bpf.h (v7.3.9)."""
    calls = kernel(g, monkeypatch, tmp_path)
    assert g.main() == 0 and "only root reaches" in capsys.readouterr().out
    (load, a), (link, b), closed, (pin, c) = calls
    assert (load, link, closed, pin) == (5, 28, ("close", 105), 6)
    at = lambda blob, offset: struct.unpack_from("<I", blob, offset)[0]
    assert at(a, 0) == 29 and at(a, 4) == 11 and a[48:64] == b"tgos_binderfs\0\0\0" and at(a, 68) == 27 and at(a, 108) == 14 and len(a) == 112        # kind LSM, 11 instructions, name, BPF_LSM_MAC, the hook
    assert struct.unpack("<IIII", b) == (105, 0, 27, 0) and at(c, 8) == 128 and len(c) == 16


@pytest.mark.parametrize("change, says", [
    ({"refuses": 5}, "Operation not permitted; the kernel says:"), ({"refuses": 28}, "PermissionError"), ({"refuses": 6}, "PermissionError"), ({"blob": btf(magic=0x9FEB)}, "is not of the kind"),
    ({"blob": btf(hook="bpf_lsm_other")}, "KeyError"), ({"blob": btf(member="s_kind")}, "KeyError: 's_magic'"), ({"blob": b"short"}, "error"),
], ids=["the kernel refuses the guard", "to put it in", "to keep it", "another byte order", "no such hook", "no such member", "no description"])
def test_when_it_does_not_work_it_says_so_and_fails(g, monkeypatch, tmp_path, capsys, change, says):
    kernel(g, monkeypatch, tmp_path, **change)
    assert g.main() == 1
    said = capsys.readouterr().err
    assert said.startswith("tgos-android-driver: every program can still reach Android's driver: ") and says in said


def test_a_second_start_changes_nothing_and_another_machine_is_left_alone(g, monkeypatch, tmp_path, capsys):
    calls = kernel(g, monkeypatch, tmp_path)
    monkeypatch.setattr(g.platform, "machine", lambda: "aarch64")
    assert g.main() == 1 and not calls and "x86-64" in capsys.readouterr().err
    (tmp_path / "pin").touch()
    assert g.main() == 0 and not calls and "in already" in capsys.readouterr().out


def test_the_unit_and_the_build():
    unit, build = UNIT.read_text(), (REPO / "image/build/build.sh").read_text()
    for line in ("ConditionPathExists=/sys/kernel/btf/vmlinux", "Before=systemd-user-sessions.service", "Type=oneshot", "RemainAfterExit=yes", "ExecStart=/usr/libexec/tgos/tgos-android-driver",
                 "CapabilityBoundingSet=CAP_BPF CAP_PERFMON CAP_SYS_ADMIN"):
        assert f"\n{line}\n" in unit
    assert "[Install]" not in unit and " tgos-android-driver.service " in re.search(r"^for u in .*tgos-bootentries.service.*$", build, re.M)[0]
    assert PROGRAM.stat().st_mode & 0o111 and "/usr/libexec/tgos/tgos-android-driver" in build
