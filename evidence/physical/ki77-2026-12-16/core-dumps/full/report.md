# crash-vkcube / full: frame times

**PHYSICAL**. A real machine.

- Scene: vkcube 1280x720, immediate present, MangoHud limiter 240 fps, no monitor; a 3 GiB program crashes 12 s after start
- Design: 5 of 5 requested runs usable, 30 s each after 5 s; shader cache: inherit
- Memory cap: systemd-run --user --scope (MemoryMax, MemorySwapMax=0), limit read back (8589934592 bytes)
- Frame limiter set by the harness: 240 fps
- Declared settings: monitor=none-connected, window=1280x720
- Variables set for the game: CRASH=unlimited, CRASH_AFTER=12, CRASH_GIB=3

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 240.00 | 0.01 | 0.0 | 239.99 | 240.01 |
| fps_1pct_low | 5 | 230.64 | 0.79 | 0.3 | 229.94 | 231.93 |
| fps_0_1pct_low | 5 | 219.29 | 15.07 | 6.9 | 192.38 | 226.97 |
| p99_ms | 5 | 4.34 | 0.01 | 0.3 | 4.31 | 4.35 |
| max_ms | 5 | 4.98 | 0.87 | 17.4 | 4.47 | 6.50 |
| hitch_events_per_min | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 5 | 0.07 | 0.00 | 4.3 | 0.06 | 0.07 |
| gpu_load_mean | 5 | 8.15 | 0.22 | 2.8 | 7.78 | 8.33 |
| cpu_load_mean | 5 | 6.16 | 4.72 | 76.7 | 2.68 | 13.55 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 7199 | 240.0 | 229.9 | 0 | 0.00 | - |  |
| 2 | 7199 | 240.0 | 230.4 | 0 | 0.00 | - |  |
| 3 | 7199 | 240.0 | 230.2 | 0 | 0.00 | - |  |
| 4 | 7199 | 240.0 | 230.8 | 0 | 0.00 | - |  |
| 5 | 7199 | 240.0 | 231.9 | 0 | 0.00 | - |  |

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
