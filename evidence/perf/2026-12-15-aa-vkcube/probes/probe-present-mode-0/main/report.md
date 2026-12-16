# probe-present-mode-0 / main: frame times

**PHYSICAL**. A real machine.

- Scene: probe: vkcube 1280x720, present mode 0, no limiter, no monitor connected
- Design: 1 of 1 requested runs usable, 5 s each after 2 s; shader cache: inherit
- Memory cap: systemd-run --user --scope (MemoryMax, MemorySwapMax=0), limit read back (8589934592 bytes)
- Declared settings: monitor=none-connected

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 1 | 28,920 | 0.00 | 0.0 | 28,920 | 28,920 |
| fps_1pct_low | 1 | 19,937 | 0.00 | 0.0 | 19,937 | 19,937 |
| fps_0_1pct_low | 1 | 4,086 | 0.00 | 0.0 | 4,086 | 4,086 |
| p99_ms | 1 | 0.05 | 0.00 | 0.0 | 0.05 | 0.05 |
| max_ms | 1 | 4.07 | 0.00 | 0.0 | 4.07 | 4.07 |
| hitch_events_per_min | 1 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 1 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 1 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 1 | 0.00 | 0.00 | 0.0 | 0.00 | 0.00 |
| gpu_load_mean | 1 | 91.20 | 0.00 | 0.0 | 91.20 | 91.20 |
| cpu_load_mean | 1 | 17.07 | 0.00 | 0.0 | 17.07 | 17.07 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 144337 | 28,920 | 19,937 | 0 | 0.00 | - |  |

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
