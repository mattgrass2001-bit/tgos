"""Planted faults in E-215's change (KI-112; F16 to F19 after the independent review): each is applied to a COPY of src/, and tests/test_output_bounds.py runs against it.
python3 -I evidence/fixes/output-bounds/planted-faults.py REPO_ROOT"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

M, C = "src/tgos/policy/measured.py", "src/tgos/policy/checks.py"
FAULTS = [
    ("F0 unchanged copy (control)", M, "LISTED_NAMED = 20", "LISTED_NAMED = 20"),
    ("F1 named() does not group texts by kind", M, 'kinds.setdefault(_EVENT_NUMBER.sub("#", text), [text, 0])[1] += 1',
     'kinds.setdefault(str(len(kinds)), [text, 0])[1] += 1'),
    ("F2 no limit on the kinds", M, "LISTED_NAMED = 20", "LISTED_NAMED = 10**9"),
    ("F3 items not cut", M, "ITEM_LIMIT = 1024", "ITEM_LIMIT = 10**9"),
    ("F4 the rest is not counted", M, 'out.append(f"and {rest:,} more {what} of', 'out.append(f"and {0:,} more {what} of'),
    ("F5 every number is an event number", M, '_EVENT_NUMBER = re.compile(r"#\\d+")', '_EVENT_NUMBER = re.compile(r"\\d+")'),
    ("F6 MB-2's boot_apps evidence lists every path", C, "[measured.cut(a.path) for a in mb.boot_apps[:measured.LISTED_NAMED]]",
     "[a.path for a in mb.boot_apps]"),
    ("F7 MB-2's anomalies evidence whole", C, '"anomalies": measured.named(mb.anomalies, "anomalies"),', '"anomalies": mb.anomalies,'),
    ("F8 MB-2's boot path problems whole", C, '"problems": measured.named(boot_path.problems, "problems"),',
     '"problems": boot_path.problems,'),
    ("F9 K-1's detail joins every reason", C, 'if ok else "; ".join(measured.named(reasons, "reasons")) + ".")',
     'if ok else "; ".join(reasons) + ".")'),
    ("F10 K-1's boot path problems whole", C, '"problems": measured.named(k1_path.problems, "problems"),',
     '"problems": k1_path.problems,'),
    ("F11 the pre-shim text names the path whole", M,
     "items = [f\"#{a.index} application logged as '{cut(a.path or a.type_name)}'\" for a in bp.preboot[:3]]",
     "items = [f\"#{a.index} application logged as '{a.path or a.type_name}'\" for a in bp.preboot[:3]]"),
    ("F12 the second-stage text names the path whole", M,
     "logged as '{cut(app.path or app.type_name)}')\"", "logged as '{app.path or app.type_name}')\""),
    ("F13 K-1's first-stage text names the path whole", C, "logged as '{measured.cut(first_app.path or first_app.type_name)}') - not a ",
     "logged as '{first_app.path or first_app.type_name}') - not a "),
    ("F14 boot_apps_total left out", C, '"boot_apps_total": len(mb.boot_apps),', ''),
    ("F16 SB-2's detail names every authority (review RB112-1)", C, '"; ".join(measured.named(names, "authorities")))',
     '"; ".join(names))'),
    ("F17 SB-2's unknown evidence whole", C, '"unknown": measured.named([a.subject for a in unknown]',
     '"unknown": (lambda x, *_: x)([a.subject for a in unknown]'),
    ("F18 the verifier's boot.authorities whole", "src/tgos/verifier/service.py", '"authorities": mbmod.named([', '"authorities": (lambda x, *_: x)(['),
    ("F19 authorities_total left out", C, '"authorities_total": len(certs) + len(non_cert),', ''),
    ("F15 K-1's decision reads the shown list without its count line", C,
     "        ok = not reasons\n", "        ok = not measured.named(reasons, 'reasons', limit=0)[:-1]\n"),
]


def main(repo: str) -> int:
    repo = Path(repo).resolve()
    for name, rel, old, new in FAULTS:
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(repo / "src", Path(tmp) / "src", ignore=shutil.ignore_patterns("__pycache__"))
            os.symlink(repo / "data", Path(tmp) / "data")
            target = Path(tmp) / rel
            text = target.read_text()
            if text.count(old) != 1:
                print(f"{name}: NOT APPLIED")
                continue
            target.write_text(text.replace(old, new))
            env = dict(os.environ, PYTHONPATH=f"{tmp}/src", PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", "-rf",
                                "tests/test_output_bounds.py"], cwd=repo, env=env, capture_output=True, text=True, timeout=1800)
            lines = r.stdout.strip().splitlines() or ["(no output)"]
            failed = [line.split(" ", 1)[1].split(" - ")[0].split("::")[-1] for line in lines if line.startswith("FAILED ")]
            print(f"{name}: {'CAUGHT' if failed else 'NOT CAUGHT'} - {lines[-1]}", flush=True)
            for f in failed[:4]:
                print(f"    {f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
