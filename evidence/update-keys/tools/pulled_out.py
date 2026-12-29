#!/usr/bin/python3 -I
"""What is on a USB stick, and what tools/update-keys.py says about it, when the stick is pulled out, turns read-only or refuses to be written while the program writes it. The kernel of the base, its FAT and exFAT and an
unplugged USB device are real; the PC is QEMU, without KVM, without root and without a network. The "keys" are 400 letters each: no key is made or read.

    python3 -I pulled_out.py BASE PROGRAM [vfat|exfat [copy|make]]
                                      BASE: a folder made by tools/unpack-base.py. PROGRAM: the update-keys.py to try. copy: PCs trust the keys already, so a stick that keeps them
                                      has to be destroyed; make: they are new, and worth nothing when it stops

Exit 0: in every case the program said nothing milder than what was on the stick when it was plugged in again.
"""
import hashlib
import importlib.util
import json
import re
import resource
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GUEST = r'''#!/usr/bin/python3 -I
import ctypes, importlib.util, inspect, json, os, signal, sys, time, traceback, types
from pathlib import Path
KIND, COPY = "@KIND@", "@MODE@" == "copy"
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
if KIND == "exfat" and libc.syscall(313, os.open("/exfat.ko", os.O_RDONLY), b"", 0):
    print("exfat.ko:", os.strerror(ctypes.get_errno()))

class Stand_in(types.ModuleType):                                               # nothing of `cryptography` is used here
    __path__ = []
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return type(name, (Exception,), {})
for m in ("cryptography", "cryptography.exceptions", "cryptography.hazmat", "cryptography.hazmat.primitives", "cryptography.hazmat.primitives.asymmetric"):
    sys.modules[m] = Stand_in(m)
spec = importlib.util.spec_from_file_location("uk", "/update-keys.py")
uk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uk)

KEYS = ["main.key", "spare.key"]
FILES = {**{k: b"x" * 400 for k in KEYS}, "keys.json": json.dumps({"stick": "safe", "id": "1", "public": dict.fromkeys(uk.SAFE, "")}).encode(), "READ-ME.txt": b"y" * 400}
uk.closed = lambda *a: dict(FILES)
write, rmtree = uk.write, uk.shutil.rmtree
wrong = []

def host(what, **a):
    print("HOST:", what, json.dumps(a), flush=True)
    time.sleep(1)

def plug(n, name):
    host("device_add", driver="usb-storage", id=name, bus="x.0", drive=f"stick{n}", removable=True, werror="report", rerror="report")
    for _ in range(300):
        if d := [d for d in os.listdir("/sys/block") if d.startswith("sd") and int(open(f"/sys/block/{d}/size").read())]:
            break
        time.sleep(0.1)
    at = Path(f"/run/media/u/STICK{n}")
    at.mkdir(parents=True, exist_ok=True)
    for _ in range(50):
        if not libc.mount(f"/dev/{d[0]}".encode(), str(at).encode(), KIND.encode(), 6, {"vfat": b"flush,errors=remount-ro,shortname=mixed", "exfat": b"errors=remount-ro"}[KIND]):      # as udisks does
            return at
        time.sleep(0.1)
    raise SystemExit(f"mount: {os.strerror(ctypes.get_errno())}")

def pull(name):
    host("device_del", id=name)
    time.sleep(1)

def forget(at):
    libc.umount2(str(at).encode(), 2)
    time.sleep(1)

def really_there(n, name):
    at = plug(n, name)
    folder, there = at / uk.FOLDER, {}
    for f in sorted(folder.iterdir()) if folder.exists() else []:
        try:
            there[f.name] = f.read_bytes()
        except OSError as e:
            there[f.name] = str(e).encode()
    trouble = [] if folder.exists() else ["no folder"]
    pull(name)
    forget(at)
    print("   on the stick:", ", ".join(trouble + [f"{f} {len(d)}" for f, d in there.items()]) or "an empty folder", flush=True)
    return there

def case(n, title, how, at_file):
    print(f"\n{n}. {title}", flush=True)
    at, begun = plug(n, f"a{n}"), []
    def writes(file, data):
        begun.append(file.name)
        if file.name == at_file:
            if how == "between":
                pull(f"a{n}")
            elif how == "during":
                with open(file.with_name(file.name + ".new"), "wb") as f:
                    f.write(data)
                    pull(f"a{n}")
                    os.fsync(f.fileno())
            elif how == "read-only" and libc.mount(b"none", str(at).encode(), None, 32 | 1 | 6, b""):
                print("   it did not turn read-only:", os.strerror(ctypes.get_errno()))
            elif how in ("refuses", "refuses, ctrl-c"):
                host("REFUSE", on=True)
            elif how in ("ctrl-c", "ctrl-c, out"):
                raise KeyboardInterrupt
        write(file, data)
    def deletes(folder, *a, **k):
        if how == "ctrl-c, out":
            pull(f"a{n}")
        if how == "refuses, ctrl-c":
            os.kill(os.getpid(), signal.SIGINT)
        rmtree(folder, *a, **k)
    uk.write, uk.shutil.rmtree = writes, deletes
    try:
        uk.write_stick(at, "safe", **{k: v for k, v in {"papers": "PAPERS", "in_use": COPY}.items() if k in inspect.signature(uk.write_stick).parameters})
        said = "(nothing: it goes on to the next step)"
    except uk.Stop as e:
        said = str(e)
    except KeyboardInterrupt:
        said = "stopped by you"
    print("   it says:", said, flush=True)
    if how not in ("between", "during", "ctrl-c, out"):
        pull(f"a{n}")
    forget(at)
    if how in ("refuses", "refuses, ctrl-c"):
        host("REFUSE", on=False)
    there = really_there(n, f"b{n}")
    key = any(b"xx" in d for d in there.values())
    if key and ("destroy" if COPY else "worth nothing") not in said and "goes on" not in said or "goes on" in said and any(there.get(f) != d for f, d in FILES.items()) or "no key" in said.lower() and set(begun) & set(KEYS):
        wrong.append(title)
        print("   WRONG", flush=True)

try:
    os.umask(0)
    case(1, "Pulled out between two files", "between", "spare.key")
    case(2, "Pulled out while the first key is written", "during", "main.key")
    case(3, "The file system turns read-only, as after an error", "read-only", "spare.key")
    case(4, "Refuses to be written", "refuses", "spare.key")
    case(5, "Pulled out while the first file is written", "during", next(iter(sorted(FILES | {"update-keys.py": 0}, key=lambda n: uk.ORDER.get(n, 1)) if hasattr(uk, "ORDER") else FILES)))
    case(6, "Ctrl and C, and pulled out at once", "ctrl-c", "keys.json")
    case(7, "Ctrl and C, and pulled out before it is tidied up", "ctrl-c, out", "keys.json")
    case(8, "All is written, and it is pulled out at once, without Safely Remove", "", "")
    print("\n9. The note of a signature is replaced, and the stick is pulled out at once", flush=True)
    at = plug(9, "a9")
    (at / uk.FOLDER).mkdir()
    note = at / uk.FOLDER / "signed.json"
    note.write_bytes(b"old " * 10)
    libc.sync()
    write(note, b"new " * 10)
    pull("a9")
    forget(at)
    if really_there(9, "b9").get("signed.json") != b"new " * 10:
        wrong.append("The note")
        print("   WRONG", flush=True)
    uk.write, uk.shutil.rmtree = write, rmtree
    getattr(uk, "end_like_ctrl_c", lambda: None)()                              # last, because after it the program ends
    case(10, "Refuses to be written, and Ctrl and C while it is tidied up", "refuses, ctrl-c", "spare.key")

    print("\nBeside the program: what brings a new name onto the stick, when a file is written, flushed with fsync, renamed, and the stick is pulled out at once", flush=True)
    def flush(path, call):
        f = os.open(path, os.O_RDONLY)
        if getattr(libc, call)(f):
            print("  ", call, os.strerror(ctypes.get_errno()))
        os.close(f)
    ways = {"nothing more": lambda f: None, "fsync of the file and of its folder": lambda f: (flush(f, "fsync"), flush(f.parent, "fsync")), "syncfs": lambda f: flush(f.parent, "syncfs")}
    for n, (what, how) in enumerate(ways.items(), 11):
        at = plug(n, f"a{n}")
        (at / uk.FOLDER).mkdir()
        for name in ("READ-ME.txt", "update-keys.py", "main.key", "spare.key", "keys.json"):
            file = at / uk.FOLDER / name
            with open(file.with_name(name + ".new"), "wb") as f:
                f.write(FILES.get(name, b"p" * 70000))
                f.flush()
                os.fsync(f.fileno())
            os.replace(file.with_name(name + ".new"), file)
            how(file)
        pull(f"a{n}")
        forget(at)
        print(f"   {what}:", flush=True)
        really_there(n, f"b{n}")
    print("\nTHE END:", f"wrong: {'; '.join(wrong)}" if wrong else "all as it should be", flush=True)
except BaseException:
    traceback.print_exc()
time.sleep(1)
open("/proc/sysrq-trigger", "w").write("o")
time.sleep(20)
'''


def main(base: Path, program: Path, kind: str, mode: str = "copy") -> int:
    repo = Path(__file__).resolve().parents[3]
    source = (repo / "lab/small-kernel-vm.py").read_text()
    spec = importlib.util.spec_from_file_location("small_kernel_vm", repo / "lab/small-kernel-vm.py")
    vm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vm)
    text, one = source[source.index("def initrd("):source.index("def start(")], 'next(library.glob("lib-dynload/_ctypes.*.so"))'
    assert text.count(one) == 1
    more = ("_ctypes", "_hashlib", "_socket", "select", "_posixsubprocess", "_json", "zlib", "_struct")       # the libraries of these modules, too
    exec(text.replace(one, f'*(next(library.glob(f"lib-dynload/{{m}}.*.so")) for m in {more})'), vm.__dict__)
    work = Path(tempfile.mkdtemp(prefix="pulled-out."))
    modules = next((base / "usr/lib/modules").glob("*/vmlinuz")).parent
    vm.initrd(base, work / "initrd", GUEST.replace("@KIND@", kind).replace("@MODE@", mode).encode(), {"update-keys.py": program, "exfat.ko": modules / "kernel/fs/exfat/exfat.ko"})
    drives = []
    for n in range(1, 14):
        stick = work / f"stick{n}"
        with stick.open("wb") as f:
            f.truncate(64 << 20)
        subprocess.run([base / "usr/lib64/ld-linux-x86-64.so.2", "--library-path", base / "usr/lib64", base / f"usr/bin/mkfs.{kind}", "-n", f"STICK{n}", stick], check=True, capture_output=True)
        drives += ["-blockdev", f"driver=raw,node-name=stick{n},file.driver=file,file.filename={stick}"]
    p = subprocess.Popen(["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "1500", "-nographic", "-no-reboot", "-net", "none", "-monitor", "none",
                          "-kernel", str(modules / "vmlinuz"), "-initrd", str(work / "initrd"), "-append", "console=ttyS0 quiet loglevel=1 panic=-1", "-serial", "stdio", "-qmp", f"unix:{work}/qmp,server,nowait",
                          "-device", "qemu-xhci,id=x,p2=8,p3=8", *drives], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, restore_signals=False)      # SIGXFSZ stays ignored: see REFUSE
    talk, good, started, end = None, False, False, time.monotonic() + 560
    print(f"# {program.name}, SHA-256 {hashlib.sha256(program.read_bytes()).hexdigest()[:16]}..., `{mode}` onto a stick with {kind}, kernel {modules.name}")

    def ask(command, arguments):
        talk.write(json.dumps({"execute": command, "arguments": arguments}) + "\n")
        talk.flush()
        while not {"return", "error"} & (answer := json.loads(talk.readline())).keys():
            pass
        return answer
    for line in p.stdout:
        line = line.decode(errors="replace").rstrip("\r\n")
        if not (m := re.search(r"HOST: ([\w-]+) (\{.*\})", line)):
            if started := started or line.startswith("1. "):
                print(line, flush=True)
            good |= line == "THE END: all as it should be"
            if line.startswith("THE END"):
                break
        else:
            if talk is None:
                s = socket.socket(socket.AF_UNIX)
                s.connect(f"{work}/qmp")
                talk = s.makefile("rw")
                talk.readline()
                ask("qmp_capabilities", {})
            a = json.loads(m[2])
            if m[1] == "REFUSE":                                        # QEMU cannot write any file, and gives the error to the stick
                resource.prlimit(p.pid, resource.RLIMIT_FSIZE, (1 if a["on"] else resource.RLIM_INFINITY, resource.RLIM_INFINITY))
            elif "error" in (r := ask(m[1], a)):
                print("QEMU:", r["error"]["desc"], flush=True)
        if time.monotonic() > end:
            p.kill()
    p.kill()
    p.wait()
    shutil.rmtree(work)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), *(sys.argv[3:] or ["vfat"])))
