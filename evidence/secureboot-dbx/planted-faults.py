"""Planted faults, one at a time, in a copy of the repository; tests/test_secure_boot_dbx.py and tests/test_secure_boot_certs.py run against
each (after the review fixes). Usage: python3 planted-faults.py <repository> <scratch folder>. A fault counts as caught when a test fails."""
import os, shutil, subprocess, sys
from pathlib import Path
SRC, R = Path(sys.argv[1]), Path(sys.argv[2]) / "repo"
SB, MD, WP, GEN, CLI = "src/tgos/status/sbcerts.py", "src/tgos/dashboard/model.py", "tools/check-windows-pc.py", "tools/gen-dbx-list.py", "src/tgos/cli.py"
F = [
 # the comparison
 ("D1 owner must be Microsoft", SB, 'if sl.type == "sha256" and len(entry.data) == 32 else ""', 'if sl.type == "sha256" and len(entry.data) == 32 and entry.owner == uefi.MICROSOFT_OWNER_GUID else ""'),
 ("D2 hash counted in any list type", SB, 'if sl.type == "sha256" and len(entry.data) == 32 else ""', 'if len(entry.data) == 32 else ""'),
 ("D3 dbx bound at the attester's 4096 entries", SB, "DBX_MAX_ENTRIES = MAX_VARIABLE // 16", "DBX_MAX_ENTRIES = uefi.MAX_SIGNATURE_ENTRIES"),
 ("D4 a gap counts only when a whole date is missing", SB, "n = sum(1 for h in listed if h not in hashes)", "n = len(listed) if not any(h in hashes for h in listed) else 0"),
 ("D5 optional ones counted as required", SB, "DBX_X64 = {h: d for d, hashes in dbxlist.X64.items() for h in hashes}", "DBX_X64 = {h: d for t in (dbxlist.X64, dbxlist.X64_OPTIONAL) for d, hashes in t.items() for h in hashes}"),
 ("D6 optional ones counted as other", SB, "            elif digest in DBX_OPTIONAL:\n                optional.add(digest)\n", ""),
 ("D7 duplicates of a hash counted as other", SB, "            if digest in DBX_X64:\n                hashes.add(digest)", "            if digest in DBX_X64 and digest not in hashes:\n                hashes.add(digest)"),
 ("D8 certificate in dbx not looked up", SB, "            elif cert is not None:\n                found.add(cert.id)\n", ""),
 # the notes and the texts
 ("D9 DBX-OLD as info", SB, 'out.append(Note("DBX-OLD", "warn",', 'out.append(Note("DBX-OLD", "info",'),
 ("D10 'is empty' whenever none of Microsoft's are there", SB, 'what = ("is empty, so it refuses none of the" if dbx_empty(info) else', 'what = ("is empty, so it refuses none of the" if sum(info.dbx_missing.values()) == DBX_KNOWN else'),
 ("D11 empty ignores the optional ones", SB, "return sum(info.dbx_missing.values()) == DBX_KNOWN and not info.dbx_optional and", "return sum(info.dbx_missing.values()) == DBX_KNOWN and"),
 ("D12 DBX-UEFI-CA for any revoked certificate", SB, "    cas = [i for i in info.dbx_revoked if i in UEFI_CAS]\n    if cas:\n        out.append(Note(\"DBX-UEFI-CA\"", "    cas = list(info.dbx_revoked)\n    if cas:\n        out.append(Note(\"DBX-UEFI-CA\""),
 ("D13 PCA 2011 lost ignores whether db was read", SB, "lost = db_known and", "lost ="),
 ("D14 PCA 2011 db known for an empty db", SB, 'db_known = readable["db"] and bool(info.db or info.db_other)', 'db_known = readable["db"]'),
 ("D15 PCA 2011 always info", SB, '"warn" if lost else "info"', '"info"'),
 ("D16 notes inside a VM", SB, "these are the virtual machine's lists)\"\n        return info", "these are the virtual machine's lists)\""),
 ("D17 dbx clause in setup mode", SB, '    if not info.text.startswith("the firmware has no Secure Boot keys"):\n        info.text += dbx_clause(info)', '    info.text += dbx_clause(info)'),
 ("D18 one date written as a range", SB, '" Microsoft added them on {dates[0]}." if len(dates) == 1 else', '" Microsoft added them on {dates[0]}." if False else'),
 ("D19 up to two dates listed, not three", SB, "if len(dates) <= 3", "if len(dates) < 3"),
 ("D20 'all of its optional ones' for any count", SB, "{'all' if optional == DBX_OPTIONAL_KNOWN else optional}", "all"),
 # the machine
 ("D21 i686 compared with the x64 list", SB, 'X64_MACHINES = ("x86_64", "amd64", "x64")', 'X64_MACHINES = ("x86_64", "amd64", "x64", "i686")'),
 ("D22 machine case kept", SB, "machine.lower() not in X64_MACHINES", "machine not in X64_MACHINES"),
 ("D23 32-bit firmware not looked at", SB, '            if f.read(8).strip() == "32":\n                return "ia32"', '            pass'),
 ("D24 dbx read under the global GUID", SB, '"dbx": read_variable(os.path.join(efivars, f"dbx-{d}"))', '"dbx": read_variable(os.path.join(efivars, f"dbx-{g}"))'),
 ("D25 'not compared' shown as 'not read'", SB, "return error if error.startswith(NOT_COMPARED) else f\"not read: {error}\"", "return f\"not read: {error}\""),
 ("D26 a read error still sets the list", SB, "            if not info.dbx_error:\n                info.dbx_list_date", "            if True:\n                info.dbx_list_date"),
 # the dashboard
 ("D27 dashboard: no upper bound of a count", MD, "0 < n <= len(DBX_X64[d])", "0 < n"),
 ("D28 dashboard: any date", MD, "isinstance(d, str) and d in DBX_X64 and", "isinstance(d, str) and"),
 ("D29 dashboard: bool as a count", MD, "type(n) is int and 0 < n", "isinstance(n, int) and 0 < n"),
 ("D30 dashboard: another list's status shown", MD, 'if raw.get("dbx_list_date") != DBX_LIST_DATE or raw.get("dbx_known") != SB_DBX_KNOWN:', 'if False:'),
 ("D31 dashboard: optional unchecked", MD, "or type(optional) is not int or not 0 <= optional <= SB_DBX_OPTIONAL_KNOWN:", "or not isinstance(optional, int):"),
 ("D32 dashboard: dbx line without dbx_checked", MD, 'if raw.get("dbx_checked") is True:', 'if raw.get("dbx_checked"):'),
 # the pre-check, the cli, the generator
 ("D33 pre-check: closing for both", WP, '    elif any(n.get("id") == "DBX-OLD"', '    if any(n.get("id") == "DBX-OLD"'),
 ("D34 pre-check: missing dbx read as empty", WP, 'for k in ("PK", "KEK", "db", "dbx")}', 'for k in ("PK", "KEK", "db")} | {"dbx": var.get("dbx")}'),
 ("D35 pre-check: the machine of the PC running it", WP, "certs = sb_certs(var, facts.get(\"machine\"))", "certs = sb_certs(var, platform.machine())"),
 ("D36 generator: the flag dropped", GEN, 'groups[optional == "true"].setdefault(d, set()).add(h)', 'groups[False].setdefault(d, set()).add(h)'),
 ("D37 generator: other flag values accepted", GEN, 'or optional not in (None, "true") or h in seen:', 'or h in seen:'),
]
rows = []
for name, f, a, b in F:
    if R.exists():
        shutil.rmtree(R)
    shutil.copytree(SRC, R, ignore=shutil.ignore_patterns(".git", "evidence", "image", "bench", "research", "docs", "release", "lab"))
    p = R / f
    t = p.read_text()
    if t.count(a) != 1:
        rows.append(f"SKIP   {name}: the text to change occurs {t.count(a)} times")
        continue
    p.write_text(t.replace(a, b))
    if f == GEN:            # a generator fault: the module is made again from the fixture with it, and the faulty generator stays
        subprocess.run([sys.executable, "-I", GEN, "--json", "tests/fixtures/secureboot-dbx/dbx_info_msft_latest.json"], cwd=R, capture_output=True)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_secure_boot_dbx.py", "tests/test_secure_boot_certs.py"],
                       cwd=R, env={**os.environ, "PYTHONPATH": "src"}, capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    rows.append(f"{'CAUGHT' if r.returncode else 'MISSED'} {name}: {last}")
print("\n".join(rows))
print(f"{sum(r.startswith('CAUGHT') for r in rows)}/{len(F)} caught")
