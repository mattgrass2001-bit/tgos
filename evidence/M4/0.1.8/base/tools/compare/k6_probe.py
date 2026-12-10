#!/usr/bin/env python3
"""TGOS 0.1.8 base move, plan step 3: what TGOS's own command-line rules say about the kernel words the new bases bring.

  python3 -B -I k6_probe.py

Starts from a measured protected command line: GRUB's kernel_cmdline event of the genuine vector
tests/vectors/tgos-dev-protected (read with tgos.eventlog.tcg and tgos.policy.measured.interpret, as the verifier does),
then adds or removes the words that bazzite_sim/kargs found in the new bases, and runs the verdict's command-line code
(src/tgos/policy/cmdline.py: parse, k6_findings, iommu_weakening; measured.ima_seal_params) on each variant.
This is a model of the line, not a boot: whether bootc or a script really puts a word there is in diff.txt.
Reads the repo only.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(REPO / "src"))

from tgos.eventlog import tcg  # noqa: E402
from tgos.policy import cmdline as kcmd  # noqa: E402
from tgos.policy import measured  # noqa: E402

VECTOR = REPO / "tests/vectors/tgos-dev-protected/eventlog.bin"
EAC = ["lockdown=integrity", "iommu.passthrough=0", "intel_iommu=on", "sysctl.kernel.kexec_load_disabled=1"]


def main() -> int:
    mb = measured.interpret(tcg.parse(VECTOR.read_bytes()))
    base = mb.kernel_cmdline.raw
    print(f"# k6_probe.py; the measured line of {VECTOR.relative_to(REPO)} (kernel_cmdline event, as interpret() reads it):\n  {base}\n")
    variants = [
        ("A  the genuine protected line, unchanged", base),
        ("B  + 'quiet rhgb' (new /usr/lib/bootc/kargs.d/10-bazzite-plymouth.toml)", base + " quiet rhgb"),
        ("C  + old nvidia-boot-update words 'rd.driver.blacklist=nouveau rd.driver.blacklist=nova-core'",
         base + " rd.driver.blacklist=nouveau rd.driver.blacklist=nova-core"),
        ("D  + new nvidia-boot-update word 'rd.driver.blacklist=nouveau,nova-core'", base + " rd.driver.blacklist=nouveau,nova-core"),
        ("E  + B and D together", base + " quiet rhgb rd.driver.blacklist=nouveau,nova-core"),
        ("F  - the four words of the new 'ujust check-anticheat --unset-kargs' (" + " ".join(EAC) + ")",
         " ".join(w for w in base.split(" ") if w not in EAC)),
    ]
    for name, line in variants:
        cmd = kcmd.parse(line)
        k6 = kcmd.k6_findings(cmd)
        ima = measured.ima_seal_params(cmd)
        print(f"--- {name}")
        print(f"  protected (tgos.mode=protected on the line): {cmd.protected}; words: {len(cmd.params)}")
        print(f"  K-6 counted findings: {len(k6.gating)}" + "".join(f"\n    - {g}" for g in k6.gating))
        print(f"  K-6 advisory findings: {len(k6.advisory)}" + "".join(f"\n    - {a}" for a in k6.advisory))
        print(f"  IOMMU: passthrough_disabled={kcmd.passthrough_disabled(cmd)} amd_force_isolation={kcmd.amd_force_isolation(cmd)} "
              f"allowlist violations={kcmd.iommu_allowlist_violations(cmd)}")
        print(f"  lockdown values on the line: {cmd.all('lockdown')}; module.sig_enforce: {cmd.sig_enforce()}; "
              f"kexec_load_disabled sysctl words: {cmd.sysctl('kernel/kexec_load_disabled')}")
        print(f"  IMA seal parameters: {ima}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
