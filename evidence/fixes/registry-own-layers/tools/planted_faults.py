#!/usr/bin/env python3
"""Planted faults for E-257: each fault weakens the registry reader in a copy of tools/bootfiles.py; the tests of
tests/test_bootfiles_own_layers.py, pointed at that copy, must then fail. Run from the repository's root:
python3 -I evidence/fixes/registry-own-layers/tools/planted_faults.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
TOOL = (REPO / "tools/bootfiles.py").read_text(encoding="utf-8")
TESTS = (REPO / "tests/test_bootfiles_own_layers.py").read_text(encoding="utf-8")

FAULTS = [
    ("TGOS's layers not read", "    return set(range(len(base_ids), len(ids)))", "    return set()"),
    ("a TGOS image without a base label read as a base", "    if base is None and not any(k.startswith(\"io.tgos.\") for k in labels):",
     "    if base is None:"),
    ("first layers not compared with the base's", " or ids[:len(base_ids)] != base_ids:", ":"),
    ("no layer above the base accepted", " or len(ids) <= len(base_ids) or ", " or "),
    ("layer digests that do not pair up accepted", "    if len(ids) != len(manifest[\"layers\"]):", "    if False:"),
    ("whiteouts not looked at", "        return f\"/{name} deletes /{target}\" if _over_boot_files(target) else None",
     "        return None"),
    ("opaque markers not looked at", "        return f\"/{name} empties /{d}\" if _over_boot_files(d) else None",
     "        return None"),
    ("directories above a boot file not counted", "    if path in _BOOT_DIRS or (len(parts) == 4 and parts[:3] == [\"usr\", \"lib\", \"modules\"]):",
     "    if False:"),
    ("a linked boot file in a TGOS layer accepted", "        return None if member.isfile() else f\"/{name} is no regular file\"",
     "        return None"),
    ("a linked directory in a TGOS layer accepted", "    return None if member.isdir() else f\"/{name} is no directory\"",
     "    return None"),
    ("names stripped the old way", "    return posixpath.normpath(\"/\" + name).lstrip(\"/\")", "    return name.lstrip(\"./\")"),
    ("TGOS's layers read before the base's", "    for i in sorted(labelled | own):", "    for i in sorted(labelled | own, reverse=True):"),
    ("a TGOS layer may not replace a labelled file", "        if key in found and not mine and not found[key][\"own\"]:",
     "        if key in found and not found[key][\"own\"]:"),
    ("links a TGOS layer made not remembered (RR-1)", "(links.add if member.issym() else links.discard)(name)",
     "(links.discard)(name)"),
    ("a member below a remembered link accepted (RR-1)", "        if above in links:", "        if False:"),
    ("a member below /lib accepted (RR-2)", "    if parts[0] == \"lib\" and len(parts) > 1:", "    if False:"),
    ("labels of another type not refused (RR-3)", "    if not isinstance(labels, dict):", "    if labels is None:"),
]


def main() -> int:
    caught = 0
    env = dict(os.environ, PYTHONPATH=f"{REPO / 'src'}{os.pathsep}{REPO / 'tests'}", PYTHONDONTWRITEBYTECODE="1")
    for name, old, new in FAULTS:
        if TOOL.count(old) != 1:
            print(f"BROKEN  {name}: the text to change is found {TOOL.count(old)} times")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            tool = Path(tmp) / "bootfiles.py"
            tool.write_text(TOOL.replace(old, new), encoding="utf-8")
            tests = Path(tmp) / "test_planted.py"
            tests.write_text(TESTS.replace('ROOT / "tools/bootfiles.py"', repr(str(tool))), encoding="utf-8")
            run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tests)], cwd=tmp,
                                 capture_output=True, text=True, env=env)
        tail = [ln for ln in run.stdout.splitlines() if " passed" in ln or " failed" in ln]
        ok = run.returncode == 1
        caught += ok
        print(f"{'CAUGHT' if ok else 'MISSED'}  {name}: exit {run.returncode}; " + "; ".join(tail[-1:]))
    print(f"{caught}/{len(FAULTS)} planted faults caught")
    return 0 if caught == len(FAULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
