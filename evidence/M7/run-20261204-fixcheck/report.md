# TGOS bench report - vm:tgos-iso

Bench tgos-bench/1; started 2026-12-04T08:01:17-06:00, finished 2026-12-04T08:03:53-06:00.

> **VIRTUAL HARDWARE (kvm).** Firmware (OVMF), TPM (swtpm), IOMMU (QEMU intel-iommu, caching mode) and GPU (none: Mesa lavapipe/llvmpipe render on the CPU) are virtual or emulated. Results validate the software paths and the harness; they are **not** performance claims about physical hardware, and emulated-IOMMU overheads are far larger than on real IOMMUs.

## Machine under test

| | |
|---|---|
| Target | vm:tgos-iso (vm) |
| Hardware class | VIRTUAL (systemd-detect-virt: kvm) |
| OS | TGOS 45.20261125-tgos.0.1.1 (Bazzite 45.20261125, Kinoite) |
| Kernel | 7.3.5-ogc3.1.fc45.x86_64 |
| CPU | Intel(R) Core(TM) Ultra 7 270K Plus x 4 vCPU/CPU |
| Memory | 5,841 MiB |
| GPU (PCI display) | 0x1af4:0x1050 (virtio-pci) |
| Secure Boot | 1 |
| Mode backend | backend=tgos-mode |
| Modes measured | protected |

## Boot reliability

not run

## Security enforcement and what it affects

Non-destructive probes run in each mode (bench/guest/secprobe.py).

| Probe | general | protected | Affects |
|---|---|---|---|
| open /dev/mem (root) | n/a | blocked (EPERM) | legacy hardware/firmware tools, memory-dump cheats |
| kexec_load() unload request (root) | n/a | blocked (EPERM) | kexec-based fast reboot / kdump; replacing the running kernel without a new measurement |
| kexec_file_load() unload request (root) | n/a | blocked (EPERM) | kdump, kexec reboot (systemctl kexec) |
| iopl(3) raw port I/O (root) | n/a | blocked (EPERM) | raw port-I/O utilities (fan/RGB/sensor tools) |
| open /sys/kernel/debug/sched/verbose for writing (root) | n/a | blocked (EPERM) | debugfs-based GPU/kernel tuning tools |
| hibernation available (/sys/power/disk) | n/a | blocked (EPERM) | suspend-to-disk |
| read MSR 0x10 via /dev/cpu/0/msr (root) | n/a | blocked (EPERM) | undervolt/overclock tools (they need MSR writes) |
| modprobe ntsync + /dev/ntsync | n/a | allowed | Wine/Proton NT synchronization performance |
| finit_module() of signature-stripped dummy.ko (root) | n/a | blocked (EKEYREJECTED) | DKMS / self-built / locally MOK-signed modules (e.g. NVIDIA from RPM Fusion, out-of-tree controller drivers) |
| process_vm_readv of a sibling with PR_SET_PTRACER exception (Wine's model) (user) | n/a | allowed | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling with PR_SET_PTRACER exception (Wine's model) (user) | n/a | allowed | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| process_vm_readv of a sibling without exception (user) | n/a | blocked (EPERM) | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling without exception (user) | n/a | blocked (EPERM) | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| read kernel log as user (dmesg) | n/a | blocked (EPERM) | user troubleshooting (GPU resets, USB errors) |
| kernel addresses visible in /proc/kallsyms (user) | n/a | blocked (EPERM) | (information hardening only) |
| perf stat of own process (user) | n/a | allowed | per-process profilers |
| perf stat -a system-wide (user) | n/a | blocked (EACCES) | system-wide profilers as non-root (e.g. perf top) |
| unprivileged user namespace (unshare -Ur) | n/a | allowed | Steam pressure-vessel / Proton containers, Flatpak, bubblewrap |

- `tgos status` in protected: verdict **met_on_virtual_tpm**, failing []

## Gaming latency (frame pacing, scheduler wake-up)

| Mode | Capture | frames | mean ms | p50 | p95 | p99 | p99.9 | max | stdev | stutters >2x median | within 1 ms of target |
|---|---|---|---|---|---|---|---|---|---|---|---|
| protected | vulkan_uncapped (run 1) | 7561 | 1.06 | 1.05 | 1.36 | 1.60 | 2.07 | 2.45 | 0.18 | 7 |  |
| protected | vulkan_capped_60 (run 1) | 479 | 16.67 | 16.67 | 16.76 | 16.83 | 16.91 | 16.94 | 0.05 | 0 | 100.0% |
| protected | d3d11_dxvk_uncapped (run 1) | 2995 | 2.32 | 2.32 | 2.74 | 3.15 | 3.86 | 4.14 | 0.27 | 0 |  |
| protected | vulkan_uncapped (run 2) | 7346 | 1.09 | 1.08 | 1.41 | 1.64 | 2.49 | 4.54 | 0.20 | 12 |  |
| protected | vulkan_capped_60 (run 2) | 479 | 16.67 | 16.67 | 16.80 | 16.88 | 17.02 | 17.03 | 0.08 | 0 | 100.0% |
| protected | d3d11_dxvk_uncapped (run 2) | 2995 | 2.32 | 2.32 | 2.73 | 3.14 | 3.77 | 4.51 | 0.26 | 0 |  |
| protected | vulkan_uncapped (run 3) | 7671 | 1.04 | 1.03 | 1.35 | 1.59 | 2.24 | 3.81 | 0.18 | 11 |  |
| protected | vulkan_capped_60 (run 3) | 479 | 16.67 | 16.67 | 16.83 | 16.96 | 17.13 | 17.14 | 0.10 | 0 | 100.0% |
| protected | d3d11_dxvk_uncapped (run 3) | 2995 | 2.31 | 2.31 | 2.73 | 3.21 | 3.58 | 4.40 | 0.27 | 0 |  |

Across runs (mean ± sd of the per-run statistic):

| Capture | metric | general | protected | delta |
|---|---|---|---|---|
| d3d11_dxvk_uncapped | mean_ms | n/a | 2.318 ± 0.005 (n=3, CV 0.2%) | n/a (p n/a) |
| d3d11_dxvk_uncapped | p99_ms | n/a | 3.167 ± 0.038 (n=3, CV 1.2%) | n/a (p n/a) |
| vulkan_capped_60 | mean_ms | n/a | 16.667 ± 0.001 (n=3, CV 0.0%) | n/a (p n/a) |
| vulkan_capped_60 | p99_ms | n/a | 16.889 ± 0.064 (n=3, CV 0.4%) | n/a (p n/a) |
| vulkan_uncapped | mean_ms | n/a | 1.063 ± 0.023 (n=3, CV 2.2%) | n/a (p n/a) |
| vulkan_uncapped | p99_ms | n/a | 1.610 ± 0.028 (n=3, CV 1.8%) | n/a (p n/a) |

| Mode | cyclictest avg us | p99 us | p99.9 us | max us |
|---|---|---|---|---|
| general | n/a | n/a | n/a | n/a |
| protected | 41.2 | 129 | 173 | 3,487 |

- cyclictest in protected: ran a copy of /usr/sbin/cyclictest without its file capabilities (Protected Gaming Mode cannot grant a forced cap_sys_rawio; same copy in both modes)

