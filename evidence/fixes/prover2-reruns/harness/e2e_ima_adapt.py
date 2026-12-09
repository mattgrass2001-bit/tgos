"""Appended to the prover's copy of review/vfy_collectors/e2e_lib.py (PROVER ADAPTATION, 2026-12-03).

Since the eventlog-1/policy-2 fix the agent quotes PCR 10 and sends the IMA measurement list read after the quote; the
verifier derives PCR 10 only from that list and requires its first entry (boot_aggregate) to equal H(replayed PCR 0-9).
A real kernel starts IMA after the boot log has been extended, so after extend_log_into_tpm() the private swtpm gets
what that kernel would add: an ima-ng list whose boot_aggregate is SHA-256(PCR 0..9 as extended), each entry extended
into PCR 10 (sha256 bank: SHA-256(template data); sha1 bank: SHA-1(template data)). agent.read_ima_log() returns that
list. A swtpm power cycle (reboot()) clears it again (PCR 10 back to its reset value, no list = 'no IMA')."""
import hashlib as _hl
import struct as _st

IMA_LIST = None


def _ima_entry(name: bytes, digest: bytes) -> bytes:
    tdata = b"".join(_st.pack("<I", len(f)) + f for f in (b"sha256:\x00" + digest, name + b"\x00"))
    return _st.pack("<I", 10) + _hl.sha1(tdata).digest() + _st.pack("<I", 6) + b"ima-ng" + _st.pack("<I", len(tdata)) + tdata


def _ima_after_boot() -> None:
    global IMA_LIST
    import yaml
    rc, out = tpm("tpm2_pcrread", "sha256:0,1,2,3,4,5,6,7,8,9", check=True)
    pcrs = {int(k): int(v).to_bytes(32, "big") for k, v in yaml.safe_load(out)["sha256"].items()}
    agg = _hl.sha256(b"".join(pcrs[p] for p in range(10))).digest()
    entries = [_ima_entry(b"boot_aggregate", agg)] + [
        _ima_entry(f.encode(), _hl.sha256(f.encode()).digest()) for f in ("/usr/lib/systemd/systemd", "/usr/bin/bash")]
    for e in entries:
        tlen = _st.unpack_from("<I", e, 24)[0]
        tdata = e[28 + tlen + 4:]
        tpm("tpm2_pcrextend", f"10:sha1={_hl.sha1(tdata).hexdigest()},sha256={_hl.sha256(tdata).hexdigest()}", check=True)
    IMA_LIST = b"".join(entries)


_orig_extend_log_into_tpm = extend_log_into_tpm


def extend_log_into_tpm(raw_log: bytes) -> None:  # noqa: F811
    _orig_extend_log_into_tpm(raw_log)
    _ima_after_boot()


_orig_reboot = SWTPM.reboot


def _reboot(self):
    global IMA_LIST
    IMA_LIST = None
    _orig_reboot(self)


SWTPM.reboot = _reboot
agent.read_ima_log = lambda *a, **k: IMA_LIST
