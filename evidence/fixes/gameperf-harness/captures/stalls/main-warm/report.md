# stalls / main (warm cache): frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: warm
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=4

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 513.27 | 75.54 | 14.7 | 423.65 | 593.35 |
| fps_1pct_low | 5 | 326.44 | 40.75 | 12.5 | 300.35 | 398.03 |
| fps_0_1pct_low | 5 | 190.81 | 53.62 | 28.1 | 107.66 | 243.43 |
| p99_ms | 5 | 3.10 | 0.34 | 10.9 | 2.51 | 3.33 |
| max_ms | 5 | 16.24 | 15.48 | 95.3 | 5.27 | 41.62 |
| hitch_events_per_min | 5 | 6.09 | 8.34 | 136.9 | 0.00 | 15.23 |
| time_lost_pct | 5 | 0.30 | 0.45 | 151.4 | 0.00 | 1.01 |
| last_hitch_at_s | 5 | 0.33 | 0.53 | 160.7 | 0.00 | 1.22 |
| mean_abs_delta_ms | 5 | 0.31 | 0.04 | 11.6 | 0.25 | 0.34 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 64.49 | 1.95 | 3.0 | 62.44 | 67.22 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 1784 | 451.9 | 301.4 | 0 | 0.00 | 15 |  |
| 2 | 2340 | 593.3 | 398.0 | 0 | 0.00 | 15 |  |
| 3 | 2034 | 516.2 | 317.3 | 1 | 0.47 | 15 |  |
| 4 | 2289 | 581.2 | 300.4 | 1 | 1.01 | 15 |  |
| 5 | 1664 | 423.7 | 315.1 | 0 | 0.00 | 15 |  |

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
