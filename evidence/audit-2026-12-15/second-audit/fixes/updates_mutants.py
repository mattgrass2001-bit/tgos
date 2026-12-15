#!/usr/bin/python3
"""Planted faults in the fix of U-1, U-2 and U-3: each one must make tests/test_audit2_updates.py or tests/test_update_source.py fail.

Copies the repository's src, image, data, packaging, tests and the one evidence file the tests read into a temporary folder, plants one
fault at a time there, and runs both test files. The repository itself is never changed.
    python3 -I evidence/audit-2026-12-15/second-audit/fixes/updates_mutants.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
RULES = "image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules"
PROG = "image/files/usr/libexec/tgos/tgos-update-rule"
UNIT = "image/files/usr/lib/systemd/system/tgos-update-rule.service"
CHECK = "image/build/polkit-check.py"
# (name, file, old text, new text)
MUTANTS = [
    ("U-1 rollback left out of the rule", RULES, '        "org.projectatomic.rpmostree1.rollback",\n', ""),
    ("U-1 cleanup left out of the rule", RULES, '        "org.projectatomic.rpmostree1.cleanup",\n', ""),
    ("U-1 cancel left out of the rule", RULES, '        "org.projectatomic.rpmostree1.cancel",\n', ""),
    ("U-1 deploy left out of the rule", RULES, '        "org.projectatomic.rpmostree1.deploy",\n', ""),
    ("U-1 upgrade asks too", RULES, '"org.projectatomic.rpmostree1.rollback",', '"org.projectatomic.rpmostree1.rollback", "org.projectatomic.rpmostree1.upgrade",'),
    ("U-1 client-management asks too", RULES, '"org.projectatomic.rpmostree1.rollback",', '"org.projectatomic.rpmostree1.rollback", "org.projectatomic.rpmostree1.client-management",'),
    ("U-1 AUTH_SELF_KEEP instead of an administrator", RULES, "polkit.Result.AUTH_ADMIN_KEEP :", "polkit.Result.AUTH_SELF_KEEP :"),
    ("U-1 kept also for remote sessions", RULES, ": polkit.Result.AUTH_ADMIN;", ": polkit.Result.AUTH_ADMIN_KEEP;"),
    ("U-1 an arrow function (duktape cannot run it)", RULES, "polkit.addRule(function(action, subject) {", "polkit.addRule((action, subject) => {"),
    ("U-1 the file sorts after the base's", RULES, None, "rename:usr/share/polkit-1/rules.d/rpm-ostree-tgos.rules"),
    ("U-1 build makes existing folders 0755 again", "image/build/build.sh", '  [[ -d "/$d" ]] || install -d -m 0755 "/$d"; done', '  install -d -m 0755 "/$d"; done'),
    ("U-1 build does not run the check", "image/build/build.sh", 'python3 "$CTX/image/build/polkit-check.py"\n', ""),
    ("U-1 check ignores /etc", CHECK, 'DIRS = ("etc/polkit-1/rules.d", ', 'DIRS = ('),
    ("U-1 check ignores a file of the same name in /etc", CHECK, "or (f.name == OURS and d != HOME)", ""),
    ("U-1 check ignores the mode", CHECK, "or ours.stat().st_mode & 0o7777 != 0o644", ""),
    ("U-2 strict decoding again", PROG, 'return data.decode("utf-8", "replace")', 'return data.decode("utf-8")'),
    ("U-2 no word in the journal", PROG, '        log(4, f"{path} has bytes that are not UTF-8: read as the container tools read them, as U+FFFD")\n', ""),
    ("U-2 decoding errors make the file unreadable", PROG, 'return data.decode("utf-8", "replace")', 'raise ValueError("not UTF-8")'),
    ("U-3 keys not checked", PROG, "    put, failed = keys(rules)\n", "    put, failed = [], []\n"),
    ("U-3 a link counts as right", PROG, "if not mine.is_symlink() and mine.read_bytes() == want:", "if mine.read_bytes() == want:"),
    ("U-3 a missing image copy is ignored", PROG, "            failed.append(name)\n            continue\n        try:\n            if not", "            continue\n        try:\n            if not"),
    ("U-3 a failure ends with 0", PROG, "        return 1 if failed else 0\n    write(POLICY", "        return 0\n    write(POLICY"),
    ("U-3 'signed' said after a key was put back", PROG, "        if not put and not failed:\n", "        if not failed:\n"),
    ("U-3 key written with mode 0600", PROG, "os.fchmod(f.fileno(), 0o644)", "os.fchmod(f.fileno(), 0o600)"),
    ("U-3 the unit may not write the key folder", UNIT, "ReadWritePaths=/etc/containers -/etc/pki/containers", "ReadWritePaths=/etc/containers"),
]
TESTS = ["tests/test_audit2_updates.py", "tests/test_update_source.py"]


def main() -> int:
    survived = 0
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "repo"
        for d in ("src", "image", "data", "packaging", "tests", "tools", "lab", ".github", "release"):
            if (REPO / d).exists():
                shutil.copytree(REPO / d, base / d, ignore=shutil.ignore_patterns("__pycache__"))
        ev = "evidence/fixes/round3/review/image/r1_actors_in_image.txt"
        (base / ev).parent.mkdir(parents=True)
        shutil.copy(REPO / ev, base / ev)
        clean = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=base,
                               env=dict(os.environ, PYTHONPATH="src"), capture_output=True, text=True)
        print(f"without a fault: {clean.stdout.strip().splitlines()[-1]}")
        for name, rel, old, new in MUTANTS:
            f = base / rel
            text = f.read_text()
            if old is None:
                target = base / "image/files" / new.split(":", 1)[1]
                f.rename(target)
            else:
                assert text.count(old) == 1, (name, old)
                f.write_text(text.replace(old, new))
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=base,
                               env=dict(os.environ, PYTHONPATH="src"), capture_output=True, text=True)
            caught = r.returncode != 0
            first = next((line for line in r.stdout.splitlines() if line.startswith("FAILED")), "")
            print(f"{'caught  ' if caught else 'SURVIVED'} {name}: {first.split(' - ')[0][7:] if first else ''}")
            survived += not caught
            if old is None:
                target.rename(f)
            else:
                f.write_text(text)
    print(f"{len(MUTANTS) - survived} of {len(MUTANTS)} planted faults caught")
    return 1 if survived else 0


if __name__ == "__main__":
    raise SystemExit(main())
