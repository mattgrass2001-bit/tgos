"""Planted faults (E-155, D-078), one at a time, in a copy of the repository; tests/test_dbx_verdict.py runs against each.
Usage: python3 planted-faults.py <repository> <scratch folder>. A fault counts as caught when a test fails."""
import os, shutil, subprocess, sys
from pathlib import Path
SRC, R = Path(sys.argv[1]), Path(sys.argv[2]) / "repo"
MD, CK, SV, GEN = "src/tgos/policy/measured.py", "src/tgos/policy/checks.py", "src/tgos/verifier/service.py", "tools/gen-dbx-list.py"
F = [
 # the table
 ("P1 only X64 counts (X64_OPTIONAL dropped)", MD, [('    **{h.lower(): ("X64_OPTIONAL", d) for d, hashes in dbxlist.X64_OPTIONAL.items() for h in hashes},\n', "")]),
 ("P2 digest case: X64 keys in upper case", MD, [('**{h.lower(): ("X64", d)', '**{h.upper(): ("X64", d)')]),
 ("P3 optional ones labelled X64", MD, [('**{h.lower(): ("X64_OPTIONAL", d)', '**{h.lower(): ("X64", d)')]),
 # the scan
 ("P4 wrong bank: SHA-1 digest looked up", MD, [('digest = ev.digests.get("sha256", b"").hex()\n        hit = table.get(digest)',
                                                 'digest = ev.digests.get("sha1", b"").hex()\n        hit = table.get(digest)')]),
 ("P5 PCR 2 not scanned", MD, [("DBX_PCRS = (2, 4)", "DBX_PCRS = (4,)")]),
 ("P6 scan by logged type (applications and drivers only)", MD, [("if ev.pcr not in DBX_PCRS or ev.type == tcg.EV_NO_ACTION:",
   "if ev.pcr not in DBX_PCRS or ev.type not in (tcg.EV_EFI_BOOT_SERVICES_APPLICATION, tcg.EV_EFI_BOOT_SERVICES_DRIVER):")]),
 ("P7 EV_NO_ACTION records counted", MD, [("if ev.pcr not in DBX_PCRS or ev.type == tcg.EV_NO_ACTION:", "if ev.pcr not in DBX_PCRS:")]),
 ("P8 scan never called", MD, [("    _dbx_revoked(log, mb)\n", "")]),
 # the boot path and K-1
 ("P9 revocations judged only on the GRUB path (after the early return)", MD, [
   ("    bp.problems += dbx_problems(mb, shims, grubs)\n    apps = mb.boot_apps", "    apps = mb.boot_apps"),
   ('    if mb.pcr9_foreign:\n        bp.consistency.append(', '    bp.problems += dbx_problems(mb, shims, grubs)\n    if mb.pcr9_foreign:\n        bp.consistency.append(')]),
 ("P10 empty list does not fail closed", MD, [("    if not DBX_REVOKED:\n        return [", "    if False:\n        return [")]),
 ("P11 detail without the list's date and source", MD, [('f"{dbxlist.LIST_DATE}, {dbxlist.SOURCE}): a program', 'f"): a program')]),
 ("P12 allowlisted GRUB not named", MD, [("grub = grubs.match(r.sha256) if grubs is not None else None", "grub = None")]),
 ("P13 no specific remediation", MD, [("    if P_REVOKED in p:\n        return _R_REVOKED\n", "")]),
 ("P14 K-1 skips revocations on a virtual TPM (met_on_virtual_tpm path)", CK, [(
   'if not (mb.bootloader == "unknown" and p.startswith("the kernel was not loaded by GRUB"))]',
   'if not (mb.bootloader == "unknown" and p.startswith("the kernel was not loaded by GRUB"))\n'
   '                    and not (measured.P_REVOKED in p and (ctx.tpm_trust == "virtual" or rt.virtualization not in ("none", "unknown", "")))]')]),
 ("P15 K-1 evidence lists no revocation", CK, [('for r in getattr(mb, "dbx_revoked", None) or []]', "for r in []]")]),
 ("P16 the verifier drops the revocations (verifier path missing)", SV, [(
   "        mok_binding = mbmod.bind_mok_variables(mb, ev.uefi_variables) if mb else {}",
   "        if mb:\n            mb.dbx_revoked = []\n        mok_binding = mbmod.bind_mok_variables(mb, ev.uefi_variables) if mb else {}")]),
 # the generator's guard
 ("P17 generator guard removed", GEN, [("    if clash:\n", "    if False:\n")]),
 ("P18 generator guard reads the shim allowlist only", GEN, [('for n in ("shim-allowlist.json", "grub-allowlist.json"))', 'for n in ("shim-allowlist.json",))')]),
 ("P19 generator guard ignores MokManagers", GEN, [('            for m in e.get("mokmanager") or []:\n', '            for m in []:\n')]),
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
        rows.append(f"SKIP   {name}: a text to change occurs {[t.count(a) for a in bad]} times")
        continue
    for a, b in edits:
        t = t.replace(a, b)
    p.write_text(t)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_dbx_verdict.py"],
                       cwd=R, env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    failed = sorted({ln.split("::")[1].split("[")[0].split(" ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED ")})
    rows.append(f"{'CAUGHT' if r.returncode else 'MISSED'} {name}: {last}" + (f"\n         by {', '.join(failed)}" if failed else ""))
print("\n".join(rows))
print(f"{sum(r.startswith('CAUGHT') for r in rows)}/{len(F)} caught")
