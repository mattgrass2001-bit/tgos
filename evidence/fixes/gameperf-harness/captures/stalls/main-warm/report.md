# stalls / main (warm cache): frame times

**VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- Scene: vkcube 1280x720, immediate present, software renderer
- Design: 5 of 5 requested runs usable, 4 s each after 1 s; shader cache: warm
- Memory cap: none (the person asked for no cap) (- bytes)
- Variables set for the game: LP_NUM_THREADS=4

## Result across runs

| metric | n | mean | sd | cv % | min | max |
|---|---|---|---|---|---|---|
| avg_fps | 5 | 518.70 | 61.03 | 11.8 | 451.27 | 594.04 |
| fps_1pct_low | 5 | 334.21 | 38.30 | 11.5 | 298.39 | 378.00 |
| fps_0_1pct_low | 5 | 238.38 | 14.81 | 6.2 | 212.59 | 248.24 |
| p99_ms | 5 | 3.02 | 0.34 | 11.1 | 2.65 | 3.35 |
| max_ms | 5 | 6.36 | 1.64 | 25.8 | 4.70 | 8.39 |
| hitch_events_per_min | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| time_lost_pct | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| last_hitch_at_s | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| mean_abs_delta_ms | 5 | 0.31 | 0.04 | 12.9 | 0.26 | 0.34 |
| gpu_load_mean | 5 | 0.00 | 0.00 | - | 0.00 | 0.00 |
| cpu_load_mean | 5 | 64.69 | 0.79 | 1.2 | 63.68 | 65.55 |

## Runs

| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |
|---|---|---|---|---|---|---|---|
| 1 | 2257 | 571.7 | 373.3 | 0 | 0.00 | 15 |  |
| 2 | 1782 | 451.3 | 298.4 | 0 | 0.00 | 15 |  |
| 3 | 2346 | 594.0 | 378.0 | 0 | 0.00 | 15 |  |
| 4 | 1936 | 490.5 | 306.4 | 0 | 0.00 | 15 |  |
| 5 | 1918 | 486.0 | 315.0 | 0 | 0.00 | 15 |  |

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
