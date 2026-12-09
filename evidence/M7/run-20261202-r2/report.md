# TGOS bench report - vm:bench-fc45

Bench tgos-bench/1; started 2026-12-02T23:14:47-06:00, finished 2026-12-03T00:27:13-06:00.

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

Each boot: one-shot selection of the mode (GRUB `next_entry`), reboot (first boot of each mode a cold power cycle when enabled), wait for SSH, `systemctl is-system-running --wait`, check the measured mode marker, scan the serial console and the kernel log.

| Mode | Boots | Reached SSH | Correct mode | State running | Clean | Wall time reboot->SSH (s) | systemd kernel (s) | initrd (s) | userspace (s) |
|---|---|---|---|---|---|---|---|---|---|
| general | 5 | 5/5 (100%) | 5/5 | 5/5 | 5/5 | 15.7 ± 1.5 (n=4, CV 9.5%) | 0.80 ± 0.02 (n=5, CV 2.2%) | 2.44 ± 0.04 (n=5, CV 1.7%) | 4.07 ± 0.64 (n=5, CV 15.7%) |
| protected | 5 | 5/5 (100%) | 5/5 | 5/5 | 5/5 | 16.6 ± 3.4 (n=4, CV 20.5%) | 0.82 ± 0.02 (n=5, CV 2.3%) | 2.55 ± 0.17 (n=5, CV 6.5%) | 5.49 ± 2.55 (n=5, CV 46.5%) |

No boot failures, wrong-mode boots or error signatures.

### Memory after boot (idle, after settling)

One sample per boot (19 boots: boot-reliability and perf boots), taken 30.0 s after the system reached `running`. Delta = protected relative to general.

| Metric (MiB) | general | protected | delta | p |
|---|---|---|---|---|
| MemAvailable | 3,311.1 ± 5.9 (n=8, CV 0.2%) | 3,311.1 ± 5.8 (n=8, CV 0.2%) | -0.00% | 0.995 |
| MemFree | 3,147.5 ± 17.5 (n=8, CV 0.6%) | 3,151.9 ± 17.1 (n=8, CV 0.5%) | 0.14% | 0.619 |
| Slab | 78.6 ± 0.7 (n=8, CV 0.9%) | 78.8 ± 0.5 (n=8, CV 0.7%) | 0.31% | 0.439 |
| SUnreclaim | 60.7 ± 0.7 (n=8, CV 1.1%) | 60.9 ± 0.5 (n=8, CV 0.8%) | 0.38% | 0.441 |
| PageTables | 2.7 ± 0.0 (n=8, CV 0.7%) | 2.7 ± 0.0 (n=8, CV 0.7%) | -0.23% | 0.502 |
| KernelStack | 2.5 ± 0.0 (n=8, CV 0.7%) | 2.5 ± 0.0 (n=8, CV 0.7%) | -0.47% | 0.179 |
| Percpu | 1.9 ± 0.0 (n=8, CV 1.2%) | 1.9 ± 0.0 (n=8, CV 0.4%) | 1.14% | 0.028 |
| VmallocUsed | 26.0 ± 0.0 (n=8, CV 0.1%) | 26.0 ± 0.0 (n=8, CV 0.1%) | -0.05% | 0.161 |
| IOMMU-related slab caches | 0.00 ± 0.00 (n=8, CV n/a%) | 0.44 ± 0.03 (n=8, CV 5.8%) | | |

## Security overhead: protected vs general

Each run is a fresh boot (modes interleaved), and a run counts only if the measured `tgos.mode=` marker of that boot equals the requested mode. Delta = protected relative to general; cost > 0 means protected is worse. Welch's t-test p-value; a delta smaller than the run-to-run CV or p >= 0.05 is reported as no significant difference.

| Test | Unit | general | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| cpu.stressng_matrixprod | ops/s | 12,407.4 ± 2.3 (n=3, CV 0.0%) | 12,411.6 ± 3.5 (n=3, CV 0.0%) | 0.03% | -0.03% | 0.161 | no significant difference |
| cpu.sysbench_prime | events/s | 6,289.7 ± 6.6 (n=3, CV 0.1%) | 6,293.1 ± 10.6 (n=3, CV 0.2%) | 0.05% | -0.05% | 0.665 | no significant difference |
| cpu.7zip_rating | MIPS | 36,192.0 ± 317.5 (n=3, CV 0.9%) | 36,079.3 ± 773.9 (n=3, CV 2.1%) | -0.31% | 0.31% | 0.832 | no significant difference |
| mem.sysbench_write_bw | MiB/s | 52,788.6 ± 1,147.1 (n=3, CV 2.2%) | 53,394.6 ± 262.2 (n=3, CV 0.5%) | 1.15% | -1.15% | 0.459 | no significant difference |
| sys.getppid_syscall | ops/s | 26,495,298.3 ± 94,724.7 (n=3, CV 0.4%) | 26,386,484.0 ± 97,406.2 (n=3, CV 0.4%) | -0.41% | 0.41% | 0.238 | no significant difference |
| sys.pipe_pingpong | ops/s | 483,837.7 ± 41,415.1 (n=3, CV 8.6%) | 467,769.7 ± 12,810.8 (n=3, CV 2.7%) | -3.32% | 3.32% | 0.577 | no significant difference |
| sys.stressng_switch | ops/s | 345,522.4 ± 8,368.5 (n=3, CV 2.4%) | 351,298.5 ± 23,769.8 (n=3, CV 6.8%) | 1.67% | -1.67% | 0.723 | no significant difference |
| sys.stressng_fork | ops/s | 15,053.0 ± 35.0 (n=3, CV 0.2%) | 14,851.8 ± 275.7 (n=3, CV 1.9%) | -1.34% | 1.34% | 0.333 | no significant difference |
| sys.stressng_mmap | ops/s | 54.4 ± 7.2 (n=3, CV 13.3%) | 41.4 ± 5.5 (n=3, CV 13.3%) | -23.88% | 23.88% | 0.073 | no significant difference |
| io.randread_4k_qd32 | IOPS | 77,088.1 ± 126,135.4 (n=3, CV 163.6%) | 5,677.1 ± 4,743.1 (n=3, CV 83.5%) | -92.64% | 92.64% | 0.430 | no significant difference |
| io.randwrite_4k_qd32 | IOPS | 5,740.1 ± 3,669.6 (n=3, CV 63.9%) | 3,002.5 ± 2,318.6 (n=3, CV 77.2%) | -47.69% | 47.69% | 0.346 | no significant difference |
| io.seqread_1m_qd8 | MiB/s | 829.2 ± 864.6 (n=3, CV 104.3%) | 59.6 ± 42.4 (n=3, CV 71.2%) | -92.81% | 92.81% | 0.263 | no significant difference |
| io.seqwrite_1m_qd8 | MiB/s | 126.3 ± 109.4 (n=3, CV 86.6%) | 104.3 ± 47.2 (n=3, CV 45.3%) | -17.42% | 17.42% | 0.772 | no significant difference |
| net.tcp_tx_virtio | Mbit/s | 4,221.9 ± 53.5 (n=3, CV 1.3%) | 477.2 ± 29.3 (n=3, CV 6.1%) | -88.70% | 88.70% | 0.000 | protected slower/worse |
| net.tcp_rx_virtio | Mbit/s | 7,426.3 ± 389.5 (n=3, CV 5.2%) | 2,922.5 ± 131.5 (n=3, CV 4.5%) | -60.65% | 60.65% | 0.001 | protected slower/worse |

### Attribution: protected vs `diag-protected-lazy` (lab diagnostic entry, one parameter changed)

Same boot entry as Protected Gaming Mode except the change named in `diag-protected-lazy`; delta = protected relative to `diag-protected-lazy` = the cost of that one parameter.

| Test | Unit | diag-protected-lazy | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| cpu.stressng_matrixprod | ops/s | 12,402.8 ± 5.4 (n=3, CV 0.0%) | 12,411.6 ± 3.5 (n=3, CV 0.0%) | 0.07% | -0.07% | 0.087 | no significant difference |
| cpu.sysbench_prime | events/s | 6,289.4 ± 7.2 (n=3, CV 0.1%) | 6,293.1 ± 10.6 (n=3, CV 0.2%) | 0.06% | -0.06% | 0.649 | no significant difference |
| cpu.7zip_rating | MIPS | 36,468.3 ± 265.9 (n=3, CV 0.7%) | 36,079.3 ± 773.9 (n=3, CV 2.1%) | -1.07% | 1.07% | 0.482 | no significant difference |
| mem.sysbench_write_bw | MiB/s | 53,459.4 ± 29.8 (n=3, CV 0.1%) | 53,394.6 ± 262.2 (n=3, CV 0.5%) | -0.12% | 0.12% | 0.711 | no significant difference |
| sys.getppid_syscall | ops/s | 26,375,871.7 ± 211,244.5 (n=3, CV 0.8%) | 26,386,484.0 ± 97,406.2 (n=3, CV 0.4%) | 0.04% | -0.04% | 0.942 | no significant difference |
| sys.pipe_pingpong | ops/s | 479,490.7 ± 14,975.0 (n=3, CV 3.1%) | 467,769.7 ± 12,810.8 (n=3, CV 2.7%) | -2.44% | 2.44% | 0.362 | no significant difference |
| sys.stressng_switch | ops/s | 338,349.8 ± 10,692.8 (n=3, CV 3.2%) | 351,298.5 ± 23,769.8 (n=3, CV 6.8%) | 3.83% | -3.83% | 0.457 | no significant difference |
| sys.stressng_fork | ops/s | 15,150.9 ± 125.4 (n=3, CV 0.8%) | 14,851.8 ± 275.7 (n=3, CV 1.9%) | -1.97% | 1.97% | 0.192 | no significant difference |
| sys.stressng_mmap | ops/s | 44.5 ± 3.8 (n=3, CV 8.6%) | 41.4 ± 5.5 (n=3, CV 13.3%) | -6.91% | 6.91% | 0.476 | no significant difference |
| io.randread_4k_qd32 | IOPS | 8,130.0 ± 165.5 (n=3, CV 2.0%) | 5,677.1 ± 4,743.1 (n=3, CV 83.5%) | -30.17% | 30.17% | 0.465 | no significant difference |
| io.randwrite_4k_qd32 | IOPS | 5,260.3 ± 519.8 (n=3, CV 9.9%) | 3,002.5 ± 2,318.6 (n=3, CV 77.2%) | -42.92% | 42.92% | 0.230 | no significant difference |
| io.seqread_1m_qd8 | MiB/s | 62.0 ± 54.1 (n=3, CV 87.4%) | 59.6 ± 42.4 (n=3, CV 71.2%) | -3.77% | 3.77% | 0.956 | no significant difference |
| io.seqwrite_1m_qd8 | MiB/s | 144.2 ± 36.3 (n=3, CV 25.2%) | 104.3 ± 47.2 (n=3, CV 45.3%) | -27.71% | 27.71% | 0.314 | no significant difference |
| net.tcp_tx_virtio | Mbit/s | 486.4 ± 5.5 (n=3, CV 1.1%) | 477.2 ± 29.3 (n=3, CV 6.1%) | -1.89% | 1.89% | 0.643 | no significant difference |
| net.tcp_rx_virtio | Mbit/s | 2,913.2 ± 88.3 (n=3, CV 3.0%) | 2,922.5 ± 131.5 (n=3, CV 4.5%) | 0.32% | -0.32% | 0.925 | no significant difference |

## Security enforcement and what it affects

Non-destructive probes run in each mode (bench/guest/secprobe.py).

| Probe | general | protected | Affects |
|---|---|---|---|
| open /dev/mem (root) | blocked (EPERM) | blocked (EPERM) | legacy hardware/firmware tools, memory-dump cheats |
| kexec_load() unload request (root) | blocked (EACCES) | blocked (EPERM) | kexec-based fast reboot / kdump; replacing the running kernel without a new measurement |
| kexec_file_load() unload request (root) | allowed | blocked (EPERM) | kdump, kexec reboot (systemctl kexec) |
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
- `tgos status` in protected: verdict **met**, failing []

## Graphics driver functionality

**general** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.2.8 (LLVM 23.1.5) (API 1.4.354)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.2.8
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1651
- glmark2 (800x600 off-screen, software): OK score 2270

**protected** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.2.8 (LLVM 23.1.5) (API 1.4.354)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.2.8
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1555
- glmark2 (800x600 off-screen, software): OK score 2222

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
| general | vulkan_uncapped (run 1) | 17892 | 1.09 | 1.01 | 1.31 | 1.58 | 3.31 | 327.05 | 3.26 | 67 |  |
| general | vulkan_capped_60 (run 1) | 1199 | 16.67 | 16.65 | 17.76 | 18.01 | 18.12 | 18.26 | 0.56 | 0 | 88.0% |
| general | d3d11_dxvk_uncapped (run 1) | 2995 | 2.62 | 2.55 | 3.19 | 4.02 | 4.97 | 7.29 | 0.35 | 3 |  |
| general | vulkan_uncapped (run 2) | 19385 | 1.03 | 1.01 | 1.29 | 1.59 | 3.21 | 4.14 | 0.20 | 99 |  |
| general | vulkan_capped_60 (run 2) | 1199 | 16.67 | 16.66 | 17.66 | 17.99 | 18.05 | 18.05 | 0.56 | 0 | 87.8% |
| general | d3d11_dxvk_uncapped (run 2) | 2995 | 2.60 | 2.55 | 3.12 | 3.56 | 4.88 | 5.48 | 0.31 | 1 |  |
| general | vulkan_uncapped (run 3) | 18640 | 1.07 | 1.05 | 1.39 | 1.75 | 3.58 | 6.61 | 0.24 | 111 |  |
| general | vulkan_capped_60 (run 3) | 1182 | 16.91 | 16.65 | 17.72 | 17.95 | 82.30 | 213.64 | 6.19 | 3 | 88.6% |
| general | d3d11_dxvk_uncapped (run 3) | 2995 | 2.69 | 2.62 | 3.37 | 4.16 | 4.99 | 5.26 | 0.36 | 1 |  |
| protected | vulkan_uncapped (run 1) | 19329 | 1.03 | 1.01 | 1.28 | 1.54 | 2.47 | 303.03 | 2.18 | 59 |  |
| protected | vulkan_capped_60 (run 1) | 1199 | 16.67 | 16.65 | 17.68 | 17.94 | 18.09 | 18.18 | 0.52 | 0 | 89.2% |
| protected | d3d11_dxvk_uncapped (run 1) | 2995 | 2.56 | 2.51 | 3.07 | 3.66 | 4.67 | 7.11 | 0.29 | 1 |  |
| protected | vulkan_uncapped (run 2) | 19355 | 1.03 | 1.02 | 1.31 | 1.54 | 2.37 | 4.72 | 0.18 | 43 |  |
| protected | vulkan_capped_60 (run 2) | 1146 | 17.43 | 16.65 | 17.70 | 17.99 | 187.74 | 688.93 | 20.71 | 2 | 89.1% |
| protected | d3d11_dxvk_uncapped (run 2) | 2995 | 2.54 | 2.49 | 3.07 | 3.53 | 4.44 | 5.10 | 0.28 | 1 |  |
| protected | vulkan_uncapped (run 3) | 19537 | 1.02 | 1.01 | 1.28 | 1.51 | 2.60 | 4.04 | 0.17 | 37 |  |
| protected | vulkan_capped_60 (run 3) | 1199 | 16.67 | 16.65 | 17.80 | 17.98 | 19.21 | 23.15 | 0.61 | 0 | 88.1% |
| protected | d3d11_dxvk_uncapped (run 3) | 2995 | 2.56 | 2.49 | 3.09 | 3.76 | 5.19 | 5.95 | 0.32 | 5 |  |

Across runs (mean ± sd of the per-run statistic):

| Capture | metric | general | protected | delta |
|---|---|---|---|---|
| d3d11_dxvk_uncapped | mean_ms | 2.638 ± 0.047 (n=3, CV 1.8%) | 2.556 ± 0.012 (n=3, CV 0.5%) | -3.13% (p 0.085) |
| d3d11_dxvk_uncapped | p99_ms | 3.915 ± 0.312 (n=3, CV 8.0%) | 3.648 ± 0.116 (n=3, CV 3.2%) | -6.82% (p 0.274) |
| vulkan_capped_60 | mean_ms | 16.749 ± 0.143 (n=3, CV 0.9%) | 16.922 ± 0.443 (n=3, CV 2.6%) | 1.03% (p 0.576) |
| vulkan_capped_60 | p99_ms | 17.985 ± 0.031 (n=3, CV 0.2%) | 17.971 ± 0.026 (n=3, CV 0.1%) | -0.08% (p 0.571) |
| vulkan_uncapped | mean_ms | 1.064 ± 0.030 (n=3, CV 2.8%) | 1.030 ± 0.006 (n=3, CV 0.6%) | -3.23% (p 0.181) |
| vulkan_uncapped | p99_ms | 1.641 ± 0.092 (n=3, CV 5.6%) | 1.529 ± 0.020 (n=3, CV 1.3%) | -6.85% (p 0.164) |

| Mode | cyclictest avg us | p99 us | p99.9 us | max us |
|---|---|---|---|---|
| general | 79.2 | 153 | 410 | 1,766 |
| protected | 77.0 | 303 | 1,145 | 17,316 |

## OS stability soak

| Mode | Duration | Result | stress-ng rc | verify failures | same boot | kernel-log findings | journal errors |
|---|---|---|---|---|---|---|---|
| general | 600 s | PASS | 0 | 0 | True | none | 0 |
| protected | 600 s | PASS | 0 | 0 | True | none | 0 |

## Update reliability (bootc)

`bench/update_reliability.sh --dry-run` on the target: rc 3, status **not_applicable** - target is not a booted bootc/ostree system (ostree_booted=False, bootc rc=127); nothing to cycle

