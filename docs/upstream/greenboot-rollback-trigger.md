# greenboot: a bad update is not taken back when rpm-ostree's service has gone to sleep

**Status: a patch that was never built or run [UNTESTED], not sent.** The fault is already reported by somebody else:
[greenboot-rs issue 261](https://github.com/fedora-iot/greenboot-rs/issues/261) (2026-12-18, open, no answer when read on
2026-12-22). So there is nothing to report again; what upstream lacks is the fix.

## The fault, in short

greenboot takes a bad update back by itself. For that it writes the update's name into GRUB's environment while the PC shuts
down. On a PC with packages added by `rpm-ostree install` it asks `rpm-ostree status` for the name. That needs rpm-ostree's
service, which ends itself after 60 seconds without work, and systemd starts no service during a shutdown. greenboot then
takes the error for "nothing is loaded":

```
WARN  greenboot::handler > Error parsing rpm-ostree status
INFO  greenboot          > No staged deployment found; nothing to do.
```

The update goes into the boot menu without a way back. If it then fails its health check, greenboot restarts the PC until
its counter is used up and ends with "Manual intervention required - no rollback trigger".

**Who is affected:** systems with layered packages, or without a container image, on greenboot 0.16.4 to 0.16.7 and its `main` at
`fa295fb`. The reporter of issue 261 saw a bad update stay, on a Raspberry Pi 4 with Fedora IoT 45. The development PC of TGOS
logged the same two lines at the shutdown of 2026-12-18 (KI-186); its update was good, so nothing followed.

**Until it is fixed:** `IdleExitTimeout=0` under `[Daemon]` in `/etc/rpm-ostreed.conf` keeps the service alive (found by the reporter of issue
261, not tried here). TGOS from 0.1.9 on does not need that: it names the update through bootc itself (KI-186).

## A second fault, found while reading

greenboot chooses the *kind* of name by the version that runs, not by the update:

| Running version, then the update | What greenboot 0.16.7 stores | What follows |
|---|---|---|
| image, then the first added package | nothing, always, also with the service running | no way back |
| added packages, then an image again | rpm-ostree's checksum, which the next start compares with an image digest | the good start is taken for a fallback; `main` takes it for an update that was never written, and drops the way back |

This comes from reading the source (THEORETICAL). It is not in issue 261.

## The patch

[0001-fix-set-the-rollback-trigger-when-rpm-ostreed-is-not.patch](patches/greenboot-2026-12-22/0001-fix-set-the-rollback-trigger-when-rpm-ostreed-is-not.patch),
against `main` at `fa295fb` (2026-12-09).

- The name comes from `bootc status --json`, which needs no service. greenboot already needed bootc at this point. bootc's
  `ostree.checksum` and rpm-ostree's `checksum` are the same value (both programs' sources take it from the same call), so
  a name that an older greenboot stored still matches, except in the last row of the table above.
- The kind of name follows the update itself, not the running version.
- A failed question is an error: the unit fails and the journal says why. The update is still written.
- Four unit tests, and one step in upstream's test on a VM: stop rpm-ostree's service before the restart.

## What was tested, and what was not

**Nothing was run.** The safety check on the assistant's commands refused `cargo test` twice, so the change was never
compiled. What was done instead ([record](../../evidence/upstream-greenboot-2026-12-22/README.md), E-334): an independent reviewer read it
against the sources of greenboot, bootc, rpm-ostree and systemd and expects it to build and its tests to pass; `rustfmt` has
nothing to change; the patch applies to `main`. The reviewer's findings were then put into the patch, and that last version was not
reviewed again.

**Not fixed by it (KI-192):** after GRUB falls back from an update that added the first package, greenboot runs
`bootc rollback`, and bootc refuses a version with added packages ("Rollback is not container image based"). The failed
version stays the default. That would be a second report. By reading only.

## If the owner wants to send it

- **Build it and run `cargo test` first.** A pull request also starts upstream's own checks (`cargo fmt`, `clippy`, unit tests).
- To: a pull request at `fedora-iot/greenboot-rs`; the message already names issue 261. Look first whether somebody was faster: on
  2026-12-22 no pull request up to number 260 did this.
- Upstream's commits carry `Signed-off-by`, which only the sender may add. The licence is BSD-3-Clause.
- An AI's help is named in the message (`Assisted-by:`), as upstream's own commits do
  ([the rules](README.md#what-each-project-says-about-ai)).
