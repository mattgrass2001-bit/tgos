"""On AMD-Vi the root complex 00:00.0 and the IOMMU function 00:00.2 commonly have no IOMMU group (IVRS does not cover
them). Every other device is translated, yet K-13 FAILs. These tests assert the current behaviour (they pass = shown).
Run: cd /tmp/e377-review && PYTHONPATH=src:tests python3 -m pytest -q -p no:cacheprovider /tmp/e377-review-out/test_amd_no_group.py
"""
import test_deployment_pin as T
from test_pin_initrd_scripts import PROTECTED_LINE, fake_sys, fake_sysroot, run
from tgos.policy.checks import FAIL


def test_amd_shaped_sysfs_fails_k13(tmp_path):
    sys_ = fake_sys(tmp_path, iommus=1, groups=("DMA\n",) * 3, pci=(False, False, True, True))  # 00.0, 00.2 ungrouped
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sys_=sys_,
                    sysroot=fake_sysroot(tmp_path), keep_posture=True)
    assert rc == 0 and calls[0].endswith(";groups=DMA:3;no_group=2")
    c, _ = T.appraise(words=["enter-initrd", calls[0], T.PIN, "leave-initrd", "sysinit", "ready"])
    print(c["K-13"].detail)
    assert c["K-13"].status == FAIL and "2 PCI device(s) had no IOMMU group" in c["K-13"].detail
