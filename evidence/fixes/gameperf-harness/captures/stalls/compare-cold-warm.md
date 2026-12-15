# Shader stalls: A (cold cache) against B (warm cache)

- A: `stalls/main-cold`  (5 usable runs)
- B: `stalls/main-warm`  (5 usable runs)
- Differences between A and B that were declared as the variable: `design:cache_mode`
- A and B were run in one invocation, alternating: yes

- Level of A: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.
- Level of B: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- The cold runs did fill the harness's cache directories (15, 15, 15, 15, 15 files): the shaders were compiled during those runs.

## Overall: **no difference found**

Rule: a change counts only when both groups have at least 5 runs, p <= 0.0167 (0.05 divided by the 3 headline metrics), and the change of the mean is larger than the larger run-to-run coefficient of variation and than 2.0 %.

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **hitches per minute** | 0.00 (0.00, 5) | 6.09 (8.34, 5) | - | 0.4444 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.30 (0.45, 5) | - | 0.4444 | no difference found |
| **second of the last hitch** | 0.00 (0.00, 5) | 0.33 (0.53, 5) | - | 0.4444 | no difference found |
| 0.1 % low fps | 190.54 (30.77, 5) | 190.81 (53.62, 5) | +0.1 % | 1.0000 | shown only |
| 1 % low fps (mean of worst 1 %) | 232.82 (34.50, 5) | 235.17 (61.33, 5) | +1.0 % | 0.9921 | shown only |
| p99 frame time, ms | 3.44 (0.67, 5) | 3.10 (0.34, 5) | -10.0 % | 0.3413 | shown only |
| slowest frame, ms | 8.22 (1.96, 5) | 16.24 (15.48, 5) | +97.7 % | 0.4127 | shown only |
| frame-to-frame change, ms | 0.31 (0.05, 5) | 0.31 (0.04, 5) | -1.8 % | 0.8730 | shown only |
| GPU load, % (MangoHud) | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | shown only |
| CPU load, % (MangoHud) | 63.71 (1.74, 5) | 64.49 (1.95, 5) | +1.2 % | 0.5476 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
