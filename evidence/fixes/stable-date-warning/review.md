# Independent review of E-149 (commit fe3dd5e)

A reviewer that did not write the change was given the diff, the job's purpose and the test command, and asked to break it.
It ran the job's tests (186 passed) and the date template with skopeo 1.13.3 against ghcr.io (`:0.1.7` gave
`1795621235 2026-11-25T15:40:35Z`, `:0.1.8` gave `1796618635 2026-12-07T04:43:55Z`). It also tried a bad template field, which
is a fatal template error, rc 1, and so takes the "could not be read" path.

**Verdict:** no way found to make the job fail or skip moving `stable`. Ready after the medium finding is fixed.

| Finding | Level | What changed |
|---|---|---|
| The README named a test of "the NVIDIA date 7 s after the desktop one". The stand-in gave one date for both images, so no such test existed. | Medium | The stand-in answers per image. `test_each_image_is_compared_with_its_own_date`: a floor at the later date warns for neither image; one at the desktop's date warns for the NVIDIA image only. A planted fault that reads one `stable` date for both images is caught (commit 041feda). |
| A `stable` without the label `io.tgos.version` reads like no `stable`: no dates, no warning. | Low | Named under "Not covered" in the README. |
| The desktop image's warning is printed before the NVIDIA image's checks. If those fail, the warning was for a move that does not happen. | Low, cosmetic | Named under "Not covered". |
| Shell safety under `set -euo pipefail`, the stand-in's case order, and the strictness of the tests: no problem found. | — | — |
| The warning rests on E-145 and E-176, which are VIRTUAL and UNIT. A take-back built with a floor is still **[UNTESTED]**. | Low | The documents already say so. |
