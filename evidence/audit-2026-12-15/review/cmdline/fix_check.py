"""Apply the suggested fixes to a scratch copy of src/ and run both test files on it."""
import shutil, subprocess, sys
from pathlib import Path
REVIEW = Path(".").resolve()
d = Path("evidence/audit-2026-12-15/review/cmdline/mut/fixed")
shutil.rmtree(d, ignore_errors=True)
shutil.copytree(REVIEW / "src", d / "src"); (d / "data").symlink_to(REVIEW / "data")
p = d / "src/tgos/policy/cmdline.py"
s = p.read_text()
edits = [
    # RC-1: kmod 34 (since v30) ends a word at every C isspace() character
    ('        elif c in " \\n\\0":', '        elif c in " \\n\\t\\v\\f\\r\\0":'),
    # RC-2: dracut-getarg uses the kernel's isspace (kernel_isspace, 0xA0 included); keep the C library's too (fail closed)
    ('    while pos < n and line[pos] in C_SPACE:\n        pos += 1\n    while pos < n:\n        param, val, pos = next_arg(line, pos, C_SPACE)',
     '    while pos < n and line[pos] in KSPACE:\n        pos += 1\n    while pos < n:\n        param, val, pos = next_arg(line, pos, KSPACE)'),
    # RC-4: systemd reads /proc/cmdline with its newline
    ('readings = (("systemd", split(systemd_split(line))), ("systemd-escape", split(systemd_split(line, retain_escape=False))),',
     'readings = (("systemd", split(systemd_split(line + "\\n"))), ("systemd-escape", split(systemd_split(line + "\\n", retain_escape=False))),'),
]
for old, new in edits:
    assert s.count(old) == 1, old
    s = s.replace(old, new)
p.write_text(s)
for t in ("tests/test_audit_cmdline.py", "evidence/audit-2026-12-15/review/cmdline/test_review_cmdline.py", "tests/test_cmdline_semantics.py"):
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rf", t], cwd=REVIEW,
                       env={"PYTHONPATH": str(d / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    print(t, "->", r.stdout.strip().splitlines()[-1])
    for l in r.stdout.splitlines():
        if l.startswith("FAILED"):
            print("   ", l[:160])
