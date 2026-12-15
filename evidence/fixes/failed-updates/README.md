# A version that greenboot took back is not loaded again (2026-12-15, UNIT)

`DEVELOPMENT.md` E-081, decision [D-035](../../../docs/decisions.md#d-035), known issue KI-53. Done in a cloud container without a
VM, a lab or a TPM, on `dev` at `f4b2576`. Everything here is UNIT, and greenboot's behaviour was read in its source, not seen.

**The fault.** greenboot, which Bazzite ships and enables, takes a new version back by itself after four failed starts, or when GRUB
had to start the previous one (VIRTUAL with 0.1.7, [fallback.txt](../../M5/0.1.7/fallback.txt)). The daily update (`uupd`) follows
`stable`, which still names the failed version, so it loads that version again the next day, and after the next restart the PC goes
through the failed starts once more. That repeats every day until the user runs `ujust tgos-updates hold`, which also stops every
later version, security fixes included. The guide said so ([install-and-recovery.md](../../../docs/install-and-recovery.md) §6); no
test had looked at it.

**Now.** `image/files/usr/libexec/tgos/tgos-failed-updates`:

- `record`: greenboot runs it after every healthy start (`/usr/lib/greenboot/green.d/50-tgos-failed-updates`). If greenboot said in
  this start that it went back, the digest of the version it left goes on `/var/lib/tgos/failed-updates.json`. A listed version that
  has now started healthy comes off the list.
- `before` and `after`: drop-ins of `uupd.service` and `uupd-manual.service` (Bazzite's daily update and its updater app) run them
  around every update. If the update loaded a listed version for the next start, `rpm-ostree cleanup --pending` removes it again,
  and the journal says why. What was loaded before the update (by hand, to try it once more) stays.
- The PC keeps following `stable` and its signature rule. The next version that is published has another digest and is loaded as usual.
- Nothing in it can fail a start or an update: the hook ends with `|| true`, the drop-ins use `-`, and the program catches every error.

**How it knows.** greenboot 0.16.4 to 0.16.7 write "FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back." (or
"GRUB kernel fallback detected ...") into the journal of that start, and into `/etc/motd.d/boot-status` before they run `green.d`
([greenboot-source.txt](greenboot-source.txt), read in the tags of github.com/fedora-iot/greenboot-rs). The file stays from start to
start, so it counts only while it says "in progress"; the journal of this start always counts. The version greenboot left is the next
start's second choice after the running one (greenboot made the running one first), or the first if it could not change the order.
The base of 0.1.7 has greenboot 0.16.4 and that of 0.1.8 0.16.6 (`evidence/M4/0.1.8/base/logs/compare/userspace.txt`). The image
build stops on any other greenboot version until a person has read it (`image/build/build.sh`).

## Results

- `tests/test_failed_updates.py`: 24 tests with a stand-in for `rpm-ostree` and `journalctl`. The deployments have the keys of
  rpm-ostree 2026.3's JSON ([helper.txt](../../M4/0.1.7/helper.txt), the list of keys). Among them: three days of updates that
  offer the failed version end with the good one as the next start; without the list the failed version starts next (the old
  behaviour); the next published version is loaded; a version loaded by hand before the update stays; a retry of the update
  after an error still removes it; an unreadable list skips nothing; a removal that does not work is reported; an old message of
  the day does not count; errors never reach greenboot or the updater.
- [mutants.txt](mutants.txt): 13 changes to the program, each noticed by at least one test. On `dev` before this change the file
  fails (the program, the hook and the drop-ins are not there). [mutants.py](mutants.py) repeats it.
- The whole suite: 2118 passed, 50 skipped ([whole-suite.txt](whole-suite.txt)).

## Not shown

- A real way back with the program in place: a VM where a new version fails greenboot's check under the same address that the PC
  follows, then `uupd.service`, then the next start (VIRTUAL). `lab/image-update-test.sh fallback` cannot show it as it is: it
  moves the VM to another tag (`tgos:0.1.7`), and greenboot's way back restores the old tag, so uupd finds nothing to load there.
- That greenboot's binary in the base prints these words (only the source was read; building greenboot here was not allowed), and
  that `green.d` runs where it can reach `rpm-ostree status` (D-Bus) during the start.
- Bazzite's updater app with uupd's "notify-staged" setting on would say "System Update Ready" before the version is removed again.
  It is off by default in uupd 1.5.9 (the base's version).
- A version that failed for a passing reason (a watchdog restart, for example) is skipped until a newer one is published or the user
  loads it by hand: `sudo bootc upgrade`, or `sudo rpm-ostree upgrade` with local rpm-ostree changes **[UNTESTED]**.
