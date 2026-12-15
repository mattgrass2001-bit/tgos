# Frame times: A against B

- A: `ab/A`  (5 usable runs)
- B: `ab/B`  (5 usable runs)
- Variable under test: LP_NUM_THREADS 1 (A) against 4 (B)
- Differences between A and B that were declared as the variable: `env:LP_NUM_THREADS`
- A and B were run in one invocation, alternating: yes

- Level of A: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.
- Level of B: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

## Overall: **better**

Rule: a change counts only when both groups have at least 5 runs, p <= 0.0125 (0.05 divided by the 4 headline metrics), and the change of the mean is larger than the larger run-to-run coefficient of variation and than 2.0 %.

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **average fps** | 451.18 (23.33, 5) | 515.30 (75.37, 5) | +14.2 % | 0.0794 | no difference found |
| **1 % low fps** | 262.75 (10.21, 5) | 336.74 (51.46, 5) | +28.2 % | 0.0079 | better |
| **hitches per minute** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| 0.1 % low fps | 185.23 (33.59, 5) | 220.60 (25.58, 5) | +19.1 % | 0.0873 | shown only |
| 1 % low fps (mean of worst 1 %) | 223.09 (21.48, 5) | 271.40 (44.22, 5) | +21.7 % | 0.0238 | shown only |
| p99 frame time, ms | 3.81 (0.15, 5) | 3.02 (0.40, 5) | -20.8 % | 0.0079 | shown only |
| slowest frame, ms | 7.13 (1.65, 5) | 6.70 (1.15, 5) | -6.1 % | 0.6508 | shown only |
| frame-to-frame change, ms | 0.29 (0.01, 5) | 0.31 (0.05, 5) | +5.7 % | 0.4762 | shown only |
| GPU load, % (MangoHud) | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | shown only |
| CPU load, % (MangoHud) | 46.00 (0.94, 5) | 66.60 (3.35, 5) | +44.8 % | 0.0079 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
