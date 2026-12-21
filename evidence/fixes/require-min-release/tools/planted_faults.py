"""Planted faults for E-266 (D-131, `tgos verify-result --require-min-release`): each must make the tests fail.
Run from the repository's root: python3 evidence/fixes/require-min-release/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
CLI = "src/tgos/cli.py"
FAULTS = [
    (CLI, "release names compared as text", "    if known[-1][0] < want:", "    if known[-1][1] < floor:"),
    (CLI, "the oldest release counts", "    if known[-1][0] < want:", "    if known[0][0] < want:"),
    (CLI, "the last listed name counts (RM-2)", "    known = sorted({(k, n) for k, n in ((_release(n), n) for n in names) if k is not None})",
     "    known = [(k, n) for k, n in ((_release(n), n) for n in names) if k is not None]"),
    (CLI, "only the basis 'measured' (RM-4)", '    if k10.get("basis") not in TPM_BOUND_BASES:', '    if k10.get("basis") != "measured":'),
    (CLI, "a bad floor raises (RM-6)", "    if want is None:                         # the command line", "    if False:                         # the command line"),
    (CLI, "every name shown (RM-6)", 'n for _, n in known[-3:])', 'n for _, n in known)'),
    (CLI, "a failed K-10 accepted", '    if k10.get("status") != "pass":', '    if False:'),
    (CLI, "an attester-reported K-10 accepted", '    if k10.get("basis") not in TPM_BOUND_BASES:', '    if False:'),
    (CLI, "K-10 twice accepted", "    if len(found) != 1:\n        return f\"K-10 is in the result", "    if not found:\n        return f\"K-10 is in the result"),
    (CLI, "any floor accepted", "        if args.require_min_release is not None and _release(args.require_min_release) is None:",
     "        if False:"),
    (CLI, "leading zeros accepted", 'RELEASE = re.compile(r"(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})")',
     'RELEASE = re.compile(r"([0-9]{1,4})\\.([0-9]{1,4})\\.([0-9]{1,4})")'),
    (CLI, "any Unicode digit accepted", 'RELEASE = re.compile(r"(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,3})")',
     'RELEASE = re.compile(r"(0|[1-9]\\d{0,3})\\.(0|[1-9]\\d{0,3})\\.(0|[1-9]\\d{0,3})")'),
    (CLI, "a name with spaces accepted", "    m = RELEASE.fullmatch(text) if isinstance(text, str) else None",
     "    m = RELEASE.fullmatch(text.strip()) if isinstance(text, str) else None"),
    (CLI, "the floor never checked", "    if min_release is not None:\n        problem =", "    if False:\n        problem ="),
    (CLI, "the floor not passed on", "_requirement_problems(r, args.require_met, require_pass, args.require_min_release)",
     "_requirement_problems(r, args.require_met, require_pass)"),
    (CLI, "no TPM note for the floor alone", "if ((require_pass or args.require_min_release) and not args.require_met",
     "if (require_pass and not args.require_met"),
    (CLI, "the requirement not named", '+ ([f"the kernel and initrd of {args.require_min_release} or later (K-10)"] if args.require_min_release else []))',
     "+ [])"),
]
TESTS = ["tests/test_verify_result_release.py", "tests/test_verify_result_require.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, (name, orig.count(old))
    try:
        path.write_text(orig.replace(old, new))
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS], cwd=ROOT,
                               env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                               capture_output=True, text=True, timeout=300)
            ok, out = r.returncode != 0, r.stdout
        except subprocess.TimeoutExpired:
            ok, out = True, "FAILED (the tests did not end within 300 s)"
    finally:
        path.write_text(orig)
    caught += ok
    first = [l for l in out.splitlines() if l.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
