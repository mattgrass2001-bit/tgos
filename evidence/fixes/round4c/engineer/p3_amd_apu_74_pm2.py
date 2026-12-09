#!/usr/bin/env python3
"""An honest AMD APU on TGOS's own protected line: IO-1 exempts the iGPU from Linux 7.4 on, PM-2 fails on the very same group.

The hardening result files are the output of the image's unmodified script (p3_amd_apu_hardening.sh): 'translated' for a kernel
<= 7.3, 'igpu-identity' for 7.4 and newer. The REAL Verifier (VIRTUAL TPM) and evaluate() in local mode judge them."""
import copy, json
from pathlib import Path
import h

HERE = Path(__file__).resolve().parent
HARD = {c: json.loads((HERE / f"p3_hardening-{c}.json").read_text()) for c in ("translated", "igpu-identity")}


def dev(addr, vendor, device, cls, driver):
    return {"address": addr, "vendor": vendor, "device": device, "class": cls, "bridge": "0000:00:08.1", "bridge_vendor": "0x1022",
            "driver": driver, "iommu": "ivhd0", "removable": "fixed"}


def facts(body, release, identity):
    """What collectors.collect_runtime() reports on that machine."""
    groups = [{"group": str(i), "type": "identity" if identity and i == 4 else "DMA", "devices": [d]} for i, d in enumerate([
        dev("0000:00:01.0", "0x1022", "0x14ea", "0x060000", None), dev("0000:00:02.0", "0x1022", "0x14ea", "0x060000", None),
        dev("0000:00:08.1", "0x1022", "0x14eb", "0x060400", "pcieport"), dev("0000:01:00.0", "0x144d", "0xa80c", "0x010802", "nvme"),
        dev("0000:c4:00.0", "0x1002", "0x15bf", "0x030000", "amdgpu"), dev("0000:c4:00.1", "0x1002", "0x1640", "0x040300", "snd_hda_intel")])]
    rt = h.P.enforcement_ok(body)
    rec = rt["protected_enforcement"] = copy.deepcopy(rt["protected_enforcement"])
    rec["hardening"] = dict(HARD["igpu-identity" if identity else "translated"], boot_id=rec["boot_id"])
    # Round 4c (D4BP-2): the FIXED image script records identity_groups but exits 0 with result ok, so the Type=oneshot unit
    # stays active for both cases (p3_amd_apu_hardening.txt). The reviewer's copy forced the unit to 'failed' for the identity
    # case, modelling the defect this round removes; with the fixed p3_hardening-igpu-identity.json that override is gone.
    assert rec["hardening"]["result"] == "ok" and rec["hardening"]["identity_groups"] == (["4"] if identity else [])
    rt.update(kernel_release=release, cpu_vendor="AuthenticAMD", virtualization="none", iommu_groups=6, dmar_or_ivrs_present=True,
              iommu_domain_types=[g["type"] for g in groups], iommu_group_devices=groups, cpu_flags=["smep", "smap", "umip"])
    return rt


_, body = h.line()
assert "amd_iommu=force_isolation" in body
for label, release, identity in (("Linux 7.3.5 (TGOS 0.1.1): iGPU translated", "7.3.5-ogc3.1.fc45.x86_64", False),
                                 ("Linux 7.4: the kernel itself identity-maps the iGPU", "7.4.0-ogc1.1.fc45.x86_64", True)):
    v, c = h.show(label, h.remote(runtime=facts(body, release, identity)), ("IO-1", "PM-2", "K-6"))
    print("    IO-1:", ("Exempted" + c["IO-1"]["detail"].split("Exempted", 1)[1][:250]) if "Exempted" in c["IO-1"]["detail"] else c["IO-1"]["detail"][-120:])
    print("    PM-2:", c["PM-2"]["detail"][:420])
    print("    PM-2 remediation:", c["PM-2"]["remediation"][:260])
    # local `tgos status`
    argv = h.cs.STOCK_ARGV + h.cs.PROTECTED
    f = facts(" ".join(argv), release, identity)
    _, lc, lv = h.cs.appraise(argv, "local", **f)
    print(f"    local tgos status: {lv['state']} failing={lv['failing']} IO-1={lc['IO-1'].status} PM-2={lc['PM-2'].status}")
