#!/usr/bin/env python3
"""Prover (round 4): honest-configuration fixes vs. the attack variants next to them, on the GENUINE TGOS 0.1.1
protected boot (tests/vectors/tgos-dev-protected) re-measured exactly as GRUB measures an edited entry (the round-3
image reviewer's remeasure(): PCR 8 'grub_cmd: linux' + 'kernel_cmdline', IMA boot_aggregate and PCR 10 recomputed),
appraised by the real Verifier (SimTPM signs). Remote mode, 0.1.1-style runtime (no PM-2 facts: PM-2 n/a), so every
verdict below is decided by the measured command line alone.

Run from the repo root in tgos-lab:  PYTHONPATH=src:tests python3 evidence/fixes/round4/prover/variants.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "image"))
import r1_mask_lock_unseen as R  # noqa: E402  (prover's path-adapted copy of the round-3 reviewer script)
import test_ima_seal as S  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

CASES = [
    # (finding, extra kernel parameters, expected verdict)
    ("control", "", "met_on_virtual_tpm"),
    ("FF3-7 honest", "amd_iommu=on", "met_on_virtual_tpm"),
    ("FF3-7 attack", "amd_iommu=off", "not_met"),
    ("FF3-7 attack", "amd_iommu=onoff", "not_met"),
    ("FF3-7 attack", "amd_iommu=on,off", "not_met"),
    ("FF3-7 attack", "amd_iommu=on amd_iommu=off", "not_met"),
    ("FF3-7 fail-closed", "amd_iommu=ON", "not_met"),
    ("FF3-3 honest", "initcall_blacklist=acpi_cpufreq_init", "met_on_virtual_tpm"),
    ("FF3-3 honest", "initcall_blacklist=simpledrm_platform_driver_init", "met_on_virtual_tpm"),
    ("FF3-3 honest", "ima_hash=SHA256", "met_on_virtual_tpm"),
    ("FF3-3 attack", "initcall_blacklist=acpi_cpufreq_init,tpm_tis_init", "not_met"),
    ("FF3-3 attack", "initcall_blacklist=acpi_cpufreq_init initcall_blacklist=init_ima", "not_met"),
    ("FF3-3 attack", "initcall_blacklist=pci_iommu_init", "not_met"),
    ("FF3-3 attack", "initcall-blacklist=intel_iommu_init", "not_met"),
    ("FF3-3 attack", "ima_hash=sha1", "not_met"),
    ("FF3-3 attack", "ima_hash=SHA256 ima_hash=md5", "not_met"),
    ("F1 spelling", "init-on-alloc=0", "not_met"),
    ("F1 spelling", "proc-mem.force-override=always", "not_met"),
    ("F1 spelling", "kgdboc.kgdboc=ttyS0", "not_met"),
    ("F1 spelling", "rd.shell=false", "not_met"),
    ("IMG-1 spelling", "rd.systemd.unit=emergency.target", "not_met"),
    ("IMG-1 spelling", "systemd.mount-extra=/dev/sdb1:/usr/lib/systemd/system", "not_met"),
    ("IMG-1 spelling", "SYSTEMD_SULOGIN_FORCE=1", "not_met"),
    ("IMG-1 spelling", "-- systemd.mask=tgos-protected-hardening.service", "not_met"),
    ("IMG-3", "sysctl..kernel.yama.ptrace_scope=0", "not_met"),
    ("honest", "quiet rhgb splash console=ttyS0 loglevel=0", "met_on_virtual_tpm"),
    ("honest Bazzite hw", "amdgpu.ppfeaturemask=0xfff7ffff acpi=strict tsc=directsync module_blacklist=hid_sensor_hub "
     "plymouth.use-simpledrm=0 video=eDP-1:panel_orientation=left_side_up amdgpu.dcdebugmask=0x410", "met_on_virtual_tpm"),
    ("honest NVIDIA", "rd.driver.blacklist=nouveau modprobe.blacklist=nouveau nvidia-drm.modeset=1 nvidia-drm.fbdev=1",
     "met_on_virtual_tpm"),
    ("observation", "sysctl.kernel.yama.ptrace_scope=0", None),
    ("observation", "sysctl.dev.tty.ldisc_autoload=1", None),
]


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="variants-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="prover")
    h = (tpm, Verifier(trust, S.WK, work / "state"))
    bad = 0
    for finding, extra, want in CASES:
        log_bytes, ima_bytes, pcrs, body = R.remeasure(extra)
        rt = R.runtime_txt()
        rt["proc_cmdline"] = rt["proc_cmdline"] + (" " + extra if extra else "")
        res = S.appraise(h, R.VM, log_bytes, pcrs, ima_bytes, runtime=rt)
        v = res["verdicts"]["eac_linux_v2_platform_requirements"]
        c = S.by_id(res)
        ok = want is None or v["state"] == want
        bad += not ok
        tag = "INFO" if want is None else ("OK  " if ok else "BAD ")
        print(f"[{tag}] {finding:18} {extra[:62]:62} -> {v['state']:19} failing={v['failing']} "
              f"K-6={c['K-6']['status']} K-9={c.get('K-9', {}).get('status')} PM-2={c['PM-2']['status']}")
    print(f"unexpected: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
