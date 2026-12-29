#!/usr/bin/python3
"""Which spellings of TGOS's kernel parameters does the kernel take? Start the base's own kernel in a small VM with each spelling, ask it for the effect, and compare that with what PM-1 says
(tgos.policy.cmdline.missing_words). It needs what two-blacklists.py needs.

    PYTHONPATH=src python3 spellings.py REPOSITORY BASE     exit 0: the kernel and PM-1 agree each time

`efi=disable_early_pci_dma` is not here: the kernel's EFI stub reads it, and this VM starts without UEFI firmware.
"""
import importlib.util
import re
import sys
import tempfile
from pathlib import Path

from tgos.policy import cmdline

REPO, BASE = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("small", REPO / "lab/small-kernel-vm.py")
small = importlib.util.module_from_spec(spec)
spec.loader.exec_module(small)

INIT = r'''#!/usr/bin/python3 -I
import ctypes, mmap, os
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("securityfs", "/sys/kernel/security")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
page = mmap.mmap(-1, mmap.PAGESIZE, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)          # the kernel never forces a write into a shared page
at = ctypes.addressof(ctypes.c_char.from_buffer(page))
libc.mprotect(ctypes.c_void_p(at), mmap.PAGESIZE, mmap.PROT_READ)
with open("/proc/self/mem", "r+b", buffering=0) as f:
    f.seek(at)
    try:
        f.write(b"x")
        print("ANSWER proc_mem.force_override no", flush=True)          # read-only memory was written to, and nobody is a debugger here
    except OSError:
        print("ANSWER proc_mem.force_override yes", flush=True)
print("ANSWER ima_policy", "yes" if "kernel_version" in open("/sys/kernel/security/ima/ascii_runtime_measurements").read() else "no", flush=True)
print("ANSWER lsm", "yes" if {"yama", "bpf"} <= set(open("/sys/kernel/security/lsm").read().strip().split(",")) else "no", flush=True)
print("ANSWER module_blacklist", "no" if libc.syscall(313, os.open("/e1000e.ko", os.O_RDONLY), b"", 0) == 0 else "yes", flush=True)        # finit_module()
libc.reboot(0x4321FEDC)
'''
WANTED = {"proc_mem.force_override": "proc_mem.force_override=ptrace", "ima_policy": "ima_policy=critical_data", "module_blacklist": "module_blacklist=e1000e", "lsm": "lsm=yama,bpf"}
LINES = [["proc_mem.force_override=ptrace", "ima_policy=critical_data", "module_blacklist=e1000e", "lsm=yama,bpf"],
         ["proc_mem.force_override=never", "ima_policy=tcb|critical_data", "module_blacklist=x,e1000e", "lsm=yama,landlock,bpf"],
         ["proc_mem.force_override=ptrace,x", "ima_policy=critical_data,x", "module_blacklist=e1000e|x", "lsm=yama|bpf"],
         ["proc_mem.force_override=ptrace|x", "ima_policy=tcb", "module_blacklist=e1000e," + "x" * 1018, "lsm=bpf"]]
kernel, = (BASE / "usr/lib/modules").glob("*/vmlinuz")
agree = True
with tempfile.TemporaryDirectory() as folder:
    archive = Path(folder, "initrd")
    small.initrd(BASE, archive, INIT.encode(), {"e1000e.ko": next(kernel.parent.glob("**/e1000e.ko"))})
    print(f"{'the parameter':<44}{'has its effect':<18}{'PM-1':<10}")
    for line in LINES:
        said = small.start(kernel, archive, " ".join(line))
        answers = dict(re.findall(r"ANSWER (\S+) (yes|no)", said))                # the kernel's own messages are on the same console
        for word in line:
            name = word.partition("=")[0]
            missing = bool(cmdline.missing_words([word], [WANTED[name]]))
            agree &= answers.get(name) == ("no" if missing else "yes")
            shown = word if len(word) < 43 else f"{word[:30]}... ({len(word.partition('=')[2])} long)"
            print(f"{shown:<44}{answers.get(name, '?'):<18}{'missing' if missing else 'there':<10}", flush=True)
print("The kernel and PM-1 agree." if agree else "THEY DO NOT AGREE.")
sys.exit(not agree)
