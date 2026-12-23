"""Parts of the kernel that no game needs are for root only (KI-268, D-241; KI-313, D-264; KI-380, D-341): tgos-kernel-guards, its guards in the kernel, its unit and the build. The guards' instructions run here in
a small model of the kernel's machine; lab/small-kernel-vm.py gives them to the real kernel, which checks them itself, and the VM cases androids-driver-and-programs and
kernel-parts-that-no-game-needs try them on a whole system."""
import ctypes
import errno
import importlib.machinery
import importlib.util
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
FILES = REPO / "image/files"
PROGRAM, UNIT = FILES / "usr/libexec/tgos/tgos-kernel-guards", FILES / "usr/lib/systemd/system/tgos-kernel-guards.service"
BINDERFS, TMPFS = 0x6C6F6F70, 0x01021994
ALL = {"binderfs": {"android-driver"}, "perf": {"perf"}, "sockets": {"crypto-sockets", "mptcp", "network-tools", "firewall"}, "traffic": {"network-tools"}, "modules": {"network-tools"}, "options": {"network-tools"}}
HOOKS = {"sb_set_mnt_opts": 4, "perf_event_open": 1, "socket_create": 4, "netlink_send": 2, "kernel_module_request": 1, "socket_setsockopt": 3}
# other places than any real kernel has them
STRUCTS = {"super_block": {"s_list": 0, "s_magic": 104, "s_user_ns": 1128}, "user_namespace": {"uid_map": 0, "level": 216}, "task_struct": {"flags": 0, "cred": 2008, "comm": 2016},
           "cred": {"usage": 0, "euid": 28, "cap_effective": 72, "user_ns": 160}, "sock_common": {"skc_family": 16, "skc_net": 56}, "sock": {"__sk_common": 8, "sk_protocol": 532}, "socket": {"state": 0, "sk": 24},
           "net": {"count": 0, "user_ns": 112}, "sk_buff": {"next": 0, "len": 116, "data": 216}}


@pytest.fixture
def g(monkeypatch):
    return program(monkeypatch)


def program(monkeypatch):
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader = importlib.machinery.SourceFileLoader("tgos_kernel_guards", str(PROGRAM))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("tgos_kernel_guards", loader))
    loader.exec_module(m)
    return m


def btf(magic=0xEB9F, bits=False, many=2, unknown=0, structs=STRUCTS, hooks=HOOKS, functions=()):
    """A kernel's description of its types with one of each kind, the structures that the guards look into, and the hooks they are for."""
    names, types = b"\0", []

    def name(text):
        nonlocal names
        names += text.encode() + b"\0"
        return len(names) - len(text) - 1

    def kind(number, text="", size=0, count=0, rest=b"", flag=0):
        types.append(struct.pack("<III", name(text) if text else 0, flag << 31 | number << 24 | count, size) + rest)

    def struct_of(text, members, number=4):
        kind(number, text, 4096, len(members), b"".join(struct.pack("<III", name(m), 1, (32 << 24 if bits else 0) | at * 8) for m, at in members.items()), int(bits))
    kind(1, "int", 4, rest=bytes(4))
    kind(2)                                                                     # a pointer
    kind(3, rest=bytes(12))
    struct_of("super_block", {"s_magic": 1}, number=5)                          # a union of the same name is not it
    for text, members in structs.items():
        struct_of(text, members)
    kind(6, "an_enum", 4, many, bytes(8 * many))
    kind(14, "a_variable", rest=bytes(4))
    kind(15, ".data", count=2, rest=bytes(24))
    kind(17, "a_tag", rest=bytes(4))
    kind(19, "an_enum64", 8, 2, bytes(24))
    if unknown:
        kind(unknown, "something_new", rest=bytes(8))
    for hook, arguments in hooks.items():
        kind(13, count=arguments, rest=bytes(8 * arguments))
        kind(12, f"bpf_lsm_{hook}", len(types))
    for function in functions:
        kind(12, function, len(types))
    body = b"".join(types)
    return struct.pack("<HBBIIIII", magic, 1, 0, 24, 0, len(body), len(body), len(names)) + body + names


FIRST_HOOK = 4 + len(STRUCTS) + 5 + 2                                           # the number of the first hook's entry in btf()


@pytest.mark.parametrize("bits", [False, True], ids=["plain", "with bit fields"])
def test_the_places_come_from_the_kernels_own_description(g, bits):
    t = g.Btf(btf(bits=bits))
    assert t.structs == STRUCTS and t.functions == {f"bpf_lsm_{h}": (FIRST_HOOK + 2 * i, n) for i, (h, n) in enumerate(HOOKS.items())}
    assert [t.hook(h, n) for h, n in HOOKS.items()] == [FIRST_HOOK + 2 * i for i in range(len(HOOKS))]


@pytest.mark.parametrize("many", [300, 70_000])
def test_a_long_entry_is_passed_over_whole(g, many):
    """Linux 7 gives the number of an entry's parts 24 bits and the kind 7 (include/uapi/linux/btf.h, v7.3.9); before, it was 16 and 5."""
    assert g.Btf(btf(many=many)).hook("perf_event_open", 1) == FIRST_HOOK + 2


@pytest.mark.parametrize("unknown", [20, 33, 76])
def test_a_kind_of_a_later_kernel_ends_it_instead_of_giving_wrong_places(g, unknown):
    with pytest.raises(ValueError, match=f"entry {FIRST_HOOK - 1} of the kernel's type information is of the kind {unknown},"):
        g.Btf(btf(unknown=unknown))


@pytest.mark.parametrize("has", [0, 2])
def test_a_hook_with_other_arguments_is_not_used(g, has):
    """Before Linux 6.14 the kernel gave perf_event_open two arguments: what the guard before this one answered stood in another place."""
    with pytest.raises(ValueError, match=f"asks perf_event_open with {has} arguments and not with 1"):
        g.Btf(btf(hooks=HOOKS | {"perf_event_open": has})).hook("perf_event_open", 1)


class Machine:
    """The kernel's memory with the things that a guard looks at, and the few instructions, as Documentation/bpf/standardization/instruction-set.rst describes them."""
    PLACES = {"task": 0x1000, "cred": 0x2000, "ns": 0x3000, "sb": 0x4000, "sock": 0x5000, "net": 0x6000, "skb": 0x7000, "data": 0x8000, "other ns": 0xC000, "ctx": 0xD000, "stack": 0xE000, "name": 0xF000, "socket": 0xB000}

    def __init__(self, level=0, euid=0, caps=0):
        self.memory, self.steps, self.unreadable, self.rounds = bytearray(1 << 16), 0, False, 1 << 23      # rounds: how often the kernel lets a loop go on (BPF_MAX_LOOPS)
        at = self.PLACES
        self.put("task", "task_struct", "cred", at["cred"])
        self.put("cred", "cred", "euid", euid, 4)
        self.put("cred", "cred", "cap_effective", caps)
        self.put("cred", "cred", "user_ns", at["ns"])
        self.put("ns", "user_namespace", "level", level, 4)

    def put(self, place, kind, member, value, size=8):
        at = self.PLACES[place] + STRUCTS[kind][member]
        self.memory[at:at + size] = (value % (1 << 8 * size)).to_bytes(size, "little")

    def run(self, code: bytes, *arguments, before=0) -> int:
        full, base = (1 << 64) - 1, self.PLACES
        for i, value in enumerate((*arguments, before)):
            self.memory[base["ctx"] + 8 * i:base["ctx"] + 8 * i + 8] = (value & full).to_bytes(8, "little")
        r, at = {1: base["ctx"], 10: base["stack"]}, 0
        load = lambda place, size: int.from_bytes(self.memory[place:place + size], "little")
        while True:
            self.steps += 1
            op, regs, offset, number = struct.unpack_from("<BBhi", code, at * 8)
            dst, src, wide = regs & 15, regs >> 4, number & full
            at += 1
            if op == 0x7B:
                assert r[dst] == base["stack"] and -512 <= offset <= -8 and offset % 8 == 0
                self.memory[r[dst] + offset:r[dst] + offset + 8] = r[src].to_bytes(8, "little")
            elif op in (0x79, 0x61, 0x69):
                assert 0x1000 <= r[src] + offset < 1 << 16, "it reads what is not there"
                r[dst] = load(r[src] + offset, {0x79: 8, 0x61: 4, 0x69: 2}[op])
            elif op in (0xB7, 0xBF):
                r[dst] = wide if op == 0xB7 else r[src]
            elif op in (0x07, 0x0F, 0x1F, 0x57, 0x77):
                r[dst] = {0x07: r[dst] + wide, 0x0F: r[dst] + r.get(src, 0), 0x1F: r[dst] - r.get(src, 0), 0x57: r[dst] & wide, 0x77: r[dst] >> number % 64}[op] & full
            elif op == 0x85:
                if number == 113:                                               # bpf_probe_read_kernel(to, size, from)
                    assert r[1] >= base["stack"] - 512 and r[1] + r[2] <= base["stack"]
                    self.memory[r[1]:r[1] + r[2]] = self.memory[r[3]:r[3] + r[2]]
                length = 0
                if number == 115:                                               # bpf_probe_read_kernel_str(to, size, from): the length with the zero at the end
                    assert r[1] >= base["stack"] - 512 and r[1] + r[2] <= base["stack"]
                    text = bytes(self.memory[r[3]:r[3] + r[2]]).split(b"\0")[0][:r[2] - 1] + b"\0"
                    self.memory[r[1]:r[1] + len(text)], length = text, len(text)
                r[0] = {158: base["task"], 113: -errno.EFAULT & full if self.unreadable else 0, 115: -errno.EFAULT & full if self.unreadable else length}[number]
                for gone in range(1, 6):
                    r.pop(gone, None)
            elif op == 0x95:
                return r[0] - (1 << 64) if r[0] >> 63 else r[0]
            else:
                has, low = r[dst] if op != 0x05 else 0, 0xFFFFFFFF
                self.rounds -= op == 0xE5                                       # may_goto: it jumps once the kernel has had enough
                at += offset * {0x05: True, 0x15: has == wide, 0x55: has != wide, 0x45: bool(has & wide), 0xA5: has < wide, 0x25: has > wide, 0xE5: self.rounds < 0, 0x2D: has > r.get(src, 0), 0x3D: has >= r.get(src, 0), 0x16: has & low == number & low, 0x56: has & low != number & low}[op]


def guard(g, name, closed=None):
    _, _, lines, _ = g.GUARDS[name]
    return g.assemble(lines(g.Btf(btf()), ALL[name] if closed is None else closed))


@pytest.mark.parametrize("name", list(ALL))
def test_what_an_earlier_guard_refused_stays_refused(g, name):
    machine, answer = Machine(caps=~0), -errno.EXDEV
    assert machine.run(guard(g, name), *[machine.PLACES[p] for p in ("sb", "sock", "skb", "ns")][:HOOKS[g.GUARDS[name][0]]], before=answer) == answer


@pytest.mark.parametrize("magic, level, answer", [(BINDERFS, 1, -errno.EPERM), (BINDERFS, 7, -errno.EPERM), (BINDERFS, 0, 0), (TMPFS, 1, 0), (TMPFS, 0, 0), (1 << 32 | BINDERFS, 1, -errno.EPERM)],
                         ids=["a program", "a program, deep in namespaces", "root", "another file system", "root, another file system", "only the number's lower half counts"])
def test_binderfs_in_a_users_namespace_is_refused_and_nothing_else(g, magic, level, answer):
    machine = Machine()
    machine.put("sb", "super_block", "s_magic", magic)
    machine.put("sb", "super_block", "s_user_ns", machine.PLACES["other ns"])
    machine.put("other ns", "user_namespace", "level", level, 4)
    assert machine.run(guard(g, "binderfs"), machine.PLACES["sb"], 0, 0, 0) == answer


PERFMON, SYS_ADMIN, NET_ADMIN = 1 << 38, 1 << 21, 1 << 12
REFUSED = [("a program", 0, 1000, 0), ("a program in a namespace of its own", 1, 1000, ~0), ("root in a namespace", 1, 0, ~0), ("other rights", 0, 1000, ~0 ^ PERFMON ^ SYS_ADMIN), ("the right's bit in the lower half", 0, 1000, 1 << 6)]


@pytest.mark.parametrize("level, euid, caps, answer", [(level, euid, caps, -errno.EACCES) for _, level, euid, caps in REFUSED] + [(0, 0, ~0, 0), (0, 1000, PERFMON, 0), (0, 1000, SYS_ADMIN, 0)],
                         ids=[name for name, *_ in REFUSED] + ["root", "Plasma's helper", "an older right"])
def test_the_performance_counters_are_for_programs_with_the_right_to_them(g, level, euid, caps, answer):
    code = guard(g, "perf")
    assert Machine(level, euid, caps).run(code, 0) == answer
    assert [Machine(level, euid, caps).run(code, kind) for kind in (1, 2, 3)] == [0, 0, 0]         # the kernel's further questions, after the first


UNIX, INET, INET6, NETLINK, PACKET, ALG, XDP, TCP, MPTCP, ROUTE, XFRM, NETFILTER = 1, 2, 10, 16, 17, 38, 44, 6, 262, 0, 6, 12
EVERYBODYS = [(UNIX, 0), (INET, 0), (INET, TCP), (INET6, 17), (NETLINK, ROUTE), (NETLINK, 4), (NETLINK, 15), (NETLINK, 5), (NETLINK, 7), (31, 0), (31, NETFILTER), (31, XFRM), (INET, XFRM), (UNIX, MPTCP), (PACKET + 1, 0), (XDP - 1, 0)]
ROOT, PLAYER, INSIDE, ROOT_INSIDE = (0, 0, ~0), (0, 1000, 0), (1, 1000, ~0), (1, 0, ~0)


def sockets(g, who, closed=None, kernels=0, ones=EVERYBODYS):
    code = guard(g, "sockets", closed)
    return [Machine(*who).run(code, family, 3, protocol, kernels) for family, protocol in ones]


@pytest.mark.parametrize("who", [ROOT, PLAYER, INSIDE, ROOT_INSIDE], ids=["root", "a program", "in a namespace", "root in a namespace"])
def test_the_sockets_that_programs_need_stay(g, who):
    assert sockets(g, who) == [0] * len(EVERYBODYS)


CLOSED = [(PACKET, 0), (XDP, 0), (NETLINK, XFRM), (NETLINK, NETFILTER), (ALG, 0), (INET, MPTCP), (INET6, MPTCP)]


@pytest.mark.parametrize("who, inside, crypto", [(ROOT, 0, 0), (PLAYER, 0, -errno.EAFNOSUPPORT), (INSIDE, -errno.EPERM, -errno.EAFNOSUPPORT), (ROOT_INSIDE, -errno.EPERM, -errno.EAFNOSUPPORT)],
                         ids=["root", "a program", "in a namespace", "root in a namespace"])
def test_the_sockets_that_are_closed(g, who, inside, crypto):
    """A program outside of a namespace gets no packets by hand either: the kernel says so itself, to all but those with CAP_NET_RAW, such as Wireshark's helper."""
    no = -errno.EPROTONOSUPPORT
    assert sockets(g, who, ones=CLOSED) == [inside, inside, inside, inside, crypto, no, no]
    assert sockets(g, who, ones=CLOSED, kernels=1) == [0, 0, 0, 0, 0, no, no]      # the kernel's own: it opens a multipath listener for a program that asks for one in its own network
    assert sockets(g, who, ones=[(f, p | 1 << 32) for f, p in CLOSED[-2:]]) == [no, no]
    assert sockets(g, who, ALL["sockets"] - {"firewall"}, ones=CLOSED) == [inside, inside, inside, 0, crypto, no, no]
    assert sockets(g, who, {"crypto-sockets"}, ones=CLOSED) == [0, 0, 0, 0, crypto, 0, 0]
    assert sockets(g, who, {"mptcp"}, ones=CLOSED) == [0, 0, 0, 0, 0, no, no]
    assert sockets(g, who, {"network-tools"}, ones=CLOSED) == [inside, inside, inside, 0, 0, 0, 0]
    assert sockets(g, who, {"firewall"}, ones=CLOSED) == [0, 0, 0, inside, 0, 0, 0]


def message(kind, more=b"", length=None):
    return struct.pack("<IHHII", 16 + len(more) if length is None else length, kind, 5, 1, 0) + more + bytes(-len(more) % 4)


def send(g, who, what, network=1, protocol=ROUTE, unreadable=False, rounds=None):
    machine = Machine(*who)
    machine.unreadable = unreadable
    machine.rounds = machine.rounds if rounds is None else rounds
    at = machine.PLACES
    common = STRUCTS["sock"]["__sk_common"] + STRUCTS["sock_common"]["skc_net"]
    machine.memory[at["sock"] + common:at["sock"] + common + 8] = at["net"].to_bytes(8, "little")
    machine.put("sock", "sock", "sk_protocol", protocol, 2)
    machine.memory[at["sock"] + STRUCTS["sock"]["sk_protocol"] + 2] = 0xFF      # what stands behind it does not count
    machine.put("net", "net", "user_ns", at["other ns"])
    machine.put("other ns", "user_namespace", "level", network, 4)
    machine.put("skb", "sk_buff", "len", len(what), 4)
    machine.put("skb", "sk_buff", "data", at["data"])
    behind = attribute(21) * 64                                                 # what lies in memory behind the message must not count
    machine.memory[at["data"]:at["data"] + len(what) + len(behind)] = what + behind
    return machine.run(guard(g, "traffic"), at["sock"], at["skb"])


CHANGES, QUESTIONS = [36, 37, 40, 41, 44, 45, 48, 49, 100, 101, 104, 105, 116, 117], [38, 42, 46, 50, 102, 106, 118]
OTHERS = [16, 17, 18, 19, 20, 22, 24, 25, 26, 28, 32, 34, 35, 52, 58, 64, 66, 68, 72, 78, 80, 84, 88, 92, 96, 98, 99, 108, 112, 114, 115, 120]


@pytest.mark.parametrize("who, network, answer", [(INSIDE, 1, -errno.EPERM), (ROOT_INSIDE, 3, -errno.EPERM), (PLAYER, 1, -errno.EPERM), ((0, 1000, ~0 ^ NET_ADMIN), 1, -errno.EPERM), (ROOT, 1, 0), (INSIDE, 0, 0), (PLAYER, 0, 0), (ROOT, 0, 0)],
                         ids=["a program in its namespace", "root in a namespace", "a program with its child's socket", "without the right", "root in a container's network", "the PC's network", "the PC's network, outside", "root"])
def test_who_changes_traffic_control_where(g, who, network, answer):
    """The same for the ways that many routes share (104, 105, 116, 117), for a route that puts packets into others, and for the packets that the firewall hands to a program."""
    assert {send(g, who, message(kind, bytes(20)), network) for kind in CHANGES} == {answer}
    assert {send(g, who, message(kind, bytes(20)), network) for kind in QUESTIONS + OTHERS} == {0}
    assert {send(g, who, message(kind, bytes(20)), network, protocol) for kind in CHANGES for protocol in (NETFILTER, 16)} == {0}
    assert {send(g, who, new_route(attribute(kind), about), network) for kind in (21, 22) for about in (24, 25)} == {answer} and send(g, who, new_route(PLACE + WAYS), network) == 0
    assert {send(g, who, message(3 << 8 | kind, bytes(4)), network, NETFILTER) for kind in range(4)} == {answer}
    assert {send(g, who, message(part << 8 | kind, bytes(4)), network, NETFILTER) for part in (0, 1, 2, 4, 5, 10, 11) for kind in (0, 3, 24, 36)} == {0}


def attribute(kind, more=b"", length=None):
    return struct.pack("<HH", 4 + len(more) if length is None else length, kind) + more + bytes(-len(more) % 4)


def new_route(more=b"", kind=24, length=None):
    """RTM_NEWROUTE with a struct rtmsg before what it says."""
    return message(kind, bytes((2, 24, 0, 0, 254, 3, 253, 1, 0, 0, 0, 0)) + more, length)


def way(more=b"", length=None):
    """struct rtnexthop, one of a route's several ways: its length, flags, weight and interface, then what else it says."""
    return struct.pack("<HBBI", 8 + len(more) if length is None else length, 9, 21, 22) + more + bytes(-len(more) % 4)


PLACE = attribute(1, bytes(4)) + attribute(4, bytes(4))
GATEWAY = attribute(5, bytes(4))
WAYS = attribute(9, way(GATEWAY) + way(GATEWAY))
ASK, QUEUE = message(18, bytes(16)), message(36, bytes(20))


@pytest.mark.parametrize("what, answer", [
    (ASK * 3 + QUEUE, -1), (ASK * 400 + QUEUE, -1), (ASK * 400, 0), (message(18, bytes(21)) + QUEUE, -1), (QUEUE[:16], 0), (message(36), -1), (b"", 0), (QUEUE[:15], 0),
    (message(18, length=15) + QUEUE, 0), (message(18, length=0) + QUEUE, 0), (message(36, length=15), 0), (message(36, bytes(20), length=37), 0), (message(18, length=0xFFFFFFFF) + QUEUE, 0), (message(18, bytes(21))[:37], 0),
    (message(18, length=16 + len(QUEUE)) + QUEUE, 0), (message(36 | 256), 0),
], ids=["behind others", "as the last of many", "many questions", "behind an odd length", "cut off", "nothing but the head", "nothing", "too short", "behind a wrong length", "behind no length", "a wrong length",
        "longer than what is there", "a huge length", "an odd end", "inside another message", "a kind that begins alike"])
def test_every_message_that_the_kernel_would_read_is_looked_at(g, what, answer):
    """netlink_rcv_skb() in net/netlink/af_netlink.c takes one message after the other, and stops at the first that cannot be one."""
    assert send(g, INSIDE, what) == answer


LONG = 1 << 14 | 1 << 15                                                        # NLA_F_NET_BYTEORDER and NLA_F_NESTED: the kernel leaves these two bits out of the kind


@pytest.mark.parametrize("what, answer", [
    (new_route(PLACE), 0), (new_route(PLACE) * 50, 0), (new_route(PLACE + attribute(21, bytes(2))), -1), (new_route(PLACE + attribute(22, bytes(9))), -1), (new_route(attribute(22 | LONG)), -1),
    (new_route(attribute(8, bytes(1)) * 500 + attribute(21)), -1), (new_route(PLACE) * 50 + new_route(attribute(21)), -1), (new_route(attribute(21)) + new_route(PLACE), -1), (ASK + new_route(PLACE) + ASK + QUEUE, -1), (new_route() + QUEUE, -1),
    (new_route(attribute(1, attribute(21) * 3)), 0), (new_route(attribute(8, attribute(1, bytes(1))) + attribute(21)), -1), (new_route(attribute(1, length=3) + attribute(21)), 0), (new_route(attribute(1, length=0) + attribute(21)), 0),
    (new_route(attribute(1, length=13) + attribute(21)), 0), (new_route(attribute(1, length=12) + attribute(21)), 0), (new_route(attribute(1, length=8) + attribute(21) + attribute(22)), -1), (new_route(attribute(21, length=5)), 0), (new_route(attribute(21), length=31) + ASK, 0),
    (new_route(attribute(21), length=32) + ASK, -1), (message(24, bytes(11)) + QUEUE, -1), (message(24) + QUEUE, -1), (new_route(attribute(21), kind=25), -1), (new_route(PLACE, kind=25) + ASK, 0), (new_route(attribute(21), kind=26), 0), (new_route(attribute(21, bytes(2)), length=0xFFFFFFF0), 0),
], ids=["an ordinary one", "many ordinary ones", "the kind of the others", "what the others say", "a kind with its two upper bits", "behind 500 parts", "behind 50 routes", "before an ordinary one", "a queue behind a route",
        "a queue behind an empty route", "only inside another part", "behind an odd length", "behind a wrong length", "behind no length", "behind a length that ends in it", "inside a part", "behind that part", "longer than what is there", "cut off", "at the end",
        "a queue behind half a head", "a queue behind nothing but the head", "taken away", "an ordinary one taken away", "a question", "a huge length"])
def test_a_route_that_puts_packets_into_others_is_found_wherever_the_kernel_would_read_it(g, what, answer):
    """nlmsg_parse_deprecated() in net/ipv4/fib_frontend.c and net/ipv6/route.c takes one attribute after the other and stops at the first that cannot be one (nla_ok(), nla_next())."""
    assert send(g, INSIDE, what) == answer and send(g, ROOT, what) == 0


OTHER = way(GATEWAY + attribute(21, bytes(2)))


@pytest.mark.parametrize("ways, answer", [
    (way(GATEWAY) * 2, 0), (way() * 300, 0), (OTHER, -1), (way(GATEWAY) + OTHER, -1), (OTHER + way(GATEWAY), -1), (way(attribute(22, bytes(9)) + GATEWAY), -1), (way(attribute(22 | LONG)), -1), (way(GATEWAY) * 300 + OTHER, -1), (way(attribute(8, bytes(1)) * 300 + attribute(21)), -1),
    (b"", 0), (bytes(8), 0), (way(attribute(1, attribute(21) * 3)), 0), (way(attribute(8, bytes(1)), 13) + OTHER, -1), (way(attribute(1, length=3) + attribute(21)), 0), (way(attribute(1, length=3)) + OTHER, -1), (way(attribute(1, length=9)) + OTHER, -1),
    (way(attribute(21), length=11), 0), (way(attribute(21), length=12), -1), (way(length=7) + OTHER, 0), (way(length=0) + OTHER, 0), (way(length=8 + len(OTHER)) + OTHER, 0), (way(length=9 + len(OTHER)) + OTHER, 0), (OTHER[:7], 0), (OTHER[:-1], 0), (way(attribute(9, OTHER)), 0),
], ids=["ordinary ones", "many ordinary ones", "one", "the second", "the first", "what the others say", "a kind with its two upper bits", "behind 300 ways", "behind 300 parts", "none", "none with its length", "only inside another part", "behind an odd length",
        "behind a part with a wrong length", "behind a way with such a part", "behind a part that is longer than its way", "a way that is too short", "a way that is just long enough", "behind a way with a wrong length", "behind no length", "inside a way", "a way that is too long",
        "cut off in the head", "cut off", "ways inside a way"])
def test_a_route_with_several_ways_is_refused_only_if_one_puts_packets_into_others(g, ways, answer):
    """A PC with two routers has such a route, and podman's helper pasta copies it into a container's network. rtnh_ok() and rtnh_next() (include/net/nexthop.h) take one way after the other."""
    what = attribute(9, ways)
    assert {send(g, INSIDE, new_route(PLACE + what + PLACE, kind)) for kind in (24, 25)} == {send(g, INSIDE, new_route(what) + ASK)} == {answer} and send(g, ROOT, new_route(what)) == 0
    assert send(g, INSIDE, new_route(what + attribute(21))) == send(g, INSIDE, new_route(what) + QUEUE) == send(g, INSIDE, new_route(what * 3 + attribute(9, OTHER))) == -1      # and what comes after them is read


@pytest.mark.parametrize("what, needs", [(ASK * 5, 5), (new_route(PLACE), 3), (new_route(WAYS), 8)], ids=["messages", "the parts of a route", "its ways"])
def test_what_the_kernel_does_not_let_it_read_to_the_end_is_refused(g, what, needs):
    """The kernel ends a loop after some eight million rounds. More than that is no honest request, and what stands behind it was not read."""
    assert send(g, INSIDE, what, rounds=needs) == 0 and {send(g, INSIDE, what, rounds=n) for n in range(needs)} == {-1}


def sets(g, who, level, number, network=1, its=True):
    machine, at = Machine(*who), Machine.PLACES
    common = STRUCTS["sock"]["__sk_common"] + STRUCTS["sock_common"]["skc_net"]
    machine.memory[at["sock"] + common:at["sock"] + common + 8] = at["net"].to_bytes(8, "little")
    machine.put("net", "net", "user_ns", at["other ns"])
    machine.put("other ns", "user_namespace", "level", network, 4)
    machine.put("socket", "socket", "sk", at["sock"] * its)
    return machine.run(guard(g, "options"), at["socket"], level, number)


@pytest.mark.parametrize("who, network, answer", [(INSIDE, 1, -errno.EPERM), (ROOT_INSIDE, 3, -errno.EPERM), (PLAYER, 1, -errno.EPERM), ((0, 1000, ~0 ^ NET_ADMIN), 1, -errno.EPERM), (ROOT, 1, 0), (INSIDE, 0, 0), (PLAYER, 0, 0), (ROOT, 0, 0)],
                         ids=["a program in its namespace", "root in a namespace", "a program with its child's socket", "without the right", "root in a container's network", "the PC's network", "the PC's network, outside", "root"])
def test_who_gives_a_socket_rules_for_ipsec_where(g, who, network, answer):
    """IP_IPSEC_POLICY, IP_XFRM_POLICY, IPV6_IPSEC_POLICY and IPV6_XFRM_POLICY, whatever stands in the upper half of the kernel's two numbers. Every other option of a socket goes on."""
    ours = {(0, 16), (0, 17), (41, 34), (41, 35)}
    assert {sets(g, who, level | upper << 32, number | upper << 32, network) for level, number in ours for upper in (0, 1)} == {answer}
    assert {sets(g, who, level, number, network) for level in (0, 1, 6, 17, 41, 270) for number in range(80) if (level, number) not in ours} == {0}
    assert sets(g, who, 0, 17, network, its=False) == 0                        # a socket with nothing behind it: the kernel has nothing to give a rule to


def asks_for(g, who, name, closed=None, unreadable=False):
    machine = Machine(*who)
    machine.unreadable = unreadable
    at = machine.PLACES["name"]
    machine.memory[at:at + 100] = b"\xFF" * 100                                  # what stands behind the name does not count
    machine.memory[at:at + len(name) + 1] = name.encode() + b"\0"
    return machine.run(guard(g, "modules", closed), at)


USUAL = ["net-pf-31", "net-pf-16-proto-12", "net-pf-16-proto-16-family-nl80211", "net-pf-16-proto-16-family-wireguard",
         *(f"rtnl-link-{kind}" for kind in ("veth", "bridge", "vlan", "macvlan", "macvtap", "ipvlan", "ipvtap", "vxlan", "wireguard", "dummy", "netkit"))]
RARE = ["net-pf-15", "net-pf-30", "net-pf-3", "net-pf-310", "net-pf-42", "net-pf-2-proto-132", "net-pf-2-proto-262-type-1", "net-pf-16-proto-8", "net-pf-16-proto-6", "net-pf-16-proto-1", "net-pf-16-proto-120", "net-pf-16-proto-20", "net-pf-16-proto-21", "net-pf-16-proto-4", "net-pf-16-proto-4-type-44", "net-pf-24-proto-0", "net-pf-16-proto-16-family-nl802154",
        "net-pf-16-proto-16-family-nl80211x", "net-pf-16-proto-16-family-tipc", "net-pf-", "net-pf-" + "9" * 48,
        "nfnetlink-subsys-3",
        *(f"rtnl-link-{kind}" for kind in ("sit", "ipip", "gre", "gretap", "ip6tnl", "ip6gre", "vti", "vrf", "xfrm", "geneve", "hsr", "team", "bond", "netdevsim", "vet", "veth0", "brid", "bridge_slave", "tun", "tunl", "vxcan", "vlan8021q", "wireguardx", "", "dumm"))]
ELSE = ["fs-tmpfs", "binfmt-464c", "snd-card-0", "char-major-10-229", "tcp_bbr", "nft-expr-1-masq", "nft-chain-2-nat", "ip_tables", "dm-crypt", "tcp-ulp-tls", "crypto-aes", "usb:v046DpC52B", "net-pd-31", "netdev-eth0", "rtnl-lin", "nfnetlink-subsys-10", "nfnetlink-subsys-1", "nfnetlink-subsys-2", "net-p", "n", "", "x-net-pf-3"]


@pytest.mark.parametrize("who, rare", [(PLAYER, -1), (INSIDE, -1), (ROOT_INSIDE, -1), ((0, 0, 0), -1), ((0, 1000, ~0 ^ NET_ADMIN ^ SYS_ADMIN), -1), (ROOT, 0), ((0, 999, NET_ADMIN), 0), ((0, 999, SYS_ADMIN), 0)],
                         ids=["a program", "in a namespace", "root in a namespace", "root without any right", "without the two rights", "root", "a service for the network", "a service with an older right"])
def test_only_the_usual_kinds_of_networks_come_for_a_program_without_root(g, who, rare):
    """The names are those that the kernel makes of what it was asked for: a socket of a family that it does not have (net-pf-FAMILY), one of netlink's parts, a kind of network device."""
    assert {name: asks_for(g, who, name) for name in USUAL + ELSE} == dict.fromkeys(USUAL + ELSE, 0)
    assert {name: asks_for(g, who, name) for name in RARE} == dict.fromkeys(RARE, rare)


def test_a_name_that_cannot_be_read_is_refused_to_programs_only(g):
    assert asks_for(g, PLAYER, "net-pf-31", unreadable=True) == -errno.EPERM and asks_for(g, ROOT, "net-pf-3", unreadable=True) == 0
    assert asks_for(g, PLAYER, "fs-" + "x" * 90) == 0 and asks_for(g, PLAYER, "net-pf-3" + "1" * 90) == -errno.EPERM      # longer than any that the kernel makes


def test_what_may_come_for_a_program(g):
    """The kernel's own spelling, compared with the base of 2026-12-21: modules.alias of 7.3.9-ogc1.1, and modules.builtin.modinfo for nfnetlink (net-pf-16-proto-12) and netkit, which are built in there.
    The lists of sockets that `ss` shows without an option (net-pf-16-proto-4-...) are built in too; those that are not would bring TIPC, SMC, SCTP or VM sockets along."""
    assert g.KINDS == ("net-pf-", "rtnl-link-", "nfnetlink-subsys-3") and list(g.COMMON) == USUAL
    assert all(name.startswith(g.KINDS) and len(name) < 56 for name in g.COMMON)


@pytest.mark.parametrize("name, arguments", [("perf", (0,)), ("sockets", (PACKET, 0, 0, 0)), ("sockets", (ALG, 0, 0, 0)), ("modules", (Machine.PLACES["name"],))])
def test_a_program_whose_rights_cannot_be_read_gets_nothing(g, name, arguments):
    machine = Machine(*ROOT)
    machine.put("task", "task_struct", "cred", 0)
    assert machine.run(guard(g, name), *arguments) in (-errno.EPERM, -errno.EACCES, -errno.EAFNOSUPPORT)


def test_a_message_that_cannot_be_read_is_refused(g):
    assert send(g, INSIDE, message(18)) == 0 and send(g, INSIDE, message(18), unreadable=True) == -errno.EPERM


def test_the_jumps_are_put_together_and_what_nothing_leads_to_is_left_out(g):
    code = g.assemble([(g.IF, 1, 0, "end", 5), "here", (g.SET, 0, 0, 0, -1), (g.IF_32, 2, 3, "here", 0xFFFFFFFF), "end", (g.EXIT, 0, 0, 0, 0)])
    assert [struct.unpack_from("<BBhi", code, i) for i in range(0, 32, 8)] == [(0x15, 1, 2, 5), (0xB7, 0, 0, -1), (0x16, 0x32, -2, -1), (0x95, 0, 0, 0)]
    code = g.assemble(["yes", (g.GO, 0, 0, "end", 0), "no", (g.SET, 0, 0, 0, -1), (g.IF, 0, 0, "yes", 0), "end", (g.EXIT, 0, 0, 0, 0), (g.SET, 0, 0, 0, 1)])
    assert [struct.unpack_from("<BBhi", code, i) for i in range(0, len(code), 8)] == [(0x05, 0, 0, 0), (0x95, 0, 0, 0)]


def test_every_choice_of_parts_makes_a_guard_without_a_dead_end(g):
    """The kernel refuses a guard with an instruction that nothing leads to, and one that runs over its end (found with lab/small-kernel-vm.py)."""
    for name, parts in ALL.items():
        for chosen in range(1, 1 << len(parts)):
            code = guard(g, name, {part for i, part in enumerate(sorted(parts)) if chosen >> i & 1})
            lines = [struct.unpack_from("<BBhi", code, i) for i in range(0, len(code), 8)]
            reached, ways = set(), [0]
            while ways:
                if (at := ways.pop()) not in reached:
                    reached.add(at)
                    op, offset = lines[at][0], lines[at][2]                     # (an at that is not there ends the test)
                    jumps = op & 7 in (5, 6) and op not in (0x85, 0x95)
                    ways += [at + 1 + offset] * jumps + [at + 1] * (op not in (0x05, 0x95))
            assert reached == set(range(len(lines))), (name, chosen)


MADE_UP = 1 << 20                                                                # above every number that an open file of this process can have: such a file must really be closed


def kernel(g, monkeypatch, tmp_path, blob=None, refuses=(), words="quiet tgos.mode=protected", active="lockdown,capability,yama,selinux,bpf,landlock"):
    """The program with stand-ins for the kernel's description, for bpf(2), and for /sys/fs/bpf and /etc/tgos."""
    calls = []
    (tmp_path / "pins").mkdir()
    (tmp_path / "etc").mkdir()
    (tmp_path / "vmlinux").write_bytes(btf() if blob is None else blob)
    (tmp_path / "cmdline").write_text(words + "\n")
    (tmp_path / "lsm").write_text(active)
    for name, value in (("BTF", "vmlinux"), ("PINS", "pins"), ("MAY", "etc"), ("CMDLINE", "cmdline"), ("ACTIVE", "lsm")):
        monkeypatch.setattr(g, name, tmp_path / value)
    monkeypatch.setattr(g.platform, "machine", lambda: "x86_64")
    place = lambda blob, offset: struct.unpack_from("<Q", blob, offset)[0]

    def bpf(command, attr):
        asked = {}
        if command == 5:
            count, level, size = struct.unpack_from("<I", attr, 4)[0], *struct.unpack_from("<II", attr, 24)
            asked = {"kind": attr[0], "code": ctypes.string_at(place(attr, 8), count * 8), "licence": ctypes.string_at(place(attr, 16)), "log": (level, size, bool(place(attr, 32))), "name": attr[48:64].rstrip(b"\0").decode(),
                     "attach": attr[68], "hook": struct.unpack_from("<I", attr, 108)[0], "length": len(attr)}
        elif command == 6:
            asked = {"path": ctypes.string_at(place(attr, 0)).decode(), "fd": struct.unpack_from("<I", attr, 8)[0], "length": len(attr)}
            assert not Path(asked["path"]).exists() and "." not in Path(asked["path"]).name      # the kernel puts nothing in a place that is taken, and takes no name with a dot
        else:
            asked = {"attr": attr}
        calls.append((command, asked))
        if command in refuses:
            if command == 5 and asked["log"][1]:
                ctypes.memmove(place(attr, 32), b"R1 is not what it should be\0", 28)
            raise OSError(errno.EPERM, "Operation not permitted")
        if command == 6:
            Path(asked["path"]).touch()
        return MADE_UP + command
    monkeypatch.setattr(g, "bpf", bpf)
    close = g.os.close
    monkeypatch.setattr(g.os, "close", lambda fd: calls.append(("close", fd)) if fd >= MADE_UP else close(fd))      # (os is everybody's here)
    return calls


PINS = sorted(f"tgos-guard-{name}" for name in ALL)
pins = lambda tmp_path: sorted(p.name for p in (tmp_path / "pins").iterdir())


def test_what_the_kernel_is_asked(g, monkeypatch, tmp_path, capsys):
    """The offsets are those of union bpf_attr in include/uapi/linux/bpf.h (v7.3.9)."""
    calls = kernel(g, monkeypatch, tmp_path)
    assert g.main() == 0
    said = capsys.readouterr()
    assert said.out.splitlines() == [f"tgos-kernel-guards: {name}: closed for programs without root: {', '.join(sorted(closes))}" for name, closes in ALL.items()] and not said.err
    assert len(calls) == 24 and pins(tmp_path) == PINS
    for i, name in enumerate(ALL):
        load, link, closed, pin = calls[4 * i:4 * i + 4]
        assert load == (5, {"kind": 29, "code": guard(g, name), "licence": b"Dual MIT/GPL", "log": (0, 0, False), "name": f"tgos_{name}", "attach": 27, "hook": FIRST_HOOK + 2 * i, "length": 112})
        assert link == (28, {"attr": struct.pack("<IIII", MADE_UP + 5, 0, 27, 0)}) and closed == ("close", MADE_UP + 5) and pin == (6, {"path": str(tmp_path / "pins" / f"tgos-guard-{name}") + "-new", "fd": MADE_UP + 28, "length": 16})


@pytest.mark.parametrize("words, firewall", [("tgos.mode=protected", True), ("quiet tgos.mode=protected rhgb", True), ("quiet", False), ("tgos.mode=general", False), ("xtgos.mode=protected", False), ("tgos.mode=protected2", False)])
def test_the_firewall_is_closed_in_protected_gaming_mode_only(g, monkeypatch, tmp_path, capsys, words, firewall):
    calls = kernel(g, monkeypatch, tmp_path, words=words)
    assert g.main() == 0 and ("firewall" in capsys.readouterr().out) == firewall
    assert calls[8][1]["code"] == guard(g, "sockets", ALL["sockets"] if firewall else ALL["sockets"] - {"firewall"})


@pytest.mark.parametrize("files, left, said", [
    ({"perf"}, set(PINS) - {"tgos-guard-perf"}, {"perf: left open, as /etc/tgos says", "binderfs: closed for programs without root: android-driver"}),
    ({"android-driver"}, set(PINS) - {"tgos-guard-binderfs"}, {"binderfs: left open, as /etc/tgos says"}),
    ({"network-tools"}, set(PINS) - {"tgos-guard-traffic", "tgos-guard-modules", "tgos-guard-options"}, {"traffic: left open, as /etc/tgos says", "modules: left open, as /etc/tgos says", "options: left open, as /etc/tgos says", "sockets: closed for programs without root: crypto-sockets, mptcp"}),
    ({"network-tools", "mptcp", "crypto-sockets"}, {"tgos-guard-binderfs", "tgos-guard-perf"}, {"sockets: left open, as /etc/tgos says"}),
    ({"use-perf", "PERF", ""}, set(PINS), {"perf: closed for programs without root: perf"}),
], ids=["perf", "Android's driver", "network tools", "all sockets", "words that mean nothing"])
def test_a_file_opens_a_part_again_at_the_next_start_of_the_service(g, monkeypatch, tmp_path, capsys, files, left, said):
    kernel(g, monkeypatch, tmp_path)
    assert g.main() == 0 and pins(tmp_path) == PINS
    capsys.readouterr()
    for name in files:
        (tmp_path / f"etc/programs-may-use-{name}").touch()
    assert g.main() == 0 and set(pins(tmp_path)) == left
    assert {f"tgos-kernel-guards: {line}" for line in said} <= set(capsys.readouterr().out.splitlines())


def test_a_second_run_has_a_guard_in_at_every_moment(g, monkeypatch, tmp_path):
    calls = kernel(g, monkeypatch, tmp_path)
    assert g.main() == 0
    there, known = [], g.bpf

    def look(command, attr):
        there.append((command, (tmp_path / "pins/tgos-guard-binderfs").exists()))
        return known(command, attr)
    monkeypatch.setattr(g, "bpf", look)
    assert g.main() == 0 and there[:3] == [(5, True), (28, True), (6, True)] and len(calls) == 48 and pins(tmp_path) == PINS


def test_the_call_itself(g, monkeypatch):
    """bpf(2) is number 321 on x86-64 (arch/x86/entry/syscalls/syscall_64.tbl). The kernel takes a longer description than it knows when the rest is zero, and a refusal must not pass for an answer."""
    seen = []

    class Libc:
        answer = 7

        def syscall(self, *a):
            seen.append((a[0], a[1], a[2].raw, a[3]))
            ctypes.set_errno(errno.EPERM)
            return self.answer
    monkeypatch.setattr(g, "libc", Libc())
    assert g.bpf(5, b"abc" * 37) == 7 and seen == [(321, 5, (b"abc" * 37).ljust(160, b"\0"), 160)]
    monkeypatch.setattr(Libc, "answer", -1)
    with pytest.raises(PermissionError):
        g.bpf(28, bytes(16))


def test_the_names_that_only_a_real_kernel_knows(g):
    assert {name: (hook, arguments, closes) for name, (hook, arguments, _, closes) in g.GUARDS.items()} == {name: (hook, HOOKS[hook], ALL[name]) for name, hook in zip(ALL, HOOKS)}
    assert [str(p) for p in (g.BTF, g.PINS, g.MAY, g.CMDLINE, g.ACTIVE)] == ["/sys/kernel/btf/vmlinux", "/sys/fs/bpf", "/etc/tgos", "/proc/cmdline", "/sys/kernel/security/lsm"]
    assert all(len(f"tgos_{name}") < 16 for name in g.GUARDS)                  # BPF_OBJ_NAME_LEN


def without(kind, member):
    return btf(structs=STRUCTS | {kind: {m: at for m, at in STRUCTS[kind].items() if m != member}})


@pytest.mark.parametrize("change, left, says", [
    ({"refuses": (5,)}, [], "every program still reaches crypto-sockets, firewall, mptcp, network-tools: PermissionError: [Errno 1] Operation not permitted; the kernel says: R1 is not what it should be"),
    ({"refuses": (28,)}, [], "every program still reaches perf: PermissionError"), ({"refuses": (6,)}, [], "every program still reaches perf: PermissionError"),
    ({"blob": btf(magic=0x9FEB)}, [], "no guard is in, and every program reaches what they would close: ValueError: the kernel's type information is not of the kind"), ({"blob": b"short"}, [], "no guard is in"),
    ({"active": "lockdown,capability,yama,selinux"}, [], "no guard is in, and every program reaches what they would close: ValueError: the kernel was started without its part bpf, by the option lsm= (active: lockdown,capability,yama,selinux)"),
    ({"active": "lockdown,xbpf"}, [], "no guard is in"),
    ({"blob": btf(hooks={h: n for h, n in HOOKS.items() if h != "perf_event_open"})}, [p for p in PINS if "perf" not in p], "perf: every program still reaches perf: KeyError"),
    ({"blob": btf(hooks=HOOKS | {"perf_event_open": 2})}, [p for p in PINS if "perf" not in p], "perf: every program still reaches perf: ValueError: this kernel asks"),
    ({"blob": without("super_block", "s_magic")}, PINS[1:], "binderfs: every program still reaches android-driver: KeyError: 's_magic'"),
    ({"blob": btf(hooks={h: n for h, n in HOOKS.items() if h != "kernel_module_request"})}, [p for p in PINS if "modules" not in p], "modules: every program still reaches network-tools: KeyError"),
    ({"blob": without("socket", "sk")}, [p for p in PINS if "options" not in p], "options: every program still reaches network-tools: KeyError: 'sk'"),
    ({"blob": without("sk_buff", "data")}, PINS[:-1], "traffic: every program still reaches network-tools: KeyError: 'data'"),
], ids=["the kernel refuses the guards", "to put them in", "to keep them", "another byte order", "no description", "lsm= without bpf", "a name that only ends in it", "no such hook", "a hook with other arguments", "no such member", "no such last hook", "no such member of a socket", "no such member of the last structure"])
def test_when_it_does_not_work_it_says_so_and_the_others_go_in(g, monkeypatch, tmp_path, capsys, change, left, says):
    kernel(g, monkeypatch, tmp_path, **change)
    assert g.main() == 1
    said = capsys.readouterr().err
    assert said.startswith("tgos-kernel-guards: ") and says in said and pins(tmp_path) == left


@pytest.mark.parametrize("step", [5, 28, 6], ids=["the check", "putting it in", "the file"])
def test_a_guard_that_the_kernel_refuses_leaves_the_old_one_in(g, monkeypatch, tmp_path, capsys, step):
    kernel(g, monkeypatch, tmp_path)
    assert g.main() == 0
    known = g.bpf

    def refuse(command, attr):
        if command == step:
            raise OSError(errno.EINVAL, "Invalid argument")
        return known(command, attr)
    monkeypatch.setattr(g, "bpf", refuse)
    assert g.main() == 1 and pins(tmp_path) == PINS
    assert capsys.readouterr().err.count(": the guard from before stays as it was: OSError: ") == len(ALL)


def test_a_half_done_run_leaves_nothing_behind_for_good(g, monkeypatch, tmp_path):
    """A program that was ended between its two steps leaves a guard with the other name: the next run takes it out, so that the owner's file opens the part again."""
    kernel(g, monkeypatch, tmp_path)
    (tmp_path / "pins/tgos-guard-perf-new").touch()
    assert g.main() == 0 and pins(tmp_path) == PINS
    (tmp_path / "pins/tgos-guard-perf-new").touch()
    (tmp_path / "etc/programs-may-use-perf").touch()
    assert g.main() == 0 and pins(tmp_path) == sorted(set(PINS) - {"tgos-guard-perf"})


def test_a_second_program_waits_for_the_first(g, monkeypatch, tmp_path):
    kernel(g, monkeypatch, tmp_path)
    asked = []
    monkeypatch.setattr(g.fcntl, "flock", lambda fd, how: asked.append((os.readlink(f"/proc/self/fd/{fd}"), how)))
    assert g.main() == 0 and asked == [(str(tmp_path / "pins"), g.fcntl.LOCK_EX)]


def test_another_machine_is_left_alone(g, monkeypatch, tmp_path, capsys):
    calls = kernel(g, monkeypatch, tmp_path)
    monkeypatch.setattr(g.platform, "machine", lambda: "aarch64")
    assert g.main() == 1 and not calls and "x86-64" in capsys.readouterr().err


def test_the_program_says_how_to_open_each_part(g):
    """What /etc/tgos/programs-may-use-NAME opens stands in the program's own text, and nowhere under another name."""
    parts = set().union(*ALL.values()) - {"firewall"}
    assert {line.split()[0] for line in g.__doc__.splitlines() if re.match(r"    [a-z]+(-[a-z]+)*   ", line)} == parts


def test_the_unit():
    unit = UNIT.read_text()
    assert [line for line in unit.splitlines() if line and not line.startswith("#")] == [
        "[Unit]", "Description=TGOS: keep programs away from parts of the kernel that no game needs", "Documentation=file:///usr/share/doc/tgos/image-README.md", "RequiresMountsFor=/sys/fs/bpf",
        "Before=systemd-logind.service systemd-user-sessions.service",          # logind starts what lingering accounts have, before any login
        "[Service]", "Type=oneshot", "RemainAfterExit=yes", "ExecStart=/usr/libexec/tgos/tgos-kernel-guards", "TimeoutStartSec=30",
        "CapabilityBoundingSet=CAP_BPF CAP_PERFMON CAP_SYS_ADMIN", "ProtectHome=yes", "PrivateNetwork=yes", "PrivateTmp=yes"]
    assert set(re.findall(r"[\w-]+\.service", unit.split("[Unit]")[0])) == {UNIT.name}, "its help names itself"


GOOD = """CONFIG_BPF_LSM=y
CONFIG_DEBUG_INFO_BTF=y
CONFIG_LSM="lockdown,yama,integrity,selinux,bpf,landlock"
"""


@pytest.mark.parametrize("change, stops", [
    (("", ""), False), (("BPF_LSM=y", "BPF_LSM=n"), True), (("CONFIG_DEBUG_INFO_BTF=y", "# CONFIG_DEBUG_INFO_BTF is not set"), True), ((",bpf,landlock", ",landlock"), True), ((",bpf,", ",bpfilter,"), True),
    (("integrity,selinux,bpf,landlock", "selinux,bpf"), False), (('"lockdown,yama,integrity,selinux,bpf,landlock"', '"bpf"'), False),
    ((GOOD, ""), True),
], ids=["as Fedora has it", "no BPF LSM", "no description of the types", "bpf not among the LSMs", "a name that begins alike", "bpf as the last", "bpf alone", "none of it"])
def test_the_build_stops_at_a_kernel_that_cannot_have_the_guards(tmp_path, change, stops):
    build = (REPO / "image/build/build.sh").read_text()
    step = re.search(r"^for c in /usr/lib/modules/\*/config; do\n  grep -qx 'CONFIG_BPF_LSM=y'.*?^done$", build, re.M | re.S)[0]
    config = tmp_path / "usr/lib/modules/7.3.9-1/config"
    config.parent.mkdir(parents=True)
    config.write_text(GOOD.replace(*change) if change[0] else GOOD)
    p = subprocess.run(["bash", "-euo", "pipefail", "-c", step.replace("/usr/lib/modules/", f"{tmp_path}/usr/lib/modules/")], capture_output=True, text=True, timeout=30)
    assert (p.returncode, "tgos-kernel-guards cannot work with this kernel" in p.stderr) == ((1, True) if stops else (0, False)), p


def test_the_build_starts_it():
    build = (REPO / "image/build/build.sh").read_text()
    assert " tgos-kernel-guards.service " in re.search(r"^for u in .*tgos-bootentries.service.*$", build, re.M)[0]
    assert PROGRAM.stat().st_mode & 0o111 and "/usr/libexec/tgos/tgos-kernel-guards" in build


def small_vm():
    spec = importlib.util.spec_from_file_location("small_kernel_vm", REPO / "lab/small-kernel-vm.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def said_by_a_small_vm(m, mode, change=None):
    """What a VM says in which everything is as it should be, but for CHANGE: {(step, who, what): answer}."""
    bpf, out = "lsm=" not in m.MODES[mode], "Booting\n"
    for step in m.STEPS:
        for who in m.WHO if step in m.STEPS[:2] else m.WHO[:2]:
            for what in m.EXPECTED:
                if (right := m.expected(step if bpf else "before", who, what, "protected" in m.MODES[mode])) is not None:
                    out += f"{step} {who}: {what}: {(change or {}).get((step, who, what), right)}\n"
    end = "exit 0 files tgos-guard-perf\n" if bpf else "tgos-kernel-guards: no guard is in, and every program reaches what they would close: ValueError: the kernel was started without its part bpf, by\nexit 1 files \n"
    return out + end * 5 + "THE END\n"


@pytest.mark.parametrize("mode", ["Protected Gaming Mode", "General Mode", "Protected Gaming Mode without BPF"])
def test_the_small_vm_is_judged_by_what_it_says(mode):
    """lab/small-kernel-vm.py: a healthy VM passes; one wrong or missing answer, a program that ended otherwise, or a VM that stopped halfway does not."""
    m = small_vm()
    words, healthy = m.MODES[mode], said_by_a_small_vm(m, mode)
    assert m.judge(healthy, words) == []
    assert m.judge(healthy.replace("THE END\n", ""), words) == ["the VM did not come to its end"]
    assert len(m.judge(healthy.replace("exit 0" if "lsm=" not in words else "exit 1", "exit 2", 1), words)) == 1
    lines = healthy.splitlines(True)
    for at in range(1, len(lines) - 11, 37):
        assert len(m.judge("".join(lines[:at] + lines[at + 1:]), words)) == 1, lines[at]
    for step in m.STEPS:
        assert len(m.judge(said_by_a_small_vm(m, mode, {(step, "namespace", "the firewall"): "odd"}), words)) == 1


def test_the_small_vms_two_modes_differ_where_the_guards_do():
    m = small_vm()
    assert m.MODES["Protected Gaming Mode"].split()[0] == m.MODES["Protected Gaming Mode without BPF"].split()[0] == "tgos.mode=protected" and "tgos.mode" not in m.MODES["General Mode"]
    assert m.expected("after", "namespace", "the firewall", True) == "EPERM" and m.expected("after", "namespace", "the firewall", False) == "yes"
    assert m.expected("half", "namespace", "the firewall", True) == "yes" and m.expected("half", "program", "multipath TCP", True) == "EPROTONOSUPPORT"
    assert "lsm=" in m.MODES["Protected Gaming Mode without BPF"] and "bpf" not in m.MODES["Protected Gaming Mode without BPF"].lower()


@pytest.mark.parametrize("own, small", [(False, True), (True, True), (True, False)], ids=["a program", "in a namespace", "on a whole PC"])
def test_the_questions_ask_for_what_they_name(own, small, monkeypatch, capsys):
    """lab/guest/kernel-doors.py with a stand-in for the kernel that counts: each question of the list reaches the kernel once at least, and `own` makes the namespaces first."""
    spec = importlib.util.spec_from_file_location("kernel_doors", REPO / "lab/guest/kernel-doors.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    asked, names = [], []

    class Libc:
        def __getattr__(self, name):
            return lambda *a: asked.append((name, a[0])) or 1
    monkeypatch.setattr(m, "libc", Libc())
    monkeypatch.setattr(m.os, "close", lambda fd: None)
    monkeypatch.setattr(m.os, "getuid", lambda: 1000)
    monkeypatch.setattr(m.os, "makedirs", lambda *a, **k: None)
    monkeypatch.setattr(m, "own_namespaces", lambda: asked.append("own"))
    monkeypatch.setattr(m, "route", lambda *a, **k: "told")
    monkeypatch.setattr(m, "with_a_childs_socket", lambda f, *a: f(None))
    monkeypatch.setattr(m, "multipath_address", lambda: "done")
    monkeypatch.setattr(m, "packets_for_a_program", lambda: "done")
    monkeypatch.setattr(m, "module", lambda name, ask: names.append(name) or "its module is looked for")
    monkeypatch.setattr(m.sys, "argv", ["kernel-doors.py", "after program"] + ["own"] * own)
    monkeypatch.setattr(m.os.path, "exists", lambda path: small and path == "/asked/trace")
    assert m.main() == 0
    said, vm = small_vm().answers("\n" + capsys.readouterr().out), small_vm()
    assert {what for _, what in said} == {what for what, row in (vm.EXPECTED if small else vm.ON_A_PC).items() if row[int(own)] is not None}
    assert (asked[0] == "own") == own and ("syscall", 298) in asked and sum(a[0] == "socket" for a in asked if a != "own") == 15
    assert names == ["rtnl-link-sit", "rtnl-link-gretap", "rtnl-link-veth", "rtnl-link-bridge", "rtnl-link-brid", "net-pf-42", "net-pf-16-proto-8", "net-pf-31", "nfnetlink-subsys-3"] * small
