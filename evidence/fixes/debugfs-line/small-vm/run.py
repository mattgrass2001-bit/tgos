#!/usr/bin/python3
"""Does a PC start that has a line for debugfs in /etc/fstab (KI-550, E-920)? The base's own kernel and systemd in small VMs, with the memory guard that refuses debugfs in Protected Gaming Mode (D-348).
It needs QEMU, gcc, `backports.zstd` before Python 3.14 and a base unpacked by tools/unpack-base.py, no KVM and no root.

    python3 evidence/fixes/debugfs-line/small-vm/run.py BASE [OUTPUT]     exit 0: every start ended as expected. OUTPUT keeps what the VMs said

Each VM's only programs are systemd with its reader of /etc/fstab, mount and Python. So this shows what systemd does with such a line, and nothing about the rest of the system.
"""
import importlib.util
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
UNITS = REPO / "image/files/usr/lib/systemd/system"
spec = importlib.util.spec_from_file_location("memory_guard_vm", REPO / "lab/memory-guard-vm.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

LINE = "debugfs /sys/kernel/debug debugfs defaults 0 0"
LINES = {
    "a line": LINE,
    "a line with nofail": "debugfs /sys/kernel/debug debugfs defaults,nofail 0 0",
    "a line, and one for tracefs below it": f"{LINE}|tracefs /sys/kernel/debug/tracing tracefs defaults 0 0",
    "a line that mounts when somebody looks": "debugfs /sys/kernel/debug debugfs x-systemd.automount 0 0",
    "a line, and one for tracefs below it that mounts when somebody looks": f"{LINE}|tracefs /sys/kernel/debug/tracing tracefs x-systemd.automount 0 0",
    "a line for another folder": "debugfs /debug debugfs defaults 0 0",
    "a line, and one that shows a part of it at another folder": f"{LINE}|/sys/kernel/debug/tracing /debug none bind 0 0",
    "no line": "",
}
STARTS, STOPS = "starts", "EMERGENCY MODE"
# line -> what comes of it: Protected Gaming Mode without the repair, with it, General Mode with it
EXPECTED = {
    "a line": (STOPS, STARTS, f"{STARTS}, debugfs is there"),
    "a line with nofail": (STARTS, STARTS, f"{STARTS}, debugfs is there"),
    "a line, and one for tracefs below it": (STOPS, STARTS, f"{STARTS}, debugfs is there, tracefs below it"),
    "a line that mounts when somebody looks": (STARTS, STARTS, f"{STARTS}, debugfs is there"),
    "a line, and one for tracefs below it that mounts when somebody looks": (STOPS, STARTS, f"{STARTS}, debugfs is there, tracefs below it"),
    "a line for another folder": (STOPS, STOPS, f"{STARTS}, debugfs is there"),
    "a line, and one that shows a part of it at another folder": (STOPS, STOPS, f"{STARTS}, debugfs is there, tracefs below it"),
    "no line": (STARTS, STARTS, f"{STARTS}, debugfs is there"),
}
PROTECTED = guard.WORDS
DROP_INS = tuple(f"sys-kernel-debug{below}.{kind}.d" for below in ("", "-") for kind in ("mount", "automount"))
# whether each file is needed: a start in Protected Gaming Mode without it
WITHOUT = {"sys-kernel-debug.mount.d": "a line", "sys-kernel-debug-.mount.d": "a line, and one for tracefs below it", "sys-kernel-debug-.automount.d": "a line, and one for tracefs below it that mounts when somebody looks"}
INIT = r'''#!/usr/bin/python3 -I
import ctypes, os, re, subprocess, sys
libc = ctypes.CDLL(None, use_errno=True)

def power_off():
    libc.sync()
    libc.reboot(0x4321FEDC)

if sys.argv[1:] == ["ended"]:                                                   # started by systemd, at the end of the start or in place of the emergency shell
    show = lambda unit: subprocess.run(["/usr/bin/systemctl", "show", "-p", "ActiveState,SubState,Result,ConditionResult", "--value", unit], capture_output=True, text=True, timeout=60).stdout.split()
    looked = subprocess.run(["/usr/bin/python3", "-I", "-c", "import os; os.listdir('/sys/kernel/debug')"], capture_output=True, text=True, timeout=60)
    print("somebody looks into the folder:", looked.stderr.strip().rsplit("\n")[-1] or "yes", flush=True)
    mounted = [line.split()[1] for line in open("/proc/self/mounts") if line.split()[2] in ("debugfs", "tracefs")]
    print("mounted:", " ".join(mounted) or "nothing", flush=True)
    for unit in ("sys-kernel-debug.mount", "sys-kernel-debug-tracing.mount"):
        print(f"{unit}:", *show(unit), flush=True)
    power_off()
if sys.argv[1:] == ["emergency"]:
    print("EMERGENCY MODE", flush=True)
    power_off()

for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/run"), ("cgroup2", "/sys/fs/cgroup"), ("bpf", "/sys/fs/bpf"), ("securityfs", "/sys/kernel/security")):
    os.makedirs(where, exist_ok=True)
    if libc.mount(b"none", where.encode(), kind.encode(), 0, None):
        print("cannot mount", kind, os.strerror(ctypes.get_errno()))
words = open("/proc/cmdline").read()
if "tgos.mode=protected" in words:
    libc.prctl(24, 17, 0, 0, 0)                                                 # PR_CAPBSET_DROP, CAP_SYS_RAWIO: D-129
    print("the guard: exit", subprocess.run(["/tgos-memory-guard"], timeout=300).returncode, flush=True)
os.makedirs("/etc/systemd/system", exist_ok=True)
with open("/etc/fstab", "w") as f:
    f.write(open("/fstab").read())
open("/etc/machine-id", "w").write("0123456789abcdef0123456789abcdef\n")
open("/etc/os-release", "w").write("NAME=small\nID=small\n")
os.makedirs("/debug", exist_ok=True)
unit = lambda name, text: open(f"/etc/systemd/system/{name}", "w").write(text)
unit("default.target", "[Unit]\nRequires=sysinit.target\nWants=ended.service\nAfter=sysinit.target\n")
service = "[Unit]\nDefaultDependencies=no\nAfter=%s\n[Service]\nType=oneshot\nStandardOutput=tty\nStandardError=tty\nTTYPath=/dev/console\nExecStart=/usr/bin/python3 -I /init %s\n"
unit("ended.service", service % ("sysinit.target local-fs.target", "ended"))
unit("emergency.service", service % ("", "emergency"))
os.makedirs("/usr/lib/systemd/system/sysinit.target.wants")
os.symlink("../sys-kernel-debug.mount", "/usr/lib/systemd/system/sysinit.target.wants/sys-kernel-debug.mount")     # as in the base
os.execv("/usr/lib/systemd/systemd", ["/usr/lib/systemd/systemd", "--show-status=no", "--log-target=console", "--log-level=notice"])
'''


def files(base: Path) -> dict:
    """systemd with its reader of /etc/fstab, mount, and the units of a start up to the file systems."""
    programs = [base / f for f in ("usr/lib/systemd/systemd", "usr/lib/systemd/systemd-executor", "usr/lib/systemd/system-generators/systemd-fstab-generator", "usr/bin/mount", "usr/bin/umount", "usr/bin/systemctl")]
    found = {str(p.relative_to(base)): p for p in programs}
    libraries = [base / "usr/lib64" / f for f in ("libmount.so.1", "libseccomp.so.2", "libselinux.so.1")]
    for p in programs + libraries:
        said = subprocess.run([base / "usr/lib64/ld-linux-x86-64.so.2", "--library-path", f"{base}/usr/lib64:{base}/usr/lib64/systemd", "--list", p], capture_output=True, text=True, check=True).stdout
        found |= {str(Path(lib).relative_to(base)): Path(lib) for lib in re.findall(r"=> (/\S+)", said)}
    found |= {str(p.relative_to(base)): p for p in libraries}
    for name in ("sysinit.target", "local-fs.target", "local-fs-pre.target", "emergency.target", "shutdown.target", "umount.target", "sys-kernel-debug.mount", "sys-kernel-tracing.mount", "-.slice", "system.slice"):
        if (unit := base / "usr/lib/systemd/system" / name).is_file():
            found[f"usr/lib/systemd/system/{name}"] = unit
    return found


def start(base: Path, kernel: Path, folder: Path, title: str, words: str, repair: tuple) -> str:
    more = files(base) | {"tgos-memory-guard": folder / "tgos-memory-guard", "fstab": (LINES[title].replace("|", "\n") + "\n").encode()}
    for d in repair:
        more |= {f"usr/lib/systemd/system/{d}/{f.name}": f for f in (UNITS / d).glob("*.conf")}
    archive = folder / re.sub(r"\W", "-", f"{title} {words[:20]} {sum(1 << DROP_INS.index(d) for d in repair)}")
    guard.vm.initrd(base, archive, INIT.encode(), more)
    try:
        said = re.sub(r"\x1b\[[0-9;:]*m", "", guard.vm.start(kernel, archive, words))
        return "\n".join(line for line in said.splitlines() if "is marked executable" not in line) + "\n"          # every file of the archive is
    finally:
        archive.unlink()


def ended(said: str) -> str:
    if "\nEMERGENCY MODE\n" in said:
        return STOPS
    if not (m := re.search(r"^mounted: (.*)$", said, re.M)):
        return "?"
    return ", ".join([STARTS] + ["debugfs is there"] * bool({"/sys/kernel/debug", "/debug"} & set(m[1].split())) + ["tracefs below it"] * ("/sys/kernel/debug/tracing" in m[1].split()))


def main() -> int:
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    base = Path(sys.argv[1]).resolve()
    kernel, = (base / "usr/lib/modules").glob("*/vmlinuz")
    ways = {"Protected Gaming Mode, before the repair": (PROTECTED, ()), "Protected Gaming Mode": (PROTECTED, DROP_INS), "General Mode": ("tgos.mode=general", DROP_INS)}
    out, wrong = [], 0
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        guard.build(base, kernel, folder)
        ways |= {f"Protected Gaming Mode, without {d}": (PROTECTED, tuple(x for x in DROP_INS if x != d)) for d in WITHOUT}
        asked = [(title, way) for title in LINES for way in list(ways)[:3]] + [(title, f"Protected Gaming Mode, without {d}") for d, title in WITHOUT.items()]
        with ThreadPoolExecutor(4) as pool:
            answers = pool.map(lambda one: start(base, kernel, folder, one[0], *ways[one[1]]), asked)
            for (title, way), said in zip(asked, answers):
                got, wanted = ended(said), EXPECTED[title][list(ways).index(way)] if way in list(ways)[:3] else STOPS
                wrong += got != wanted
                out.append((f"{'as expected' if got == wanted else 'WRONG'}: {title}: {way}: {got}", said))
                print(out[-1][0], flush=True)
    if len(sys.argv) == 3:
        Path(sys.argv[2]).write_text("\n".join(line for line, _ in out) + "\n" + "".join(f"\n=== {line}\n{said[max(said.find(chr(10) + 'the guard'), 0):].strip()}\n" for line, said in out))
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
