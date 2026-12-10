#!/usr/bin/env python3
"""Made explore-real.log and explore-e044.log next to it (the facts behind param_sweep.py's header): boots the TGOS kernel once
with the REAL protected line (gen-kargs.py output) and once with E-044's typed line, both with lsm.debug, and prints what securityfs
offers (IPE, IMA, EVM), the LSM list, the sysctls and the kernel's LSM messages. Run 2026-12-10, intel IOMMU, VIRTUAL.
usage (tgos-lab): python3 -B explore_boot.py REPO OUTDIR"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO, OUT = Path(sys.argv[1]), Path(sys.argv[2])
KDIR = Path("/srv/tgos-lab/r4b-verdict/kernel")
OLD = ("tgos.mode=protected lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 lsm=lockdown,capability,yama,"
       "selinux,bpf,landlock,ima,evm intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1")
QUIET = "console=ttyS0,115200 quiet loglevel=1 panic=-1 rdinit=/init"
INIT = r"""#!/bin/busybox sh
export PATH=/bin
/bin/busybox mkdir -p /proc /sys /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mount -t securityfs s /sys/kernel/security
/bin/busybox mount -t devtmpfs d /dev 2>/dev/null
exec > /dev/console 2>&1
echo "X: cmdline: $(/bin/busybox cat /proc/cmdline)"
echo "X: lsm: $(/bin/busybox cat /sys/kernel/security/lsm)"
echo "X: securityfs:"; /bin/busybox ls -la /sys/kernel/security
echo "X: ipe:"; /bin/busybox ls -laR /sys/kernel/security/ipe 2>&1
for f in /sys/kernel/security/ipe/*; do [ -f "$f" ] && echo "X: $f = $(/bin/busybox cat $f 2>&1)"; done
echo "X: integrity:"; /bin/busybox ls -laR /sys/kernel/security/integrity 2>&1 | /bin/busybox head -40
echo "X: evm = $(/bin/busybox cat /sys/kernel/security/evm 2>&1)"
echo "X: ima count = $(/bin/busybox cat /sys/kernel/security/ima/runtime_measurements_count 2>&1)"
echo "X: ima list:"; /bin/busybox head -5 /sys/kernel/security/ima/ascii_runtime_measurements 2>&1
echo "X: ima policy:"; /bin/busybox cat /sys/kernel/security/ima/policy 2>&1 | /bin/busybox head
for s in yama/ptrace_scope kptr_restrict dmesg_restrict unprivileged_bpf_disabled perf_event_paranoid kexec_load_disabled randomize_va_space; do echo "X: $s = $(/bin/busybox cat /proc/sys/kernel/$s 2>&1)"; done
echo "X: dmesg:"; /bin/busybox dmesg | /bin/busybox grep -i -E 'lsm|ipe|ima|evm|integrity|landlock|yama|selinux|bpf|lockdown|sysctl|Unknown kernel|security' | /bin/busybox head -80
/bin/busybox reboot -f
"""


def real_line(td: Path) -> tuple[str, dict]:
    kver = next(ln.split()[2] for ln in (KDIR / "config").read_text().splitlines()[:5] if ln.startswith("# Linux/"))
    mod = td / "modules" / kver
    mod.mkdir(parents=True)
    (mod / "vmlinuz").symlink_to(KDIR / "vmlinuz")
    (mod / "config").symlink_to(KDIR / "config")
    subprocess.run([sys.executable, "-B", str(REPO / "image/build/gen-kargs.py"), "--conf", str(REPO / "data/protected-kargs.conf"),
                    "--modules", str(td / "modules"), "--out", str(td / "kargs.toml"), "--report", str(td / "report.json")],
                   check=True, stdout=subprocess.DEVNULL)
    rep = json.loads((td / "report.json").read_text())
    return " ".join(rep["kargs"]), rep


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/srv/tgos-lab", prefix="explore.") as t:
        td = Path(t)
        line, rep = real_line(td)
        print("gen-kargs report:", json.dumps({k: rep[k] for k in ("kernel", "config_lsm", "lsm", "notes")}))
        print("REAL:", line)
        root = td / "root"
        (root / "bin").mkdir(parents=True)
        (root / "init").write_text(INIT)
        (root / "init").chmod(0o755)
        (root / "bin/busybox").write_bytes(Path("/usr/bin/busybox").read_bytes())
        (root / "bin/busybox").chmod(0o755)
        (root / "dev").mkdir()
        subprocess.run(["mknod", str(root / "dev/console"), "c", "5", "1"], check=True)
        img = td / "initramfs.cpio"
        subprocess.run(f"cd {root} && find . | cpio -o -H newc --quiet > {img}", shell=True, check=True)
        for name, prot in (("real", line), ("e044", OLD)):
            log = OUT / f"explore-{name}.log"
            cmd = ["nice", "-n", "15", "qemu-system-x86_64", "-enable-kvm", "-machine", "q35,kernel-irqchip=split", "-device",
                   "intel-iommu,intremap=on,caching-mode=on", "-cpu", "host", "-smp", "2", "-m", "512", "-kernel", str(KDIR / "vmlinuz"),
                   "-initrd", str(img), "-append", f"{QUIET} {prot} lsm.debug", "-display", "none", "-serial", f"file:{log}",
                   "-no-reboot", "-nic", "none", "-device", "virtio-rng-pci", "-device", "qemu-xhci"]
            try:
                subprocess.run(cmd, timeout=40, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                print(name, "TIMEOUT")
            print(f"===== {name} =====")
            print(log.read_bytes().decode("utf-8", "replace").replace("\r", ""))
    return 0


sys.exit(main())
