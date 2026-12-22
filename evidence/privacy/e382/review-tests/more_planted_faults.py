"""Extra planted faults for E-382: each puts a linking value back in another form. Run from a THROWAWAY worktree's root:
python3 <this file> .   (edits src/tgos/verifier/service.py and restores it)"""
import subprocess, sys
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve()
P = ROOT / "src/tgos/verifier/service.py"
ANCHOR = "        result = without_file_system_ids(result, grub_text(log, mb))\n"
RET = "    return {k: d.get(k) for k in RESULT_SEAL_FIELDS}\n"
def seal(expr):
    return (RET, f"    import base64 as _b\n    out = {{k: d.get(k) for k in RESULT_SEAL_FIELDS}}\n    out['detail'] += {expr}\n    return out\n")
def res(line):
    return (ANCHOR, f"        {line}\n" + ANCHOR)
FAULTS = [
    ("16 hex of boot_aggregate in the seal's detail", seal("' ' + d['boot_aggregate'][:16]")),
    ("boot_aggregate as base64 in the seal's detail", seal("' ' + _b.b64encode(bytes.fromhex(d['boot_aggregate'])).decode().replace('0','x')")),
    ("the clock in hex", res('result["quote"]["t"] = hex(qv.attest.clock_info.clock)')),
    ("the clock in seconds", res('result["quote"]["t"] = qv.attest.clock_info.clock // 1000')),
    ("the clock in a check's detail, in minutes", res('result["checks"][0]["detail"] += f" up {qv.attest.clock_info.clock // 60000} min"')),
    ("a UUID-shaped digest of PCR 0-9", res('result["boot"]["id"] = "-".join((seal.boot_aggregate[0:8], seal.boot_aggregate[8:12], seal.boot_aggregate[12:16], seal.boot_aggregate[16:20], seal.boot_aggregate[20:32]))')),
]
orig = P.read_text()
for name, (old, new) in FAULTS:
    assert orig.count(old) == 1, name
    try:
        P.write_text(orig.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                            "tests/test_result_linkers.py", "tests/test_firmware_log_gap.py"], cwd=ROOT,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    finally:
        P.write_text(orig)
    print("CAUGHT" if r.returncode else "MISSED", name, [l[:150] for l in r.stdout.splitlines() if l.startswith(("FAILED", "ERROR"))][:1])
