"""Reviewer's planted faults for c033cc0, one at a time in a copy of the tree. For each: the author's tests/test_dbx_verdict.py,
and the reviewer's test_review_dbx.py (this folder). Usage: python3 planted.py <tree of c033cc0> <scratch folder>
(the review ran it with fixed paths in its own scratch folder; only the paths are changed here)."""
import os, shutil, subprocess, sys
from pathlib import Path
SRC, R = Path(sys.argv[1]), Path(sys.argv[2]) / "mut"
MD, CK, GEN = "src/tgos/policy/measured.py", "src/tgos/policy/checks.py", "tools/gen-dbx-list.py"
SCAN = "        if ev.pcr not in DBX_PCRS or ev.type == tcg.EV_NO_ACTION:\n            continue\n"
F = [
 ("R1 PCR 4/2 scan skips EV_IPL, EV_COMPACT_HASH, EV_POST_CODE (type-based exclusion)", MD, [(SCAN,
   SCAN + "        if ev.type in (tcg.EV_IPL, tcg.EV_COMPACT_HASH, tcg.EV_POST_CODE):\n            continue\n")]),
 ("R2 PCR 2 looked up only for driver and firmware-blob types", MD, [(SCAN,
   SCAN + "        if ev.pcr == 2 and ev.type not in (tcg.EV_EFI_BOOT_SERVICES_DRIVER, tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB):\n"
          "            continue\n")]),
 ("R3 X64_OPTIONAL ignored in PCR 2", MD, [("        if hit is None:\n            continue\n",
   "        if hit is None or (ev.pcr == 2 and hit[0] == 'X64_OPTIONAL'):\n            continue\n")]),
 ("R4 only the first hit recorded", MD, [("hit[0], hit[1], path, ev.type_name))\n",
   "hit[0], hit[1], path, ev.type_name))\n        break\n")]),
 ("R5 events whose data contradicts the digest are skipped", MD, [(SCAN,
   SCAN + "        if tcg.check_event_data(ev) == 'mismatch':\n            continue\n")]),
 ("R6 revocations filed as PCR 9 label consistency, not TPM-bound problems", MD, [(
   "    bp.problems += dbx_problems(mb, shims, grubs)\n", "    bp.consistency += dbx_problems(mb, shims, grubs)\n")]),
 ("R7 empty-list remediation removed", MD, [("    if P_DBX_MISSING in p:\n        return _R_DBX_MISSING\n", "")]),
 ("R8 generator: an unreadable allowlist is skipped (fail open)", GEN, [(
   '            raise SystemExit(f"cannot read the allowlist {p}: {exc}") from None\n', "            continue\n")]),
 ("R9 K-1 evidence 'entries' counts the X64 table only", CK, [('"entries": len(measured.DBX_REVOKED)',
   '"entries": sum(len(v) for v in dbxlist.X64.values())')]),
]
rows = []
for name, f, edits in F:
    if R.exists():
        shutil.rmtree(R)
    shutil.copytree(SRC, R, ignore=shutil.ignore_patterns(".git", "evidence", "image", "bench", "research", "docs", "release", "lab"))
    p = R / f
    t = p.read_text()
    bad = [a for a, _ in edits if t.count(a) != 1]
    if bad:
        rows.append(f"SKIP   {name}: text occurs {[t.count(a) for a in bad]} times")
        continue
    for a, b in edits:
        t = t.replace(a, b)
    p.write_text(t)
    out = []
    for label, target in (("author", "tests/test_dbx_verdict.py"), ("reviewer", str(Path(__file__).resolve().parent / "test_review_dbx.py"))):
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", target], cwd=R,
                           env={**os.environ, "PYTHONPATH": "src:tests"}, capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        failed = sorted({ln.split("::")[1].split("[")[0].split(" ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED ")})
        out.append(f"  {label}: {'CAUGHT' if r.returncode else 'MISSED'} ({last})" + (f" by {', '.join(failed)}" if failed else ""))
    rows.append(name + "\n" + "\n".join(out))
print("\n".join(rows))
