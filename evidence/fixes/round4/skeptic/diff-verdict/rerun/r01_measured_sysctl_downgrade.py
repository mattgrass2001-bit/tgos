"""R01: a measured sysctl DOWNGRADE on the protected line passes K-6 and PM-2 (verdict met), while the same value set
after boot fails PM-2.

Protected Gaming Mode measures sysctl.kernel.yama.ptrace_scope=1, kptr_restrict=1, dmesg_restrict=1,
perf_event_paranoid=2 (data/protected-kargs.conf, "TGOS-K-9: process memory and kernel information hardening").
`rpm-ostree kargs --append=sysctl.kernel.yama.ptrace_scope=0` lands on the protected (default) entry AFTER TGOS's value;
the kernel applies both in order (process_sysctl_arg), so 0 is in force, and tgos-protected-sysctl re-applies the line
in order too (0 again). checks.sysctl_drift() compares the running value with the LAST measured occurrence (0): no drift,
PM-2 PASS. K-6 has no rule for sysctl words. Only K-9 (informational) warns.

Run inside tgos-lab:  python3 evidence/fixes/round4/review/diff-verdict/r01_measured_sysctl_downgrade.py
(TGOS_SRC=/srv/tgos-lab/snap/pre-r4-20261203/src for the pre-round-4 tree: no PM-2 there, K-6 not counted at all.)
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import dv_common as D
from dv_common import P, R, S, cs, kcmd

DOWN1 = "sysctl.kernel.yama.ptrace_scope=0"
DOWN_ALL = ("sysctl.kernel.yama.ptrace_scope=0 sysctl.kernel.kptr_restrict=0 sysctl.kernel.dmesg_restrict=0 "
            "sysctl.kernel.perf_event_paranoid=-1")


def remote(h, extra, **scalars):
    res = R.appraise_vector(h, extra, runtime=D.honest_remote_runtime(extra, **scalars))
    v = D.verdict_of(res)
    print(f"verdict={v['state']} failing={v['failing']} unverified={v['unverified']}")
    print(D.rows(res, ("K-6", "PM-2", "K-9")))
    return res


def main():
    h = D.make_harness()
    print("=== REMOTE (real Verifier, genuine tgos-dev-protected vector re-measured; honest TGOS 0.1.2 agent) ===")
    print("\n[A] genuine protected line, honest agent:")
    remote(h, "")
    print(f"\n[B] protected line + '{DOWN1}' (rpm-ostree kargs --append), honest agent reports ptrace_scope 0:")
    remote(h, DOWN1, ptrace_scope=0)
    print(f"\n[C] genuine protected line, ptrace_scope lowered to 0 AFTER boot (same running state as B):")
    rt = D.honest_remote_runtime("", ptrace_scope=0)
    rt["sysctl_values"] = dict(rt["sysctl_values"], **{"kernel/yama/ptrace_scope": "0"})
    res = R.appraise_vector(h, "", runtime=rt)
    v = D.verdict_of(res)
    print(f"verdict={v['state']} failing={v['failing']}")
    print(D.rows(res, ("K-6", "PM-2", "K-9")))
    print(f"\n[D] protected line + all four TGOS-K-9 sysctls lowered on the measured line: '{DOWN_ALL}':")
    remote(h, DOWN_ALL, ptrace_scope=0, kptr_restrict=0, dmesg_restrict=0, perf_event_paranoid=-1)

    print("\n=== LOCAL (`tgos status` path: evaluate() with the PM-2 facts of an honest boot of that line) ===")
    for extra, rt in (("", {}), (DOWN_ALL, dict(ptrace_scope=0, kptr_restrict=0, dmesg_restrict=0, perf_event_paranoid=-1))):
        _, c, v = cs.appraise(D.PROTECTED_ARGV + extra.split(), "local", **rt)
        print(f"\nextra='{extra}': verdict={v['state']} failing={v['failing']}")
        print(D.rows(c, ("K-6", "PM-2", "K-9")))

    print("\n=== LOCAL, real collector on a fake root + the image's own tgos-protected-sysctl main() ===")
    local_fake_root()


def local_fake_root():
    """collect_runtime() on a fake root whose /proc/cmdline is the protected line + DOWN_ALL and whose /proc/sys holds what
    the kernel applied (last occurrence wins); /run/tgos/protected-sysctl.json written by the IMAGE's script itself."""
    import importlib.machinery
    import importlib.util
    from tgos.policy.checks import eac_v2_verdict, evaluate
    from tgos.status import collectors

    log_bytes, ima_bytes, pcrs, body = R.remeasure(DOWN_ALL)
    work = Path(tempfile.mkdtemp(prefix="dv-r01-"))
    root = work / "root"
    cmdline = "BOOT_IMAGE=" + body
    applied = P.measured_sysctls(kcmd.parse(body))            # what process_sysctl_arg left (last wins)
    files = {"proc/cmdline": cmdline + "\n", "proc/sys/kernel/osrelease": "7.3.5-ogc3.1.fc45.x86_64\n",
             "etc/os-release": 'NAME="TGOS"\nID=tgos\nVERSION_ID="45"\n',
             "sys/kernel/security/lockdown": "none [integrity] confidentiality\n",
             "sys/kernel/security/lsm": "lockdown,capability,yama,integrity,selinux,bpf,landlock,ipe",
             "sys/module/module/parameters/sig_enforce": "Y\n", "proc/sys/kernel/tainted": "0\n",
             "sys/fs/selinux/enforce": "1", "proc/sys/kernel/randomize_va_space": "2\n",
             "sys/firmware/acpi/tables/DMAR": "", "sys/class/tpm/tpm0/tpm_version_major": "2\n",
             "sys/kernel/security/tpm0/binary_bios_measurements": "", "sys/class/dmi/id/chassis_type": "1\n",
             "proc/cpuinfo": "vendor_id\t: GenuineIntel\nflags\t\t: fpu smep smap umip hypervisor\n",
             "proc/sys/kernel/random/boot_id": P.BOOT_ID + "\n",
             "proc/sys/kernel/usermodehelper/bset": P.UMH_DROPPED + "\n", "proc/sys/dev/tty/ldisc_autoload": "0\n",
             "run/tgos/protected-hardening.json": json.dumps(P.hardening_file())}
    for n in range(6):
        files[f"sys/kernel/iommu_groups/{n}/type"] = "DMA\n"
    for path, value in applied.items():
        files["proc/sys/" + path] = value + "\n"
    for pid, comm, bnd in ((1, "systemd", P.CAPBND_DROPPED), (3000, "steam", P.CAPBND_DROPPED)):
        files[f"proc/{pid}/status"] = (f"Name:\t{comm}\nCapInh:\t0000000000000000\nCapPrm:\t{bnd if pid == 1 else '0' * 16}\n"
                                       f"CapEff:\t{bnd if pid == 1 else '0' * 16}\nCapBnd:\t{bnd}\nCapAmb:\t0000000000000000\n")
        files[f"proc/{pid}/stat"] = f"{pid} ({comm}) S 1 {pid} {pid} 0 -1 4194560 0 0 0 0 0 0 0 0 20 0 1 0 100\n"
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    for pid in (1, 3000):
        (root / f"proc/{pid}/ns").mkdir(parents=True, exist_ok=True)
        (root / f"proc/{pid}/ns/user").symlink_to("user:[4026531837]")
    # the image's tgos-protected-sysctl, run against the fake root (its main() takes every path as a parameter)
    script = D.REPO / "image/files/usr/libexec/tgos/tgos-protected-sysctl"
    loader = importlib.machinery.SourceFileLoader("tgos_protected_sysctl", str(script))
    spec = importlib.util.spec_from_loader("tgos_protected_sysctl", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    rc = mod.main(cmdline_path=root / "proc/cmdline", proc_sys=root / "proc/sys", out=root / "run/tgos/protected-sysctl.json",
                  dropin=root / "run/sysctl.d/99-tgos-protected.conf", boot_id_path=root / "proc/sys/kernel/random/boot_id")
    print(f"image tgos-protected-sysctl main() rc={rc}; its drop-in now says:")
    print("  " + (root / "run/sysctl.d/99-tgos-protected.conf").read_text().strip().replace("\n", "\n  "))
    collectors.read_pcrs_sysfs = lambda bank="sha256", pcrs_=range(24): pcrs
    collectors.MOK_DIR = str(S.VEC / R.VM / "mok")
    (work / "eventlog.bin").write_bytes(log_bytes)
    (work / "ima.bin").write_bytes(ima_bytes)
    rt = collectors.collect_runtime(root=str(root))
    rt.virtualization, rt.secure_boot_efivar, rt.setup_mode_efivar = "kvm", 1, 0
    rt.protected_enforcement["units"] = {u: dict(st, load_state="loaded", active_state="active", sub_state="exited",
                                               result="success", unit_file_state="static")
                                         for u, st in rt.protected_enforcement["units"].items()}
    local = collectors.collect_local_measured_boot(str(work / "eventlog.bin"), str(work / "ima.bin"))
    found = evaluate(local.measured, rt, R.WK, local.context)
    v = eac_v2_verdict(found)
    print(f"tgos status (fake root, re-measured log of that line): verdict={v['state']} failing={v['failing']} "
          f"unverified={v['unverified']}")
    print(D.rows({c.id: c for c in found}, ("K-6", "PM-2", "K-9")))


if __name__ == "__main__":
    main()
