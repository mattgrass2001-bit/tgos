"""The REAL Verifier (tgos.verifier.service.Verifier, as in tests/test_bootpath_r4.py's honest()) on the genuine TGOS
protected vector (tests/vectors/tgos-dev-protected), where PCR 7 #90 (MokListRT authority: the ublue kernel key verified
the kernel) is replaced by an attacker's self-enrolled MOK certificate C, C is added to MokListRT, and PCR 14's MokList
event is re-measured for that content. Control: shim's owner GUID. Attack: the crafted owner GUID (spoof.py)."""
import sys, shutil, struct, tempfile
from pathlib import Path
tree = sys.argv[1]
sys.path[:0] = [tree + "/src", tree + "/tests"]; sys.dont_write_bytecode = True
import test_ima_seal as S
import test_bootpath_r4 as B
from tgos.eventlog import tcg, uefi, ima
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

VM = "tgos-dev-protected"
payload = Path("spoof/payload.bin").read_bytes(); C = payload[16:]
SHIM_GUID = uefi.guid_bytes("605dab50-e046-4300-abb6-3dd810dd8b23")
work = Path(tempfile.mkdtemp(prefix="spoofv-"))
vec = work / "vectors"; shutil.copytree(S.VEC, vec)
S.VEC = vec; B.VEC = vec
tpm = S.SimTPM(work); trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
vfy = (tpm, Verifier(trust, S.WK, work / "state"))

def variable(guid, name, data):
    return uefi.guid_bytes(guid) + struct.pack("<QQ", len(name), len(data)) + name.encode("utf-16-le") + data
def esl(sigdata):
    return uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + len(sigdata), 0, len(sigdata)) + sigdata

raw = S.raw_log(VM); log = tcg.parse(raw)
ev90 = next(e for e in log.events if e.index == 90); ev32 = next(e for e in log.events if e.index == 32)
assert ev90.decoded.name == "MokListRT" and ev32.data == b"MokList\x00"
orig_mok = (S.VEC / VM / "mok" / "MokListRT").read_bytes()

def run(label, entry):
    mok = orig_mok + esl(entry)
    (S.VEC / VM / "mok" / "MokListRT").write_bytes(mok)
    new = S.rewrite(raw, replace={90: S.tcg_event(7, ev90.type, variable(ev90.decoded.vendor_guid, "MokListRT", entry)),
                                  32: S.tcg_event(14, ev32.type, ev32.data, mok)})
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(VM), S.aggregate(new))
    pcrs = S.quoted_pcrs(VM)
    pcrs.update(tcg.parse(new).replay("sha256"))
    pcrs = {p: v for p, v in pcrs.items() if p in S.quoted_pcrs(VM)}
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    res = S.appraise(vfy, VM, new, pcrs, ima_bytes, runtime=B.runtime(VM))
    c = S.by_id(res)
    print(f"{label}: quote ok {res['quote']['ok']}; verdict {S.state(res)}; SB-2 {c['SB-2']['status']}, SB-3 "
          f"{c['SB-3']['status']}, K-1 {c['K-1']['status']}")
    print("    SB-3:", c["SB-3"]["detail"][:230])
    print("    SB-2:", c["SB-2"]["detail"][:230])

control = S.appraise(vfy, VM, raw, *(lambda i: (B.honest.__globals__ and None) or (None, None))(0)) if False else None
r0 = B.honest(vfy, VM, raw); print(f"genuine vector: verdict {S.state(r0)}")
run("control: shim's owner GUID + C", SHIM_GUID + C)
run("attack: crafted owner GUID + C", payload)
