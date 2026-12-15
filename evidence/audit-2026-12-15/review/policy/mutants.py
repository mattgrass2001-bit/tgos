"""Plant faults in a copy of the fixed src/ and data/ and see whether the change's tests catch them.

Usage (from the repository root):  python3 -I evidence/audit-2026-12-15/review/policy/mutants.py [TREE]
(TREE default ., read only). Each mutant: a copy of TREE's src/ and data/ under
evidence/audit-2026-12-15/review/policy/mut/<name>/ (scratch, not kept), one exact text replacement (it must occur
exactly once), then pytest on TREE's tests/test_audit_policy.py and tests/test_boot_path.py with PYTHONPATH set to the
copy's src (wellknown.DEFAULT_DIR then points to the copy's data).
"""
import shutil
import subprocess
import sys
from pathlib import Path

TREE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
WORK = Path("evidence/audit-2026-12-15/review/policy/mut").resolve()
TESTS = ["tests/test_audit_policy.py", "tests/test_boot_path.py"]

MUTANTS = {
    "M1-sb1-separator-not-unexplained": ("src/tgos/policy/measured.py",
        '            if ev.pcr == 7 and odd:     # audit SB-1',
        '            if False and ev.pcr == 7 and odd:     # audit SB-1'),
    "M2-sb1-late-config-not-unexplained": ("src/tgos/policy/measured.py",
        "                mb.pcr7_unexplained.append(f\"#{ev.index} configuration event '{v.name}' after the separator\")\n",
        ""),
    "M3-sb1-duplicate-config-not-unexplained": ("src/tgos/policy/measured.py",
        "                mb.pcr7_unexplained.append(f\"#{ev.index} second configuration event '{v.name}'\")\n",
        ""),
    "M4-sb1-separator-only-when-second": ("src/tgos/policy/measured.py",
        '                odd.append("data other than zero")\n', ""),
    "M5-sb1-late-spdm-policy-not-unexplained": ("src/tgos/policy/measured.py",
        "            mb.pcr7_unexplained.append(f\"#{ev.index} SPDM device policy 'devdb' after the separator\")\n", ""),
    "M6-sb1-duplicate-spdm-policy-not-unexplained": ("src/tgos/policy/measured.py",
        "            mb.pcr7_unexplained.append(f\"#{ev.index} second SPDM device policy 'devdb'\")\n", ""),
    "M7-sb2-db-role-on-kernel-path": ("src/tgos/policy/wellknown.py",
        'KERNEL_PATH_ROLES = frozenset({"shim-vendor", "mok", "kernel-signer"})',
        'KERNEL_PATH_ROLES = frozenset({"shim-vendor", "mok", "kernel-signer", "db"})'),
    "M8-sb2-option-rom-skipped": ("src/tgos/policy/checks.py",
        "        wrong_role = [a for a in certs if shim_start",
        "        wrong_role = [a for a in boot_certs if shim_start"),
    "M9-sb2-only-epic-listed-checked": ("src/tgos/policy/checks.py",
        "                      and wk.match(a.spki_sha256) is not None and not wk.is_kernel_path_key(a.spki_sha256)]",
        "                      and wk.is_well_known(a.spki_sha256) and not wk.is_kernel_path_key(a.spki_sha256)]"),
    "M10-sb2-only-variable-db": ("src/tgos/policy/checks.py",
        "        wrong_role = [a for a in certs if shim_start is not None and a.index > shim_start",
        "        wrong_role = [a for a in certs if a.variable == 'db' and shim_start is not None and a.index > shim_start"),
    "M11-sb4-any-allowlisted-shim": ("src/tgos/policy/checks.py",
        "vendor_db = [a for a in leaves if first_shim is not None and first_shim.carries(a.spki_sha256)]",
        "vendor_db = [a for a in leaves if first_shim is not None]"),
    "M12-sb4-unrecorded-shim-accepts-all": ("src/tgos/policy/wellknown.py",
        '        return (spki_fp or "").lower() in self.vendor_spki',
        '        return not self.vendor_spki or (spki_fp or "").lower() in self.vendor_spki'),
    "M13-sb4-loader-ignores-conflict": ("src/tgos/policy/wellknown.py",
        "            if b.vendor_spki and cur.vendor_spki and set(b.vendor_spki) != set(cur.vendor_spki):",
        "            if False and b.vendor_spki and cur.vendor_spki and set(b.vendor_spki) != set(cur.vendor_spki):"),
    "M14-sb3-unreadable-list-passes": ("src/tgos/policy/checks.py",
        "                    moks = None\n                    too_long",
        "                    moks = []\n                    too_long"),
    "M15-log1-no-list-cap": ("src/tgos/eventlog/uefi.py",
        "        if len(headers) >= max_entries:",
        "        if False and len(headers) >= max_entries:"),
    "M16-log1-cap-off-by-one-high": ("src/tgos/eventlog/uefi.py",
        "    if total > max_entries:",
        "    if total > max_entries + 1:"),
    "M17-log1-evidence-not-truncated": ("src/tgos/policy/checks.py",
        '{"not_well_known": [a.subject or a.variable for a in bad[:SB3_LISTED]],',
        '{"not_well_known": [a.subject or a.variable for a in bad],'),
    "M18-cmd3-case-insensitive": ("src/tgos/policy/checks.py",
        "and not (isinstance(by[i].status, str) and by[i].status in SATISFIED)]",
        "and not (isinstance(by[i].status, str) and by[i].status.strip().lower() in SATISFIED)]"),
    "M19-cmd3-unknown-strings-ok": ("src/tgos/policy/checks.py",
        "and not (isinstance(by[i].status, str) and by[i].status in SATISFIED)]",
        "and not (isinstance(by[i].status, str) and by[i].status != UNKNOWN)]"),
    "M20-log1-lists-parsed-before-headers": ("src/tgos/eventlog/uefi.py",
        "    if total > max_entries:\n        raise SignatureListTooLong(f\"{total} signature entries, more than the {max_entries} that TGOS reads\", total)\n    return headers",
        "    return headers"),
}


def run(name: str, path: str, old: str, new: str) -> str:
    dest = WORK / name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(TREE / "src", dest / "src")
    shutil.copytree(TREE / "data", dest / "data")
    f = dest / path
    text = f.read_text()
    assert text.count(old) == 1, (name, text.count(old))
    f.write_text(text.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS],
                       cwd=TREE, env={"PYTHONPATH": str(dest / "src"), "PATH": "/usr/bin:/bin", "HOME": "/tmp"},
                       capture_output=True, text=True, timeout=900)
    last = (r.stdout.strip().splitlines() or ["?"])[-1]
    failed = [ln.split("::", 1)[1].split(" ")[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED")]
    return f"{name}: {'CAUGHT' if r.returncode else 'MISSED'} ({last}) {failed[:4]}"


if __name__ == "__main__":
    only = sys.argv[2:] or list(MUTANTS)
    for n in only:
        print(run(n, *MUTANTS[n]), flush=True)
