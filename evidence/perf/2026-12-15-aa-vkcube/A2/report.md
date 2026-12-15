# aa-vkcube / A2: frame times

**PHYSICAL**. A real machine.

- Scene: vkcube, spinning cube, 1280x720 window, immediate present, MangoHud limiter 240 fps; no monitor connected
- Design: 6 of 6 requested runs usable, 30 s each after 5 s; shader cache: inherit
- Memory cap: systemd-run --user --scope (MemoryMax, MemorySwapMax=0), limit read back (8589934592 bytes)
- Frame limiter set by the harness: 240 fps
- Declared settings: monitor=none-connected, window=1280x720

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 6 | 240.00 | 0.00 | 0.0 | 240.00 | 240.01 |
| fps_1pct_low | 6 | 232.05 | 2.33 | 1.0 | 229.87 | 235.21 |
| fps_0_1pct_low | 6 | 227.76 | 2.14 | 0.9 | 225.21 | 230.76 |
| p99_ms | 6 | 4.31 | 0.04 | 1.0 | 4.25 | 4.35 |
| max_ms | 6 | 4.49 | 0.05 | 1.2 | 4.44 | 4.58 |
| hitch_events_per_min | 6 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 6 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 6 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 6 | 0.06 | 0.01 | 14.6 | 0.05 | 0.07 |
| gpu_load_mean | 6 | 7.66 | 0.13 | 1.6 | 7.53 | 7.80 |
| cpu_load_mean | 6 | 6.98 | 2.07 | 29.6 | 5.47 | 10.70 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 7199 | 240.0 | 231.1 | 0 | 0.00 | - |  |
| 2 | 7199 | 240.0 | 234.7 | 0 | 0.00 | - |  |
| 3 | 7199 | 240.0 | 230.1 | 0 | 0.00 | - |  |
| 4 | 7199 | 240.0 | 235.2 | 0 | 0.00 | - |  |
| 5 | 7199 | 240.0 | 231.4 | 0 | 0.00 | - |  |
| 6 | 7199 | 240.0 | 229.9 | 0 | 0.00 | - |  |

## Setup (recorded by the harness)

- os: TGOS (Bazzite-based)
- os_image_version: 45.20261125-tgos.0.1.7
- kernel_release: 7.3.5-ogc3.1.fc45.x86_64
- cmdline: lockdown=integrity intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe tgos.mode=protected rhgb quiet
- cmdline_sha256: 0f5926d6ac11
- tgos_mode: protected
- cpu_model: Intel(R) Core(TM) Ultra 7 270K Plus
- cpu_threads: 24
- cpu_governor: performance
- cpu_scaling_driver: intel_pstate
- cpu_epp: default
- gpus: ['8086:7d67 i915', '1002:7550 amdgpu']
- mem_total_kib: 32296612
- ambient_memory_limit_bytes: None
- power_profile: tuned:throughput-performance-bazzite
- on_battery: None
- virtualization: none

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
