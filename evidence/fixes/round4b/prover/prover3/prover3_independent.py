"""Independent round-3 prover harness (NOT the fix engineer's scripts).

Part A: ground-truth boot structure of every genuine vector, computed here.
Part B: the prover residual attack (IMA never extended PCR 10 on a shim->UKI direct boot; root appends a well-formed
        forged GRUB chain to PCR 8 and fabricates a matching IMA list so the seal is 'ok'), built from scratch and
        appraised through the REAL Verifier.
Part C: mutation - the same attack with measured.tgos_boot_path() neutralised (pre-anchor behaviour), to prove the
        PCR-4 anchor (not the seal) is what rejects it.
"""
import base64
import hashlib
import json
import struct
import sys
import tempfile
from pathlib import Path

REPO = Path("/srv/tgos-lab/repo")
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]
import test_ima_seal as S  # noqa: E402  (SimTPM, Verifier harness, raw_log, quoted_pcrs, records, rewrite)
from tgos.eventlog import tcg, ima  # noqa: E402
from tgos.policy import measured as M  # noqa: E402
from tgos.policy.wellknown import WellKnownKeys  # noqa: E402

WK = WellKnownKeys.load()
GRUBS = M.grub_allowlist_for(WK)
VECS = ("fc45-generic", "fc45-uki", "tgos-dev-protected", "tgos-dev-general")


def structure(vm):
    raw = S.raw_log(vm)
    log = tcg.parse(raw)
    rep = log.replay("sha256")
    qp = S.quoted_pcrs(vm)
    # Binding: does the event-log replay equal the quoted PCRs for the policy PCRs?
    bound = {p: (rep.get(p) == qp.get(p)) for p in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14)}
    mb = M.interpret(log, bound_pcrs=set(range(16)))
    bp = M.tgos_boot_path(mb, WK.shims, GRUBS)
    print(f"\n==== {vm}  bootloader={mb.bootloader} kernel_loads={mb.kernel_loads}")
    print(f"  replay==quoted for PCR0-9,14: {all(bound.values())}  {bound}")
    print(f"  PCR4 boot_apps ({len(mb.boot_apps)}):")
    for i, a in enumerate(mb.boot_apps):
        sh = WK.shims.match(a.sha256)
        gr = GRUBS.match(a.sha256)
        tag = f"SHIM={sh.label}" if sh else (f"GRUB={gr.label}" if gr else "(not allowlisted: kernel/other)")
        print(f"    [{i}] #{a.index} {a.sha256[:16]}... path={a.path or a.type_name!r} -> {tag}")
    print(f"  PCR14 MOK positions: {list(mb.mok_event_digests)}")
    sbat = next((a.index for a in mb.authorities if a.variable == 'SbatLevel'), None)
    db = [a.index for a in mb.authorities if a.variable == 'db']
    print(f"  PCR7 SbatLevel idx={sbat}  db authority idx={db}  db<SbatLevel={bool(db and sbat and min(db) < sbat)}")
    print(f"  anomalies={mb.anomalies[:3]}")
    print(f"  tgos_boot_path.ok={bp.ok} grub={bp.grub.label if bp.grub else None} "
          f"kernel=#{bp.kernel.index if bp.kernel else None}")
    if bp.problems:
        print(f"    problems={bp.problems}")
    if bp.consistency:
        print(f"    consistency={bp.consistency}")
    return mb


# ---- Part A ----
print("################## PART A: ground-truth structure of genuine vectors ##################")
for vm in VECS:
    structure(vm)

# ---- Part B/C: the prover-residual attack, built here from scratch ----
print("\n\n################## PART B: prover-residual attack via the REAL Verifier ##################")
PROT = ("lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
        "amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma "
        "lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe tgos.mode=protected")
IMAGE = "(hd0,gpt2)/vmlinuz-7.2.11-300.fc45.x86_64"
ARGS = "root=UUID=89f8a76e-bfd7-4e60-89f8-b1769a33429a ro console=tty0 console=ttyS0 " + PROT


def forged_pcr8_chain():
    """A well-formed GRUB kernel load + its command line, exactly what the PCR 8 grammar accepts, as root can append."""
    out = b""
    for prefix, body in ((b"grub_cmd: ", f"linux {IMAGE} {ARGS}".encode()),
                         (b"kernel_cmdline: ", f"{IMAGE} {ARGS}".encode())):
        out += S.tcg_event(8, tcg.EV_IPL, prefix + body + b"\x00", body)
    return out


def fabricated_ima(rep):
    """IMA list whose boot_aggregate matches the FORGED log's PCR 0-9 replay (what root writes when IMA never ran)."""
    agg = hashlib.sha256(b"".join(rep[p] for p in range(10))).digest()
    data = struct.pack("<I", 40) + b"sha256:\x00" + agg + struct.pack("<I", 15) + b"boot_aggregate\x00"
    out = struct.pack("<I", 10) + hashlib.sha1(data).digest() + struct.pack("<I", 6) + b"ima-ng" + \
        struct.pack("<I", len(data)) + data
    for f in (b"/usr/lib/systemd/systemd", b"/usr/bin/bash"):
        d = struct.pack("<I", 40) + b"sha256:\x00" + hashlib.sha256(f).digest() + struct.pack("<I", len(f) + 1) + f + b"\x00"
        out += struct.pack("<I", 10) + hashlib.sha1(d).digest() + struct.pack("<I", 6) + b"ima-ng" + \
            struct.pack("<I", len(d)) + d
    return out


FULL_RT = {"kernel_release": "7.2.11-300.fc45.x86_64", "os_id": "fedora", "os_version": "45",
           "proc_cmdline": f"BOOT_IMAGE={IMAGE} {ARGS}", "lockdown": "integrity",
           "lsm": "lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm".split(","), "sig_enforce": True,
           "kexec_load_disabled": 1, "tainted": 0, "iommu_groups": 6, "iommu_domain_types": ["DMA-FQ"] * 6,
           "dmar_or_ivrs_present": True, "virtualization": "kvm", "cpu_vendor": "GenuineIntel"}


def run_attack(label, harness, base_vm, extra_log=b"", ima_mode="fabricate"):
    raw = S.raw_log(base_vm) + extra_log
    rep = tcg.parse(raw).replay("sha256")
    pcrs = S.quoted_pcrs(base_vm)
    for p in range(10):            # root really extended PCR 0-9 to the forged log's replay (append-only)
        pcrs[p] = rep[p]
    if ima_mode == "fabricate":
        imalog = fabricated_ima(rep)
        pcrs[10] = ima.parse(imalog).replay_prefixes("sha256", 10)[-1]
    else:  # genuine IMA list from the base vector (control: kernel really extended PCR 10 at boot)
        imalog = S.raw_ima(base_vm)
        pcrs[10] = S.quoted_pcrs(base_vm)[10]
    res = S.appraise(harness, base_vm, raw, pcrs, imalog, runtime=FULL_RT)
    by = S.by_id(res)
    vd = res["verdicts"]["eac_linux_v2_platform_requirements"]
    seal = res["boot"]["boot_seal"]["state"]
    print(f"\n--- {label}")
    print(f"    bootloader={res['boot']['bootloader']} boot_seal={seal}  VERDICT={vd['state']} failing={vd['failing']}")
    for cid in ("MB-2", "K-1"):
        print(f"    {cid}: {by[cid]['status']} :: {by[cid]['detail'][:200]}")
    return vd["state"], seal


tpm = S.SimTPM(Path(tempfile.mkdtemp(prefix="prover3-ind-")))
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402
trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, "virtual", label="indep-anchor")
H = (tpm, Verifier(trust, WK, Path(tempfile.mkdtemp(prefix="prover3-state-")) / "state"))

st_attack, seal_attack = run_attack("ATTACK fc45-uki + forged GRUB chain + fabricated IMA list (seal must be ok)",
                                    H, "fc45-uki", forged_pcr8_chain(), "fabricate")
st_ctrl, seal_ctrl = run_attack("CONTROL fc45-uki + forged GRUB chain + GENUINE IMA list (seal must mismatch)",
                                H, "fc45-uki", forged_pcr8_chain(), "genuine")

print("\n\n################## PART C: mutation - neutralise the PCR-4 anchor (pre-round-3) ##################")
orig = M.tgos_boot_path


def _no_anchor(mb, shims, grubs=None):
    """Pre-round-3 behaviour: MB-2/K-1 never consulted the PCR-4 boot path. Emulate by returning an ok=True path with
    grub/kernel populated (so the K-1 'ok' detail string, which the real code only reaches when ok, still renders)."""
    bp = M.BootPath()
    g = (grubs if grubs is not None else GRUBS)
    bp.grub = g.builds[0] if g.builds else None
    bp.kernel = mb.boot_apps[-1] if mb.boot_apps else None
    return bp


M.tgos_boot_path = _no_anchor
try:
    st_mut, seal_mut = run_attack("ATTACK with anchor removed (should flip to met_on_virtual_tpm, seal still ok)",
                                  H, "fc45-uki", forged_pcr8_chain(), "fabricate")
finally:
    M.tgos_boot_path = orig

print("\n\n################## SUMMARY ##################")
print(f"  attack (real code)   : {st_attack}  seal={seal_attack}")
print(f"  control genuine IMA  : {st_ctrl}  seal={seal_ctrl}")
print(f"  attack (anchor gone) : {st_mut}  seal={seal_mut}")
ok = (st_attack == "not_met" and seal_attack == "ok" and st_mut == "met_on_virtual_tpm" and seal_mut == "ok")
print(f"  ANCHOR IS LOAD-BEARING AND SEAL IS FABRICATED: {ok}")
