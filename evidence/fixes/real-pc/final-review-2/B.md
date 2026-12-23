# Final review of TGOS 0.1.8, part B: image, data, packaging, games and dashboard

Reviewer: an independent reviewer who wrote none of this code. Tree: `3e08846`, compared with the last final review's tree `335cd30`
(`git diff 335cd30 3e08846`). This part only: `image/` (helpers in `image/files/usr/libexec/tgos/`, the `uupd` drop-ins, the udev rule,
the systemd units, `60-custom.just`, `usr/bin/gamemoderun`, `environment.d`, NetworkManager and Plasma defaults, `image/build/build.sh`,
`udev-check.py`, `rollback-check.py`, the installer), `data/` without `tpm-roots`, `packaging/`, `src/tgos/games.py` and
`src/tgos/dashboard/`. We worked in a private worktree `/tmp/review-B` and in `/tmp/review-B-scratch`. The repository was not changed.
What we ran: the unit tests of this part (903 passed, 10 skipped, 1 failed) and the whole suite (`tests/ bench/tests/`: 3382 passed,
19 skipped, 1 failed). The one failure is `tests/test_everyday_tweaks.py::test_a_file_that_cannot_be_removed_is_an_error_not_a_success`.
It fails only because this container's venv Python lives under `/root` (mode 0700), so the user `nobody` cannot load it. With
`/usr/bin/python3` the test passes. We also ran `bash -n` and `py_compile` on every new script, a random-sequence test of
`tgos-update-kargs` (1500 sequences), and small scripts for the green.d hook, the installer's key file, the GPU rule's decisions and the
shutdown wait. shellcheck is not installed. Nothing ran on real hardware or in a VM, and there is no TPM. **Level: UNIT, and THEORETICAL
where marked.**

## Verdict

**Ready.** We found no critical or high finding. One medium finding, B-1, should be fixed before the release run (step 8). The fix is one
line under `image/`, and any change under `image/` after the release run means the run must be done again. Without the fix, the
failed-update protection (D-036, E-087, E-132, KI-55) does nothing in a built image, although the documents say that it works.

## Findings

### B-1 (medium): greenboot never runs the green.d hook, so no failed version is ever listed

- **Where:** `image/build/build.sh:52-55` (step 3: the `case` that chooses the file mode) installs
  `image/files/usr/lib/greenboot/green.d/50-tgos-failed-updates` with mode 0644.
- **Problem:** the file is 0755 in git, but step 3 gives 0755 only to `./usr/bin/*` and `./usr/libexec/*`. Every other file gets 0644.
  greenboot-rs 0.16.4 to 0.16.7 (the only versions `build.sh` lets through) runs a `green.d` entry only if it is a regular file and either
  ends in `.sh` or has an execute bit (`src/lib/greenboot.rs`, `run_scripts`). The hook has neither, so greenboot skips it without a
  message. Then `tgos-failed-updates record` never runs, `/var/lib/tgos/failed-updates.json` is never written, and `after` returns at
  `if not entries: return 0` on every update. A version that greenboot took back is loaded again every day, as in 0.1.7. The D-061 shutdown
  wait never happens either. No data is lost, and nothing fails to start. But `image/README.md` (line 209 and after), D-036, E-087 and
  E-132 describe a protection that the built image does not have. No test catches this.
  `tests/test_failed_updates.py:407-411` checks the mode of the file in the repository, not the mode it is installed with.
- **Proof:** We ran step 3's loop unchanged, with only the destination moved into a scratch root
  (`review scratch: greenboot/step3.sh`). Then we applied greenboot-rs v0.16.7's filter, ported line for line
  (`review scratch: greenboot/gbfilter.py`; the source was fetched from raw.githubusercontent.com at tags v0.16.4 to v0.16.7, and all four
  have the same filter):

  ```
  $ bash step3.sh /tmp/review-B "$PWD/root" && stat -c '%a %n' root/usr/lib/greenboot/green.d/50-tgos-failed-updates root/usr/libexec/tgos/tgos-failed-updates
  644 root/usr/lib/greenboot/green.d/50-tgos-failed-updates
  755 root/usr/libexec/tgos/tgos-failed-updates
  $ python3 -I gbfilter.py root/usr/lib/greenboot/green.d/
  SKIPPED 0o644 root/usr/lib/greenboot/green.d/50-tgos-failed-updates
  ```

  greenboot-rs v0.16.7, `src/lib/greenboot.rs`:
  `metadata.is_file() && (entry.extension()... == Some("sh") || (mode & 0o001 != 0 || mode & 0o010 != 0 || mode & 0o100 != 0))`.
  `git ls-files -s image/files | awk '$1=="100755"'` shows that this is the only executable file outside `usr/bin` and `usr/libexec`.
- **Fix:** in `build.sh` step 3, use `./usr/bin/*|./usr/libexec/*|./usr/lib/greenboot/green.d/*) mode=0755 ;;`. With that change, the same
  scripts give `RUNS 0o755`. After step 3, add `[[ -x /usr/lib/greenboot/green.d/50-tgos-failed-updates ]] || exit 1` to the self-checks
  in step 8. Add a test that runs step 3's loop on a temporary root (or reads the `case`) and asserts that every file that git marks 100755
  is installed with an execute bit. The test must fail on `3e08846`. The other way to fix it is to rename the hook to
  `50-tgos-failed-updates.sh`, because greenboot runs `.sh` files with `bash -C`. But the mode fix is safer against a later greenboot that
  drops the `.sh` rule.

### B-2 (low): removing a listed version also throws away a change the user loaded by hand

- **Where:** `image/files/usr/libexec/tgos/tgos-failed-updates:205-226` (`after`, `rpm-ostree cleanup --pending` at line 220).
- **Problem:** this is THEORETICAL for real rpm-ostree, and shown with a stand-in. Say a user runs `sudo rpm-ostree install foo` (or
  `rpm-ostree kargs ...`) and does not restart. `rpm-ostree upgrade` then builds the new deployment on that pending one, so the listed
  version it loads carries `foo`. `after` removes that deployment, and with it the user's pending change. Only one deployment can be
  staged, so nothing of the user's change is left. The journal says only that the listed version "was removed again". The user finds out
  after the restart that `foo` is missing. The design says: "What was loaded before (by hand, to try it once more) stays". That holds only
  when the earlier pending deployment is the same listed version.
- **Proof:** `review scratch: fu/pending.py` uses `tests/test_failed_updates.py`'s `PC` with one added rpm-ostree rule: an upgrade keeps
  the pending deployment's requested packages.

  ```
  pending before the update: [('0.1.8', ['foo'])]
  pending after the update:  []
    journal <4>: the update loaded version 0.1.9 (ghcr.io/mattgrass2001-bit/tgos:stable, sha256:bbbbbbbbbbbb) again, which failed ...
  ```

- **Fix:** if `loaded-before-<unit>` names a digest that is not empty and differs from the listed one, add to the journal line that the
  change loaded before this update (packages or kernel parameters) is gone too and must be done again after the restart. Or record it as
  a known issue. Add a test that has a by-hand pending deployment.

### B-3 (low): the installer moves a folder named `TGOS-KERNEL-KEY.cer.new` onto the key's name on the shared EFI partition

- **Where:** `image/installer/interactive.ks:56`.
- **Problem:** the `mv -fT` fix of last review's L-1 is correct for a folder at `TGOS-KERNEL-KEY.cer`. But if a folder already exists at
  the temporary name `TGOS-KERNEL-KEY.cer.new`, `cp` copies the key into it. `mv -T` then renames that folder to `TGOS-KERNEL-KEY.cer`.
  `cmp` fails, the warning is printed, and `rm -f` cannot remove a folder. The result is a folder `TGOS-KERNEL-KEY.cer/` that holds a copy
  of the key, on the partition that Windows shares. Nothing creates such a folder, so this is unlikely. No data is lost, and the
  installation goes on.
- **Proof:** We extracted the `%post` block, changed its paths to a scratch folder, and replaced `mountpoint -q` with `true`
  (`review scratch: ks/post.sh`):

  ```
  == folder-at-new
  cmp: ./boot/efi/TGOS-KERNEL-KEY.cer: Is a directory
  TGOS: WARNING: the kernel key could not be copied to the EFI partition; TGOS tries again at its first start
  d boot/efi/TGOS-KERNEL-KEY.cer
  f boot/efi/TGOS-KERNEL-KEY.cer/key.der
  ```

  Last review's L-1 case (a folder at the key's name) is fixed: the folder stays, and nothing is put inside it.
- **Fix:** `cp -T "$KEY" "$FILE.new"`. We tried it: with a folder at `.new`, `cp` refuses, the warning is printed, and the folder stays
  untouched. An empty partition and a folder at the key's name behave as before. Add the folder-at-`.new` case to
  `tests/test_installer.py`.

### B-4 (low): a dashboard tooltip stops in the middle of a sentence

- **Where:** `src/tgos/dashboard/app.py:517`.
- **Problem:** the badge "PLAYED THROUGH A GAME ON THIS PC" has the tooltip
  `"Played through {name}, which is in your Steam library; this way of playing is not"`. The sentence ends after "is not". A player can
  read it as a claim, and it is unclear what is "not". This is user-visible text about games and anti-cheat.
- **Proof:** `grep -n "this way of playing is not" src/tgos/dashboard/app.py` shows line 517, and the string ends there. It came with
  `f062b22`.
- **Fix:** finish the sentence. Going by `data/games/games.yaml`'s header and `games.py`, it should be "this way of playing is not a
  Steam app of its own, and Valve's rating of that app does not cover it".

### B-5 (low): stale "no record" text about Fortnite next to the new record

- **Where:** `data/games/anticheat-test-environments.yaml:90`. Also `src/tgos/dashboard/model.py:404`.
- **Problem:** line 90 says that a first-hand report "reports it plays on TGOS, but there is no record of the run". Line 33 of the same file,
  `games.yaml` (`fully_verified`) and E-122 (`evidence/physical/fortnite-2026-12-13-and-14.md`) say that the run is recorded. This
  understates rather than overclaims, but the data now contradicts itself, and `bench/gen_game_matrix.py` reads this file. In the same
  way, `LibraryView`'s default `note` (`model.py:404`) still adds `NO_MATCH_YET` ("TGOS has not recorded a whole match of any game yet").
  That note is used when the game list cannot be read, and then it shows only in `--dump-model` output. `build_library` already uses
  `promise_note(entries)`.
- **Proof:** `grep -n "no record of the run\|E-122" data/games/anticheat-test-environments.yaml` gives lines 33 and 90.
- **Fix:** change line 90 to name E-122, for example "8 online matches were played by hand in Protected Gaming Mode with TGOS 0.1.7, two whole
  and won (E-122)". Make `LibraryView`'s default note `_games.NOT_A_PROMISE`.

### B-6 (low): D-061 understates how long a shutdown can wait

- **Where:** `docs/decisions.md:1441-1442` (D-061) and `image/files/usr/libexec/tgos/tgos-failed-updates:181-202`.
- **Problem:** D-061 says that a shutdown "can take up to 120 s longer, plus one question to rpm-ostree (at most 30 s)". But the 120 s
  deadline is checked only at the top of each loop pass. A pass can add another `systemctl` question (10 s timeout), the 2 s sleep and
  another `rpm-ostree status` (30 s timeout) after the deadline. When the transaction ends at the last moment, `after` also runs
  `rpm-ostree cleanup --pending` (90 s) and one more status (30 s). Everything still fits in the drop-in's `TimeoutStopSec=600`, so
  nothing is killed. Only the stated bound is wrong. This takes effect only once B-1 is fixed.
- **Proof:** in `review scratch: settle/settle.py`, a fake clock in which each `rpm-ostree status` takes 29.9 s and each `systemctl`
  question takes 9.9 s gives:
  `settled() returned after 165.2 s (D-061: 'up to 120 s, plus one question to rpm-ostree (at most 30 s)')`. With the removal after it,
  the worst case is about 285 s.
- **Fix:** write the real bound into D-061 and the drop-in comment (about 170 s of waiting, and about 290 s with the removal). Or check
  the deadline again just before each sleep and status call.

## What I checked and found sound

- **`tgos-update-kargs` never drops a protected parameter by itself (E-133, D-060).** A protected word is removed only when the new kargs.d
  gives the same key another value. `image/build/gen-kargs.py` already refuses any other kargs.d file that names a protected parameter,
  so only TGOS's own file can give that key. We wrote a random-sequence test (`review scratch: fuzz/fuzz_kargs.py`) that uses the suite's
  own rpm-ostree stand-in. It mixes rpm-ostree and bootc updates, both updaters, user edits of the loaded update, restarts, changed `lsm=`
  lists, dropped protected words and base kargs.d files. Over 1500 sequences, no protected word that was on the loaded update before the
  program ran was missing afterwards unless the new kargs.d named that key: `violations: 0`. With `kept_protected` replaced by a function
  that keeps nothing, the same script found violations in seed 2 (`efi=disable_early_pci_dma dropped`) and seed 3
  (`module.sig_enforce=1 dropped`). So the test can see the fault.
- **Root-run scripts: injection, temporary files, paths.** Every command is an argv list, and no shell is used. Kernel-parameter words
  must match `WORD` (no space, quote or backslash, and no leading `-`). Deployment folders are built only from a checked osname, a 64-hex
  checksum and an integer serial. State lives in `/run/tgos` (root's, 0755, `RuntimeDirectoryPreserve=yes` in every unit that names it)
  and in `/var/lib/tgos`. No helper reads a path that a user can write. `tgos-failed-updates` reads only `_SYSTEMD_UNIT` journal lines of
  `greenboot-healthcheck.service`, which a user cannot forge. `tgos-disk-health` writes with `mkstemp` into its own runtime folder.
  `tgos-tweak` runs as the user, and the recipe refuses root. `60-custom.just` passes `WHAT` through `quote()` and `NAME`/`ACTION` as
  exported variables. `gamemoderun` is `exec -- "$@"`.
- **Update path.** The ExecStopPost order (`20-` before `30-`) is right. `-` keeps both helpers from failing an update. `After=rpm-ostreed.service`
  creates no ordering cycle: a start of rpm-ostreed during uupd's `ExecStartPre` is not blocked by uupd. Bazzite's 15 s is
  `DefaultTimeoutStopSec` in `system.conf.d/timeout.conf` (read on GitHub, main branch), a manager default, so the drop-ins' 180 s and
  600 s do override it. `tgos-update-kargs apply` does nothing during a shutdown, and its worst case (240 s lock, then busy retries and one
  300 s call) fits in 600 s. It never touches the running deployment. Its one cleanup removes only a copy of the running version that its
  own `rpm-ostree kargs` made.
- **Disk health (D-056).** The unit is ordered before `tgos-protected-hardening` and bounds itself to 12 s. `KillMode=process` leaves a
  stuck `smartctl` as a recorded holder, so PM-2 fails closed. It sends read commands only, and `DeviceAllow=block-sd r`. If it fails or
  hangs, the lock still runs (20 s start timeout). It does not touch the Windows disk except for SMART reads.
- **GPU runtime PM (D-055).** `review scratch: gpu/gpu_cases.py` ran `decide()` on made-up sysfs trees. A hybrid laptop is left alone if
  any one of three signals shows: a system battery, chassis type 8-11, 14 or 30-32, or ACPI profile Mobile or Tablet. A mouse's battery
  (`scope=Device`) does not count. BACO, a forced `amdgpu.runpm` and no ATPX in the tables are left alone. Only a laptop that reports
  none of the three signals keeps its card powered. That costs battery and causes no fault: the rule writes only `on`, and never to a card
  that has already suspended. The kernel-log patterns match the real lines in `evidence/fixes/real-pc/display-wake/kernel-log-failures.txt`.
  A line copied from a device cannot pose as amdgpu's, because the patterns are anchored at the start of a record.
- **Installer.** Last review's L-1 is fixed (`mv -fT`). B-3 is a remaining case of the same kind. Nothing else under `image/installer/`
  changed.
- **Ground rules.** Nothing in this part touches the TPM, hides virtualization, impersonates Windows, or works against an anti-cheat.
  `gamemoderun` says that GameMode is not there. Fortnite is the only `fully_verified` title, and E-122's record shows two whole matches
  won in Protected Gaming Mode, which meets D-033. The record also says that TGOS's own verdict at match time was `not_met` (PM-2,
  plymouth), and `games.yaml` repeats that. The login notice, the disk notice, `tgos games` and the dashboard texts say "may", name their
  source, and carry `NOT_A_PROMISE`. B-4 and B-5 are the only wording faults we found.
- **INV-18.** `helper.py` is unchanged. Importing `tgos.games` from `sources.py`/`model.py` only defines constants. The dashboard reads
  game libraries only as the user, never as root (unless `--library-home` is given).
- **Personal data** (CLAUDE.md rule 4) in the in-scope diff: the only hit is Epic's public address (`linux-gaming@` at Epic's domain) in an unchanged
  context line.

## What I did not review

- The verifier, policy, TPM, status and boot-entry code (`src/tgos/{verifier,policy,tpm,status,agent}`, `bootentries.py`, `mode.py`),
  `data/tpm-roots`, `tools/` (including `tools/switch-from-bazzite.py`, D-063), `.github/`, `lab/`, and the documents outside the lines
  named above. Another reviewer covers these.
- Real behaviour of rpm-ostree, bootc, greenboot, udev, systemd at a shutdown, smartctl, KDE Plasma's notification service, WirePlumber
  and KWin. Everything here rests on the suite's stand-ins and on source read at upstream tags. greenboot-rs was read on GitHub. Bazzite's
  `timeout.conf` was read on its main branch, not in the pinned base.
- The udev-check changes beyond reading them. The second base tester covered them, and we found nothing wrong in the new `ATTR`, `DEVNAME`
  and removal rules. The `KNOWN` entries were not checked against the real base files.
- Whether TuneD or any other base program writes `auto` to a card's `power/control` later (D-055 says that would bring KI-80 back).
