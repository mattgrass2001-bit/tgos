#!/usr/bin/env python3
"""Round 4c, lead check: what does EVERY kernel parameter do to the protections TGOS requires? (effects, not reading)

Boots the TGOS kernel (7.3.5-ogc3.1.fc45, the one in localhost/tgos:0.1.1) directly in QEMU with the Protected Gaming Mode arguments
plus ONE extra word, for every name in the kernel's own __setup and kernel_param tables (evidence/fixes/round4b/verdict/
kernel_params.txt) and in the early-words fixture, with several value forms, plus documented values of the multi-value words. A small
init (static busybox) prints the state of each protection; the sweep compares it with the state without the extra word and asks K-6 and
IO-1 (the real policy code) whether they reject the word. A word that loses a protection and is NOT rejected is a finding.

VIRTUAL hardware: emulated VT-d or AMD-Vi, SeaBIOS (no EFI, no Secure Boot, no TPM), so efi=, the EFI stub's words and the TPM are not
covered here (COVER and the security suite do that), and only protections this CPU and these devices show can be seen to disappear.

usage (tgos-lab): python3 param_sweep.py --iommu intel|amd --out DIR [--workers N] [--only REGEX] [--limit N]
       [--base-extra "WORDS"] [--name NAME]   # words added to every boot, e.g. log_buf_len=16M; NAME of the result files
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
KDIR = Path("/srv/tgos-lab/r4b-verdict/kernel")
PARAMS = REPO / "evidence/fixes/round4b/verdict/kernel_params.txt"
EARLY = next((REPO / "tests/fixtures/kernel").glob("early-words-*.tsv"))
PROTECTED = ("tgos.mode=protected lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 lsm=lockdown,capability,yama,"
             "selinux,bpf,landlock,ima,evm intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1")
QUIET = "console=ttyS0,115200 quiet loglevel=1 panic=-1 rdinit=/init"

INIT = r"""#!/bin/busybox sh
export PATH=/bin
/bin/busybox mkdir -p /proc /sys /dev /d
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/bin/busybox mount -t securityfs s /sys/kernel/security
/bin/busybox mount -t devtmpfs d /dev 2>/dev/null
rd() { v=; read -r v < "$1" 2>/dev/null; [ -n "$v" ] || v='-'; }
exec > /dev/console 2>&1
echo
p() { echo "S:$1=$2"; }
rd /sys/kernel/security/lockdown; p lockdown "$v"
rd /sys/module/module/parameters/sig_enforce; p sig_enforce "$v"
rd /proc/sys/kernel/kexec_load_disabled; p kexec_load_disabled "$v"
rd /sys/kernel/security/lsm; p lsm "$v"
rd /proc/sys/kernel/randomize_va_space; p user_aslr "$v"
n=0; t=
for g in /sys/kernel/iommu_groups/*/type; do [ -e "$g" ] || continue; read -r x < "$g"; n=$((n+1)); case " $t " in *" $x "*) ;; *) t="$t $x";; esac; done
p iommu_groups "$n"; p iommu_types "$(echo $t)"
set -- $(/bin/busybox grep -m1 ' _text$' /proc/kallsyms); a=$1
case "$a" in ffffffff81000000) p kaslr off;; ffffffff*) p kaslr on;; *) p kaslr "?$a";; esac
/bin/busybox dmesg > /d/log 2>/dev/null
has() { /bin/busybox grep -q -E "$1" /d/log && echo yes || echo no; }
p irq_remapping "$(has 'DMAR-IR: Enabled IRQ remapping|AMD-Vi: Interrupt remapping enabled')"
p dma_remapping "$(has 'DMAR: Intel\(R\) Virtualization Technology for Directed|AMD-Vi: (Virtual APIC|Completion-Wait|Found IOMMU|Extended features|Force to disable|Enabling)|perf/amd_iommu')"
p rodata "$(has 'Write protecting the kernel read-only data')"
p nx "$(has 'NX \(Execute Disable\) protection: active')"
p autoinit "$(/bin/busybox grep -m1 -o 'heap alloc:[a-z]*' /d/log)"
f=" $(/bin/busybox grep -m1 ^flags /proc/cpuinfo) "
for x in smep smap umip user_shstk pku xsaves nx; do case "$f" in *" $x "*) p "cpu_$x" yes;; *) p "cpu_$x" no;; esac; done
for x in /sys/devices/system/cpu/vulnerabilities/*; do rd "$x"; p "vuln_${x##*/}" "$v"; done
if /bin/busybox mount -t debugfs d /d 2>/dev/null; then /bin/busybox ls /d >/dev/null 2>&1 && p debugfs mounts; /bin/busybox umount /d; else p debugfs refused; fi
if /bin/busybox dd if=/dev/mem of=/dev/null bs=4096 count=1 skip=256 2>/dev/null; then p devmem OPEN; else p devmem refused; fi
p ima "$(/bin/busybox head -c 60 /sys/kernel/security/ima/ascii_runtime_measurements 2>/dev/null | /bin/busybox cut -d' ' -f1-3 | /bin/busybox cut -c1-3,44-60)"
p cpus "$(/bin/busybox nproc)"
p END 1
/bin/busybox reboot -f
"""

# documented values of words that take keywords (Documentation/admin-guide/kernel-parameters.txt v7.3)
KEYWORDS = {
    "acpi": "off ht noirq rsdt strict copy_dsdt nocmcff force", "apic": "debug verbose quiet", "lapic": "notscdeadline",
    "pci": "off noacpi conf1 conf2 nommconf bios nobios nosort routeirq norom nobar assign-busses lastbus=0 nocrs use_crs use_e820 no_e820 "
           "skip_isa_align noearly noari noats nodomains realloc=off realloc noaer nomsi noatomics big_root_window nofpci pcie_bus_safe "
           "pcie_bus_perf ecrc=off hpiosize=0 resource_alignment=0 disable_acs_redir=pci:0:0 config_acs=0000000@pci:0:0",
    "pcie_ports": "native dpc-native compat auto", "pcie_aspm": "off force", "pcie_pme": "nomsi", "pcie_port_pm": "off force",
    "hpet": "disable force verbose", "idle": "poll halt nomwait", "tsc": "reliable noirqtime unstable nowatchdog recalibrate",
    "mce": "off no_cmci dont_log_ce ignore_ce nobootlog bios_cmci_threshold recovery", "numa": "off fake=2 noacpi nohmat",
    "swiotlb": "noforce force 0 1", "percpu_alloc": "page embed", "nosmt": "force", "possible_cpus": "0 1 2", "nr_cpus": "0 1 2",
    "maxcpus": "0 1 2", "iommu": "off force noforce biomerge panic nopanic merge nomerge soft pt nopt usedac memaper noagp",
    "intel_iommu": "on off igfx_off strict sp_off sm_on sm_off tboot_noforce", "amd_iommu": "off fullflush force_enable force_isolation "
    "pgtbl_v1 pgtbl_v2 irtcachedis nohugepages v2_pgsizes_only", "amd_iommu_intr": "legacy vapic", "intremap": "on off nosid no_x2apic_optout nopost",
    "clocksource": "tsc hpet jiffies acpi_pm", "acpi_osi": "Linux !* !", "acpi_sleep": "nonvs s3_bios", "fw_devlink": "off permissive on rpm",
    "video": "efifb:off efifb:base:0x10000000 vesafb:off", "efi": "noruntime nosoftreserve novamap debug", "earlycon": "uart8250,io,0x3f8 efifb",
    "kgdboc": "ttyS0", "kho": "on off", "liveupdate": "on", "driver_async_probe": "* iommu", "mitigations": "off auto auto,nosmt",
    "init_on_alloc": "0", "init_on_free": "0 1", "randomize_kstack_offset": "off on", "vsyscall": "none xonly emulate", "page_alloc.shuffle": "0 1",
    "preempt": "none voluntary full lazy", "debugfs": "on no-mount off", "hash_pointers": "never always auto", "lockdown": "none confidentiality",
    "console": "uart8250,io,0x3f8", "trace_instance": "x x@0x8000000:1M", "initcall_blacklist": "pci_iommu_init", "fips": "0 1",
    "acpi_apic_instance": "0 1 2 9", "memmap": "1M$0x8000000 exactmap", "mem": "400M nopentium", "cgroup_disable": "memory cpu pids io",
    "reboot": "pci acpi bios", "memory_corruption_check": "0 1", "hugepagesz": "2M 1G", "hugepages": "4", "kernelcore": "100M mirror",
    "thermal.off": "1", "security": "selinux apparmor none", "lsm": "yama lockdown,yama,bpf",
}


def words() -> list[str]:
    out, seen = [], set()

    def add(w):
        if w not in seen:
            seen.add(w)
            out.append(w)
    names = []
    for ln in PARAMS.read_text().splitlines():
        f = ln.split("\t")
        if ln.startswith("#") or len(f) < 3:
            continue
        names.append((f[0], f[2]))
    for ln in EARLY.read_text().splitlines():
        if ln and not ln.startswith("#"):
            names.append(("early-word", ln.split("\t")[2].split("=")[0]))
    for kind, name in names:
        base = name.rstrip("=")
        if not name.endswith("="):
            add(base)
        for v in (("0", "1", "off", "on") if kind != "param" else ("0", "1", "N")):
            add(f"{base}={v}")
    for k, vs in KEYWORDS.items():
        for v in vs.split():
            add(f"{k}={v}")
    return out


def build_initramfs(d: Path) -> Path:
    root = d / "root"
    (root / "bin").mkdir(parents=True)
    (root / "init").write_text(INIT)
    (root / "init").chmod(0o755)
    (root / "bin/busybox").write_bytes(Path("/usr/bin/busybox").read_bytes())
    (root / "bin/busybox").chmod(0o755)
    (root / "dev").mkdir()
    subprocess.run(["mknod", str(root / "dev/console"), "c", "5", "1"], check=True)
    img = d / "initramfs.cpio"
    subprocess.run(f"cd {root} && find . | cpio -o -H newc --quiet > {img}", shell=True, check=True)
    return img


def boot(args, img: Path, d: Path, word: str) -> dict:
    log = d / f"log-{os.getpid()}-{abs(hash(word))}-{time.monotonic_ns()}"
    iommu = (["-device", "intel-iommu,intremap=on,caching-mode=on"] if args.iommu == "intel" else
             ["-device", "amd-iommu,intremap=on,dma-remap=on"])
    cmd = ["nice", "-n", "15", "qemu-system-x86_64", "-enable-kvm", "-machine", "q35,kernel-irqchip=split", *iommu, "-cpu", "host", "-smp", "2", "-m",
           "512", "-kernel", str(KDIR / "vmlinuz"), "-initrd", str(img), "-append", f"{QUIET} {args.base_extra} {PROTECTED} {word}".strip(), "-display", "none",
           "-serial", f"file:{log}", "-no-reboot", "-nic", "none", "-device", "virtio-rng-pci", "-device", "qemu-xhci"]
    t = time.monotonic()
    try:
        subprocess.run(cmd, timeout=args.timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = "exit"
    except subprocess.TimeoutExpired:
        end = "timeout"
    text = log.read_bytes().decode("utf-8", "replace").replace("\r", "") if log.exists() else ""
    log.unlink(missing_ok=True)
    st = dict(m.split("=", 1) for m in re.findall(r"^S:(.*)$", text, re.M) if "=" in m)
    if "END" not in st:
        panic = re.search(r"(Kernel panic.*|BUG:.*|RIP:.*)", text)
        st = {"BOOT": f"no ({end}{'; ' + panic.group(1)[:90] if panic else ''}; {len(st)} of the state lines)"}
    st["seconds"] = f"{time.monotonic() - t:.1f}"
    return st


def rejected(word: str) -> list[str]:
    """Which gating checks' measured-line rules reject the word on the protected line."""
    from tgos.policy import cmdline as kcmd
    cmd = kcmd.parse(f"BOOT_IMAGE=(hd0,gpt2)/vmlinuz {PROTECTED} {word}")
    hit = []
    if kcmd.k6_findings(cmd).gating:
        hit.append("K-6")
    if (kcmd.iommu_allowlist_violations(cmd) or kcmd.iommu_prevented(cmd) or not kcmd.passthrough_disabled(cmd) or kcmd.bootconfig_requested(cmd)
            or cmd.malformed):
        hit.append("IO-1")
    return hit


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iommu", choices=("intel", "amd"), default="intel")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--timeout", type=int, default=40)
    ap.add_argument("--only")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--base-extra", default="")
    ap.add_argument("--name")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    a.name = a.name or f"param_sweep-{a.iommu}"
    with tempfile.TemporaryDirectory(dir="/srv/tgos-lab", prefix="sweep.") as td:
        d = Path(td)
        img = build_initramfs(d)
        bases = [boot(a, img, d, "") for _ in range(3)]
        base = {k: v for k, v in bases[0].items() if k != "seconds" and all(b.get(k) == v for b in bases)}
        print("baseline:", json.dumps(base, indent=1), flush=True)
        if "END" not in base:
            return 2
        todo = [w for w in words() if not a.only or re.search(a.only, w)][:a.limit]
        print(f"{len(todo)} words, {a.workers} at a time", flush=True)
        rows, t0 = [], time.monotonic()

        def one(w):
            st = boot(a, img, d, w)
            if "BOOT" in st or any(st.get(k) != v for k, v in base.items()):
                st = boot(a, img, d, w)                            # a difference must be reproducible
            diff = {"BOOT": st["BOOT"]} if "BOOT" in st else {k: st.get(k, "(absent)") for k in base if st.get(k) != base[k]}
            return w, diff, st.get("seconds")
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for i, (w, diff, sec) in enumerate(ex.map(one, todo), 1):
                rows.append({"word": w, "diff": diff, "seconds": sec, "rejected_by": rejected(w)})
                if i % 250 == 0:
                    print(f"{i}/{len(todo)} after {time.monotonic() - t0:.0f} s", flush=True)
    (a.out / f"{a.name}.json").write_text(json.dumps({"baseline": base, "protected": PROTECTED, "rows": rows}, indent=0))
    lines = [f"# param_sweep.py --iommu {a.iommu}: {len(rows)} words, one per boot of the TGOS kernel (VIRTUAL hardware), {time.monotonic() - t0:.0f} s",
             f"# protected line: {PROTECTED}" + (f"; on every boot also: {a.base_extra}" if a.base_extra else ""), "# baseline (no extra word): " + json.dumps(base), ""]
    changed = [r for r in rows if r["diff"]]
    for title, sel in (("LOSES OR CHANGES A STATE AND NO RULE REJECTS IT", [r for r in changed if not r["rejected_by"] and "BOOT" not in r["diff"]]),
                       ("DOES NOT BOOT TO THE INIT AND NO RULE REJECTS IT", [r for r in changed if not r["rejected_by"] and "BOOT" in r["diff"]]),
                       ("changes a state, rejected", [r for r in changed if r["rejected_by"]])):
        lines += [f"== {title}: {len(sel)}"] + [f"  {r['word']:<42} {','.join(r['rejected_by']) or '-':<9} "
                                               + "; ".join(f"{k}: {base.get(k, '')} -> {v}" if k != "BOOT" else v for k, v in r["diff"].items()) for r in sel] + [""]
    lines.append(f"== no visible effect: {len(rows) - len(changed)} words")
    (a.out / f"{a.name}.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
