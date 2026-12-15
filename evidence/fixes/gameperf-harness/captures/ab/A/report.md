# ab / A: frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: inherit
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=1

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 451.18 | 23.33 | 5.2 | 426.68 | 478.77 |
| fps_1pct_low | 5 | 262.75 | 10.21 | 3.9 | 249.20 | 276.09 |
| fps_0_1pct_low | 5 | 185.23 | 33.59 | 18.1 | 130.86 | 221.99 |
| p99_ms | 5 | 3.81 | 0.15 | 3.9 | 3.62 | 4.01 |
| max_ms | 5 | 7.13 | 1.65 | 23.1 | 5.71 | 9.48 |
| hitch_events_per_min | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 5 | 0.29 | 0.01 | 5.0 | 0.27 | 0.31 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 46.00 | 0.94 | 2.0 | 44.95 | 47.05 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 1880 | 478.8 | 267.8 | 0 | 0.00 | - |  |
| 2 | 1730 | 439.5 | 276.1 | 0 | 0.00 | - |  |
| 3 | 1681 | 426.7 | 249.2 | 0 | 0.00 | - |  |
| 4 | 1727 | 437.6 | 257.3 | 0 | 0.00 | - |  |
| 5 | 1869 | 473.4 | 263.4 | 0 | 0.00 | - |  |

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
