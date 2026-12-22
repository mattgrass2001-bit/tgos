"""K-13's reading of the two posture words the lab VM measured (case I), outside the VM: the build's own posture.parse() and
judge(p, rawio_locked=True), as K-13 calls it when the deployment word that follows names no unpinned reason. Run on the lab
host from `git archive c49ddf4f src/tgos` with `PYTHONPATH=src python3 k13-judge-offline.py` (not -I, which ignores PYTHONPATH)."""
from tgos.policy import posture

WORDS = {
    "I1 (emulated IOMMU)": "tgos-posture:v1;lockdown=integrity;lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm;"
                           "sig_enforce=Y;kexec_load_disabled=1;iommus=1;groups=DMA:6;no_group=none",
    "I2 (no IOMMU)": "tgos-posture:v1;lockdown=integrity;lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm;"
                     "sig_enforce=Y;kexec_load_disabled=1;iommus=0;groups=none;no_group=?",
}
for label, word in WORDS.items():
    print(label, "->", posture.judge(posture.parse(word), True))
