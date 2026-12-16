# Frame times: A against B

- A: `A`  (6 usable runs)
- B: `A2`  (6 usable runs)
- Variable under test: none: A/A, the same configuration twice
- Differences between A and B that were declared as the variable: none
- **A and B have the same configuration**: this is a noise check (A/A), not a comparison of two settings.
- A and B were run in one invocation, alternating: yes

- Level of A: **PHYSICAL**. A real machine.
- Level of B: **PHYSICAL**. A real machine.

## Overall: **no difference found**

Rule: a change counts only when both groups have at least 5 runs, p <= 0.0125 (0.05 divided by the 4 headline metrics), and the change of the mean is larger than the larger run-to-run coefficient of variation and than 2.0 %.

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **average fps** | 240.00 (0.00, 6) | 240.00 (0.00, 6) | +0.0 % | 0.1732 | no difference found |
| **1 % low fps** | 229.87 (0.81, 6) | 232.05 (2.33, 6) | +1.0 % | 0.0455 | no difference found |
| **hitches per minute** | 0.00 (0.00, 6) | 0.00 (0.00, 6) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 6) | 0.00 (0.00, 6) | - | 1.0000 | no difference found |
| 0.1 % low fps | 225.40 (0.85, 6) | 227.76 (2.14, 6) | +1.1 % | 0.0260 | shown only |
| 1 % low fps (mean of worst 1 %) | 227.69 (0.86, 6) | 230.10 (2.42, 6) | +1.1 % | 0.0303 | shown only |
| p99 frame time, ms | 4.35 (0.02, 6) | 4.31 (0.04, 6) | -0.9 % | 0.0455 | shown only |
| slowest frame, ms | 4.71 (0.34, 6) | 4.49 (0.05, 6) | -4.7 % | 0.0216 | shown only |
| frame-to-frame change, ms | 0.07 (0.01, 6) | 0.06 (0.01, 6) | -18.1 % | 0.0281 | shown only |
| GPU load, % (MangoHud) | 7.83 (0.13, 6) | 7.66 (0.13, 6) | -2.1 % | 0.0476 | shown only |
| CPU load, % (MangoHud) | 6.74 (1.70, 6) | 6.98 (2.07, 6) | +3.5 % | 0.8052 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
