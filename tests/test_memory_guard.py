"""The memory guard of Protected Gaming Mode (KI-385, D-345): image/build/memory-guard.py writes its instructions, memory-guard.c puts them into the kernel. They run here in a small model of the kernel's
machine; lab/memory-guard-vm.py gives them to the real kernel."""
import importlib.util
import os
import shutil
import struct
import subprocess
import sys

import pytest
from test_kernel_guards import PROGRAM, REPO, btf

BUILD = REPO / "image/build"
# other places than any real kernel has them
STRUCTS = {"task_struct": {"flags": 0, "ptrace": 8, "pid": 16, "tgid": 20, "real_parent": 24, "parent": 32, "group_leader": 40, "real_cred": 48, "cred": 56, "cgroups": 64}, "cred": {"uid": 8, "euid": 24},
           "css_set": {"subsys": 0, "dfl_cgrp": 40}, "cgroup": {"self": 0, "kn": 72}, "kernfs_node": {"count": 0, "name": 24}, "ptrace_relation": {"tracer": 0, "tracee": 8, "invalid": 16, "node": 24, "rcu": 40}, "super_block": {"s_flags": 80, "s_magic": 96}}
HOOKS = {"ptrace_access_check": 2, "sb_kern_mount": 1, "bpf": 4, "bpf_prog_load": 4}
LIST, CTX, STACK, ATTR = 0x900, 0x100, 0x800, 0x200
READ, ATTACH = 1, 2
EAC = "easyanticheat_eos.service"


@pytest.fixture(scope="module")
def m():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("memory_guard", BUILD / "memory-guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.g = module.guards_program(str(PROGRAM))
    module.types = module.g.Btf(btf(structs=STRUCTS, hooks=HOOKS, functions=["security_bpf"]))
    module.code = {hook: module.instructions(module.g, module.types, lines) for hook, _, lines in module.GUARDS}
    return module


class Kernel:
    """The kernel's memory with processes in it, and the few instructions (Documentation/bpf/standardization/instruction-set.rst)."""

    def __init__(self):
        self.memory, self.free, self.asks, self.number = bytearray(1 << 16), 0x1000, 0, 0
        self.put(LIST, LIST)                                                    # Yama's list, empty: its head points to itself
        idle = self.free
        self.new("task_struct", pid=0, tgid=0, real_parent=idle, group_leader=idle)
        self.first = self.process(idle, uid=0)

    def put(self, at, value, size=8):
        self.memory[at:at + size] = value.to_bytes(size, "little")

    def load(self, at, size=8):
        assert 0x100 <= at < 1 << 16, "it reads what is not there"
        return int.from_bytes(self.memory[at:at + size], "little")

    def new(self, kind, **members):
        at, self.free = self.free, self.free + 0x80
        for member, value in members.items():
            self.put(at + STRUCTS[kind][member], value, 4 if member in ("pid", "tgid", "uid", "euid", "invalid", "ptrace") else 8)
        return at

    def process(self, starter, uid=1000, euid=None, group="app.slice", leader=None):
        self.number += 1
        name, self.free = self.free, self.free + 0x80
        self.memory[name:name + len(group)] = group.encode()
        rights = self.new("cred", uid=uid, euid=uid if euid is None else euid)
        groups = self.new("css_set", dfl_cgrp=self.new("cgroup", kn=self.new("kernfs_node", name=name)))
        at = self.free
        tgid = self.load(leader + STRUCTS["task_struct"]["tgid"], 4) if leader else self.number
        return self.new("task_struct", pid=self.number, tgid=tgid, real_parent=starter, parent=starter, group_leader=leader or at, cred=rights, real_cred=rights, cgroups=groups)

    def names(self, who, whom, invalid=0):
        """PR_SET_PTRACER: WHO names WHOM (0: everybody)."""
        entry = self.new("ptrace_relation", tracer=whom, tracee=who, invalid=invalid)
        self.put(entry + STRUCTS["ptrace_relation"]["node"], self.load(LIST))
        self.put(LIST, entry + STRUCTS["ptrace_relation"]["node"])

    def traces(self, who, whom):
        self.put(whom + STRUCTS["task_struct"]["ptrace"], 1, 4)
        self.put(whom + STRUCTS["task_struct"]["parent"], who)

    def run(self, code, *arguments, before=1):
        full, low = (1 << 64) - 1, 0xFFFFFFFF
        for i, value in enumerate((*arguments, before)):
            self.put(CTX + 8 * i, value)
        r, at, rounds = {1: CTX, 10: STACK}, 0, 0
        while True:
            op, regs, offset, number = struct.unpack_from("<BBhi", code, at * 8)
            to, source, wide, at = regs & 15, regs >> 4, number & full, at + 1
            if op in (0x79, 0x61):
                r[to] = self.load(r[source] + offset, 8 if op == 0x79 else 4)
            elif op == 0x7A:
                assert STACK - 512 <= r[to] + offset < STACK
                self.put(r[to] + offset, wide)
            elif op == 0x18:
                assert number == 0x74676F73 and struct.unpack_from("<BBhi", code, at * 8) == (0, 0, 0, 0)
                r[to], at = LIST, at + 1
            elif op in (0xB7, 0xBF, 0x07, 0x57):
                r[to] = {0xB7: wide, 0xBF: r[source] if op == 0xBF else 0, 0x07: r.get(to, 0) + wide, 0x57: r.get(to, 0) & wide}[op] & full
            elif op == 0x85:
                if number in (113, 115):                                        # bpf_probe_read_kernel(), bpf_probe_read_kernel_str()
                    assert STACK - 512 <= r[1] and r[1] + r[2] <= STACK
                    what = bytes(self.memory[r[3]:r[3] + r[2]])
                    if number == 115:                                           # the rest stays as it was
                        what = what[:-1].split(b"\0")[0] + b"\0"
                    self.memory[r[1]:r[1] + len(what)] = what
                r[0] = {158: self.asks, 113: 0, 115: 1}[number]
                for gone in range(1, 6):
                    r.pop(gone, None)
            elif op == 0x95:
                return r[0]
            elif op == 0xE5:
                rounds += 1
                at += offset if rounds > 10_000 else 0
            else:
                a, b = r.get(to, 0), r.get(source, 0)
                at += offset * {0x05: True, 0x15: a == wide, 0x55: a != wide, 0x45: bool(a & wide), 0x16: a & low == number & low, 0x56: a & low != number & low,
                                0x1D: a == b, 0x5D: a != b, 0x1E: a & low == b & low, 0x5E: a & low != b & low}[op]


@pytest.fixture
def k():
    return Kernel()


def may(m, k, asks, whose, mode=ATTACH):
    k.asks = asks
    return bool(k.run(m.code["ptrace_access_check"], whose, mode))


def test_no_program_reaches_the_memory_of_one_that_it_did_not_start_and_root_is_no_exception(m, k):
    desktop = k.process(k.first)
    game, other, root = k.process(desktop), k.process(desktop), k.process(k.first, uid=0)
    assert [may(m, k, who, game) for who in (other, root, game)] == [False, False, True]
    assert may(m, k, root, k.process(root, uid=0)) and not may(m, k, root, k.first) and not may(m, k, k.first, root)       # the first process started everybody
    assert not may(m, k, game, desktop) and not may(m, k, game, k.process(desktop, leader=desktop))        # nor does it work upward


@pytest.mark.parametrize("mode, answer", [(READ, True), (READ | 8, True), (READ | 0x10, True), (ATTACH, False), (ATTACH | 8, False), (ATTACH | 0x10, False), (ATTACH | READ, False)])
def test_only_what_shows_or_changes_memory_is_asked(m, k, mode, answer):
    """Crash reports, lsof and task managers read /proc/PID/maps and the like (PTRACE_MODE_READ)."""
    assert may(m, k, k.process(k.first, uid=0), k.process(k.first), mode) is answer


def test_a_debugger_reaches_what_it_started_from_each_thread_and_over_several_generations(m, k):
    debugger = k.process(k.first)
    thread, shell = k.process(k.first, leader=debugger), k.process(debugger)
    child = k.process(k.process(k.process(shell), leader=shell))                # started by a thread of the shell
    of_child = k.process(shell, leader=child)
    assert all(may(m, k, who, whom) for who in (debugger, thread, shell) for whom in (child, of_child))
    assert not may(m, k, child, shell)


def test_who_was_named_reaches_it_and_what_that_one_starts_too(m, k):
    """Every program in Wine names Wine's server (PR_SET_PTRACER)."""
    server, game, second = (k.process(k.first) for _ in range(3))
    stranger, root = k.process(k.first), k.process(k.first, uid=0)
    k.names(second, server)
    k.names(game, server)
    k.names(k.process(k.first), stranger)
    helper, thread, of_game = k.process(server), k.process(k.first, leader=server), k.process(k.first, leader=game)
    assert all(may(m, k, who, whom) for who in (server, helper, thread) for whom in (game, of_game, second))
    assert not any(may(m, k, who, whom) for who in (stranger, root, game) for whom in (second, server)) and not may(m, k, stranger, game)


def test_everybody_means_everybody_of_the_same_account(m, k):
    game, other, root, guest = k.process(k.first), k.process(k.first), k.process(k.first, uid=0), k.process(k.first, uid=1001)
    k.names(game, 0)
    assert [may(m, k, who, game) for who in (other, root, guest)] == [True, False, False]


def test_what_lies_beside_the_kernels_list_is_no_entry_of_it(m, k):
    stranger, game = k.process(k.first), k.process(k.first)
    for at, value in ((0, stranger), (8, game), (16, 0)):
        k.put(LIST - STRUCTS["ptrace_relation"]["node"] + at, value)
    k.names(k.process(k.first), stranger)
    assert not may(m, k, stranger, game)


def test_a_name_that_was_taken_back_does_not_count(m, k):
    server, game = k.process(k.first), k.process(k.first)
    k.names(game, server, invalid=1)
    assert not may(m, k, server, game)


def test_who_traces_a_program_already_goes_on(m, k):
    tracer, game = k.process(k.first), k.process(k.first)
    k.traces(tracer, game)
    assert may(m, k, tracer, game) and may(m, k, k.process(k.first, leader=tracer), game) and not may(m, k, k.process(k.first), game)


def test_another_account_gets_nothing_whoever_started_or_named_it(m, k):
    """sudo's child that became the player again, a set-user-ID program that the player started, a game that names a program of root."""
    root = k.process(k.first, uid=0)
    player = k.process(k.first)
    game = k.process(root)
    k.names(game, root)
    assert not may(m, k, root, game) and not may(m, k, player, k.process(player, uid=0)) and not may(m, k, k.process(k.first, euid=0), k.process(k.first))


@pytest.mark.parametrize("group, euid, answer", [
    (EAC, 0, True), (EAC, 1000, False), (EAC, 1001, False), (EAC[:-1], 0, False), (EAC + "x", 0, False), (EAC + ".d", 0, False), ("x" + EAC, 0, False), (EAC.upper(), 0, False), ("", 0, False), ("a" * 80, 0, False),
    (EAC[:12], 0, False)])
def test_easy_anti_cheats_service_is_left_out_by_its_whole_name(m, k, group, euid, answer):
    game = k.process(k.first)
    k.memory[STACK - 32:STACK] = bytes([0xAA]) * 32                             # what lay on the stack before counts for nothing
    assert may(m, k, k.process(k.first, uid=euid, group=group), game) is answer


def test_a_circle_in_the_kernels_lists_ends_as_a_no(m, k):
    one = k.process(k.first)
    two = k.process(one)
    k.put(one + STRUCTS["task_struct"]["real_parent"], two)
    assert not may(m, k, k.process(k.first), two)
    server, game = k.process(k.first), k.process(k.first)
    k.names(server, game)
    k.put(k.load(LIST), k.load(LIST))                                           # a list that never comes back to its head
    assert not may(m, k, server, game)


@pytest.mark.parametrize("magic, answer", [(0x64626720, False), (0x74726163, True), (0x62656570, True), (0x01021994, True), (0x64626721, True), (0x1_64626720, True), (0, True)])
def test_nobody_mounts_the_drivers_debugging_files_and_everything_else_as_before(m, k, magic, answer):
    """debugfs; tracefs, configfs, tmpfs (include/uapi/linux/magic.h)."""
    assert bool(k.run(m.code["sb_kern_mount"], k.new("super_block", s_magic=magic, s_flags=0x64626720))) is answer


def bpf(m, k, asked, command=0, **numbers):
    for at in range(ATTR, ATTR + 144, 4):
        k.put(at, 0xFFFFFFFF, 4)
    for name, value in numbers.items():
        k.put(ATTR + {"detach_type": 8, "kind": 68, "hook": 108}[name], value, 4)
    return bool(k.run(m.code[asked], *((command, ATTR, 144, 0) if asked == "bpf" else (0, ATTR, 0, 0))))


def test_nobody_takes_it_out(m, k):
    assert not bpf(m, k, "bpf", 9, detach_type=43)
    assert all(bpf(m, k, "bpf", 9, detach_type=kind) for kind in range(80) if kind != 43)       # everything else on a group can be taken out
    assert all(bpf(m, k, "bpf", command, detach_type=43) for command in range(40) if command != 9)


def test_nobody_puts_a_program_beside_it(m, k):
    hooks = [m.types.hook(hook, arguments) for hook, arguments in HOOKS.items()]
    security_bpf = m.types.functions["security_bpf"][0]
    for hook in range(max(*hooks, security_bpf) + 3):
        assert bpf(m, k, "bpf_prog_load", kind=43, hook=hook) == (hook not in hooks), hook
        assert bpf(m, k, "bpf_prog_load", kind=26, hook=hook) == (hook != security_bpf), hook
        assert all(bpf(m, k, "bpf_prog_load", kind=kind, hook=hook) for kind in (0, 5, 23, 24, 25, 27, 28, 42, 44)), hook        # EAC's own programs, systemd's, the schedulers'


def test_the_guard_that_closes_the_door_is_put_in_last(m):
    assert [hook for hook, *_ in m.GUARDS] == ["ptrace_access_check", "sb_kern_mount", "bpf", "bpf_prog_load"]


def test_a_kernel_with_other_places_stops_the_build(m):
    moved = STRUCTS | {"ptrace_relation": STRUCTS["ptrace_relation"] | {"invalid": 32, "node": 40}}
    with pytest.raises(ValueError, match="more about a program that another one named"):
        m.header(m.g, m.g.Btf(btf(structs=moved, hooks=HOOKS, functions=["security_bpf"])))
    for kind, member in (("task_struct", "real_parent"), ("kernfs_node", "name"), ("ptrace_relation", "node"), ("super_block", "s_magic")):
        with pytest.raises(KeyError, match=member):
            m.header(m.g, m.g.Btf(btf(structs=STRUCTS | {kind: {a: b for a, b in STRUCTS[kind].items() if a != member}}, hooks=HOOKS, functions=["security_bpf"])))
    with pytest.raises(KeyError, match="security_bpf"):
        m.header(m.g, m.g.Btf(btf(structs=STRUCTS, hooks=HOOKS)))
    with pytest.raises(ValueError, match="asks ptrace_access_check with 3 arguments"):
        m.header(m.g, m.g.Btf(btf(structs=STRUCTS, hooks=HOOKS | {"ptrace_access_check": 3}, functions=["security_bpf"])))


def packed(types: bytes, section=b".BTF", more=(), behind=b"what comes behind it") -> bytes:
    """A file that the PC starts, with a kernel in it that has the section .BTF, and MORE of them (name, address, bytes)."""
    try:
        from compression.zstd import compress
    except ImportError:
        compress = pytest.importorskip("backports.zstd").compress
    parts = [(b"", 0, b""), (b".text", 0, b""), (section, 0, types), *more]
    names = b"".join(name + b"\0" for name, _, _ in parts) + b".shstrtab\0"
    kernel, table = bytearray(64), b""
    for name, address, what in (*parts, (b".shstrtab", 0, names)):
        table += struct.pack("<IIQQQQ", names.index(name + b"\0"), 1, 0, address, len(kernel), len(what)).ljust(64, b"\0")
        kernel += what
    struct.pack_into("<Q", kernel, 0x28, len(kernel))
    struct.pack_into("<HHH", kernel, 0x3A, 64, len(parts) + 1, len(parts))
    inside = compress(bytes(kernel) + table)
    head = bytearray(3 * 512)
    head[0x1F1], head[0x202:0x206] = 2, b"HdrS"
    struct.pack_into("<II", head, 0x248, 16, len(inside))
    return bytes(head) + bytes(16) + inside + behind


def test_the_kernels_types_come_out_of_the_file_that_the_pc_starts(m):
    types = btf(structs=STRUCTS, hooks=HOOKS, functions=["security_bpf"])
    file = packed(types)
    assert m.types_of(m.unpacked(file)) == types
    with pytest.raises(ValueError, match="no description of its types"):
        m.types_of(m.unpacked(packed(types, b".btf")))
    with pytest.raises(ValueError, match="not a kernel for x86"):
        m.unpacked(bytes(4096))
    with pytest.raises(ValueError, match="not packed with zstd"):
        m.unpacked(file.replace(b"\x28\xB5\x2F\xFD", b"\x1F\x8B\x08\x00", 1))


@pytest.mark.skipif(not shutil.which("gcc") or not os.path.exists("/usr/include/linux/bpf.h"), reason="no C compiler with the kernel's headers")
def test_the_program_builds_and_does_not_say_that_a_guard_is_in_where_none_is(m, tmp_path):
    (tmp_path / "memory-guard.h").write_text(m.header(m.g, m.types))
    program = tmp_path / "tgos-memory-guard"
    subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-I", tmp_path, "-o", program, BUILD / "memory-guard.c"], check=True)
    done = subprocess.run([program, "check"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and done.stderr.startswith("tgos-memory-guard: ") and not done.stdout, done
