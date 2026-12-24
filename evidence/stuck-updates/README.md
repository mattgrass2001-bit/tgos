# An update server that keeps answering with an old version (E-791)

For version 0.9. Decision: [D-396](../../docs/decisions.md#d-396). Known issue: [KI-427](../../docs/known-issues.md#platform-limitations). Level: UNIT. Nothing of it has run in a VM or on a PC **[UNTESTED]**.

## 1. A version that is out and not offered

After a daily update that worked and loaded no other version, `tgos-failed-updates` asks GitHub for the project's releases. On 2026-12-24, about 14 hours after 0.1.10 was published, the program's own function gave these answers with GitHub's real reply (80 KB, no account, `curl` as the image calls it). The PC around it was a stand-in:

| The PC runs | The newest version that has been out for a day | Held back? |
|---|---|---|
| 0.1.8 | 0.1.9 | yes |
| 0.1.9 | 0.1.9 | no |
| 0.1.10 | 0.1.9 | no |

In the unit tests a stand-in for the PC lives through 40 days, one start and one daily update a day:

- A version comes out at noon of day 20 and is never offered: the page Updates says so from day 22 on, and the notice comes at the login of day 36, 14 days later.
- 25 PCs are told nothing in 20 to 30 days: no newer release, a draft, one from tomorrow, a withdrawn one, a tag of another kind; one that has the newer version and started the older one; no network, no answer in time, a web page instead of data, another shape, a refusal by GitHub; a PC on hold, with developer builds, with another address or without a number; a version that failed on this PC; one whose first entry in the boot menu follows another address.
- A PC whose added package is updated every week gets the notice on the same days. `rpm-ostree` loads the running version anew for that, and in the first draft this ended the question each time.
- A developer build with the same number, in the boot menu or on the list of skipped versions, does not hide the version.
- A run that asked no server changes nothing: where `uupd`'s setting leaves the system out, and when it finds another run at work (1.5.10, built from source, ends with success then and one line). In the first draft, and since D-387, the second began the two weeks anew.
- A day without an answer does not begin the two weeks anew, and neither does a run that ends at a shutdown. A shutdown that has begun does not ask. One that begins during the question waits for it, ten seconds at most (read in the code; the real answer took about half a second).

## 2. `uupd`'s month warning on a PC with added packages

`uupd` 1.5.10 asks `rpm-ostree status --json --booted` there and warns when the first deployment's `timestamp` is older than a month. That is the day on which this PC last put its packages on the version; the version's own day is in `base-timestamp`. We built its own function `Outdated()` from source (Go, with the libraries that come with it) and had it ask through TGOS's program before and after the change:

The answer was a recorded one ([a VM with `hello` added](../fixes/real-systemd/vm-ki186/run-3/C2-rpm-ostree-status.json)) with other dates:

| Age of the version | Packages put on it | Before | After |
|---|---|---|---|
| 40 days | 40 days ago | **warning** | no warning |
| 80 days | 80 days ago | **warning** | no warning |
| 80 days | 5 days ago | no warning | no warning |
| 95 days | 95 days ago | warning | warning |
| 95 days | 5 days ago | **no warning** | warning |
| 300 days | 60 days ago | warning | warning |

With a loaded version the date stays, because then a restart does help (unit test).
