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
| **average fps** | 531.09 (25.43, 5) | 572.64 (57.52, 5) | +7.8 % | 0.1508 | no difference found |
| **1 % low fps** | 317.88 (18.38, 5) | 334.11 (34.34, 5) | +5.1 % | 0.4365 | no difference found |
| **hitches per minute** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| 0.1 % low fps | 255.66 (25.54, 5) | 219.69 (50.86, 5) | -14.1 % | 0.1984 | shown only |
| 1 % low fps (mean of worst 1 %) | 284.84 (17.21, 5) | 262.87 (35.38, 5) | -7.7 % | 0.2698 | shown only |
| p99 frame time, ms | 3.15 (0.18, 5) | 3.02 (0.29, 5) | -4.4 % | 0.4365 | shown only |
| slowest frame, ms | 5.80 (2.70, 5) | 9.69 (4.72, 5) | +66.9 % | 0.1508 | shown only |
| frame-to-frame change, ms | 0.22 (0.04, 5) | 0.21 (0.02, 5) | -4.8 % | 0.6270 | shown only |
| GPU load, % (MangoHud) | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | shown only |
| CPU load, % (MangoHud) | 67.75 (1.10, 5) | 67.08 (2.40, 5) | -1.0 % | 0.6825 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
