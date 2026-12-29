#!/usr/bin/python3
"""Which of several sysctl.* words counts, and which spellings of yes and no does the kernel take? Start the base's own kernel in a small VM with each line, read the values that it has then, and
compare them with what PM-1 says (tgos.policy.cmdline.missing_words). It needs what two-blacklists.py needs.

    PYTHONPATH=src python3 last-number.py REPOSITORY BASE     exit 0: the kernel and PM-1 agree each time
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
import ctypes, os
libc = ctypes.CDLL(None, use_errno=True)
for kind, where in (("proc", "/proc"), ("sysfs", "/sys")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
for name in ("yama/ptrace_scope", "kptr_restrict", "dmesg_restrict", "perf_event_paranoid", "unprivileged_bpf_disabled", "kexec_load_disabled"):
    file = "/proc/sys/kernel/" + name                                         # without Yama there is no ptrace_scope
    print("ANSWER sysctl.kernel." + name.replace("/", "."), open(file).read().strip() if os.path.exists(file) else "none", flush=True)
print("ANSWER module.sig_enforce", {"Y": 1, "N": 0}[open("/sys/module/module/parameters/sig_enforce").read().strip()], flush=True)
size = libc.klogctl(10, None, 0)
log = ctypes.create_string_buffer(size)
libc.klogctl(3, log, size)
print("ANSWER iommu.strict", int(b"policy: strict mode (set via kernel command line)" in log.raw), flush=True)
print("ANSWER iommu.passthrough", 0 if b"domain type: Translated (set via kernel command line)" in log.raw else 1, flush=True)
libc.reboot(0x4321FEDC)
'''
YAMA, KPTR, DMESG, PERF, BPF, KEXEC = (f"sysctl.kernel.{n}" for n in ("yama.ptrace_scope", "kptr_restrict", "dmesg_restrict", "perf_event_paranoid", "unprivileged_bpf_disabled", "kexec_load_disabled"))
WANTED = {YAMA: 1, KPTR: 1, DMESG: 1, PERF: 2, BPF: 1, KEXEC: 1, "module.sig_enforce": 1, "iommu.strict": 1, "iommu.passthrough": 0}
LINES = [f"{YAMA}=1 {KPTR}=1 {DMESG}=1 {PERF}=2 {BPF}=1 {KEXEC}=1 module.sig_enforce=1 iommu.strict=1 iommu.passthrough=0",
         f"{YAMA}=1 {YAMA}=0 {KPTR}=2 {KPTR}=0 {DMESG}=1 {DMESG}=0x0 {PERF}=2 {PERF}=-1 {BPF}=1 {BPF}=0 {KEXEC}=1 {KEXEC}=0 module.sig_enforce iommu.strict=y iommu.passthrough=n",
         f"{YAMA}=3 {YAMA}=0 {KPTR}=1 {KPTR}=7 {DMESG}=1 {DMESG}=5 {PERF}=2 {PERF}=x {BPF}=1 {BPF}=2 {KEXEC}=1 {KEXEC}=7 module.sig_enforce=Y iommu.strict=1|x iommu.passthrough=off",
         f"{YAMA}=1 {YAMA}=-1 {KPTR}=0 {KPTR}=2 {DMESG}=0 {DMESG}=1 {PERF}=3 {BPF}=2 {KEXEC}=0 module.sig_enforce= iommu.strict iommu.passthrough=x",
         f"{YAMA}=1 {YAMA}=0z {KPTR}=01 {KPTR} {DMESG}=1 {DMESG}= {PERF}=-1 {PERF}=2 {BPF}=0 {BPF}=1 {KEXEC}=0 {KEXEC}=1 module.sig_enforce=0 iommu.strict=n iommu.passthrough=1",
         f"{YAMA}=7 {YAMA}=2 {YAMA}=1 {YAMA}=0 {KPTR}=1 sysctl/kernel/kptr_restrict=0 {DMESG}=1 {DMESG}=0 {DMESG}=1 {PERF}=0x2 {BPF}=0 {KEXEC}=1 module.sig-enforce=t iommu.strict=on iommu.passthrough=0",
         f"{YAMA}=0 {YAMA}=0x0x1 {KPTR}=0 {KPTR}={1:021} {DMESG}=1 {DMESG}=0x0x0 {PERF}=-1 {PERF}={2:020} sysctl/kernel/unprivileged_bpf_disabled=1 sysctl/kernel/kexec_load_disabled=0x1 module.sig_enforce=on iommu.strict=1 iommu.passthrough=0",
         f"{YAMA}=1 lsm=lockdown,yama,bpf lsm=lockdown,bpf {KPTR}=1 {KPTR}={0:021} {DMESG}=08 {DMESG}=01 {PERF}=2 {PERF}=-{1:019} {BPF}=2 {BPF}=01 {KEXEC}=01 module.sig_enforce=1 iommu.strict=1 iommu.passthrough=0",
         f"{YAMA}=1 lsm=lockdown,bpf lsm=lockdown,yama,bpf lsm {KPTR}=1 {KPTR}=0,1 {DMESG}=1 {DMESG}=0.1 {PERF}=2 {PERF}=-{1:020} {BPF}=1 {KEXEC}=1 module.sig_enforce=1 iommu.strict=1 iommu.passthrough=0"]
kernel, = (BASE / "usr/lib/modules").glob("*/vmlinuz")
agree = True
with tempfile.TemporaryDirectory() as folder:
    archive = Path(folder, "initrd")
    small.initrd(BASE, archive, INIT.encode(), {})
    print(f"{'on the line':<100}{'the kernel has':<16}{'PM-1':<10}")
    for line in LINES:
        answers = dict(re.findall(r"ANSWER (\S+) (-?[0-9]+|none)", small.start(kernel, archive, line)))
        for name, wanted in WANTED.items():
            words = [w for w in line.split() if w.partition("=")[0].replace("/", ".").replace("sig-", "sig_") == name or name == YAMA and w.startswith("lsm")]
            has = answers.get(name)
            missing = bool(cmdline.missing_words(line.split(), [f"{name}={wanted}"]))
            good = has not in (None, "none") and (int(has) >= wanted if name.startswith("sysctl") else int(has) == wanted) and not (name == BPF and has == "2")    # 2 can be set back to 0
            agree &= has is not None and good != missing
            print(f"{' '.join(words):<100}{has or '?':<16}{'missing' if missing else 'there':<10}{'' if good != missing else '  <- NOT THE SAME'}", flush=True)
print("The kernel and PM-1 agree." if agree else "THEY DO NOT AGREE.")
sys.exit(not agree)
