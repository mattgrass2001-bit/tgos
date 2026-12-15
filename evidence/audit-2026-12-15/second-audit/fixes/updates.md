# Update-path fixes for the second audit of 2026-12-15: U-1, U-2, U-3

Branch `local/fix-updates`, based on `dev` `cf58885`. The findings are in [../updates-audit.md](../updates-audit.md). This
record covers the update path only: polkit's rules for rpm-ostree (U-1), and `tgos-update-rule` (U-2, U-3).

**Level: UNIT.** Everything below ran on 2026-12-15 in a cloud container (Python 3.13.18, node v22.23.5, systemd 255's
`systemd-analyze`), without a VM, a lab, a polkitd, rpm-ostree, SELinux or a TPM. The polkit rules were run with node, which
stands in for polkitd's duktape (ECMAScript 5.1). How polkitd 127 and rpm-ostree 2026.3 decide was read from their sources at
those tags ([polkit_source.py](polkit_source.py), [24 of 24 facts hold](polkit-source.txt)); no running polkitd or rpm-ostree
has shown it. Everything that a real system must show is marked **[UNTESTED]** in the user documents, and is listed under
[What a lab run must check](#what-a-lab-run-must-check).

An independent reviewer tried to break the first round (`b8e9f8d`) and found three things to fix (RU-1 to RU-3). The answers are
in [Review](#review), and the sections below are brought up to date where the review changed them: `upgrade` and `repo-refresh`
ask for a password now, and `tgos-update-rule` reads only regular files of a sane size. Line numbers in the sections U-1 to U-3 are
those of `b8e9f8d`; those in [Review](#review) are those of the review round's commit.

## Summary

| Finding | State | Change | Tests (in [tests/test_audit2_updates.py](../../../../tests/test_audit2_updates.py)) |
|---|---|---|---|
| U-1 (medium, KI-96) | Fixed | `49-tgos-rpm-ostree.rules`: an administrator's password before rpm-ostree changes what the next start runs; a build check. Since the review also for `upgrade` and `repo-refresh` (RU-1) | `test_u1_*` (9 tests, 19 cases) |
| U-2 (low, KI-100) | Fixed | `tgos-update-rule` reads `policy.json` as bytes and decodes a byte that is not UTF-8 as U+FFFD, as containers/image does | `test_u2_*` (4 tests, 5 cases) |
| U-3 (low, KI-101) | Fixed, option B | `tgos-update-rule` puts back the two key files in `/etc/pki/containers` from the image's copy in `/usr/etc` | `test_u3_*` (5 tests, 7 cases) |

The new file has 31 tests.

- **On the old code** (`cf58885` from `git archive`, only the test file added), 27 fail and 4 pass
  ([updates-tests-on-old.txt](updates-tests-on-old.txt)). The 4 that pass are the controls (a docstring that starts with "Control",
  and the case `not-json`):
  - the recorded base rule grants the actions;
  - updates, status and the dashboard ask nothing new (since the review: status and the dashboard);
  - a file that is not JSON is left alone;
  - keys equal to the image's are not written.
- **On the fixed code**, all 31 pass ([updates-tests-on-new.txt](updates-tests-on-new.txt)).
- **The auditor's tests**, kept as they ran in [../proof-tests/updates/](../proof-tests/updates/):
  - on the old code, 3 fail and 1 passes (the control) ([proof-tests-on-old.txt](proof-tests-on-old.txt));
  - on the fix, 3 pass ([proof-tests-on-new.txt](proof-tests-on-new.txt)).
  - The auditor's U-3 test still fails, by design. Its harness accepts only key paths in `/usr`, and its docstring says
    that a fix which restores `/etc` from `/usr/etc` needs its own harness. In this container there is no `/usr/etc`
    copy, so the fixed program writes nothing and exits 1. `test_u3_tgos_update_rule_says_signed_while_the_trusted_key_is_somebody_elses`
    is the same attack with that harness.
- **Planted faults:** [updates_mutants.py](updates_mutants.py) plants 25 faults, one at a time, in the rule, the build,
  the check, `tgos-update-rule` and its unit. The new tests catch 25 of 25 ([updates-mutants.txt](updates-mutants.txt)).
- **Whole suite:** `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/` gives `3354 passed, 61
  skipped` ([whole-suite-on-new.txt](whole-suite-on-new.txt)).
- **Two older tests were adjusted, and both still check what they checked before:**
  - The harness of `tests/test_update_source.py` (`rule()`, lines 145-151) now points `ETC` and `IMAGE_ETC` at the
    test's folder and puts the shipped keys into both. Without this, the program would read this container's real
    `/usr/etc`.
  - `tests/test_gamemoderun_shim.py` (`step3()`, line 144) counts four `$ROOT` replacements instead of three, because
    step 3's folder loop now tests a folder before it makes one.

## U-1: rpm-ostree changes the next start without a password (KI-96)

**Problem.** The base's `/usr/share/polkit-1/rules.d/org.projectatomic.rpmostree1.rules` answers yes, without
authentication, for eight actions. The list was recorded in the lab images of the third review round on 2026-12-03
([r1_actors_in_image.txt](../../../fixes/round3/review/image/r1_actors_in_image.txt), lines 2-10, both images):

- `cancel`
- `cleanup`
- `client-management`
- `install-uninstall-packages`
- `reload-daemon`
- `repo-refresh`
- `rollback`
- `upgrade`

rpm-ostree itself ships no rules file. Its `.policy` file asks for an administrator's password for every action except
`client-management` (`auth_admin_keep` in an active session). TGOS shipped no rule for rpm-ostree. So any program of
the logged-in administrator (the installer's first account is in `wheel`) could do these four things without a password:

- **`rpm-ostree rollback`** makes the previous, older signed TGOS the next start. It still gets `met`, because the remote
  verdict does not judge the version (KI-29).
- **`rpm-ostree cleanup -p`** drops the update that the daily updater loaded. Done every day, it means the PC never gets
  a fix.
- **`rpm-ostree cancel`** stops root's running transaction.
- **`rpm-ostree install`** layers packages, which moves the PC to rpm-ostree's update path (D-014).

**Change.**

- **The rule.** [image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules](../../../../image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules):
  - Lines 1-13 are the reason, as a comment.
  - Lines 14-31 are the rule. For 11 actions (13 since the review) it answers `AUTH_ADMIN_KEEP` in an active local session and `AUTH_ADMIN`
    otherwise. This is rpm-ostree's own `.policy` default: an administrator's password, which polkit keeps for a few
    minutes in the active session.
  - For every other action it answers nothing, so the next rule decides, as before.
  - polkitd sorts the rules files of all four `rules.d` folders by name (strcmp, `polkitbackendcommon.c:471`), and the
    first rule that answers decides. `49-` comes before `50-default.rules` and `org.projectatomic.rpmostree1.rules`
    (and before the dashboard's `50-tgos-dashboard.rules`, which the dashboard fix removed, D-073).
  - polkitd never asks rules about uid 0 (`polkitbackendinteractiveauthority.c:1234`). rpm-ostree's daemon also lets
    uid 0 through before polkit (`rpmostreed-sysroot.cxx:860`).
- **The build check.** [image/build/polkit-check.py](../../../../image/build/polkit-check.py), new. It stops the build in
  these cases:
  - TGOS's file is missing, is a link, or does not have mode 0644;
  - a `*.rules` file in `/etc`, `/run`, `/usr/local/share` or `/usr/share` `polkit-1/rules.d` that polkitd reads before
    TGOS's names rpm-ostree's actions (lines 23-33).

  It does not see a rule, read earlier, that answers for every action without naming rpm-ostree (its docstring says
  so).
- **The build.** [image/build/build.sh](../../../../image/build/build.sh):
  - Lines 118-120 run the check in step 7b, after the packaging hooks.
  - Lines 45-47: step 3 now makes only a folder that is missing (`[[ -d "/$d" ]] || install -d -m 0755`). Before, it
    ran `install -d -m 0755` on every folder of `image/files`. GNU `install -d` changes the mode of a folder that
    exists; tried here, 0700 became 0755. With the rule, `usr/share/polkit-1/rules.d` is such a folder, and in the base
    it may belong to `polkitd` with mode 0700. Whether it does was not read, so the build now leaves any existing folder
    as it is.
- **The `hold` recipe's advice.**
  [image/files/usr/share/ublue-os/just/60-custom.just](../../../../image/files/usr/share/ublue-os/just/60-custom.just),
  line 174, now says `sudo rpm-ostree cleanup -p`. Without `sudo` this would now open the password window, and a text
  console has no such window.

**Each action, and why.** All 15 actions of rpm-ostree 2026.3's `.policy` file are covered. The base column is the
recorded rule.

| Action | Commands (D-Bus methods) | Base | TGOS | Why |
|---|---|---|---|---|
| `rollback` | `rpm-ostree rollback` (Rollback, ClearRollbackTarget) | yes | password | Makes an older version the next start, which still gets `met` (KI-29). Going back stays possible with a password ([D-028](../../../../docs/decisions.md#d-028)); `ujust tgos-updates hold` runs as root through `pkexec` ([D-029](../../../../docs/decisions.md#d-029)) |
| `cleanup` | `rpm-ostree cleanup -p/-r/-b/-m` (Cleanup) | yes | password | `-p` drops the loaded update. `-m` (metadata only) now asks too: it is the same action |
| `cancel` | `rpm-ostree cancel` (Sysroot Cancel) | yes | password | Stops root's update or kernel-parameter change |
| `install-uninstall-packages` | `rpm-ostree install`, `uninstall`, `update --install` (PkgChange, UpdateDeployment with packages) | yes | password | Changes what the next start runs and moves the PC to rpm-ostree's update path (D-014) |
| `install-local-packages`, `override` | `rpm-ostree install ./x.rpm`, `override replace/remove/reset` | default (password) | password | The same harm. TGOS answers in case a later base adds them to its yes list (the test with a base that answers yes for everything) |
| `deploy`, `rebase` | `rpm-ostree deploy`, `rebase` | default (password) | password | Another version, or another image, as the next start |
| `bootconfig` | `rpm-ostree kargs`, `initramfs`, `initramfs-etc` | default (password) | password | Kernel parameters and the initramfs of the next start |
| `finalize-deployment` | `rpm-ostree finalize-deployment` | default (password) | password | Finishes a held deployment for the next start |
| `repo-modify` | repository changes through the daemon | default (password) | password | Changes where packages come from |
| `upgrade` | `rpm-ostree upgrade`, also `--check` and `--preview`; automatic updates (Upgrade, AutomaticUpdateTrigger) | yes | password (since the review, RU-1) | First round: left to the base, because it loads only the newest signed version. The review found the harm: `upgrade --lock-finalization` loads that version locked, ostree does not apply it at shutdown, and on a PC with local rpm-ostree changes root's `rpm-ostree upgrade` then finds "No upgrade available" every day ([Review](#review)) |
| `repo-refresh` | `rpm-ostree refresh-md`, `deploy --preview`, `rebase --preview` (RefreshMd, Download*RpmDiff) | yes | password (since the review, RU-1) | First round: left to the base, because it only downloads. Each of these starts a transaction of rpm-ostree's daemon, and while one runs, root's `rpm-ostree upgrade` is refused ("Transaction in progress") ([Review](#review)) |
| `reload-daemon` | `rpm-ostree reload` | yes | left to the base | Rereads the daemon's configuration; changes no deployment |
| `client-management` | every command (RegisterClient), `rpm-ostree status` too | yes (upstream: yes when active) | left to the base | rpm-ostree never asks for it interactively (`rpmostreed-sysroot.cxx:498`). A prompt would break every command, and the dashboard's `rpm-ostree status` |

**Tests.**

| Test | Checks |
|---|---|
| `test_u1_the_recorded_base_rule_grants_rollback_cleanup_and_install_without_a_password` | Control: the premise, from the recorded list |
| `test_u1_a_desktop_process_cannot_change_the_next_start_without_an_administrators_password` | The auditor's test, with `cancel` added: an active local `wheel` session, with the base's rule and TGOS's together |
| `test_u1_every_action_that_changes_the_next_start_gets_rpm_ostrees_own_defaults_back` | All 11 actions (13 since the review), even if a base answers yes for all of them and for everybody. Four subjects: active wheel, active non-wheel, inactive, remote |
| `test_u1_updates_status_and_the_dashboard_ask_nothing_new` | Control: `upgrade`, `repo-refresh`, `reload-daemon`, `client-management` and the dashboard's two units keep their answers. Since the review `test_u1_status_and_the_dashboard_ask_nothing_new`, without `upgrade` and `repo-refresh`; since the dashboard fix (D-073) it checks that the rule answers nothing for the dashboard's trigger action and for `manage-units` |
| `test_u1_the_rule_is_ecmascript_5_and_runs` | No ES6 syntax, one `addRule`, no `spawn`; node parses it |
| `test_u1_the_rule_is_read_before_the_bases_and_installed_from_the_image_files` | Its name sorts first; step 3 keeps existing folders; the check runs after the hooks and before step 8 |
| `test_u1_the_builds_step_3_installs_the_rule_and_keeps_the_bases_folder` | Runs step 3 of `build.sh` with bash on a fake root that has `rules.d` at mode 0700: the file arrives with mode 0644, and the folder stays 0700 |
| `test_u1_the_build_stops_if_a_rule_could_decide_before_tgos` | 8 cases of `polkit-check.py`. It stops for: TGOS's file missing; mode 0600; a `40-` rule in `/usr/share` that names rpm-ostree; a `10-` file in `/etc` that names it in a comment; a file of the same name in `/etc`. It passes: the plain layout; a `60-` rule that names rpm-ostree (read after TGOS's); a `40-` rule that names no action of rpm-ostree |
| `test_u1_the_image_files_pass_the_build_check` | The image's files, laid out as step 3 lays them out, pass the check |

**Before and after.**

- Before: the auditor's test reported `without a password the active desktop user (wheel) may:
  {"...rollback": "yes", "...cleanup": "yes", "...install-uninstall-packages": "yes", "...cancel": "yes"}`
  ([old](updates-tests-on-old.txt)).
- After: every one of the 11 actions (13 since the review) gives `auth_admin_keep` for an active local session and `auth_admin` otherwise,
  and the controls are unchanged ([new](updates-tests-on-new.txt)).

**Desktop flows that now ask for an administrator's password** (UNIT, worked out from the rule and the sources;
**[UNTESTED]** on a running system; items 7 and 8 since the review):

1. `rpm-ostree rollback`, typed in a desktop terminal without `sudo`, or started by any program of the user (also
   through D-Bus).
2. `rpm-ostree cleanup`, with any option (`-p`, `-r`, `-b`, `-m`), without `sudo`.
3. `rpm-ostree cancel` without `sudo`.
4. `rpm-ostree install`, `uninstall`, `update --install/--uninstall`, `override`, without `sudo`.
5. A software centre with an rpm-ostree backend, if one were installed, for package changes and rollback.
   `plasma-discover` is not in the base's package list, and no other one was found.
6. The bench's step 2 in [docs/performance.md](../../../../docs/performance.md) now says `sudo`.
7. `rpm-ostree upgrade`, `rpm-ostree upgrade --check` and `--preview`, typed without `sudo`, or started by any program of the user.
   rpm-ostree's daemon asks polkit with the password window allowed for every caller, so a program in the background would open
   the window too. None was found ([Review](#review), RU-1).
8. `rpm-ostree refresh-md`, `rpm-ostree deploy --preview` and `rebase --preview` without `sudo`.

Where no password window can show (a text console, `ssh`), these commands need `sudo`. Without it they probably fail;
that was not tried.

**Unchanged flows** (each runs as root, or uses only the actions left to the base):

- the daily `uupd` and the updater app's "Start update" (`uupd-manual.service`, root);
- `tgos-update-kargs`, `tgos-failed-updates` and `tgos-update-rule` (root services);
- TGOS's `ujust` recipes (`tgos-updates`, `tgos-restore-parameters`: `pkexec`);
- `tools/switch-from-bazzite.py` (`sudo`) and the installer's `%post` (root);
- the Bazzite Portal, `brh` and `bruh` (TGOS's `bazzite-rollback-helper` uses only `rpm-ostree status`, D-029);
- the dashboard's helper (`rpm-ostree status`; it starts its two units through its own pkexec action since D-073);
- `rpm-ostree status` and `rpm-ostree kargs` with no arguments. (`rpm-ostree upgrade` was in this list before the review.)

**Unknown.** Bazzite's own `ujust` recipes were not read. `gh` could not reach the ublue-os repositories from here, and
the base image was not pulled. A recipe that runs `rpm-ostree rollback|cleanup|install|uninstall|cancel` as the user,
without `sudo` or `pkexec`, now opens the password window. The lab check below lists them.

**Not shown.**

- That polkitd 127 loads and runs the file. A file that duktape cannot run is skipped, and then the base's yes decides
  again.
- That the base still ships the same rule. It was recorded on 2026-12-03 and not read again for 0.1.7 or 0.1.8.
- The owner and mode of `rules.d` in the base.
- That KDE's polkit agent shows the window, and what a text console does.
- That `polkit-check.py` passes on the real base. It runs in the next image build: on GitHub in
  `.github/workflows/image-check.yml` for a pull request, and in the lab's build.

## U-2: `tgos-update-rule` stops on a byte that is not UTF-8 (KI-100)

**Problem.** `POLICY.read_text()` sat outside the `try`. A `policy.json` with one byte that is not UTF-8 stopped the
program with a `UnicodeDecodeError` traceback: nothing was written and nothing was logged. The containers tools read
such a file anyway. Go's `encoding/json` puts U+FFFD in place of the byte
([go-invalid-utf8.txt](../proof-tests/updates/go-invalid-utf8.txt)). So an `insecureAcceptAnything` rule for TGOS's
namespace, next to such a byte, survived every start.

**Change.** [image/files/usr/libexec/tgos/tgos-update-rule](../../../../image/files/usr/libexec/tgos/tgos-update-rule):

- Lines 45-52: `text_of()` reads bytes and decodes them strictly. If that fails, it logs `<4>... has bytes that are not
  UTF-8: read as the container tools read them, as U+FFFD` and decodes with `errors="replace"`. This is the same
  reading as Go's, so the file is repaired like any other wrong file.
- Line 122: `main()` reads the policy with `text_of()` inside the `try`.
- Line 124: the `except` now catches `(OSError, ValueError, AttributeError)`. `UnicodeDecodeError` is a `ValueError`.
  A file that is still not JSON, or not an object, is left alone and named, as before.
- Lines 8-9: the docstring says so.
- Lines 32-42: `write()` writes bytes in one step (mkstemp, `fchmod 0644`, `os.replace`), for the policy (line 131)
  and the keys.

**Tests.**

- `test_u2_a_policy_that_containers_image_reads_gets_tgos_rule_back_even_with_a_non_utf8_byte`: the auditor's case.
  TGOS's rule is put back, and the journal names the byte.
- `test_u2_a_right_file_with_a_non_utf8_byte_is_named_and_not_written`: a right file is named in the journal, and its
  bytes stay as they were.
- `test_u2_the_images_copy_is_read_the_same_way_when_the_file_is_missing`: the same reading for the image's copy, which
  is used when the file is missing.
- `test_u2_a_file_that_nothing_can_read_is_still_left_alone`, with two cases:
  - a byte outside a string, which Go refuses too;
  - text that is not JSON (a control).

**Before and after.**

- Before: `UnicodeDecodeError`, exit 1, nothing logged, the rule not put back ([old](updates-tests-on-old.txt)).
- After: the rule is put back and the journal has a `<4>` line ([new](updates-tests-on-new.txt)).

**Not shown.** That containers/image (skopeo, bootc) accepts such a file in practice. The auditor's command for a VM is
`skopeo --policy <file> copy docker://ghcr.io/<ns>/tgos@<unsigned digest> oci:<dir>`. Only Go's `encoding/json` was
run.

## U-3: the update keys in `/etc` are never checked (KI-101)

**Problem.** The rule names two key files, `/etc/pki/containers/tgos-updates.pub` and `tgos-updates-backup.pub`
(`data/update-source.json`; `image/build/update-source.py` requires that prefix). `tgos-update-rule` compared only the
rule's JSON. With somebody else's key at TGOS's path, it logged "updates are accepted only with TGOS's signature" at
every start.

An update keeps a changed `/etc` file (ostree's 3-way merge of `/etc`). The plan for a new key after a theft (threat
model R8) ships new contents at the same paths. So a PC whose key file was ever changed would keep the stolen key.

**Choice: option B, compare with the image's copy and put it back ([D-072](../../../../docs/decisions.md#d-072)).**

- Option A, `keyPaths` in `/usr`: rejected for now. The reasons are in D-072.
- Option B: ostree keeps the image's own `/etc` in `/usr/etc`. That was seen on installed systems:
  - VIRTUAL: [update-and-key-file.txt](../../../fixes/real-pc/menu/update-and-key-file.txt) lists
    `/usr/etc/pki/akmods/certs/akmods-ublue.der`;
  - PHYSICAL: [settings-2026-12-15.txt](../../../physical/settings-2026-12-15.txt) lists `/usr/etc/tuned/ppd.conf`.

  The image's own keys are therefore at `/usr/etc/pki/containers/` on a running system. That this path holds them was
  not shown directly: [What a lab run must check](#what-a-lab-run-must-check), item 7.

**Change.**

- [tgos-update-rule](../../../../image/files/usr/libexec/tgos/tgos-update-rule):
  - Lines 24-25: `ETC` and `IMAGE_ETC`.
  - Lines 55-82: `keys()`. For every `keyPath` and `keyPaths` entry under `/etc` in the running version's rules, it
    compares the file with the image's copy and acts:
    - if the file has the same bytes and is not a link: nothing is written;
    - if it is missing, a link or different: the image's bytes are written (mode 0644, in one step), with `<5>...: put
      back the key of this version`;
    - if the image's copy cannot be read: nothing is written, `<3>... is not checked`, and the unit fails;
    - if the write fails: `<3>`, and the unit fails.
  - Lines 116 and 127-136: `main()` checks the keys first. It says "updates are accepted only with TGOS's signature"
    only if no key was put back and none failed. It exits 1 if one failed.
  - Lines 11-12: the docstring says so.
- [tgos-update-rule.service](../../../../image/files/usr/lib/systemd/system/tgos-update-rule.service), lines 11-14:
  `ReadWritePaths=/etc/containers -/etc/pki/containers`. The `-` lets the unit start without the folder; the program
  then names the keys that it cannot put back. `systemd-analyze verify` (systemd 255) has no remark.

**Tests.**

| Test | Checks |
|---|---|
| `test_u3_tgos_update_rule_says_signed_while_the_trusted_key_is_somebody_elses` | The auditor's attack, with `/usr/etc` in the harness: the foreign key is replaced, and "signed" is not said that run |
| `test_u3_a_missing_or_linked_key_is_put_back` | Three cases: missing, a link to another key, other bytes. Mode 0644; a link becomes a file |
| `test_u3_keys_that_are_the_images_are_not_written` | Control: right keys are not written (the same inodes), and the journal says "signed" |
| `test_u3_without_the_images_copy_nothing_is_written_and_the_journal_says_so` | No `/usr/etc` copy: nothing written, `<3>`, exit 1 |
| `test_u3_the_service_may_write_the_key_folder_and_the_keys_are_in_the_images_etc` | The unit's `ReadWritePaths`, and that every key the rule names is in `image/files/etc`, which becomes `/usr/etc` |

**Before and after.**

- Before: the program kept the foreign key and said "signed" ([old](updates-tests-on-old.txt)).
- After: the image's key is back, and the journal says so ([new](updates-tests-on-new.txt)).

**Consequences.**

- On a PC whose key files are the image's, nothing changes: no write, and the same journal line.
- A key that root put there on purpose is replaced at the next start. Images of one's own need another key file name
  and another address; [docs/install-and-recovery.md](../../../../docs/install-and-recovery.md) says so.
- `lab/github-update-test.sh` swaps the keys in `/etc` to show a refusal, between two starts. It is not changed by this
  fix; a run that restarts between the swap and the refusal would see the key put back.

**Not shown.**

- That `/usr/etc/pki/containers/tgos-updates*.pub` exists on a running TGOS.
- That SELinux lets the unit write `/etc/pki/containers`. The unit runs from `/usr/libexec` with no capabilities; root
  owns the folder.
- That the new file gets the folder's SELinux label.
- That the write happens before `uupd`. The unit is ordered `Before=uupd.service uupd-manual.service`, which is
  unchanged.

## What a lab run must check

On a VM with the built image (VIRTUAL), then once on the real PC (PHYSICAL):

1. `journalctl -u polkit -b` has no error for `49-tgos-rpm-ostree.rules`, and `pkaction --verbose --action-id
   org.projectatomic.rpmostree1.rollback` lists the action.
2. Logged in to the desktop as the installer's first account (`wheel`):
   - `rpm-ostree rollback` without `sudo` opens the password window;
   - cancelled, it changes nothing (`rpm-ostree status` shows the same order);
   - with the password it rolls back, and a second command within a few minutes asks nothing.
   - The same for `rpm-ostree cleanup -p` with an update loaded.
3. `rpm-ostree status` without `sudo` asks nothing. `rpm-ostree upgrade --check` without `sudo` opens the password window
   (since the review).
4. These are unchanged:
   - the updater app's "Start update";
   - the daily `uupd` (its journal);
   - `ujust tgos-updates hold`;
   - the dashboard's Refresh.
5. `grep -rnE 'rpm-ostree (rollback|cleanup|install|uninstall|cancel|override|rebase|deploy|upgrade|refresh-md)' /usr/share/ublue-os/just`
   in the image. Every hit without `sudo` or `pkexec` is a Bazzite recipe that now asks for a password; list them.
6. The image build's log has `polkit-check: 49-tgos-rpm-ostree.rules is the first polkit rule that names rpm-ostree's
   actions`. `stat -c '%U %a' /usr/share/polkit-1/rules.d` is the same in the base and in TGOS.
7. `ls -l /usr/etc/pki/containers/tgos-updates*.pub`: both files are there, and equal to `/etc`'s.
8. As root, change `/etc/pki/containers/tgos-updates.pub` and restart. `journalctl -u tgos-update-rule -b` has the
   `<5>` line and no SELinux denial (`ausearch -m avc -ts boot`), and the file is the image's again, with its label
   (`ls -Z`).
9. As root, add a Latin-1 byte to a string of `/etc/containers/policy.json` and restart. The journal has the `<4>` line,
   and the rule is back. Optionally, the auditor's `skopeo` command on the file before the restart.

Added by the review round (RU-1, RU-2):

10. No program of the desktop asks rpm-ostree in the background. Log in, leave the desktop alone for an hour, then open the
    updater app and press "Start update". No password window opens by itself, and `journalctl -b -u rpm-ostreed | grep -E
    'client\(.*uid:[1-9]'` lists no client that was not typed by hand. Each one listed is a program that now asks for a
    password; name it.
11. VM only. As the desktop user, `rpm-ostree upgrade --lock-finalization` with a newer version published: the password window
    opens. To show the harm that the rule closes (read in the sources only), on a VM with local rpm-ostree changes:
    `sudo rpm-ostree upgrade --lock-finalization`, then `sudo systemctl start uupd-manual.service`: its journal says "No upgrade
    available", and at the restart `journalctl -b -1 -u ostree-finalize-staged` says "Not finalizing; deployment is locked for
    finalization". `sudo rpm-ostree cleanup -p` ends it.
12. VM only. On a VM without local changes (the bootc path), the same lock followed by `sudo systemctl start
    uupd-manual.service`: its journal has "Staged deployment will now be applied on reboot", and the next start runs the new
    version.
13. VM only. As root, put a FIFO at `/etc/pki/containers/tgos-updates.pub` (`mkfifo`) and restart. `systemctl status
    tgos-update-rule` ended within a second, the key is a file again (`<5>` line), and `uupd.timer` still starts `uupd`.
    The same with a FIFO at `/etc/containers/policy.json`: the `<4>` line, and the file is the image's with TGOS's rule.

## Review

An independent reviewer tried to break the first round (`b8e9f8d`) and said **needs fixes**. The reviewer's files are in
[../review/updates/](../review/updates/README.md). Level of the review and of the answers: UNIT. The line numbers below are
those of the answer.

| Id | Finding | Answer |
|---|---|---|
| RU-1 (medium) | `upgrade` and `repo-refresh`, left to the base's yes, still let a desktop program keep updates from the next start: `rpm-ostree upgrade --lock-finalization`, and the downloads of `repo-refresh` | Both actions ask for the password now (13 actions). See below |
| RU-2 (low) | A FIFO or a sparse terabyte at a key path stops `tgos-update-rule` before it repairs the policy; a FIFO at `policy.json` hangs it too | Only regular files of a sane size are read, without blocking; the policy is repaired first; the unit has a start timeout |
| RU-3 (test gaps) | Three planted faults survived: `polkit-check.py` always exits 0; a link at TGOS's rule passes the check; a key write that fails is not counted | Three tests, one for each; 69 of 69 planted faults caught |
| RU2-1 (low) | The second review (round 2, `528ce63`): `tgos-update-rule` checks only the content. A `policy.json` that is a link into a user's file, has mode 0666, or a key that is a hard link to another file, is kept; a desktop program can open the rule after the start's repair, and root's daily update reads it | `writable_by_others()` looks at the `lstat` of `policy.json` and at the `fstat` of an opened key: a link, a second name, an owner other than root or a mode with a write bit for group or others make the program write the file again as a root-owned 0644 file (the policy's content is read through the link, so the administrator's other rules stay). Three ported tests, one more for the other marks |
| RU2-2 (low) | uupd's `/run/uupd.lock` is created 0644 and never removed, and `flock` needs read access only: after the first run of a start any program can hold it, and every later run ends at once with exit 0 and no message. KI-96 and D-071 left out the metered network | `image/files/usr/lib/tmpfiles.d/tgos-uupd-lock.conf` (`f /run/uupd.lock 0600 root root -`); the lock and the metered network are residuals or mitigations in KI-96, D-071 and the threat-model row. **[UNTESTED]** on a running system |
| RU2-3 (test gaps) | Five planted faults survived: no `fstat` check (B3), `O_NONBLOCK` dropped (B4), "signed" after a policy repair (B6), a policy read without following a link (B8), `AttributeError` not caught (B10) | The reviewer's four `test_gap2_*` tests ported; every non-equivalent fault is caught ([output](updates-mutants-round3.txt)). B11 is a race only |

### RU-1: the decision

**Callers searched.** The task was: if no program of the desktop user calls `upgrade` or `repo-refresh` in the
background, ask for both; if one does, choose the narrowest rule. What was searched, and what was found:

- The base's package list of 0.1.8's lab build (`evidence/M4/0.1.8/base/logs/compare/`): no Discover, GNOME Software or
  PackageKit daemon. There are `PackageKit-Qt6` (a library), Bazaar (Flatpak only), the KRunner plug-ins for Bazaar and
  Yafti, Bazzite's updater app 1.3.0 and Bazzite Portal.
- uupd 1.5.10's source: `uupd.service` and `uupd-manual.service` run as root. Its parts that run as the user are
  Flatpak, Homebrew and Distrobox, none of them rpm-ostree.
- `rpm-ostreed-automatic.timer` is not enabled in the base, and it runs as root.
- Bazzite's updater app was read only as strings
  ([0.1.8's base comparison](../../../M4/0.1.8/base/logs/compare/bazzite.txt)): `bootc switch --enforce-container-sigpolicy`,
  `bootc-status-json`, a rollback and an `rpmOstreeReset`; no `rpm-ostree upgrade` and no `refresh-md`. Its "Start update"
  starts `uupd-manual.service`, which runs as root, and it asked for no password when it was used by hand
  ([E-056](../../../M5/0.1.6/by-hand-public/README.md)).
- TGOS's own files call `rpm-ostree status`, `kargs` and `cleanup`, all as root; the dashboard calls `status`.
- Bazzite's `ujust` recipes were not read. They run in a terminal, where a password window is expected.

None was found. rpm-ostree asks polkit with interaction allowed for every action (`rpmostreed-os.cxx:274`), so a
program that does call these actions in the background would open the password window, not fail silently. Lab check 10
looks for one.

**Why both actions.** `upgrade`: `rpm-ostree upgrade --lock-finalization` stages the newest version locked; ostree does not
apply it at shutdown; root's daily `rpm-ostree upgrade` upgrades from the staged deployment and finds "No upgrade
available", so the lock stays (facts 2, 3 and 6 to 13 of [update-path-source.txt](update-path-source.txt)). This is the real PC's
path, which has local rpm-ostree changes. On the bootc path, uupd's `bootc upgrade` unlocks it (fact 16). `repo-refresh`:
the reviewer's reason does not hold. A download does not make uupd skip the update on the bootc path, because uupd
1.5.10 runs the system update also when its check found nothing (facts 17 and 18), and uupd 1.5.9 of 0.1.7 did so on both
paths ([VM, bootc](../../../M5/0.1.7/github-update.txt), [real PC, rpm-ostree](../../../physical/first-start-2026-12-10/update-by-timer.txt)).
But every download is a transaction, and rpm-ostree's daemon refuses a new one while one runs, for root too (facts 22
to 24). A program that starts downloads again and again keeps root's update from running.

**No narrower rule.** polkit sees the action, not the D-Bus method's options, so it cannot tell `--lock-finalization` from a
plain upgrade, nor `--check` from either. It cannot tell a program in the background from a person at a terminal.

**Cost.** `rpm-ostree upgrade` (also `--check` and `--preview`) and `rpm-ostree refresh-md` typed without `sudo` ask for the
password. The daily update and the updater app's "Start update" run as root and are not asked.

**Not closed.** uupd skips the daily run when the 5-minute load, the memory use or the network is above its limits, or the
network is metered (facts 25 to 28). A program of the desktop can keep one of them high at the update's time. No polkit rule
can close that. It is written into KI-96 and D-071 as a residual.

**The rule.** [49-tgos-rpm-ostree.rules](../../../../image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules): the
list has `upgrade` and `repo-refresh` after `cancel`, and its comment names the two ways. The reviewer's `es5check.js`
parses it with acorn and esprima and gives `auth_admin_keep` or `auth_admin` for all 13 actions, and no answer for
`reload-daemon` and `client-management`.

### RU-2: what changed in `tgos-update-rule`

- `MAX_POLICY` (1 MiB) and `MAX_KEY` (64 KiB), lines 33 and 34.
- `read_file()`, lines 54 to 81: `lstat` (or `stat` where a link may be followed) and a check for a regular file within the
  limit before the file is opened, so a FIFO or a device is never opened; then `O_RDONLY|O_NONBLOCK|O_CLOEXEC`, with
  `O_NOFOLLOW` for the key files; the same check on `fstat`; and a read that stops after the limit. Anything else raises
  `NotAFile`, an `OSError`.
- The key check (`keys()`, line 93) reads the image's copy with `MAX_KEY` and the file in `/etc` with the copy's own size
  and without following a link. Any `OSError` there means the key is put back.
- `fix_policy()`, lines 151 to 182 (was `rule()`): a `policy.json` that is not a regular file of at most 1 MiB is named in
  the journal (`<4>`) and replaced by the image's copy with TGOS's rule, as a missing one is. A failed write is caught and
  fails the unit.
- `main()`, lines 184 to 195: the policy is repaired first. Whatever the key check raises is logged (`<3>`) and fails the
  unit after the rule is back.
- [tgos-update-rule.service](../../../../image/files/usr/lib/systemd/system/tgos-update-rule.service), line 13:
  `TimeoutStartSec=60`. `systemd-analyze verify` on a copy with `ExecStart=/bin/true` exits 0.

### RU-3 and the tests

[tests/test_audit2_updates_review.py](../../../../tests/test_audit2_updates_review.py) has 15 tests: the reviewer's four of
`test_review_updates.py` and three of `test_review_gaps.py`, ported (the repository is found from the test file); and eight
new ones for the FIFO and the large file at `policy.json`, a FIFO at the image's key copy, a folder at `policy.json`, a
link at `policy.json`, an exception from the key check, and the unit's timeout. `tests/test_audit2_updates.py` now expects
13 actions and checks that `reload-daemon` and `client-management` stay unanswered.

- On `b8e9f8d`: 12 failed, 34 passed ([output](review-tests-on-old.txt)). In the new file, 8 fail; the 4 controls and the 3
  gap tests pass (the gap tests catch planted faults, not a fault of `b8e9f8d`). The other 4 failures are the cases of
  `test_u1_every_action` for the two new actions.
- On the answer: 46 passed ([output](review-tests-on-new.txt)). The reviewer's own 7 tests, unchanged: 7 passed
  ([output](reviewer-tests-on-new.txt)).
- Planted faults: 69 of 69 caught, the reviewer's 28 (8 adapted to the new code), the first round's 25 and 16 new
  ([script](updates_mutants_round2.py), [output](updates-mutants-round2.txt)). The faults left out as equivalent or unsafe
  are listed in the script.
- Facts in the upstream sources: 28 of 28 hold ([script](update_path_source.py), [output](update-path-source.txt)).
- Whole suite: 3509 passed, 63 skipped ([output](whole-suite-review-round.txt)).

### Round 2 of the review: RU2-1 to RU2-3

The reviewer's second round (`528ce63`, verdict needs fixes, minor) is in [../review/updates/round2/](../review/updates/round2/). It confirmed the
answer to RU-1: the reviewer's first-round claim about bootc was wrong, and `repo-refresh` stays protected because rpm-ostree's daemon refuses root's
update while a transaction runs. Level: UNIT.

- **RU2-1.** `tgos-update-rule`: `writable_by_others()` (a link, a second name, an owner other than root, a mode `& 0o022`) is applied to the `lstat` of `policy.json` and,
  through `read_file(..., owned=True)`, to the `lstat` and the `fstat` of each key file. A policy with one of these marks is written again with the same
  rules as a root-owned 0644 file; a key with one is put back like a different one. `ROOT_UID` is a module constant so that tests, which run as another
  user, can stand in for root. Tests: `test_rr2x_*` (three of the reviewer's) and `test_ru3_a_hard_linked_policy_*` in
  [tests/test_audit2_updates_review2.py](../../../../tests/test_audit2_updates_review2.py).
- **RU2-2.** uupd 1.5.10's `OpenLockfile` is `os.OpenFile(path, O_APPEND|O_WRONLY|O_CREATE, 0666)` and `AcquireLock` is `flock(LOCK_EX|LOCK_NB)`
  (five tries, a second apart): an existing 0600 file is opened by root as it is, its mode is not changed, and a program that is not root cannot open
  it for reading, so it cannot lock it (read in [pkg_filelock_filelock.go](../review/updates/round2/upstream/pkg_filelock_filelock.go); run with a stand-in as
  root and as uid 65534 in `test_ru3_a_root_only_lock_stops_a_program_of_the_desktop_and_not_uupd`). The file `tgos-uupd-lock.conf` is installed by
  step 3 of `build.sh` (every file of `image/files`, mode 0644) and passes `udev-check.py` (a regular file, no device). That systemd-tmpfiles
  creates it before uupd's first run on a real system, and that SELinux allows uupd's open, are **[UNTESTED]**. The reviewer's lock test, which showed the
  premise, is adapted to show the effect of the new file; the test of the records (`test_ru3_ki96_d071_and_the_threat_model_*`) checks that
  KI-96, D-071 and the threat-model row name the lock and the metered network.
- **RU2-3.** The four `test_gap2_*` tests are ported. The reviewer's `mutants2.py`, adapted to this tree ([script](reviewer_mutants2_adapted.py)), and this
  fix's own set ([script](updates_mutants_round3.py)) are in [updates-mutants-round3.txt](updates-mutants-round3.txt). B11 (the read loop without
  its stop at the limit) differs only when a file grows during the read: a race that no test makes, so it is reported and not counted.
- **Wording.** `docs/install-and-recovery.md` said "more than 1 MiB" for all these files; for a key the limit is the size of the image's copy.

### Still [UNTESTED] after the review

Lab checks 10 to 13 above, and everything in "Not shown" of U-1 to U-3. In particular: that polkitd loads the rule; that
no program of the desktop calls `upgrade` or `repo-refresh` in the background; that the lock and the busy daemon behave on a
running system as their sources say; that a FIFO at a key path or at `policy.json` ends the unit within a second there.
The answers to the second round of the review (RU2-1 to RU2-3) are not reviewed yet. Also **[UNTESTED]**: that the tmpfiles line takes effect on a real system, and what a dotfiles manager does with a link that is replaced at the start.

## Records

The rows of this fix, changed by the review, are in their homes:
[KI-96, KI-100 and KI-101](../../../../docs/known-issues.md), E-152 in [DEVELOPMENT.md](../../../../DEVELOPMENT.md) section 4,
and [D-071](../../../../docs/decisions.md#d-071) and [D-072](../../../../docs/decisions.md#d-072).
