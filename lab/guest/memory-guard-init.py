#!/usr/bin/python3 -I
"""The only program of the VM of lab/memory-guard-vm.py: who can read whose memory, before the memory guard is in and after."""
import ctypes
import errno
import os
import signal
import struct
import subprocess
import sys
import time

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
SECRET, PLAYER, OTHER = b"the game's secret", 1000, 1001
SET_PTRACER, ANYBODY, NEW_USER = 0x59616D61, ctypes.c_ulong(-1), 0x10000000
read = lambda f: open(f).read().strip()


class Part(ctypes.Structure):
    _fields_ = [("at", ctypes.c_void_p), ("size", ctypes.c_size_t)]


def said(done):
    return "yes" if done else errno.errorcode.get(ctypes.get_errno(), "?")


def by_readv(pid, at):
    here = ctypes.create_string_buffer(len(SECRET))
    to, source = Part(ctypes.addressof(here), len(SECRET)), Part(at, len(SECRET))
    return said(libc.process_vm_readv(pid, ctypes.byref(to), 1, ctypes.byref(source), 1, 0) == len(SECRET) and here.raw == SECRET)


def by_file(pid, at):
    try:
        with open(f"/proc/{pid}/mem", "rb", buffering=0) as f:
            f.seek(at)
            return "yes" if f.read(len(SECRET)) == SECRET else "nonsense"
    except OSError as e:
        return errno.errorcode[e.errno]


def by_attaching(pid, at):
    if libc.ptrace(0x4206, pid, None, None):                                    # PTRACE_SEIZE: like PTRACE_ATTACH, without stopping it
        return said(False)
    os.kill(pid, signal.SIGCONT)
    libc.ptrace(0x4207, pid, None, None)
    os.waitpid(pid, 0x40000000)
    libc.ptrace(17, pid, None, None)
    return "yes"


def by_taking_a_file(pid, at):
    fd = libc.syscall(438, os.pidfd_open(pid), 0, 0)                            # pidfd_getfd(2)
    return said(fd >= 0)


def looks_only(pid, at):
    """What crash reports and lsof ask."""
    try:
        return "yes" if read(f"/proc/{pid}/maps") and os.listdir(f"/proc/{pid}/fd") and os.readlink(f"/proc/{pid}/exe") else "nonsense"
    except OSError as e:
        return errno.errorcode[e.errno]


WAYS = {"process_vm_readv": by_readv, "/proc/PID/mem": by_file, "attach": by_attaching, "take a file": by_taking_a_file, "look at its maps": looks_only}


def become(user):
    if os.geteuid() == user:
        return
    os.setgroups([])
    os.setresgid(user, user, user)
    os.setresuid(user, user, user)
    libc.prctl(4, 1, 0, 0, 0)                                                   # PR_SET_DUMPABLE: as after execve(2)


def game(names=None, namespace=False, user=PLAYER, child=False):
    """A process with a secret. NAMES: whom it names with PR_SET_PTRACER."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        become(user)
        if namespace and libc.unshare(NEW_USER):
            print("no namespace", said(False), flush=True)
        if child and (pid := os.fork()):
            os.write(w, struct.pack("<iQ", pid, 0))
            os.waitpid(pid, 0)
            os._exit(0)
        if names is not None:
            libc.prctl(SET_PTRACER, names, 0, 0, 0)
        keeps = ctypes.create_string_buffer(SECRET)
        os.write(w, struct.pack("<iQ", os.getpid(), ctypes.addressof(keeps)))
        while True:
            time.sleep(60)
    os.close(w)
    pid, at = struct.unpack("<iQ", os.read(r, 12))
    os.close(r)
    return pid, at


def tries(when, who, pid, at, ways=WAYS):
    for name in ways:
        print(f"{when}: {who}: {name}: {WAYS[name](pid, at)}", flush=True)


def as_somebody(user, do, group=None):
    pid = os.fork()
    if pid == 0:
        try:
            if group:
                os.makedirs(f"/sys/fs/cgroup/{group}", exist_ok=True)
                open(f"/sys/fs/cgroup/{group}/cgroup.procs", "w").write(str(os.getpid()))
            become(user) if user else None
            do()
        except BaseException as e:
            print("FAILED", type(e).__name__, e, flush=True)
        os._exit(0)
    os.waitpid(pid, 0)


def starts_and_reads(when, who, user):
    """A debugger and the program that it starts; Wine's server and a game that names it."""
    def itself():
        pid, at = game(user=user)
        tries(when, who, pid, at)
        os.kill(pid, 9)
    as_somebody(user, itself)


def everybody(when):
    alone, at = game()
    as_somebody(PLAYER, lambda: tries(when, "a program of the same account", alone, at))
    as_somebody(OTHER, lambda: tries(when, "a program of another account", alone, at))
    as_somebody(0, lambda: tries(when, "root", alone, at))
    as_somebody(0, lambda: tries(when, "root as Easy Anti-Cheat's service", alone, at), "system.slice/easyanticheat_eos.service")
    as_somebody(PLAYER, lambda: tries(when, "a program in a group with the service's name", alone, at), "system.slice/easyanticheat_eos.service")
    as_somebody(0, lambda: tries(when, "root in a group with another name", alone, at), "system.slice/easyanticheat_eos.servicf")
    inside, there = game(namespace=True)
    as_somebody(PLAYER, lambda: tries(when, "a program of the same account, the game in a container", inside, there))
    as_somebody(0, lambda: tries(when, "root, the game in a container", inside, there))
    starts_and_reads(when, "a debugger, a program that it started", PLAYER)
    starts_and_reads(when, "root's debugger, a program that it started as root", 0)
    for name, names, user in (("whom it named", None, PLAYER), ("everybody named", ANYBODY, PLAYER), ("root, everybody named", ANYBODY, 0)):
        def server():
            r, w = os.pipe()
            me = os.getpid()
            os.write(w, b"x")
            pid, place = named.pop()
            tries(when, "a program " + name if user else name, pid, place)
        if names is None:                                                       # the game must know the server's number first
            ready, go = os.pipe(), os.pipe()
            pid = os.fork()
            if pid == 0:
                become(user)
                os.write(ready[1], b"x")
                tries(when, "a program that the game named (Wine's server)", *struct.unpack("<iQ", os.read(go[0], 12)))
                os._exit(0)
            os.read(ready[0], 1)
            victim = game(names=pid)
            others = game(names=pid)
            os.write(go[1], struct.pack("<iQ", *victim))
            os.waitpid(pid, 0)
            as_somebody(PLAYER, lambda: tries(when, "a program that the game did not name", *others))
            os.kill(victim[0], 9), os.kill(others[0], 9)
        else:
            named = [game(names=names)]
            as_somebody(user, server)
    as_somebody(0, lambda: print(f"{when}: root: attach to the first process: {by_attaching(1, 0)}", flush=True))
    done = subprocess.run(["/usr/bin/python3", "-I", "-c", "open('/proc/kcore', 'rb').read(4)"], stderr=subprocess.PIPE, text=True)
    print(f"{when}: root: the kernel's own view of all memory: " + ("yes" if not done.returncode else done.stderr.split("] ")[-1].split(":")[0]), flush=True)
    for pid in (alone, inside):
        os.kill(pid, 9)


def main():
    for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("cgroup2", "/sys/fs/cgroup"), ("bpf", "/sys/fs/bpf"), ("securityfs", "/sys/kernel/security"), ("tmpfs", "/etc")):
        os.makedirs(where, exist_ok=True)
        if libc.mount(b"none", where.encode(), kind.encode(), 0, None):
            print("cannot mount", kind, os.strerror(ctypes.get_errno()))
    os.makedirs("/sys/fs/cgroup/system.slice", exist_ok=True)
    print("kernel", os.uname().release, "security modules", read("/sys/kernel/security/lsm"), "lockdown", read("/sys/kernel/security/lockdown"), "ptrace_scope", read("/proc/sys/kernel/yama/ptrace_scope"), flush=True)
    libc.prctl(24, 17, 0, 0, 0)                                                 # PR_CAPBSET_DROP, CAP_SYS_RAWIO: D-129
    everybody("before")
    start = time.monotonic()
    done = subprocess.run(["/tgos-memory-guard"], timeout=300)
    print(f"the guard: exit {done.returncode}, {time.monotonic() - start:.2f} s", flush=True)
    everybody("after")
    print("the guard, once more:", subprocess.run(["/tgos-memory-guard", "check"], timeout=300).returncode, flush=True)
    open("/proc/sys/kernel/yama/ptrace_scope", "w").write("0")
    everybody("ptrace_scope 0")
    print("tgos-kernel-guards:", subprocess.run(["/usr/bin/python3", "-I", "/tgos-kernel-guards"], timeout=300).returncode, flush=True)
    print("umount:", said(not libc.umount2(b"/sys/fs/cgroup", 2)), flush=True)
    alone, at = game()
    as_somebody(0, lambda: tries("without the file system of the groups", "root", alone, at))
    print("THE END", flush=True)


try:
    main()
finally:
    sys.stdout.flush()
    libc.sync()
    libc.reboot(0x4321FEDC)
