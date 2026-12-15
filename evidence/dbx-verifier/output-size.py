"""How large K-1's detail and the checks of one appraisal grow with revoked PCR 4 measurements (independent review RX-4).
Usage: python3 output-size.py <repository> [label]. Runs tests/test_dbx_verdict.appraise() (the local path of `tgos status`) on the
protected lab log with events appended. Cases: the review's (one revoked digest appended N times, up to the parser's
100,000-event cap), all 445 digests of Microsoft's list appended once each, and one revoked image whose logged device
path has 300,000 characters. The verdict must stay not_met. The last case is not about this change: firmware actions
appended after the kernel, which MB-2 and K-1 name one by one (KI-112)."""
import json, struct, sys, time
from pathlib import Path
root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root / "src"), str(root / "tests")]
import test_dbx_verdict as T
from tgos.eventlog import tcg
from tgos.policy import measured

def size(raw):
    t = time.time()
    c, v = T.appraise(raw)
    js = len(json.dumps({k: x.to_dict() for k, x in c.items()}))
    return (f"log {len(raw):>9,} bytes; checks JSON {js:>11,} bytes; K-1 detail {len(c['K-1'].detail):>10,} characters; "
            f"K-1 {c['K-1'].status}; verdict {v['state']}; {time.time() - t:.1f} s")

base = T.protected_log()
room = 100_000 - len(tcg.parse(base).events)
print(f"tree: {sys.argv[2] if len(sys.argv) > 2 else root.name}")
for n in (1, 1_000, 20_000, room):
    print(f"one revoked digest appended {n:>6,} times: " + size(base + T.record(4, T.EV_APP, b"", T.X64_SHIM) * n))
every = sorted(measured.DBX_REVOKED)
print(f"all {len(every)} digests of the list appended once each: " + size(base + b"".join(T.record(4, T.EV_APP, b"", h) for h in every)))
name = "\\EFI\\" + "A" * 30_000
node = struct.pack("<BBH", 4, 4, 4 + 2 * len(name) + 2) + name.encode("utf-16-le") + b"\0\0"
dp = node * 10 + b"\x7f\xff\x04\x00"
data = struct.pack("<QQQQ", 0, 0, 0, len(dp)) + dp
print(f"one revoked image with a device path of {10 * len(name) + 9:,} characters: " + size(base + T.record(4, T.EV_APP, data, T.X64_SHIM)))
# Not from this change (the review's amp2.py): firmware actions appended after the kernel, no revoked digest. MB-2 and K-1 name
# each one (KI-112).
import test_ima_seal as S
ret = S.tcg_event(4, tcg.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option")
print("pre-existing, no revoked digest: 20,000 appended 'Returning from EFI Application' actions: " + size(base + ret * 20_000))
