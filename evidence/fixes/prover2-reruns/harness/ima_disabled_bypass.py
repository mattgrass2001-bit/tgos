"""Prover probe: can the IMA boot_aggregate seal be forged when IMA did NOT extend PCR 10 at boot?

Model (genuine fc45-uki vector = shim -> signed kernel, PCR 8 empty): the attacker booted with IMA kept from
initialising (e.g. kernel parameter initcall_blacklist=init_ima in the boot entry's LoadOptions on a stub boot), so the
kernel never extended PCR 10. After boot, as root, the attacker
  1. extends PCR 8 with a well-formed forged GRUB kernel load ('grub_cmd: linux ...' + 'kernel_cmdline: ...' carrying the
     protected arguments) and appends both events to the uploaded log (the PCR 8 grammar accepts this pair), and
  2. fabricates an IMA list whose first entry is boot_aggregate = SHA-256(PCR 0..9 replayed from the FORGED log), and
     extends PCR 10 (still at its reset value) with each fabricated entry's template hash.
The real Verifier then sees PCR 10 = replay of the submitted list and a matching boot_aggregate.
Controls: the same forged log with the GENUINE IMA list (kernel did extend PCR 10) must fail the seal."""
import base64
import hashlib
import struct
import sys
import tempfile
from pathlib import Path

REPO = Path("/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/"
            "9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569")
sys.path[:0] = [str(REPO / "src"), str(REPO / "tests")]
import test_review_regressions as T  # noqa: E402  (SimTPM, helpers)
from tgos.eventlog import ima, tcg  # noqa: E402
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce  # noqa: E402
import json  # noqa: E402

UKI = REPO / "tests" / "vectors" / "fc45-uki"
PROT = ("lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on "
        "amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma "
        "lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe tgos.mode=protected")
IMAGE = "(hd0,gpt2)/vmlinuz-7.2.11-300.fc45.x86_64"
ARGS = "root=UUID=89f8a76e-bfd7-4e60-89f8-b1769a33429a ro console=tty0 console=ttyS0 " + PROT


def ev(pcr, etype, data, payload):
    d = struct.pack("<H", 0x0004) + hashlib.sha1(payload).digest() + struct.pack("<H", 0x000B) + hashlib.sha256(payload).digest()
    return struct.pack("<III", pcr, etype, 2) + d + struct.pack("<I", len(data)) + data


def ima_entry(name: bytes, digest: bytes) -> bytes:
    t = b"".join(struct.pack("<I", len(f)) + f for f in (b"sha256:\x00" + digest, name + b"\x00"))
    return struct.pack("<I", 10) + hashlib.sha1(t).digest() + struct.pack("<I", 6) + b"ima-ng" + struct.pack("<I", len(t)) + t


genuine = (UKI / "eventlog.bin").read_bytes()
bodies = [(b"grub_cmd: ", f"linux {IMAGE} {ARGS}".encode()), (b"kernel_cmdline: ", f"{IMAGE} {ARGS}".encode())]
forged = genuine + b"".join(ev(8, tcg.EV_IPL, p + b + b"\x00", b) for p, b in bodies)
rep = tcg.parse(forged).replay("sha256")
pcrs = T.quoted_pcrs(UKI)
for p in range(10):
    pcrs[p] = rep[p]                       # the TPM really holds these (PCR 8 extended twice after boot)
fake = ima_entry(b"boot_aggregate", hashlib.sha256(b"".join(rep[p] for p in range(10))).digest())
fake += b"".join(ima_entry(f.encode(), hashlib.sha256(f.encode()).digest())
                 for f in ("/usr/lib/systemd/systemd", "/usr/lib64/libc.so.6", "/usr/bin/bash"))
genuine_ima = (UKI / "ima.bin").read_bytes()
runtime = {"kernel_release": "7.2.11-300.fc45.x86_64", "proc_cmdline": f"BOOT_IMAGE={IMAGE} {ARGS}",
           "lockdown": "integrity", "lsm": "lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm".split(","),
           "sig_enforce": True, "kexec_load_disabled": 1, "tainted": 0, "iommu_groups": 6,
           "iommu_domain_types": ["DMA-FQ"] * 6, "dmar_or_ivrs_present": True, "virtualization": "kvm",
           "cpu_vendor": "GenuineIntel"}

work = Path(tempfile.mkdtemp(prefix="prover-imaoff-"))
tpm = T.SimTPM(work / "t")
v = T._verifier(tpm, work / "state")
for label, tpm_pcr10_list, submitted in (
        ("CONTROL: kernel extended PCR 10 at boot (genuine IMA list), attacker submits it", genuine_ima, genuine_ima),
        ("ATTACK: IMA kept from initialising at boot; PCR 10 = attacker's fabricated list", fake, fake)):
    tpm_pcrs = dict(pcrs)
    tpm_pcrs[10] = ima.parse(tpm_pcr10_list).replay_prefixes("sha256", 10)[-1]
    sess = T._session(v, tpm)
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    msg, sig = tpm.quote(derive_nonce(sess["session_id"], secret), tpm_pcrs)
    e = Evidence(session_id=sess["session_id"], ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                 ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                 quoted_pcrs={"sha256": {p: tpm_pcrs[p] for p in QUOTE_PCRS}}, event_log=forged, ima_log=submitted,
                 uefi_variables={n: (UKI / "mok" / n).read_bytes() for n in T.MOK_NAMES}, runtime=runtime)
    r = v.appraise(sess["session_id"], json.loads(e.to_json()))["result"]
    vd = r["verdicts"]["eac_linux_v2_platform_requirements"]
    by = {c["id"]: c for c in r["checks"]}
    print(f"--- {label}\n    quote ok={r['quote']['ok']} boot_seal={r['boot']['boot_seal']['state']} "
          f"bootloader={r['boot']['bootloader']} mode={r['boot']['mode']}")
    print(f"    MB-2: {by['MB-2']['status']} - {by['MB-2']['detail'][:150]}")
    print(f"    K-1: {by['K-1']['status']} | K-3: {by['K-3']['status']} | K-4: {by['K-4']['status']} | IO-1: {by['IO-1']['status']}")
    print(f"    VERDICT: {vd['state']} failing={vd['failing']} unverified={vd['unverified']}")
