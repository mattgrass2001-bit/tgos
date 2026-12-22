# Frame times: A against B

- A: `full`  (5 usable runs)
- B: `cut`  (5 usable runs)
- Variable under test: the crash's core whole (full, 3.07 GiB) against cut at 2 GiB (cut)
- Differences between A and B that were declared as the variable: `env:CRASH`
- A and B were run in one invocation, alternating: yes

- Level of A: **PHYSICAL**. A real machine.
- Level of B: **PHYSICAL**. A real machine.

## Overall: **no difference found**

Rule: a change counts only when both groups have at least 5 runs, p <= 0.0125 (0.05 divided by the 4 headline metrics), and the change of the mean is larger than the larger run-to-run coefficient of variation and than 2.0 %.

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **average fps** | 240.00 (0.01, 5) | 240.00 (0.00, 5) | +0.0 % | 0.9524 | no difference found |
| **1 % low fps** | 230.64 (0.79, 5) | 230.12 (0.74, 5) | -0.2 % | 0.3175 | no difference found |
| **hitches per minute** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| 0.1 % low fps | 219.29 (15.07, 5) | 225.37 (0.93, 5) | +2.8 % | 0.8175 | shown only |
| 1 % low fps (mean of worst 1 %) | 226.14 (4.80, 5) | 227.83 (0.84, 5) | +0.7 % | 0.7698 | shown only |
| p99 frame time, ms | 4.34 (0.01, 5) | 4.35 (0.01, 5) | +0.2 % | 0.3175 | shown only |
| slowest frame, ms | 4.98 (0.87, 5) | 4.65 (0.27, 5) | -6.6 % | 0.6667 | shown only |
| frame-to-frame change, ms | 0.07 (0.00, 5) | 0.07 (0.01, 5) | +3.3 % | 0.6190 | shown only |
| GPU load, % (MangoHud) | 8.15 (0.22, 5) | 8.16 (0.33, 5) | +0.1 % | 0.9286 | shown only |
| CPU load, % (MangoHud) | 6.16 (4.72, 5) | 3.73 (1.85, 5) | -39.5 % | 0.2698 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
