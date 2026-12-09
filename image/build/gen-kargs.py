#!/usr/bin/python3
"""Generate /usr/lib/bootc/kargs.d/10-tgos-protected.toml at image build time (TGOS M4, decision D-003).

Input: data/protected-kargs.conf (canonical Protected Gaming Mode parameters, one per line, '#' comments).
@LSM@ is replaced by the LSM order of the kernel actually shipped in the image (CONFIG_LSM from
/usr/lib/modules/<kver>/config), with two guarantees:
  * bpf is present (EAC Linux v2 requirement 8 - BPF LSM active); the build fails if CONFIG_BPF_LSM is not set.
  * lockdown is present when the kernel has the lockdown LSM. Bazzite's OGC kernel builds lockdown as an *early*
    LSM (SECURITY_LOCKDOWN_LSM_EARLY=y) and leaves it out of CONFIG_LSM; early LSMs are initialised whatever lsm=
    says, so naming it is harmless there, while on kernels where lockdown is an ordinary LSM it is what makes
    lockdown=integrity take effect at all. The result equals Fedora's own CONFIG_LSM order.
Output format (bootc-kernel-arguments(7)): kargs = [...] plus match-architectures. The file is re-parsed with
tomllib and compared before the build continues.
"""
import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

ARCH = "x86_64"   # the protected set contains x86-only parameters (intel_iommu=, amd_iommu=)


def kernel_config(modules: Path) -> tuple[str, dict[str, str]]:
    kvers = sorted(p.name for p in modules.iterdir() if (p / "vmlinuz").exists())
    if len(kvers) != 1:
        sys.exit(f"gen-kargs: expected exactly one kernel in {modules}, found {kvers}")
    cfg = {}
    for line in (modules / kvers[0] / "config").read_text().splitlines():
        m = re.match(r"^(CONFIG_\w+)=(.*)$", line)
        if m:
            cfg[m.group(1)] = m.group(2).strip('"')
    return kvers[0], cfg


def lsm_order(cfg: dict[str, str]) -> tuple[str, list[str]]:
    notes = []
    if cfg.get("CONFIG_BPF_LSM") != "y":
        sys.exit("gen-kargs: kernel lacks CONFIG_BPF_LSM=y - EAC v2 requirement 8 cannot be met")
    if cfg.get("CONFIG_SECURITY_LOCKDOWN_LSM") != "y":
        sys.exit("gen-kargs: kernel lacks CONFIG_SECURITY_LOCKDOWN_LSM=y - lockdown=integrity would be ignored")
    lsms = [x for x in cfg.get("CONFIG_LSM", "").split(",") if x]
    if not lsms:
        sys.exit("gen-kargs: CONFIG_LSM missing from kernel config")
    if "bpf" not in lsms:
        lsms.append("bpf")
        notes.append("bpf appended (absent from CONFIG_LSM)")
    if "lockdown" not in lsms:
        lsms.insert(0, "lockdown")
        early = cfg.get("CONFIG_SECURITY_LOCKDOWN_LSM_EARLY") == "y"
        notes.append("lockdown prepended (absent from CONFIG_LSM; "
                     + ("kernel initialises it early anyway)" if early else "required for lockdown= to work)"))
    return ",".join(lsms), notes


def parse_conf(path: Path) -> list[str]:
    out = []
    for raw in path.read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            out.extend(line.split())
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conf", required=True, type=Path)
    ap.add_argument("--modules", default=Path("/usr/lib/modules"), type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--report", type=Path, help="write a JSON build report here")
    a = ap.parse_args()

    kver, cfg = kernel_config(a.modules)
    lsm, notes = lsm_order(cfg)
    kargs = [k.replace("@LSM@", lsm) for k in parse_conf(a.conf)]
    leftovers = [k for k in kargs if "@" in k]
    if leftovers:
        sys.exit(f"gen-kargs: unreplaced placeholders: {leftovers}")
    keys = [k.split("=", 1)[0].replace("-", "_") for k in kargs]
    dups = sorted({k for k in keys if keys.count(k) > 1})
    if dups:
        sys.exit(f"gen-kargs: duplicate parameters in {a.conf}: {dups}")
    if "tgos.mode=protected" not in kargs:
        sys.exit("gen-kargs: tgos.mode=protected marker missing")

    text = ["# Generated at image build time by image/build/gen-kargs.py from data/protected-kargs.conf - do not edit.",
            "# TGOS Protected Gaming Mode: bootc applies these to every deployment (default boot entry); the",
            "# 'General (developer) mode' GRUB entries are generated without them (tgos bootentries).",
            f"# Kernel {kver}: CONFIG_LSM=\"{cfg.get('CONFIG_LSM', '')}\" -> lsm={lsm}"
            + (f" ({'; '.join(notes)})" if notes else ""),
            "kargs = ["]
    text += [f"  {json.dumps(k)}," for k in kargs]
    text += ["]", f"match-architectures = [{json.dumps(ARCH)}]", ""]
    body = "\n".join(text)
    parsed = tomllib.loads(body)
    if parsed.get("kargs") != kargs or parsed.get("match-architectures") != [ARCH]:
        sys.exit("gen-kargs: TOML round-trip mismatch")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(body)
    a.out.chmod(0o644)
    report = {"kernel": kver, "config_lsm": cfg.get("CONFIG_LSM"), "lsm": lsm, "notes": notes, "kargs": kargs,
              "lockdown_lsm_early": cfg.get("CONFIG_SECURITY_LOCKDOWN_LSM_EARLY"),
              "lock_down_in_efi_secure_boot": cfg.get("CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT"),
              "module_sig_force": cfg.get("CONFIG_MODULE_SIG_FORCE"),
              "intel_iommu_default_on": cfg.get("CONFIG_INTEL_IOMMU_DEFAULT_ON"),
              "out": str(a.out)}
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, indent=2) + "\n")
    print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
