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
| general | 5 | 5/5 (100%) | 5/5 | 5/5 | 5/5 | 14.8 ± 0.2 (n=4, CV 1.3%) | 0.79 ± 0.02 (n=5, CV 1.9%) | 2.45 ± 0.05 (n=5, CV 2.1%) | 4.06 ± 0.04 (n=5, CV 0.9%) |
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

Each run is a fresh boot (modes interleaved), and a run counts only if the measured `tgos.mode=` marker of that boot equals the requested mode. Delta = protected relative to general; cost > 0 means protected is worse. Welch's t-test p-value; a delta smaller than the run-to-run CV or p >= 0.05 is reported as no significant difference.

| Test | Unit | general | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| cpu.stressng_matrixprod | ops/s | 12,428.3 ± 29.1 (n=3, CV 0.2%) | n/a | n/a | n/a | n/a | n/a |
| cpu.sysbench_prime | events/s | 6,300.8 ± 13.4 (n=3, CV 0.2%) | n/a | n/a | n/a | n/a | n/a |
| cpu.7zip_rating | MIPS | 36,709.3 ± 165.8 (n=3, CV 0.5%) | n/a | n/a | n/a | n/a | n/a |
| mem.sysbench_write_bw | MiB/s | 53,616.5 ± 282.2 (n=3, CV 0.5%) | n/a | n/a | n/a | n/a | n/a |
| sys.getppid_syscall | ops/s | 26,469,370.3 ± 77,793.7 (n=3, CV 0.3%) | n/a | n/a | n/a | n/a | n/a |
| sys.pipe_pingpong | ops/s | 472,924.7 ± 17,123.7 (n=3, CV 3.6%) | n/a | n/a | n/a | n/a | n/a |
| sys.stressng_switch | ops/s | 330,284.0 ± 9,634.7 (n=3, CV 2.9%) | n/a | n/a | n/a | n/a | n/a |
| sys.stressng_fork | ops/s | 15,114.9 ± 192.0 (n=3, CV 1.3%) | n/a | n/a | n/a | n/a | n/a |
| sys.stressng_mmap | ops/s | 54.6 ± 3.5 (n=3, CV 6.5%) | n/a | n/a | n/a | n/a | n/a |
| io.randread_4k_qd32 | IOPS | n/a | n/a | n/a | n/a | n/a | n/a |
| io.randwrite_4k_qd32 | IOPS | n/a | n/a | n/a | n/a | n/a | n/a |
| io.seqread_1m_qd8 | MiB/s | n/a | n/a | n/a | n/a | n/a | n/a |
| io.seqwrite_1m_qd8 | MiB/s | n/a | n/a | n/a | n/a | n/a | n/a |
| net.tcp_tx_virtio | Mbit/s | 4,263.1 ± 25.7 (n=3, CV 0.6%) | n/a | n/a | n/a | n/a | n/a |
| net.tcp_rx_virtio | Mbit/s | 7,342.4 ± 149.8 (n=3, CV 2.0%) | n/a | n/a | n/a | n/a | n/a |

Runs not counted:

- run 1 protected: EXCLUDED - measured in general mode
- run 1 diag-protected-lazy: EXCLUDED - measured in general mode
- run 2 protected: EXCLUDED - measured in general mode
- run 2 diag-protected-lazy: EXCLUDED - measured in general mode
- run 3 protected: EXCLUDED - measured in general mode
- run 3 diag-protected-lazy: EXCLUDED - measured in general mode

Test failures (no value recorded):

- io.randread_4k_qd32: general run 1: fio: engine libaio not loadable; general run 2: fio: engine libaio not loadable; general run 3: fio: engine libaio not loadable
- io.randwrite_4k_qd32: general run 1: fio: engine libaio not loadable; general run 2: fio: engine libaio not loadable; general run 3: fio: engine libaio not loadable
- io.seqread_1m_qd8: general run 1: fio: engine libaio not loadable; general run 2: fio: engine libaio not loadable; general run 3: fio: engine libaio not loadable
- io.seqwrite_1m_qd8: general run 1: fio: engine libaio not loadable; general run 2: fio: engine libaio not loadable; general run 3: fio: engine libaio not loadable

## Security enforcement and what it affects

Non-destructive probes run in each mode (bench/guest/secprobe.py).

| Probe | general | protected | Affects |
|---|---|---|---|
| open /dev/mem (root) | blocked (EPERM) | n/a | legacy hardware/firmware tools, memory-dump cheats |
| kexec_load() unload request (root) | blocked (EACCES) | n/a | kexec-based fast reboot / kdump; replacing the running kernel without a new measurement |
| kexec_file_load() unload request (root) | allowed | n/a | kdump, kexec reboot (systemctl kexec) |
| iopl(3) raw port I/O (root) | blocked (EPERM) | n/a | raw port-I/O utilities (fan/RGB/sensor tools) |
| open /sys/kernel/debug/sched/verbose for writing (root) | blocked (EPERM) | n/a | debugfs-based GPU/kernel tuning tools |
| hibernation available (/sys/power/disk) | blocked (EPERM) | n/a | suspend-to-disk |
| read MSR 0x10 via /dev/cpu/0/msr (root) | allowed | n/a | undervolt/overclock tools (they need MSR writes) |
| modprobe ntsync + /dev/ntsync | allowed | n/a | Wine/Proton NT synchronization performance |
| finit_module() of signature-stripped dummy.ko (root) | blocked (EKEYREJECTED) | n/a | DKMS / self-built / locally MOK-signed modules (e.g. NVIDIA from RPM Fusion, out-of-tree controller drivers) |
| process_vm_readv of a sibling with PR_SET_PTRACER exception (Wine's model) (user) | allowed | n/a | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling with PR_SET_PTRACER exception (Wine's model) (user) | allowed | n/a | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| process_vm_readv of a sibling without exception (user) | blocked (EPERM) | n/a | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling without exception (user) | blocked (EPERM) | n/a | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| read kernel log as user (dmesg) | blocked (EPERM) | n/a | user troubleshooting (GPU resets, USB errors) |
| kernel addresses visible in /proc/kallsyms (user) | blocked (EPERM) | n/a | (information hardening only) |
| perf stat of own process (user) | allowed | n/a | per-process profilers |
| perf stat -a system-wide (user) | blocked (EACCES) | n/a | system-wide profilers as non-root (e.g. perf top) |
| unprivileged user namespace (unshare -Ur) | allowed | n/a | Steam pressure-vessel / Proton containers, Flatpak, bubblewrap |

- **protected: INVALID - measured in general mode** (the requested boot mode did not take effect); results omitted

- `tgos status` in general: verdict **not_met**, failing ['K-3', 'K-4', 'IO-1']

## Graphics driver functionality

- **protected: INVALID - measured in general mode** (the requested boot mode did not take effect); results omitted

**general** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.2.8 (LLVM 23.1.5) (API 1.4.354)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.2.8
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1597
- glmark2 (800x600 off-screen, software): OK score 2238

## Direct3D -> Vulkan (Wine)

A test passes only if the read-back pixels prove the draw executed (red inside the triangle, blue outside).

- **protected: INVALID - measured in general mode** (the requested boot mode did not take effect); results omitted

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

Across runs (mean ± sd of the per-run statistic):

| Capture | metric | general | protected | delta |
|---|---|---|---|---|
| d3d11_dxvk_uncapped | mean_ms | 2.537 ± 0.019 (n=3, CV 0.8%) | n/a | n/a (p n/a) |
| d3d11_dxvk_uncapped | p99_ms | 3.481 ± 0.068 (n=3, CV 2.0%) | n/a | n/a (p n/a) |
| vulkan_capped_60 | mean_ms | 16.667 ± 0.001 (n=3, CV 0.0%) | n/a | n/a (p n/a) |
| vulkan_capped_60 | p99_ms | 17.942 ± 0.102 (n=3, CV 0.6%) | n/a | n/a (p n/a) |
| vulkan_uncapped | mean_ms | 1.040 ± 0.006 (n=3, CV 0.5%) | n/a | n/a (p n/a) |
| vulkan_uncapped | p99_ms | 1.567 ± 0.048 (n=3, CV 3.1%) | n/a | n/a (p n/a) |

| Mode | cyclictest avg us | p99 us | p99.9 us | max us |
|---|---|---|---|---|
| general | 55.5 | 123 | 164 | 681 |
| protected | n/a | n/a | n/a | n/a |

- **protected: INVALID - measured in general mode** (the requested boot mode did not take effect); results omitted

## OS stability soak

| Mode | Duration | Result | stress-ng rc | verify failures | same boot | kernel-log findings | journal errors |
|---|---|---|---|---|---|---|---|
| general | 600 s | PASS | 0 | 0 | True | none | 0 |

- **protected: INVALID - measured in general mode** (the requested boot mode did not take effect); results omitted

## Update reliability (bootc)

`bench/update_reliability.sh --dry-run` on the target: rc 3, status **not_applicable** - target is not a booted bootc/ostree system (ostree_booted=False, bootc rc=127); nothing to cycle


