# greenboot: a bad update is not taken back when rpm-ostree's service has gone to sleep

**Status: a patch, tested without a real restart, not sent.** The fault is already reported by somebody else:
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

## A second fault, found on the way

greenboot chooses the *kind* of name by the version that runs, not by the update. It is not in issue 261:

| Running version, then the update | What greenboot 0.16.7 stores | What follows |
|---|---|---|
| image, then the first added package | nothing, always, also with the service running | no way back |
| added packages, then an image again | rpm-ostree's checksum, which the next start compares with an image digest | 0.16.7 takes the good start for a fallback and says so at the login, but bootc refuses to go back, so the update stays; `main` takes it for an update that was never written, and drops the way back |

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

Level: UNIT, in a cloud container ([record](../../evidence/upstream-greenboot-2026-12-22/README.md), E-334). greenboot's real program ran with
stand-ins for bootc and rpm-ostree, for each pair of versions and three ways the next start can go.

| | 0.16.7 and `main` | With the patch |
|---|---|---|
| rpm-ostree's service has ended, both versions with added packages | no name stored, no way back | name stored; taken back after a failed check and after GRUB's fallback |
| first added package on an image | the same | name stored; taken back after a failed check |
| bootc gives an error | "nothing to do", success | an error with bootc's own words |

greenboot's own tests pass (55, four of them new), and `clippy` and `fmt` find nothing. An independent reviewer read the first version; the
findings are in the patch or listed below, and that last version was not reviewed again. **Not shown:** a real shutdown, a real GRUB, and
upstream's own test on a VM.

**Not fixed by it (KI-192):** bootc refuses to go back to a version with added packages ("Rollback is not container image based"). So two cases
stay without a full way back: GRUB fell back from an update that added the first package, and an update that is an image again
after added packages and fails its check. That would be a second report.

## If the owner wants to send it

- A pull request starts upstream's own checks; a maintainer can start the tests on VMs, which would be the first real restart.
- To: a pull request at `fedora-iot/greenboot-rs`; the message already names issue 261. Look first whether somebody was faster: on
  2026-12-22 no pull request up to number 260 did this.
- Upstream's commits carry `Signed-off-by`, which only the sender may add. The licence is BSD-3-Clause.
- An AI's help is named in the message (`Assisted-by:`), as upstream's own commits do
  ([the rules](README.md#what-each-project-says-about-ai)).
