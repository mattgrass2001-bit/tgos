"""Planted faults for E-255 (D-126: the kernel build options a check takes for granted): copy src/, tools/, tests/, data/
and image/ to a temp dir (evidence/, lab/ and release/ linked), apply one fault, run the tests of this change there. A fault
is caught when the run fails. Usage: python3 planted_faults.py REPO [PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
BF = "src/tgos/policy/bootfiles.py"
TESTS = ["tests/test_kernel_build_facts.py", "tests/test_kernel_config_gate.py", "tests/test_boot_files.py"]
FAULTS = [
    ('CONFIG_MODULE_SIG not gated', [(BF, '    "CONFIG_MODULE_SIG": ("y", "K-2", "module.sig_enforce=1 and lockdown=integrity enforce module signatures only in a "\n                                      "kernel built with module signing (kernel/module/signing.c)"),\n', '')]),
    ('CONFIG_SECURITY_LOCKDOWN_LSM not gated', [(BF, '    "CONFIG_SECURITY_LOCKDOWN_LSM": ("y", "K-3", "lockdown=integrity does nothing in a kernel without the lockdown LSM"),\n', '')]),
    ('CONFIG_SECURITY_LOCKDOWN_LSM_EARLY not gated', [(BF, '    "CONFIG_SECURITY_LOCKDOWN_LSM_EARLY": ("y", "K-3", "K-3 does not ask for \'lockdown\' in lsm=; only the early lockdown LSM "\n                                                       "is active whatever lsm= lists (security/lockdown/lockdown.c)"),\n', '')]),
    ('CONFIG_BPF_LSM not gated', [(BF, '    "CONFIG_BPF_LSM": ("y", "K-5", "the kernel silently skips \'bpf\' in lsm= when the BPF LSM is not built in"),\n', '')]),
    ('CONFIG_SYSCTL not gated', [(BF, '    "CONFIG_SYSCTL": ("y", "K-4", "the measured sysctl.* words, kernel.kexec_load_disabled among them, are applied only "\n                                  "by fs/proc/proc_sysctl.c do_sysctl_args(), which Linux 7.3 builds only with CONFIG_SYSCTL"),\n', '')]),
    ('CONFIG_INTEL_IOMMU not gated', [(BF, '    "CONFIG_INTEL_IOMMU": ("y", "IO-1", "intel_iommu=on turns on VT-d only in a kernel with the VT-d driver"),\n', '')]),
    ('CONFIG_AMD_IOMMU not gated', [(BF, '    "CONFIG_AMD_IOMMU": ("y", "IO-1", "amd_iommu=force_isolation acts only in a kernel with the AMD-Vi driver"),\n', '')]),
    ('CONFIG_RANDOMIZE_BASE not gated', [(BF, '    "CONFIG_RANDOMIZE_BASE": ("y", "K-8", "a kernel without KASLR has none for K-8 to find switched on"),\n', '')]),
    ('CONFIG_IMA_DEFAULT_HASH not gated', [(BF, '    "CONFIG_IMA_DEFAULT_HASH": (\'"sha256"\', "MB-2 and K-6 (seal_params)", "an ima_hash= that the kernel rejects is read as "\n                                                                        "no change because IMA then keeps this default"),\n', '')]),
    ('the check table not read', [(BF, '    for key, (want, check, why) in KERNEL_CONFIG_CHECKS.items():\n        if values.get(key) != want:', '    for key, (want, check, why) in {}.items():\n        if values.get(key) != want:')]),
    ('a missing option allowed', [(BF, '    for key, (want, check, why) in KERNEL_CONFIG_CHECKS.items():\n        if values.get(key) != want:', '    for key, (want, check, why) in KERNEL_CONFIG_CHECKS.items():\n        if key in values and values.get(key) != want:')]),
    ('a module (=m) taken for built in', [(BF, '    for key, (want, check, why) in KERNEL_CONFIG_CHECKS.items():\n        if values.get(key) != want:', '    for key, (want, check, why) in KERNEL_CONFIG_CHECKS.items():\n        if values.get(key) not in (want, "m"):')]),
    ('BPF LSM moved to the not-gated list', [(BF, '    "CONFIG_LSM": "only local', '    "CONFIG_BPF_LSM": "moved",\n    "CONFIG_LSM": "only local')]),
    ('a reason dropped from the not-gated list', [(BF, '    "CONFIG_GART_IOMMU": "iommu=<number> sizes the K8 GART aperture, which is not VT-d or AMD-Vi, so IO-1\'s answer stays",\n', '')]),
]
FAULTS.insert(0, ("control: no fault (must pass)", [(BF, "KERNEL_CONFIG_LIMIT = 4 << 20", "KERNEL_CONFIG_LIMIT = 4 << 20")]))
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(f[0].startswith(o) for o in ONLY)]
caught = planted = 0
for name, edits in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for d in ("src", "tools", "tests", "data", "image"):
            shutil.copytree(REPO / d, t / d, symlinks=True)
        for d in ("evidence", "lab", "release"):
            os.symlink(REPO / d, t / d)
        stale = False
        for rel, old, new in edits:
            f = t / rel
            text = f.read_text()
            if text.count(old) != 1:
                print(f"STALE  {name}: pattern found {text.count(old)} times in {rel}", flush=True); stale = True; break
            f.write_text(text.replace(old, new))
        if stale:
            continue
        env = dict(os.environ, PYTHONPATH=str(t / "src"), PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS,
                                "--deselect", "tests/test_boot_files.py::test_the_verifier_reads_its_own_list"],
                               cwd=t, env=env, capture_output=True, text=True, timeout=600)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (hung past 600 s)"
        last = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
        if name.startswith("control"):
            print(("CONTROL FAILED " if ok else "CONTROL PASSED ") + name + (f"  ({last[0][:110]})" if last else ""),
                  flush=True)
            continue
        planted += 1
        caught += ok
        print(("CAUGHT " if ok else "MISSED ") + name + (f"  ({last[0][:130]})" if last else ""), flush=True)
print(f"{caught}/{planted} planted faults caught")
