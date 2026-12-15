#!/usr/bin/env python3
"""Planted faults in tools/linkcheck.py (E-221): each one in a copy of the tool, then tests/test_linkcheck.py against that copy, which must fail.
Usage, from the repository's root: python3 evidence/fixes/linkcheck/mutants.py > evidence/fixes/linkcheck/mutants.txt"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
T = "tools/linkcheck.py"
MUTANTS = [
    ("always exits with 0 (KI-43 itself)", "    return 1 if bad else 0\n", "    return 0\n"),
    ("a file that cannot be read is not counted", '            print(f"{name}: cannot be read ({e.strerror})")\n            bad += 1\n',
     '            print(f"{name}: cannot be read ({e.strerror})")\n'),
    ("a missing anchor is not counted", '                print(f"{name}: missing anchor {target}")\n                bad += 1\n',
     '                print(f"{name}: missing anchor {target}")\n'),
    ("a missing file is not counted", '                print(f"{name}: missing file {target}")\n                bad += 1\n',
     '                print(f"{name}: missing file {target}")\n'),
    ("anchors not checked", "            elif frag and dest.suffix", "            elif False and dest.suffix"),
    ("code blocks checked too", '        text = re.sub(r"```.*?```", "", text, flags=re.S)\n', ""),
    ("inline code checked too", "        text = re.sub(r\"(`+)[^\\n]*?\\1\", \"\", text)", "        pass"),
    ("links with a scheme checked too", '            if re.match(r"^[a-z]+:", target) or target.startswith("mailto:"):\n                continue\n', ""),
    ("no usage without a root", "    if len(argv) < 3:                                              # a glob that found nothing must not pass in silence\n        print(__doc__.strip(), file=sys.stderr)\n        return 2\n", ""),
    ("a root without a file passes", "    if len(argv) < 3:", "    if len(argv) < 2:"),
    ("duplicate headings get no number", "            out.add(a if n == 0 else f\"{a}-{n}\")", "            out.add(a)"),
    ("letters beyond ASCII dropped from anchors", "    s = re.sub(r\"[^\\w\\- ]\", \"\", s)", "    s = re.sub(r\"[^a-z0-9\\- ]\", \"\", s)"),
    ("a link from / taken from the file system's root", "(root / path.lstrip(\"/\")).resolve() if path.startswith(\"/\") else ", ""),
    ("only the first file read", "    for name in argv[2:]:\n", "    for name in argv[2:3]:\n"),
]


def main() -> int:
    caught = 0
    for name, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = Path(tmp) / "w"
            (w / "tools").mkdir(parents=True)
            (w / "tests").mkdir()
            shutil.copy(REPO / T, w / T)
            shutil.copy(REPO / "tests" / "test_linkcheck.py", w / "tests" / "test_linkcheck.py")
            p = w / T
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            if subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True).returncode:
                print(f"VOID         {name}: the planted fault does not compile, so it proves nothing")
                continue
            # Without the test over the main documents: a fault must be caught by the tests' own small files, not by what the real documents
            # happen to hold (review of E-221, point 3).
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_linkcheck.py", "-k", "not main_documents"], cwd=w,
                               capture_output=True, text=True, timeout=600, env={"PATH": "/usr/bin:/bin"})
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
