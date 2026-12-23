#!/usr/bin/python3
"""Start the base's own kernel in a small VM and see who can read whose memory, before the memory guard is in and after (KI-385, D-345). It takes about half a minute, and it needs neither KVM nor
root nor an installed system: only QEMU (`qemu-system-x86_64`), gcc with the kernel's headers, Python's module `backports.zstd` before Python 3.14, 2 GB of memory and a base unpacked by
tools/unpack-base.py. The guard is built here for that kernel, as image/build/build-initramfs.sh builds it for the image.

    python3 lab/memory-guard-vm.py BASE [OUTPUT]     exit 0: every answer is the expected one. OUTPUT keeps what the VM said

This shows what the kernel does, and nothing about the system around it: that are the VM case `memory-of-games` in lab/edge-cases.py and the tests with Proton.
"""
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORDS = "tgos.mode=protected lockdown=integrity sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 proc_mem.force_override=ptrace"
spec = importlib.util.spec_from_file_location("small_kernel_vm", REPO / "lab/small-kernel-vm.py")
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)

WAYS, LOOK = ("process_vm_readv", "/proc/PID/mem", "attach", "take a file"), "look at its maps"
# who asks: can it reach the memory without the guard, and with it; and the maps, which crash reports read
WHO = {
    "a program of the same account": (False, False, True), "a program of another account": (False, False, False), "root": (True, False, True),
    "a program of the same account, the game in a container": (True, False, True), "root, the game in a container": (True, False, True),
    "root as Easy Anti-Cheat's service": (True, True, True), "a program in a group with the service's name": (False, False, True), "root in a group with another name": (True, False, True),
    "a debugger, a program that it started": (True, True, True), "root's debugger, a program that it started as root": (True, True, True),
    "a program that the game named (Wine's server)": (True, True, True), "a program that the game did not name": (False, False, True),
    "a program everybody named": (True, True, True), "root, everybody named": (True, False, True),
}
CLOSED, NOT_ALLOWED = {way: "EACCES" if way == "/proc/PID/mem" else "EPERM" for way in (*WAYS, LOOK)} | {LOOK: "EACCES"}, "EPERM"


def expected() -> dict:
    """Every line that the VM should say: what was tried -> the answer."""
    def ways(when, who, open_, maps):
        return {f"{when}: {who}: {way}": "yes" if (maps if way == LOOK else open_) else CLOSED[way] for way in (*WAYS, LOOK)}
    lines = {}
    for when in ("before", "after", "ptrace_scope 0"):                          # 0: root lets every program of an account read every other one of it; with the guard that changes nothing
        for who, (without, closed, maps) in WHO.items():
            lines |= ways(when, who, without if when == "before" else closed, maps)
        lines |= {f"{when}: root: attach to the first process": "yes" if when == "before" else NOT_ALLOWED, f"{when}: root: the kernel's own view of all memory": "Operation not permitted",
                  f"{when}: root: tracefs": "yes"} | {f"{when}: root: debugfs{way}": "yes" if when == "before" else NOT_ALLOWED for way in ("", ", the newer way", ", with mounts of its own")}
    lines |= {"the guard": "exit 0", "the guard, once more": "0", "root: debugfs, mounted before the guard": "yes", "the guard, once more, where the first process sees debugfs": "1", "root: the guard's own programs, by their numbers": "4"}
    for i in "1234":
        lines |= {f"root: take out program {i}": NOT_ALLOWED, f"root: put program {i} in again so that groups below can have their own instead": NOT_ALLOWED, f"root: put that one in the place of program {i}": "ENOENT"}
    lines |= {"root: a program for another question of the kernel": "yes", "root: put that one in": "yes", "root: take that one out": NOT_ALLOWED, "root: a program that answers for security_bpf()": NOT_ALLOWED}
    lines |= {f"root: a program beside the guard's for {hook}": NOT_ALLOWED for hook in ("ptrace_access_check", "sb_kern_mount", "bpf", "bpf_prog_load")}
    lines |= {"root: a program of the other kind for the same question, which says yes": "yes", "root: a program that answers for security_ptrace_access_check() with 0": "yes",
              "root: a program that answers for security_ptrace_access_check() with 1": "yes", "root: the kernel's hooks switched off": "ENOTSUP"}
    for when in ("with it", "after all that", "without the file system of the groups"):
        lines |= ways(when, "root", False, True)
    del lines[f"with it: root: {LOOK}"]
    lines |= {"read-only memory: a debugger writes to the program that it follows": "yes", "read-only memory: a program writes to its own": "EIO"}       # without the word: yes, twice
    return lines | {"tgos-kernel-guards": "0", "umount": "yes"}


def judge(said: str) -> list:
    """What is wrong in the VM's output."""
    got, wrong = {}, [] if "\nTHE END\n" in said else ["the VM did not come to its end"]
    for line in said.splitlines():
        if m := re.fullmatch(r"(.+): ([^:]+)", line):
            got.setdefault(m[1], set()).add(m[2].split(",")[0])
    return wrong + [f"{what}: {' and '.join(sorted(got.get(what, ['no answer'])))}, not {answer}" for what, answer in expected().items() if answer not in got.get(what, set()) or what != "tgos-kernel-guards" and len(got[what]) > 1]


def build(base: Path, kernel: Path, folder: Path) -> Path:
    header = subprocess.run([sys.executable, "-I", REPO / "image/build/memory-guard.py", kernel, vm.GUARDS], stdout=subprocess.PIPE, check=True).stdout
    (folder / "memory-guard.h").write_bytes(header)
    program = folder / "tgos-memory-guard"
    subprocess.run(["gcc", "-O2", "-Wall", "-Wextra", "-Werror", "-I", folder, "-o", program, REPO / "image/build/memory-guard.c"], check=True)
    return program


def main() -> int:
    if len(sys.argv) not in (2, 3) or not shutil.which("qemu-system-x86_64"):
        raise SystemExit(__doc__)
    base = Path(sys.argv[1])
    kernel, = (base / "usr/lib/modules").glob("*/vmlinuz")
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        vm.initrd(base, folder / "initrd", (REPO / "lab/guest/memory-guard-init.py").read_bytes(), {"tgos-memory-guard": build(base, kernel, folder)})
        said = vm.start(kernel, folder / "initrd", WORDS)
    wrong = judge(said)
    verdict = f"{len(wrong)} WRONG\n  " + "\n  ".join(wrong) if wrong else f"all {len(expected())} answers are the expected ones"
    print(verdict)
    if len(sys.argv) == 3:
        Path(sys.argv[2]).write_text(f"=== {verdict}\n{said[max(said.find(chr(10) + 'kernel '), 0):].strip()}\n")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
