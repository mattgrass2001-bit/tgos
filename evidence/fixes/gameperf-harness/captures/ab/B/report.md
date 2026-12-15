# ab / B: frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: inherit
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=4

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 508.05 | 56.94 | 11.2 | 440.12 | 565.70 |
| fps_1pct_low | 5 | 327.15 | 37.19 | 11.4 | 284.68 | 371.42 |
| fps_0_1pct_low | 5 | 173.92 | 39.30 | 22.6 | 109.05 | 215.43 |
| p99_ms | 5 | 3.09 | 0.35 | 11.3 | 2.69 | 3.51 |
| max_ms | 5 | 14.62 | 8.48 | 58.0 | 6.93 | 24.13 |
| hitch_events_per_min | 5 | 6.08 | 8.33 | 136.9 | 0.00 | 15.22 |
| time_lost_pct | 5 | 0.22 | 0.30 | 137.0 | 0.00 | 0.57 |
| last_hitch_at_s | 5 | 1.22 | 1.71 | 140.6 | 0.00 | 3.60 |
| mean_abs_delta_ms | 5 | 0.33 | 0.04 | 11.3 | 0.28 | 0.38 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 64.73 | 1.09 | 1.7 | 63.48 | 66.05 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 2152 | 544.9 | 284.7 | 1 | 0.57 | - |  |
| 2 | 2114 | 535.5 | 371.4 | 0 | 0.00 | - |  |
| 3 | 2234 | 565.7 | 359.0 | 0 | 0.00 | - |  |
| 4 | 1790 | 454.0 | 300.7 | 1 | 0.54 | - |  |
| 5 | 1734 | 440.1 | 319.9 | 0 | 0.00 | - |  |

## Setup (recorded by the harness)

- os: Ubuntu 24.04.5 LTS
- os_image_version: None
- kernel_release: 6.18.44-fc-v1782
- cmdline: mitigations=auto,no_guest_host,no_guest_guest quiet swiotlb=noforce psi=1 rcupdate.rcu_cpu_stall_cputime=1
- cmdline_sha256: 999a856af15e
- tgos_mode: None
- cpu_model: Intel(R) Xeon(R) Processor @ 2.30GHz
- cpu_threads: 4
- cpu_governor: None
- cpu_scaling_driver: None
- cpu_epp: None
- gpus: []
- mem_total_kib: 16473196
- ambient_memory_limit_bytes: None
- power_profile: None
- on_battery: None
- virtualization: docker

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
