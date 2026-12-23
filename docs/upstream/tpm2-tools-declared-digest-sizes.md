# tpm2-tools: `tpm2_eventlog` does not look at the digest sizes that a log declares

**Status: a report with a patch, not sent.** A web search on 2026-12-23 found no report of it. The project's list of issues was not searched by hand: look there first.

**How to send it.** The project asks for security faults in a private report on GitHub ([its policy](https://github.com/tpm2-software/tpm2-tools/blob/master/docs/SECURITY.md)). This one matters to whoever judges a PC by the program's output, so the private way is the right one. TGOS's records have told of it in public since
2026-12-22 ([D-218](../decisions.md#d-218)), and the report should say so, and that an AI helped with the patch.

## The fault, in short

A PC's log of its start begins with a "Spec ID" event. It lists the hash algorithms of the log and the size of each digest, so that a program can also read a log with an algorithm that it does not know.
`tpm2_eventlog` prints this list and then reads the digests with sizes of its own (`foreach_digest2()` in [`lib/tpm2_eventlog.c`](https://github.com/tpm2-software/tpm2-tools/blob/f12e679aa13406526e314898686748d0910f8b2c/lib/tpm2_eventlog.c)). Two things follow:

- **A declared size that is not the algorithm's own is passed over.** Then two programs read different events from the same log: `tpm2_eventlog` goes by its own sizes, and a program that follows the specification by the declared ones. The PCR values that both compute can still agree. Whoever compares the PCRs in one of
  them and takes the state of Secure Boot from the other can be told something else than what was measured. We found it in the review of our own checker, which had used both ([E-474](../../evidence/attestation/e474/README.md)). The checker refuses such a log since then.
- **An algorithm that the program does not know has the size 0.** So it takes the digest itself for the next entry. With SHA3-256 beside SHA-256 the program stops in the first event with "size insufficient for event data", which says nothing about the cause.

## The patch

[The patch](patches/tpm2-tools-2026-12-23/eventlog-declared-digest-sizes.patch) compares the list with the program's own sizes in `specid_event()`, and refuses a log that declares another size or an unknown algorithm, with a message that names it. It is made on commit `f12e679aa134` (the `master` branch on 2026-12-23).

One of the project's own tests declared an algorithm 0 with the size 0 and called it a good event. The patch gives it SHA-256, and adds two tests.

What it leaves: a digest in an event whose algorithm the list does not name is still read with the size 0, with a warning. Three of the project's tests for `foreach_digest2()` use such a digest, so we did not touch it. To read logs with SHA3 the program would need the declared sizes in `foreach_digest2()`, which is a larger change.

## What was seen (E-556, in a cloud container)

| What | Before | With the patch |
|---|---|---|
| A genuine log in which the declared size of SHA-256 was changed to 64 | read without a word, exit code 0 | refused: "SpecID declares 64 bytes for digest algorithm 0xb, expected 32" |
| The same genuine log with a SHA3-256 digest added to each event | "size insufficient for event data" | refused: "SpecID declares unknown digest algorithm 0x27" |
| 19 genuine logs: 11 of the project's own and 8 of TGOS's | read | the same output to the last byte |
| The project's unit tests for the log, with the patch's two new ones | the two new ones fail | 36 of 36 and 39 of 39 pass |

The project's integration tests were not run.
