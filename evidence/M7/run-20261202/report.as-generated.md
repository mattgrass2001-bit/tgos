# TGOS bench report - vm:bench-fc45

Bench tgos-bench/1; started 2026-12-02T19:40:57-06:00, finished 2026-12-02T20:35:19-06:00.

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
| Mode backend |  |
| Modes measured | protected, general |

## Boot reliability

Each boot: one-shot selection of the mode (GRUB `next_entry`), reboot (first boot of each mode a cold power cycle when enabled), wait for SSH, `systemctl is-system-running --wait`, check the measured mode marker, scan the serial console and the kernel log.

| Mode | Boots | Reached SSH | Correct mode | State running | Clean | Wall time reboot->SSH (s) | systemd kernel (s) | initrd (s) | userspace (s) |
|---|---|---|---|---|---|---|---|---|---|
| general | 5 | 5/5 (100%) | 5/5 | 5/5 | 5/5 | 14.8 ± 0.2 (n=4, CV 1.3%) | 0.80 ± 0.02 (n=5, CV 1.9%) | 2.45 ± 0.05 (n=5, CV 2.1%) | 4.06 ± 0.04 (n=5, CV 0.9%) |
| protected | 5 | 5/5 (100%) | 0/5 | 5/5 | 0/5 | 14.9 ± 0.1 (n=4, CV 0.9%) | 0.79 ± 0.03 (n=5, CV 3.8%) | 2.95 ± 1.17 (n=5, CV 39.8%) | 8.41 ± 9.67 (n=5, CV 114.9%) |

Findings:

- cycle 1 protected (cold): wrong mode (general) (serial log: `serial/boot-000-protected-cold.log`)
- cycle 2 protected: wrong mode (general) (serial log: `serial/boot-002-protected.log`)
- cycle 3 protected: wrong mode (general) (serial log: `serial/boot-004-protected.log`)
- cycle 4 protected: wrong mode (general) (serial log: `serial/boot-006-protected.log`)
- cycle 5 protected: wrong mode (general) (serial log: `serial/boot-008-protected.log`)

### Memory after boot (idle, after settling)

One sample per boot (8 boots: boot-reliability and perf boots), taken 30.0 s after the system reached `running`. Delta = protected relative to general.

| Metric (MiB) | general | protected | delta | p |
|---|---|---|---|---|
| MemAvailable | 3,311.7 ± 6.0 (n=8, CV 0.2%) | n/a | n/a | n/a |
| MemFree | 3,253.8 ± 18.4 (n=8, CV 0.6%) | n/a | n/a | n/a |
| Slab | 78.2 ± 0.6 (n=8, CV 0.7%) | n/a | n/a | n/a |
| SUnreclaim | 60.6 ± 0.6 (n=8, CV 0.9%) | n/a | n/a | n/a |
| PageTables | 2.7 ± 0.0 (n=8, CV 0.8%) | n/a | n/a | n/a |
| KernelStack | 2.5 ± 0.0 (n=8, CV 0.9%) | n/a | n/a | n/a |
| Percpu | 1.9 ± 0.0 (n=8, CV 0.3%) | n/a | n/a | n/a |
| VmallocUsed | 26.0 ± 0.0 (n=8, CV 0.1%) | n/a | n/a | n/a |
| IOMMU-related slab caches | 0.00 ± 0.00 (n=8, CV n/a%) | n/a | | |

## Security overhead: protected vs general

Each run is a fresh boot (modes interleaved). Delta = protected relative to general; cost > 0 means protected is worse. Welch's t-test p-value; a delta smaller than the run-to-run CV or p >= 0.05 is reported as no significant difference.

| Test | Unit | general | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| cpu.stressng_matrixprod | ops/s | 12,428.3 ± 29.1 (n=3, CV 0.2%) | 12,419.2 ± 43.9 (n=3, CV 0.4%) | -0.07% | 0.07% | 0.783 | no significant difference |
| cpu.sysbench_prime | events/s | 6,300.8 ± 13.4 (n=3, CV 0.2%) | 6,299.6 ± 10.3 (n=3, CV 0.2%) | -0.02% | 0.02% | 0.914 | no significant difference |
| cpu.7zip_rating | MIPS | 36,709.3 ± 165.8 (n=3, CV 0.5%) | 36,764.3 ± 145.0 (n=3, CV 0.4%) | 0.15% | -0.15% | 0.688 | no significant difference |
| mem.sysbench_write_bw | MiB/s | 53,616.5 ± 282.2 (n=3, CV 0.5%) | 53,757.1 ± 178.5 (n=3, CV 0.3%) | 0.26% | -0.26% | 0.513 | no significant difference |
| sys.getppid_syscall | ops/s | 26,469,370.3 ± 77,793.7 (n=3, CV 0.3%) | 26,073,543.7 ± 569,836.1 (n=3, CV 2.2%) | -1.50% | 1.50% | 0.352 | no significant difference |
| sys.pipe_pingpong | ops/s | 472,924.7 ± 17,123.7 (n=3, CV 3.6%) | 501,162.0 ± 20,003.6 (n=3, CV 4.0%) | 5.97% | -5.97% | 0.139 | no significant difference |
| sys.stressng_switch | ops/s | 330,284.0 ± 9,634.7 (n=3, CV 2.9%) | 354,743.4 ± 32,138.1 (n=3, CV 9.1%) | 7.41% | -7.41% | 0.317 | no significant difference |
| sys.stressng_fork | ops/s | 15,114.9 ± 192.0 (n=3, CV 1.3%) | 15,116.5 ± 166.2 (n=3, CV 1.1%) | 0.01% | -0.01% | 0.992 | no significant difference |
| sys.stressng_mmap | ops/s | 54.6 ± 3.5 (n=3, CV 6.5%) | 44.8 ± 6.8 (n=3, CV 15.1%) | -18.00% | 18.00% | 0.111 | no significant difference |
| io.randread_4k_qd32 | IOPS | n/a | n/a | n/a | n/a | n/a | n/a |
| io.randwrite_4k_qd32 | IOPS | n/a | n/a | n/a | n/a | n/a | n/a |
| io.seqread_1m_qd8 | MiB/s | n/a | n/a | n/a | n/a | n/a | n/a |
| io.seqwrite_1m_qd8 | MiB/s | n/a | n/a | n/a | n/a | n/a | n/a |
| net.tcp_tx_virtio | Mbit/s | 4,263.1 ± 25.7 (n=3, CV 0.6%) | 3,704.0 ± 950.5 (n=3, CV 25.7%) | -13.12% | 13.12% | 0.415 | no significant difference |
| net.tcp_rx_virtio | Mbit/s | 7,342.4 ± 149.8 (n=3, CV 2.0%) | 7,586.2 ± 434.8 (n=3, CV 5.7%) | 3.32% | -3.32% | 0.439 | no significant difference |

### Attribution: protected vs `diag-protected-lazy` (lab diagnostic entry, one parameter changed)

Same boot entry as Protected Gaming Mode except the change named in `diag-protected-lazy`; delta = protected relative to `diag-protected-lazy` = the cost of that one parameter.

| Test | Unit | diag-protected-lazy | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| cpu.stressng_matrixprod | ops/s | 12,421.2 ± 13.2 (n=3, CV 0.1%) | 12,419.2 ± 43.9 (n=3, CV 0.4%) | -0.02% | 0.02% | 0.946 | no significant difference |
| cpu.sysbench_prime | events/s | 6,300.6 ± 1.7 (n=3, CV 0.0%) | 6,299.6 ± 10.3 (n=3, CV 0.2%) | -0.01% | 0.01% | 0.890 | no significant difference |
| cpu.7zip_rating | MIPS | 36,877.3 ± 88.8 (n=3, CV 0.2%) | 36,764.3 ± 145.0 (n=3, CV 0.4%) | -0.31% | 0.31% | 0.326 | no significant difference |
| mem.sysbench_write_bw | MiB/s | 53,849.0 ± 78.9 (n=3, CV 0.1%) | 53,757.1 ± 178.5 (n=3, CV 0.3%) | -0.17% | 0.17% | 0.479 | no significant difference |
| sys.getppid_syscall | ops/s | 26,336,757.3 ± 147,078.0 (n=3, CV 0.6%) | 26,073,543.7 ± 569,836.1 (n=3, CV 2.2%) | -1.00% | 1.00% | 0.511 | no significant difference |
| sys.pipe_pingpong | ops/s | 506,926.0 ± 29,024.9 (n=3, CV 5.7%) | 501,162.0 ± 20,003.6 (n=3, CV 4.0%) | -1.14% | 1.14% | 0.793 | no significant difference |
| sys.stressng_switch | ops/s | 346,168.8 ± 16,068.7 (n=3, CV 4.6%) | 354,743.4 ± 32,138.1 (n=3, CV 9.1%) | 2.48% | -2.48% | 0.708 | no significant difference |
| sys.stressng_fork | ops/s | 15,427.5 ± 189.6 (n=3, CV 1.2%) | 15,116.5 ± 166.2 (n=3, CV 1.1%) | -2.02% | 2.02% | 0.101 | no significant difference |
| sys.stressng_mmap | ops/s | 48.4 ± 9.8 (n=3, CV 20.2%) | 44.8 ± 6.8 (n=3, CV 15.1%) | -7.57% | 7.57% | 0.625 | no significant difference |
| net.tcp_tx_virtio | Mbit/s | 4,160.7 ± 4.5 (n=3, CV 0.1%) | 3,704.0 ± 950.5 (n=3, CV 25.7%) | -10.98% | 10.98% | 0.493 | no significant difference |
| net.tcp_rx_virtio | Mbit/s | 7,512.9 ± 194.2 (n=3, CV 2.6%) | 7,586.2 ± 434.8 (n=3, CV 5.7%) | 0.98% | -0.98% | 0.808 | no significant difference |

## Security enforcement and what it affects

Non-destructive probes run in each mode (bench/guest/secprobe.py).

| Probe | general | protected | Affects |
|---|---|---|---|
| open /dev/mem (root) | blocked (EPERM) | blocked (EPERM) | legacy hardware/firmware tools, memory-dump cheats |
| kexec_load() unload request (root) | blocked (EACCES) | blocked (EACCES) | kexec-based fast reboot / kdump; replacing the running kernel without a new measurement |
| kexec_file_load() unload request (root) | allowed | allowed | kdump, kexec reboot (systemctl kexec) |
| iopl(3) raw port I/O (root) | blocked (EPERM) | blocked (EPERM) | raw port-I/O utilities (fan/RGB/sensor tools) |
| open /sys/kernel/debug/sched/verbose for writing (root) | blocked (EPERM) | blocked (EPERM) | debugfs-based GPU/kernel tuning tools |
| hibernation available (/sys/power/disk) | blocked (EPERM) | blocked (EPERM) | suspend-to-disk |
| read MSR 0x10 via /dev/cpu/0/msr (root) | allowed | allowed | undervolt/overclock tools (they need MSR writes) |
| modprobe ntsync + /dev/ntsync | allowed | allowed | Wine/Proton NT synchronization performance |
| finit_module() of signature-stripped dummy.ko (root) | blocked (EKEYREJECTED) | blocked (EKEYREJECTED) | DKMS / self-built / locally MOK-signed modules (e.g. NVIDIA from RPM Fusion, out-of-tree controller drivers) |
| process_vm_readv of a sibling with PR_SET_PTRACER exception (Wine's model) (user) | allowed | allowed | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling with PR_SET_PTRACER exception (Wine's model) (user) | allowed | allowed | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| process_vm_readv of a sibling without exception (user) | blocked (EPERM) | blocked (EPERM) | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling without exception (user) | blocked (EPERM) | blocked (EPERM) | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| read kernel log as user (dmesg) | blocked (EPERM) | blocked (EPERM) | user troubleshooting (GPU resets, USB errors) |
| kernel addresses visible in /proc/kallsyms (user) | blocked (EPERM) | blocked (EPERM) | (information hardening only) |
| perf stat of own process (user) | allowed | allowed | per-process profilers |
| perf stat -a system-wide (user) | blocked (EACCES) | blocked (EACCES) | system-wide profilers as non-root (e.g. perf top) |
| unprivileged user namespace (unshare -Ur) | allowed | allowed | Steam pressure-vessel / Proton containers, Flatpak, bubblewrap |

- `tgos status` in general: verdict **not_met**, failing ['K-3', 'K-4', 'IO-1']
- `tgos status` in protected: verdict **not_met**, failing ['K-3', 'K-4', 'IO-1']

## Graphics driver functionality

**general** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.2.8 (LLVM 23.1.5) (API 1.4.354)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.2.8
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1597
- glmark2 (800x600 off-screen, software): OK score 2238

**protected** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.2.8 (LLVM 23.1.5) (API 1.4.354)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.2.8
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1624
- glmark2 (800x600 off-screen, software): OK score 2285

## Direct3D -> Vulkan (Wine)

A test passes only if the read-back pixels prove the draw executed (red inside the triangle, blue outside).

**general**: wine-11.21 (Staging); RPMs: mesa-vulkan-drivers 26.2.8-1.fc45, mingw64-gcc 16.2.1-3.fc45, mingw64-vkd3d 1.19-2.fc45, vulkan-loader 1.4.350.0-2.fc45, wine-core 11.21-1.fc45, wine-dxvk 2.7.1-7.fc45, wine-dxvk-d3d10 2.7.1-7.fc45, wine-dxvk-d3d9 2.7.1-7.fc45, wine-dxvk-dxgi 2.7.1-7.fc45

| Config / test | Result | Implementation (from its own log) | Adapter |
|---|---|---|---|
| system/d3d9_tri | pass | dxvk=2.7.1, d3d=DXVK 2.7.1 | AMD Radeon RX 6700 XT |
| system/d3d10_tri | pass | dxvk=2.7.1, d3d=DXVK 2.7.1 | llvmpipe (LLVM 23.1.5, 256 bits) |
| system/d3d11_tri | pass | dxvk=2.7.1, d3d=DXVK 2.7.1 | llvmpipe (LLVM 23.1.5, 256 bits) |
| system/d3d12_tri | fail | dxvk=2.7.1, d3d12=wine builtin (vkd3d) | None |
| wine_dxgi/d3d12_tri | pass | d3d12=wine builtin (vkd3d) | NVIDIA GeForce GTX 470 |
| vkd3d_proton/d3d12_tri | pass | dxvk=2.7.1, vkd3d_proton=3.1.0 (build 4522cc1a8b1347f), d3d12=vkd3d-proton 3.1.0 (build 4522cc1a8b1347f) | llvmpipe (LLVM 23.1.5, 256 bits) |
| xproc_mem (Read/WriteProcessMemory on a child) | pass | stage done, win32 error 0 | |

**protected**: wine-11.21 (Staging); RPMs: mesa-vulkan-drivers 26.2.8-1.fc45, mingw64-gcc 16.2.1-3.fc45, mingw64-vkd3d 1.19-2.fc45, vulkan-loader 1.4.350.0-2.fc45, wine-core 11.21-1.fc45, wine-dxvk 2.7.1-7.fc45, wine-dxvk-d3d10 2.7.1-7.fc45, wine-dxvk-d3d9 2.7.1-7.fc45, wine-dxvk-dxgi 2.7.1-7.fc45

| Config / test | Result | Implementation (from its own log) | Adapter |
|---|---|---|---|
| system/d3d9_tri | pass | dxvk=2.7.1, d3d=DXVK 2.7.1 | AMD Radeon RX 6700 XT |
| system/d3d10_tri | pass | dxvk=2.7.1, d3d=DXVK 2.7.1 | llvmpipe (LLVM 23.1.5, 256 bits) |
| system/d3d11_tri | pass | dxvk=2.7.1, d3d=DXVK 2.7.1 | llvmpipe (LLVM 23.1.5, 256 bits) |
| system/d3d12_tri | fail | dxvk=2.7.1, d3d12=wine builtin (vkd3d) | None |
| wine_dxgi/d3d12_tri | pass | d3d12=wine builtin (vkd3d) | NVIDIA GeForce GTX 470 |
| vkd3d_proton/d3d12_tri | pass | dxvk=2.7.1, vkd3d_proton=3.1.0 (build 4522cc1a8b1347f), d3d12=vkd3d-proton 3.1.0 (build 4522cc1a8b1347f) | llvmpipe (LLVM 23.1.5, 256 bits) |
| xproc_mem (Read/WriteProcessMemory on a child) | pass | stage done, win32 error 0 | |

## Gaming latency (frame pacing, scheduler wake-up)

| Mode | Capture | frames | mean ms | p50 | p95 | p99 | p99.9 | max | stdev | stutters >2x median | within 1 ms of target |
|---|---|---|---|---|---|---|---|---|---|---|---|
| general | vulkan_uncapped (run 1) | 19204 | 1.04 | 1.02 | 1.33 | 1.60 | 3.23 | 4.76 | 0.20 | 75 |  |
| general | vulkan_capped_60 (run 1) | 1200 | 16.67 | 16.65 | 17.56 | 17.82 | 18.24 | 18.40 | 0.49 | 0 | 91.6% |
| general | d3d11_dxvk_uncapped (run 1) | 2995 | 2.56 | 2.50 | 2.98 | 3.56 | 5.56 | 8.85 | 0.31 | 8 |  |
| general | vulkan_uncapped (run 2) | 19139 | 1.04 | 1.03 | 1.33 | 1.59 | 3.04 | 4.97 | 0.20 | 85 |  |
| general | vulkan_capped_60 (run 2) | 1199 | 16.67 | 16.64 | 17.72 | 18.00 | 18.05 | 18.32 | 0.55 | 0 | 88.2% |
| general | d3d11_dxvk_uncapped (run 2) | 2995 | 2.54 | 2.50 | 2.96 | 3.46 | 5.44 | 6.29 | 0.27 | 5 |  |
| general | vulkan_uncapped (run 3) | 19329 | 1.03 | 1.02 | 1.30 | 1.51 | 2.68 | 5.34 | 0.18 | 38 |  |
| general | vulkan_capped_60 (run 3) | 1199 | 16.67 | 16.65 | 17.72 | 18.00 | 18.10 | 18.15 | 0.55 | 0 | 88.2% |
| general | d3d11_dxvk_uncapped (run 3) | 2995 | 2.52 | 2.48 | 2.93 | 3.42 | 4.54 | 6.83 | 0.26 | 3 |  |
| protected | vulkan_uncapped (run 1) | 19547 | 1.02 | 1.01 | 1.29 | 1.48 | 1.81 | 5.18 | 0.16 | 12 |  |
| protected | vulkan_capped_60 (run 1) | 1200 | 16.67 | 16.65 | 17.70 | 18.01 | 18.06 | 18.13 | 0.55 | 0 | 88.3% |
| protected | d3d11_dxvk_uncapped (run 1) | 2995 | 2.50 | 2.46 | 2.91 | 3.30 | 4.04 | 5.17 | 0.24 | 1 |  |
| protected | vulkan_uncapped (run 2) | 19409 | 1.03 | 1.02 | 1.31 | 1.51 | 1.88 | 4.08 | 0.17 | 15 |  |
| protected | vulkan_capped_60 (run 2) | 1199 | 16.67 | 16.65 | 17.74 | 17.98 | 18.03 | 18.05 | 0.55 | 0 | 87.3% |
| protected | d3d11_dxvk_uncapped (run 2) | 2995 | 2.50 | 2.48 | 2.88 | 3.19 | 3.66 | 3.71 | 0.20 | 0 |  |
| protected | vulkan_uncapped (run 3) | 19243 | 1.04 | 1.03 | 1.31 | 1.48 | 1.80 | 4.22 | 0.16 | 14 |  |
| protected | vulkan_capped_60 (run 3) | 1199 | 16.67 | 16.65 | 17.73 | 17.95 | 18.03 | 18.08 | 0.56 | 0 | 87.5% |
| protected | d3d11_dxvk_uncapped (run 3) | 2995 | 2.53 | 2.49 | 2.96 | 3.40 | 4.42 | 4.90 | 0.24 | 0 |  |

Across runs (mean ± sd of the per-run statistic):

| Capture | metric | general | protected | delta |
|---|---|---|---|---|
| d3d11_dxvk_uncapped | mean_ms | 2.537 ± 0.019 (n=3, CV 0.8%) | 2.511 ± 0.019 (n=3, CV 0.8%) | -1.00% (p 0.181) |
| d3d11_dxvk_uncapped | p99_ms | 3.481 ± 0.068 (n=3, CV 2.0%) | 3.294 ± 0.106 (n=3, CV 3.2%) | -5.37% (p 0.072) |
| vulkan_capped_60 | mean_ms | 16.667 ± 0.001 (n=3, CV 0.0%) | 16.667 ± 0.001 (n=3, CV 0.0%) | 0.00% (p 0.649) |
| vulkan_capped_60 | p99_ms | 17.942 ± 0.102 (n=3, CV 0.6%) | 17.984 ± 0.029 (n=3, CV 0.2%) | 0.23% (p 0.559) |
| vulkan_uncapped | mean_ms | 1.040 ± 0.006 (n=3, CV 0.5%) | 1.031 ± 0.008 (n=3, CV 0.8%) | -0.90% (p 0.182) |
| vulkan_uncapped | p99_ms | 1.567 ± 0.048 (n=3, CV 3.1%) | 1.492 ± 0.013 (n=3, CV 0.9%) | -4.83% (p 0.104) |

| Mode | cyclictest avg us | p99 us | p99.9 us | max us |
|---|---|---|---|---|
| general | 55.5 | 123 | 164 | 681 |
| protected | 42.2 | 97 | 138 | 423 |

## OS stability soak

| Mode | Duration | Result | stress-ng rc | verify failures | same boot | kernel-log findings | journal errors |
|---|---|---|---|---|---|---|---|
| general | 600 s | PASS | 0 | 0 | True | none | 0 |
| protected | 600 s | PASS | 0 | 0 | True | none | 0 |

## Update reliability (bootc)

`bench/update_reliability.sh --dry-run` on the target: rc 3, status **not_applicable** - target is not a booted bootc/ostree system (ostree_booted=False, bootc rc=127); nothing to cycle

