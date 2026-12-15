# Shader stalls: A (cold cache) against B (warm cache)

- A: `stalls/main-cold`  (5 usable runs)
- B: `stalls/main-warm`  (5 usable runs)
- Differences between A and B that were declared as the variable: `design:cache_mode`
- A and B were run in one invocation, alternating: yes

- Level of A: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.
- Level of B: **VIRTUAL**, **software-rendered** (no graphics card under /sys/class/drm). A virtual machine: says nothing about a player's PC. The CPU drew the pictures, so the frame times describe the software renderer, not a GPU.

- The harness's cache directories held files after each cold run (15, 15, 15, 15, 15 files, counted after the run, not when each was written). That shows the stack used them; it does not show that no other cache (the game's own, Steam's) was warm.

## Overall: **no difference found**

Rule: a change counts only when both groups have at least 5 runs, p <= 0.0167 (0.05 divided by the 3 headline metrics), and the change of the mean is larger than the larger run-to-run coefficient of variation and than 2.0 %.

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **hitches per minute** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| **second of the last hitch** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| 0.1 % low fps | 200.30 (43.06, 5) | 238.38 (14.81, 5) | +19.0 % | 0.1111 | shown only |
| 1 % low fps (mean of worst 1 %) | 246.76 (44.69, 5) | 280.16 (18.88, 5) | +13.5 % | 0.1587 | shown only |
| p99 frame time, ms | 3.24 (0.28, 5) | 3.02 (0.34, 5) | -6.7 % | 0.2778 | shown only |
| slowest frame, ms | 10.80 (8.04, 5) | 6.36 (1.64, 5) | -41.1 % | 0.4127 | shown only |
| frame-to-frame change, ms | 0.34 (0.02, 5) | 0.31 (0.04, 5) | -8.1 % | 0.2540 | shown only |
| GPU load, % (MangoHud) | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | shown only |
| CPU load, % (MangoHud) | 65.54 (1.43, 5) | 64.69 (0.79, 5) | -1.3 % | 0.2857 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
