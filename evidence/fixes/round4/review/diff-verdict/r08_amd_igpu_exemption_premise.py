"""R08 (pre-existing, round-2 policy-8; found while checking the round-4 PM-2 false-fail risk on AMD APUs):
IO-1's AMD-APU-iGPU identity exemption rests on a kernel behaviour that Linux v7.3.5 does not have.

checks.RuntimeState.amd_apu_igpu_identity_groups() says the AMD IOMMU driver "forces" the APU iGPU into an identity
domain via quirks_force_identity_mapping(). In v7.3.5 (src/linux-v7.3.5_drivers_iommu_amd_iommu.c, fetched from
git.kernel.org, see src/fetch.log) there is no such function: amd_iommu_def_domain_type() returns IDENTITY only for
PASID-capable devices (pdev_pasid_supported), and iommu_init_device() records the PASID capability only
`if ((iommu_default_passthrough() || !amd_iommu_force_isolation) && ...)`. With TGOS's own measured
amd_iommu=force_isolation + iommu.passthrough=0 the iGPU stays translated; the identity domain only appears where
force_isolation is ABSENT - exactly the lines on which the exemption then turns it into an IO-1 PASS.
(Consequence checked here: no PM-2 false fail on AMD APUs for TGOS protected lines - they carry force_isolation.)
"""
from __future__ import annotations

import re

import dv_common as D
from dv_common import cs

SRC = D.REPO / "evidence/fixes/round4/review/diff-verdict/src/linux-v7.3.5_drivers_iommu_amd_iommu.c"
text = SRC.read_text()
lines = text.splitlines()
print(f"quirks_force_identity_mapping in v7.3.5 amd/iommu.c: {'present' if 'quirks_force_identity_mapping' in text else 'ABSENT'}")
for pat in (r"if \(\(iommu_default_passthrough\(\) \|\| !amd_iommu_force_isolation\)", r"static int amd_iommu_def_domain_type"):
    i = next(n for n, l in enumerate(lines) if re.search(pat, l))
    span = lines[i:i + (3 if "force_isolation" in pat else 26)]
    print(f"--- v7.3.5 drivers/iommu/amd/iommu.c:{i + 1}\n" + "\n".join(span))

IGPU = {"group": "13", "type": "identity", "devices": [{"address": "0000:c4:00.0", "vendor": "0x1002", "device": "0x15bf",
        "class": "0x030000", "bridge": "0000:00:08.1", "bridge_vendor": "0x1022", "driver": "amdgpu", "iommu": "ivhd0",
        "removable": "fixed"}]}
RT = dict(cpu_vendor="AuthenticAMD", iommu_groups=14, iommu_domain_types=["DMA"] * 13 + ["identity"],
          iommu_group_devices=[IGPU], cpu_flags=["smep", "smap", "umip"])
general = [a for a in cs.without("tgos.mode") if a != "amd_iommu=force_isolation"]
for tag, argv in (("any distribution / unmarked line WITHOUT amd_iommu=force_isolation (iGPU identity = kernel default)",
                   cs.STOCK_ARGV + general),):
    for mode in ("local", "remote"):
        _, c, v = cs.appraise(argv, mode, **RT)
        print(f"\n[{tag}; {mode}] verdict={v['state']} failing={v['failing']}")
        print(f"  IO-1: {c['IO-1'].status} {c['IO-1'].detail[-330:]}")
