"""Sizes of one local appraisal's checks (tests/test_dbx_verdict.appraise, the path of `tgos status`) for event floods
(KI-112, E-215). Usage: python3 output-size.py <repository> [label]. The verdict must stay not_met; the sizes show where
the output grows. Run on the code before and after the change."""
import hashlib, json, struct, sys, time
from pathlib import Path
root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root / "src"), str(root / "tests")]
import test_dbx_verdict as T
import test_ima_seal as S
from tgos.eventlog import tcg


def size(label, raw):
    t = time.time()
    c, v = T.appraise(raw)
    per = {k: len(json.dumps(x.to_dict())) for k, x in c.items()}
    total = len(json.dumps({k: x.to_dict() for k, x in c.items()}))
    big = sorted(per.items(), key=lambda kv: -kv[1])[:3]
    print(f"{label}: log {len(raw):,} B; checks JSON {total:,} B; largest {', '.join(f'{k} {n:,}' for k, n in big)}; "
          f"verdict {v['state']}; {time.time() - t:.1f} s", flush=True)


def authority(name, data):
    n = name.encode("utf-16-le")
    return S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, b"\x01" * 16 + struct.pack("<QQ", len(name), len(data)) + n + data)


base = T.protected_log()
room = 100_000 - len(tcg.parse(base).events) - 5
other = hashlib.sha256(b"not a shim").hexdigest()
ret = S.tcg_event(4, tcg.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option")
name = "\\EFI\\" + "A" * 30_000
node = struct.pack("<BBH", 4, 4, 4 + 2 * len(name) + 2) + name.encode("utf-16-le") + b"\0\0"
dp = node * 10 + b"\x7f\xff\x04\x00"
print(f"tree: {sys.argv[2] if len(sys.argv) > 2 else root.name}")
size("the protected lab log, nothing appended", base)
size("20,000 'Returning from EFI Application' actions in PCR 4", base + ret * 20_000)
size(f"{room:,} PCR 4 applications with empty paths", base + T.record(4, T.EV_APP, b"", other) * room)
size("one PCR 4 application with a 300,059-character path", base + T.record(4, T.EV_APP, struct.pack("<QQQQ", 0, 0, 0, len(dp)) + dp, other))
size("20,000 PCR 7 events that cannot be evaluated", base + b"".join(S.tcg_event(7, tcg.EV_EFI_ACTION, b"x%d" % i) for i in range(20_000)))
size("98,000 unparseable PCR 7 authorities with distinct names", base + b"".join(authority("V%d" % i, b"z") for i in range(98_000)))
