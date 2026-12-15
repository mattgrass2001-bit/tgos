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
| **average fps** | 456.85 (43.49, 5) | 508.05 (56.94, 5) | +11.2 % | 0.1508 | no difference found |
| **1 % low fps** | 260.98 (7.30, 5) | 327.15 (37.19, 5) | +25.4 % | 0.0079 | better |
| **hitches per minute** | 0.00 (0.00, 5) | 6.08 (8.33, 5) | - | 0.4444 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.22 (0.30, 5) | - | 0.4444 | no difference found |
| 0.1 % low fps | 185.55 (39.18, 5) | 173.92 (39.30, 5) | -6.3 % | 0.6349 | shown only |
| 1 % low fps (mean of worst 1 %) | 218.64 (21.16, 5) | 224.79 (44.69, 5) | +2.8 % | 0.8095 | shown only |
| p99 frame time, ms | 3.83 (0.11, 5) | 3.09 (0.35, 5) | -19.5 % | 0.0079 | shown only |
| slowest frame, ms | 7.08 (2.42, 5) | 14.62 (8.48, 5) | +106.3 % | 0.0952 | shown only |
| frame-to-frame change, ms | 0.28 (0.02, 5) | 0.33 (0.04, 5) | +16.3 % | 0.0476 | shown only |
| GPU load, % (MangoHud) | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | shown only |
| CPU load, % (MangoHud) | 45.60 (0.78, 5) | 64.73 (1.09, 5) | +41.9 % | 0.0079 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
