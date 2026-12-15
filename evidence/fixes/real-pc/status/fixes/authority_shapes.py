"""Status F1: which shapes do the authority payloads of every recorded event log in the repository have?

Usage: python3 -I authority_shapes.py TREE
TREE is a copy of the repository; its own src/ is imported, and its event logs and MOK lists are read. The output is the
same for the tree before and after the fix exactly when the fix changes no authority that a recorded log or MOK list
holds (compare the two outputs with diff).

For every PCR 7 EV_EFI_VARIABLE_AUTHORITY or EV_EFI_SPDM_DEVICE_AUTHORITY event (except SbatLevel) it prints the
variable's name, its length, the owner GUID (the first 16 bytes), whether the WHOLE payload parses as a certificate,
whether the payload after the 16 bytes does, and what measured._cert_authority() makes of it. For every MokListRT
file it prints what measured.mok_certificates() makes of each entry.
"""
import gzip
import sys
import uuid
import warnings
from pathlib import Path

TREE = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(TREE / "src"))
sys.dont_write_bytecode = True

from cryptography import x509  # noqa: E402

from tgos.eventlog import tcg, uefi  # noqa: E402
from tgos.policy import measured  # noqa: E402

SPDM_AUTHORITY = 0x800000E4


def parses(der: bytes) -> bool:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            c = x509.load_der_x509_certificate(der)
            c.public_key()
            c.subject.rfc4514_string()
        return True
    except Exception:  # noqa: BLE001
        return False


def logs():
    for p in sorted(TREE.glob("tests/vectors/*/eventlog.bin")):
        yield p, p.read_bytes()
    for p in sorted(TREE.glob("tests/fixtures/eventlogs/*.eventlog.bin.gz")):
        yield p, gzip.decompress(p.read_bytes())
    for p in sorted(TREE.glob("evidence/**/eventlog.bin")):
        yield p, p.read_bytes()


def show(a) -> str:
    return f"{a.kind} subject={a.subject!r} spki={a.spki_sha256[:16]} cert={a.cert_sha256[:16]}"


names: dict[str, int] = {}
events = whole_used = 0
for path, raw in logs():
    rel = path.relative_to(TREE)
    log = tcg.parse(raw)
    for ev in log.by_pcr(7):
        if ev.type not in (tcg.EV_EFI_VARIABLE_AUTHORITY, SPDM_AUTHORITY) or not isinstance(ev.decoded, uefi.VariableData):
            continue
        v = ev.decoded
        if v.name == "SbatLevel":
            continue
        d = bytes(v.data)
        owner = str(uuid.UUID(bytes_le=d[:16])) if len(d) >= 16 else "-"
        whole, tail = parses(d), len(d) > 16 and parses(d[16:])
        events += 1
        whole_used += whole
        names[f"{v.name} ({'whole' if whole else 'tail' if tail else 'neither'})"] = names.get(
            f"{v.name} ({'whole' if whole else 'tail' if tail else 'neither'})", 0) + 1
        print(f"{rel} #{ev.index} {ev.type_name} name={v.name} len={len(d)} owner={owner} whole_parses={whole} "
              f"tail_parses={tail} -> {show(measured._cert_authority(v.name, d))}")

moks = 0
for path in sorted(TREE.glob("tests/vectors/*/mok/MokListRT")) + sorted(TREE.glob("evidence/**/MokListRT")):
    rel = path.relative_to(TREE)
    for i, a in enumerate(measured.mok_certificates(path.read_bytes())):
        moks += 1
        print(f"{rel} entry {i}: variable={a.variable} -> {show(a)}")

print("SUMMARY:", events, "authority events;", whole_used, "whose whole payload parses as a certificate;", moks,
      "MokListRT entries")
for k in sorted(names):
    print(f"SUMMARY: {names[k]:4d} x {k}")
