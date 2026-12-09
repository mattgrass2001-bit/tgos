"""Bypass review recon: drive the REAL Verifier on each genuine vector and dump the full picture.

For each available vector it prints: PCR 4 apps (Authenticode order), PCR 8 bodies, the quoted PCR 10 vs the
IMA list replay, whether IMA extended PCR 10 (boot_aggregate present/reset), the boot_seal state, every check
status, and the EAC verdict. SimTPM quotes over the *genuine* quoted PCR values (quote.yaml), so this is the
honest baseline (no appends)."""
import base64
import json
import sys
from pathlib import Path

REPO = Path("/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/"
            "9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569")
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]
import test_review_regressions as T  # noqa: E402
from tgos.eventlog import ima, tcg  # noqa: E402
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce  # noqa: E402
from tgos.policy import measured as mb  # noqa: E402

VEC = REPO / "tests" / "vectors"


def run(vm: str):
    d = VEC / vm
    if not (d / "eventlog.bin").exists():
        print(f"\n######## {vm}: NOT CAPTURED YET (no eventlog.bin)\n")
        return
    print(f"\n######## {vm}\n" + "=" * 70)
    log = tcg.parse((d / "eventlog.bin").read_bytes())
    rep = log.replay("sha256")
    qp = T.quoted_pcrs(d)
    m = mb.interpret(log, bound_pcrs=set(range(10)) | {14})
    print("PCR4 apps (sha256 authenticode, order):")
    for a in m.boot_apps:
        sh = WK_shim(a.sha256)
        gr = mb.grub_allowlist().match(a.sha256)
        tag = f"  <-- SHIM {sh.label}" if sh else (f"  <-- GRUB {gr.label}" if gr else "")
        print(f"   #{a.index} {a.sha256[:20]}  path={a.path!r}{tag}")
    print(f"bootloader={m.bootloader} kernel_loads={m.kernel_loads} kernel_image={m.kernel_image!r}")
    print(f"kernel_cmdline={m.kernel_cmdline.raw[:120] if m.kernel_cmdline else None!r}")
    print(f"anomalies={m.anomalies}")
    print(f"pcr9_foreign={m.pcr9_foreign}")
    print(f"mok digests keys={list(m.mok_event_digests)}  sbat={m.sbat_level[:40]!r}")
    # IMA / PCR10
    ima_raw = (d / "ima.bin").read_bytes() if (d / "ima.bin").exists() else None
    if ima_raw:
        il = ima.parse(ima_raw)
        rep10 = il.replay_prefixes("sha256", 10)[-1]
        print(f"IMA entries={len(il.entries)} first={il.entries[0].name!r} pcr={il.entries[0].pcr}")
        print(f"IMA replay PCR10={rep10.hex()[:24]}  quoted PCR10={qp.get(10, b'').hex()[:24]}  "
              f"match={rep10 == qp.get(10)}")
        print(f"quoted PCR10 == reset(zero)? {qp.get(10) == bytes(32)}")
    else:
        print("no ima.bin")
    # End-to-end through the real Verifier
    import tempfile
    work = Path(tempfile.mkdtemp(prefix="recon-"))
    tpm = T.SimTPM(work / "t")
    v = T._verifier(tpm, work / "state")
    sess = T._session(v, tpm)
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    tpm_pcrs = dict(qp)
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), tpm_pcrs)
    e = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                 ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                 quoted_pcrs={"sha256": {p: tpm_pcrs[p] for p in QUOTE_PCRS if p in tpm_pcrs}},
                 event_log=(d / "eventlog.bin").read_bytes(),
                 ima_log=ima_raw,
                 uefi_variables={n: (d / "mok" / n).read_bytes() for n in T.MOK_NAMES if (d / "mok" / n).exists()},
                 runtime=load_runtime(d))
    r = v.appraise(sess["session_id"], json.loads(e.to_json()))["result"]
    vd = r["verdicts"]["eac_linux_v2_platform_requirements"]
    print(f"\nboot_seal={r['boot']['boot_seal']['state']}  quote_ok={r['quote']['ok']}")
    for c in r["checks"]:
        print(f"   {c['id']:6} {c['status']:8} {c['detail'][:95]}")
    print(f"VERDICT={vd['state']} failing={vd['failing']} unverified={vd['unverified']} missing={vd['not_evaluated']}")


def WK_shim(sha):
    return T.WK.shims.match(sha)


def load_runtime(d: Path) -> dict:
    f = d / "runtime.txt"
    if not f.exists():
        return {}
    out = {}
    for line in f.read_text().splitlines():
        if "=" not in line:
            continue
        k, _, v = line.partition("=")
        k, v = k.strip(), v.strip()
        if v.lower() in ("true", "false"):
            out[k] = v.lower() == "true"
        elif v.isdigit():
            out[k] = int(v)
        elif "," in v:
            out[k] = v.split(",")
        else:
            out[k] = v
    return out


for vm in ("fc45-generic", "fc45-uki", "tgos-dev-protected", "tgos-dev-general"):
    run(vm)
