"""diff-system S5: do the round-4 per-endpoint JSON structural limits refuse HONEST traffic?
  (1) a genuine assembled evidence body (from the tgos-dev-protected vector) must pass EVIDENCE_LIMITS;
  (2) a large physical machine's runtime.iommu_group_devices - how many IOMMU groups before a limit bites;
  (3) a session request with a full 16-certificate ek_chain must pass SESSION_LIMITS.
Run inside tgos-lab: PYTHONPATH=<tree>/src python3 s5_honest_limits.py
Round 4b (protocol engineer): copied from evidence/fixes/round4/review/diff-system/; only change: TREE=<tree> selects the tree."""
from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

REPO = Path(os.environ.get("TREE", "/srv/tgos-lab/repo"))   # round 4b: the tree under test (default unchanged)
sys.path[:0] = [str(REPO / "src")]
from tgos.evidence import Evidence  # noqa: E402
from tgos.verifier import service as svc  # noqa: E402

VEC = REPO / "tests" / "vectors" / "tgos-dev-protected"


def rb(p):
    return (VEC / p).read_bytes()


print("## (1) genuine tgos-dev-protected assembled as the agent would send it")
ev = Evidence(session_id="s" * 32, ek_public=rb("ek.pub"), ak_public=rb("ak.pub"),
              quote_message=rb("quote.msg"), quote_signature=rb("quote.sig"),
              event_log=rb("eventlog.bin"), ima_log=rb("ima.bin"),
              runtime={"kernel_release": "7.3.5", "lsm": ["lockdown", "bpf"], "iommu_group_devices": []})
raw = ev.to_json().encode()
p = svc.json_body_problem(raw, svc.EVIDENCE_LIMITS)
print(f"   body {len(raw)} bytes, ascii={raw.isascii()}: json_body_problem -> {p!r}  ({'PASS' if p is None else 'REFUSED'})")

print("\n## (2) synthetic physical machine: N IOMMU groups x 2 devices each in runtime.iommu_group_devices")


def machine(n_groups: int) -> bytes:
    groups = []
    for g in range(n_groups):
        devs = [{"address": f"0000:{g:02x}:{d:02x}.0", "vendor": "0x8086", "device": "0x1234", "class": "0x030000",
                 "bridge": "0000:00:01.0", "bridge_vendor": "0x8086", "driver": "vfio-pci", "iommu": "dmar0",
                 "removable": "fixed"} for d in range(2)]
        groups.append({"group": str(g), "type": "DMA", "devices": devs})
    e = Evidence(session_id="s" * 32, ek_public=rb("ek.pub"), ak_public=rb("ak.pub"),
                 quote_message=rb("quote.msg"), quote_signature=rb("quote.sig"), event_log=rb("eventlog.bin"),
                 runtime={"iommu_group_devices": groups})
    return e.to_json().encode()


L = svc.EVIDENCE_LIMITS
for n in (64, 256, 512, 1024, 2048):
    raw = machine(n)
    p = svc.json_body_problem(raw, L)
    cont = raw.count(b"[") + raw.count(b"{")
    sep = raw.count(b",") + raw.count(b":")
    qt = raw.count(b'"')
    print(f"   {n:>4} groups: body {len(raw)//1024:>6} KiB, containers {cont:>6}/{L.max_containers}, "
          f"separators {sep:>7}/{L.max_items}, quotes {qt:>7}/{L.max_quotes} -> {'PASS' if p is None else 'REFUSED: ' + p}")

print("\n## (3) session request with a 16-certificate ek_chain (the max the verifier admits)")
cert = base64.b64encode(b"\x30\x82" + b"A" * 16380).decode()   # ~16 KiB cert, 16 of them
body = {"ek_public": base64.b64encode(rb("ek.pub")).decode(), "ak_public": base64.b64encode(rb("ak.pub")).decode(),
        "ek_certificate": cert, "ek_chain": [cert] * 16, "challenge": base64.b64encode(b"x" * 32).decode()}
raw = json.dumps(body).encode()
p = svc.json_body_problem(raw, svc.SESSION_LIMITS)
print(f"   body {len(raw)//1024} KiB: json_body_problem -> {p!r}  ({'PASS' if p is None else 'REFUSED'})")
