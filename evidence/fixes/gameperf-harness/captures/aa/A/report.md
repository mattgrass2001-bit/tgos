# aa / A: frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: inherit
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=2

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 531.09 | 25.43 | 4.8 | 507.02 | 570.48 |
| fps_1pct_low | 5 | 317.88 | 18.38 | 5.8 | 296.57 | 340.26 |
| fps_0_1pct_low | 5 | 255.66 | 25.54 | 10.0 | 214.44 | 277.24 |
| p99_ms | 5 | 3.15 | 0.18 | 5.8 | 2.94 | 3.37 |
| max_ms | 5 | 5.80 | 2.70 | 46.5 | 3.92 | 10.44 |
| hitch_events_per_min | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 5 | 0.22 | 0.04 | 16.0 | 0.18 | 0.28 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 67.75 | 1.10 | 1.6 | 66.42 | 69.24 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 1989 | 507.0 | 302.1 | 0 | 0.00 | - |  |
| 2 | 2128 | 541.3 | 329.7 | 0 | 0.00 | - |  |
| 3 | 2249 | 570.5 | 340.3 | 0 | 0.00 | - |  |
| 4 | 2031 | 514.8 | 296.6 | 0 | 0.00 | - |  |
| 5 | 2058 | 521.9 | 320.7 | 0 | 0.00 | - |  |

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
