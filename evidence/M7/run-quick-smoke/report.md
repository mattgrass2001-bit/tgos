# TGOS bench report - vm:bench-fc45

Bench tgos-bench/1; started 2026-12-02T19:10:15-06:00, finished 2026-12-02T19:33:42-06:00.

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
| general | 1 | 1/1 (100%) | 1/1 | 1/1 | 1/1 | 26.9 (n=1) | 0.90 (n=1) | 2.69 (n=1) | 7.02 (n=1) |
| protected | 1 | 1/1 (100%) | 1/1 | 1/1 | 1/1 | 22.6 (n=1) | 0.86 (n=1) | 2.83 (n=1) | 5.77 (n=1) |

No boot failures, wrong-mode boots or error signatures.

### Memory after boot (idle, after settling)

One sample per boot (4 boots: boot-reliability and perf boots), taken 10.0 s after the system reached `running`. Delta = protected relative to general.

| Metric (MiB) | general | protected | delta | p |
|---|---|---|---|---|
| MemAvailable | 3,307.1 ± 0.8 (n=2, CV 0.0%) | 3,294.3 ± 4.9 (n=2, CV 0.1%) | -0.39% | 0.161 |
| MemFree | 3,312.9 ± 6.7 (n=2, CV 0.2%) | 3,304.9 ± 5.6 (n=2, CV 0.2%) | -0.24% | 0.325 |
| Slab | 78.3 ± 0.1 (n=2, CV 0.1%) | 78.7 ± 0.4 (n=2, CV 0.6%) | 0.52% | 0.414 |
| SUnreclaim | 60.9 ± 0.1 (n=2, CV 0.2%) | 61.3 ± 0.4 (n=2, CV 0.7%) | 0.63% | 0.429 |
| PageTables | 2.9 ± 0.0 (n=2, CV 0.3%) | 2.8 ± 0.0 (n=2, CV 0.3%) | -0.82% | 0.106 |
| KernelStack | 2.5 ± 0.0 (n=2, CV 0.4%) | 2.5 ± 0.0 (n=2, CV 0.0%) | 0.94% | 0.205 |
| Percpu | 1.9 ± 0.0 (n=2, CV 0.0%) | 1.9 ± 0.0 (n=2, CV 0.6%) | -0.41% | 0.500 |
| VmallocUsed | 26.2 ± 0.0 (n=2, CV 0.1%) | 26.3 ± 0.0 (n=2, CV 0.0%) | 0.10% | 0.234 |
| IOMMU-related slab caches | 0.00 ± 0.00 (n=2, CV n/a%) | 0.46 ± 0.04 (n=2, CV 8.5%) | | |

## Security overhead: protected vs general

Each run is a fresh boot (modes interleaved). Delta = protected relative to general; cost > 0 means protected is worse. Welch's t-test p-value; a delta smaller than the run-to-run CV or p >= 0.05 is reported as no significant difference.

| Test | Unit | general | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| cpu.stressng_matrixprod | ops/s | 12,197.9 (n=1) | 8,422.2 (n=1) | -30.95% | 30.95% | n/a | no significant difference |
| cpu.sysbench_prime | events/s | 6,265.8 (n=1) | 6,251.7 (n=1) | -0.22% | 0.22% | n/a | no significant difference |
| cpu.7zip_rating | MIPS | 35,868.0 (n=1) | 35,364.0 (n=1) | -1.41% | 1.41% | n/a | no significant difference |
| mem.sysbench_write_bw | MiB/s | 53,032.6 (n=1) | 52,934.4 (n=1) | -0.19% | 0.19% | n/a | no significant difference |
| sys.getppid_syscall | ops/s | 885.0 (n=1) | 408.0 (n=1) | -53.90% | 53.90% | n/a | no significant difference |
| sys.pipe_pingpong | ops/s | 452,907.0 (n=1) | 460,627.0 (n=1) | 1.70% | -1.70% | n/a | no significant difference |
| sys.stressng_switch | ops/s | 356,315.4 (n=1) | 357,148.4 (n=1) | 0.23% | -0.23% | n/a | no significant difference |
| sys.stressng_fork | ops/s | 15,030.1 (n=1) | 14,633.1 (n=1) | -2.64% | 2.64% | n/a | no significant difference |
| sys.stressng_mmap | ops/s | 62.0 (n=1) | 43.6 (n=1) | -29.58% | 29.58% | n/a | no significant difference |
| io.randread_4k_qd32 | IOPS | 15,735.1 (n=1) | 8,608.1 (n=1) | -45.29% | 45.29% | n/a | no significant difference |
| io.randwrite_4k_qd32 | IOPS | 7,173.3 (n=1) | 3,893.5 (n=1) | -45.72% | 45.72% | n/a | no significant difference |
| io.seqread_1m_qd8 | MiB/s | 2,449.9 (n=1) | 238.8 (n=1) | -90.25% | 90.25% | n/a | no significant difference |
| io.seqwrite_1m_qd8 | MiB/s | 9.3 (n=1) | 17.9 (n=1) | 92.47% | -92.47% | n/a | no significant difference |
| net.tcp_tx_virtio | Mbit/s | 4,070.3 (n=1) | 447.7 (n=1) | -89.00% | 89.00% | n/a | no significant difference |
| net.tcp_rx_virtio | Mbit/s | 7,811.7 (n=1) | 2,800.7 (n=1) | -64.15% | 64.15% | n/a | no significant difference |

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
- vkmark (800x600, software): OK score 1611
- glmark2 (800x600 off-screen, software): OK score 2253

**protected** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.2.8 (LLVM 23.1.5) (API 1.4.354)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.2.8
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1570
- glmark2 (800x600 off-screen, software): OK score 2266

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
| general | vulkan_uncapped | 7838 | 1.02 | 1.01 | 1.29 | 1.52 | 2.13 | 5.30 | 0.18 | 11 |  |
| general | vulkan_capped_60 | 451 | 17.73 | 16.65 | 17.83 | 60.23 | 130.76 | 142.79 | 9.64 | 7 | 86.5% |
| general | d3d11_dxvk_uncapped | 2995 | 2.58 | 2.52 | 3.15 | 3.76 | 5.06 | 5.38 | 0.33 | 4 |  |
| protected | vulkan_uncapped | 7802 | 1.02 | 1.01 | 1.29 | 1.50 | 2.31 | 3.77 | 0.17 | 9 |  |
| protected | vulkan_capped_60 | 480 | 16.67 | 16.65 | 17.69 | 18.03 | 18.08 | 18.08 | 0.53 | 0 | 89.2% |
| protected | d3d11_dxvk_uncapped | 2995 | 2.55 | 2.50 | 3.08 | 3.58 | 4.92 | 5.95 | 0.29 | 3 |  |

| Mode | cyclictest avg us | p99 us | p99.9 us | max us |
|---|---|---|---|---|
| general | 54.0 | 134 | 277 | 4,138 |
| protected | 51.2 | 150 | 381 | 1,500 |

## OS stability soak

| Mode | Duration | Result | stress-ng rc | verify failures | same boot | kernel-log findings | journal errors |
|---|---|---|---|---|---|---|---|
| general | 30 s | PASS | 0 | 0 | True | none | 1352 |
| protected | 30 s | PASS | 0 | 0 | True | none | 1346 |

## Update reliability (bootc)

`bench/update_reliability.sh --dry-run` on the target: rc 3, status **not_applicable** - target is not a booted bootc/ostree system (ostree_booted=False, bootc rc=127); nothing to cycle


