"""Falsefail review harness (round 3): HONEST platforms only.

Every case below is a configuration an honest machine produces (firmware, shim, GRUB or the kernel really did it before
the kernel started). The simulated platform is consistent end to end:
  * the TPM's PCR 0-9/14 are exactly the replay of the event log under test (nothing extended after boot);
  * the kernel's IMA ran normally: its boot_aggregate is SHA-256(PCR 0..9 of that log) and PCR 10 is the replay of the
    genuine IMA list with that boot_aggregate - so the seal is 'ok' and only the policy can reject the boot;
  * attester runtime facts come from the vector's runtime.txt (they can only add failures remotely).
The REAL Verifier (tgos.verifier.service) appraises it; only TPM key handling/signing is simulated (tests/test_ima_seal.py
SimTPM). Run with PYTHONPATH=<tree>/src: the current repo (round 3) or /srv/tgos-lab/snap/r2-20261203/src (round 2,
counterfactual: frozen copy whose hashes equal the prover's round-2 code).
"""
from __future__ import annotations

import hashlib
import struct
import sys
import tempfile
from pathlib import Path

import tgos  # noqa: E402

# Round 4 (bootpath engineer): the round-3 copy hardcoded the frozen pre-move repository. The tree under test is the one
# tgos is imported from (PYTHONPATH): the live repo, or the read-only pre-round-4 snapshot for counterfactual runs. Test
# helpers (tests/test_ima_seal.py) come from that same tree; the genuine vectors are identical in both.
REPO = Path(tgos.__file__).resolve().parents[2]
sys.path.append(str(REPO / "tests"))
import test_ima_seal as S  # noqa: E402
from tgos.eventlog import ima, tcg  # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

VEC = REPO / "tests" / "vectors"
EV_APP = 0x80000003
EV_EFI_ACTION = 0x80000007
CODE = str(Path(tgos.__file__).resolve().parent)


def code_label() -> str:
    h = {n: hashlib.sha256((Path(CODE) / "policy" / n).read_bytes()).hexdigest()[:12] for n in ("checks.py", "measured.py")}
    return f"tgos imported from {CODE} (checks.py {h['checks.py']}, measured.py {h['measured.py']})"


_VFY = None


def verifier():
    global _VFY
    if _VFY is None:
        work = Path(tempfile.mkdtemp(prefix="ff-"))
        tpm = S.SimTPM(work)
        trust = ekcert.TrustStore()
        trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
        _VFY = (tpm, Verifier(trust, S.WK, work / "state"))
    return _VFY


def runtime(vm: str) -> dict:
    """runtime.txt: kernel release, /proc/cmdline, lockdown, active LSMs (attester-reported)."""
    lines = (VEC / vm / "runtime.txt").read_text().splitlines()
    kernel, cmdline, lockdown, lsm = (lines + ["", "", "", ""])[:4]
    level = lockdown.split("[", 1)[1].split("]", 1)[0] if "[" in lockdown else None
    return {"kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": level, "lsm": lsm.split(","),
            "virtualization": "kvm"}


def honest(vm: str, log_bytes: bytes, rt: dict | None = None, mok: dict | None = None) -> dict:
    """The real Verifier on an honest boot whose event log is `log_bytes` (IMA sealed it at kernel start)."""
    tpm, v = verifier()
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(vm), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(vm)
    pcrs.update({p: val for p, val in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    sid, body = S.evidence_body(verifier(), vm, log_bytes, pcrs, ima_bytes, runtime=rt if rt is not None else runtime(vm))
    if mok is not None:
        import base64
        body["uefi_variables"] = {k: base64.b64encode(val).decode() for k, val in mok.items()}
    return v.appraise(sid, body)["result"]


def show(label: str, res: dict, ids=("MB-1", "MB-2", "SB-2", "SB-3", "K-1", "K-6", "IO-1")) -> str:
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    c = {x["id"]: x for x in res["checks"]}
    out = [f"--- {label}",
           f"    VERDICT {v['state']}  failing={v['failing']} unverified={v['unverified']}  "
           f"seal={res['boot']['boot_seal']['state']} quote_ok={res['quote']['ok']}"]
    for i in ids:
        if i in c and c[i]["status"] not in ("pass",):
            out.append(f"    {i} {c[i]['status']}: {c[i]['detail'][:600]}")
    print("\n".join(out), flush=True)
    return v["state"]


# --- record builders (TCG_PCR_EVENT2 with SHA-1 + SHA-256, digests of the payload) --------------------------------
def ev(pcr: int, etype: int, data: bytes, payload: bytes | None = None) -> bytes:
    return S.tcg_event(pcr, etype, data, payload)


def digest_ev(pcr: int, etype: int, data: bytes, sha256: bytes, sha1: bytes | None = None) -> bytes:
    """A measurement with a given SHA-256 digest (e.g. a PE Authenticode digest the firmware computed)."""
    sha1 = sha1 if sha1 is not None else hashlib.sha1(sha256).digest()
    return (struct.pack("<III", pcr, etype, 2) + struct.pack("<H", 0x0004) + sha1 + struct.pack("<H", 0x000B) + sha256
            + struct.pack("<I", len(data)) + data)


def action(pcr: int, text: bytes) -> bytes:
    """EV_EFI_ACTION as EDK2 Tcg2Dxe TcgMeasureAction() logs it (digest over the string without NUL)."""
    return ev(pcr, EV_EFI_ACTION, text, text)


def guid_le(g: str) -> bytes:
    import uuid
    return uuid.UUID(g).bytes_le


def fv_app_event(fv_guid: str, file_guid: str) -> bytes:
    """UEFI_IMAGE_LOAD_EVENT for an application loaded from a firmware volume: Fv(guid)/FvFile(guid)/End."""
    dp = (bytes([4, 7]) + struct.pack("<H", 20) + guid_le(fv_guid) + bytes([4, 6]) + struct.pack("<H", 20)
          + guid_le(file_guid) + bytes([0x7F, 0xFF, 4, 0]))
    return struct.pack("<QQQQ", 0x7E000000, 0x40000, 0, len(dp)) + dp


def file_app_event(path: str) -> bytes:
    fp = path.encode("utf-16-le") + b"\x00\x00"
    dp = bytes([4, 4]) + struct.pack("<H", 4 + len(fp)) + fp + bytes([0x7F, 0xFF, 4, 0])
    return struct.pack("<QQQQ", 0x7E000000, 0x40000, 0, len(dp)) + dp


def variable_data(guid: str, name: str, data: bytes) -> bytes:
    n = name.encode("utf-16-le")
    return guid_le(guid) + struct.pack("<QQ", len(name), len(data)) + n + data


def recs(raw: bytes) -> dict[int, bytes]:
    return {i: raw[a:b] for i, a, b in S.records(raw)}


def index_of(raw: bytes, pred) -> int:
    return next(e.index for e in tcg.parse(raw).events if pred(e))


def with_kargs(vm: str, extra: str) -> bytes:
    """The genuine GRUB vector `vm` with `extra` appended to GRUB's 'linux' command and its kernel_cmdline (both PCR 8
    events recomputed exactly as GRUB computes them: the text after the label is hashed)."""
    raw = S.raw_log(vm)
    log = tcg.parse(raw)
    edits = {}
    for e in log.by_pcr(8):
        text = e.data.rstrip(b"\x00").decode()
        prefix = "kernel_cmdline: " if text.startswith("kernel_cmdline: ") else "grub_cmd: "
        if text.startswith(("kernel_cmdline: ", "grub_cmd: linux ")):
            new = text[len(prefix):] + " " + extra
            edits[e.index] = ev(8, tcg.EV_IPL, (prefix + new).encode() + b"\x00", new.encode())
    return S.rewrite(raw, edits)


def runtime_with(vm: str, extra: str) -> dict:
    rt = runtime(vm)
    rt["proc_cmdline"] = rt["proc_cmdline"] + " " + extra
    return rt
