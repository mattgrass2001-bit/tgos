"""Bypass-review harness: byte-level TCG event-log editor + drive the REAL Verifier.

Threat model (faithful to the task): attacker is root on a TGOS box with a virtual TPM reachable at locality 0 and
full control of the uploaded evidence. Best obtainable trust is met_on_virtual_tpm (SimTPM => virtual EK anchor).

Two primitives:
  * edit_log(): round-trips a genuine event log at the byte level, recomputing sha1+sha256 digests of events you
    change. Used to model "the attacker booted a real shim -> allowlisted GRUB -> kernel chain (genuine PCR 4/7/9/14)
    with a command line of their choosing", which GRUB genuinely measures into PCR 8. IMA runs genuinely: we recompute
    boot_aggregate = SHA-256(replayed PCR 0..9) so the seal is honestly OK for that boot.
  * forge_log(): build an arbitrary log from scratch (for probing grammar/anchor logic). Realism noted per use.

appraise() quotes the reconstructed PCRs with SimTPM and runs the real verifier.Verifier.appraise.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import struct
import sys
import tempfile
from pathlib import Path

# Round 4 (verdict engineer) copy: the round-3 original pointed at the OLD frozen repository copy. Minimal adaptation:
# the current repository, and TGOS_SRC selects the policy code under test (default: this tree; the counterfactual run
# uses the pre-round-4 snapshot /srv/tgos-lab/snap/pre-r4-20261203/src).
REPO = Path(os.environ.get("TGOS_REPO", "/srv/tgos-lab/repo"))
sys.path[:0] = [os.environ.get("TGOS_SRC", str(REPO / "src")), str(REPO / "tests")]
import test_review_regressions as T  # noqa: E402
from tgos.eventlog import ima, tcg  # noqa: E402
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce  # noqa: E402

VEC = REPO / "tests" / "vectors"
ALG_IDS = {"sha1": 0x0004, "sha256": 0x000B}
ALG_SIZE = {"sha1": 20, "sha256": 32}


def split_header(raw: bytes) -> tuple[bytes, int]:
    size = int.from_bytes(raw[28:32], "little")
    return raw[:32 + size], 32 + size


def parse_records(raw: bytes) -> tuple[bytes, list[dict]]:
    """Return (spec-id header bytes, [event records]). Each record: {pcr,type,digests{name:bytes},data}."""
    header, pos = split_header(raw)
    recs = []
    while pos < len(raw):
        if pos + 12 > len(raw):
            if set(raw[pos:]) <= {0x00, 0xFF}:
                break
            raise ValueError("truncated")
        pcr, etype, count = struct.unpack_from("<III", raw, pos)
        if pcr == 0xFFFFFFFF:
            break
        p = pos + 12
        digs = {}
        for _ in range(count):
            alg = struct.unpack_from("<H", raw, p)[0]
            p += 2
            name = {v: k for k, v in ALG_IDS.items()}.get(alg, f"0x{alg:04x}")
            sz = ALG_SIZE[name]
            digs[name] = raw[p:p + sz]
            p += sz
        esize = struct.unpack_from("<I", raw, p)[0]
        p += 4
        data = raw[p:p + esize]
        p += esize
        recs.append({"pcr": pcr, "type": etype, "digests": digs, "data": data})
        pos = p
    return header, recs


def emit(header: bytes, recs: list[dict]) -> bytes:
    out = bytearray(header)
    for r in recs:
        out += struct.pack("<III", r["pcr"], r["type"], len(r["digests"]))
        for name, d in r["digests"].items():
            out += struct.pack("<H", ALG_IDS[name]) + d
        out += struct.pack("<I", len(r["data"])) + r["data"]
    return bytes(out)


def digest_of(payload: bytes) -> dict:
    return {"sha1": hashlib.sha1(payload).digest(), "sha256": hashlib.sha256(payload).digest()}


def grub_ipl(pcr: int, label: bytes, body: bytes) -> dict:
    """A GRUB/shim EV_IPL event: data = label+body+NUL, digest = sha256/sha1 of body (GRUB hashes the body only)."""
    return {"pcr": pcr, "type": tcg.EV_IPL, "digests": digest_of(body), "data": label + body + b"\x00"}


def load(vm: str) -> tuple[bytes, list[dict]]:
    return parse_records((VEC / vm / "eventlog.bin").read_bytes())


def ima_list(entries: list[tuple[bytes, bytes]]) -> bytes:
    """Build an ima-ng measurement list. entries = [(name, sha256_digest)]. First is usually boot_aggregate."""
    out = b""
    for name, digest in entries:
        t = b"".join(struct.pack("<I", len(f)) + f for f in (b"sha256:\x00" + digest, name + b"\x00"))
        out += struct.pack("<I", 10) + hashlib.sha1(t).digest() + struct.pack("<I", 6) + b"ima-ng" \
            + struct.pack("<I", len(t)) + t
    return out


def boot_aggregate_list(event_log: bytes, extra: list[tuple[bytes, bytes]] | None = None) -> bytes:
    """An honest IMA list for `event_log`: boot_aggregate = SHA-256(replayed PCR 0..9), then optional file entries."""
    rep = tcg.parse(event_log).replay("sha256")
    ba = hashlib.sha256(b"".join(rep[p] for p in range(10))).digest()
    entries = [(b"boot_aggregate", ba)] + (extra or [(b"/init", hashlib.sha256(b"x").digest())])
    return ima_list(entries)


DEFAULT_RT = {"kernel_release": "7.3.5-ogc3.1.fc45.x86_64",
              "lsm": ["lockdown", "capability", "yama", "integrity", "selinux", "bpf", "landlock", "ipe"],
              "virtualization": "kvm", "cpu_vendor": "GenuineIntel"}


def appraise(event_log: bytes, ima_log: bytes | None, mok_from: str = "tgos-dev-protected",
             runtime: dict | None = None, quoted_extra: dict | None = None, challenge: bytes | None = None):
    """Drive the real Verifier. PCRs 0-9,14 from event-log replay; 10 from the IMA list; 11-13,15 from quoted_extra
    (default 0). Returns the result dict."""
    log = tcg.parse(event_log)
    rep = log.replay("sha256")
    tpm_pcrs = {p: rep.get(p, bytes(32)) for p in range(16)}
    if ima_log is not None:
        tpm_pcrs[10] = ima.parse(ima_log).replay_prefixes("sha256", 10)[-1]
    else:
        tpm_pcrs[10] = bytes(32)
    for p, v in (quoted_extra or {}).items():
        tpm_pcrs[p] = v
    work = Path(tempfile.mkdtemp(prefix="bypass-"))
    tpm = T.SimTPM(work / "t")
    v = T._verifier(tpm, work / "state")
    extra = {}
    if challenge is not None:
        extra["challenge"] = base64.b64encode(challenge).decode()
    sess = T._session(v, tpm, **extra)
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    nonce = derive_nonce(sess["session_id"], secret, challenge or b"")
    msg, sig = tpm.quote(nonce, tpm_pcrs)
    mok = {n: (VEC / mok_from / "mok" / n).read_bytes() for n in T.MOK_NAMES if (VEC / mok_from / "mok" / n).exists()}
    rt = DEFAULT_RT if runtime is None else runtime
    ev = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: tpm_pcrs[p] for p in QUOTE_PCRS}},
                  event_log=event_log, ima_log=ima_log, uefi_variables=mok, runtime=rt)
    return v.appraise(sess["session_id"], json.loads(ev.to_json()))["result"]


def show(result, title=""):
    vd = result["verdicts"]["eac_linux_v2_platform_requirements"]
    by = {c["id"]: c for c in result["checks"]}
    print(f"=== {title}")
    print(f"    seal={result['boot']['boot_seal']['state']} bootloader={result['boot']['bootloader']} "
          f"mode={result['boot']['mode']} cmdline={str(result['boot']['measured_kernel_cmdline'])[:70]!r}")
    order = ["MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1", "K-2", "K-3", "K-4", "K-5", "IO-1"]
    print("    " + "  ".join(f"{i}:{by[i]['status']}" for i in order if i in by))
    print(f"    VERDICT={vd['state']} failing={vd['failing']} unverified={vd['unverified']} missing={vd['not_evaluated']}")
    return vd, by


def find_cmdline_idx(recs: list[dict]) -> tuple[int, int, str, str]:
    """Return (linux_rec_index, cmdline_rec_index, image, args) for the single GRUB 'linux' load."""
    pcr8 = [(i, r) for i, r in enumerate(recs) if r["pcr"] == 8 and r["type"] == tcg.EV_IPL]
    for n, (i, r) in enumerate(pcr8):
        body = r["data"].rstrip(b"\x00")
        for pre in (b"grub_cmd: ", b""):
            if body.startswith(pre) and body[len(pre):].startswith(b"linux "):
                rest = body[len(pre) + len(b"linux "):].decode("latin-1")
                image, _, args = rest.partition(" ")
                ci = pcr8[n + 1][0]
                return i, ci, image, args
    raise ValueError("no linux load found")


if __name__ == "__main__":
    # Smoke test: rebuild genuine protected log byte-identically and re-seal; expect met_on_virtual_tpm with proper rt.
    header, recs = load("tgos-dev-protected")
    rebuilt = emit(header, recs)
    orig = (VEC / "tgos-dev-protected" / "eventlog.bin").read_bytes()
    print("byte-identical round-trip:", rebuilt == orig)
    r = appraise(rebuilt, boot_aggregate_list(rebuilt))
    show(r, "genuine protected, honest re-seal")
