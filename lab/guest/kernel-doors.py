#!/usr/bin/python3
"""What a program gets from the parts of the kernel that tgos-kernel-guards closes (KI-268, KI-313): it asks for each once and prints `NAME: WHAT: ANSWER`. It opens and closes, and changes
traffic control only in a network of its own; it never uses what it got. For a VM.

    kernel-doors.py NAME [own]      as whoever starts it; `own`: in a user namespace and a network of its own, where it is the administrator
"""
import ctypes
import errno
import os
import socket
import struct
import sys

libc = ctypes.CDLL(None, use_errno=True)
UNIX, INET, INET6, NETLINK, PACKET, ALG, XDP = 1, 2, 10, 16, 17, 38, 44


def call(answer: int) -> int:
    if answer < 0:
        raise OSError(ctypes.get_errno(), "")
    return answer


def own_namespaces():
    user, group = os.getuid(), os.getgid()
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET | os.CLONE_NEWNS)
    for name, text in (("setgroups", "deny"), ("uid_map", f"0 {user} 1"), ("gid_map", f"0 {group} 1")):
        with open(f"/proc/self/{name}", "w") as f:
            f.write(text)


def perf():
    """How long this program itself runs, without the kernel's part: what kernel.perf_event_paranoid=2 lets everybody measure (struct perf_event_attr: kind 1, clock of the task)."""
    attr = ctypes.create_string_buffer(struct.pack("<IIQQQQQ", 1, 128, 1, 0, 0, 0, 1 | 1 << 5 | 1 << 6).ljust(128, b"\0"), 128)
    os.close(call(libc.syscall(298, attr, 0, -1, -1, 0)))


def a_socket(family, kind, protocol):
    os.close(call(libc.socket(family, kind, protocol)))


def option(level, number, value=None, over=None):
    """setsockopt(2) of a UDP socket. Without a value the options of IPsec only take a rule away, and there is none; the kernel asks for the right first."""
    s = over or socket.socket(INET6 if level == 41 else INET, socket.SOCK_DGRAM)
    with s:
        call(libc.setsockopt(s.fileno(), level, number, value, len(value or b"")))


def message(kind, body, flags=5):
    return struct.pack("<IHHII", 16 + len(body), kind, flags, 1, 0) + body


def attribute(kind, value):
    return struct.pack("<HH", 4 + len(value), kind) + value + bytes(-len(value) % 4)


def tc(kind, body=b"", flags=0x405, handle=0):
    return message(kind, struct.pack("<BxHiIII", 0, 0, 1, handle, 0xFFFFFFFF if handle else 0, 0x08000300 if kind == 44 else 0) + body, flags)


LINK = message(18, struct.pack("<BxHiII", 0, 0, 1, 0, 0))                      # RTM_GETLINK of the first interface
LINK_UP = message(16, struct.pack("<BxHiII", 0, 0, 1, 1, 1))                   # what bwrap does for a program without a network
QUEUE = attribute(1, b"pfifo_fast\0")
ODD = message(18, struct.pack("<BxHiII", 0, 0, 1, 0, 0) + attribute(29, bytes(4)) + b"\0") + bytes(3)      # a question whose length is no multiple of four
PLACE = attribute(1, bytes((10, 99, 0, 0))) + attribute(4, struct.pack("<I", 1))      # a route to 10.99.0.0 by the first interface


def new_route(more=b"", kind=24, flags=0x505):
    """RTM_NEWROUTE; MORE stands before what an ordinary route needs. 25 takes such a route away (RTM_DELROUTE)."""
    return message(kind, struct.pack("<BBBBBBBBI", 2, 16, 0, 0, 254, 3, 253, 1, 0) + more + PLACE, flags)


def in_others(kind, inside):
    """A route that puts each packet into another one (RTA_ENCAP_TYPE, RTA_ENCAP). Kind 200 is one that no kernel knows: it says EINVAL, which is enough to see that it was read, and loads nothing."""
    return attribute(21, struct.pack("<H", kind)) + attribute(22, inside)


def way(more=b""):
    """struct rtnexthop, one of a route's several ways: by the first interface."""
    return struct.pack("<HBBI", 8 + len(more), 0, 0, 1) + more


NEXT_HOP = message(104, struct.pack("<BBBBI", 2, 0, 0, 0, 0) + attribute(1, struct.pack("<I", 7)) + attribute(4, b""), 0x505)      # RTM_NEWNEXTHOP: number 7, which throws everything away
NOTHING = struct.pack("<IHHII", 16, 1, 1, 1, 0)                                # NLMSG_NOOP: the kernel reads it and says nothing


def route(*messages, over=None):
    """Send messages to the kernel's network administration in one piece: the kind of its first answer, or its error."""
    with over or socket.socket(NETLINK, socket.SOCK_RAW, 0) as s:
        s.settimeout(5)
        s.sendto(b"".join(messages), (0, 0))
        answer = s.recv(1 << 16)
    kind, = struct.unpack_from("<H", answer, 4)
    error = -struct.unpack_from("<i", answer, 16)[0] if kind == 2 else 0
    return f"the kernel says {errno.errorcode[error]}" if error else "done" if kind == 2 else "told"


def multipath_address():
    """What `ip mptcp endpoint add 127.0.0.1 port 4444 signal` asks for: the kernel then opens a multipath listener itself."""
    with socket.socket(NETLINK, socket.SOCK_RAW, 16) as s:                     # NETLINK_GENERIC
        s.settimeout(5)
        s.sendto(message(16, struct.pack("<BxH", 3, 0) + attribute(2, b"mptcp_pm\0"), 1), (0, 0))      # CTRL_CMD_GETFAMILY: the number of this kind of message
        answer = s.recv(1 << 16)
        kind = struct.unpack_from("<H", answer, answer.index(struct.pack("<HH", 6, 1), 20) + 4)[0]
        address = attribute(1, struct.pack("<H", 2)) + attribute(3, bytes((127, 0, 0, 1))) + attribute(5, struct.pack("<H", 4444)) + attribute(6, struct.pack("<I", 1))
        return route(message(kind, struct.pack("<BxH", 1, 0) + attribute(0x8001, address)), over=s)


def module(name, ask):
    """Whether the kernel looked for this module when it was asked for something. It writes the name down after its guards have agreed (the tracepoint module_request)."""
    names = lambda: [line.split("module_request: ")[1].split()[0] for line in open("/asked/trace") if "module_request: " in line]
    before = len(names())
    try:
        answer = ask()
    except OSError:
        answer = None
    return "its module is looked for" if name in names()[before:] else answer if answer == "the kernel says EPERM" else "its module is not looked for"


def new_device(kind):
    """`ip link add type KIND`"""
    return module(f"rtnl-link-{kind}", lambda: route(message(16, struct.pack("<BxHiII", 0, 0, 0, 0, 0) + attribute(18, attribute(1, kind.encode())), 0x605)))


def its_module():
    """NFNL_MSG_BATCH_BEGIN for the same part of the firewall: the kernel looks for its module before it says that it takes no such list."""
    with socket.socket(NETLINK, socket.SOCK_RAW, 12) as s:
        return route(message(16, struct.pack(">BBH", 0, 0, 3)), over=s)


def packets_for_a_program():
    """NFQNL_MSG_CONFIG with NFQNL_CFG_CMD_BIND: make a queue to which the firewall can hand packets."""
    with socket.socket(NETLINK, socket.SOCK_RAW, 12) as s:
        return route(message(3 << 8 | 2, struct.pack(">BBH", 0, 0, 7) + attribute(1, struct.pack(">BxH", 1, 2))), over=s)


def mount(kind):
    os.makedirs("/tmp/kernel-doors", exist_ok=True)
    call(libc.mount(b"none", b"/tmp/kernel-doors", kind, 0, None))
    call(libc.umount(b"/tmp/kernel-doors"))


def with_a_childs_socket(f, family=NETLINK, kind=socket.SOCK_RAW):
    """A child makes a user namespace and a network in it, and hands a socket of that network out. The program that started it owns the namespace, so the kernel takes it for its administrator."""
    here, there = socket.socketpair()
    if not (child := os.fork()):
        os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET)
        its = socket.socket(family, kind, 0)
        socket.send_fds(there, [b"x"], [its.fileno()])
        here.close()
        there.recv(1)
        os._exit(0)
    there.close()
    try:
        return f(socket.socket(fileno=socket.recv_fds(here, 1, 1)[1][0]))
    finally:
        here.close()
        os.waitpid(child, 0)


def main() -> int:
    name, own = sys.argv[1], "own" in sys.argv[2:]
    if own:
        own_namespaces()
    asks = [("performance counters", perf)]
    for what, *numbers in (("packets by hand", PACKET, 3, 0), ("packets by hand, the old way", INET, 10, 0), ("packets by hand, XDP", XDP, 3, 0), ("the kernel's encryption", ALG, 5, 0),
                           ("multipath TCP", INET, 1, 262), ("multipath TCP, IPv6", INET6, 1, 262), ("the firewall", NETLINK, 3, 12), ("TCP", INET, 1, 0), ("TCP, IPv6", INET6, 1, 6), ("UDP", INET, 2, 0),
                           ("a local socket", UNIX, 1, 0), ("encryption between networks", NETLINK, 3, 6), ("the network's administration", NETLINK, 3, 0), ("the list of sockets", NETLINK, 3, 4), ("news of devices", NETLINK, 3, 15)):
        asks.append((what, lambda numbers=numbers: a_socket(*numbers)))
    asks += [("a question about the network", lambda: route(LINK)), ("the network's own loop switched on", lambda: route(LINK_UP)), ("100 messages at once", lambda: route(*[NOTHING] * 100, LINK)),
             ("a question about traffic control", lambda: route(tc(38, flags=0x301))), ("traffic control: a queue", lambda: route(tc(36, QUEUE, handle=0x10000))),
             ("traffic control: a queue behind three questions", lambda: route(LINK, LINK, LINK, tc(36, QUEUE, handle=0x20000))),
             ("traffic control: a queue behind an odd length", lambda: route(ODD, tc(36, QUEUE, handle=0x30000))), ("traffic control: a queue behind 200 messages", lambda: route(LINK, *[NOTHING] * 200, tc(36, QUEUE, handle=0x40000))),
             ("an ordinary route", lambda: route(new_route())), ("a route into other packets", lambda: route(new_route(in_others(200, b"")))),
             ("a route into other packets, segments", lambda: route(new_route(in_others(5, attribute(1, bytes(4)))))), ("a route into other packets, behind three questions", lambda: route(LINK, LINK, LINK, new_route(in_others(200, b"")))),
             ("a route into other packets, the last of 30 parts", lambda: route(new_route(attribute(8, b"") * 30 + in_others(200, b"")))), ("a route into other packets, as the second of two ways", lambda: route(new_route(attribute(9, way() + way(in_others(200, b"")))))),
             ("a route into other packets, taken away", lambda: route(new_route(in_others(200, b""), 25, 5))), ("a route with several ways", lambda: route(new_route(attribute(9, way() + way())))),
             ("a route with several ways, taken away", lambda: route(new_route(attribute(9, way() + way()), 25, 5))),
             ("IPsec for one socket", lambda: option(0, 17)), ("IPsec for one socket, the old way", lambda: option(0, 16)), ("IPsec for one socket, IPv6", lambda: option(41, 35)),
             ("IPsec for one socket, IPv6, the old way", lambda: option(41, 34)), ("an ordinary option", lambda: option(0, 1, bytes(4))), ("an ordinary option, IPv6", lambda: option(41, 16, bytes((1, 0, 0, 0)))),
             ("a way for many routes", lambda: route(NEXT_HOP)), ("packets for a program", packets_for_a_program),
             ("traffic control: a filter", lambda: route(tc(44, attribute(1, b"basic\0")))), ("traffic control: a chain", lambda: route(tc(100)))]
    if os.path.exists("/asked/trace"):                                         # only in lab/small-kernel-vm.py, where no module exists: on a PC the answer depends on what is loaded already
        asks += [("a tunnel", lambda: new_device("sit")), ("a tunnel, another kind", lambda: new_device("gretap")), ("a pair of cables", lambda: new_device("veth")), ("a bridge", lambda: new_device("bridge")),
                 ("a kind of device that nobody knows", lambda: new_device("brid")), ("a rare kind of network", lambda: module("net-pf-42", lambda: a_socket(42, 2, 0))),
                 ("disks over the network", lambda: module("net-pf-16-proto-8", lambda: a_socket(NETLINK, 3, 8))), ("Bluetooth", lambda: module("net-pf-31", lambda: a_socket(31, 3, 0))),
                 ("packets for a program: the kernel's part for them", lambda: module("nfnetlink-subsys-3", its_module))]
    if own or os.getuid() == 0:
        asks += [("a file system in memory", lambda: mount(b"tmpfs")), ("Android's driver", lambda: mount(b"binder"))]
    if own:
        asks += [("multipath TCP: an address with a port", multipath_address)]
    else:
        asks += [("a child's network: a question", lambda: with_a_childs_socket(lambda s: route(LINK, over=s))),
                 ("a child's network: a queue", lambda: with_a_childs_socket(lambda s: route(tc(36, QUEUE, handle=0x10000), over=s))),
                 ("a child's network: IPsec for one socket", lambda: with_a_childs_socket(lambda s: option(0, 17, over=s), INET, socket.SOCK_DGRAM))]
    for what, ask in asks:
        try:
            answer = ask() or "yes"
        except OSError as e:
            answer = errno.errorcode.get(e.errno, str(e))
        print(f"{name}: {what}: {answer}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
