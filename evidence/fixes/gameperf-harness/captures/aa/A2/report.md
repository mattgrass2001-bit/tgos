# aa / A2: frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: inherit
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=2

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 572.64 | 57.52 | 10.0 | 522.17 | 670.97 |
| fps_1pct_low | 5 | 334.11 | 34.34 | 10.3 | 299.53 | 390.31 |
| fps_0_1pct_low | 5 | 219.69 | 50.86 | 23.2 | 164.39 | 284.97 |
| p99_ms | 5 | 3.02 | 0.29 | 9.6 | 2.56 | 3.34 |
| max_ms | 5 | 9.69 | 4.72 | 48.8 | 6.04 | 17.26 |
| hitch_events_per_min | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 5 | 0.21 | 0.02 | 8.0 | 0.19 | 0.24 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 67.08 | 2.40 | 3.6 | 62.97 | 68.58 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 2221 | 562.7 | 326.8 | 0 | 0.00 | - |  |
| 2 | 2226 | 563.7 | 337.1 | 0 | 0.00 | - |  |
| 3 | 2643 | 671.0 | 390.3 | 0 | 0.00 | - |  |
| 4 | 2139 | 543.6 | 316.8 | 0 | 0.00 | - |  |
| 5 | 2049 | 522.2 | 299.5 | 0 | 0.00 | - |  |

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
