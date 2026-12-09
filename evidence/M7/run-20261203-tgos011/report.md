# TGOS bench report - vm:tgos-iso

Bench tgos-bench/1; started 2026-12-03T22:40:57-06:00, finished 2026-12-03T23:41:40-06:00.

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
| Modes measured | protected, general |

## Boot reliability

Each boot: one-shot selection of the mode (GRUB `next_entry`), reboot (first boot of each mode a cold power cycle when enabled), wait for SSH, `systemctl is-system-running --wait`, check the measured mode marker, scan the serial console and the kernel log.

| Mode | Boots | Reached SSH | Correct mode | State running | Clean | Wall time reboot->SSH (s) | systemd kernel (s) | initrd (s) | userspace (s) |
|---|---|---|---|---|---|---|---|---|---|
| general | 5 | 5/5 (100%) | 5/5 | 5/5 | 5/5 | 20.8 ± 0.7 (n=4, CV 3.3%) | 0.76 ± 0.18 (n=5, CV 23.8%) | 2.47 ± 0.21 (n=5, CV 8.3%) | 6.47 ± 1.52 (n=5, CV 23.6%) |
| protected | 5 | 5/5 (100%) | 5/5 | 5/5 | 5/5 | 22.6 ± 2.8 (n=4, CV 12.2%) | 0.91 ± 0.17 (n=5, CV 19.0%) | 2.46 ± 0.04 (n=5, CV 1.6%) | 8.17 ± 0.64 (n=5, CV 7.8%) |

Boot time, protected relative to general (correct-mode boots only; Welch's t-test):

| Phase | delta | p | verdict |
|---|---|---|---|
| reboot -> SSH (warm) | 8.78% | 0.280 | no significant difference |
| kernel | 19.59% | 0.220 | no significant difference |
| initrd | -0.58% | 0.885 | no significant difference |
| userspace | 26.36% | 0.066 | no significant difference |

No boot failures, wrong-mode boots or error signatures.

### Memory after boot (idle, after settling)

One sample per boot (16 boots: boot-reliability and perf boots), taken 30.0 s after the system reached `running`. Delta = protected relative to general.

| Metric (MiB) | general | protected | delta | p |
|---|---|---|---|---|
| MemAvailable | 5,149.1 ± 3.3 (n=8, CV 0.1%) | 5,151.4 ± 4.3 (n=8, CV 0.1%) | 0.05% | 0.243 |
| MemFree | 4,564.0 ± 14.4 (n=8, CV 0.3%) | 4,564.0 ± 13.2 (n=8, CV 0.3%) | -0.00% | 0.997 |
| Slab | 153.3 ± 1.2 (n=8, CV 0.8%) | 153.2 ± 1.0 (n=8, CV 0.7%) | -0.09% | 0.803 |
| SUnreclaim | 90.6 ± 1.2 (n=8, CV 1.3%) | 90.3 ± 1.0 (n=8, CV 1.1%) | -0.34% | 0.595 |
| PageTables | 6.0 ± 0.1 (n=8, CV 1.1%) | 6.0 ± 0.0 (n=8, CV 0.8%) | -0.43% | 0.391 |
| KernelStack | 3.7 ± 0.0 (n=8, CV 0.8%) | 3.7 ± 0.0 (n=8, CV 0.6%) | -0.08% | 0.833 |
| Percpu | 2.5 ± 0.0 (n=8, CV 0.4%) | 2.5 ± 0.0 (n=8, CV 1.1%) | 0.78% | 0.108 |
| VmallocUsed | 37.9 ± 0.0 (n=8, CV 0.1%) | 37.9 ± 0.0 (n=8, CV 0.1%) | -0.13% | 0.008 |
| IOMMU-related slab caches | 0.00 ± 0.00 (n=8, CV n/a%) | 0.26 ± 0.02 (n=8, CV 6.1%) | | |

## Security overhead: protected vs general

Each run is a fresh boot (modes interleaved), and a run counts only if the measured `tgos.mode=` marker of that boot equals the requested mode. Delta = protected relative to general; cost > 0 means protected is worse. Welch's t-test p-value; a delta smaller than the run-to-run CV or p >= 0.05 is reported as no significant difference.

| Test | Unit | general | protected | delta | cost | p | verdict |
|---|---|---|---|---|---|---|---|
| cpu.stressng_matrixprod | ops/s | 12,021.8 ± 59.2 (n=3, CV 0.5%) | 11,960.4 ± 408.7 (n=3, CV 3.4%) | -0.51% | 0.51% | 0.820 | no significant difference |
| cpu.sysbench_prime | events/s | 6,567.9 ± 254.3 (n=3, CV 3.9%) | 6,585.2 ± 229.0 (n=3, CV 3.5%) | 0.26% | -0.26% | 0.935 | no significant difference |
| cpu.7zip_rating | MIPS | 28,527.3 ± 1,446.9 (n=3, CV 5.1%) | 28,417.7 ± 5,961.3 (n=3, CV 21.0%) | -0.38% | 0.38% | 0.978 | no significant difference |
| mem.sysbench_write_bw | MiB/s | 51,333.5 ± 1,847.2 (n=3, CV 3.6%) | 51,407.2 ± 2,714.5 (n=3, CV 5.3%) | 0.14% | -0.14% | 0.971 | no significant difference |
| sys.getppid_syscall | ops/s | 15,945,735.0 ± 842,455.0 (n=3, CV 5.3%) | 24,942,960.7 ± 720,051.0 (n=3, CV 2.9%) | 56.42% | -56.42% | 0.000 | protected faster/better |
| sys.pipe_pingpong | ops/s | 437,264.3 ± 45,800.6 (n=3, CV 10.5%) | 436,845.3 ± 7,720.3 (n=3, CV 1.8%) | -0.10% | 0.10% | 0.989 | no significant difference |
| sys.stressng_switch | ops/s | 387,765.0 ± 42,796.8 (n=3, CV 11.0%) | 265,653.2 ± 22,334.1 (n=3, CV 8.4%) | -31.49% | 31.49% | 0.022 | protected slower/worse |
| sys.stressng_fork | ops/s | 11,846.2 ± 1,569.0 (n=3, CV 13.2%) | 12,406.5 ± 1,889.8 (n=3, CV 15.2%) | 4.73% | -4.73% | 0.714 | no significant difference |
| sys.stressng_mmap | ops/s | 45.6 ± 1.1 (n=3, CV 2.3%) | 43.5 ± 4.7 (n=3, CV 10.9%) | -4.67% | 4.67% | 0.520 | no significant difference |
| io.randread_4k_qd32 | IOPS | 117,800.4 ± 44,066.9 (n=3, CV 37.4%) | 6,969.5 ± 1,565.8 (n=3, CV 22.5%) | -94.08% | 94.08% | 0.049 | protected slower/worse |
| io.randwrite_4k_qd32 | IOPS | 30,433.6 ± 14,485.1 (n=3, CV 47.6%) | 5,732.3 ± 1,520.3 (n=3, CV 26.5%) | -81.16% | 81.16% | 0.096 | no significant difference |
| io.seqread_1m_qd8 | MiB/s | 428.7 ± 15.7 (n=3, CV 3.7%) | 58.3 ± 13.3 (n=3, CV 22.9%) | -86.40% | 86.40% | 0.000 | protected slower/worse |
| io.seqwrite_1m_qd8 | MiB/s | 167.0 ± 22.7 (n=3, CV 13.6%) | 85.3 ± 67.5 (n=3, CV 79.2%) | -48.91% | 48.91% | 0.162 | no significant difference |
| net.tcp_tx_virtio | Mbit/s | 3,607.2 ± 334.7 (n=3, CV 9.3%) | 420.4 ± 8.3 (n=3, CV 2.0%) | -88.34% | 88.34% | 0.004 | protected slower/worse |
| net.tcp_rx_virtio | Mbit/s | 5,785.6 ± 665.8 (n=3, CV 11.5%) | 2,352.9 ± 127.5 (n=3, CV 5.4%) | -59.33% | 59.33% | 0.010 | protected slower/worse |

## Security enforcement and what it affects

Non-destructive probes run in each mode (bench/guest/secprobe.py).

| Probe | general | protected | Affects |
|---|---|---|---|
| open /dev/mem (root) | allowed | blocked (EPERM) | legacy hardware/firmware tools, memory-dump cheats |
| kexec_load() unload request (root) | blocked (EACCES) | blocked (EPERM) | kexec-based fast reboot / kdump; replacing the running kernel without a new measurement |
| kexec_file_load() unload request (root) | allowed | blocked (EPERM) | kdump, kexec reboot (systemctl kexec) |
| iopl(3) raw port I/O (root) | allowed | blocked (EPERM) | raw port-I/O utilities (fan/RGB/sensor tools) |
| open /sys/kernel/debug/sched/verbose for writing (root) | allowed | blocked (EPERM) | debugfs-based GPU/kernel tuning tools |
| hibernation available (/sys/power/disk) | allowed | blocked (EPERM) | suspend-to-disk |
| read MSR 0x10 via /dev/cpu/0/msr (root) | allowed | blocked (EPERM) | undervolt/overclock tools (they need MSR writes) |
| modprobe ntsync + /dev/ntsync | allowed | allowed | Wine/Proton NT synchronization performance |
| finit_module() of signature-stripped dummy.ko (root) | blocked (EKEYREJECTED) | blocked (EKEYREJECTED) | DKMS / self-built / locally MOK-signed modules (e.g. NVIDIA from RPM Fusion, out-of-tree controller drivers) |
| process_vm_readv of a sibling with PR_SET_PTRACER exception (Wine's model) (user) | allowed | allowed | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling with PR_SET_PTRACER exception (Wine's model) (user) | allowed | allowed | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| process_vm_readv of a sibling without exception (user) | allowed | blocked (EPERM) | Wine/Proton: wineserver serves Read/WriteProcessMemory this way; debuggers, overlays, mod loaders, trainers |
| PTRACE_ATTACH to a sibling without exception (user) | allowed | blocked (EPERM) | debuggers (gdb -p, winedbg), crash reporters, Wine fallback path |
| read kernel log as user (dmesg) | blocked (EPERM) | blocked (EPERM) | user troubleshooting (GPU resets, USB errors) |
| kernel addresses visible in /proc/kallsyms (user) | blocked (EPERM) | blocked (EPERM) | (information hardening only) |
| perf stat of own process (user) | allowed | allowed | per-process profilers |
| perf stat -a system-wide (user) | blocked (EACCES) | blocked (EACCES) | system-wide profilers as non-root (e.g. perf top) |
| unprivileged user namespace (unshare -Ur) | allowed | allowed | Steam pressure-vessel / Proton containers, Flatpak, bubblewrap |

- `tgos status` in general: verdict **not_met**, failing ['K-3', 'K-4', 'IO-1']

## Graphics driver functionality

**general** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.3.1 (LLVM 23.1.5) (API 1.4.363)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.3.1
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1628
- glmark2 (800x600 off-screen, software): OK score 2271

**protected** - SOFTWARE RENDERING (lavapipe/llvmpipe): functional check only, scores are not GPU performance

- Vulkan: OK - llvmpipe (LLVM 23.1.5, 256 bits) / llvmpipe Mesa 26.3.1 (LLVM 23.1.5) (API 1.4.363)
- GLX: OK - llvmpipe (LLVM 23.1.5, 256 bits), 4.6 (Core Profile) Mesa 26.3.1
- EGL: OK - GBM: eglInitialize failed, Wayland: eglInitialize failed, X11: eglInitialize failed, Surfaceless: llvmpipe (LLVM 23.1.5, 256 bits), Device: ?, Platform Device: llvmpipe (LLVM 23.1.5, 256 bits)
- vkmark (800x600, software): OK score 1318
- glmark2 (800x600 off-screen, software): OK score 2055

## Direct3D -> Vulkan (Wine)

A test passes only if the read-back pixels prove the draw executed (red inside the triangle, blue outside).

**general**: wine-11.22 (Staging); RPMs: mesa-vulkan-drivers 26.3.1-2.fc45, mingw64-gcc 16.2.1-3.fc45, mingw64-vkd3d 1.19-2.fc45, vulkan-loader 1.4.350.0-2.fc45, wine-core 11.22-1.fc45, wine-dxvk 2.7.1-7.fc45, wine-dxvk-d3d10 2.7.1-7.fc45, wine-dxvk-d3d8 2.7.1-7.fc45, wine-dxvk-d3d9 2.7.1-7.fc45, wine-dxvk-dxgi 2.7.1-7.fc45

| Config / test | Result | Implementation (from its own log) | Adapter |
|---|---|---|---|
| system/d3d9_tri | pass | d3d=WineD3D (OpenGL) | NVIDIA GeForce GTX 470 |
| system/d3d10_tri | pass | d3d=WineD3D (OpenGL) | NVIDIA GeForce GTX 470 |
| system/d3d11_tri | pass | d3d=WineD3D (OpenGL) | NVIDIA GeForce GTX 470 |
| system/d3d12_tri | pass | d3d12=wine builtin (vkd3d) | NVIDIA GeForce GTX 470 |
| wine_dxgi/d3d12_tri | pass | d3d12=wine builtin (vkd3d) | NVIDIA GeForce GTX 470 |
| vkd3d_proton/d3d12_tri | pass | vkd3d_proton=3.1.0 (build 4522cc1a8b1347f), d3d12=vkd3d-proton 3.1.0 (build 4522cc1a8b1347f) | NVIDIA GeForce GTX 470 |
| xproc_mem (Read/WriteProcessMemory on a child) | pass | stage done, win32 error 0 | |

**protected**: wine-11.22 (Staging); RPMs: mesa-vulkan-drivers 26.3.1-2.fc45, mingw64-gcc 16.2.1-3.fc45, mingw64-vkd3d 1.19-2.fc45, vulkan-loader 1.4.350.0-2.fc45, wine-core 11.22-1.fc45, wine-dxvk 2.7.1-7.fc45, wine-dxvk-d3d10 2.7.1-7.fc45, wine-dxvk-d3d8 2.7.1-7.fc45, wine-dxvk-d3d9 2.7.1-7.fc45, wine-dxvk-dxgi 2.7.1-7.fc45

| Config / test | Result | Implementation (from its own log) | Adapter |
|---|---|---|---|
| system/d3d9_tri | pass | d3d=WineD3D (OpenGL) | NVIDIA GeForce GTX 470 |
| system/d3d10_tri | pass | d3d=WineD3D (OpenGL) | NVIDIA GeForce GTX 470 |
| system/d3d11_tri | pass | d3d=WineD3D (OpenGL) | NVIDIA GeForce GTX 470 |
| system/d3d12_tri | pass | d3d12=wine builtin (vkd3d) | NVIDIA GeForce GTX 470 |
| wine_dxgi/d3d12_tri | pass | d3d12=wine builtin (vkd3d) | NVIDIA GeForce GTX 470 |
| vkd3d_proton/d3d12_tri | pass | vkd3d_proton=3.1.0 (build 4522cc1a8b1347f), d3d12=vkd3d-proton 3.1.0 (build 4522cc1a8b1347f) | NVIDIA GeForce GTX 470 |
| xproc_mem (Read/WriteProcessMemory on a child) | pass | stage done, win32 error 0 | |

## Gaming latency (frame pacing, scheduler wake-up)

| Mode | Capture | frames | mean ms | p50 | p95 | p99 | p99.9 | max | stdev | stutters >2x median | within 1 ms of target |
|---|---|---|---|---|---|---|---|---|---|---|---|
| general | vulkan_uncapped (run 1) | 18165 | 1.10 | 1.08 | 1.44 | 1.71 | 2.65 | 4.04 | 0.21 | 46 |  |
| general | vulkan_capped_60 (run 1) | 1199 | 16.67 | 16.67 | 16.78 | 16.91 | 17.17 | 17.30 | 0.08 | 0 | 100.0% |
| general | d3d11_dxvk_uncapped (run 1) | 2995 | 2.38 | 2.36 | 2.83 | 3.31 | 4.49 | 5.43 | 0.30 | 3 |  |
| general | vulkan_uncapped (run 2) | 17868 | 1.12 | 1.10 | 1.48 | 1.72 | 3.29 | 4.27 | 0.22 | 49 |  |
| general | vulkan_capped_60 (run 2) | 1199 | 16.67 | 16.67 | 16.77 | 16.98 | 17.30 | 17.40 | 0.09 | 0 | 100.0% |
| general | d3d11_dxvk_uncapped (run 2) | 2995 | 2.45 | 2.42 | 2.90 | 3.65 | 6.55 | 8.31 | 0.37 | 11 |  |
| general | vulkan_uncapped (run 3) | 18013 | 1.11 | 1.09 | 1.45 | 1.70 | 3.42 | 4.45 | 0.22 | 55 |  |
| general | vulkan_capped_60 (run 3) | 1199 | 16.67 | 16.67 | 16.81 | 17.05 | 17.85 | 21.32 | 0.17 | 0 | 99.8% |
| general | d3d11_dxvk_uncapped (run 3) | 2995 | 2.37 | 2.34 | 2.82 | 3.72 | 5.70 | 7.49 | 0.36 | 10 |  |
| protected | vulkan_uncapped (run 1) | 15669 | 1.28 | 1.16 | 2.16 | 2.69 | 3.65 | 5.86 | 0.42 | 519 |  |
| protected | vulkan_capped_60 (run 1) | 1199 | 16.67 | 16.67 | 16.77 | 17.07 | 19.60 | 20.59 | 0.28 | 0 | 99.0% |
| protected | d3d11_dxvk_uncapped (run 1) | 2995 | 2.54 | 2.38 | 3.56 | 4.14 | 6.56 | 9.42 | 0.52 | 7 |  |
| protected | vulkan_uncapped (run 2) | 15571 | 1.28 | 1.16 | 2.13 | 2.83 | 4.51 | 21.99 | 0.51 | 513 |  |
| protected | vulkan_capped_60 (run 2) | 1199 | 16.67 | 16.67 | 16.74 | 16.84 | 17.82 | 18.02 | 0.12 | 0 | 99.5% |
| protected | d3d11_dxvk_uncapped (run 2) | 2995 | 2.37 | 2.36 | 2.81 | 3.20 | 5.11 | 5.95 | 0.29 | 4 |  |
| protected | vulkan_uncapped (run 3) | 16308 | 1.23 | 1.05 | 1.42 | 1.84 | 62.62 | 100.86 | 3.04 | 108 |  |
| protected | vulkan_capped_60 (run 3) | 1199 | 16.67 | 16.67 | 16.81 | 17.04 | 17.65 | 17.96 | 0.13 | 0 | 99.8% |
| protected | d3d11_dxvk_uncapped (run 3) | 2995 | 2.38 | 2.38 | 2.82 | 3.34 | 4.87 | 5.23 | 0.29 | 4 |  |

Across runs (mean ± sd of the per-run statistic):

| Capture | metric | general | protected | delta |
|---|---|---|---|---|
| d3d11_dxvk_uncapped | mean_ms | 2.400 ± 0.044 (n=3, CV 1.8%) | 2.430 ± 0.093 (n=3, CV 3.8%) | 1.28% (p 0.641) |
| d3d11_dxvk_uncapped | p99_ms | 3.560 ± 0.216 (n=3, CV 6.1%) | 3.561 ± 0.504 (n=3, CV 14.1%) | 0.03% (p 0.998) |
| vulkan_capped_60 | mean_ms | 16.668 ± 0.003 (n=3, CV 0.0%) | 16.667 ± 0.000 (n=3, CV 0.0%) | -0.01% (p 0.667) |
| vulkan_capped_60 | p99_ms | 16.981 ± 0.071 (n=3, CV 0.4%) | 16.981 ± 0.125 (n=3, CV 0.7%) | 0.00% (p 0.997) |
| vulkan_uncapped | mean_ms | 1.110 ± 0.009 (n=3, CV 0.8%) | 1.262 ± 0.031 (n=3, CV 2.5%) | 13.69% (p 0.010) |
| vulkan_uncapped | p99_ms | 1.710 ± 0.011 (n=3, CV 0.6%) | 2.452 ± 0.536 (n=3, CV 21.8%) | 43.40% (p 0.138) |

| Mode | cyclictest avg us | p99 us | p99.9 us | max us |
|---|---|---|---|---|
| general | 44.5 | 343 | 1,399 | 9,820 |
| protected | n/a | n/a | n/a | n/a |

## OS stability soak

| Mode | Duration | Result | stress-ng rc | verify failures | same boot | kernel-log findings | journal errors |
|---|---|---|---|---|---|---|---|
| general | 600 s | PASS | 0 | 0 | True | none | 0 |
| protected | 600 s | PASS | 0 | 0 | True | none | 0 |

## Update reliability (bootc)

`bench/update_reliability.sh --dry-run` on the target: rc 0, status **dry_run** - state checks passed; no changes made

