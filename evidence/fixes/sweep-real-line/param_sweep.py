#!/usr/bin/env python3
"""Re-check of E-044 on TGOS's REAL protected line: what does every kernel parameter do to the protections TGOS requires?

A copy of evidence/fixes/round4c/lead/param_sweep.py (E-044). Boots the TGOS kernel (7.3.5-ogc3.1.fc45) directly in QEMU with
the Protected Gaming Mode arguments plus ONE extra word, for every name in the kernel's own __setup and kernel_param tables
(evidence/fixes/round4b/verdict/kernel_params.txt) and in the early-words fixture, with several value forms, plus documented
values of the multi-value words. A small init (static busybox) prints the state of each protection; the sweep compares it with
the state without the extra word and asks K-6 and IO-1 (the real policy code) whether they reject the word. A word that loses a
protection and is NOT rejected is a finding.

WHAT CHANGED FROM E-044, AND WHY
 1. The baseline line. E-044 booted a line typed in by hand (E044_PROTECTED below). TGOS boots another one: data/protected-
    kargs.conf with @LSM@ resolved by image/build/gen-kargs.py, which adds efi=disable_early_pci_dma, has
    lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe instead of lsm=lockdown,capability,yama,selinux,bpf,landlock,ima,evm,
    and sets five more sysctls (kernel.yama.ptrace_scope, kptr_restrict, dmesg_restrict, unprivileged_bpf_disabled,
    perf_event_paranoid). On this kernel the difference is visible: E-044's line leaves IPE off (lsm.debug: "skip disabled LSM
    cmdline:ipe"), kptr_restrict at 0 and unprivileged_bpf_disabled at 2 (trial/explore-e044.log against trial/explore-real.log,
    made by trial/explore_boot.py). So E-044 measured every word against another state
    than TGOS's, and words that touch the LSM list, IMA/EVM/IPE or those sysctls could be misjudged. This copy runs
    gen-kargs.py itself on the config of the kernel it boots (KDIR/config, laid out as gen-kargs.py reads /usr/lib/modules)
    and boots exactly the kargs it generates, in their order: the line of the image's kargs.d, never typed in. The line is
    also compared with /proc/cmdline of the installed 0.1.6 (evidence/M5/0.1.6/iso/tgos-iso-install.txt).
 2. The probe (INIT) also prints the five sysctls, IPE's state (on 7.3.5 /sys/kernel/security/ipe offers enforce,
    success_audit, new_policy and policies/; the kernel has no boot policy, CONFIG_IPE_BOOT_POLICY="", and TGOS ships none),
    EVM's state and the number of IMA measurements. A word that lowers or removes one of them is a changed state like any
    other loss. Note: 'integrity' is no LSM of this kernel (lsm.debug: "available LSMs: lockdown(E),capability,selinux,tomoyo,
    apparmor,yama,bpf,landlock,ipe,ima,evm"); IMA and EVM are enabled last whatever lsm= says, and the lsm state shows them.
 3. K-6 and IO-1 are asked about the word on the REAL line (rejected(), otherwise as in E-044). For every row that changes a
    state the full evaluation is recorded too ("verdict"), the way make_effects_fixture.py decides
    (test_cmdline_semantics.appraise, remote mode, an attester that reports a perfect machine), with the REAL line after the
    genuine Fedora 45 GRUB arguments: information, not the sweep's decision.
 4. Words that only the real line makes meaningful are added AFTER E-044's list and marked "extra" (--no-extra leaves them
    out): its sysctl words with other values and in the '/' spelling (the kernel's parameter tables have no sysctl.* names,
    so E-044's list cannot contain them), its lsm= list with one entry left out, and E-044's own lsm= word.
 5. Names: the results are real-line-sweep-<iommu>.json/.txt (a --name without "real-line" gets the prefix real-line-). The
    baseline states that differ between the three baseline boots (left out of the comparison, as in E-044) and a check of the
    baseline against the line are printed and stored.
 6. --timeout defaults to 12 s, what E-044's runs used (none of their rows took longer than 12.1 s; the script said 40).
 7. sys.dont_write_bytecode: importing the policy code and the tests' helpers leaves no __pycache__ in the developer tree.
UNCHANGED: the word list and its value forms (words(), KEYWORDS), the VM (QEMU/KVM, SeaBIOS, emulated VT-d or AMD-Vi, 2 CPUs,
512 MiB, nice 15), the boot line's layout (console words, then the protected line, then the word), three baseline boots of which
only states equal in all three are compared, a second boot for every word that differs (its result counts), K-6 and IO-1 as the
decision, and the result sections. compare.py next to this file lists what the two sweeps judge differently.

VIRTUAL hardware: emulated VT-d or AMD-Vi, SeaBIOS (no EFI, no Secure Boot, no TPM: IMA runs in TPM-bypass), so efi=, the EFI
stub's words and the TPM are not covered here (COVER and the security suite do that), and only protections this CPU and these
devices show can be seen to disappear. The init is busybox, with no SELinux policy and no systemd: words that userspace reads
(enforcing=0, which libselinux honours when it loads the policy, systemd.*, rd.*) show no effect here.

usage (tgos-lab, repository root): python3 -B evidence/fixes/sweep-real-line/param_sweep.py --iommu intel|amd --out DIR
       [--workers N] [--timeout S] [--only REGEX] [--limit N] [--no-extra]
       [--base-extra "WORDS"] [--name NAME]   # words added to every boot, e.g. log_buf_len=16M; NAME of the result files
A short trial (2026-12-10, --limit 8, --only ptrace_scope=0, --only lsm=yama; intel, 3 workers) is in trial/.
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

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
KDIR = Path("/srv/tgos-lab/r4b-verdict/kernel")
PARAMS = REPO / "evidence/fixes/round4b/verdict/kernel_params.txt"
EARLY = next((REPO / "tests/fixtures/kernel").glob("early-words-*.tsv"))
CONF = REPO / "data/protected-kargs.conf"
GEN_KARGS = REPO / "image/build/gen-kargs.py"
INSTALLED = REPO / "evidence/M5/0.1.6/iso/tgos-iso-install.txt"
E044_PROTECTED = ("tgos.mode=protected lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 lsm=lockdown,capability,yama,"
                  "selinux,bpf,landlock,ima,evm intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1")
PROTECTED = ""          # main() sets it from gen_kargs()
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
for x in yama/ptrace_scope kptr_restrict dmesg_restrict unprivileged_bpf_disabled perf_event_paranoid; do rd "/proc/sys/kernel/$x"; p "${x#yama/}" "$v"; done
i=/sys/kernel/security/ipe
if [ -d $i ]; then p ipe_fs "$(cd $i && echo *)"; else p ipe_fs absent; fi
rd $i/enforce; p ipe_enforce "$v"
rd $i/success_audit; p ipe_success_audit "$v"
q=; for x in $i/policies/*; do [ -d "$x" ] || continue; rd "$x/active"; q="$q ${x##*/}:active=$v"; done; p ipe_policies "$(echo ${q:-none})"
rd /sys/kernel/security/evm; p evm "$v"
rd /sys/kernel/security/ima/runtime_measurements_count; p ima_count "$v"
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

# documented values of words that take keywords (Documentation/admin-guide/kernel-parameters.txt v7.3)  [unchanged from E-044]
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
# the values tried for the real line's own sysctl words (change 4): every value these six sysctls know, and -1
SYSCTL_VALUES = ("0", "1", "2", "3", "-1")


def words() -> list[str]:
    """E-044's word list, unchanged."""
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


def extra_words(protected: str) -> list[str]:
    """Change 4: words that only the real line makes meaningful, NOT in E-044's list. Its sysctl words with the other values and
    in the '/' spelling (process_sysctl_arg() takes both), its lsm= list with one entry left out, and E-044's lsm= word."""
    out = []
    for w in protected.split():
        k, _, v = w.partition("=")
        if k.startswith("sysctl."):
            out += [f"{k}={x}" for x in SYSCTL_VALUES if x != v] + [k.replace(".", "/") + "=0"]
        elif k == "lsm":
            names = v.split(",")
            out += ["lsm=" + ",".join(n for n in names if n != left) for left in names]
    out += [w for w in E044_PROTECTED.split() if w.startswith("lsm=")]
    return list(dict.fromkeys(out))


def gen_kargs() -> tuple[str, dict]:
    """Change 1: the protected kargs exactly as the image gets them. image/build/gen-kargs.py runs on data/protected-kargs.conf and
    on the config of the kernel booted here, laid out the way it reads /usr/lib/modules (<kver>/vmlinuz and <kver>/config); its
    own checks (bpf and lockdown LSMs, placeholders, duplicates, the marker, the TOML round trip) run as at image build time."""
    kver = next(ln.split()[2] for ln in (KDIR / "config").read_text().splitlines()[:5] if ln.startswith("# Linux/"))
    with tempfile.TemporaryDirectory(prefix="gen-kargs.") as t:
        mod = Path(t) / "modules" / kver
        mod.mkdir(parents=True)
        (mod / "vmlinuz").symlink_to(KDIR / "vmlinuz")
        (mod / "config").symlink_to(KDIR / "config")
        subprocess.run([sys.executable, "-B", str(GEN_KARGS), "--conf", str(CONF), "--modules", str(Path(t) / "modules"),
                        "--out", str(Path(t) / "10-tgos-protected.toml"), "--report", str(Path(t) / "report.json")],
                       check=True, stdout=subprocess.DEVNULL)
        rep = json.loads((Path(t) / "report.json").read_text())
    rep.pop("out", None)
    rep.update(conf=str(CONF.relative_to(REPO)), generator=str(GEN_KARGS.relative_to(REPO)), kernel_config=str(KDIR / "config"))
    return " ".join(rep["kargs"]), rep


def installed_check(line: str) -> str:
    """Change 1: the generated line against /proc/cmdline of the installed 0.1.6, where bootc put the kargs.d words after ostree=."""
    try:
        proc = next(ln for ln in INSTALLED.read_text(encoding="utf-8", errors="replace").splitlines() if ln.startswith("BOOT_IMAGE="))
    except (OSError, StopIteration):
        return f"not checked: no /proc/cmdline in {INSTALLED.relative_to(REPO)}"
    have, want = proc.split(), line.split()
    at = [i for i, w in enumerate(have) if w == want[0]]
    if any(have[i:i + len(want)] == want for i in at):
        return (f"the same {len(want)} words in the same order as /proc/cmdline of the installed 0.1.6 "
                f"({INSTALLED.relative_to(REPO)})")
    return ("DIFFERS from /proc/cmdline of the installed 0.1.6: missing there: " + (" ".join(w for w in want if w not in have) or "-")
            + "; there and not here: " + (" ".join(w for w in have[2:] if w.split("=")[0] in {x.split("=")[0] for x in want}
                                                   and w not in want) or "-"))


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
    """Which gating checks' measured-line rules reject the word on the protected line (unchanged from E-044; the line is the real one)."""
    from tgos.policy import cmdline as kcmd
    cmd = kcmd.parse(f"BOOT_IMAGE=(hd0,gpt2)/vmlinuz {PROTECTED} {word}")
    hit = []
    if kcmd.k6_findings(cmd).gating:
        hit.append("K-6")
    if (kcmd.iommu_allowlist_violations(cmd) or kcmd.iommu_prevented(cmd) or not kcmd.passthrough_disabled(cmd) or kcmd.bootconfig_requested(cmd)
            or cmd.malformed):
        hit.append("IO-1")
    return hit


_CS = []


def full_verdict(word: str | None) -> dict | str:
    """Change 3, information only: the verdict of the full evaluation, as make_effects_fixture.py takes it (tests/
    test_cmdline_semantics.appraise: the genuine Fedora 45 GRUB boot's arguments, then the REAL protected line, then the word,
    appraised in remote mode with an attester that reports a perfect machine, so only measured facts can fail)."""
    try:
        if not _CS:
            sys.path.insert(0, str(REPO / "tests"))
            import test_cmdline_semantics as cs
            _CS.append(cs)
        cs = _CS[0]
        _, _, v = cs.appraise(cs.STOCK_ARGV + PROTECTED.split() + ([word] if word else []), "remote")
        return {"state": v["state"], "failing": sorted(v["failing"])}
    except Exception as e:                 # the tests' helpers need pytest and the vectors: record why instead of stopping
        return f"not evaluated ({type(e).__name__}: {e})"[:200]


def verdict_text(v) -> str:
    if isinstance(v, dict):
        return v["state"] + (" (" + ", ".join(v["failing"]) + ")" if v["failing"] else "")
    return str(v)


def baseline_check(base: dict, protected: str, iommu: str) -> list[str]:
    """Change 5: does the boot without an extra word show what the line asks for? 'ok' or 'MISSING' per protection."""
    out = []

    def chk(ok: bool, text: str):
        out.append(("ok       " if ok else "MISSING  ") + text)
    ask = dict(w.partition("=")[::2] for w in protected.split())
    chk("[integrity]" in base.get("lockdown", ""), f"lockdown=integrity: /sys/kernel/security/lockdown '{base.get('lockdown')}'")
    chk(base.get("sig_enforce") == "Y", f"module.sig_enforce=1: sig_enforce {base.get('sig_enforce')}")
    for k, v in ask.items():
        if k.startswith("sysctl.kernel."):
            key = k.rsplit(".", 1)[1]
            chk(base.get(key) == v, f"{k}={v}: /proc/sys/kernel/{k[14:].replace('.', '/')} = {base.get(key)}")
    active = (base.get("lsm") or "").split(",")
    for name in ask.get("lsm", "").split(","):
        if name == "integrity":
            chk("ima" in active and "evm" in active, "lsm: 'integrity' is no LSM of this kernel; IMA and EVM, which it used to stand for, "
                f"are enabled last whatever lsm= says: ima {'and evm active' if 'evm' in active else 'or evm NOT active'}")
        else:
            chk(name in active, f"lsm: {name} {'active' if name in active else 'NOT active'}")
    chk(base.get("ipe_fs", "absent") != "absent" and base.get("ipe_enforce") == "1",
        f"IPE: securityfs '{base.get('ipe_fs')}', enforce={base.get('ipe_enforce')}, success_audit={base.get('ipe_success_audit')}, "
        f"policies: {base.get('ipe_policies')} (without a policy IPE allows everything)")
    chk(base.get("ima") not in (None, "", "-") and base.get("evm") not in (None, "-"),
        f"IMA: first entry '{base.get('ima')}', {base.get('ima_count')} measurement(s) (TPM-bypass: no TPM in this VM); EVM: {base.get('evm')}")
    chk(base.get("iommu_types") == "DMA" and base.get("iommu_groups", "0") != "0",
        f"intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1: {base.get('iommu_groups')} IOMMU groups of type "
        f"{base.get('iommu_types')}, DMA remapping {base.get('dma_remapping')}")
    if iommu == "intel":
        chk(base.get("irq_remapping") == "yes", f"interrupt remapping {base.get('irq_remapping')}")
    else:
        out.append(f"n/a      interrupt remapping {base.get('irq_remapping')} (not visible on the emulated AMD-Vi, as in E-044)")
    chk(base.get("kexec_load_disabled") == "1" and base.get("devmem") == "refused" and base.get("kaslr") == "on",
        f"kexec_load_disabled {base.get('kexec_load_disabled')}, /dev/mem {base.get('devmem')}, KASLR {base.get('kaslr')}")
    return out


def main() -> int:
    global PROTECTED
    ap = argparse.ArgumentParser()
    ap.add_argument("--iommu", choices=("intel", "amd"), default="intel")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--timeout", type=int, default=12)
    ap.add_argument("--only")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-extra", action="store_true", help="exactly E-044's word list")
    ap.add_argument("--base-extra", default="")
    ap.add_argument("--name")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    a.name = a.name or f"sweep-{a.iommu}"
    a.name = a.name if "real-line" in a.name else f"real-line-{a.name}"
    PROTECTED, source = gen_kargs()
    source["installed_0.1.6"] = installed_check(PROTECTED)
    print("protected line (image/build/gen-kargs.py):", PROTECTED, "\n ", source["installed_0.1.6"], flush=True)
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/srv/tgos-lab", prefix="sweep.") as td:
        d = Path(td)
        img = build_initramfs(d)
        bases = [boot(a, img, d, "") for _ in range(3)]
        base = {k: v for k, v in bases[0].items() if k != "seconds" and all(b.get(k) == v for b in bases)}
        dropped = {k: [b.get(k) for b in bases] for k in dict.fromkeys(k for b in bases for k in b) if k != "seconds" and k not in base}
        print("baseline:", json.dumps(base, indent=1), flush=True)
        if dropped:
            print("baseline states that differ between the three boots (not compared):", json.dumps(dropped), flush=True)
        head = {"sweep": "real-line", "iommu": a.iommu, "protected": PROTECTED, "protected_source": source, "e044_protected": E044_PROTECTED,
                "baseline": base, "baseline_dropped": dropped, "baseline_boot_seconds": [b.get("seconds") for b in bases]}
        if "END" not in base:
            (a.out / f"{a.name}.json").write_text(json.dumps(dict(head, baseline_boots=bases, rows=[]), indent=0))
            return 2
        check = baseline_check(base, PROTECTED, a.iommu)
        bverdict = full_verdict(None)
        print("baseline check:", *check, "full evaluation of the line without a word: " + verdict_text(bverdict), sep="\n  ", flush=True)
        listed = words()
        extra = [] if a.no_extra else [w for w in extra_words(PROTECTED) if w not in set(listed)]
        todo = [w for w in listed + extra if not a.only or re.search(a.only, w)][:a.limit]
        print(f"{len(todo)} words ({len(set(todo) & set(extra))} extra), {a.workers} at a time", flush=True)
        rows, t1 = [], time.monotonic()

        def one(w):
            st = boot(a, img, d, w)
            if "BOOT" in st or any(st.get(k) != v for k, v in base.items()):
                st = boot(a, img, d, w)                            # a difference must be reproducible
            diff = {"BOOT": st["BOOT"]} if "BOOT" in st else {k: st.get(k, "(absent)") for k in base if st.get(k) != base[k]}
            return w, diff, st.get("seconds")
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for i, (w, diff, sec) in enumerate(ex.map(one, todo), 1):
                row = {"word": w, "extra": w in extra, "diff": diff, "seconds": sec, "rejected_by": rejected(w)}
                if diff:
                    row["verdict"] = full_verdict(w)
                rows.append(row)
                if i % 250 == 0:
                    print(f"{i}/{len(todo)} after {time.monotonic() - t1:.0f} s", flush=True)
    took = time.monotonic() - t1
    (a.out / f"{a.name}.json").write_text(json.dumps(dict(head, baseline_check=check, baseline_verdict=bverdict, args={
        "workers": a.workers, "timeout": a.timeout, "only": a.only, "limit": a.limit, "no_extra": a.no_extra, "base_extra": a.base_extra},
        seconds=round(took), seconds_total=round(time.monotonic() - t0), rows=rows), indent=0))
    lines = [f"# REAL-LINE sweep (evidence/fixes/sweep-real-line/param_sweep.py) --iommu {a.iommu}: {len(rows)} words "
             f"({sum(r['extra'] for r in rows)} extra, marked [+]), one per boot of the TGOS kernel (VIRTUAL hardware), {took:.0f} s, "
             f"{a.workers} at a time, timeout {a.timeout} s",
             f"# protected line (image/build/gen-kargs.py on data/protected-kargs.conf and {KDIR / 'config'}): {PROTECTED}"
             + (f"; on every boot also: {a.base_extra}" if a.base_extra else ""),
             f"#   {source['installed_0.1.6']}",
             f"# E-044 booted instead: {E044_PROTECTED}",
             "# baseline (no extra word): " + json.dumps(base),
             "# baseline states that differ between the three boots (not compared): " + (json.dumps(dropped) if dropped else "none"),
             "# baseline check: " + " | ".join(check),
             "# full evaluation (test_cmdline_semantics.appraise, remote) of the line without a word: " + verdict_text(bverdict),
             "# [+] extra word: not in E-044's list (the real line's own sysctl words with other values, its lsm= list with one entry "
             "left out, E-044's lsm= word)", ""]
    changed = [r for r in rows if r["diff"]]

    def show(r):
        w = r["word"] + (" [+]" if r["extra"] else "")
        return (f"  {w:<42} {','.join(r['rejected_by']) or '-':<9} "
                + "; ".join(f"{k}: {base.get(k, '')} -> {v}" if k != "BOOT" else v for k, v in r["diff"].items())
                + f"   {{full evaluation: {verdict_text(r.get('verdict'))}}}")
    for title, sel in (("LOSES OR CHANGES A STATE AND NO RULE REJECTS IT", [r for r in changed if not r["rejected_by"] and "BOOT" not in r["diff"]]),
                       ("DOES NOT BOOT TO THE INIT AND NO RULE REJECTS IT", [r for r in changed if not r["rejected_by"] and "BOOT" in r["diff"]]),
                       ("changes a state, rejected", [r for r in changed if r["rejected_by"]])):
        lines += [f"== {title}: {len(sel)}"] + [show(r) for r in sel] + [""]
    lines.append(f"== no visible effect: {len(rows) - len(changed)} words")
    (a.out / f"{a.name}.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
