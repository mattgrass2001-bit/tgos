"""The genuine Fedora 45 log (tests/vectors/fc45-generic), with the MokListRT authority that verified the boot path (#36,
Fedora CA) replaced by an attacker's self-enrolled MOK certificate C, and C enrolled in MokListRT. Control: owner GUID =
shim's GUID. Attack: owner GUID = the 16 bytes from spoof.py. Prints SB-2, SB-3, K-1 for the code tree given."""
import sys, struct, warnings
tree = sys.argv[1]
sys.path[:0] = [tree + "/src", tree + "/tests"]; sys.dont_write_bytecode = True
from test_append_attack import genuine, ctx_for, WK, event
from tgos.eventlog import tcg, uefi
from tgos.policy import measured
from tgos.policy.checks import evaluate, EvalContext
payload = open("spoof/payload.bin", "rb").read()
C = payload[16:]
SHIM_GUID = uefi.guid_bytes("605dab50-e046-4300-abb6-3dd810dd8b23")

def variable(guid, name, data):
    return uefi.guid_bytes(guid) + struct.pack("<QQ", len(name), len(data)) + name.encode("utf-16-le") + data

def esl(sigdata):
    return uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + len(sigdata), 0, len(sigdata)) + sigdata

raw = genuine()
log = tcg.parse(raw)
ev = next(e for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY and e.decoded.name == "MokListRT")
old = event(7, ev.type, ev.data)
assert raw.count(old) == 1
control_mb = measured.interpret(log)
good = ctx_for(control_mb)
for label, owner_and_cert in (("control: shim's owner GUID + C", SHIM_GUID + C), ("attack: crafted owner GUID + C", payload)):
    new = event(7, ev.type, variable(ev.decoded.vendor_guid, "MokListRT", owner_and_cert))
    mb = measured.interpret(tcg.parse(raw.replace(old, new)))
    a = [x for x in mb.authorities if x.variable == "MokListRT"][0]
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=dict.fromkeys(good.mok_binding, "bound"),
                      mok_variables=good.mok_variables | {"MokListRT": good.mok_variables["MokListRT"] + esl(owner_and_cert)})
    r = {c.id: c for c in evaluate(mb, None, WK, ctx)}
    wkm = WK.match(a.spki_sha256)
    print(f"{label}: authority read as '{a.subject[:50]}' key {a.spki_sha256[:16]} "
          f"(well-known: {wkm.name if wkm else None}); SB-2 {r['SB-2'].status}, SB-3 {r['SB-3'].status}, K-1 {r['K-1'].status}")
    print("    SB-3 detail:", r["SB-3"].detail[:200])
