# Updates and recovery on test PCs in the cloud (E-450 to E-45x, D-210, D-211, KI-250)

The cases of sections 1, 2 and 11 of [release-criteria-1.0.md](../../docs/release-criteria-1.0.md), tried on 2026-12-22 on a cloud machine without
KVM. The tools are in [lab/cloud](../../lab/cloud/README.md). Two kinds of PC were used:

- **The soft PC (UNIT, with the real programs).** A disk with TGOS installed by the image's own `bootc install`. The real systemd, greenboot,
  bootc, rpm-ostree, ostree, uupd and NetworkManager of the image run on it in namespaces, with this machine's kernel. GRUB is the
  simulation that was compared with the real one in [E-352](../edge-cases-1.0/README.md#the-real-grub). A power cut is a copy of the disk at one moment. There
  is no Secure Boot, TPM, SELinux or desktop; [pc.py](../../lab/cloud/pc.py) lists everything that is not real.
- **The whole PC (VIRTUAL).** QEMU computes every instruction: firmware, Secure Boot, GRUB, TGOS's kernel, the TPM and the desktop.

