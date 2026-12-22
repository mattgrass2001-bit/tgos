"""Planted faults for E-381 (D-183, TGOS-SB-5): each fault lets a GRUB build that lacks published security fixes look
fixed, lets a malformed or hostile `lacks_fixes` through, or lets the list name a fix no listed build has, and must make
tests/test_grub_fixes.py fail. A fault is one or more edits; each text to change must occur once in its file. Run from
the repository's root: python3 evidence/boot-loaders/e381/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
M, C, R, D = "src/tgos/policy/measured.py", "src/tgos/policy/checks.py", "tools/refvalues.py", "src/tgos/dashboard/model.py"
LIST = "data/reference/grub-allowlist.json"
FAULTS = [
    ("the loader drops lacks_fixes", [(M, "tuple(map(str, e[\"signed_under\"])), source_label, flaws,", "tuple(map(str, e[\"signed_under\"])), source_label, (),")]),
    ("an extra list's unreadable field drops its builds", [(M, "                if vendor_cas is None:\n                    raise ValueError(f\"{path}: {d}: {exc}\") from None",
                                                             "                raise ValueError(f\"{path}: {d}: {exc}\") from None")]),
    ("an unreadable field forgotten", [(M, "flaws, unread = (), (source_label or str(path),)", "flaws, unread = (), ()")]),
    ("an unreadable field forgotten when joining", [(M, "if joined != first.lacks_fixes or b.fixes_unread:", "if joined != first.lacks_fixes:")]),
    ("a revised advisory keeps the first list's CVEs", [(M, "            cves = out[i].cves + tuple(c for c in f.cves if c not in out[i].cves)", "            cves = out[i].cves")]),
    ("the joined CVEs unbounded", [(M, "cves=cves[:GRUB_FLAW_CVES_MAX])", "cves=cves)")]),
    ("SB-5 passes when a list could not be read", [(C, "        if unread:\n            return Check(\"SB-5\", title, UNKNOWN", "        if False:\n            return Check(\"SB-5\", title, UNKNOWN")]),
    ("SB-5 evidence lists every advisory", [(C, "for f in flaws[:SB5_FLAWS_LISTED]]", "for f in flaws]")]),
    ("SB-5 promises an update", [(C, "f\"Nothing is needed for the verdict: SB-5 is not counted. Once an update of this system carries a GRUB \"", "f\"Update the system now. Once an update of this system carries a GRUB \"")]),
    ("add-grub drops the marks", [(R, "        if kept:\n            # Review RG81-2", "        if False:\n            # Review RG81-2")]),
    ("grub-lacks-fixes edits a malformed list", [(R, "            sys.exit(f\"{e['authenticode_sha256']}: its lacks_fixes is malformed already", "            print(f\"{e['authenticode_sha256']}: its lacks_fixes is malformed already")]),
    ("non-ASCII digits accepted", [(M, "_CVE_ID = re.compile(r\"CVE-[0-9]{4}-[0-9]{4,7}\")", "_CVE_ID = re.compile(r\"CVE-\\d{4}-\\d{4,7}\")")]),
    ("an https address without host accepted", [(M, "not src.startswith(\"https://\") or not src[len(\"https://\"):].split(\"/\", 1)[0] or \" \" in src", "not src.startswith(\"https://\")")]),
    ("bidi and DEL characters accepted", [(M, "unicodedata.category(c).startswith(\"C\")", "ord(c) < 32")]),
    ("SB-5 never added", [(C, "        add(grub_fixes_check(mb, boot_path))\n", "")]),
    ("SB-5 passes whatever the build lacks", [(C, "    if not flaws:\n        if unread:", "    if True:\n        if unread:")]),
    ("SB-5 counted in the verdict", [(C, "VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + (\"K-6\", \"PM-2\", \"K-10\")",
                                      "VERDICT_CHECKS = EPIC_EAC_V2_CHECKS + (\"K-6\", \"PM-2\", \"K-10\", \"SB-5\")")]),
    ("SB-5 fails instead of warning", [(C, "    return Check(\"SB-5\", title, WARN, \"measured\",", "    return Check(\"SB-5\", title, FAIL, \"measured\",")]),
    ("an older list hides what a newer one records", [(M, "            if first is not b:\n", "            if False:\n")]),
    ("an advisory counted twice across lists", [(M, "        i = next((n for n, g in enumerate(out) if g.advisory == f.advisory), None)", "        i = None")]),
    ("a bad day accepted", [(M, "            _dt.date.fromisoformat(text[\"published\"])\n", "            pass\n")]),
    ("any day form accepted", [(M, "        if not _ISO_DAY.fullmatch(text[\"published\"]):", "        if False:")]),
    ("an http source accepted", [(M, "        if not src.startswith(\"https://\") or", "        if False and not src.startswith(\"https://\") or")]),
    ("duplicate CVE ids accepted", [(M, " or len(set(cves)) != len(cves)):", "):")]),
    ("any CVE spelling accepted", [(M, "isinstance(c, str) and _CVE_ID.fullmatch(c) for c in cves", "isinstance(c, str) for c in cves")]),
    ("an advisory listed twice accepted", [(M, "        if any(f.advisory == text[\"advisory\"] for f in out):", "        if False:")]),
    ("control characters accepted", [(M, "            and not any(unicodedata.category(c).startswith(\"C\") for c in v))", "            and True)")]),
    ("no bound on the items", [(M, "    if not isinstance(raw, list) or len(raw) > GRUB_FLAW_MAX:", "    if not isinstance(raw, list):")]),
    ("no bound on the CVEs", [(M, " or len(cves) > GRUB_FLAW_CVES_MAX", "")]),
    ("a malformed main list loads", [(M, "                raise ValueError(f\"{path}: {d}: {exc}\") from None", "                flaws = ()")]),
    ("evidence lists every CVE", [(C, "list(f.cves[:SB5_CVES_LISTED])", "list(f.cves)")]),
    ("detail names every advisory", [(C, "                      for f in flaws[:3]) + (", "                      for f in flaws) + (")]),
    ("verify-grub skips lacks_fixes", [(R, "        problems += [f\"{e.get('authenticode_sha256')}: {p}\" for p in lacks_fixes_problems(e, doc.get(\"entries\", []))]\n", "")]),
    ("a build may name itself as fixed", [(R, "        if f.fixed_in == entry.get(\"version\"):", "        if False:")]),
    ("fixed_in may name no listed build", [(R, "        if not fixed:\n            out.append", "        if False:\n            out.append")]),
    ("the fixed build may lack the same fixes", [(R, "        elif all(any(g.advisory == f.advisory for g in _flaws_or_none(e)) for e in fixed):", "        elif False:")]),
    ("the command doubles an advisory", [(R, "[f for f in e.get(\"lacks_fixes\", []) if f.get(\"advisory\") != args.advisory] + [item]", "e.get(\"lacks_fixes\", []) + [item]")]),
    ("the command writes before checking", [(R, "        problems = lacks_fixes_problems(e, doc[\"entries\"])\n        if problems:\n            sys.exit",
                                             "        _write(path, doc)\n        problems = lacks_fixes_problems(e, doc[\"entries\"])\n        if problems:\n            sys.exit")]),
    ("the dashboard leaves SB-5 out", [(D, "\"SB-4\", \"SB-5\")),", "\"SB-4\")),")]),
    # The two marked entries' lacks_fixes texts are identical, so a text edit cannot unmark one of them alone; "the loader
    # drops lacks_fixes" stands for that. Planted in the data: the list's fixed build under another version.
    ("the list's fixed build not the one the marks name", [(LIST, "\"version\": \"2.12-84.fc45\"", "\"version\": \"2.12-85.fc45\"")]),
]
TESTS = ["tests/test_grub_fixes.py"]
caught = 0
for name, edits in FAULTS:
    originals = {}
    try:
        for rel, old, new in edits:
            path = ROOT / rel
            text = originals.setdefault(path, path.read_text()) if path not in originals else path.read_text()
            assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
            path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
