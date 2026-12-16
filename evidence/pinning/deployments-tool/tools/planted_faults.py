"""Planted faults for tools/deployments.py (E-259): each must make tests/test_deployments_tool.py fail."""
import subprocess, sys
from pathlib import Path
ROOT = Path(sys.argv[1]); TOOL = ROOT / "tools/deployments.py"
FAULTS = [
    ("no composefs header check", "for at, magic in (_HEADER, _SUPER):", "for at, magic in (_SUPER,):"),
    ("no EROFS superblock check", "for at, magic in (_HEADER, _SUPER):", "for at, magic in (_HEADER,):"),
    ("file link followed", "_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW |", "_FILE_FLAGS = os.O_RDONLY |"),
    ("directory links followed", "_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |", "_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY |"),
    ("accepts any file type", "if not stat.S_ISREG(os.fstat(leaf).st_mode):", "if False:"),
    ("digest skips the header", "h = hashlib.sha256(head)", "h = hashlib.sha256()"),
    ("any build id but dev accepted", 'if d["build_id"] != RELEASE_BUILD:', 'if (d["build_id"] or "dev").startswith("dev"):'),
    ("image not compared", 'if d["image"] != args.image:', "if False:"),
    ("version not compared", 'if d["tgos_version"] != args.release:', "if False:"),
    ("release name not checked", "if not _RELEASE.fullmatch(args.release):", "if False:"),
    ("digest form not checked", "if not _HEX64.fullmatch(args.cfs_sha256):", "if False:"),
    ("other image's entry extended", 'if e.get("image") != args.image:', "if False:"),
    ("withdrawn entry extended", 'if e.get("withdrawn"):', "if False:"),
    ("releases type not checked", "if not isinstance(releases, list):", "if False:"),
    ("release listed twice", "if args.release in releases:", "if False:"),
    ("written before verifying", "if _verify(staged, shown=path) != 0:", "if False:"),
    ("staged file left behind", "        if staged.exists():\n            staged.unlink()", "        pass"),
    ("any directory is a deployment", "if not _DEPLOYMENT.fullmatch(d.name) or", "if"),
    ("deployment path link followed", "or real != real_root / d.relative_to(sysroot) or", "or"),
    ("several deployments: first taken", "if len(found) != 1:", "if not found:"),
    ("verify misses duplicates", 'problems += [f"{d[:16]}... is listed {n} times" for d, n in seen.items() if n > 1]', "pass"),
    ("verify accepts any image", "if e.image not in IMAGES.values():", "if False:"),
    ("verify passes a missing list", 'if lst.source.endswith(("(missing)", "(unreadable)")):', "if False:"),
    ("booted read for any sysroot", "if sysroot.resolve() != RUNNING_SYSROOT.resolve():", "if False:"),
    ("first of two ostree= taken", "if len(values) != 1:", "if not values:"),
    ("booted by name only", '"booted": real == booted,', '"booted": booted is not None and d.name == booted.name,'),
    ("deep JSON crashes", "except (OSError, ValueError, UnicodeDecodeError, RecursionError):", "except (OSError, ValueError, UnicodeDecodeError):"),
    ("untrusted text unescaped", "is TGOS {d['tgos_version']!r:.80}", "is TGOS {d['tgos_version']}"),
    ("imports from a shared directory", "if os.stat(d).st_mode & stat.S_IWOTH:", "if False:"),
    ("read imports the package", "            found = deployments(Path(args.sysroot))\n            print(", "            _tgos()\n            found = deployments(Path(args.sysroot))\n            print("),
    ("IMAGES drifts", '"nvidia-open": "tgos-nvidia"}', '"nvidia-open": "tgos-nvidia", "x": "tgos"}'),
]
orig = TOOL.read_text()
caught = 0
try:
    for name, old, new in FAULTS:
        assert orig.count(old) == 1, name
        TOOL.write_text(orig.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_deployments_tool.py"],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
        ok = r.returncode != 0
        caught += ok
        last = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
        print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {last[0][:120] if last else ''}")
finally:
    TOOL.write_text(orig)
print(f"{caught}/{len(FAULTS)} planted faults caught")
