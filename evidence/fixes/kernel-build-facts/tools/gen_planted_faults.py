from pathlib import Path
src = Path("evidence/fixes/ki150/tools/planted_faults_gate.py").read_text()
rest = src[src.index("ONLY = sys.argv[2:]"):]
keys = ["CONFIG_MODULE_SIG", "CONFIG_SECURITY_LOCKDOWN_LSM", "CONFIG_SECURITY_LOCKDOWN_LSM_EARLY", "CONFIG_BPF_LSM",
        "CONFIG_SYSCTL", "CONFIG_INTEL_IOMMU", "CONFIG_AMD_IOMMU", "CONFIG_RANDOMIZE_BASE"]
bf = Path("src/tgos/policy/bootfiles.py").read_text()
loop = "    for key, (want, check, why) in KERNEL_CONFIG_CHECKS.items():\n        if values.get(key) != want:"
faults = []
for k in keys:
    start = bf.index(f'    "{k}": (')
    end = bf.index("),\n", start) + 3
    faults.append((f"{k} not gated", [("BF", bf[start:end], "")]))
faults += [
    ("the check table not read", [("BF", loop, loop.replace("KERNEL_CONFIG_CHECKS.items()", "{}.items()"))]),
    ("a missing option allowed", [("BF", loop, loop.replace("if values.get(key) != want:", "if key in values and values.get(key) != want:"))]),
    ("a module (=m) taken for built in", [("BF", loop, loop.replace("if values.get(key) != want:", 'if values.get(key) not in (want, "m"):'))]),
    ("BPF LSM moved to the not-gated list", [("BF", '    "CONFIG_LSM": "only local', '    "CONFIG_BPF_LSM": "moved",\n    "CONFIG_LSM": "only local')]),
    ("IMA default hash gated again but not named", [("BF", '    "CONFIG_IMA_DEFAULT_HASH": "an ima_hash=', '    "CONFIG_IMA_DEFAULT_HASHX": "an ima_hash=')]),
    ("a reason dropped from the not-gated list", [("BF", bf[bf.index('    "CONFIG_GART_IOMMU": '):bf.index("\n", bf.index('    "CONFIG_GART_IOMMU": ')) + 1], "")]),
]
for name, edits in faults:
    for _, old, _ in edits:
        assert bf.count(old) == 1, name
body = "FAULTS = [\n" + "".join(f"    ({name!r}, [" + ", ".join(f"(BF, {o!r}, {n!r})" for _, o, n in edits) + "]),\n"
                               for name, edits in faults) + "]\n"
head = '''"""Planted faults for E-255 (D-126: the kernel build options a check takes for granted): copy src/, tools/, tests/, data/
and image/ to a temp dir (evidence/, lab/ and release/ linked), apply one fault, run the tests of this change there. A fault
is caught when the run fails. Usage: python3 planted_faults.py REPO [PREFIX...]"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
BF = "src/tgos/policy/bootfiles.py"
TESTS = ["tests/test_kernel_build_facts.py", "tests/test_kernel_config_gate.py", "tests/test_boot_files.py"]
'''
tail = 'FAULTS.insert(0, ("control: no fault (must pass)", [(BF, "KERNEL_CONFIG_LIMIT = 4 << 20", "KERNEL_CONFIG_LIMIT = 4 << 20")]))\n'
Path("evidence/fixes/kernel-build-facts/tools/planted_faults.py").write_text(head + body + tail + rest)
