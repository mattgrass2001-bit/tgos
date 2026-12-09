"""Round-3 evidence harness: every boot-path attack (IMA never extended PCR 10 -> root fabricates the IMA list, seal 'ok')
and every genuine/positive control through the REAL Verifier (simulated TPM signs exactly what root can produce).
Run it twice: PYTHONPATH=<pre-round-3 tree> (counterfactual) and PYTHONPATH=<repo>/src (round-3 code)."""
import sys
import tempfile
from pathlib import Path

REPO = Path("/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/"
            "9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569")
sys.path.append(str(REPO / "tests"))
import tgos  # noqa: E402
import test_bootpath_anchor as A  # noqa: E402
import test_ima_seal as S  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

print(f"# tgos imported from {Path(tgos.__file__).parent}")
work = Path(tempfile.mkdtemp(prefix="r3-matrix-"))
tpm = S.SimTPM(work)
trust = ekcert.TrustStore()
trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
vfy = (tpm, Verifier(trust, S.WK, work / "state"))


def show(label, res):
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    c = S.by_id(res)
    print(f"--- {label}\n    seal={res['boot']['boot_seal']['state']} bootloader={res['boot']['bootloader']} "
          f"mode={res['boot']['mode']}  VERDICT {v['state']} failing={v['failing']} unverified={v['unverified']}")
    for i in ("MB-2", "K-1", "K-6"):
        if i in c and c[i]["status"] != "pass":
            print(f"    {i} {c[i]['status']}: {c[i]['detail'][:230]}")


body = A.protected_body()
uki = S.raw_log("fc45-uki")
recs = {i: uki[a:b] for i, a, b in S.records(uki)}
print("## ATTACKS (IMA never extended PCR 10; root fabricated an IMA list matching the uploaded log)")
show("A1 prover residual: fc45-uki + forged 'linux'/kernel_cmdline/initrd in PCR 8",
     A.appraise_ima_off(vfy, "fc45-uki", uki + b"".join(A.forged_grub_chain(body, pcr4=False, pcr9=False)), body))
show("A2 fc45-uki + full forged GRUB chain (PCR 4 GRUB+kernel copies, PCR 8, PCR 9 files) appended",
     A.appraise_ima_off(vfy, "fc45-uki", uki + b"".join(A.forged_grub_chain(body)), body))
relab = S.rewrite(uki, replace={51: A.relabel(recs[51], 0xD, A.FORGED_IMAGE.encode() + b"\x00"),
                                52: A.relabel(recs[52], 0xD, A.FORGED_INITRD.encode() + b"\x00")})
show("A3 fc45-uki + full chain before Exit Boot Services + genuine stub tags relabelled as GRUB file events",
     A.appraise_ima_off(vfy, "fc45-uki", A.before_ebs(relab, A.forged_grub_chain(body, pcr9=False)), body))
raw, _ = A._direct_kernel_boot()
show("A4 BYOVK: shim -> old signed kernel directly (no PCR 8/9 at boot) + full forged chain",
     A.appraise_ima_off(vfy, "fc45-generic", raw + b"".join(A.forged_grub_chain(body)), body))
for extra in ("initcall_blacklist=security_initcall_late", "initcall_blacklist=init_ima", "elfcorehdr=0x10000000 ima=off",
              "driver_async_probe=tpm_crb", "ima_hash=sha1"):
    lb, bd = A._protected_grub_boot(extra)
    show(f"A5 genuine GRUB protected boot whose measured line has '{extra}'", A.appraise_ima_off(vfy, "fc45-generic", lb, bd))
honest, attacked, bd = A._always_execute_with_appended_db_authority()
show("A6 'Always Execute' firmware (no db authority at boot) + root appends a copy of the db authority",
     A.appraise_ima_off(vfy, "fc45-generic", attacked, bd))
lb, bd = A._protected_grub_boot("")
show("A7 genuine protected boot + 'Returning from EFI Application from Boot Option' appended to PCR 4",
     A.appraise_ima_off(vfy, "fc45-generic", lb + A._action(b"Returning from EFI Application from Boot Option"), bd))
show("A8 genuine protected boot + an extra PCR 4 application appended after the kernel",
     A.appraise_ima_off(vfy, "fc45-generic", lb + S.tcg_event(4, 0x80000003, b"\x00" * 32, b"extra image"), bd))
raw9 = S.raw_log("fc45-generic")
rep9 = {e.index: None for e in A.tcg.parse(raw9).by_pcr(8)}          # the cc build measures no GRUB strings
rep9[37] = A.digest_event(4, 0x80000003, A.image_event("\\EFI\\fedora\\grubx64.efi"), bytes.fromhex(A.GRUB_CC))
cc = S.rewrite(raw9, replace=rep9)
show("A9 shim -> Fedora-signed grubx64-cc.efi (2.12-83, --disable-tpm-string-pcr: no PCR 8) -> kernel + forged PCR 8",
     A.appraise_ima_off(vfy, "fc45-generic", cc + b"".join(A.forged_grub_chain(body, pcr4=False, pcr9=False)), body))

print("\n## CONTROLS")
log_bytes, ima_bytes, pcrs, pbody = S.protected_boot()
show("P1 protected boot built like the prover's harness (S.protected_boot), honest IMA",
     S.appraise(vfy, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=S.protected_runtime(pbody)))
show("P2 same boot, IMA never extended PCR 10, fabricated list (nothing else forged)",
     A.appraise_ima_off(vfy, "fc45-generic", log_bytes, pbody))
for vm in ("fc45-generic", "fc45-uki", "tgos-dev-protected", "tgos-dev-general"):
    if not (A.VEC / vm / "eventlog.bin").exists():
        print(f"--- G {vm}: not captured")
        continue
    rt = A._tgos_runtime(vm)
    show(f"G genuine {vm} (genuine log, IMA list, PCRs; runtime.txt)",
         S.appraise(vfy, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=rt))
