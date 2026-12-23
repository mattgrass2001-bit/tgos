#!/usr/bin/python3 -I
"""The only program of the VM of lab/memory-guard-vm.py: who can read whose memory, before the memory guard is in and after.

On a whole system (the case memory-of-games in lab/edge-cases.py) it has two words:
    game                  keeps a secret in its memory, and says its number and the secret's place
    look WHO NUMBER PLACE tries to read that, in each way
"""
import ctypes
import errno
import importlib.machinery
import importlib.util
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
    print(f"{when}: root: debugfs: {mounts('debugfs')}", flush=True)
    print(f"{when}: root: debugfs, the newer way: {mounts('debugfs', newer=True)}", flush=True)
    print(f"{when}: root: tracefs: {mounts('tracefs')}", flush=True)
    as_somebody(0, lambda: print(f"{when}: root: debugfs, with mounts of its own: {'?' if libc.unshare(0x20000) else mounts('debugfs')}", flush=True))      # CLONE_NEWNS
    for pid in (alone, inside):
        os.kill(pid, 9)


def mounts(kind, newer=False):
    if newer:
        fs = libc.syscall(430, kind.encode(), 0)                                # fsopen(); fsconfig(), FSCONFIG_CMD_CREATE
        return said(fs >= 0 and not libc.syscall(431, fs, 6, None, None, 0))
    answer = said(not libc.mount(b"none", b"/tmp", kind.encode(), 0, None))
    if answer == "yes":
        libc.umount2(b"/tmp", 2)
    return answer


def bpf(command, *numbers, size=144):
    """bpf(2) with a union bpf_attr that begins with these numbers of 4 bytes."""
    return libc.syscall(321, command, struct.pack(f"<{len(numbers)}I", *numbers).ljust(size, b"\0"), size)


def load(kind, attach, hook, answer):
    """A program of root's own that always gives the same answer: a number, or an error's name."""
    code, words = struct.pack("<BBhiBBhi", 0xB7, 0, 0, answer, 0x95, 0, 0, 0), ctypes.create_string_buffer(b"GPL")
    code = ctypes.create_string_buffer(code)
    return bpf(5, kind, 2, *struct.unpack("<4I", struct.pack("<QQ", ctypes.addressof(code), ctypes.addressof(words))), *[0] * 11, attach, *[0] * 9, hook)


def root_takes_it_out(alone, at):
    """What root could do against the guard with bpf(2), with the guard's own programs in its hands."""
    loader = importlib.machinery.SourceFileLoader("g", "/tgos-kernel-guards")
    sys.dont_write_bytecode, g = True, importlib.util.module_from_spec(importlib.util.spec_from_loader("g", loader))
    loader.exec_module(g)
    functions = {name: number for name, (number, _) in g.Btf(open("/sys/kernel/btf/vmlinux", "rb").read()).functions.items()}
    everybody_, own, last = os.open("/sys/fs/cgroup", os.O_RDONLY), [], 0
    while True:
        asked = ctypes.create_string_buffer(struct.pack("<II", last, 0), 144)
        if libc.syscall(321, 11, asked, 144):                                   # BPF_PROG_GET_NEXT_ID
            break
        last, = struct.unpack_from("<I", asked, 4)
        own.append(bpf(13, last))                                               # BPF_PROG_GET_FD_BY_ID
    print("root: the guard's own programs, by their numbers:", sum(fd >= 0 for fd in own), flush=True)
    LSM, TRACING, MODIFY_RETURN, MAC, CGROUP, MULTI, REPLACE = 29, 26, 26, 27, 43, 2, 4
    for i, fd in enumerate(own):
        print(f"root: take out program {i + 1}: {said(bpf(9, everybody_, fd, CGROUP) == 0)}", flush=True)
        print(f"root: put program {i + 1} in again so that groups below can have their own instead: {said(bpf(8, everybody_, fd, CGROUP, 1) == 0)}", flush=True)
    harmless = load(LSM, CGROUP, functions["bpf_lsm_file_open"], 1)
    print("root: a program for another question of the kernel:", said(harmless >= 0), flush=True)
    for i, fd in enumerate(own):
        print(f"root: put that one in the place of program {i + 1}: {said(bpf(8, everybody_, harmless, CGROUP, MULTI | REPLACE, fd) == 0)}", flush=True)
    print("root: put that one in:", said(bpf(8, everybody_, harmless, CGROUP, MULTI) == 0), flush=True)
    print("root: take that one out:", said(bpf(9, everybody_, harmless, CGROUP) == 0), flush=True)
    for hook in ("ptrace_access_check", "sb_kern_mount", "bpf", "bpf_prog_load"):
        print(f"root: a program beside the guard's for {hook}: {said(load(LSM, CGROUP, functions['bpf_lsm_' + hook], 1) >= 0)}", flush=True)
    print("root: a program that answers for security_bpf():", said(load(TRACING, MODIFY_RETURN, functions["security_bpf"], 1) >= 0), flush=True)
    for name, kind, attach, hook, answer in (("of the other kind for the same question, which says yes", LSM, MAC, "bpf_lsm_ptrace_access_check", 0),
                                             ("that answers for security_ptrace_access_check() with 0", TRACING, MODIFY_RETURN, "security_ptrace_access_check", 0),
                                             ("that answers for security_ptrace_access_check() with 1", TRACING, MODIFY_RETURN, "security_ptrace_access_check", 1)):
        fd = load(kind, attach, functions[hook], answer)
        link = bpf(17, 0, 0, fd) if fd >= 0 else -1                             # BPF_RAW_TRACEPOINT_OPEN
        print(f"root: a program {name}: {said(link >= 0)}", flush=True)
        tries("with it", "root", alone, at, list(WAYS)[:4])
        for f in (fd, link):
            os.close(f) if f >= 0 else None
    try:
        with open("/proc/sys/kernel/ftrace_enabled", "w") as f:
            f.write("0")
        print("root: the kernel's hooks switched off: yes", flush=True)
    except OSError as e:
        print("root: the kernel's hooks switched off:", errno.errorcode[e.errno], flush=True)
    tries("after all that", "root", alone, at)


def own_code():
    """proc_mem.force_override=ptrace (D-347): who may write to memory that is marked read-only, as a game's code is, through /proc/PID/mem."""
    def write(pid):
        try:
            with open(f"/proc/{pid}/mem", "r+b", buffering=0) as f:
                f.seek(at)
                return "yes" if f.write(b"changed") == 7 and ctypes.string_at(at, 7) == (b"changed" if pid == "self" else b"\0" * 7) else "nonsense"
        except OSError as e:
            return errno.errorcode[e.errno]
    libc.mmap.restype = ctypes.c_void_p
    at = libc.mmap(None, ctypes.c_size_t(4096), 1, 0x22, -1, ctypes.c_long(0))                # PROT_READ; MAP_PRIVATE | MAP_ANONYMOUS
    child = os.fork()
    if not child:
        libc.ptrace(0, 0, None, None)                                                         # PTRACE_TRACEME
        os.kill(os.getpid(), signal.SIGSTOP)
        os._exit(0)
    os.waitpid(child, 0)
    print("read-only memory: a debugger writes to the program that it follows:", write(child), flush=True)
    os.kill(child, signal.SIGKILL)
    os.waitpid(child, 0)
    print("read-only memory: a program writes to its own:", write("self"), flush=True)


def main():
    for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("cgroup2", "/sys/fs/cgroup"), ("bpf", "/sys/fs/bpf"), ("securityfs", "/sys/kernel/security"), ("tmpfs", "/etc")):
        os.makedirs(where, exist_ok=True)
        if libc.mount(b"none", where.encode(), kind.encode(), 0, None):
            print("cannot mount", kind, os.strerror(ctypes.get_errno()))
    os.makedirs("/sys/fs/cgroup/system.slice", exist_ok=True)
    print("kernel", os.uname().release, "security modules", read("/sys/kernel/security/lsm"), "lockdown", read("/sys/kernel/security/lockdown"), "ptrace_scope", read("/proc/sys/kernel/yama/ptrace_scope"), flush=True)
    libc.prctl(24, 17, 0, 0, 0)                                                 # PR_CAPBSET_DROP, CAP_SYS_RAWIO: D-129
    everybody("before")
    ready, tell = os.pipe()
    if not (earlier := os.fork()):                                              # it mounts debugfs before the guard is in, where nobody else sees it
        os.write(tell, said(not libc.unshare(0x20000) and not libc.mount(b"none", b"/tmp", b"debugfs", 0, None)).encode())
        while True:
            time.sleep(60)
    print("root: debugfs, mounted before the guard:", os.read(ready, 9).decode(), flush=True)
    start = time.monotonic()
    done = subprocess.run(["/tgos-memory-guard"], timeout=300)
    print(f"the guard: exit {done.returncode}, {time.monotonic() - start:.2f} s", flush=True)
    everybody("after")
    alone, at = game()
    as_somebody(0, lambda: root_takes_it_out(alone, at))
    print("the guard, once more:", subprocess.run(["/tgos-memory-guard", "check"], timeout=300).returncode, flush=True)
    own = os.open("/proc/self/ns/mnt", os.O_RDONLY)
    libc.unshare(0x200)                                                         # CLONE_FS: the kernel's first process has it in common with the kernel's threads, and setns() does not take that
    os.setns(os.open(f"/proc/{earlier}/ns/mnt", os.O_RDONLY))
    print("the guard, once more, where the first process sees debugfs:", subprocess.run(["/tgos-memory-guard", "check"], timeout=300).returncode, flush=True)
    os.setns(own)
    open("/proc/sys/kernel/yama/ptrace_scope", "w").write("0")
    everybody("ptrace_scope 0")
    print("tgos-kernel-guards:", subprocess.run(["/usr/bin/python3", "-I", "/tgos-kernel-guards"], timeout=300).returncode, flush=True)
    own_code()
    print("umount:", said(not libc.umount2(b"/sys/fs/cgroup", 2)), flush=True)
    as_somebody(0, lambda: tries("without the file system of the groups", "root", alone, at))
    print("THE END", flush=True)


if sys.argv[1:] == ["game"]:
    keeps = ctypes.create_string_buffer(SECRET)
    print(os.getpid(), ctypes.addressof(keeps), flush=True)
    while True:
        time.sleep(60)
elif sys.argv[1:2] == ["look"]:
    tries("now", sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
    raise SystemExit

try:
    main()
except Exception as e:
    print("FAILED", type(e).__name__, e, flush=True)
finally:
    sys.stdout.flush()
    libc.sync()
    libc.reboot(0x4321FEDC)
