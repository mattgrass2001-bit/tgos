"""E-213: TGOS's parser and replay (src/tgos/eventlog/tcg.py) on public firmware logs whose PCR values are published
with them. Clone google/go-eventlog and google/go-attestation, then:
python3 -I evidence/fixes/firmware-log-gap/public-logs.py REPO_ROOT/src GO_EVENTLOG GO_ATTESTATION
go-eventlog: tpmeventlog/replay_test.go gives each log's expected PCRs. go-attestation: attest/eventlog_test.go
TestEBSVerifyWorkaround gives PCR 5 of ebs_event_missing_eventlog, a log whose Exit Boot Services events are missing."""
import hashlib
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from tgos.eventlog import tcg  # noqa: E402

GE, GA = Path(sys.argv[2]), Path(sys.argv[3])
src = (GE / "tpmeventlog/replay_test.go").read_text()
data = (GE / "testdata/eventlog_data.go").read_text()
files = {m.group(2): m.group(1) for m in re.finditer(r"//go:embed (\S+)\n\s*(\w+)", data)}
files["GdcHost"] = "eventlogs/tpm/gdc-host.bin"
print("go-eventlog logs, SHA-256 bank: PCRs the test file gives, and those whose TGOS replay differs")
for m in re.finditer(r"var (\w+) = eventLog\{\n\s*RawLog: testdata\.(\w+),(.*?)\n\}\n", src, re.S):
    name, var, body = m.groups()
    sha = re.search(r"HashAlgo_SHA256, map\[uint32\]\[\]byte\{(.*?)\}\)", body, re.S)
    path = GE / "testdata" / files[var]
    raw = path.read_bytes()
    head = f"{name:26} {path.name:31} sha256={hashlib.sha256(raw).hexdigest()}"
    if not sha:
        print(f"{head} (no SHA-256 values in the test)")
        continue
    pcrs = {int(a): bytes.fromhex(b) for a, b in re.findall(r"(\d+):\s*decodeHex\(\"([0-9a-f]+)\"\)", sha.group(1))}
    try:
        log = tcg.parse(raw)
        rep = log.replay("sha256")
    except tcg.EventLogError as e:
        print(f"{head} REFUSED: {e}")
        continue
    bad = sorted(p for p in pcrs if rep.get(p) != pcrs[p])
    print(f"{head} events={len(log.events)} startup_locality={log.startup_locality} given={sorted(pcrs)} differ={bad}")

print()
path = GA / "attest/testdata/ebs_event_missing_eventlog"
raw = path.read_bytes()
print(f"go-attestation {path.name} sha256={hashlib.sha256(raw).hexdigest()}")
try:
    tcg.parse(raw)
    print("  TGOS parses it")
except tcg.EventLogError as e:
    print(f"  TGOS refuses it: {e}")
# The log is in the legacy TCG 1.2 format (SHA-1 only): 32-byte headers. Replay PCR 5 by hand.
pos, pcr5, n = 0, b"\0" * 20, 0
while pos + 32 <= len(raw):
    pcr, et = struct.unpack_from("<II", raw, pos)
    dig, size = raw[pos + 8:pos + 28], struct.unpack_from("<I", raw, pos + 28)[0]
    body = raw[pos + 32:pos + 32 + size]
    pos, n = pos + 32 + size, n + 1
    if et != 3 and pcr == 5:
        pcr5 = hashlib.sha1(pcr5 + dig).digest()
        print(f"  PCR 5 event type 0x{et:08x}: {(body[:8] if et == 0x80000006 else body[:40])!r}")
want = "31245808d6d35849bc394f6343f2b3ff908ed5e3"     # TestEBSVerifyWorkaround, SHA-1
v = pcr5
for s in (b"Exit Boot Services Invocation", b"Exit Boot Services Returned with Success"):
    v = hashlib.sha1(v + hashlib.sha1(s).digest()).digest()
print(f"  {n} records, SHA-1 only. PCR 5 replay {pcr5.hex()} == test value: {pcr5.hex() == want}; "
      f"with the two Exit Boot Services events appended: {v.hex() == want}")
