"""Reviewer probe (KI-112): size of the REAL Verifier's signed result for hostile logs and IMA lists.
Run from the repository root:
  PYTHONPATH=src:tests python3 -m pytest -q -s -p no:cacheprovider evidence/fixes/output-bounds/review/test_probe_verifier.py
It prints sizes; the assertions only check that the verifier ran."""
import hashlib, json, struct, sys
sys.path.insert(0, "tests")
import pytest
import test_ima_seal as S
import test_dbx_verdict as T
from test_bootpath_r4 import honest, vfy, PROT  # noqa: F401
from tgos.eventlog import tcg, ima

base = T.protected_log()


def varname(name, data=b"", guid=b"\x01" * 16):
    n = name.encode("utf-16-le"); return guid + struct.pack("<QQ", len(name), len(data)) + n + data


def parts(res):
    out = {k: len(json.dumps(v)) for k, v in res.items() if k != "checks"}
    out.update({"check " + c["id"]: len(json.dumps(c)) for c in res["checks"]})
    return sorted(out.items(), key=lambda kv: -kv[1])[:3]


CASES = {
    "clean": base,
    "20000 distinct PCR7 authority events": base + b"".join(S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, varname("Var%d" % i, b"zz")) for i in range(20000)),
    "99000 PCR7 authority events": base + b"".join(S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, varname("V%d" % i, b"z")) for i in range(98000)),
    "40 PCR7 authority long names": base + b"".join(S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, varname("V" * 40000 + str(i), b"zz")) for i in range(40)),
    "20000 PCR8 events": base + b"".join(S.tcg_event(8, tcg.EV_IPL, b"grub_cmd: x%d" % i) for i in range(20000)),
    "kernel_cmdline huge": base + S.tcg_event(8, tcg.EV_IPL, b"kernel_cmdline: " + b"a " * 500_000),
}


@pytest.mark.parametrize("name", list(CASES))
def test_size(vfy, name):
    try:
        res = honest(vfy, PROT, CASES[name])
    except AssertionError as e:
        print(f"{name}: harness assertion {str(e)[:100]}"); return
    print(f"{len(json.dumps(res)):>10,} {name} top: {parts(res)}")


def test_ima_flood(vfy):
    """Many distinct long IMA entries."""
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(PROT), S.aggregate(base))
    ents = b""
    for i in range(20000):
        d = struct.pack("<I", 40) + b"sha256:\x00" + hashlib.sha256(b"%d" % i).digest()
        nm = ("/usr/bin/" + "x" * 500 + str(i)).encode() + b"\0"
        data = d + struct.pack("<I", len(nm)) + nm
        ents += (struct.pack("<I", 10) + hashlib.sha1(data).digest() + struct.pack("<I", 6) + b"ima-ng" + struct.pack("<I", len(data)) + data)
    pcrs = S.quoted_pcrs(PROT)
    pcrs.update({p: v for p, v in tcg.parse(base).replay("sha256").items() if p in S.REQUIRED_BOUND_PCRS} if hasattr(S, "REQUIRED_BOUND_PCRS") else {})
    from tgos.evidence import REQUIRED_BOUND_PCRS
    pcrs.update({p: v for p, v in tcg.parse(base).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    full = ima_bytes + ents
    pcrs[10] = ima.parse(full).replay_prefixes()[-1]
    from test_bootpath_r4 import runtime
    res = S.appraise(vfy, PROT, base, pcrs, full, runtime=runtime(PROT))
    print(f"{len(json.dumps(res)):>10,} IMA flood top: {parts(res)}")
