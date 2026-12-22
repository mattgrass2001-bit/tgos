"""Planted faults after the independent review (E-155, D-078), one at a time, in a copy of the repository. Both test files run against
each: tests/test_dbx_verdict.py (the first tests) and tests/test_dbx_verdict_review.py (the review's tests, ported, and the tests of
RX-3 and RX-4). A fault counts as caught when a test fails.
Faults: P1-P19 of the first round (planted-faults.py; P15 and R9 now edit measured.dbx_evidence, where K-1's evidence is built since
RX-4), R1-R9 of the review (review/planted.py), and N1-N9 for the fixes of RX-3 and RX-4.
Usage: python3 planted-faults-review.py <repository> <scratch folder>"""
import os, shutil, subprocess, sys
from pathlib import Path
SRC, R = Path(sys.argv[1]), Path(sys.argv[2]) / "repo"
MD, CK, SV, GEN = "src/tgos/policy/measured.py", "src/tgos/policy/checks.py", "src/tgos/verifier/service.py", "tools/gen-dbx-list.py"
SCAN = "        if ev.pcr not in DBX_PCRS or ev.type == tcg.EV_NO_ACTION:\n            continue\n"
F = [
 # --- the first round (planted-faults.py) -----------------------------------------------------------------------------------------
 ("P1 only X64 counts (X64_OPTIONAL dropped)", MD, [('    **{h.lower(): ("X64_OPTIONAL", d) for d, hashes in dbxlist.X64_OPTIONAL.items() for h in hashes},\n', "")]),
 ("P2 digest case: X64 keys in upper case", MD, [('**{h.lower(): ("X64", d)', '**{h.upper(): ("X64", d)')]),
 ("P3 optional ones labelled X64", MD, [('**{h.lower(): ("X64_OPTIONAL", d)', '**{h.lower(): ("X64", d)')]),
 ("P4 wrong bank: SHA-1 digest looked up", MD, [('digest = ev.digests.get("sha256", b"").hex()\n        hit = table.get(digest)',
                                                 'digest = ev.digests.get("sha1", b"").hex()\n        hit = table.get(digest)')]),
 ("P5 PCR 2 not scanned", MD, [("DBX_PCRS = (2, 4)", "DBX_PCRS = (4,)")]),
 ("P6 scan by logged type (applications and drivers only)", MD, [("if ev.pcr not in DBX_PCRS or ev.type == tcg.EV_NO_ACTION:",
   "if ev.pcr not in DBX_PCRS or ev.type not in (tcg.EV_EFI_BOOT_SERVICES_APPLICATION, tcg.EV_EFI_BOOT_SERVICES_DRIVER):")]),
 ("P7 EV_NO_ACTION records counted", MD, [("if ev.pcr not in DBX_PCRS or ev.type == tcg.EV_NO_ACTION:", "if ev.pcr not in DBX_PCRS:")]),
 ("P8 scan never called", MD, [("    _dbx_revoked(log, mb)\n", "")]),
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
 ("P15 K-1 evidence lists no revocation", MD, [("for r, n in groups[:DBX_NAMED]],", "for r, n in []],")]),
 ("P16 the verifier drops the revocations (verifier path missing)", SV, [(
   "        mok_binding = mbmod.bind_mok_variables(mb, ev.uefi_variables) if mb else {}",
   "        if mb:\n            mb.dbx_revoked = []\n        mok_binding = mbmod.bind_mok_variables(mb, ev.uefi_variables) if mb else {}")]),
 ("P17 generator guard removed", GEN, [("    if clash:\n", "    if False:\n")]),
 ("P18 generator guard reads the shim allowlist only", GEN, [('for n in ("shim-allowlist.json", "grub-allowlist.json"))', 'for n in ("shim-allowlist.json",))')]),
 ("P19 generator guard ignores MokManagers", GEN, [('            for k, m in enumerate(mokmanagers):\n', '            for k, m in enumerate([]):\n')]),
 # --- the review's (review/planted.py) ----------------------------------------------------------------------------------------------
 ("R1 PCR 4/2 scan skips EV_IPL, EV_COMPACT_HASH, EV_POST_CODE (type-based exclusion)", MD, [(SCAN,
   SCAN + "        if ev.type in (tcg.EV_IPL, tcg.EV_COMPACT_HASH, tcg.EV_POST_CODE):\n            continue\n")]),
 ("R2 PCR 2 looked up only for driver and firmware-blob types", MD, [(SCAN,
   SCAN + "        if ev.pcr == 2 and ev.type not in (tcg.EV_EFI_BOOT_SERVICES_DRIVER, tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB):\n"
          "            continue\n")]),
 ("R3 X64_OPTIONAL ignored in PCR 2", MD, [("        if hit is None:\n            continue\n",
   "        if hit is None or (ev.pcr == 2 and hit[0] == 'X64_OPTIONAL'):\n            continue\n")]),
 ("R4 only the first hit recorded", MD, [("hit[0], hit[1], path, ev.type_name))\n", "hit[0], hit[1], path, ev.type_name))\n        break\n")]),
 ("R5 events whose data contradicts the digest are skipped", MD, [(SCAN,
   SCAN + "        if tcg.check_event_data(ev) == 'mismatch':\n            continue\n")]),
 ("R6 revocations filed as PCR 9 label consistency, not TPM-bound problems", MD, [(
   "    bp.problems += dbx_problems(mb, shims, grubs)\n", "    bp.consistency += dbx_problems(mb, shims, grubs)\n")]),
 ("R7 empty-list remediation removed", MD, [("    if P_DBX_MISSING in p:\n        return _R_DBX_MISSING\n", "")]),
 ("R8 generator: an unreadable allowlist is skipped (fail open)", GEN, [(
   '            raise SystemExit(f"cannot read the allowlist {p}: {exc}") from None\n', "            continue\n")]),
 ("R9 K-1 evidence 'entries' counts the X64 table only", MD, [('"entries": len(DBX_REVOKED)',
   '"entries": sum(len(v) for v in dbxlist.X64.values())')]),
 # --- the fixes of RX-3 and RX-4 --------------------------------------------------------------------------------------------------
 ("N1 RX-3: 'entries' not checked to be a list", GEN, [('        if not isinstance(entries, list):\n', '        if False:\n')]),
 ("N2 RX-3: a digest that is not 64 hexadecimal digits accepted", GEN, [(
   "    if not isinstance(h, str) or not DIGEST.fullmatch(h.lower()):\n", "    if not isinstance(h, str):\n")]),
 ("N3 RX-3: MokManager entries read without the check", GEN, [(
   '                out[_digest(m, p, f"entry {n}, MokManager {k}")] = f"{label} (its MokManager)"\n',
   '                out[str(m["authenticode_sha256"]).lower()] = f"{label} (its MokManager)"\n')]),
 ("N4 RX-4: no cap on the digests named in the detail", MD, [("    for r, n in groups[:DBX_NAMED]:\n", "    for r, n in groups:\n")]),
 ("N5 RX-4: the count of the rest left out", MD, [("    rest = groups[DBX_NAMED:]\n", "    rest = []\n")]),
 ("N6 RX-4: one problem per event again (not grouped by digest)", MD, [(
   "    return [(r, count[d]) for d, r in first.items()]\n",
   "    return [(r, 1) for r in getattr(mb, 'dbx_revoked', None) or []]\n")]),
 ("N7 RX-4: the logged device path not cut", MD, [("logged as '{cut(r.path or r.type_name)}'", "logged as '{r.path or r.type_name}'")]),
 ("N8 RX-4: K-1's evidence lists every digest (no cap)", MD, [("for r, n in groups[:DBX_NAMED]],", "for r, n in groups],")]),
 ("N9 RX-4: 'revoked_events' counts digests, not events", MD, [(
   '"revoked_events": sum(n for _, n in groups)}', '"revoked_events": len(groups)}')]),
]
TESTS = ("tests/test_dbx_verdict.py", "tests/test_dbx_verdict_review.py")
rows, caught = [], 0
for name, f, edits in F:
    if R.exists():
        shutil.rmtree(R)
    shutil.copytree(SRC, R, ignore=shutil.ignore_patterns(".git", "image", "bench", "research", "docs", "release", "lab"))
    p = R / f
    t = p.read_text()
    bad = [a for a, _ in edits if t.count(a) != 1]
    if bad:
        rows.append(f"SKIP   {name}: a text to change occurs {[t.count(a) for a in bad]} times")
        continue
    for a, b in edits:
        t = t.replace(a, b)
    p.write_text(t)
    out, any_fail = [], False
    for target in TESTS:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", target], cwd=R,
                           env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        failed = sorted({ln.split("::")[1].split("[")[0].split(" ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED ")})
        any_fail |= r.returncode != 0
        out.append(f"    {Path(target).name}: {'fails' if r.returncode else 'passes'} ({last})" + (f" by {', '.join(failed)}" if failed else ""))
    caught += any_fail
    rows.append(f"{'CAUGHT' if any_fail else 'MISSED'} {name}\n" + "\n".join(out))
print("\n".join(rows))
print(f"{caught}/{len(F)} caught")
