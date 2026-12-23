# Independent review of case 7 of lab/updates-back-test.sh (first version, before the fixes below)

Checked: `bash -n` passes (shellcheck is not installed here); tests/test_failed_updates.py: 148 passed. Mutation: in a scratch copy
of the repository we changed the words "It does not start" in the program: the pairing test fails (and 3 others). Upstream read:
uupd.service and drv/system/system.go (ublue-os/uupd main), ostree-sysroot-deploy.c (ostree main).

## Verified, no finding
- Quoting through `gssh '...'`: the single-quoted local string reaches the VM's shell intact; `\"status\"` etc. sit inside the remote
  double quotes and become plain `"` for python; `{}`, `$(seq ...)`, `${d:-nothing}` are expanded remotely, as in case 2.
- printf: the remote shell gives `ExecStart=/bin/sh -c "/usr/bin/uupd --log-level=debug --json; exec /usr/bin/sleep 900"`. systemd reads
  the quoted text as one word; the `;` is only a separator when it is a word of its own. No `%` or `$` in it. An empty `ExecStart=` resets
  the list in a drop-in, also for Type=oneshot; the later `99-` file in /run sorts after 10-/20-/30-, so ExecStartPre (`before`) and
  ExecStopPost (`after`) stay. `uupd --log-level=debug --json` is upstream's own ExecStart.
- `bootc status --format=json` fields `staged.image.imageDigest` and `booted.incompatible` are the ones uupd reads (system.go lines 22-35).
- ostree's message is exact: "Not finalizing; deployment is locked for finalization" (ostree-sysroot-deploy.c:4089, `ot_journal_print`,
  LOG_INFO, printed only when staged exists and is locked). `-o cat` shows it.
- Nothing between `systemctl stop rpm-ostreed.service` and `systemctl reboot` asks rpm-ostree (only `systemctl is-active`, then the
  boot_id read). `bootc status` reads ostree directly.
- Cannot pass without E-173's path: the pass needs the program's "It does not start: ... ostree was told not to write it" (only the
  bootc path says it, `after_locked` read-by bootc), ostree's "Not finalizing", and A running with B in the menu. If the service were
  started again by D-Bus before the shutdown, the program takes the rpm-ostree path and says "It was removed again": the case fails
  visibly, it does not pass by accident.
- Stand-in: `lab_words` finds kind `journal_before` for `o=$(journal_before)` and the other `o=$(gssh ...)` lines carry no `prog`, so
  they drop out; (case, kind) pairs match `said`. The `restart(pc)` helper drops a deployment with `finalization-locked`, which is what
  the lab's expect_state checks. The pairing assert `[1..7]` and the `no` count of 2 are right (case 7 adds no `lacks`).
- reboot_wait with a held updater: the hold is `sleep`, killed at once by SIGTERM; the 600 s TimeoutStopSec is only a bound for
  `after` (its waits end within 230 s). 120 x 5 s is enough.

## Findings

**F1 (medium) lab/updates-back-test.sh:160 (`journal_before`) and the use after case 7: `journalctl -b -1` assumes a persistent journal.**
Nothing in the repo or the lab shows that the VM keeps /var/log/journal (journald's default `Storage=auto` keeps it only if the
directory exists; image-validate.sh uses `-b -1` once, with `2>/dev/null` and no check). If the journal is volatile, the case fails
with "no 'It does not start'" and "no 'Not finalizing'" although E-173's path ran, and the failure text blames the program.
Fix: before the restart, print `ls -d /var/log/journal; journalctl --disk-usage` (or after it, `journalctl --list-boots | wc -l`), and in
`journal_before` print a clear "--- no journal of the previous start" line if `-b -1` fails; or have the case set up persistence first
(`sudo mkdir -p /var/log/journal; sudo systemctl restart systemd-journal-flush` or `journalctl --flush`) as part of the step, and say so.

**F2 (low) lab/updates-back-test.sh:~354 (the `says "Not finalizing ..."` line): the negative is not checked.**
`journal_before`'s grep matches `inalizing`, so a "Finalizing staged deployment" line (the lock did not hold) would be in `$o`, but only
`expect_state` would catch it. Add `lacks "$o" "Finalizing staged deployment" "ostree did not finalize it"`. This adds one `lacks`, so the
pairing test's "sum(len(no)) == 2" becomes 3; its stand-in output does not contain that text, so it still passes.

**F3 (low) lab/updates-back-test.sh:~332-336 comment: says "ExecStartPost, a drop-in in /run" and then says it is not ExecStartPost.**
The first sentence of the comment block ("The lab holds the updater after its update (ExecStartPost, ...") contradicts the last one
(a shell after uupd's command). Reword the first to "(a shell after uupd's own command)".

**F4 (low) lab/updates-back-test.sh, the printf of the drop-in: the lab hard-codes uupd's command.**
If the image's uupd.service has another ExecStart (arguments or path), the case runs a different command than the unit and says nothing.
Fix: check first `systemctl cat uupd.service | grep -qx 'ExecStart=/usr/bin/uupd --log-level=debug --json'` and print it, or read
`systemctl show -p ExecStart --value uupd.service` and build the hold from its `argv[]=`. Also print `systemctl cat uupd.service` into
vm.txt so a reader sees the drop-ins in effect.

**F5 (low) the wait loop and the stop: a window before the restart, and a long hang.**
(a) Between `systemctl stop rpm-ostreed.service` (inside the same gssh) and the actual `systemctl reboot` (two ssh round trips later in
`reboot_wait`: first a boot_id read, then the reboot) anything that asks rpm-ostree over D-Bus (an `rpm-ostree-countme` timer, a Plasma
Discover) starts the service again. This fails the case visibly (see above) but it would be a false negative. Fix: put the restart in
the same gssh after the stop (`systemctl reboot --no-block`) or have `reboot_wait` accept an optional command; or at least print
`systemctl is-active rpm-ostreed.service` once more right before. (b) The loop has no outer timeout: 360 x 5 s = 30 min plus bootc's own
time; fine, but if uupd fails early and bootc has nothing staged (for example `bootc upgrade` finds B already deployed as rollback and
"No changes"), the case waits 30 min, then prints "nothing" and goes on to restart; the failure text is "bootc loaded the newer, skipped
version", which is right. Info only: case 2 already depends on the same behaviour of bootc with B in the rollback slot.

**F6 (low) "with E-174's PR" in DEVELOPMENT.md (E-173 row), evidence/fixes/bootc-shutdown/README.md and updates-back/README.md.**
In DEVELOPMENT.md E-174 is the Anaconda-flags experiment (KI-52, D-087), which has nothing to do with this test. If the PR carrying
case 7 is that branch's, the sentence reads as if the Anaconda change contained it. Say "with the PR of this commit" or name the PR when
it exists, and do not number it by an experiment of another line of work. (The E-173 row also says "[UNTESTED]; case 7 ... not run": good.)

**F7 (info) the D-085 note check relies on `record` having run at the next start.**
`record` runs from greenboot's green.d (`50-tgos-failed-updates`); the case reads the file after `is-system-running --wait`, the same
assumption as case 5's "comes off the list at its healthy start". If greenboot's check is red the file stays and the case fails with
"the note: still there"; the text could say "(record runs at a healthy start)". No change needed.

**F8 (info) `bootc: compatible` precheck** only reads `booted.incompatible`; uupd also looks at `staged.incompatible` (system.go
BootcCompatible). After case 6 nothing is staged, so equal. Fine.

## Verdict
ready with low findings (F1 is the one to handle before the first VM run: it can turn a pass of E-173's path into a failure; the rest are
wording and extra checks).

## How each point was handled

The reviewer (another model instance, given the code and not the author's conclusions) wrote the text above; this table was added by
the author.

| Point | Handling |
|---|---|
| F1 | Fixed. Before the restart the case checks that the journal of the start before is kept (`journalctl -b -1 -n 1`), and fails with "the VM keeps the journal of a start after it ends" if not. `journal_before` prints "--- no journal of the start before this one" when there is none, so a missing journal is not read as the program's fault. Setting up persistence in the case was not done: it would change the VM between cases. |
| F2 | Fixed: `lacks "$o" "Finalizing staged deployment"` (ostree-sysroot-deploy.c, the message of a finalization that starts). `journal_before` now greps `inaliz`, so "Finalized deployment" would show too. The pairing test counts 3 `lacks` now. |
| F3 | Fixed: the comment no longer names ExecStartPost first. |
| F4 | Fixed: the case prints the unit's `ExecStart=` line and checks it is `ExecStart=/usr/bin/uupd --log-level=debug --json`, the command the hold runs. |
| F5 (a) | Fixed: the stop of rpm-ostree's service, the boot id and `systemctl reboot --no-block` are one ssh command; `reboot_wait BOOT_ID` only waits. (b) left as is (info). |
| F6 | Fixed: the records say "after PR 69 merged" instead of naming another experiment. |
| F7, F8 | Info, no change. |
