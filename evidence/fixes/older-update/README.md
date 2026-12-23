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
| Lower, equal and higher numbers (0.1.10 is newer than 0.1.9), another base, another address, no TGOS version; loaded by hand; after going back further; a full disk; a removal that does not work at first; at a shutdown; the list, the message and `back` | UNIT, 41 tests. All 43 planted faults are noticed | `tests/test_older_update.py`, `tests/test_update_source.py` |
| @@SEEN605@@ |

**[UNTESTED]** on a PC and with GitHub's registry.

## What stays

- A PC that already runs a bad version keeps it until the new number is there, or until its person goes back. Before, moving `stable` back reached most of these PCs the next day.
- As with a version that failed here, the daily update loads the older version again each day and removes it again, for as long as the address names it. If it is not on the PC any more, that is a download each time.
- Whoever changes what the address names can still keep PCs from getting newer versions. Nothing tells a PC that a newer one exists elsewhere. After a month the base's updater says that no update came.
- Developer builds all have the number of the last release, so an older one of them is not noticed.
- `sudo bootc upgrade` by hand takes an older version, as before.
- At a shutdown in the middle of an update, on a PC with added packages, `bootc` does not name the loaded version. It is not compared then.
- Whoever has the signing key can sign anything ([threat model, R8](../../../docs/threat-model.md)).
