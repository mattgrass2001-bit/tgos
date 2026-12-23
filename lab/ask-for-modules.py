# Ask the kernel, without root, for everything that its own list of modules (modules.alias) says a program may ask for by itself, and say which modules came.
# Only the asking counts: the requests are too short to set anything up, and the network, user and mount namespace are the program's own.
import collections, ctypes, errno, itertools, os, re, socket, struct, sys

def modules():
    with open("/proc/modules") as f:
        return {line.split()[0] for line in f}

def attr(kind, data):
    return struct.pack("=HH", 4 + len(data), kind) + data + b"\0" * (-len(data) % 4)

def netlink(protocol, kind, flags, body):
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, protocol) as s:
        s.settimeout(20)                                             # the kernel answers after modprobe has ended
        s.sendto(struct.pack("=IHHII", 16 + len(body), kind, 1 | 4 | flags, 1, 0) + body, (0, 0))
        got = s.recv(65536)
        if struct.unpack_from("=H", got, 4)[0] == 2:                 # NLMSG_ERROR: 0 is an acknowledgement
            code = -struct.unpack_from("=i", got, 16)[0]
            if code:
                raise OSError(code, os.strerror(code))

def nftables(kind, body, family=2, chain=False):                      # nftables: a table and, for a rule, a chain in it, and then this message
    def message(kind, flags, body, family=family, subsystem=10):
        return struct.pack("=IHHIIBBH", 20 + len(body), subsystem << 8 | kind if subsystem else kind, 1 | flags, 1, 0, family, 0, 0 if subsystem else 10 << 8) + body
    lab = attr(1, text("lab"))
    first = message(16, 0, b"", 0, 0) + message(0, 0x400, lab) + (message(3, 0x400, lab + attr(3, text("lab"))) if chain else b"")
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 12) as s:
        s.settimeout(20)
        s.sendto(first + message(kind, 0x404, lab + body) + message(17, 0, b"", 0, 0), (0, 0))
        code = -struct.unpack_from("=i", s.recv(65536), 16)[0]
        if code:
            raise OSError(code, os.strerror(code))

number = lambda n: struct.pack(">I", n)
def nf_table_object(kind, data=b"\0\0\0\0"):                         # an object of this kind, under a new name each time
    nftables(18, attr(2, text(f"lab{next(handle)}")) + attr(3, number(int(kind))) + attr(4 | 0x8000, data))

def nf_helper(name):                                                 # an object that names a "ct helper"
    nf_table_object(3, attr(1, text(name)) + attr(2, struct.pack(">H", 2)) + attr(3, b"\x11"))

def nf_rule(name, family=1, data=b""):                               # a rule with this expression
    nftables(6, attr(2, text("lab")) + attr(4 | 0x8000, attr(1 | 0x8000, attr(1, text(name)[:-1]) + (data and attr(2 | 0x8000, data)))), int(family), True)

def xtables(family, name):                                           # does the kernel know this match (0) or target (1) of iptables? The question alone loads its module
    error = []
    for target in (0, 1):
        try:
            netlink(12, 11 << 8, 0, struct.pack("=BBH", family, 0, 0) + attr(1, text(name)) + attr(2, number(0)) + attr(3, number(target)))
        except OSError as e:
            error.append(e)
    if len(error) == 2:
        raise error[0]

def text(s):
    return s.encode() + b"\0"

def known(family):                                                   # is there anything in the kernel that makes sockets of this family?
    try:
        open_socket(family, 0, ANY)
    except OSError as e:
        return e.errno != errno.EAFNOSUPPORT
    return True

def open_socket(family, protocol, kinds):
    error = None
    for kind in kinds:
        try:
            socket.socket(family, kind, protocol).close()
            return
        except OSError as e:
            error = e
    raise error

def kernel_tcp(name):
    with socket.create_server(("127.0.0.1", 0)) as s, socket.create_connection(s.getsockname()) as c:
        c.setsockopt(socket.IPPROTO_TCP, 31, name.encode())          # TCP_ULP

libc = ctypes.CDLL(None, use_errno=True)
def mount(kind):
    if libc.mount(b"none", b"/mnt", kind.encode(), 0, None):
        raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
    libc.umount2(b"/mnt", 2)

TC = struct.pack("=BxxxiIII", 0, 1, 0x10000, 0xFFFFFFFF, 0)          # struct tcmsg: the loopback device, handle 1:, its root
handle = itertools.count(2)

def new_filter(name, options=b"", number=0):                         # a new preference each time: the kernel asks for nothing when another kind of filter has the place
    netlink(0, 44, 0x600, struct.pack("=BxxxiIII", 0, 1, number, 0x10000, next(handle) << 16 | 8) + attr(1, text(name)) + options)

def queue(name):                                                     # a new handle each time: the kernel then makes a new queue in place of the one before
    netlink(0, 36, 0x500, struct.pack("=BxxxiIII", 0, 1, next(handle) << 16, 0xFFFFFFFF, 0) + attr(1, text(name)))

def action(name):                                                    # an action alone is for the PC's own root; as part of a filter anybody may ask for it
    new_filter("matchall", attr(2, attr(2, attr(1, attr(1, text(name))))))

def match(kind):                                                     # an extended match, in a filter of the kind cgroup, which is part of the kernel
    tree = attr(1, struct.pack("=HH", 1, 0)) + attr(2, attr(1, struct.pack("=HHHH", 0, int(kind), 0, 0)))
    new_filter("cgroup", attr(2, attr(3, tree)), 1)

def route(encapsulation):                                            # a route that wraps its packets
    kind = {"MPLS": 1, "ILA": 3}[encapsulation]
    netlink(0, 24, 0x600, struct.pack("=BBBBBBBBI", 2, 32, 0, 0, 254, 4, 0, 1, 0) + attr(1, bytes((192, 0, 2, 1))) + attr(4, struct.pack("=i", 1)) + attr(21, struct.pack("=H", kind)) + attr(22, b""))

def ipsec(family, protocol, more=b""):                               # an IPsec connection from the PC to itself. 50 is ESP, 51 AH, 108 IPComp
    here = socket.inet_pton(int(family), "127.0.0.1" if family == "2" else "::1").ljust(16, b"\0")
    algorithm = lambda kind, name, key: attr(kind, text(name).ljust(64, b"\0") + struct.pack("=I", 8 * len(key)) + key)
    signed = algorithm(1, "hmac(sha256)", bytes(32))
    parts = {"50": algorithm(2, "ecb(cipher_null)", b"") + signed, "51": signed, "108": algorithm(3, "deflate", b"")}
    netlink(6, 16, 0x600, bytes(56) + here + struct.pack(">IBxxx", 0x1000 + next(handle), int(protocol)) + here + b"\xff" * 32 + bytes(32 + 32 + 12)
            + struct.pack("=IIHBBBxxxxxxx", 0, 0, int(family), 0, 0, 0) + parts.get(protocol, b"") + more)

ANY = (1, 2, 3, 5)                                                   # stream, datagram, raw, packets in order
ASK = {                                                              # how a program asks for an alias. The first pattern that fits is used
    r"net-pf-16-proto-4-type-(\d+)": lambda f: netlink(4, 20, 0x300, struct.pack("=BB62x", int(f), 0)),
    r"net-pf-16-proto-4-type-(\d+)-(\d+)": lambda f, p: netlink(4, 20, 0x300, struct.pack("=BBBxI48x", int(f), int(p), 0, 0xFFFFFFFF)),
    r"net-pf-16-proto-16-family-(.+)": lambda n: netlink(16, 16, 0, struct.pack("=BBxx", 3, 1) + attr(2, text(n))),
    r"net-pf-(\d+)-proto-(\d+)-type-(\d+)": lambda f, p, t: open_socket(int(f), int(p), (int(t),)),
    r"net-pf-(\d+)-proto-(\d+)": lambda f, p: open_socket(int(f), int(p), ANY),
    r"net-pf-(\d+)": lambda f: open_socket(int(f), 0, ANY),
    r"can-proto-(\d+)": lambda p: open_socket(29, int(p), ANY),
    r"rtnl-link-(.+)": lambda n: netlink(0, 16, 0x600, struct.pack("=BxHiII", 0, 0, 0, 0, 0) + attr(3, text(f"lab{next(handle)}")) + attr(18, attr(1, text(n)))),
    r"net-sch-(.+)": queue,
    r"net-cls-(.+)": new_filter,
    r"net-act-(.+)": action,
    r"ematch-kind-(\d+)": match,
    r"rtnl-lwt-(MPLS|ILA)": route,
    r"nfct-helper-(.+)": nf_helper,
    r"nft-obj-(\d+)": nf_table_object,
    r"nft-expr-(\d+)-(.+)": lambda f, n: nf_rule(n, f),
    r"nft-expr-(\D.*)": nf_rule,
    r"nfnetlink-subsys-(\d+)": lambda n: netlink(12, int(n) << 8 | 0xFF, 0, struct.pack("=BBH", 2, 0, 0)),
    r"(ipt|ip6t|ebt|arpt)_(.+)": lambda f, n: xtables({"ipt": 2, "ip6t": 10, "ebt": 7, "arpt": 3}[f], n),
    r"nf_conntrack_bridge": lambda: nf_rule("ct", 7, attr(1, number(1)) + attr(2, number(0))),       # "ct state" in a table for bridges
    r"xfrm-type-(\d+)-(50|51|108)": ipsec,
    r"xfrm-offload-(\d+)-(\d+)": lambda f, p: ipsec(f, p, attr(28, struct.pack("=iBxxx", 1, 0))),       # the same, to be done by the loopback device
    r"tcp-ulp-(.+)": kernel_tcp,                                     # the kernel asks for these only if the PC's own root wants them
    r"fs-(.+)": mount,
}

def main(path):
    uid, gid = os.getuid(), os.getgid()
    with open(path) as f:
        aliases = {(w[1], w[2].replace("-", "_")) for w in map(str.split, f) if len(w) == 3 and w[0] == "alias" and ":" not in w[1]}
    with open(path.replace("modules.alias", "modules.dep")) as f:    # some modules the kernel asks for by their own names
        names = {line.split(":")[0].rsplit("/", 1)[-1].split(".ko")[0] for line in f}
    aliases |= {(n, n) for n in names if re.fullmatch(r"(ipt|ip6t|ebt|arpt)_.+|nf_conntrack_bridge", n)}
    print("user", uid, "asks for what", path, "lists")
    start, asked = modules(), 0
    todo = {}
    for a in sorted(names := {a for a, _ in aliases}):
        # the kernel asks for the module that lists a family's sockets only when the family is there
        if (lists := re.fullmatch(r"net-pf-16-proto-4-type-(\d+)", a)) and f"net-pf-{lists[1]}" not in names and not known(int(lists[1])):
            continue
        if (pattern := next((p for p in ASK if re.fullmatch(p, a)), None)):
            todo.setdefault(pattern, []).append(a)
    print("cannot ask for:", *sorted({m for _, m in aliases} - {m for a, m in aliases if any(a in mine for mine in todo.values())}))
    if uid == 0:                                                     # with the rights of the PC's own root
        for a in todo.get(r"tcp-ulp-(.+)", []):
            try:
                kernel_tcp(a[8:])
            except OSError as e:
                print(f"{a} with root's rights: {e.strerror}")
    # what every program may have: namespaces of its own, with root's rights inside them only
    os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNET | os.CLONE_NEWNS)
    for name, line in (("setgroups", "deny"), ("uid_map", f"0 {uid} 1"), ("gid_map", f"0 {gid} 1")):
        with open(f"/proc/self/{name}", "w") as f:
            f.write(line)
    netlink(0, 16, 0, struct.pack("=BxHiII", 0, 0, 1, 1, 1))         # the loopback device up
    try:
        netlink(0, 36, 0x600, TC + attr(1, text("fq_codel")))        # and a queue that takes filters
    except OSError as e:                                             # a guard of the image's kernel (D-264) says no; the other questions are asked all the same
        print("no queue in the program's own network:", e.strerror)
    for pattern, mine in sorted(todo.items(), key=lambda p: (p[0].startswith("net-sch-"), p[0])):      # filters and actions before the queues, which take the place of theirs
        before, said = modules(), collections.Counter()
        for a in mine:
            try:
                ASK[pattern](*re.fullmatch(pattern, a).groups())
                said["answers"] += 1
            except OSError as e:
                said[e.strerror or str(e)] += 1
        asked += len(mine)
        print(f"{pattern}: {len(mine)} asked ({', '.join(f'{v} {k}' for k, v in sorted(said.items()))}); came:", *sorted(modules() - before))
    print("asked", asked, "aliases; came in all:", *sorted(modules() - start))

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else f"/usr/lib/modules/{os.uname().release}/modules.alias")
