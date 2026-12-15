"""Planted faults in K-10 after the review fixes (E-211): which ones do the repository's tests catch?

The review's 16 faults (review/mutants.py), adapted to the fixed code where their text moved, plus faults in what the
fixes added (F17 to F24). Each is applied to a COPY of src/, data/ and tools/ in a temporary directory (the repository is
never changed); tests/test_boot_files.py runs against the copy (only the repository's tests, not the review's).
  python3 -I evidence/fixes/boot-files/planted-faults.py REPO_ROOT
test_the_verifier_reads_its_own_list is deselected: it compares the list's path with the repository's, which a copy
cannot meet (it fails on the unchanged copy too). F00 is the unchanged copy: it must pass.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

B = "src/tgos/policy/bootfiles.py"
C = "src/tgos/policy/checks.py"
M = "src/tgos/policy/measured.py"
T = "tools/bootfiles.py"
D = "src/tgos/dashboard/model.py"
PCR9 = "if ev.pcr == 9 and ev.type != tcg.EV_NO_ACTION and (bound_pcrs is None or 9 in bound_pcrs):"
FAULTS = [
    ("F00 unchanged copy (control)", B, "FORMAT = \"tgos-boot-files/1\"", "FORMAT = \"tgos-boot-files/1\""),
    ("F01 trailing PCR 9 extensions allowed", B,
     "list(e.initrd_sha256) == after)", "list(e.initrd_sha256) == after[:len(e.initrd_sha256)])"),
    ("F02 kernel file twice allowed", B, "    if len(at) > 1:\n", "    if False:\n"),
    ("F03 withdrawn ignored", B, "    if withdrawn:             #", "    if False:             #"),
    ("F04 EV_NO_ACTION counted in PCR 9", M, PCR9, "if ev.pcr == 9 and (bound_pcrs is None or 9 in bound_pcrs):"),
    ("F05 PCR 9 binding ignored", M, PCR9, "if ev.pcr == 9 and ev.type != tcg.EV_NO_ACTION:"),
    ("F06 only EV_IPL counted in PCR 9 (labels read)", M, PCR9,
     "if ev.pcr == 9 and ev.type == tcg.EV_IPL and (bound_pcrs is None or 9 in bound_pcrs):"),
    ("F07 kernel_loads not required", C,
     "and mb.bootloader == \"grub\" and mb.kernel_loads == 1", "and mb.bootloader == \"grub\""),
    ("F08 kernel file not tied to the matched entry", B,
     "e.vmlinuz_sha256 == kernel_digest and list(e.initrd_sha256) == after", "list(e.initrd_sha256) == after"),
    ("F09 K-10 applies to every boot", C,
     "    if not cmd.protected:\n        return Check(\"K-10\"", "    if False:\n        return Check(\"K-10\""),
    ("F10 union keeps duplicates", B, "                if e not in seen:", "                if True:"),
    ("F11 no deployment lists", B, "extras = local_boot_files_sources() if is_default else []", "extras = []"),
    ("F12 deployment lists also for a pinned verifier", B,
     "extras = local_boot_files_sources() if is_default else []", "extras = local_boot_files_sources()"),
    ("F13 empty list passes", B,
     "    if not reference.entries:\n        f.problems.append", "    if False:\n        f.problems.append"),
    ("F14 gate ignores the initrd", B, "and e.initrd_sha256 == initrd\n", "\n"),
    ("F15 gate ignores withdrawn", B, "            if withdrawn:\n                problems.append",
     "            if False:\n                problems.append"),
    ("F16 last kernel occurrence of several taken", B, "    pos = at[0]", "    pos = at[-1]"),
    ("F17 withdrawal only if every entry withdraws (RB-2)", B,
     "    withdrawn = [e for e in kernels if e.withdrawn]",
     "    withdrawn = [e for e in kernels if e.withdrawn] if all(e.withdrawn for e in kernels) else []"),
    ("F18 GRUB's initrd command not compared (RB-5)", C,
     "                           len(mb.initrd_images) if on_path else None)", "                           None)"),
    ("F19 initrd command count off by one", B,
     "initrd_files != len(match.initrd_sha256)", "initrd_files > len(match.initrd_sha256)"),
    ("F20 only PCR 9 must be bound (RB-12)", C,
     "unbound = sorted({4, 8, 9} - mb.bound_pcrs)", "unbound = sorted({9} - mb.bound_pcrs)"),
    ("F21 the result names the list's path (RB-6)", C,
     "\"reference\": reference.label,", "\"reference\": reference.source,"),
    ("F22 gate follows symbolic links (RB-11)", B,
     "        if any(p.is_symlink() for p in (d, vmlinuz, initrd)):", "        if False:"),
    ("F23 tool writes before it verifies (RB-11)", T,
     "    if _verify(staged, shown=path) != 0:", "    os.replace(staged, path)\n    return _verify(path)\n    if False:"),
    ("F24 the dashboard files K-10 under other checks (RB-7)", D,
     "\"K-5\", \"K-6\", \"K-10\")),", "\"K-5\", \"K-6\")),"),
    ("F25 gate's Authenticode not compared", B,
     "                  and e.vmlinuz_authenticode_sha256 == b[\"vmlinuz_authenticode_sha256\"]]", "                  ]"),
]


def main(repo: str) -> int:
    repo = Path(repo).resolve()
    for name, rel, old, new in FAULTS:
        with tempfile.TemporaryDirectory() as tmp:
            for d in ("src", "data", "tools"):
                shutil.copytree(repo / d, Path(tmp) / d, ignore=shutil.ignore_patterns("__pycache__"))
            target = Path(tmp) / rel
            text = target.read_text()
            if text.count(old) != 1:
                print(f"{name}: NOT APPLIED (pattern count {text.count(old)})")
                continue
            target.write_text(text.replace(old, new))
            tests = Path(tmp) / "tests"
            shutil.copytree(repo / "tests", tests, ignore=shutil.ignore_patterns("__pycache__"))
            for f in ("lab", "release", "image", "evidence/M5/0.1.8/handoff-8c/vectors-7.3.6"):
                (Path(tmp) / f).parent.mkdir(parents=True, exist_ok=True)
                os.symlink(repo / f, Path(tmp) / f)
            env = dict(os.environ, PYTHONPATH=f"{tmp}/src:{tmp}/tests", PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "--no-header",
                                "--deselect", "tests/test_boot_files.py::test_the_verifier_reads_its_own_list",
                                "tests/test_boot_files.py"], cwd=tmp, env=env, capture_output=True, text=True, timeout=900)
            last = [ln for ln in r.stdout.splitlines() if ln.strip()][-1]
            first = next((ln.split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED")), "")
            print(f"{name}: " + (("CAUGHT by " + first.replace("FAILED ", "")) if r.returncode else "passes: " + last),
                  flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
