#!/usr/bin/python3
"""Build test roots (as tests/test_base_checks.py's udev_root does) and run the old (e633d6c) and new (0a9dc70) udev-check.py on each.
Exit 1 of a check = the build stops. Prints one line per case: old/new exit code and the new check's findings."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD, NEW = HERE / "udev-check-old.py", HERE / "udev-check-new.py"
BASE_RULES = {"50-udev-default.rules": 'SUBSYSTEM=="input", IMPORT{builtin}="input_id"\nSUBSYSTEM=="input", GROUP="input"\nSUBSYSTEM=="input", KERNEL=="js[0-9]*", MODE="0664"\n',
              "60-steam-input.rules": 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"\n'
                                      'KERNEL=="hidraw*", ATTRS{idVendor}=="28de", MODE="0660", TAG+="uaccess"\n'}


def build(root: Path, rules=None, hwdb=None, tmpfiles=None) -> Path:
    if root.exists():
        shutil.rmtree(root)
    for name, text in {**BASE_RULES, **(rules or {})}.items():
        f = root / "usr/lib/udev/rules.d" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    for name, text in (hwdb or {}).items():
        f = root / "usr/lib/udev/hwdb.d" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    for name, text in (tmpfiles or {}).items():
        f = root / "usr/lib/tmpfiles.d" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return root


def run(check: Path, root: Path):
    p = subprocess.run(["python3", "-I", str(check), "--root", str(root)], capture_output=True, text=True)
    return p.returncode, (p.stderr + p.stdout).strip()


def main():
    cases = json.loads(Path(sys.argv[1]).read_text())
    work = HERE / "roots"
    for c in cases:
        root = build(work / c["name"], c.get("rules"), c.get("hwdb"), c.get("tmpfiles"))
        o, otext = run(OLD, root)
        n, ntext = run(NEW, root)
        verdict = "REGRESSION (old stops, new passes)" if o == 1 and n == 0 else "same" if o == n else f"differs"
        print(f"== {c['name']}: old={o} new={n} -> {verdict}")
        if "-v" in sys.argv:
            print("   old:", otext.replace("\n", "\n        ")[:1500])
            print("   new:", ntext.replace("\n", "\n        ")[:1500])


if __name__ == "__main__":
    main()
