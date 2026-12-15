# A rare failure of `tests/test_protocol_hardening.py` (E-156)

**Level: UNIT.** Not reproduced. One narrow race in a test was closed; whether it caused the failure is not known.

## What was seen

On the development PC (Python 3.15.2, pytest 9.2.0, 24 CPU threads, load average about 2.4 with a lab VM running), the
file failed once in 3 runs on its own ("1 failed, 34 passed in 5.20 s") and once in a whole-suite run. It then passed 8
more runs on its own and the next whole-suite run (4287 passed). The name of the failing test was not kept.

## What was tried here

In a cloud container (Python 3.13, 4 CPUs), with programs that keep every CPU busy (`yes`):
- the whole file 25 times, and the nine tests that start a server 60 times: no failure
  ([counts](runs-in-the-cloud.txt));
- the timing-dependent tests read for races: the thread cap (`test_concurrency_cap_answers_503_and_bounds_threads`), the
  request deadline and the bounded server.

## What changed

`test_concurrency_cap_answers_503_and_bounds_threads` closed the two held connections as soon as at most two of the
20 extra connections still had a thread, and then expected 200 at once. A handler of an extra connection that had not
yet looked for a slot could take a slot that the held ones freed, so the next request could get 503. The window is
narrow: it needs two such late handlers at the same moment. The test now reads the 503 of every extra connection before
it closes the held ones, which also checks that each of them was refused, and waits for the 200 as the other tests do.
Nothing in `src/` changed.

## Next time it fails

Keep pytest's summary line, which names the test: `-rf` prints it, `--lf` runs only the last failures again.
