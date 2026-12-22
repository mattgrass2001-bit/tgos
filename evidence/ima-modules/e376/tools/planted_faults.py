"""Planted faults for E-376 (D-134, TGOS-REV-1): each fault weakens the withdrawal of single kernel modules in the list
reader, K-12 or tools/kernelmodules.py, and must make the E-376 tests fail. Each text to change must occur once in its file.
Run from the repository's root: python3 evidence/ima-modules/e376/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
KM, CHK, TOOL = "src/tgos/policy/kernelmodules.py", "src/tgos/policy/checks.py", "tools/kernelmodules.py"
FAULTS = [
    # the list reader
    (KM, "withdrawn_modules not read", '_withdrawn_modules(raw.get("withdrawn_modules", {})))', "{})"),
    (KM, "an empty reason accepted", "not isinstance(why, str) or not why.strip() or len(why)",
     "not isinstance(why, str) or len(why)"),
    (KM, "a long reason accepted", "not why.strip() or len(why) > _TEXT_LIMIT:", "not why.strip():"),
    (KM, "a key that is not a digest accepted", "        if not _HEX64.fullmatch(digest):\n            raise ValueError(\"'withdrawn_modules'",
     "        if False:\n            raise ValueError(\"'withdrawn_modules'"),
    (KM, "unknown entry keys accepted", "    if unknown:\n        raise ValueError(f\"unknown key(s)", "    if False:\n        raise ValueError(f\"unknown key(s)"),
    (KM, "the first list's withdrawal only", "            for digest, why in k.withdrawn_modules.items():\n",
     "            for digest, why in (k.withdrawn_modules.items() if k is found[0] else ()):\n"),
    (KM, "the union drops withdrawals", "images, releases, withdrawn, pulled), withdrawn", "images, releases, withdrawn), withdrawn"),
    # judge()
    (KM, "a withdrawn module file counted as known", "            if kernel.withdrawal(d) is not None:", "            if False:"),
    (KM, "a listed path judged before the withdrawal", "            if kernel.withdrawal(d) is not None:          # withdrawn wins",
     "            if kernel.withdrawal(d) is not None and d not in kernel.files:          # withdrawn wins"),
    (KM, "a withdrawn module from memory counted as known",
     "            elif kernel.withdrawal(buf.hex()) is not None:\n", "            elif False:\n"),
    (KM, "a reason cut at 80 characters", '"reason": shown(reason, _TEXT_LIMIT)}', '"reason": shown(reason)}'),
    (KM, "a withdrawn module firm after an opener", "        if not self.open_count:\n            self.withdrawn_firm += 1",
     "        if True:\n            self.withdrawn_firm += 1"),
    (KM, "no cap on the withdrawn modules shown", "        if len(self.withdrawn) < MAX_SHOWN:\n", "        if True:\n"),
    (KM, "a withdrawn module shown uncleaned", '"module": shown(path, _PATH_LIMIT), "sha256": digest,\n                                   "reason": shown(reason, _TEXT_LIMIT)}',
     '"module": path, "sha256": digest,\n                                   "reason": reason}'),
    # K-12
    (CHK, "an IMA word does not open a withdrawn module", "firm_withdrawn = 0 if words else f.withdrawn_firm",
     "firm_withdrawn = f.withdrawn_firm"),
    (CHK, "a firm withdrawn module does not fail", "    if withdrawn or f.wrong or firm or firm_withdrawn:\n",
     "    if withdrawn or f.wrong or firm:\n"),
    (CHK, "an open result does not name withdrawn modules", "        if f.withdrawn_count:\n            extra +=",
     "        if False:\n            extra +="),
    (CHK, "a failing result does not name the other withdrawn modules", "        if f.withdrawn_count > firm_withdrawn:",
     "        if False:"),
    (CHK, "the text names non-firm withdrawn entries as firm", "f.withdrawn[skip:skip + min(3, n)]", "f.withdrawn[:3]"),
    (CHK, "the text names non-firm unknown entries as firm", "f.unknown[:min(3, n)]", "f.unknown[:3]"),
    # the tool
    (TOOL, "canonical() drops withdrawals", '        if k.get("withdrawn_modules"):\n', "        if False:\n"),
    (TOOL, "withdraw takes any path", "        if not digests:\n", "        if False:\n"),
    (TOOL, "withdraw takes any reason", '    if not reason or len(reason) > 300 or not all(" " <= c <= "~" for c in reason):\n',
     "    if False:\n"),
    (TOOL, "withdraw twice", "        if not new:\n", "        if False:\n"),
    (TOOL, "verify takes a withdrawal of no listed module", "for d in sorted(k.withdrawn_modules) if d not in k.files and d not in k.unpacked]",
     "for d in sorted(k.withdrawn_modules) if False]"),
    (TOOL, "withdraw takes only the file's digest", 'for key in ("modules", "unpacked") for d, p in entry.get(key, {}).items()',
     'for key in ("modules",) for d, p in entry.get(key, {}).items()'),
    (TOOL, "the tool rewrites a file with an unknown key", "        if unknown:\n            raise SystemExit", "        if False:\n            raise SystemExit"),
    (TOOL, "add says nothing of a new build", '                print(f"{kver}: {rel} is a new build of a withdrawn module', '                print(f"{kver}: {rel} is a new build'),
]
TESTS = ["tests/test_module_withdrawal.py", "tests/test_kernel_modules.py", "tests/test_ima_critical_data.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
    try:
        path.write_text(orig.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
