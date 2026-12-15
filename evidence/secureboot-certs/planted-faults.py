"""Planted faults, one at a time, in a copy of the repository; run tests/test_secure_boot_certs.py against each (after the review fixes)."""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path(sys.argv[1]); R = Path("/tmp/sbc/mut/repo")
SB, MD, WP, CLI = "src/tgos/status/sbcerts.py", "src/tgos/dashboard/model.py", "tools/check-windows-pc.py", "src/tgos/cli.py"
F = [
 ("F1 padding not cut", SB, "return data[:head + size] if head + size <= len(data) else data", "return data"),
 ("F2 DER length 0x83 refused", SB, "elif 0x81 <= first <= 0x83:", "elif 0x81 <= first <= 0x82:"),
 ("F3 certificate counted in any list type", SB, 'if sl.type == "x509" else None', ""),
 ("F4 missing computed for empty stores", SB, "readable[c.store] and not empty[c.store] and c.id", "readable[c.store] and c.id"),
 ("F5 db notes for an empty db", SB, 'if readable["db"] and not empty["db"]:', 'if readable["db"]:'),
 ("F6 setup mode without the PK check", SB, '    if isinstance(pk, (bytes, bytearray)) and pk:\n        info.keys = "set"\n    elif', '    if False:\n        info.keys = "set"\n    elif'),
 ("F6b setup mode while Secure Boot is on", SB, 'and info.secure_boot == "off"):', '):'),
 ("F7 4-byte efivarfs file read as b''", SB, "if len(raw) > 4 else None", "if len(raw) >= 4 else None"),
 ("F8 size limit off by one", SB, "if len(raw) > MAX_VARIABLE + 4:", "if len(raw) >= MAX_VARIABLE + 4:"),
 ("F9 KEK-2023 tests the 2011 KEK", SB, 'elif "kek-2023" not in have["KEK"]:', 'elif "kek-2011" not in have["KEK"]:'),
 ("F10 SECURE-BOOT-OFF always", SB, 'if info.secure_boot == "off" and info.keys != "none" and out:', 'if info.secure_boot == "off":'),
 ("F11 notes inside a VM", SB, "these are the virtual machine's lists)\"\n        return info", "these are the virtual machine's lists)\""),
 ("F12 third-party check only 2023", SB, 'if not have["db"] & {"uefi-2011", "uefi-2023"}:', 'if not have["db"] & {"uefi-2023"}:'),
 ("F13 UEFI-CA-2023 as info", SB, 'Note("UEFI-CA-2023", "warn"', 'Note("UEFI-CA-2023", "info"'),
 ("F14 wrong store counts", SB, "and c.id not in have[c.store]]", "and c.id not in have['KEK'] | have['db']]"),
 ("F15 non-bytes value parsed", SB, '    if not isinstance(raw, (bytes, bytearray)):\n        return [], 0, f"an unexpected value ({type(raw).__name__})"\n', ''),
 ("F16 read_linux without try", SB, "    except Exception as exc:  # noqa: BLE001 - shown only: it must never stop `tgos status`\n        return SecureBootCerts(error=f\"the Secure Boot certificates could not be read: {exc.__class__.__name__}: {exc}\")", "    finally:\n        pass"),
 ("F17 KEK-MICROSOFT as warn", SB, 'Note("KEK-MICROSOFT", "info"', 'Note("KEK-MICROSOFT", "warn"'),
 ("F18 one hash nibble changed", SB, "e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f1", "e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f0"),
 ("F19 warn on any note", SB, 'return "warn" if any(n.level == "warn" for n in self.notes) else "info"', 'return "warn" if self.notes else "info"'),
 ("F20 duplicates counted as other", SB, "            if cert is None:\n                other += 1", "            if cert is None or cert.id in found:\n                other += 1"),
 ("F33 empty efivarfs read as setup mode", SB, "        if sb is None:", "        if False:"),
 ("F34 SetupMode not read", SB, "        return describe(stores, state, virtualization, setup_mode)", "        return describe(stores, state, virtualization)"),
 ("F21 dashboard error text not shortened", MD, "_short_text(sb_store_line(\n            [i for i in SB_CERT_IDS if i in ids], other if type(other) is int and 0 <= other < 100000 else 0, error)))", "(sb_store_line(\n            [i for i in SB_CERT_IDS if i in ids], other if type(other) is int and 0 <= other < 100000 else 0, error)))"),
 ("F22 dashboard negative count", MD, "0 <= other < 100000", "other < 100000"),
 ("F23 dashboard text not shortened", MD, '_short_text(text or "Secure Boot certificates")', '(text or "Secure Boot certificates")'),
 ("F24 dashboard accepts read: 1", MD, 'if raw.get("read") is not True:\n        err = raw.get("error") if isinstance(raw.get("error"), str) else ""\n        return SbCertsView(', 'if not raw.get("read"):\n        err = raw.get("error") if isinstance(raw.get("error"), str) else ""\n        return SbCertsView('),
 ("F25 closing for any note", WP, 'if any(n.get("id") in ("UEFI-CA-2023", "KEK-2023") and n.get("level") == "warn" for n in notes("sb_certs")):', 'if notes("sb_certs"):'),
 ("F26 closing for THIRD-PARTY-CA too", WP, 'n.get("id") in ("UEFI-CA-2023", "KEK-2023") and', 'n.get("id") in ("UEFI-CA-2023", "KEK-2023", "THIRD-PARTY-CA") and'),
 ("F27 digest-mismatched entries used", WP, "if e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.index not in broken and len(e.data) >= 32:", "if e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and len(e.data) >= 32:"),
 ("F28 error 0 printed", WP, 'tail = f" (error {err:#x})" if type(err) is int and err else ""', 'tail = f" (error {err:#x})" if type(err) is int else ""'),
 ("F29 registry status not cut", WP, 'if ch.isprintable())[:40]', 'if ch.isprintable())'),
 ("F30 '(at this start)' dropped", WP, ' + " (at this start of the PC)")]', ')]'),
 ("F31 JSON key dropped", CLI, ', "secure_boot_certs": certs.to_dict()}', '}'),
 ("F32 pre-check ignores the SecureBoot state", WP, 'for k in ("PK", "KEK", "db")}, state)', 'for k in ("PK", "KEK", "db")}, "")'),
 ("F35 missing variable read as empty in the pre-check", WP, 'var[k] if k in var else "not in the measurement log of this start"', 'var.get(k)'),
 ("F37 stale-log hint for every status", WP, 'if status == "Updated" and info.missing else ""', 'if info.missing else ""'),
]
rows = []
for name, f, a, b in F:
    if R.exists(): shutil.rmtree(R)
    shutil.copytree(SRC, R, ignore=shutil.ignore_patterns(".git", "evidence", "image", "bench", "research", "docs"))
    p = R / f; t = p.read_text()
    if t.count(a) != 1:
        rows.append((name, "PATTERN NOT FOUND")); continue
    p.write_text(t.replace(a, b))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_secure_boot_certs.py"], cwd=R,
                       env={"PYTHONPATH": str(R / "src"), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    rows.append((name, "caught" if r.returncode else "MISSED"))
for n, s in rows: print(f"{s:18} {n}")
print(sum(s == "caught" for _, s in rows), "of", len(rows), "caught")
