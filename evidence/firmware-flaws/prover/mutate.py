"""Apply one mutation at a time to the TGOS tree, run the tests, restore. Usage: python3 mutate.py"""
import subprocess, sys, pathlib
REPO = pathlib.Path(__file__).resolve().parents[3]   # the repository: evidence/firmware-flaws/prover/mutate.py
TESTS = ["tests/test_firmware_flaws.py", "tests/test_tpm_info.py", "tests/test_check_windows_pc.py", "tests/test_dashboard_model.py"]
M = [
 ("ekroca AUTHREAD bit 18->19", "src/tgos/status/ekroca.py", "1 << 18, 1 << 25", "1 << 19, 1 << 25"),
 ("ekroca NO_DA bit 25->26", "src/tgos/status/ekroca.py", "1 << 18, 1 << 25", "1 << 18, 1 << 26"),
 ("ekroca READLOCKED 28->27", "src/tgos/status/ekroca.py", "1 << 28, 1 << 29", "1 << 27, 1 << 29"),
 ("ekroca WRITTEN 29->30", "src/tgos/status/ekroca.py", "1 << 28, 1 << 29", "1 << 28, 1 << 30"),
 ("ekroca drop NO_DA check", "src/tgos/status/ekroca.py", "if not attrs & TPMA_NV_AUTHREAD or not attrs & TPMA_NV_NO_DA:", "if not attrs & TPMA_NV_AUTHREAD:"),
 ("ekroca drop AUTHREAD check", "src/tgos/status/ekroca.py", "if not attrs & TPMA_NV_AUTHREAD or not attrs & TPMA_NV_NO_DA:", "if not attrs & TPMA_NV_NO_DA:"),
 ("ekroca NT shift 4->5", "src/tgos/status/ekroca.py", "if (attrs >> 4) & 0xF:", "if (attrs >> 5) & 0xF:"),
 ("ekroca NT mask 0xF->0x7", "src/tgos/status/ekroca.py", "if (attrs >> 4) & 0xF:", "if (attrs >> 4) & 0x7:"),
 ("ekroca MAX_CERT check dropped", "src/tgos/status/ekroca.py", "if not 0 < size <= MAX_CERT:", "if not 0 < size:"),
 ("ekroca MAX_CERT 4096->65535", "src/tgos/status/ekroca.py", "MAX_CERT = 4096", "MAX_CERT = 65535"),
 ("ekroca RC_HANDLE drop 0x08B", "src/tgos/status/ekroca.py", "in (0x18B, 0x08B)", "in (0x18B,)"),
 ("ekroca RC_HANDLE mask 0xFFF->0xFF", "src/tgos/status/ekroca.py", "[0] & 0xFFF in", "[0] & 0xFF in"),
 ("ekroca nv_buffer_max upper 4096->65535", "src/tgos/status/ekroca.py", "64 <= value <= 4096", "64 <= value <= 65535"),
 ("ekroca nv_buffer_max lower 64->1", "src/tgos/status/ekroca.py", "64 <= value <= 4096", "1 <= value <= 4096"),
 ("ekroca nv_read size check got!=n dropped", "src/tgos/status/ekroca.py", "if got != n or param_size", "if param_size"),
 ("ekroca nv_read param_size check dropped", "src/tgos/status/ekroca.py", "if got != n or param_size < 2 + n or 14 + param_size > len(r):", "if got != n:"),
 ("ekroca fingerprint n>1 dropped", "src/tgos/status/ekroca.py", "return n > 1 and all(", "return all("),
 ("ekroca nv_public index check dropped", "src/tgos/status/ekroca.py", "if got != index or 24", "if 24"),
 ("ekroca header tag check dropped", "src/tgos/status/ekroca.py", "    if t != tag:\n        raise", "    if False:\n        raise"),
 ("ekroca READLOCKED check dropped", "src/tgos/status/ekroca.py", "if attrs & TPMA_NV_READLOCKED:", "if False:"),
 ("ekroca catch-all except narrowed", "src/tgos/status/ekroca.py", "    except Exception as exc:  # noqa: BLE001 - shown only: it must never stop `tgos status` or the Windows pre-check", "    except ZeroDivisionError as exc:"),
 ("ekroca RSA OID check dropped", "src/tgos/status/ekroca.py", "if not alg or der[alg[0][1] - 2:alg[0][2]] != RSA_OID:", "if not alg:"),
 ("ekroca length bytes 1..3 -> 1..4", "src/tgos/status/ekroca.py", "if not 1 <= count <= 3", "if not 1 <= count <= 4"),
 ("board FOUND < -> <=", "src/tgos/status/boardinfo.py", "if date and date < FOUND:", "if date and date <= FOUND:"),
 ("board FOUND 2025 -> 2024", "src/tgos/status/boardinfo.py", "FOUND = (2025, 1, 1)", "FOUND = (2024, 1, 1)"),
 ("board DMAR offset 37->36", "src/tgos/status/boardinfo.py", '("DMAR", 37, 1, 0x04, "DMAR")', '("DMAR", 36, 1, 0x04, "DMAR")'),
 ("board DMAR bit 0x04->0x01", "src/tgos/status/boardinfo.py", '("DMAR", 37, 1, 0x04, "DMAR")', '("DMAR", 37, 1, 0x01, "DMAR")'),
 ("board IVRS bit 0x02->0x01", "src/tgos/status/boardinfo.py", '("IVRS", 36, 4, 0x02, "IVRS")', '("IVRS", 36, 4, 0x01, "IVRS")'),
 ("board IVRS offset 36->40", "src/tgos/status/boardinfo.py", '("IVRS", 36, 4, 0x02, "IVRS")', '("IVRS", 40, 4, 0x02, "IVRS")'),
 ("board ASUS drop W680", "src/tgos/status/boardinfo.py", "Z690 B660 W680 Z790 B760 W790", "Z690 B660 Z790 B760 W790"),
 ("board ASUS add H770", "src/tgos/status/boardinfo.py", "Z690 B660 W680 Z790 B760 W790", "Z690 B660 W680 Z790 B760 W790 H770"),
 ("board ASUS drop B460", "src/tgos/status/boardinfo.py", "Z490 W480 B460 H410", "Z490 W480 H410"),
 ("board GIGABYTE drop B650E", "src/tgos/status/boardinfo.py", "X670E X670 B650E B650", "X670E X670 B650"),
 ("board GIGABYTE drop Q670", "src/tgos/status/boardinfo.py", "Z690 Q670 B660", "Z690 B660"),
 ("board GIGABYTE add X570", "src/tgos/status/boardinfo.py", "A620 A620A TRX50", "A620 A620A TRX50 B550"),
 ("board MSI 600+700 -> 600 only", "src/tgos/status/boardinfo.py", "frozenset(INTEL[600] + INTEL[700])),", "frozenset(INTEL[600] + ('Z790',))),"),
 ("board ASRock drop 800", "src/tgos/status/boardinfo.py", "INTEL[600] + INTEL[700] + INTEL[800]),", "INTEL[600] + INTEL[700]),"),
 ("board ASRock pending dropped", "src/tgos/status/boardinfo.py", "                       frozenset(INTEL[500])),", "                       frozenset()),"),
 ("board INTEL 500 drop W580", "src/tgos/status/boardinfo.py", '"Z590", "W580"', '"Z590"'),
 ("board regex drop TRX50", "src/tgos/status/boardinfo.py", 'r"(?<![A-Z0-9])(TRX50|[ABHQWXZ]', 'r"(?<![A-Z0-9])([ABHQWXZ]'),
 ("board regex drop lookahead", "src/tgos/status/boardinfo.py", "[MI]?(?![A-Z0-9])\")", "[MI]?\")"),
 ("board regex drop lookbehind", "src/tgos/status/boardinfo.py", 'r"(?<![A-Z0-9])(TRX50', 'r"(TRX50'),
 ("board ISA bridge class 0x0601->0x0604", "src/tgos/status/boardinfo.py", ">> 8 == 0x0601", ">> 8 in (0x0601, 0x0604)"),
 ("board pci vendor check dropped", "src/tgos/status/boardinfo.py", "if v == 0x8086 and d in PCH", "if d in PCH"),
 ("board VM early return dropped", "src/tgos/status/boardinfo.py", '        info.text += f" (inside a virtual machine: {virtualization}; this is the virtual machine\'s board)"\n        return info', '        info.text += f" (inside a virtual machine: {virtualization}; this is the virtual machine\'s board)"'),
 ("board maker asrock rack accepted", "src/tgos/status/boardinfo.py", 'if v.replace(" ", "") == "asrock":', 'if v.startswith("asrock"):'),
 ("board 2-digit year 1900->2000", "src/tgos/status/boardinfo.py", "year += 1900", "year += 2000"),
 ("board serial read", "src/tgos/status/boardinfo.py", 'DMI = ("board_vendor", "board_name", "bios_version", "bios_date")', 'DMI = ("board_vendor", "board_name", "bios_version", "bios_date", "board_serial")'),
 ("board pending text dropped", "src/tgos/status/boardinfo.py", "if chipset in adv.pending else \"\")", "if False else \"\")"),
 ("tpm ST map 73.8 -> 73.65", "src/tgos/status/tpminfo.py", '(73, 8): "73.64"', '(73, 8): "73.65"'),
 ("tpm ST maker check dropped", "src/tgos/status/tpminfo.py", 'if manufacturer == "STM" and (a, b) in ST_TPM_FAIL:', 'if (a, b) in ST_TPM_FAIL:'),
 ("tpm zen2 0xA0-0xAF -> 0xA0-0xA7", "src/tgos/status/tpminfo.py", "(0xA0, 0xAF)", "(0xA0, 0xA7)"),
 ("tpm zen3 drop 0x00-0x0F", "src/tgos/status/tpminfo.py", "0x19: ((3, ((0x00, 0x0F), (0x20, 0x5F)))", "0x19: ((3, ((0x20, 0x5F),))"),
 ("tpm zen5 range changed", "src/tgos/status/tpminfo.py", "(5, ((0x00, 0x2F), (0x40, 0x4F), (0x60, 0x7F)))", "(5, ((0x00, 0x2F), (0x40, 0x4F)))"),
 ("tpm faultpm gen 1 dropped", "src/tgos/status/tpminfo.py", "zen(cpu[1], cpu[2]) in (1, 2, 3)", "zen(cpu[1], cpu[2]) in (2, 3)"),
 ("tpm faultpm gen 4 added", "src/tgos/status/tpminfo.py", "zen(cpu[1], cpu[2]) in (1, 2, 3)", "zen(cpu[1], cpu[2]) in (1, 2, 3, 4)"),
 ("tpm faultpm vendor check dropped", "src/tgos/status/tpminfo.py", 'cpu and cpu[0] == "AuthenticAMD" and', 'cpu and'),
 ("tpm faultpm kind check dropped", "src/tgos/status/tpminfo.py", 'if info.kind == "amd-ftpm" and cpu', 'if cpu'),
 ("tpm with_roca kind check dropped", "src/tgos/status/tpminfo.py", 'if info.kind == "chip" and info.manufacturer == "IFX":', 'if info.manufacturer == "IFX":'),
 ("win closing roca level dropped", "tools/check-windows-pc.py", '(n.get("id") == "ROCA" and n.get("level") == "warn")', '(n.get("id") == "ROCA")'),
 ("win board lines FIX", "tools/check-windows-pc.py", 'out = [(INFO, "Board", str(info.get("text") or "a board"))]', 'out = [(FIX, "Board", str(info.get("text") or "a board"))]'),
 ("win board exception unguarded", "tools/check-windows-pc.py", "    except Exception as exc:  # noqa: BLE001 - shown only\n        facts[\"board_info\"]", "    except ZeroDivisionError as exc:  # noqa: BLE001 - shown only\n        facts[\"board_info\"]"),
 ("win cpu_id decimal->hex", "tools/check-windows-pc.py", "return (vendor.strip(), int(m[1]), int(m[2]))", "return (vendor.strip(), int(m[1], 16), int(m[2], 16))"),
 ("win pci_ids vendor filter none", "tools/check-windows-pc.py", r'r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})"', r'r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{3})"'),
 ("model board warn->info", "src/tgos/dashboard/model.py", 'return BoardView(True, "warn" if any(n["level"] == "warn" for n in notes) else "info"', 'return BoardView(True, "info"'),
]
def run():
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=REPO,
                       env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=600)
    return r.returncode, (r.stdout.strip().splitlines() or [""])[-1]
rc, last = run()
print("baseline", rc, last)
for name, path, old, new in M:
    p = REPO / path
    orig = p.read_text(encoding="utf-8")
    if orig.count(old) != 1:
        print(f"SKIP  {name}: pattern found {orig.count(old)} times"); continue
    p.write_text(orig.replace(old, new), encoding="utf-8")
    try:
        rc, last = run()
    finally:
        p.write_text(orig, encoding="utf-8")
    print(("KILLED " if rc else "SURVIVED ") + name + "   | " + last)
