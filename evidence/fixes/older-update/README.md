# An older version does not come by itself as an update (E-605, D-304, KI-350)

2026-12-23, for the version after 0.1.10.

## Why

A PC takes an update when its signature is good. The signature of an old version stays good for ever, and `bootc` compares only digests: when the address names an older version, the PC loads it like any update ([E-055](../updates/taken-back/README.md)). Somebody who can change what the address names, without having the signing key, could so bring back a version whose flaws are known and repaired. A slip does the same: the run that moves `stable` takes any published version.

This was known since the first review of the update path and left open on purpose ([D-028](../../../docs/decisions.md#d-028)), because moving `stable` back was also the way to take a bad version back.

## What was done

- `tgos-failed-updates` already looks at what each update has loaded, and removes a version that failed on this PC. It now also compares TGOS's version numbers. At the same address a lower number than the running one is removed in the same way: while the PC runs by `rpm-ostree cleanup --pending`, and at a shutdown by telling ostree not to write it into the boot menu.
- The version goes on the list that `ujust tgos-updates status` and the dashboard's page Updates show, with the reason. A message at the next login tells of it once.
- A person can still go back: `ujust tgos-updates back` goes to such a version, and one that was loaded by hand (`sudo bootc upgrade`) stays and starts.
- Another address is a person's choice (`ujust tgos-updates dev`, `hold`, `nvidia`) and is not compared.
- A version is taken back by a new version with a higher number. The run that moves `stable` to a lower number says so.

## Seen

| What | Level | How |
|---|---|---|
| Lower, equal and higher numbers (0.1.10 is newer than 0.1.9), another base, another address, no TGOS version; loaded by hand; after going back further; a full disk; a removal that does not work at first; at a shutdown; the list, the message and `back` | UNIT, 53 tests. All 69 planted faults are noticed | `tests/test_older_update.py`, `tests/test_update_source.py` |
| The case `an-older-version-does-not-come-by-itself` with the whole image: the address goes back to a version with a lower number, and the daily update loads nothing; the person is told at the next login; without the question the update loads it and TGOS removes it; loaded by hand it stays and starts | VIRTUAL, on a PC with KVM: 17 of 17 | [output](vm/this-build.txt) |

The image of the VM case was `dev` at `825197ae` with five changes that had not been merged yet, this one among them, and it told an older TGOS from a newer one by the numbers 0.1.10 and 0.1.11.

**[UNTESTED]** on a PC and with GitHub's registry.

## Review

A reader who had not written the change found 17 points. All were worked in, each fault of the program with a test that fails without the repair:

- `tgos-keep-version` took a version that is only older for one that failed here, and did not keep it as the version to go back to.
- A shutdown during an update waited for `rpm-ostree` on every PC, not only where a version had failed (above).
- An offer of yesterday was told even when a newer version had come since, and in words that spoke of today.
- When nobody could say what an update had loaded, the next update took the older version for a person's choice.
- With two updaters at once the second one's note lost the running version's number. With added packages the listed version was not known at a shutdown. Without a note from before the update a person's choice was removed. What `ujust tgos-updates back` had put on the list meanwhile was lost.
- When the list could not be written, the journal said that the message had failed.
- The lab's tools for a take-back make a version with a lower number, which a later version removes: they stop now. The run that moves `stable` said that all PCs get the version, and warned where PCs do go back.
- Six documents still said that an older version is accepted by design, and two sentences promised more than the message at the login does.

## What stays

- A PC that already runs a bad version keeps it until the new number is there, or until its person goes back. Before, moving `stable` back reached most of these PCs the next day. A PC that has loaded the bad version and not started it yet starts it at the next restart, as before, and now stays on it. Nothing on the PC says that a version was taken back; the page for releases does.
- Whoever changes what the address names can still keep PCs from getting newer versions. Nothing tells a PC that a newer one exists elsewhere. After a month the base's updater says that no update came. (From version 0.9 on TGOS asks the page of releases too: [E-791](../../stuck-updates/README.md).)
- Developer builds all have the number of the last release, so an older one of them is not noticed.
- `sudo bootc upgrade` by hand takes an older version, as before.
- *This matters only when the address names the older version after TGOS has asked, or when the registry did not answer ([E-606](../ask-before-the-update/README.md)).* At a shutdown in the middle of an update, on a PC with added packages, `bootc` does not name the loaded version. A version that is on the list already is known by its digest; another one is not compared, and starts. A shutdown also does not wait for an update that `rpm-ostree`'s service is still loading when no version failed on the PC: the wait would hold every such shutdown up by as much as two minutes. An older version that comes at that moment is not compared either.
- Whoever has the signing key can sign anything ([threat model, R8](../../../docs/threat-model.md)).
