# ab / A: frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: inherit
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=1

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 456.85 | 43.49 | 9.5 | 397.53 | 512.02 |
| fps_1pct_low | 5 | 260.98 | 7.30 | 2.8 | 252.32 | 272.47 |
| fps_0_1pct_low | 5 | 185.55 | 39.18 | 21.1 | 138.05 | 240.88 |
| p99_ms | 5 | 3.83 | 0.11 | 2.8 | 3.67 | 3.96 |
| max_ms | 5 | 7.08 | 2.42 | 34.2 | 4.43 | 10.61 |
| hitch_events_per_min | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 5 | 0.28 | 0.02 | 8.8 | 0.25 | 0.31 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 45.60 | 0.78 | 1.7 | 44.85 | 46.58 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 1791 | 456.2 | 261.2 | 0 | 0.00 | - |  |
| 2 | 2017 | 512.0 | 260.2 | 0 | 0.00 | - |  |
| 3 | 1897 | 481.5 | 258.7 | 0 | 0.00 | - |  |
| 4 | 1720 | 437.0 | 252.3 | 0 | 0.00 | - |  |
| 5 | 1568 | 397.5 | 272.5 | 0 | 0.00 | - |  |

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
