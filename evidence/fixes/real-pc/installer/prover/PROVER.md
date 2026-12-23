> Written on 2026-12-15 by an independent tester that did not write the code; only words about who did what changed since. The test ran in a cloud container without VMs, a lab or a TPM, so its results are UNIT or THEORETICAL. Paths to logs and scripts are relative to this folder; other paths are relative to the repository's root. What was fixed after it is recorded in HANDOFF-0.1.8.md and the experiment log.

# Result of the independent test: installer (TGOS 0.1.8, branch `claude/project-thread-thmbd0`, commit `bb04c6c`)

Levels: **UNIT** (tests, scripts, real files and processes in this container) and **THEORETICAL** (read in the code or in the
sources of Anaconda 45.30, simpleline 1.9.2 and util-linux). Nothing here is VIRTUAL or PHYSICAL: this container has no VM,
no UEFI firmware, no RTC and no TPM. Raw output is in `logs/`, the tester's own scripts in
`attack/`.

## 1. Verdict

**good.**

The clock section did what the record says in every case I could build. I used my own stand-ins, not the part's. I tried
a chip on UTC, chronyd never in sync, no network, a missing RTC, a missing `hwclock`, `chronyc` or `systemctl`, a chip that
refuses writes, no `/etc/adjtime`, a missing zone file, a zone east of UTC, and Anaconda's clock floor. The section never
stopped an installation, because it always ended with exit 0. It wrote a wrong time only in cases that need a broken premise:
a clock floor more than 15 minutes after the start, or `date -s` refused to root.

The key-file section on a real FAT32 file system (fusefat) never touched Windows' files. That held on a full partition, a
read-only one and one with odd names on it.

The password rule and both add-ons match Anaconda 45.30's own code paths. The GUI rule blocks an empty password on every
visit to the page. Text mode gets TGOS's page.

The 25 new cases and the 3 changed tests fail on the old code. I repeated the part's 48 planted faults, and all 48 were
caught.

All six findings are low. One is a test gap: the tests accept an `hwclock` call that the real program refuses. One is a
documented gap with a concrete fix (`%onerror`). One is a judgement case: Windows keeping its chip on UTC.

## 2. Findings

### F1 (low): the tests accept an `hwclock` call that the real `hwclock` refuses

- **Where:** `tests/test_installer.py:54` (the stand-in `hwclock`), which guards `image/installer/clock.ks:48`.
- **Problem:** The stand-in writes the chip whatever the options are. util-linux refuses `--noadjfile` without `--utc` or
  `--localtime` (`sys-utils/hwclock.c:1546`). Take a change that drops `--localtime` from `clock.ks:48`. On every PC that
  change leaves UTC from Anaconda's own step in the chip, which is exactly fault E-064. Yet all 25 tests still pass.
- **Proof:** (UNIT) `logs/mutant-no-localtime.txt`. A copy of the tree with
  `TZ=$ZONE hwclock --noadjfile --systohc` gives `25 passed in 1.67s`. The real program (util-linux 2.39.3):
  `hwclock --noadjfile --systohc --test` prints `hwclock: With --noadjfile, you must specify either --utc or --localtime`.
- **Fix:** Let the stand-in check its arguments like util-linux does. With `--noadjfile` it must require exactly one of
  `--utc`/`--localtime`, and it must refuse unknown options. Or assert the exact command line, as the test already does for
  the order of `stop chronyd`, `date -s` and `hwclock` (`test_installer.py:161`).

### F2 (low): a Windows that keeps its chip on UTC gets local time written into the chip

- **Where:** `image/installer/clock.ks:24` and `:41-49`.
- **Problem:** Some people set Windows to keep the chip on UTC (`RealTimeIsUniversal=1`), as Linux dual-boot guides
  recommend. Anaconda still says LOCAL, because it found Windows. When the network time is known, the section writes local
  time over the UTC chip. Windows is then off by the zone's offset until it syncs again. The script has the information to
  see this case: `start`, the chip's time at the start, is within a minute of the network's time. It still follows
  Anaconda's guess.
- **Proof:** (UNIT) `logs/clock-attacks.txt`, case `B-utc-chip-windows-network`: the chip goes from
  `+0:00` to `-6:00`. Without a network (case `C`) the chip stays at `+0:00`.
- **Weight:** Not a regression in the end state. The installed TGOS has `rtcsync` and `LOCAL` and would write local time
  itself at its first start with a network (THEORETICAL; the same holds for 0.1.7). 0.1.8 only does it earlier, so that
  also a PC that never starts TGOS with a network gets it.
- **Fix:** Either leave the code as it is and add one line to the guide (§3, "The clock"): `sudo timedatectl set-local-rtc 0`
  plus Windows' own setting are the way for such PCs. Or, when the network time is known and `|start - boot| <= 60`, write
  nothing and log "the chip was on UTC already".

### F3 (low): an installation that fails after Anaconda's clock step leaves UTC in the chip; `%onerror` could repair it

- **Where:** `image/installer/clock.ks:19-21`. The gap is the record's own "Not shown" line ("If the installation stops
  between Anaconda's step for the clock and TGOS's section").
- **Problem:** `ConfigureHardwareClockTask` (`hwclock --systohc --local`, which writes UTC in the installer) runs in the queue
  "os_config" (`pyanaconda/modules/boss/installation.py:453`). The `%post` scripts run much later (`:622`). In between come
  users, add-ons, initramfs, FIPS, the realm and the kickstart files. Then comes bootc-image-builder's own
  `%post --erroronfail` (bootc switch), which is the first `%post` of the kickstart: pykickstart lists it before
  `tgos-ks-clock` (`ks/`). If any of these fails, the clock section never runs, and a PC with Windows
  keeps UTC in its chip.
- **Proof:** (THEORETICAL, Anaconda 45.30 source) After a fatal error Anaconda runs `%onerror` scripts:
  `pyanaconda/exception.py:245` (`_run_kickstart_scripts` in `postWriteHook`) and `pyanaconda/core/util.py:629-644`
  (`ipmi_abort` calls `runOnErrorScripts`).
- **Fix:** Add an `%onerror` section to `clock.ks`. If `/mnt/sysroot/etc/adjtime` says `LOCAL`, it runs the same code as the
  `%post`. Otherwise it does nothing, because a failure before Anaconda's step has not touched the chip. Without this
  condition it would write UTC on a PC whose adjtime is not written yet. Keep it non-fatal and without `--erroronfail`.

### F4 (low): a key file that is not the key stays when the copy fails

- **Where:** `image/installer/interactive.ks:56-60`.
- **Problem:** Take an EFI partition that already holds `TGOS-KERNEL-KEY.cer` with other content, and a `cp` that fails
  (full or read-only partition). The section warns in `/root/tgos-ks-key-file.log`, which nobody reads, and leaves the
  foreign file under the key's name. The guide (§2 step 5, "Without the password") then sends the person to enrol exactly
  that file. This adds to the menu test's point "a person can be led to enrol a wrong key" (HANDOFF §3).
- **Proof:** (UNIT, real FAT32 through fusefat) `logs/keyfile-attacks.txt`, case 2: `cp: error
  writing '…/TGOS-KERNEL-KEY.cer.new'`, `WARNING`, then `key file: NOT the key`. Windows' files are unchanged in every case.
- **Fix:** In the `else` branch, also run `cmp -s "$KEY" "$FILE" || rm -f "$FILE"`, so that no wrong file is offered under the
  key's name. Make the same change in `sync_key_file` (menu part).

### F5 (low): the lab's install test does not show the two new logs

- **Where:** `lab/image-install-test.sh:65`.
- **Problem:** The test prints `tgos-ks-mok.log` and `tgos-ks-bootentries.log`, but not `tgos-ks-clock.log` and
  `tgos-ks-key-file.log`. A release run of 0.1.8 therefore leaves no record of whether the clock and the key file came out
  right. HANDOFF §4 "Missing" already names this; it is confirmed here.
- **Proof:** (UNIT) `grep -n "tgos-ks-" lab/*.sh` shows only the mok, bootentries and update-source logs.
- **Fix:** Add `sudo cat /root/tgos-ks-clock.log /root/tgos-ks-key-file.log` and `ls -l /boot/efi/TGOS-KERNEL-KEY.cer` to the
  step "what the installer produced".

### F6 (low, THEORETICAL): "any fault in it is caught" holds for the page's `refresh()` only

- **Where:** The record, §3 table, row "spoil the finished installation", and
  `image/installer/product/usr/share/anaconda/addons/org_tgos_kernel_key/gui/spokes/kernel_key.py:42` and `:52-66`.
- **Problem:** Anaconda's `collect()` catches only `ImportError` while it loads add-on pages (`pyanaconda/core/util.py:772`).
  Any other error at import time stops the installer at its start. Two lines run at import or setup time:
  `postForHub = None if flags.automatedInstall …` in the GUI, and `completed`, which reads `flags.ksprompt`, in the text
  pages. A fault while the `.glade` file loads happens inside Anaconda's handler for "Reboot System". With Anaconda 45.30
  none of this happens, as the VM records show. A future Anaconda that renames one of these names would not start, instead
  of losing the page.
- **Fix:** Reword the claim to "a fault while the page is filled". Optionally read the flags with
  `getattr(flags, "automatedInstall", True)` and `getattr(flags, "ksprompt", False)`, so that an unknown Anaconda means "no
  page" rather than a crash.

## 3. HANDOFF section 3, and the attack points of Appendix A

HANDOFF §3 lists nothing for the installer ("no prover ran"). Here is the answer to each attack point of Appendix A, and to the
open lines of §4.

| Point | Answer | Proof |
|---|---|---|
| Install from the changed ISO like a newcomer, in a VM, next to Windows and on an empty disk | **not testable here** (no KVM) | |
| Does the key notice appear, and is it readable? | **not testable here** (needs a GUI installer). The code shows it only if the installed key is in `MokNew` (`kernel_key.py:36-39`), which matches the part's screenshot | THEORETICAL |
| Can the notice block or break an installation: no screen | **refuted.** Without a GUI Anaconda runs the text pages. A person who never presses "Reboot System" stays on Anaconda's own last page, as with 0.1.7 | source: `pyanaconda/ui/gui/__init__.py:823-886`, `anaconda.py:40-72` |
| … text mode | **refuted.** The text page comes before the installation, only with Secure Boot on and with a person there (`completed` is checked when the text UI is set up, `pyanaconda/ui/tui/__init__.py:186-207`). Its input: Enter goes on, `q` quits, everything else is refused (simpleline `input_manager.py:194-206`) | THEORETICAL; the engineer's tests (UNIT) |
| … the time limit | **refuted.** The timers use GLib's monotonic seconds, so the clock section's `date -s` does not move them. A fault while the page is filled means no page plus an idle "continue" | THEORETICAL; tests |
| … a second screen size, German | **not testable here.** The text is English only, in every language (an open question, HANDOFF §7). The letter size follows the window (`px = max(13, …)`) | |
| Clock: chip on UTC | **confirmed as designed, see F2.** Without a network the chip stays on UTC. With a network it gets local time | `logs/clock-attacks.txt` B, C |
| Clock: chronyd never in sync | **holds.** The chip goes on as Windows left it | `logs/clock-attacks.txt` D |
| Clock: no network | **holds**, also with Anaconda's clock floor (floor at 60 s: `-6:00`) | `logs/clock-attacks-2.txt` K1 |
| Clock: the script fails | **holds.** It always exits 0, never stops the installation, and warns. Missing `hwclock`/`chronyc`/`systemctl`, a refusing chip and no RTC at all were tried. Under `set -e` (which Anaconda does not use) it stops early, but without `--erroronfail` that is harmless | `logs/clock-attacks.txt` F-H, N; `logs/clock-attacks-2.txt` F2, F3 |
| Clock: chronyd in sync, then Anaconda's `hwclock --hctosys` puts the clock back | **refuted in practice.** In my rig the section would write a wrong time (case E: `-12:00`) if chronyd still said "Normal". The part's VM journal shows chrony 4.9 going to "Can't synchronise" after a backward jump (`new-order-of-the-real-pc.txt`) | UNIT + VIRTUAL record |
| Clock: Anaconda's floor applied more than 15 minutes after the start | a wrong time would be written (`-7:53`), but Anaconda applies the floor only once, in `time_initialize`, right after the first disk scan (`pyanaconda/timezone.py:57-95`; 43 s in the VM journal) | `logs/clock-attacks-2.txt` K2, THEORETICAL |
| Administrator forced to have a password, also when going back | **confirmed** for the GUI: without `empty` the switch is set and greyed (`pyanaconda/ui/gui/spokes/user.py:375-381`). The empty-password check cannot be waived as long as a user name is there (`:614-618`, `:569`). For text mode: Anaconda's text page ignores the rule (`pyanaconda/ui/tui/spokes/user.py:222-230`, `:284-292`). TGOS's page comes after the overview, so there is no way back to change it. `PasswordDialog.run()` returns a crypted password (`tuiobject.py:209-310`), so `is_crypted=True` is right. Root never had `empty`, and an empty root password leaves root locked (`root_password.py:107-110`) | THEORETICAL; tests |
| Unattended LAB ISO and the other fragments unharmed | **confirmed.** Both kickstart texts, built with `lab/image-iso.sh`'s own functions, pass `ksvalidator -v F46`, old and new alike. The new text only adds the clock `%pre`, the `%post --nochroot`, `xconfig --startxonboot` and the key-file `%post`, and nothing becomes fatal. The unattended ISO does not get `product.img` (`lab/image-iso.sh:239` finishes only the interactive one). `xconfig` wins over the text-mode default (`startup_utils.py:663`) | `logs/ksvalidator-*.txt`, THEORETICAL |
| §4: key file on a full / read-only / shared EFI partition | **holds**, except F4. Windows' files were unchanged in all 8 cases. A folder named like the key or the temporary file only ends in a warning | `logs/keyfile-attacks.txt` |
| §4: the record's claims against its raw logs | **confirmed.** 0.1.7: UTC 65 s after the step (08:14:19 → 08:15:24), then every 11 minutes, Anaconda at 08:30:54. 0.1.8: 09:23:15 UTC, 09:23:18 back to -6:00, restart at 09:53:43, 30 minutes after "shown" at 09:23:41. Without a network: the floor and a chip that goes on | the files in `evidence/fixes/real-pc/installer/` |
| §4: tests fail on the old code, 48 of 48 faults caught | **confirmed** (17 failed and 11 errors on the old code: 25 + 3; the 48 faults repeated with the part's `mutate.py`: `48 faults, 0 not noticed`) | `logs/new-tests-on-old-code.txt`, `logs/mutations-repeat.txt` |

## 4. Tested and not tested

**Tested (UNIT unless marked):**

- The installer tests on the new tree: `tests/test_installer.py`, `tests/test_interactive_iso.py` and
  `tests/test_hands_on.py` give 75 passed and 1 skipped (German messages missing). The ISO tests ran too, after
  `xorriso`, `cpio`, `isomd5sum` and `fdisk` were installed. Log: `logs/new-tests.txt`.
- The new tests on the old code (`5c9b454`): 17 failed and 11 errors.
- The 48 planted faults again, and one more of my own (F1).
- `clock.ks` with my own rig (`attack/clockrig.py`, `attack/clock_attacks*.py`). The real coreutils, `sed` and `grep` are
  used, together with stand-ins that keep the real time and the installer's clock apart and model the kernel's 11-minute
  mode. 26 cases.
- The key-file `%post` against a real FAT32 image through fusefat: fresh, again, full with an old file, full, read-only, two
  name clashes, lower case, not mounted (`attack/keyfile_attacks.sh`).
- Both kickstart texts with pykickstart (`ksvalidator -v F46`), and the order of their scripts.
- The whole suite once: 1913 passed, 5 failed, 1 collection error (`logs/full-suite.txt`). None of them is installer code.
  Four of the failures and the error are the known Python 3.14 `sys.modules` problem (`test_boot_path.py`,
  `test_bootpath_anchor.py`, `test_bootpath_r4.py`, `test_bootpath_r4b.py`). One is `test_base_checks.py`, where this
  container's skopeo words its refusal differently (the base part).
- Linkcheck of the guide, the record and HANDOFF: one broken anchor, outside this part (`HANDOFF-0.1.8.md:167` →
  `DEVELOPMENT.md#5a-status-2026-12-11`; the heading is "5a. Status on 2026-12-11 (history)").
- A scan of the diff for personal data. It found only public certificate fingerprints and Universal Blue's public security
  address inside its certificate.
- THEORETICAL: Anaconda 45.30's add-on loading, the order of the GUI and text pages, the reboot path, the order of the
  installation queue, `%onerror`, the user and root pages and the config read order. `90-tgos.conf` comes after
  bootc-image-builder's `90-osbuild.conf`, and the Fedora profile has no password rules. Also simpleline's input handling and
  util-linux `hwclock --systohc`, which never reads the chip, so the HPET problem does not touch it.

**Not tested (only a VM or a real PC can show it):**

- An installation by a person from the changed ISO, with Windows and on an empty disk: the page's look at other sizes, over
  RDP and in German, and whether a newcomer understands it (VIRTUAL at least).
- The real `hwclock`, chronyd and kernel 11-minute mode on a real RTC with HPET, and Windows reading the result
  (*needs physical*).
- The GUI page against Anaconda itself (only the part's VM run, 45.30). Its behaviour with another Anaconda version.
- A real full or read-only Windows EFI partition in the firmware, and MokManager's "Enroll key from disk" with a foreign file
  (the menu part).
- An ISO with the 0.1.8 image: every installer run so far used the 0.1.7 image.
