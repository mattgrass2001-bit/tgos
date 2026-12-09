#!/usr/bin/env python3
"""r5: tgos-protected-sysctl builds its target as Path("/proc/sys") / kcmd.sysctl_path(key) for every sysctl.* word
of the measured command line. sysctl_path() keeps a leading separator, so the joined path is not confined to /proc/sys
(pathlib: joining an absolute path discards the left side). The kernel resolves the same word as "sys/<name>" inside
its private proc mount (fs/proc/proc_sysctl.c, process_sysctl_arg), i.e. always below /proc/sys.

Pure-function check only (no file is written). Run from the repo root:  PYTHONPATH=src python3 <this file>
"""
from pathlib import Path

from tgos.policy import cmdline as kcmd

NAMES = ["sysctl.kernel.yama.ptrace_scope",      # normal
         "sysctl/kernel/yama/ptrace_scope",      # normal, '/' form
         "sysctl..run.example.target",           # leading '.' after the prefix
         "sysctl//run/example/target"]           # leading '/' after the prefix
for name in NAMES:
    rel = kcmd.sysctl_path(name)
    joined = Path("/proc/sys") / rel
    inside = joined.resolve().is_relative_to("/proc/sys")
    print(f"{name:36} sysctl_path={rel!r:34} target={str(joined):34} below /proc/sys: {inside}")

line = (b"BOOT_IMAGE=/vmlinuz root=UUID=x rw lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 "
        b"intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma "
        b"lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe tgos.mode=protected sysctl..run.example.target=1")
cmd = kcmd.parse(line)
print(f"\nmeasured protected line with 'sysctl..run.example.target=1': integrity_problems={kcmd.integrity_problems(cmd)} "
      f"dangerous_params={kcmd.dangerous_params(cmd)}")
print("tgos-protected-sysctl (image) target expression:")
src = Path("image/files/usr/libexec/tgos/tgos-protected-sysctl").read_text().splitlines()
print("\n".join(f"  {i + 1}: {l}" for i, l in enumerate(src) if "sysctl_path" in l or 'Path("/proc/sys")' in l
                or "write_text(value" in l))

# --- ROUND 4 (image engineer), appended: what the round-4 tgos-protected-sysctl does with these names ----------------
# (image/files/usr/libexec/tgos/tgos-protected-sysctl target_for(): resolve() + below /proc/sys + same file system)
import importlib.machinery  # noqa: E402
import importlib.util  # noqa: E402
import sys  # noqa: E402

sys.dont_write_bytecode = True
_loader = importlib.machinery.SourceFileLoader("tgos_protected_sysctl", "image/files/usr/libexec/tgos/tgos-protected-sysctl")
_mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(_loader.name, _loader))
_loader.exec_module(_mod)
print("\nround-4 tgos-protected-sysctl target_for() on the real /proc/sys (read-only check):")
for name in NAMES + ["sysctl.fs.binfmt_misc.status"]:
    rel = kcmd.sysctl_path(name)
    if rel is None:
        print(f"  {name:36} sysctl_path=None: not treated as a sysctl at all (skipped)")
        continue
    target, why = _mod.target_for(rel)
    print(f"  {name:36} -> {'USED ' + str(target) if target else why}")
