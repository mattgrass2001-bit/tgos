# Review of the records (IMA and modules in a lab VM)

An independent reviewer (Sonnet) checked the README against the raw files and K-12's code at `c49ddf4`; a second agent
(Sonnet) tried to refute each point.

| # | Point | Verdict | Done |
|---|---|---|---|
| 0 | "The build's modules are not compressed" was said of the build from two in-tree modules; the `extra/` modules are `.ko.xz` | confirmed (high) | Corrected. A rerun with an `extra/` module was queued and then dropped: the audit thread notes that an unpacked release module's digest is listed too, so it would pass as well |
| 1 | `STEP-k12.txt` is cut at 600 characters; the evidence fields are in `STEP-status.json` | confirmed | Said, with a table of the fields per step |
| 2 | The expected G4a result was worded wrongly: the release does list unpacked digests, for buffers only | confirmed | Reworded |
| 3 | Where the UUIDs are was inexact | confirmed | Said per file, with the search used |
