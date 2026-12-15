"""Planted faults, second round: the reviewer's 16 mutants (../review/cmdline/mutants.py) and 8 more for the second-round
changes, each planted in a scratch copy of src/ and run against tests/test_audit_cmdline.py.

The reviewer's M15 named the first round's dracut call `next_arg(line, pos, C_SPACE)`; the second round reads dracut with the
kernel's isspace(), so M15 is planted in the new call. The other 15 apply unchanged. Run from the repository root:
  python3 -I evidence/audit-2026-12-15/fixes/cmdline_mutants.py
Every scratch copy goes to a temporary directory that is removed afterwards. Prints CAUGHT or NOT CAUGHT for each mutant.
"""
from __future__ import annotations

import ast
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
F = "src/tgos/policy/cmdline.py"
TESTS = "tests/test_audit_cmdline.py"


def reviewer_mutants() -> dict[str, tuple[str, str]]:
    tree = ast.parse((ROOT / "evidence/audit-2026-12-15/review/cmdline/mutants.py").read_text())
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "MUTANTS")
    return ast.literal_eval(node.value)


MUTANTS = reviewer_mutants()
MUTANTS["M15 dracut reading: stops at '--'"] = (
    "        param, val, pos = next_arg(cmdline, pos)\n        out.append((param, val))",
    "        param, val, pos = next_arg(cmdline, pos)\n        if param == '--' and val is None:\n            break\n"
    "        out.append((param, val))")
MUTANTS.update({
    "S1 kmod: only ' ' and newline end an option (RC-1 undone)": (
        '        elif c in KMOD_SPACE or c == "\\0":', '        elif c in " \\n\\0":'),
    "S2 kmod: tab is no separator": (
        'KMOD_SPACE = frozenset(" \\t\\n\\v\\f\\r")', 'KMOD_SPACE = frozenset(" \\n\\v\\f\\r")'),
    "S3 dracut: the C library's isspace(), no 0xA0 (RC-2 undone)": (
        "    while pos < n and cmdline[pos] in KSPACE:\n        pos += 1\n    while pos < n:\n"
        "        param, val, pos = next_arg(cmdline, pos)",
        "    while pos < n and cmdline[pos] in KSPACE:\n        pos += 1\n    while pos < n:\n"
        "        param, val, pos = next_arg(cmdline.replace('\\xa0', 'x'), pos)"),
    "S4 dracut: getcmdline()'s trailing space left out": (
        '    cmdline = " ".join(part.strip(" \\t") for part in line.split("\\n")) + " "',
        '    cmdline = " ".join(part.strip(" \\t") for part in line.split("\\n"))'),
    "S5 systemd: read without the trailing newline (RC-4 undone)": (
        '        with_newline = line + "\\n" ', '        with_newline = line + "" '),
    "S6 debug units: no longer user-space words": (
        '"init", "systemd.wants", "rd.systemd.wants", "systemd.unit", "rd.systemd.unit")', '"init")'),
    "S7 debug units: unit_name_mangle()'s .service not added": (
        "    return v is not None and (v in DEBUG_UNITS or v + \".service\" in DEBUG_UNITS)",
        "    return v is not None and v in DEBUG_UNITS"),
    "S8 init's argv: --unit not judged": (
        "    out.gating += init_argv_debug_units(cmd) ", "    out.gating += [] "),
})


def run(name: str, old: str, new: str, base: Path) -> bool:
    d = base / name.split()[0]
    shutil.copytree(ROOT / "src", d / "src")
    (d / "data").symlink_to(ROOT / "data")             # the policy reads data/ next to src/
    p = d / F
    text = p.read_text()
    assert not old or text.count(old) == 1, (name, text.count(old))
    p.write_text(text.replace(old, new) if old else text)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", TESTS], cwd=ROOT,
                       env={"PYTHONPATH": str(d / "src"), "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
                       capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1]
    failed = [ln.split(" - ")[0].replace(f"FAILED {TESTS}::", "") for ln in r.stdout.splitlines() if ln.startswith("FAILED")]
    print(f"{name}\n    {'CAUGHT' if r.returncode else 'NOT CAUGHT'}: {last}")
    for f in failed[:3]:
        print("      ", f)
    return r.returncode != 0


def main() -> None:
    base = Path(tempfile.mkdtemp(prefix="cmdline-mutants-"))
    try:
        assert not run("M0 control: no fault planted", "", "", base), "the tests fail on the unchanged code"
        caught = [run(name, old, new, base) for name, (old, new) in MUTANTS.items()]
    finally:
        shutil.rmtree(base, ignore_errors=True)
    first = [c for name, c in zip(MUTANTS, caught) if name.startswith("M")]
    print(f"caught {sum(caught)} of {len(caught)} (the reviewer's: {sum(first)} of {len(first)}; "
          f"second round's: {sum(caught) - sum(first)} of {len(caught) - len(first)})")


if __name__ == "__main__":
    main()
