# TGOS bench report - vm:bench-fc45

Bench tgos-bench/1; started 2026-12-03T00:28:14-06:00, finished n/a.

> **VIRTUAL HARDWARE (kvm).** Firmware (OVMF), TPM (swtpm), IOMMU (QEMU intel-iommu, caching mode) and GPU (none: Mesa lavapipe/llvmpipe render on the CPU) are virtual or emulated. Results validate the software paths and the harness; they are **not** performance claims about physical hardware, and emulated-IOMMU overheads are far larger than on real IOMMUs.

## Machine under test

| | |
|---|---|
| Target | vm:bench-fc45 (vm) |
| Hardware class | VIRTUAL (systemd-detect-virt: kvm) |
| OS | Fedora Linux 45 (Cloud Edition) |
| Kernel | 7.2.11-300.fc45.x86_64 |
| CPU | Intel(R) Core(TM) Ultra 7 270K Plus x 4 vCPU/CPU |
| Memory | 3,834 MiB |
| GPU (PCI display) | 0x1af4:0x1050 (virtio-pci) |
| Secure Boot | 1 |
| Mode backend | backend=lab-bls protected_entry=76d2522b4551408c802091096bbc717a-7.2.11-300.fc45.x86_64-tgos-protected.conf general_entry=76d2522b4551408c802091096bbc717a-7.2.11-300.fc45.x86_64.conf |
| Modes measured | protected, general |

## Boot reliability

not run

## Security overhead: protected vs general

Each run is a fresh boot (modes interleaved), and a run counts only if the measured `tgos.mode=` marker of that boot equals the requested mode. Delta = protected relative to general; cost > 0 means protected is worse. Welch's t-test p-value; a delta smaller than the run-to-run CV or p >= 0.05 is reported as no significant difference.

| Test | Unit | general | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| io.randread_4k_qd32 | IOPS | 241,395.8 (n=1) | 8,814.1 (n=1) | -96.35% | 96.35% | n/a | no significant difference |
| io.randwrite_4k_qd32 | IOPS | 190,193.8 (n=1) | 8,563.2 (n=1) | -95.50% | 95.50% | n/a | no significant difference |
| io.seqread_1m_qd8 | MiB/s | 22,126.7 (n=1) | 604.7 (n=1) | -97.27% | 97.27% | n/a | no significant difference |
| io.seqwrite_1m_qd8 | MiB/s | 8,583.8 (n=1) | 1,445.8 (n=1) | -83.16% | 83.16% | n/a | no significant difference |
| net.tcp_tx_virtio | Mbit/s | 4,108.5 (n=1) | 457.1 (n=1) | -88.87% | 88.87% | n/a | no significant difference |
| net.tcp_rx_virtio | Mbit/s | 7,220.1 (n=1) | 2,563.8 (n=1) | -64.49% | 64.49% | n/a | no significant difference |

