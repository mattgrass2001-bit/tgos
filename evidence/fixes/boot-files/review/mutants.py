"""Planted faults in K-10 (review of E-211): which ones do the tests catch?

Each mutant is applied to a COPY of src/ and data/ in a temporary directory (the repository is never changed), then
tests/test_boot_files.py and this review's test_k10_review.py run against the copy.
  python3 -I evidence/fixes/boot-files/review/mutants.py REPO_ROOT
test_the_verifier_reads_its_own_list and the review's test_rb6_demo_* are deselected: they compare the list's path with
the repository's, which a copy cannot meet (they fail on the unchanged copy too).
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
MUTANTS = [
    ("M01 trailing PCR 9 extensions allowed", B,
     "list(e.initrd_sha256) == after)", "list(e.initrd_sha256) == after[:len(e.initrd_sha256)])"),
    ("M02 kernel file twice allowed (last one counts)", B, "    if len(at) > 1:\n", "    if False:\n"),
    ("M03 withdrawn ignored", B, "accepted = [e for e in kernels if not e.withdrawn]", "accepted = list(kernels)"),
    ("M04 EV_NO_ACTION counted in PCR 9", M,
     "if ev.pcr == 9 and ev.type != tcg.EV_NO_ACTION and (bound_pcrs is None or 9 in bound_pcrs):",
     "if ev.pcr == 9 and (bound_pcrs is None or 9 in bound_pcrs):"),
    ("M05 PCR 9 binding ignored", M,
     "if ev.pcr == 9 and ev.type != tcg.EV_NO_ACTION and (bound_pcrs is None or 9 in bound_pcrs):",
     "if ev.pcr == 9 and ev.type != tcg.EV_NO_ACTION:"),
    ("M06 only EV_IPL counted in PCR 9 (labels read)", M,
     "if ev.pcr == 9 and ev.type != tcg.EV_NO_ACTION and (bound_pcrs is None or 9 in bound_pcrs):",
     "if ev.pcr == 9 and ev.type == tcg.EV_IPL and (bound_pcrs is None or 9 in bound_pcrs):"),
    ("M07 kernel_loads not required", C,
     "and mb.bootloader == \"grub\" and mb.kernel_loads == 1", "and mb.bootloader == \"grub\""),
    ("M08 kernel file not tied to the matched entry", B,
     "e.vmlinuz_sha256 == kernel_digest and list(e.initrd_sha256) == after", "list(e.initrd_sha256) == after"),
    ("M09 K-10 applies to every boot (not only protected)", C,
     "    if not cmd.protected:\n        return Check(\"K-10\"", "    if False:\n        return Check(\"K-10\""),
    ("M10 union drops nothing / withdrawal ignored in union", B,
     "                if e not in seen:", "                if True:"),
    ("M11 no deployment lists", B,
     "extras = local_boot_files_sources() if is_default else []", "extras = []"),
    ("M12 deployment lists also for a pinned verifier", B,
     "extras = local_boot_files_sources() if is_default else []", "extras = local_boot_files_sources()"),
    ("M13 empty list passes", B,
     "    if not reference.entries:\n        f.problems.append", "    if False:\n        f.problems.append"),
    ("M14 gate ignores the initrd", B, "and e.initrd_sha256 == initrd\n", "\n"),
    ("M15 gate ignores withdrawn", B, "        elif all(e.withdrawn for e in listed):", "        elif False:"),
    ("M16 first kernel occurrence of several taken", B, "    pos = at[0]", "    pos = at[-1]"),
]


def main(repo: str) -> int:
    repo = Path(repo).resolve()
    rows = []
    for name, rel, old, new in MUTANTS:
        with tempfile.TemporaryDirectory() as tmp:
            for d in ("src", "data"):
                shutil.copytree(repo / d, Path(tmp) / d, ignore=shutil.ignore_patterns("__pycache__"))
            target = Path(tmp) / rel
            text = target.read_text()
            if text.count(old) != 1:
                rows.append((name, "NOT APPLIED (pattern count %d)" % text.count(old)))
                continue
            target.write_text(text.replace(old, new))
            env = dict(os.environ, PYTHONPATH=f"{tmp}/src:{repo}/tests", PYTHONDONTWRITEBYTECODE="1")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "--no-header",
                                "--deselect", "tests/test_boot_files.py::test_the_verifier_reads_its_own_list",
                                "--deselect", "evidence/fixes/boot-files/review/test_k10_review.py::"
                                              "test_rb6_demo_a_remote_result_names_the_verifiers_file_path",
                                "tests/test_boot_files.py", "evidence/fixes/boot-files/review/test_k10_review.py"],
                               cwd=repo, env=env, capture_output=True, text=True, timeout=900)
            last = [ln for ln in r.stdout.splitlines() if ln.strip()][-1]
            first_fail = next((ln.split(" - ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED")), "")
            rows.append((name, ("CAUGHT by " + first_fail.replace("FAILED ", "")) if r.returncode else "SURVIVED: " + last))
    for name, res in rows:
        print(f"{name}: {res}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
