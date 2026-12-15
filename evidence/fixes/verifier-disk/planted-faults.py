"""Planted faults for E-217 (D-108, the verifier's disk use): each fault changes a copy of src/ in one place, and
tests/test_verifier_disk.py runs on that copy. A fault counts as caught when at least one test fails.

Run from the repository's root: python3 evidence/fixes/verifier-disk/planted-faults.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SVC, CLI = "tgos/verifier/service.py", "tgos/cli.py"
FAULTS = [
    ("F0 control (no change)", SVC, "", ""),
    ("F1 nothing is removed to make room", SVC,
     "while self.used + len(data) > self.limit and self.files:", "while False:"),
    ("F2 the newest file is removed first", SVC, "oldest, size = self.files.popitem(last=False)",
     "oldest, size = self.files.popitem(last=True)"),
    ("F3 files from before a restart are not counted", SVC, "self.used = sum(self.files.values())", "self.used = 0"),
    ("F4 a body larger than the limit is written anyway", SVC,
     "if len(data) > self.limit:\n            return False", "if False:\n            return False"),
    ("F5 a rewritten file is counted twice", SVC, "previous = self.files.pop(name, None)", "previous = None"),
    ("F6 a failed write is counted", SVC, "                    pass\n                raise",
     "                    pass\n                self.used += len(data)\n                raise"),
    ("F7 old files ordered by name, not by time", SVC, "found.append((st.st_mtime_ns, e.name, st.st_size))",
     "found.append((0, e.name, st.st_size))"),
    ("F8 the audit log is never rotated", SVC, "if size and size + len(line.encode()) > self.audit_limit:",
     "if False:"),
    ("F9 one old audit file too many is kept", SVC, "for n in range(self.audit_keep, 0, -1):",
     "for n in range(self.audit_keep + 1, 0, -1):"),
    ("F10 the audit limit is not read from the module", SVC,
     "self.audit_limit, self.audit_keep = AUDIT_LIMIT, AUDIT_KEEP",
     "self.audit_limit, self.audit_keep = 64 * 1024 * 1024, AUDIT_KEEP"),
    ("F11 the store_limit argument is ignored", SVC, "STORE_LIMIT if store_limit is None else store_limit",
     "STORE_LIMIT"),
    ("F12 --store-limit read as KiB", CLI, "args.store_limit * 1024 * 1024", "args.store_limit * 1024"),
    ("F13 the audit says evidence was kept when it was not", SVC, "evidence_stored=evidence_stored",
     "evidence_stored=True"),
    ("F14 the signed result is written past the store", SVC,
     'self.store.put(f"{int(time.time())}-{sid}.json", json.dumps(signed, indent=2).encode())',
     '(self.state / "results" / f"{int(time.time())}-{sid}.json").write_bytes(json.dumps(signed, indent=2).encode())'),
    ("F15 a limit of 0 is accepted", SVC, "if limit < 1:", "if limit < 0:"),
    ("F16 a file removed by someone else stops the store", SVC,
     "except FileNotFoundError:\n                    pass", "except PermissionError:\n                    pass"),
    # after the independent review (RD-1 to RD-4)
    ("F17 RD-2 evidence pushed out by its result is recorded as kept", SVC,
     "evidence_stored = evidence_stored and self.store.holds(", "evidence_stored = evidence_stored or self.store.holds("),
    ("F18 RD-3 a file that cannot be removed stops the store", SVC,
     "except OSError:\n                    stuck.append", "except PermissionError:\n                    stuck.append"),
    ("F19 RD-3 a file that cannot be removed is counted as the newest", SVC,
     "self.files.move_to_end(kept, last=False)", "pass"),
    ("F20 RD-3 data is written although no room could be made", SVC,
     "if self.used + len(data) > self.limit:\n                if previous", "if False:\n                if previous"),
    ("F21 RD-1 audit lists are not cut", SVC, "for v in value[:AUDIT_ITEMS]]", "for v in value]"),
    ("F22 RD-1 audit strings are not cut", SVC, "return value if len(value) <= AUDIT_TEXT else",
     "return value if True else"),
    ("F23 RD-4 --store-limit 0 reaches the verifier", CLI, 'type=_at_least_one, metavar="MiB"', 'type=int, metavar="MiB"'),
]
TESTS = ["tests/test_verifier_disk.py"]

caught = 0
for name, rel, old, new in FAULTS:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(ROOT / "src", Path(tmp) / "src")
        os.symlink(ROOT / "data", Path(tmp) / "data")
        f = Path(tmp) / "src" / rel
        text = f.read_text()
        if old:
            assert text.count(old) == 1, f"{name}: the text to change is not unique ({text.count(old)})"
            f.write_text(text.replace(old, new))
        env = dict(os.environ, PYTHONPATH=str(Path(tmp) / "src"), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=ROOT, env=env,
                           capture_output=True, text=True)
        failing = sorted(set(re.findall(r"^FAILED tests/test_verifier_disk\.py::(\S+)", r.stdout, re.M)))
        summary = (r.stdout.strip().splitlines() or ["(no output)"])[-1]
        ok = (r.returncode == 0) if not old else (r.returncode != 0)
        caught += ok and bool(old)
        print(f"{name}: {summary} -> {'ok' if ok else 'NOT CAUGHT'}")
        for t in failing:
            print(f"    {t}")
print(f"caught {caught} of {len(FAULTS) - 1}")
