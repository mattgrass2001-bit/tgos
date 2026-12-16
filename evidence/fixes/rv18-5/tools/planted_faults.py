"""Planted faults for RV18-5: each fault breaks a policy rule that the ported tests guard; the 0.1.8 cases must catch it.
Usage: python3 -I evidence/fixes/rv18-5/tools/planted_faults.py REPO OUT_DIR [F1 ...]. Copies REPO/src to OUT_DIR/src per fault, symlinks data/, runs the five files with
-k 0.1.8 and PYTHONPATH at the copy."""
import os, shutil, subprocess, sys
from pathlib import Path

REPO, OUT = Path(sys.argv[1]), Path(sys.argv[2])
FILES = ["tests/test_bootpath_r4.py", "tests/test_audit_policy.py", "tests/test_round4c.py", "tests/test_verdict_r4b.py",
         "tests/test_image_runtime.py"]
FAULTS = [
    ("F1 SB-3: a truncated signature list header is read as the end of the list",
     "src/tgos/eventlog/uefi.py", 'raise UEFIParseError("truncated EFI_SIGNATURE_LIST header")', "break"),
    ("F2 K-6: microcode.amd_sha_check=off not counted",
     "src/tgos/policy/cmdline.py", 'if name == "microcode.amd_sha_check" and value.lower().startswith("off"):',
     'if False and name == "microcode.amd_sha_check":'),
    ("F3 SB-1: a PCR 7 configuration event after the separator is not unexplained",
     "src/tgos/policy/measured.py", """mb.pcr7_unexplained.append(f"#{ev.index} configuration event '{v.name}' after the separator")""",
     "pass"),
    ("F4 SB-1: an odd PCR 7 separator is not unexplained",
     "src/tgos/policy/measured.py", """mb.pcr7_unexplained.append(f"#{ev.index} EV_SEPARATOR ({', '.join(odd)})")""", "pass"),
    ("F5 SB-2/K-1: a firmware db CA verifying after shim is not a wrong role",
     "src/tgos/policy/checks.py", "wrong_role = [a for a in certs if shim_start is not None and a.index > shim_start",
     "wrong_role = [a for a in certs if False and a.index > (shim_start or 0)"),
    ("F6 K-1/MB-2: every GRUB digest is allowlisted (as the first listed build)",
     "src/tgos/policy/measured.py", 'return self._by_digest.get((authenticode_hex or "").lower())',
     'return self._by_digest.get((authenticode_hex or "").lower()) or next(iter(self._by_digest.values()), None)'),
    ("F7 K-6: nopti not counted",
     "src/tgos/policy/cmdline.py", '    "nopti": "kernel page-table isolation', '    "nopti-x": "kernel page-table isolation'),
    ("F8 boot path: two GRUB kernel loads are no longer refused there (review RR-5, G4)",
     "src/tgos/policy/measured.py", 'if mb.bootloader != "grub" or mb.kernel_loads != 1:', 'if mb.bootloader != "grub":'),
    ("F9 MB-2: two GRUB kernel loads are no longer an anomaly",
     "src/tgos/policy/measured.py", "    if len(loads) > 1:\n        mb.anomalies.append(", "    if False:\n        mb.anomalies.append("),
]
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
ONLY = sys.argv[3:]
for name, rel, old, new in ([(None, None, None, None)] + FAULTS if not ONLY else [f for f in FAULTS if f[0].split()[0] in ONLY]):
    work = OUT / "work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    shutil.copytree(REPO / "src", work / "src")
    os.symlink(REPO / "data", work / "data")
    if rel:
        p = work / rel
        text = p.read_text()
        assert text.count(old) == 1, (name, text.count(old))
        p.write_text(text.replace(old, new))
    env["PYTHONPATH"] = str(work / "src")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-k", "0.1.8", *FILES],
                       cwd=REPO, env=env, capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:]
    failed = [l.split(" ")[1] for l in r.stdout.splitlines() if l.startswith("FAILED ")]
    print(f"{name or 'CONTROL (no fault)'}: {last}")
    for f in failed[:4]:
        print(f"    {f}")
    sys.stdout.flush()
