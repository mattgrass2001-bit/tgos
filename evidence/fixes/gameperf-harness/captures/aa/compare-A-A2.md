# Frame times: A against B

- A: `aa/A`  (5 usable runs)
- B: `aa/A2`  (5 usable runs)
- Differences between A and B that were declared as the variable: none
- **A and B have the same configuration**: this is a noise check (A/A), not a comparison of two settings.
- A and B were run in one invocation, alternating: yes

- Level of A: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.
- Level of B: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

## Overall: **no difference found**

Rule: a change counts only when both groups have at least 5 runs, p <= 0.0125 (0.05 divided by the 4 headline metrics), and the change of the mean is larger than the larger run-to-run coefficient of variation and than 2.0 %.

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **average fps** | 540.73 (79.79, 5) | 567.26 (64.93, 5) | +4.9 % | 0.5952 | no difference found |
| **1 % low fps** | 332.35 (59.34, 5) | 329.21 (48.33, 5) | -0.9 % | 0.9206 | no difference found |
| **hitches per minute** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| 0.1 % low fps | 239.02 (35.74, 5) | 235.74 (83.82, 5) | -1.4 % | 0.9603 | shown only |
| 1 % low fps (mean of worst 1 %) | 279.55 (47.66, 5) | 280.67 (70.53, 5) | +0.4 % | 0.9603 | shown only |
| p99 frame time, ms | 3.08 (0.47, 5) | 3.09 (0.47, 5) | +0.6 % | 0.9524 | shown only |
| slowest frame, ms | 7.15 (4.69, 5) | 5.80 (2.88, 5) | -18.9 % | 0.6349 | shown only |
| frame-to-frame change, ms | 0.20 (0.03, 5) | 0.21 (0.06, 5) | +6.1 % | 0.7143 | shown only |
| GPU load, % (MangoHud) | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | shown only |
| CPU load, % (MangoHud) | 66.74 (3.39, 5) | 68.11 (3.88, 5) | +2.0 % | 0.5556 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
