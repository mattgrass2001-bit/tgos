"""Reviewer probe (KI-112): sizes of the checks JSON for many hostile logs. Run from the repository root:
PYTHONPATH=src:tests python3 evidence/fixes/output-bounds/review/probe_checks.py"""
import json, struct, hashlib, sys
sys.path.insert(0, "tests")
import test_dbx_verdict as T
import test_ima_seal as S
from tgos.eventlog import tcg

base = T.protected_log()
N0 = len(tcg.parse(base).events)
ROOM = 100_000 - N0 - 5
OTHER = hashlib.sha256(b"x").hexdigest()
E = tcg


def size(raw, mode="local"):
    c, v = T.appraise(raw, mode=mode)
    per = {k: len(json.dumps(x.to_dict())) for k, x in c.items()}
    top = sorted(per.items(), key=lambda kv: -kv[1])[:3]
    return sum(per.values()), top, v["state"]


def ev(pcr, t, data):
    return S.tcg_event(pcr, t, data)


def varname(name, data=b"", guid=b"\x01" * 16):
    n = name.encode("utf-16-le")
    return guid + struct.pack("<QQ", len(name), len(data)) + n + data


cases = {}
for pcr in (0, 1, 2, 3, 5, 6, 9, 10, 11, 12, 13, 15):
    cases[f"flood PCR{pcr} actions distinct"] = base + b"".join(ev(pcr, E.EV_EFI_ACTION, b"act%d" % i) for i in range(20000))
cases["PCR4 distinct apps? EV_EFI_ACTION distinct text after kernel"] = base + b"".join(ev(4, E.EV_EFI_ACTION, b"Returning %d" % i) for i in range(20000))
cases["PCR4 boot attempts distinct text"] = base + b"".join(ev(4, E.EV_EFI_ACTION, b"Calling EFI Application from Boot Option") for i in range(20000))
cases["long action PCR4 1MB"] = base + ev(4, E.EV_EFI_ACTION, b"A" * 1_000_000)
cases["long action PCR8 1MB"] = base + ev(8, E.EV_IPL, b"grub_cmd: " + b"A" * 1_000_000)
cases["long action PCR7 1MB"] = base + ev(7, E.EV_EFI_ACTION, b"A" * 1_000_000)
cases["long action PCR14 1MB"] = base + ev(14, E.EV_IPL, b"A" * 1_000_000)
cases["many PCR14 1000 mok events distinct"] = base + b"".join(ev(14, E.EV_IPL, b"MokListX%d" % i) for i in range(20000))
cases["many PCR7 variable events 20000 distinct names"] = base + b"".join(
    ev(7, E.EV_EFI_VARIABLE_AUTHORITY, varname("Var%d" % i, b"zz")) for i in range(20000))
cases["many PCR7 variable events long names"] = base + b"".join(
    ev(7, E.EV_EFI_VARIABLE_AUTHORITY, varname("V" * 50000 + str(i), b"zz")) for i in range(40))
cases["PCR7 driver-config long data"] = base + ev(7, E.EV_EFI_VARIABLE_DRIVER_CONFIG, varname("db", b"\x00" * 1_000_000))
cases["PCR7 long var name"] = base + ev(7, E.EV_EFI_VARIABLE_DRIVER_CONFIG, varname("N" * 500000, b"\x00"))
cases["PCR8 20000 grub_cmd distinct"] = base + b"".join(ev(8, E.EV_IPL, b"grub_cmd: x%d" % i) for i in range(20000))
cases["PCR8 20000 kernel_cmdline distinct"] = base + b"".join(ev(8, E.EV_IPL, b"kernel_cmdline: x%d" % i) for i in range(20000))
cases["PCR8 20000 module distinct"] = base + b"".join(ev(8, E.EV_IPL, b"module: /x%d" % i) for i in range(20000))
cases["PCR9 20000 distinct"] = base + b"".join(ev(9, E.EV_IPL, b"(hd0,gpt1)/f%d" % i) for i in range(20000))
cases["PCR14 20000 modules"] = base + b"".join(ev(14, E.EV_IPL, b"MokList") for i in range(20000))
cases["20000 separators"] = base + b"".join(ev(i % 8, E.EV_SEPARATOR, struct.pack("<I", 0xFFFFFFFF)) for i in range(20000))
cases["20000 separators nonstd"] = base + b"".join(ev(i % 8, E.EV_SEPARATOR, struct.pack("<I", i)) for i in range(20000))
cases["20000 PCR4 drivers"] = base + b"".join(T.record(4, 0x80000004, b"d%d" % i, OTHER) for i in range(20000))
cases["20000 PCR2 apps"] = base + b"".join(T.record(2, T.EV_APP, b"", hashlib.sha256(b"%d" % i).hexdigest()) for i in range(20000))
cases["20000 PCR4 apps distinct digests"] = base + b"".join(T.record(4, T.EV_APP, b"", hashlib.sha256(b"%d" % i).hexdigest()) for i in range(20000))
cases["20000 PCR4 apps distinct digests BEFORE kernel"] = S.rewrite(base, insert_before={31: b"".join(T.record(4, T.EV_APP, b"", hashlib.sha256(b"%d" % i).hexdigest()) for i in range(20000))})
cases["20000 PCR4 apps after shim"] = S.rewrite(base, insert_before={37: b"".join(T.record(4, T.EV_APP, b"", hashlib.sha256(b"%d" % i).hexdigest()) for i in range(20000))})
cases["20000 PCR4 actions before shim"] = S.rewrite(base, insert_before={31: b"".join(ev(4, E.EV_EFI_ACTION, b"Calling EFI Application from Boot Option") for i in range(20000))})
cases["20000 PCR4 actions before shim distinct"] = S.rewrite(base, insert_before={31: b"".join(ev(4, E.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option" + b"%d" % i) for i in range(20000))})
cases["20000 PCR4 actions between shim and grub"] = S.rewrite(base, insert_before={37: b"".join(ev(4, E.EV_EFI_ACTION, b"Calling EFI Application from Boot Option") for i in range(20000))})
cases["20000 EV_NO_ACTION"] = base + b"".join(ev(0, E.EV_NO_ACTION, b"NoAct%d" % i) for i in range(20000))
cases["20000 EV_POST_CODE long"] = base + b"".join(ev(0, E.EV_POST_CODE, b"P" * 500) for i in range(2000))
for name, raw in cases.items():
    try:
        for mode in ("local", "remote"):
            tot, top, st = size(raw, mode)
            flag = "  <<<<" if tot > 64 * 1024 else ""
            print(f"{tot:>9,} {mode:6} {st:8} {name}  {top[0][0]}={top[0][1]:,}{flag}")
    except Exception as e:
        print("ERR", name, repr(e)[:150])
