"""R06: the FF3-1 GRUB allowlist union (/etc/tgos/grub-allowlist.d/*.json + every deployment's list).

Question from the brief: can root list an arbitrary GRUB? A non-Fedora-signed one? And does the union stay LOCAL?
Method: the genuine tgos-dev-protected log with GRUB's PCR 4 Authenticode digest replaced by an arbitrary value (a GRUB
build no allowlist knows; PCR 4, the IMA boot_aggregate and PCR 10 recomputed, quote by SimTPM), appraised
  (a) locally (evaluate(), mode local) and
  (b) by the REAL Verifier,
each without and with a root-written drop-in whose entry is pure JSON claims (no signature is checked: 'signed_under'
only has to name a shim-vendor CA id, 'package_verified' only has to be truthy). /run/ostree-booted, /ostree/deploy and
/etc/tgos/grub-allowlist.d are redirected to temp dirs (measured.OSTREE_BOOTED / OSTREE_DEPLOY_ROOT /
GRUB_ALLOWLIST_DROPIN_DIR), i.e. "this process runs on a booted ostree/bootc host".
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import dv_common as D
from dv_common import R, S
from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

FAKE = hashlib.sha256(b"an arbitrary GRUB build, e.g. self-built or an old vulnerable one").hexdigest()


def forged_grub_log():
    raw = S.raw_log(R.VM)
    log = tcg.parse(raw)
    apps = [e for e in log.by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION]
    grub = apps[1]
    recs = S.records(raw)
    off, size = next((o, sz) for i, o, sz in recs if i == grub.index) if recs and len(recs[0]) == 3 else (None, None)
    # rebuild the event with the new digests (data unchanged: PCR 4 application digests are image hashes, not data hashes)
    ev = bytearray()
    import struct
    ev += struct.pack("<III", grub.pcr, grub.type, len(grub.digests))
    for name, dg in grub.digests.items():
        new = bytes.fromhex(FAKE) if name == "sha256" else hashlib.sha1(bytes.fromhex(FAKE)).digest()
        ev += struct.pack("<H", {"sha1": 0x0004, "sha256": 0x000B}[name]) + new
    ev += struct.pack("<I", len(grub.data)) + grub.data
    log_bytes = S.rewrite(raw, {grub.index: bytes(ev)})
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(R.VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(R.VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return log_bytes, ima_bytes, pcrs


def main():
    log_bytes, ima_bytes, pcrs = forged_grub_log()
    work = Path(tempfile.mkdtemp(prefix="dv-r06-"))
    (work / "ostree-booted").write_text("")
    (work / "deploy").mkdir()
    dropin = work / "grub-allowlist.d"
    dropin.mkdir()
    measured.OSTREE_BOOTED, measured.OSTREE_DEPLOY_ROOT, measured.GRUB_ALLOWLIST_DROPIN_DIR = (
        work / "ostree-booted", work / "deploy", dropin)
    wk = WellKnownKeys.load()
    vendor = sorted(k.id for k in wk.keys if "shim-vendor" in (k.roles or []))
    print(f"arbitrary GRUB Authenticode digest: {FAKE}; shim-vendor CA ids available to claim: {vendor}")
    fmt = json.loads(measured.DEFAULT_GRUB_ALLOWLIST.read_text())["format"]
    claim = {"format": fmt, "entries": [{
        "authenticode_sha256": FAKE, "distro": "anything", "release": "1", "package": "grub2-efi-x64", "version": "0",
        "signed_under": vendor[:1], "package_url": "x", "package_sha256": "x", "package_verified": True,
        "files": ["x"], "sbat": "grub,1", "core_image_objects": {"tpm": "x"}}]}

    def run(tag):
        h = D.make_harness()
        res = S.appraise(h, R.VM, log_bytes, pcrs, ima_bytes, runtime=D.honest_remote_runtime(""))
        c = S.by_id(res)
        mb = measured.interpret(tcg.parse(log_bytes), bound_pcrs=set(REQUIRED_BOUND_PCRS))
        local = evaluate(mb, RuntimeState(**dict(D.honest_remote_runtime(""), virtualization="kvm", tpm_present=True,
                                                   tpm_version=2, sig_enforce=True)), WellKnownKeys.load(),
                         EvalContext(mode="local", log_bound=True, boot_seal="ok",
                                     mok_binding=measured.bind_mok_variables(mb, {n: (S.VEC / R.VM / "mok" / n).read_bytes()
                                                                                for n in S.MOK_NAMES}),
                                     mok_variables={n: (S.VEC / R.VM / "mok" / n).read_bytes() for n in S.MOK_NAMES}))
        lc = {x.id: x for x in local}
        print(f"\n[{tag}]")
        print(f"  REMOTE (real Verifier): verdict={D.verdict_of(res)['state']} failing={D.verdict_of(res)['failing']}")
        print(f"    K-1: {c['K-1']['status']} {c['K-1']['detail'][:230]}")
        print(f"  LOCAL: verdict={eac_v2_verdict(local)['state']} failing={eac_v2_verdict(local)['failing']}")
        print(f"    K-1: {lc['K-1'].status} {lc['K-1'].detail[:230]}")

    measured._GRUB_CACHE.clear()
    run("no drop-in")
    (dropin / "zz-root.json").write_text(json.dumps(claim))
    measured._GRUB_CACHE.clear()
    run("root wrote /etc/tgos/grub-allowlist.d/zz-root.json (JSON claims only)")


if __name__ == "__main__":
    main()
