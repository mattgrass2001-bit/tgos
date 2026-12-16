#!/usr/bin/env python3
"""Planted faults for E-256 (D-127): each fault weakens examination_problems() in a copy of tests/test_examined_kernels.py;
the copy's own tests must then fail. Run from the repository's root: python3 -I evidence/fixes/examined-kernels/tools/planted_faults.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
SRC = (REPO / "tests/test_examined_kernels.py").read_text(encoding="utf-8")

FAULTS = [
    ("withdrawn entries counted", '    if entry.get("withdrawn"):\n        return False\n', ""),
    ("untested releases held to the rule", "    return any(r in tested for r in releases)", "    return True"),
    ("an entry with no release name waits (RK-1)", "if not isinstance(releases, list) or not releases or not all(",
     "if not isinstance(releases, list) or not all("),
    ("a release name that is no version waits (RK-1)", " or not all(_is_version(r) for r in releases):", ":"),
    ("a version with trailing text counts as one (RK-1)", 're.fullmatch(r"[0-9]+', 're.match(r"[0-9]+'),
    ("kernel_version not checked", '        if not isinstance(kver, str) or not re.fullmatch(r"[0-9A-Za-z._+~-]{1,128}", kver):',
     "        if not isinstance(kver, str):"),
    ("a missing fixture passes", "if not p.is_file() or p.is_symlink()]", "if False]"),
    ("a linked fixture passes", "if not p.is_file() or p.is_symlink()]", "if not p.is_file()]"),
    ("row fields not checked", "            if bad:\n", "            if False:\n"),
    ("row count not checked", "            if len(rows) < fewest:", "            if False:"),
    ("vmlinuz binding dropped", '                if e.get("vmlinuz_sha256") != vmlinuz[0]:', "                if False:"),
    ("only the first image's entry bound", '            for e in entries:\n                if e.get("vmlinuz_sha256")',
     '            for e in entries[:1]:\n                if e.get("vmlinuz_sha256")'),
    ("two vmlinuz digests accepted", "        if len(vmlinuz) != 1:", "        if len(vmlinuz) < 1:"),
    ("System.map binding dropped", " or maps[0] != maps[1]:", ":"),
    ("param-effects header not checked", '        if not re.search(r"(?<![\\w.+~-])" + version',
     '        if False and not re.search(r"(?<![\\w.+~-])" + version'),
    ("param-effects name matched as a prefix (RK-3)", ' + version + r"(?![\\w.+~-])", ', " + version, "),
    ("thresholds zero", 'KINDS = {"early-words": ((3, 4), 20), "initcalls": ((4,), 500), "param-effects": ((3,), 50)}',
     'KINDS = {"early-words": ((3, 4), 0), "initcalls": ((4,), 0), "param-effects": ((3,), 0)}'),
    ("whole rule returns nothing", "    return problems\n\n\ndef _load", "    return []\n\n\ndef _load"),
]


def main() -> int:
    caught = 0
    env = dict(os.environ, PYTHONPATH=str(REPO / "src"), PYTHONDONTWRITEBYTECODE="1")
    for name, old, new in FAULTS:
        assert SRC.count(old) == 1, (name, SRC.count(old))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_examined_kernels.py"
            path.write_text(SRC.replace(old, new), encoding="utf-8")
            # the copy reads the repository's fixtures and lists (REPO = parents[1] of the copy would be wrong): point it back
            text = path.read_text(encoding="utf-8").replace("REPO = Path(__file__).resolve().parents[1]", f"REPO = Path({str(REPO)!r})")
            path.write_text(text, encoding="utf-8")
            run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(path)], cwd=tmp,
                                 capture_output=True, text=True, env=env)
        tail = [ln for ln in run.stdout.splitlines() if ln.startswith("FAILED") or " passed" in ln or " failed" in ln]
        ok = run.returncode == 1
        caught += ok
        print(f"{'CAUGHT' if ok else 'MISSED'}  {name}: exit {run.returncode}; " + "; ".join(tail[-3:]))
    print(f"{caught}/{len(FAULTS)} planted faults caught")
    return 0 if caught == len(FAULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
