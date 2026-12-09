"""Round-3 end-to-end check with a REAL TPM implementation (private swtpm/libtpms, real tpm2-tools, real agent code)
against the real verifier HTTP service. VIRTUAL TPM throughout; nothing here is physical.

  A  round-3 agent, AK under the EK (tpm2_createak -C ek.ctx), pinned key, verifier ENFORCING the qualifiedSigner
  B  the same, unpinned, through the CLI: exit 5, latest.json authenticated=false
  C  the ROUND-2 agent (baseline copy of src/) against the round-3 enforcing verifier: wire compatibility
  D  an AK under a different parent (SRK in the owner hierarchy) on the same TPM: enforce -> not_met, report -> met
     (shows the check bites on genuine TPM output, and that QN(SRK-child) follows the same Part 1 formula)

usage (in tgos-lab, as root): python3 swtpm_e2e.py WORK_SRC BASELINE_SRC OUTFILE
Uses the prover's e2e_lib (private swtpm helpers) read-only."""
import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

WORKSRC, BASESRC, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3])
RERUN = "/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/rerun/vfy_collectors"
sys.path.insert(0, WORKSRC)
from tgos import cli  # noqa: E402  (round-3 modules cached BEFORE e2e_lib puts the repo's src/ first)
from tgos.agent import agent  # noqa: E402
from tgos.status import collectors  # noqa: E402
from tgos.tpm import structures as s  # noqa: E402
from tgos.verifier import service  # noqa: E402

sys.path.insert(0, RERUN)
import e2e_lib as L  # noqa: E402

assert agent.__file__.startswith(WORKSRC) and service.__file__.startswith(WORKSRC), (agent.__file__, service.__file__)
LINES: list[str] = []


def say(*a):
    line = " ".join(str(x) for x in a)
    print(line, flush=True)
    LINES.append(line)


GENERAL = ("(hd0,gpt3)/boot/vmlinuz-7.2.11-300.fc45.x86_64 no_timer_check console=tty1 console=ttyS0,115200n8 "
           "systemd.firstboot=off root=UUID=89f8a76e-bfd7-4e60-89f8-b1769a33429a rootflags=subvol=root")
PROT = GENERAL + (" lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
                  "amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma "
                  "lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe tgos.mode=protected")


def summary(signed: dict) -> str:
    r = signed["result"]
    qs = r["quote"].get("qualified_signer") or {}
    return (f"verdict={r['verdicts']['eac_linux_v2_platform_requirements']['state']} "
            f"failing={r['verdicts']['eac_linux_v2_platform_requirements']['failing']} "
            f"hardware_trust={r['verdicts']['hardware_trust']} quote.ok={r['quote']['ok']} "
            f"qualifiedSigner matches={qs.get('matches')} enforced={qs.get('enforced')} "
            f"agent_check={signed.get('agent_check')}")


agent.STATE = L.WORK / "agent-state"
agent.CONFIG = L.WORK / "attestation.conf"
agent.CONFIG.write_text("")
t = None
servers = []
try:
    t = L.SWTPM("tpm-round3")
    ek = L.read_ek_public()
    ca_key, ca = L.make_ca("round-3 lab-like swtpm EK CA (virtual)")
    (L.WORK / "ca.pem").write_bytes(ca.public_bytes(L.serialization.Encoding.PEM))
    store = L.ekcert.TrustStore()
    store.add_file(L.WORK / "ca.pem", "virtual")
    L.provision_ek_cert(L.issue_ek_cert(ca_key, ca, ek.public_key(), 31))
    enforce = L.VerifierServer(store, name="v-enforce", qualified_signer="enforce")
    report = L.VerifierServer(store, name="v-report", qualified_signer="report")
    servers += [enforce, report]
    say("# swtpm", os.environ["TPM2TOOLS_TCTI"], "| verifier (enforce)", enforce.url, "| verifier (report)", report.url)
    log = L.log_with_cmdline(PROT)
    L.extend_log_into_tpm(log)          # firmware/shim/GRUB measurements + (adapted) IMA boot_aggregate into the swtpm
    L.point_agent_at(log, "round3-prot")
    rt = L.runtime(PROT, virtualization="kvm")
    collectors.collect_runtime = lambda root="/": rt

    say("\n## A: round-3 agent, AK under the EK, pinned key, verifier enforcing the qualifiedSigner")
    signed = agent.attest(enforce.url, pinned_key=enforce.v.public_key_b64)
    say("  ", summary(signed))
    ak = s.parse_public((agent.STATE / "ak.pub").read_bytes())
    qs = signed["result"]["quote"]["qualified_signer"]
    say("   QN(AK) computed from tpm2_createek/createak outputs:", s.ak_qualified_name_under_ek(ek, ak).hex())
    say("   qualifiedSigner in the swtpm's TPMS_ATTEST       :", qs["value"], "| equal:",
        s.ak_qualified_name_under_ek(ek, ak).hex() == qs["value"])

    say("\n## B: the same machine through the CLI without a pinned key")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        rc = cli.main(["attest", "--verifier", enforce.url])
    latest = json.loads((agent.STATE / "attestation" / "latest.json").read_text())
    say(f"   tgos attest (unpinned) -> rc={rc}; banner shown: {'UNAUTHENTICATED RESULT' in buf.getvalue()}; latest.json "
        f"authenticated={latest['authenticated']} agent_check={latest['agent_check']} boot_id={latest['boot_id']}")
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        rc = cli.main(["attest", "--verifier", enforce.url, "--verifier-key", enforce.v.public_key_b64])
    say(f"   tgos attest --verifier-key <verifier key> -> rc={rc} (3 = met on a virtual TPM)")

    say("\n## C: ROUND-2 agent (baseline src) against the round-3 enforcing verifier (wire compatibility)")
    child_state = L.WORK / "old-agent-state"
    ima = L.WORK / "ima-list.bin"
    ima.write_bytes(L.IMA_LIST)
    child = f"""
import json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, {BASESRC!r})
from tgos import cli
from tgos.agent import agent
from tgos.policy.checks import RuntimeState
from tgos.status import collectors
assert agent.__file__.startswith({BASESRC!r}), agent.__file__
_run = agent._run
def rm(args, cwd, input_=None):
    try:
        return _run(args, cwd, input_)
    finally:
        subprocess.run(["tpm2_flushcontext", "-t"], capture_output=True)
agent._run = rm
agent.STATE = Path({str(child_state)!r}); agent.CONFIG = Path({str(L.WORK / 'none.conf')!r})
collectors.EVENTLOG = {collectors.EVENTLOG!r}; collectors.MOK_DIR = {collectors.MOK_DIR!r}
rt = RuntimeState(**json.loads({json.dumps(L.runtime_to_dict(rt) if hasattr(L, 'runtime_to_dict') else __import__('dataclasses').asdict(rt))!r}))
collectors.collect_runtime = lambda root="/": rt
ima = Path({str(ima)!r}).read_bytes(); agent.read_ima_log = lambda *a, **k: ima
sys.exit(cli.main(["attest", "--verifier", {enforce.url!r}, "--verifier-key", {enforce.v.public_key_b64!r}, "--json"]))
"""
    p = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, timeout=300)
    try:
        doc = json.loads(p.stdout)
        say(f"   round-2 agent -> rc={p.returncode}; {summary(doc)}")
        say("   MB-3 present:", any(c["id"] == "MB-3" for c in doc["result"]["checks"]),
            "| platform basis:", doc["result"]["platform"].get("basis", {}).get("virtualization"))
    except ValueError:
        say(f"   round-2 agent -> rc={p.returncode}; stdout={p.stdout[-300:]!r} stderr={p.stderr[-500:]!r}")

    say("\n## D: AK under a DIFFERENT parent (SRK, owner hierarchy) on the same swtpm")
    srk_info = {}

    def prepare_srk_child_ak(w):
        agent._run(["tpm2_createek", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub"], w)
        agent._run(["tpm2_createprimary", "-C", "o", "-g", "sha256", "-G", "rsa", "-c", "srk.ctx"], w)
        agent._run(["tpm2_readpublic", "-c", "srk.ctx", "-o", "srk.pub"], w)
        agent._run(["tpm2_create", "-C", "srk.ctx", "-G", "rsa2048:rsassa-sha256:null", "-g", "sha256", "-a",
                    "fixedtpm|fixedparent|sensitivedataorigin|userwithauth|restricted|sign", "-u", "ak.pub", "-r",
                    "ak.priv"], w)
        agent._run(["tpm2_load", "-C", "srk.ctx", "-u", "ak.pub", "-r", "ak.priv", "-c", "ak.ctx"], w)
        srk_info["srk"] = s.parse_public((w / "srk.pub").read_bytes())
        srk_info["ak"] = s.parse_public((w / "ak.pub").read_bytes())
        der = L.issue_ek_cert(ca_key, ca, ek.public_key(), 32)
        return (w / "ek.pub").read_bytes(), der, (w / "ak.pub").read_bytes()

    real_prepare = agent.prepare_keys
    agent.prepare_keys = prepare_srk_child_ak
    try:
        for name, srv in (("enforce", enforce), ("report", report)):
            signed = agent.attest(srv.url, pinned_key=srv.v.public_key_b64, save=False)
            say(f"   {name:7}: {summary(signed)}")
            if name == "enforce":
                say("            quote problems:", signed["result"]["quote"]["problems"])
        qn_srk = s.qualified_name(s.qualified_name(s.hierarchy_qualified_name(s.TPM_RH_OWNER), srk_info["srk"]),
                                  srk_info["ak"])
        say("   QN(AK) predicted under the SRK (Part 1 formula):", qn_srk.hex())
        say("   qualifiedSigner in the swtpm's TPMS_ATTEST      :", signed["result"]["quote"]["qualified_signer"]["value"],
            "| equal:", qn_srk.hex() == signed["result"]["quote"]["qualified_signer"]["value"])
        say("   QN(AK) the verifier expects (child of the EK)  :", signed["result"]["quote"]["qualified_signer"]["expected"])
    finally:
        agent.prepare_keys = real_prepare
finally:
    for srv in servers:
        srv.close()
    if t:
        t.stop()
    L.cleanup()
    OUT.write_text("\n".join(LINES) + "\n")
