# Frame times: A against B

- A: `none`  (5 usable runs)
- B: `full`  (5 usable runs)
- Variable under test: a 3 GiB program crashes and is dumped whole (full) against no crash (none)
- Differences between A and B that were declared as the variable: `env:CRASH`
- A and B were run in one invocation, alternating: yes

- Level of A: **PHYSICAL**. A real machine.
- Level of B: **PHYSICAL**. A real machine.

## Overall: **no difference found**

Rule: a change counts only when both groups have at least 5 runs, p <= 0.0125 (0.05 divided by the 4 headline metrics), and the change of the mean is larger than the larger run-to-run coefficient of variation and than 2.0 %.

| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |
|---|---|---|---|---|---|
| **average fps** | 240.00 (0.00, 5) | 240.00 (0.01, 5) | -0.0 % | 0.7778 | no difference found |
| **1 % low fps** | 229.52 (0.60, 5) | 230.64 (0.79, 5) | +0.5 % | 0.0317 | no difference found |
| **hitches per minute** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| **time lost to hitches, %** | 0.00 (0.00, 5) | 0.00 (0.00, 5) | - | 1.0000 | no difference found |
| 0.1 % low fps | 223.24 (5.44, 5) | 219.29 (15.07, 5) | -1.8 % | 0.8254 | shown only |
| 1 % low fps (mean of worst 1 %) | 227.05 (1.81, 5) | 226.14 (4.80, 5) | -0.4 % | 0.8889 | shown only |
| p99 frame time, ms | 4.36 (0.01, 5) | 4.34 (0.01, 5) | -0.5 % | 0.0317 | shown only |
| slowest frame, ms | 4.63 (0.21, 5) | 4.98 (0.87, 5) | +7.6 % | 0.6746 | shown only |
| frame-to-frame change, ms | 0.07 (0.01, 5) | 0.07 (0.00, 5) | -10.1 % | 0.0556 | shown only |
| GPU load, % (MangoHud) | 8.27 (0.18, 5) | 8.15 (0.22, 5) | -1.4 % | 0.4286 | shown only |
| CPU load, % (MangoHud) | 3.95 (3.81, 5) | 6.16 (4.72, 5) | +55.8 % | 0.4524 | shown only |

Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict (their p-values are not corrected for the number of tests).

## What this does not show

- Frame times of one scene on one machine. Another scene, another resolution or another driver can give another answer.
- Input latency (click to photon) is not frame time and is not measured here.
- Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The cold/warm comparison attributes the difference to first-use work, nothing more.
- MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a comparison with a run without MangoHud is not.
