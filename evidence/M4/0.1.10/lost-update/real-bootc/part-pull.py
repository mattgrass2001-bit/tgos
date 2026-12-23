CG = "/sys/fs/cgroup/system.slice/pull.service"
def verity(path):
    fd = os.open(path, os.O_RDONLY)
    try: fcntl.ioctl(fd, 0xc0046686, bytearray(struct.pack("HH", 0, 64) + bytes(64)), True); return True
    except OSError: return False
    finally: os.close(fd)
def pids():
    try: return [int(x) for x in open(CG + "/cgroup.procs").read().split()]
    except OSError: return []
def inside():
    """How many threads of the unit are in FS_IOC_ENABLE_VERITY just now, and in which programs."""
    got = []
    for p in pids():
        try:
            for t in os.listdir(f"/proc/{p}/task"):
                x = open(f"/proc/{p}/task/{t}/syscall").read().split()
                if x[0] == "16" and int(x[2], 16) == 0x40806685: got.append(open(f"/proc/{p}/comm").read().strip())
        except (OSError, IndexError): pass
    return got
def masks():
    out = []
    for p in pids():
        try:
            st = dict(l.split(":", 1) for l in open(f"/proc/{p}/status").read().splitlines() if ":" in l)
            c, i, b = (int(st[k], 16) for k in ("SigCgt", "SigIgn", "SigBlk")); bit = 1 << 14
            out.append(f"{st['Name'].strip()}({open(f'/proc/{p}/cmdline').read().split(chr(0))[0]}): SIGTERM " + ("caught" if c & bit else "ignored" if i & bit else "blocked" if b & bit else "default, kills"))
        except OSError: pass
    return out
def newrepo():
    if os.path.exists("/m/repo"): say(sh("rm -rf /m/repo; sync")) if False else sh("rm -rf /m/repo; sync")
    said = sh("ostree init --repo=/m/repo --mode=bare && ostree config --repo=/m/repo set ex-integrity.fsverity maybe && sync")
    if said: say("init:", said)
def objects(): return [e for d in os.scandir("/m/repo/objects") for e in os.scandir(d.path) if e.name.endswith(".file")]
def writer():
    n = 0
    while True:
        d = f"/m/w/{os.getpid()}-{n}"; n += 1
        try:
            os.makedirs(d)
            for i in range(200):
                with open(f"{d}/{i}", "wb") as f: f.write(os.urandom(1500))
        except OSError as e:
            if e.errno == errno.EROFS: os._exit(0)
        for i in range(200):
            try: os.unlink(f"{d}/{i}")
            except OSError: pass
def fill():
    names, block = [], os.urandom(1 << 20)
    try:
        while True:
            names.append(f"/m/fill-{len(names)}")
            with open(names[-1], "wb", 0) as f:
                for _ in range(32): f.write(block)
            os.sync()
    except OSError as e: say("full:", e.strerror, "after", len(names), "files")
    for n in names[::3] + names[1::3]:
        try: os.unlink(n)
        except OSError as e: say("unlink", e.strerror)
        libc.sync()
    s = os.statvfs("/m"); say("free", s.f_bavail * s.f_bsize >> 20, "MiB")
mount(); say("kernel", os.uname().release, sh("ostree --version | head -2; systemctl --version | head -1").replace("\n", " "))
began = time.monotonic()
if not words.get("now"): newrepo(); sh("systemctl start --no-block pull.service")
seen, prog = set(), {}
while sh("systemctl show -P ActiveState pull.service") == "activating":
    seen |= set(masks())
    for c in inside(): prog[c] = prog.get(c, 0) + 1
say("a whole pull took", round(time.monotonic() - began), "s;", sh("cat /run/pull.log | tail -3; systemctl show -p Result,KillMode,KillSignal,TimeoutStopUSec pull.service").replace("\n", " | "))
o = objects() if not words.get("now") else []; say("objects", len(o), "with fs-verity", sum(verity(e.path) for e in o), "| seen inside the ioctl:", prog)
for m_ in sorted(seen): say("signals:", m_)
if words.get("tight", "1") == "1": sh("rm -rf /m/repo"); fill()
rounds = ins = ro = alive = 0
while time.monotonic() < end:
    newrepo(); others = []
    for _ in range(3):
        p = os.fork()
        if p == 0: writer(); os._exit(0)
        others.append(p)
    sh("systemctl start --no-block pull.service")
    t = time.monotonic()
    if words.get("now"):
        time.sleep(random.uniform(0, 5)); i = []
        while time.monotonic() < t + 60 and not (i := inside()): pass
        ps = pids()
        for p in ps:                                       # what systemd does at a stop with KillMode=control-group
            try: os.kill(p, signal.SIGTERM)
            except ProcessLookupError: pass
        a = bool(ps); rounds += 1; alive += a; ins += bool(i)
    else:
        while time.monotonic() < t + 40 and not any(True for _ in inside()): time.sleep(0.02)
        time.sleep(random.uniform(0, 4))
        a = bool(pids()); i = inside(); rounds += 1; alive += a; ins += bool(i)
    sh("systemctl stop pull.service")
    for k in others: os.kill(k, signal.SIGKILL)
    for k in others: os.waitpid(k, 0)
    if readonly():
        ro += 1; say(f"round {rounds}: READ-ONLY after 'systemctl stop' (SIGTERM) of the real pull; inside just before: {i}")
        say("kernel:", " / ".join(x for x in sh("cat /dev/kmsg & sleep 0.5; kill $!").splitlines() if "rollback" in x)[-300:]) if False else None
        libc.umount(b"/m"); mount()
    if rounds % 5 == 0: say(f"round {rounds}: running at the stop {alive}, seen inside the ioctl just before {ins}, READ-ONLY {ro}; last log: {sh('tail -1 /run/pull.log')[:150]}")
say(f"THE END: {rounds} rounds, running {alive}, inside {ins}, READ-ONLY {ro}")
