#!/usr/bin/python3
"""Each surviving fault of mutants2.py, planted in a copy; the round-2 gap tests must fail on it.
    python3 -I review/updates/round2/gaps_vs_mutants.py <repo>"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
SRC = Path(sys.argv[1]); PROG = "image/files/usr/libexec/tgos/tgos-update-rule"
F = [("B3 no fstat check", "        check(os.fstat(fd))\n", ""),
     ("B4 O_NONBLOCK dropped", "os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC", "os.O_RDONLY | os.O_CLOEXEC"),
     ("B6 signed after a policy repair", "    if ok and not written and not put and not failed:", "    if ok and not put and not failed:"),
     ("B8 policy read without following a link", "    data = read_file(path, MAX_POLICY)", "    data = read_file(path, MAX_POLICY, follow=path != POLICY)"),
     ("B10 AttributeError not caught", "    except (OSError, ValueError, AttributeError) as e:", "    except (OSError, ValueError) as e:")]
with tempfile.TemporaryDirectory() as t:
    base = Path(t) / "repo"
    for d in ("image", "data", "docs", "src"):
        shutil.copytree(SRC / d, base / d, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    f = base / PROG; orig = f.read_text()
    for name, old, new in F:
        assert orig.count(old) == 1, name
        f.write_text(orig.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-k", "gap2", "review/updates/round2/test_review_round2.py"],
                           env=dict(os.environ, TGOS_REPO=str(base), PYTHONPATH=str(SRC / "src")), capture_output=True, text=True, timeout=300)
        print(f"{name}: {r.stdout.strip().splitlines()[-1]}", *[l for l in r.stdout.splitlines() if l.startswith("FAILED")], sep="\n  ")
        f.write_text(orig)
