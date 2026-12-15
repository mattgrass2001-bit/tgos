# aa / A2: frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: inherit
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=2

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 567.26 | 64.93 | 11.4 | 470.45 | 641.29 |
| fps_1pct_low | 5 | 329.21 | 48.33 | 14.7 | 261.05 | 395.32 |
| fps_0_1pct_low | 5 | 235.74 | 83.82 | 35.6 | 97.00 | 318.27 |
| p99_ms | 5 | 3.09 | 0.47 | 15.3 | 2.53 | 3.83 |
| max_ms | 5 | 5.80 | 2.88 | 49.7 | 3.85 | 10.87 |
| hitch_events_per_min | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 5 | 0.21 | 0.06 | 26.6 | 0.16 | 0.30 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 68.11 | 3.88 | 5.7 | 63.72 | 74.03 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 2126 | 539.9 | 315.1 | 0 | 0.00 | - |  |
| 2 | 2332 | 592.3 | 338.0 | 0 | 0.00 | - |  |
| 3 | 2335 | 592.4 | 336.6 | 0 | 0.00 | - |  |
| 4 | 2529 | 641.3 | 395.3 | 0 | 0.00 | - |  |
| 5 | 1851 | 470.4 | 261.1 | 0 | 0.00 | - |  |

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
