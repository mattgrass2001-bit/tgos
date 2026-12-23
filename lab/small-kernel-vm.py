#!/usr/bin/python3
"""Start the base's own kernel in a small VM, with this checkout's tgos-kernel-guards, and see what programs get from it before and after (KI-268, KI-313, KI-380, D-264, D-341). It takes about a minute, and it
needs neither KVM nor root nor an installed system: only QEMU (`qemu-system-x86_64`), 5 GB of memory and a base unpacked by tools/unpack-base.py.

    python3 -I lab/small-kernel-vm.py BASE [OUTPUT]     exit 0: every answer is the expected one. OUTPUT keeps what the VMs said

One VM runs with the command line of Protected Gaming Mode, one with that of General Mode, and one with an option that leaves BPF out, where the program has to say that no guard is in. The VM's only program is Python out of BASE, so this shows what the kernel does, and nothing about the
system around it: that is the VM case `kernel-parts-that-no-game-needs` in lab/edge-cases.py.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUARDS, ASKS = REPO / "image/files/usr/libexec/tgos/tgos-kernel-guards", REPO / "lab/guest/kernel-doors.py"

INIT = r'''#!/usr/bin/python3 -I
import ctypes, os, subprocess, sys
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/etc"), ("bpf", "/sys/fs/bpf"), ("securityfs", "/sys/kernel/security")):
    os.makedirs(where, exist_ok=True)
    if libc.mount(b"none", where.encode(), kind.encode(), 0, None):
        print("cannot mount", kind, os.strerror(ctypes.get_errno()))
os.chmod("/tmp", 0o1777)
os.makedirs("/asked")                                                           # there are no modules here: the kernel's own list of what it was asked for, open to the programs below
if libc.mount(b"none", b"/asked", b"tracefs", 0, b"gid=1000,mode=750"):
    print("cannot mount tracefs", os.strerror(ctypes.get_errno()))
with open("/asked/events/module/module_request/enable", "w") as f:
    f.write("1")
read = lambda f: open(f).read().strip()
print("kernel", os.uname().release, "security modules", read("/sys/kernel/security/lsm"), "lockdown", read("/sys/kernel/security/lockdown"), flush=True)

def ask(name, *more, user=1000):
    subprocess.run(["/usr/bin/python3", "-I", "/kernel-doors.py", name, *more], user=user, group=user, extra_groups=[], timeout=300)

def guards(title):
    print("---", title, flush=True)
    done = subprocess.run(["/usr/bin/python3", "-I", "/tgos-kernel-guards"], timeout=300)
    print("exit", done.returncode, "files", " ".join(sorted(os.listdir("/sys/fs/bpf"))), flush=True)

def everybody(when):
    ask(when + " program"); ask(when + " namespace", "own"); ask(when + " root", user=0); ask(when + " root's namespace", "own", user=0)

try:
    everybody("before")
    guards("the guards")
    everybody("after")
    os.mkdir("/etc/tgos")
    for part in ("android-driver", "perf", "crypto-sockets", "mptcp", "network-tools"):
        open("/etc/tgos/programs-may-use-" + part, "w").close()
    guards("everything opened again")
    ask("opened program"); ask("opened namespace", "own")
    for part in ("android-driver", "perf", "crypto-sockets", "mptcp"):
        os.remove("/etc/tgos/programs-may-use-" + part)
    guards("only the network tools stay open")
    ask("half program"); ask("half namespace", "own")
    os.remove("/etc/tgos/programs-may-use-network-tools")
    guards("closed again"); guards("and once more")
    ask("again program"); ask("again namespace", "own")
    print("THE END", flush=True)
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
'''

# what is asked: (a program, a program in a namespace of its own, root, root in a namespace of its own), each "without the guards -> with them", or one answer that they do not change
EPERM, NO_ALG, NO_MPTCP, LOOKED = "EPERM", "yes -> EAFNOSUPPORT", "yes -> EPROTONOSUPPORT", "its module is looked for"
SAME = lambda answer: (answer,) * 4
CHANGE = lambda alone, own: (f"the kernel says {alone}" if alone else "-", f"{own} -> EPERM", own, f"{own} -> EPERM")
EXPECTED = {
    "performance counters": ("yes -> EACCES", "yes -> EACCES", "yes", "yes -> EACCES"),
    "packets by hand": (EPERM, "yes -> EPERM", "yes", "yes -> EPERM"),
    "packets by hand, the old way": (EPERM, "yes -> EPERM", "yes", "yes -> EPERM"),
    "packets by hand, XDP": (EPERM, "yes -> EPERM", "yes", "yes -> EPERM"),
    "the kernel's encryption": (NO_ALG, NO_ALG, "yes", NO_ALG),
    "multipath TCP": SAME(NO_MPTCP), "multipath TCP, IPv6": SAME(NO_MPTCP),
    "multipath TCP: an address with a port": (None, "done -> the kernel says EPROTONOSUPPORT", None, "done -> the kernel says EPROTONOSUPPORT"),
    "the firewall": ("yes", "yes -> EPERM", "yes", "yes -> EPERM"),            # only in Protected Gaming Mode
    **{what: SAME("yes") for what in ("TCP", "TCP, IPv6", "UDP", "a local socket", "the network's administration", "the list of sockets", "news of devices")},
    "a question about the network": SAME("told"), "100 messages at once": SAME("told"), "a question about traffic control": SAME("told"),
    "the network's own loop switched on": ("the kernel says EPERM", "done", "done", "done"),
    "traffic control: a queue": CHANGE("EPERM", "done"),
    "traffic control: a queue behind three questions": ("told", "told -> EPERM", "told", "told -> EPERM"),
    "traffic control: a queue behind an odd length": ("told", "told -> EPERM", "told", "told -> EPERM"),
    "traffic control: a queue behind 200 messages": ("told", "told -> EPERM", "told", "told -> EPERM"),
    "traffic control: a filter": CHANGE("EPERM", "the kernel says EINVAL"),
    "traffic control: a chain": CHANGE("EPERM", "the kernel says EINVAL"),
    "encryption between networks": ("yes", "yes -> EPERM", "yes", "yes -> EPERM"),
    **{f"IPsec for one socket{which}": (EPERM, "yes -> EPERM", "yes", "yes -> EPERM") for which in ("", ", the old way", ", IPv6", ", IPv6, the old way")},
    "an ordinary option": SAME("yes"), "an ordinary option, IPv6": SAME("yes"),
    "an ordinary route": ("the kernel says EPERM", "done", "done", "done"),
    "a route into other packets": CHANGE("EPERM", "the kernel says EINVAL"),  # of a kind that no kernel knows: it has read the message when it says so
    "a route into other packets, segments": CHANGE("EPERM", "the kernel says EINVAL"),
    "a route into other packets, behind three questions": ("told", "told -> EPERM", "told", "told -> EPERM"),
    "a route into other packets, the last of 30 parts": CHANGE("EPERM", "the kernel says EINVAL"),
    "a route into other packets, as the second of two ways": CHANGE("EPERM", "the kernel says ENOTSUP"),
    "a route into other packets, taken away": CHANGE("EPERM", "the kernel says EINVAL"),
    **{what: ("the kernel says EPERM", "done", "done", "done") for what in ("a route with several ways", "a route with several ways, taken away")},      # as on a PC with two routers
    "a way for many routes": CHANGE("EPERM", "done"),
    "packets for a program": CHANGE("EPERM", "the kernel says EINVAL"),        # its module is missing in the small VMs
    "a file system in memory": (None, "yes", "yes", "yes"), "Android's driver": (None, "yes -> EPERM", "yes", "yes -> EPERM"),
    "a child's network: a question": ("told", None, "told", None), "a child's network: a queue": ("done -> EPERM", None, "done", None),
    "a child's network: IPsec for one socket": ("yes -> EPERM", None, "yes", None),
}
CLOSED = f"{LOOKED} -> its module is not looked for"
MODULES = {                                                                    # only in the small VMs, which have no module at all
    **{what: ("the kernel says EPERM", CLOSED, LOOKED, CLOSED) for what in ("a tunnel", "a tunnel, another kind", "a kind of device that nobody knows", "packets for a program: the kernel's part for them")},
    **{what: ("the kernel says EPERM", LOOKED, LOOKED, LOOKED) for what in ("a pair of cables", "a bridge")},
    **{what: (CLOSED, CLOSED, LOOKED, CLOSED) for what in ("a rare kind of network", "disks over the network")}, "Bluetooth": SAME(LOOKED),
}
ON_A_PC = EXPECTED | {"packets for a program": CHANGE("EPERM", "done")}
EXPECTED |= MODULES
WHO = ("program", "namespace", "root", "root's namespace")
STEPS = ("before", "after", "opened", "half", "again")
NO_NETWORK = ("performance counters", "the kernel's encryption", "multipath TCP", "Android's driver")      # what programs-may-use-network-tools does not open


def initrd(base: Path, to: Path, init: bytes = INIT.encode(), more: dict = {"kernel-doors.py": ASKS}) -> None:
    """Python out of the base, tgos-kernel-guards, INIT as the only program that runs and MORE files, as an archive that the kernel unpacks (Documentation/driver-api/early-userspace/buffer-format.rst)."""
    python = next(p for p in (base / "usr/bin").glob("python3.*") if re.fullmatch(r"python3\.\d+", p.name))
    library = base / "usr/lib64" / python.name
    files = {f"usr/bin/{python.name}": python, "usr/bin/python3": python, "init": init, "tgos-kernel-guards": GUARDS} | more
    skip = re.compile(r"/(__pycache__|site-packages|test|idlelib|tkinter|ensurepip|pydoc_data|lib2to3)(/|$)")
    files |= {f"usr/lib64/{f.relative_to(base / 'usr/lib64')}": f for f in library.rglob("*") if f.is_file() and not skip.search(str(f.relative_to(base)))}
    loader = base / "usr/lib64/ld-linux-x86-64.so.2"
    for program in (python, next(library.glob("lib-dynload/_ctypes.*.so"))):
        said = subprocess.run([loader, "--library-path", base / "usr/lib64", "--list", program], capture_output=True, text=True, check=True).stdout
        files |= {f"usr/lib64/{Path(p).name}": Path(p) for p in re.findall(r"=> (/\S+)", said)}
    files["usr/lib64/ld-linux-x86-64.so.2"] = loader
    folders = {str(p) for f in files for p in Path(f).parents if str(p) != "."}
    with to.open("wb") as out:
        def entry(name, mode, data):
            head = b"070701" + b"".join(b"%08X" % n for n in (0, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0)) + name.encode() + b"\0"
            out.write(head + bytes(-len(head) % 4) + data + bytes(-len(data) % 4))
        for folder in sorted(folders):
            entry(folder, 0o40755, b"")
        entry("lib64", 0o120777, b"usr/lib64")
        for name, source in files.items():
            entry(name, 0o100755, source if isinstance(source, bytes) else source.read_bytes())
        entry("TRAILER!!!", 0, b"")


def start(kernel: Path, archive: Path, words: str) -> str:
    p = subprocess.run(["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "1500", "-nographic", "-no-reboot", "-net", "none", "-kernel", kernel, "-initrd", archive,
                        "-append", f"console=ttyS0 quiet loglevel=4 panic=-1 {words}"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    return p.stdout.decode(errors="replace").replace("\r", "")


def answers(said: str) -> dict:
    return {(m[1], m[2]): m[3] for m in re.finditer(r"^((?:before|after|opened|half|again) [a-z' ]+): (.+): ([^:\n]+)$", said, re.M)}


def expected(when: str, who: str, what: str, protected: bool, table: dict = EXPECTED) -> str | None:
    """What a program should be told: before the guards, after them, with everything opened again, with only the network tools open (half), and with everything closed once more. None: not asked."""
    answer = table[what][WHO.index(who)]
    if answer is None:
        return None
    without, _, closed = answer.partition(" -> ")
    closed = closed if closed and (protected or what != "the firewall") else without
    return {"before": without, "after": closed, "opened": without, "half": closed if what.startswith(NO_NETWORK) else without, "again": closed}[when]


def unexpected(got: dict, asked: list, protected: bool, table: dict = EXPECTED) -> list:
    """Every answer that is not the expected one, in words. ASKED: the pairs of when and who."""
    wrong = []
    for what in table:
        for when, who in asked:
            right, answer = expected(when, who, what, protected, table), got.get((f"{when} {who}", what))
            if right is not None and answer != right:
                wrong.append(f"{when} {who}: {what}: {answer} and not {right}")
    return wrong


def judge(said: str, words: str) -> list:
    """What is wrong in the output of a VM that was started with WORDS."""
    got, asked, wrong = answers(said), [(when, who) for when in STEPS for who in WHO if when in STEPS[:2] or "root" not in who], [] if "\nTHE END\n" in said else ["the VM did not come to its end"]
    if "lsm=" in words:                                                        # nothing is closed at any time, and the program says so
        for step in STEPS:
            wrong += [f"at the step {step}: {x}" for x in unexpected({(who.replace(step, "before", 1), what): a for (who, what), a in got.items() if who.startswith(step)}, [("before", w) for s, w in asked if s == step], False)]
        done = said.count("\nexit 1 files \n"), said.count("no guard is in, and every program reaches what they would close: ValueError: the kernel was started without its part bpf")
    else:
        wrong += unexpected(got, asked, "tgos.mode=protected" in words.split())
        done = said.count("\nexit 0 files "), 5
    return wrong + [f"tgos-kernel-guards did not end as it should: {done}"] * (done != (5, 5))


MODES = {"Protected Gaming Mode": "tgos.mode=protected lockdown=integrity", "General Mode": "lockdown=none", "Protected Gaming Mode without BPF": "tgos.mode=protected lockdown=integrity lsm=lockdown,yama,integrity,selinux"}


def main() -> int:
    if len(sys.argv) not in (2, 3) or not shutil.which("qemu-system-x86_64"):
        raise SystemExit(__doc__)
    base, failed, text = Path(sys.argv[1]), 0, ""
    kernel, = (base / "usr/lib/modules").glob("*/vmlinuz")
    with tempfile.TemporaryDirectory() as folder:
        initrd(base, Path(folder, "initrd"))
        with ThreadPoolExecutor() as both:
            for (mode, words), said in zip(MODES.items(), both.map(lambda words: start(kernel, Path(folder, "initrd"), words), MODES.values())):
                wrong = judge(said, words)
                verdict = f"{mode}: " + (f"{len(wrong)} WRONG\n  " + "\n  ".join(wrong) if wrong else f"all {len(answers(said))} answers are the expected ones")
                print(verdict)
                text += f"=== {verdict}\n{said[max(said.find(chr(10) + 'kernel '), 0):].strip()}\n\n"
                failed += bool(wrong)
    if len(sys.argv) == 3:
        Path(sys.argv[2]).write_text(text)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
