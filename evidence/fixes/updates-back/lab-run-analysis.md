# The analysis of the three failed checks of the first lab run (2026-12-15)

*Added after the analysis:* greenboot's own lines, which the test's journal filter had dropped, were read afterward from the
VM's kept journal ([greenboot-journal.txt](greenboot-journal.txt)). They show case 7's sequence as the analysts derived it from the
source: the trigger set for the locked 0.1.9 at the shutdown, then `GRUB kernel fallback detected` and `bootc rollback` at the next
start. The VM's greenboot is 0.16.6. The "no direct log evidence" limit below is therefore closed.

Three analysts, one per failed check, read the code of `0a90a9e` and the run's log (`vm-run.log`); a fourth tried to refute their conclusions. They worked read-only and did not start a VM. Their words, shortened only where marked.

## Case 1: a product defect, severity low

This is a small, cosmetic defect in TGOS's product code, not a bug in the test and not a lab effect. `reply()` in `tgos-failed-updates` echoes a piped answer with a plain `print(answer)` at line 535 and does not flush it. Python buffers stdout in blocks when stdout is not a terminal, and over ssh it is a pipe. So the "y" stays in the program's buffer while `back()` starts pkexec (line 575). pkexec writes its "Error creating textual authentication agent" line straight to fd 2. The test merges fd 2 into fd 1 with `2>&1` (`updates-back-test.sh:123`). That pkexec line therefore lands between the question (flushed at line 529) and the "y". The "y" only reaches the pipe when Python exits, together with "Nothing changed: pkexec could not get permission" (line 582). Each process writes its own bytes in program order. The order in which the two processes' writes reach the shared pipe is real write order but not the program's logical order, so a check across that boundary cannot trust it. The test's expectation, `updates-back-test.sh:239`, matches the program's own stated purpose: line 534 says the echo is there so that a log says what was answered, and the recipe's bash `reply()` (`60-custom.just:114-115`, HARN-11) has that property because `echo` writes at once. The Python port lost it. The other two runs of this question pass for clear reasons. Answer no (log 61): no other process writes. Root (log 94): `back-now` runs in the same process (lines 571-572) and shares the buffer. I reproduced log lines 77-79 exactly outside the VM, using the real `reply()` from 0a90a9e and a stand-in pkexec that writes to stderr. With `flush=True` the order is right. With stdout on a terminal the old code is already right.

**On a real PC:** Nothing a real PC does is wrong. The answer is read correctly. pkexec refused, so nothing changed: the program exited 127, the boot menu stayed `*0.1.9 | 0.1.8` (log 86-87), and the next start would boot 0.1.9, the version that was running. That is correct when permission is refused. The only effect is the order of lines in a captured log. It shows only when stdin is a pipe (so the answer is echoed) and stdout is a pipe or file, for example `echo y | ujust tgos-updates back 2>&1 | tee log`. The echoed answer then comes after anything pkexec writes, and after `back-now`'s own output when pkexec does grant permission, so a log could read "[y/N] Done. Restart ..." with the "y" below it. In the normal use, `ujust tgos-updates back` in a terminal (which is what `bazzite-rollback-helper:12` tells people to do), stdin is a terminal, so nothing is echoed. Stdout is also a terminal there, so Python flushes at each newline anyway.

**Proposed fix:** This is a one-token product fix in `image/files/usr/libexec/tgos/tgos-failed-updates:535`. Change `print(answer)` to `print(answer, flush=True)`. It keeps HARN-11's promise for every writer that comes after the question: pkexec's messages and `back-now`'s output as root under pkexec. Being more defensive, you could also call `sys.stdout.flush()` right before the `subprocess.run(["pkexec", ...])` at line 575. Leave the lab test unchanged, because it checks the intended property. The change is to the image, so it goes to `dev`, and `localhost/tgos:dev` has to be rebuilt (`lab/image-build.sh`) before the next run of `lab/updates-back-test.sh`. There is a test-only alternative if the image must not change: split `updates-back-test.sh:239` into `prog "$o" "Keep $SA and skip $SB? [y/N] "` and `has "$o" "^y$"`. That would stop checking that the answer is shown right after the question, so it is not recommended.

**A test that fails on the old code:**

```
Add to tests/test_failed_updates.py, which already defines SCRIPT and imports subprocess and sys. The test runs in a real subprocess, because capsys and monkeypatch cannot see how writes interleave at the file-descriptor level:

def test_an_answer_from_a_pipe_is_written_before_pkexec_runs():
    """Over ssh or into a log, stdout is a pipe, and pkexec (and back-now under it) write to the same stream: the echoed answer comes first (HARN-11)."""
    code = ("import importlib.machinery as m, importlib.util as u, subprocess\n"
            f"s = u.spec_from_loader('fu', m.SourceFileLoader('fu', {str(SCRIPT)!r})); fu = u.module_from_spec(s); s.loader.exec_module(fu)\n"
            "fu.reply('Keep 0.1.8 and skip 0.1.9?')\n"
            "subprocess.run(['sh', '-c', 'echo pkexec-said >&2'])\n")
    out = subprocess.run([sys.executable, "-I", "-c", code], input="y\n", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    assert out == "Keep 0.1.8 and skip 0.1.9? [y/N] y\npkexec-said\n"

I checked it against both versions of the program: it fails on 0a90a9e (the output is '... [y/N] pkexec-said\ny\n') and passes with flush=True at line 535 (the script is kept as [case1-order-repro.py](case1-order-repro.py); it expects `old.py`, `tgos-failed-updates` at `0a90a9e`, and `new.py`, the same with `flush=True`, beside it).
```

**Evidence named:**

- Log 77-79: `Keep 0.1.8 and skip 0.1.9? [y/N] ` is followed on the same line by pkexec's `Error creating textual authentication agent ... /dev/tty ...`, then `y`, then `Nothing changed: pkexec could not get permission ...`. Log 82 is the failed check; log 83-87 pass: the program says nothing changed, exits 127, does not say Done, and the boot menu is unchanged.
- lab/updates-back-test.sh:123: back() runs `gssh "printf '%s\n' '$1' | ${2:-} timeout 300 ujust tgos-updates back 2>&1; echo rc=\$?"`. stdin is a pipe, and stdout plus stderr go into one pipe. No tty is requested: lab/lib.sh:85-87 ssh_opts has no -t, and lab/vm-ssh.sh execs plain ssh. The 'no controlling terminal' line in log 77 confirms it.
- lab/updates-back-test.sh:239 expects the single fixed string "Keep $SA and skip $SB? [y/N] y" via prog/says (lines 64-70, grep -F over the merged output).
- image/files/usr/share/ublue-os/just/60-custom.just:109: `back` does `exec /usr/libexec/tgos/tgos-failed-updates back`, so the recipe's bash reply() at line 115 is not used for back. That bash reply() does `[[ -t 0 ]] || echo "$answer"`; echo writes immediately, and the comment at line 114 (HARN-11) states the purpose: show the answer after the question in a log.
- image/files/usr/libexec/tgos/tgos-failed-updates:529 prints the question with flush=True; line 534 `if not sys.stdin.isatty():  # an answer from a pipe is shown, so that a log says what was answered`; line 535 `print(answer)` without flush.
- tgos-failed-updates:575 `subprocess.run(["pkexec", SELF, *args], ...)` does not flush sys.stdout before the child starts. The child inherits fd 1 and fd 2 and writes its error at once. Lines 581-582 print the 127 message, which is also buffered and flushed at exit after the 'y'.
- tgos-failed-updates:571-572: as root, back() calls main([SELF, 'back-now', ...]) in the same process, with no second writer. That is why the same check passes in the root run (log 94: '[y/N] y') and in the 'no' run (log 61: '[y/N] n').
- tests/test_failed_updates.py:1119-1126 and 1496-1499: the stand-in run monkeypatches builtins.input and fu.subprocess.run and reads capsys, so it never sees ordering at the file-descriptor level. That is why the same words pass there (test at line 1551) and fail only in the VM.
- Reproduction outside the VM (the test is kept as [case1-order-repro.py](case1-order-repro.py); the other files of the analyst's scratch folder are not kept): the real 0a90a9e reply() with a stand-in pkexec that writes to stderr, stdout piped with 2>&1, gives exactly log 77-79. With line 535 changed to print(answer, flush=True) it gives '[y/N] y' and then pkexec's line. With stdout on a pty (ptyrun.py) the old code already gives the right order.

## Case 8: the analyst's verdict, a test expectation (the skeptic corrected it below), severity low

Case 8's only FAILED line (log 287) comes entirely from the boot order that case 7 left. Case 8 has no defect of its own. Case 7 ended with the skipped 0.1.9 as the first, default entry and the older 0.1.8 running: log 242 shows '0.1.9#fe1bff60fdd5 | *0.1.8#281381ca53df', and case 7 already reported it as FAILED at log 243 (check at updates-back-test.sh:368). Staging puts the new deployment in front and leaves the rest of the menu order alone. Case 5 shows this: '*0.1.8 | 0.1.9' (log 180) became '+0.1.9 | *0.1.8 | 0.1.9' (log 187). So case 8's daily update could only give '+0.1.10 | 0.1.9 | *0.1.8' (log 286). Nothing between log 242 and 286 changes the order. Script lines 377-400 build and publish the image, put the check in place and run uupd. TGOS's `before` hook (tgos-failed-updates:262-270) only writes a note. The `after` hook returns at tgos-failed-updates:392, because 0.1.10's digest is not on the list (log 274 lists only 0.1.9/user), so neither drop_loaded nor set-default runs. The expected prefix '+0.1.10 | *0.1.8' (script:401, compared by expect_state at :107-109) is correct only if case 7 had ended at '*0.1.8 | 0.1.9'; then the line would have read '+0.1.10 | *0.1.8 | 0.1.9' and passed. The check means the right thing ('the update loaded 0.1.10, which is on no list, while 0.1.8 runs'), but it also judges the entry behind the staged one. That entry is case 7's result, so one case-7 fault is reported twice. Every check about case 8's own behavior passed: 0.1.10 started and failed its health check 4 times (log 291-294). greenboot went back to 0.1.8, not 0.1.9 (log 295, 299). ostree dropped the inherited 0.1.9 entry when it wrote 0.1.10 into the boot menu (log 299 has two entries). TGOS noted 0.1.10 (log 303-306), and the next update's reload was removed (log 308-330).

**On a real PC:** On case 8's own path, a real PC does the right thing. Its next start boots the loaded 0.1.10, which is on no list (log 286: '+0.1.10' first). After the failed starts greenboot returns to 0.1.8 (log 295, 299), because ostree drops the stray 0.1.9 entry when it writes 0.1.10 into the boot menu. The daily update after that does not leave 0.1.10 loaded (log 307-330). The wrong behavior sits only in the state case 7 left: 0.1.9, which the person had left with `ujust tgos-updates back`, is the first entry while 0.1.8 runs (log 242/286). If no newer version had been published, that PC's next start would boot 0.1.9. That is case 7's failure (log 243), not case 8's, and its cause belongs to the case 7 analysis. The keep_out docstring (tgos-failed-updates:336-338) promises the opposite: "the next start runs what would have started without the update", which was 0.1.8 (log 223).

**Proposed fix:** No product change for case 8. The fix belongs to case 7's root cause: why 0.1.9 became the first entry after a locked finalization (log 242). The checks at updates-back-test.sh:368 and :401 then pass as written. Optionally, so that one fault gives one FAILED line, let updates-back-test.sh:401 judge only what case 8 claims: 0.1.10 is the loaded first entry and 0.1.8 runs. The entries behind it are left to case 7's check at :368. Replace line 401 with:
s=$(state); echo "--- boot menu: $s"
if [[ ( "$s" == "+$C" || "$s" == "+$C | "* ) && " $s " == *" *$A "* ]]; then ok "the daily update loaded the failing version $SC, which is on no list; $SA runs"
else bad "the daily update loaded the failing version $SC, which is on no list (expected '+$C' first and '*$A' running)"; fi
Without this change, the line-287 failure should be recorded as a consequence of case 7's failure (log 243), not as a separate finding.

**A test that fails on the old code:**

```
[case8-check.sh](case8-check.sh) puts the old check (expect_state's prefix rule with '+$C | *$A') and the proposed check side by side on menu strings. The old check FAILs on the run's actual state from log 286, '+0.1.10#72f7e5386bc2 | 0.1.9#fe1bff60fdd5 | *0.1.8#281381ca53df', and the new one passes it. Both still FAIL on the states that would mean a real case-8 fault: nothing loaded ('*0.1.8 | 0.1.9'), the skipped 0.1.9 loaded ('+0.1.9 | *0.1.8 | 0.1.9'), the wrong version running ('+0.1.10 | *0.1.9 | 0.1.8'), and 0.1.10 already booted ('*0.1.10 | 0.1.8'). On the product code, case 7's check at updates-back-test.sh:368 is already the test that fails on the current code (log 243). It is the one that must turn to ok once case 7's cause is fixed, and case 8's original check at :401 then passes with it.
```

**Evidence named:**

- log 223: before case 7, '*0.1.8#281381ca53df | 0.1.9#fe1bff60fdd5' (0.1.8 runs and starts next)
- log 242-243: after case 7's restart, '0.1.9#fe1bff60fdd5 | *0.1.8#281381ca53df' and its FAILED line. Case 7's check, updates-back-test.sh:368, already reports the order that case 8 inherits
- log 180 -> 187 (case 5): staging only adds the loaded deployment in front and keeps the rest in order, '*0.1.8 | 0.1.9' -> '+0.1.9 | *0.1.8 | 0.1.9'
- log 286: '+0.1.10#72f7e5386bc2 | 0.1.9#fe1bff60fdd5 | *0.1.8#281381ca53df' = '+0.1.10' in front of exactly the order of log 242
- updates-back-test.sh:377-400: between case 7's last check and :401, only image build and publish, the check file and one uupd run, so the test changes no boot order
- tgos-failed-updates:262-270 (before) only writes /run/tgos/loaded-before-UNIT; :389-393 (after_locked) returns 0 when the loaded digest is not on the list, and 0.1.10 is not on it (log 274), so drop_loaded (:448-461) and set-default are not reached
- updates-back-test.sh:107-109: expect_state checks a prefix of the menu, so '+$C | *$A' (:401) also requires that nothing stands between the loaded and the running entry. That is a claim about case 7's end state, not about case 8
- log 291-295: four failing starts of sha256:72f7e538..., then a healthy start of sha256:281381ca53df (0.1.8, not 0.1.9)
- log 299: '*0.1.8 | 0.1.10' has no 0.1.9 entry left: ostree dropped the non-booted 0.1.9 when it wrote 0.1.10 into the boot menu, and greenboot's way back reached 0.1.8
- log 300-337: every later check of case 8 passed (record by greenboot, list, the reload was removed, restart, Protected mode)

## Case 7: a product defect, severity high

This is a defect in TGOS's product code. The case 7 check is right. TGOS's lock worked: ostree wrote nothing at the shutdown, and the VM started 0.1.8 once. But that start then made the skipped 0.1.9 the default. The cause is greenboot, not bootc, ostree or TGOS's shutdown hook. greenboot 0.16.x has its own shutdown hook, `greenboot-set-rollback-trigger.service` (`ExecStop=greenboot set-rollback-trigger`, `RequiredBy=ostree-finalize-staged.service`, `After=ostree-finalize-staged.service`). It stops just before ostree's finalization and stores the staged deployment's image digest in grubenv as `greenboot_next_deployment_id`. It does not check whether the staged deployment is locked (`downloadOnly`). So at the case 7 shutdown it stored sha256:fe1bff... (0.1.9). At the next start GRUB booted 0.1.8, as TGOS intended. greenboot's `detect_grub_fallback()` compared the stored digest with the booted one (281381...), took the mismatch for a failed GRUB start (`BootState::GrubFallback`), and ran `handle_rollback(RollbackMode::Forced)`, which runs `bootc rollback`. Because 0.1.8 was already the default, `bootc rollback` moved the rollback entry to the top. That entry was the old, finalized 0.1.9 deployment from case 5, the same digest the person skipped. Result: "0.1.9 | *0.1.8" (log line 242). D-086 and its source notes never look at greenboot. The unit-test stand-in's `restart()` does not model greenboot either, which is why the unit tests passed. One limit: this log does not contain greenboot's own lines, because the case 7 journal filter drops them. The greenboot step comes from greenboot-rs v0.16.6's source (the VM's version) and the dev PC's greenboot 0.16.4 binary, which has the same messages. Nothing in TGOS reorders deployments at a start.

**On a real PC:** A real PC's next start boots the skipped 0.1.9, not 0.1.8. The sequence on a real PC: the person ran `back` (boot menu [*0.1.8, 0.1.9]). The daily update (bootc path) loads 0.1.9 again. The PC shuts down while uupd still runs, after rpm-ostreed has ended. TGOS locks the finalization correctly, so the first start runs 0.1.8. In that start greenboot runs `bootc rollback`, and 0.1.9 becomes the default. The same start's `record()` uses up and deletes D-085's note (tgos-failed-updates:168-170; log line 276). The following start then boots the old 0.1.9 deployment. Its `record()` finds the person's entry for the running version, that version starting next, and no note, so it takes 0.1.9 off the list (tgos-failed-updates:176-179) and logs "started healthy now; updates load it again". So `back` is undone without any warning: 0.1.9 runs, stays the default, and updates load it again. From the code, the same applies to a version that greenboot put on the list (D-036) whenever it is the rollback entry. That is the state after greenboot's own way back (log line 300 has that shape, "*A | X"): the failed version would become the default again. This needs only greenboot 0.16.x (shipped and enabled in the image) and a shutdown while the daily update runs on the bootc path. Nothing about it is specific to the VM.

**Proposed fix:** Smallest product fix, in tgos-failed-updates, at the next start, where greenboot's mistake can be seen:
(1) On the bootc lock path (after_locked, line 410), write the locked digest into D-085's note: `unchecked(digest(new))` puts the time and the digest on separate lines.
(2) In record(), read the note's digest before deleting it (lines 168-170). Call greenboot_said() first. If all three hold, put the running deployment back first with the command back_now already uses:
- the note names digest D,
- greenboot's GRUB line reads 'expected deployment D, booted <running digest>',
- the running deployment is not next_start(deps).
The call is `run(["ostree", "admin", "set-default", str(deps.index(running))], 120)`. Then re-read deployments() and log at warning level that greenboot took the version TGOS kept out at the shutdown for a failed start and that TGOS undid its `bootc rollback`.
This always runs after greenboot's rollback, because greenboot runs green.d after the GrubFallback arm (main.rs:298-349). It cannot hide a real GRUB fallback: a locked deployment was never in the boot menu, so greenboot's expected id equals the note's digest only in this case. *Review note (2026-12-15): this reason does not hold as step (1) is placed. The note is written at line 410, before `keep_out()` at 411, and stays when that fails, so it can name a deployment that ostree does write into the boot menu. The guard against a real fallback is the third condition: after a real fallback greenboot's `bootc rollback` makes the running deployment the next start, and the fix does not act. A fix must keep that condition, or write the digest only after `keep_out()` succeeds.* rollback-check.py already allows that command (test at tests/test_failed_updates.py:867-878).
Also:
- Amend D-086 with a decision record. Rejected alternative: clearing greenboot's grubenv keys (`greenboot_next_deployment_id`, `fallback`) at the shutdown would need the uupd drop-ins ordered `Before=greenboot-set-rollback-trigger.service`, writing greenboot's private keys, and /boot writable at shutdown.
- Teach the unit-test stand-in greenboot's trigger.
- Lab case 7: add greenboot's lines to the journals it reads ('rollback trigger' at the shutdown; 'GRUB kernel fallback|attempting rollback|Rollback to previous' in the next start's greenboot-healthcheck journal). After line 375, add a second restart that checks `expect_state "*$A | $B"` and `listed` contains "$B/user". Case 8's first check will pass once case 7 leaves 0.1.8 as the default.

**A test that fails on the old code:**

```
Unit test in tests/test_failed_updates.py.

Add a `restart_with_greenboot(pc)` helper that models greenboot 0.16:
- Before the restart, remember the digest of any staged deployment (locked or not) as `expected`. This is what set-rollback-trigger stores.
- Run restart(pc).
- If `expected` is set and differs from the booted digest: set pc.journal to greenboot's GrubFallback lines ('WARN greenboot > GRUB kernel fallback detected: expected deployment <expected>, booted <booted digest>' plus 'GRUB kernel fallback detected - new deployment failed to boot' plus 'Rollback to previous deployment completed successfully'), then apply `bootc rollback`: if the booted entry is first, move the second entry to the top; otherwise move the booted entry to the top.

The test, `test_greenboots_rollback_after_a_locked_update_does_not_start_the_skipped_version(fu, monkeypatch)`:
1. Set up `pc = on(fu, PC([dep(v('0.1.9'), BAD, booted=True), dep(v('0.1.8'), GOOD)]))`. Then run `ask(fu, monkeypatch, 'y')`, `fu.main(['x','back'])`, `restart(pc)`, `fu.main(['x','record'])`.
2. Assert `shutdown_after_bootc(fu, pc, BAD, v('0.1.9')) == 0`.
3. Set `pc.state, pc.service = 'running', True`, call `restart_with_greenboot(pc)`, then `fu.main(['x','record'])`.
4. Assert `pc.next_start() == GOOD`.
5. Call `restart(pc)` and `fu.main(['x','record'])`.
6. Assert that the booted digest is GOOD and `listed(fu) == [BAD]`.

On the old code, step 4 fails: next_start() is BAD, because record() only logs the GRUB line (tgos-failed-updates:181-183). Without that assert, step 6 fails too: BAD boots, and record() takes it off the list (176-179).

Lab: extend case 7 of lab/updates-back-test.sh with the second restart and its two checks (expect_state "*$A | $B"; listed contains "$B/user"). On the code at 0a90a9e, 0.1.9 starts there and the list is empty.
```

**Evidence named:**

- Log 218/223: before case 7, '*0.1.8#281381ca53df | 0.1.9#fe1bff60fdd5' (0.1.8 starts next; 0.1.9 is the old finalized rollback deployment from case 5).
- Log 233: bootc staged sha256:fe1bff... (0.1.9). Log 252: ostree-finalize-staged.service was started, which also starts greenboot-set-rollback-trigger.service (Requires). Log 254: TGOS locked the finalization. Log 256: ostree logged 'Not finalizing; deployment is locked for finalization'. So the boot menu on disk stayed [0.1.8, 0.1.9].
- Log 241-242: after the restart 0.1.8 runs (GRUB used the unchanged menu), but 0.1.9 is first, so it starts next. Log 276: D-085's note was used up and deleted in this start. Log 286: case 8 begins from '+0.1.10 | 0.1.9 | *0.1.8', which confirms 0.1.9 was still the default. Case 8's first FAILED is a side effect of this.
- greenboot unit, read on the dev PC (/usr/lib/systemd/system/greenboot-set-rollback-trigger.service): After=ostree-finalize-staged.service rpm-ostreed.service; ExecStop=/usr/libexec/greenboot/greenboot set-rollback-trigger; RequiredBy=ostree-finalize-staged.service. It is enabled in the TGOS image: evidence/M4/0.1.8/base/check-logs/6b-image.txt:297.
- greenboot-rs v0.16.6 (the project's public source at tag `v0.16.6`): main.rs:499-514 (SetRollbackTrigger stores get_staged_deployment_id() as greenboot_next_deployment_id with no check of the lock). handler.rs:75-96 (the id is bootc's .status.staged/booted.image.imageDigest). main.rs:223-248 detect_grub_fallback (expected != booted means fallback). main.rs:298-316 (GrubFallback arm: handle_rollback(RollbackMode::Forced)). handler.rs:151-187 (Forced skips the boot_counter guard and runs `bootc rollback`). main.rs:347-349 (green.d runs after that arm, so TGOS's record() runs after the rollback).
- TGOS tgos-failed-updates:407-416 and 335-360: the bootc path only locks the finalization (343) and leaves the staged deployment in place, so `bootc status` still names it at greenboot's ExecStop. keep_out() itself checks that bootc still names it (346-360).
- tgos-failed-updates:180-183: record() only logs greenboot's 'GRUB kernel fallback detected' line as 'not noted' and never corrects the order. Lines 367-374: the note holds only a time. Lines 171-179: a person's entry is removed when that version runs as the next start without a note.
- TGOS's code has no other reordering command that runs at a start: `ostree admin set-default` appears only in drop_loaded (461), back_now (624) and the ujust hold recipe (60-custom.just:172). tgos-update-kargs `apply` does nothing while stopping (lines 194-196). tgos-bootentries-finalize only rewrites GRUB's custom.cfg (src/tgos/bootentries.py).
- docs/decisions.md D-086 (from line 2345) and evidence/fixes/bootc-shutdown/source.txt never mention greenboot. evidence/fixes/updates-back/review-lab.md:111-117 notes that next_deployment_id is written 'at a shutdown with a staged deployment', but checked only cases 4 and 6. tests/test_failed_updates.py:898-902 restart() has no greenboot trigger, so test 690-703 (a person's skip holds) passes only on the stand-in.
- lab/updates-back-test.sh:368 checks that the first entry, the next start, is 0.1.8. That is exactly D-086's promise ('the next start runs what would have started without the update'), so the expectation is not too strict. The journal filter at 166-169 drops greenboot's lines, so this log cannot show the trigger or the rollback directly.

## The skeptic

- **case1**: agrees: True. I could not refute it. The analyst is right on the code, the log and the classification: a small product defect that only affects line order in a captured log.

What the log shows: log 77-79 has `Keep 0.1.8 and skip 0.1.9? [y/N] `, then on the same line pkexec's `Error creating textual authentication agent ...`, then `y`, then the 127 message. The FAILED line is log 82.

Why it happens:
- `tgos-failed-updates:529` prints the question with `flush=True`.
- `:534-535` echoes an answer that came from a pipe with a plain `print(answer)`. Over ssh, stdout is a pipe, so Python block-buffers it.
- `:575` starts `pkexec` with `subprocess.run` without flushing first. The child writes its error at once to the inherited fd 2.
- The test merges fd 2 into fd 1 (`lab/updates-back-test.sh:123`, `2>&1`; no tty: `lab/lib.sh:85-87` has no `-t`). So pkexec's line reaches the pipe first. The `y` follows only when Python exits, together with the `:582` message.
- `:239` expects the contiguous string `Keep 0.1.8 and skip 0.1.9? [y/N] y` (`says`/`prog` at `:64-70`, `grep -F`).

Why the other two runs pass: in the 'no' run (log 61) no second process writes. In the root run (log 94) `back-now` runs in the same process (`:571-572`) and shares the buffer.

Why this is a product defect: line 534 states the purpose ('so that a log says what was answered'). The recipe's bash `reply()` (`60-custom.just:115`, HARN-11 at `:114`) keeps that order because `echo` writes at once, but `back` execs the Python program instead (`60-custom.just:109`).

I reproduced it on my own. I loaded the real `reply()` from 0a90a9e, ran a stand-in for pkexec that writes to stderr, and piped the output with `2>&1`. That gives exactly log 77-79. With `print(answer, flush=True)` at 535 the order is `[y/N] y`, then the stand-in's line (the skeptic's own script, not kept).

Real PC: nothing is wrong. Permission was refused and nothing changed: rc=127 (log 81, 84), no 'Done' (log 85), boot menu `*0.1.9 | 0.1.8` unchanged (log 86-87), so the next start boots 0.1.9, the running version. In a terminal, stdin is a tty (no echo) and stdout is line-buffered.

The fix (`flush=True` at 535, optionally `sys.stdout.flush()` before 575) and the subprocess-level test that fails on the old code are correct. capsys and monkeypatch (`tests/test_failed_updates.py:1117-1126`, `1494-1500`) cannot see fd-level interleaving.

- **case7**: agrees: True. I could not refute it. It is a product defect: TGOS's lock interacts with greenboot's own shutdown hook. The test's expectation (`updates-back-test.sh:368`, D-086, keep_out docstring `tgos-failed-updates:336-338`) is correct, and the lab is not the cause.

Sequence, from the code:
1. **The shutdown.** `greenboot-set-rollback-trigger.service` is enabled through `ostree-finalize-staged.service.requires` (`evidence/M4/0.1.8/base/check-logs/6b-image.txt:297`). It was pulled in when finalize-staged started (log 252). Its `ExecStop` runs `SetRollbackTrigger` (greenboot `main.rs:500-512`). That stores bootc's `status.staged.image.imageDigest` (`handler.rs:67-96`) as `greenboot_next_deployment_id`, plus `fallback=1`, and never checks `downloadOnly`. bootc still named the locked deployment at that shutdown: TGOS's own `keep_out` re-check (`tgos-failed-updates:346-360`) needs exactly that, and log 254 shows it passed. So greenboot stored sha256:fe1bff (0.1.9). ostree did not finalize (log 256), so the menu on disk stayed `[0.1.8, 0.1.9-old]` (log 223).
2. **First start after the shutdown.** GRUB boots 0.1.8, its default (log 241). TGOS's custom.cfg only overrides the default for `next_entry` (`src/tgos/bootentries.py:644-648`). greenboot's `detect_grub_fallback` (`main.rs:223-246`) sees expected fe1bff ≠ booted 281381 and takes `GrubFallback` (`:298-316`). That calls `handle_rollback(Forced)` (`handler.rs:151-187`), which runs `bootc rollback`. Booted 0.1.8 was already first, so the swap puts the rollback entry, the old 0.1.9 from case 5, first. Result: `0.1.9 | *0.1.8` (log 242). greenboot then clears `next_deployment_id` and `fallback` (`main.rs:307-310`). Only after that does green.d run `record()` (`main.rs:347-351`). `record()` deletes D-085's note (`tgos-failed-updates:168-170`; log 276) and only logs the GRUB line (`:181-183`). Nothing in TGOS reorders the menu at a start: `set-default` appears only at `:461`, `:624` and `60-custom.just:172`.
3. **Second start and later.** GRUB boots the first entry, the skipped 0.1.9 (fe1bff). No grubenv key overrides it: both were cleared and `boot_counter` was never set. greenboot sees a NormalBoot: the trigger is gone, and the previous start's journal says 'Rollback to previous deployment completed successfully', not the 'Rollback successful' that `main.rs:214` looks for. `record()` finds the person's entry for the running version, that version starting next, and no note. So it removes 0.1.9 from the list (`:176-179`). 0.1.9 stays the default from then on. The person's `back` is undone, with only a journal line.

Log 286 confirms that 0.1.9 was still the default before case 8. I checked that the greenboot source strings match the installed 0.16.4 binary. Neither D-086 nor `review-lab.md:111-117` nor `review-lab-case7.md` considers greenboot at a locked shutdown. The stand-in `restart()` (`tests/test_failed_updates.py:898-902`) has no greenboot step, which is why test 690-703 passes.

Limits:
- **No direct log evidence.** This log has no greenboot lines for that start: the filters at `updates-back-test.sh:166-171` drop them, and case 7 never reads its own start's journal. The mechanism comes from code, but it is the only writer of the boot order in that start, and it matches log 242 exactly.
- **Wording.** The 'next start' that boots 0.1.9 is the second start after the shutdown. The first one runs 0.1.8, as intended.
- **How often.** The window is narrow: a shutdown during the update on the bootc path (E-173's case).

The proposed fix is sound. It keys on the note's digest equaling greenboot's 'expected deployment D' and on the running deployment not being the next start, then runs `ostree admin set-default`. The unit test fails on the old code at `next_start()`.

- **case8**: agrees: False; corrected verdict: product_defect (a side effect of case 7's defect, not a fault of its own. The expectation at updates-back-test.sh:401 is correct; no test change is needed). The analyst's mechanics are right; the label is wrong.

What the analyst got right:
- Log 286, `+0.1.10 | 0.1.9 | *0.1.8`, is exactly the order of log 242 with the staged entry in front. Staging only prepends, as in case 5 (log 180 → 187).
- Nothing between `updates-back-test.sh:377` and `:401` changes the order. `before` (`tgos-failed-updates:262-271`) only writes a note. `after_locked` returns at `:392`, because 0.1.10 is not on the list (log 274).
- Every other case-8 check passes (log 291-337). After 0.1.10 was finalized and failed, greenboot went back to 0.1.8 (log 295, 299). The stray 0.1.9 entry is gone by then (log 299).

Why the label is wrong: the expectation is not too strict. `expect_state` (`:107-109`) demands `+$C | *$A` as a prefix. On a correct product, case 7 ends at `*A | B` (D-086; keep_out docstring `:336-338`; check `:368`). Staging then gives `+0.1.10 | *0.1.8 | 0.1.9`, which passes `:401` as written. The analyst says this too ('the checks at :368 and :401 then pass as written'). So the failure at log 287 has one cause: case 7's product defect, with greenboot's `bootc rollback` at the first start after the locked shutdown leaving 0.1.9 as the default. It is not (b), not a wrong or too-strict expectation in the test.

The optional loosening of `:401` is not a fix. It only avoids reporting the same fault twice, and it would stop case 8 from checking that nothing stands between the loaded and the running entry. The right action is to record log 287 as a consequence of log 243 and fix case 7.

On the real PC: case 8's own path does nothing wrong. The wrong state (0.1.9 as the default while 0.1.8 runs) is case 7's.
