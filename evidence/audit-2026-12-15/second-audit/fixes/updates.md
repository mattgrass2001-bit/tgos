# Update-path fixes for the second audit of 2026-12-15: U-1, U-2, U-3

Branch `local/fix-updates`, based on `dev` `cf58885`. The findings are in [../updates-audit.md](../updates-audit.md). This
record covers the update path only: polkit's rules for rpm-ostree (U-1), and `tgos-update-rule` (U-2, U-3).

**Level: UNIT.** Everything below ran on 2026-12-15 in a cloud container (Python 3.13.18, node v22.23.5, systemd 255's
`systemd-analyze`), without a VM, a lab, a polkitd, rpm-ostree, SELinux or a TPM. The polkit rules were run with node, which
stands in for polkitd's duktape (ECMAScript 5.1). How polkitd 127 and rpm-ostree 2026.3 decide was read from their sources at
those tags ([polkit_source.py](polkit_source.py), [24 of 24 facts hold](polkit-source.txt)); no running polkitd or rpm-ostree
has shown it. Everything that a real system must show is marked **[UNTESTED]** in the user documents, and is listed under
[What a lab run must check](#what-a-lab-run-must-check).

Line numbers are those of the branch at the commit of this record.

## Summary

| Finding | State | Change | Tests (in [tests/test_audit2_updates.py](../../../../tests/test_audit2_updates.py)) |
|---|---|---|---|
| U-1 (medium, KI-96) | Fixed | `49-tgos-rpm-ostree.rules`: an administrator's password before rpm-ostree changes what the next start runs; a build check | `test_u1_*` (9 tests, 19 cases) |
| U-2 (low, KI-100) | Fixed | `tgos-update-rule` reads `policy.json` as bytes and decodes a byte that is not UTF-8 as U+FFFD, as containers/image does | `test_u2_*` (4 tests, 5 cases) |
| U-3 (low, KI-101) | Fixed, option B | `tgos-update-rule` puts back the two key files in `/etc/pki/containers` from the image's copy in `/usr/etc` | `test_u3_*` (5 tests, 7 cases) |

The new file has 31 tests.

- **On the old code** (`cf58885` from `git archive`, only the test file added), 27 fail and 4 pass
  ([updates-tests-on-old.txt](updates-tests-on-old.txt)). The 4 that pass are the controls (a docstring that starts with "Control",
  and the case `not-json`):
  - the recorded base rule grants the actions;
  - updates, status and the dashboard ask nothing new;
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
  - Lines 14-31 are the rule. For 11 actions it answers `AUTH_ADMIN_KEEP` in an active local session and `AUTH_ADMIN`
    otherwise. This is rpm-ostree's own `.policy` default: an administrator's password, which polkit keeps for a few
    minutes in the active session.
  - For every other action it answers nothing, so the next rule decides, as before.
  - polkitd sorts the rules files of all four `rules.d` folders by name (strcmp, `polkitbackendcommon.c:471`), and the
    first rule that answers decides. `49-` comes before `50-default.rules`, `50-tgos-dashboard.rules` and
    `org.projectatomic.rpmostree1.rules`.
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
| `upgrade` | `rpm-ostree upgrade`, automatic updates (Upgrade, AutomaticUpdateTrigger) | yes | left to the base | Loads only the newest version that the PC's own rule accepts: signed, from its own address. The one harm found is KI-08 (an upgrade by hand skips `tgos-update-kargs`), which gives `not_met`, not a false `met`. The coordinator's constraint: no new prompt here without a concrete harm beyond that |
| `repo-refresh` | `rpm-ostree refresh-md` | yes | left to the base | Downloads metadata only |
| `reload-daemon` | `rpm-ostree reload` | yes | left to the base | Rereads the daemon's configuration; changes no deployment |
| `client-management` | every command (RegisterClient), `rpm-ostree status` too | yes (upstream: yes when active) | left to the base | rpm-ostree never asks for it interactively (`rpmostreed-sysroot.cxx:498`). A prompt would break every command, and the dashboard's `rpm-ostree status` |

**Tests.**

| Test | Checks |
|---|---|
| `test_u1_the_recorded_base_rule_grants_rollback_cleanup_and_install_without_a_password` | Control: the premise, from the recorded list |
| `test_u1_a_desktop_process_cannot_change_the_next_start_without_an_administrators_password` | The auditor's test, with `cancel` added: an active local `wheel` session, with the base's rule and TGOS's together |
| `test_u1_every_action_that_changes_the_next_start_gets_rpm_ostrees_own_defaults_back` | All 11 actions, even if a base answers yes for all of them and for everybody. Four subjects: active wheel, active non-wheel, inactive, remote |
| `test_u1_updates_status_and_the_dashboard_ask_nothing_new` | Control: `upgrade`, `repo-refresh`, `reload-daemon`, `client-management` and the dashboard's two units keep their answers |
| `test_u1_the_rule_is_ecmascript_5_and_runs` | No ES6 syntax, one `addRule`, no `spawn`; node parses it |
| `test_u1_the_rule_is_read_before_the_bases_and_installed_from_the_image_files` | Its name sorts first; step 3 keeps existing folders; the check runs after the hooks and before step 8 |
| `test_u1_the_builds_step_3_installs_the_rule_and_keeps_the_bases_folder` | Runs step 3 of `build.sh` with bash on a fake root that has `rules.d` at mode 0700: the file arrives with mode 0644, and the folder stays 0700 |
| `test_u1_the_build_stops_if_a_rule_could_decide_before_tgos` | 8 cases of `polkit-check.py`. It stops for: TGOS's file missing; mode 0600; a `40-` rule in `/usr/share` that names rpm-ostree; a `10-` file in `/etc` that names it in a comment; a file of the same name in `/etc`. It passes: the plain layout; a `60-` rule that names rpm-ostree (read after TGOS's); a `40-` rule that names no action of rpm-ostree |
| `test_u1_the_image_files_pass_the_build_check` | The image's files, laid out as step 3 lays them out, pass the check |

**Before and after.**

- Before: the auditor's test reported `without a password the active desktop user (wheel) may:
  {"...rollback": "yes", "...cleanup": "yes", "...install-uninstall-packages": "yes", "...cancel": "yes"}`
  ([old](updates-tests-on-old.txt)).
- After: every one of the 11 actions gives `auth_admin_keep` for an active local session and `auth_admin` otherwise,
  and the controls are unchanged ([new](updates-tests-on-new.txt)).

**Desktop flows that now ask for an administrator's password** (UNIT, worked out from the rule and the sources;
**[UNTESTED]** on a running system):

1. `rpm-ostree rollback`, typed in a desktop terminal without `sudo`, or started by any program of the user (also
   through D-Bus).
2. `rpm-ostree cleanup`, with any option (`-p`, `-r`, `-b`, `-m`), without `sudo`.
3. `rpm-ostree cancel` without `sudo`.
4. `rpm-ostree install`, `uninstall`, `update --install/--uninstall`, `override`, without `sudo`.
5. A software centre with an rpm-ostree backend, if one were installed, for package changes and rollback.
   `plasma-discover` is not in the base's package list, and no other one was found.
6. The bench's step 2 in [docs/performance.md](../../../../docs/performance.md) now says `sudo`.

Where no password window can show (a text console, `ssh`), these commands need `sudo`. Without it they probably fail;
that was not tried.

**Unchanged flows** (each runs as root, or uses only the actions left to the base):

- the daily `uupd` and the updater app's "Start update" (`uupd-manual.service`, root);
- `tgos-update-kargs`, `tgos-failed-updates` and `tgos-update-rule` (root services);
- TGOS's `ujust` recipes (`tgos-updates`, `tgos-restore-parameters`: `pkexec`);
- `tools/switch-from-bazzite.py` (`sudo`) and the installer's `%post` (root);
- the Bazzite Portal, `brh` and `bruh` (TGOS's `bazzite-rollback-helper` uses only `rpm-ostree status`, D-029);
- the dashboard's helper (`rpm-ostree status`; its polkit rule is for its two units);
- `rpm-ostree upgrade`, `status` and `kargs` with no arguments.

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

**Choice: option B, compare with the image's copy and put it back (D-072, in [Record rows](#record-rows)).**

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
3. `rpm-ostree upgrade` and `rpm-ostree status` without `sudo` ask nothing.
4. These are unchanged:
   - the updater app's "Start update";
   - the daily `uupd` (its journal);
   - `ujust tgos-updates hold`;
   - the dashboard's Refresh.
5. `grep -rnE 'rpm-ostree (rollback|cleanup|install|uninstall|cancel|override|rebase|deploy)' /usr/share/ublue-os/just`
   in the image. Every hit without `sudo` or `pkexec` is a Bazzite recipe that now asks for a password; list them.
6. The image build's log has `polkit-check: 49-tgos-rpm-ostree.rules is the first polkit rule that names rpm-ostree's
   actions`. `stat -c '%U %a' /usr/share/polkit-1/rules.d` is the same in the base and in TGOS.
7. `ls -l /usr/etc/pki/containers/tgos-updates*.pub`: both files are there, and equal to `/etc`'s.
8. As root, change `/etc/pki/containers/tgos-updates.pub` and restart. `journalctl -u tgos-update-rule -b` has the
   `<5>` line and no SELinux denial (`ausearch -m avc -ts boot`), and the file is the image's again, with its label
   (`ls -Z`).
9. As root, add a Latin-1 byte to a string of `/etc/containers/policy.json` and restart. The journal has the `<4>` line,
   and the rule is back. Optionally, the auditor's `skopeo` command on the file before the restart.

## Record rows

These rows are for the coordinator to add. The links are written for the file each row goes into, so they are kept in
code blocks here.

### docs/known-issues.md

```markdown
| KI-96 | **Medium.** A program of the desktop user can change what the next start runs, without a password. Bazzite's polkit rule `org.projectatomic.rpmostree1.rules` answers yes for rpm-ostree's `rollback`, `cleanup`, `cancel` and `install-uninstall-packages` (and `upgrade`, `repo-refresh`, `reload-daemon`, `client-management`), and TGOS had no rule of its own for rpm-ostree. Any program of the logged-in administrator could make the previous, older signed TGOS the next start (`rpm-ostree rollback`; it still gets `met`, KI-29), drop the update that the daily updater loaded (`rpm-ostree cleanup -p`), stop root's update (`cancel`) or layer packages (`install`, D-014). (second audit, U-1) | 0.1.7 and earlier, if the base still has the rule: it was recorded in the lab images of 2026-12-03 ([list](../evidence/fixes/round3/review/image/r1_actors_in_image.txt)) and not read again for 0.1.7 | UNIT: the recorded rule, rebuilt and run with node in place of polkitd, gives `yes` for these actions to an active local `wheel` session ([audit](../evidence/audit-2026-12-15/second-audit/updates-audit.md)). No running polkitd has shown it. Until 0.1.8: on 0.1.7 nothing stops it; the remote verdict does not judge the version (KI-29). | Fixed on `dev` (0.1.8), unreleased (UNIT, `tests/test_audit2_updates.py`, `test_u1_*`, E-152, [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md); [D-071](decisions.md#d-071)). `49-tgos-rpm-ostree.rules`, which polkitd reads before the base's, gives the 11 actions that change the next start rpm-ostree's own default back: an administrator's password, kept for a few minutes in an active session. `upgrade`, `repo-refresh`, `reload-daemon` and `client-management` stay as the base has them. `image/build/polkit-check.py` stops the build if an earlier rule names rpm-ostree's actions. Not shown: that polkitd runs the file, and which of Bazzite's own `ujust` recipes now ask for a password ([lab checks](../evidence/audit-2026-12-15/second-audit/fixes/updates.md#what-a-lab-run-must-check)) |
| KI-100 | **Low.** `tgos-update-rule` stopped with a traceback on a `policy.json` with one byte that is not UTF-8. Nothing was written or logged. The container tools read such a file anyway (Go's `encoding/json` puts U+FFFD in its place), so a rule that switches off the check for TGOS's namespace survived every start. Precondition: root wrote such a file once. (second audit, U-2) | 0.1.6 and 0.1.7 (read, not run on them) | UNIT: `UnicodeDecodeError`, exit 1, the rule not put back ([audit](../evidence/audit-2026-12-15/second-audit/updates-audit.md)). That containers/image accepts the file is not shown; Go's decoder was run. | Fixed on `dev` (0.1.8), unreleased (UNIT, `tests/test_audit2_updates.py`, `test_u2_*`, E-152, [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md)): the file is read as bytes and decoded as Go decodes it, the journal names the byte (`<4>`), and the rule is put back. A file that is still not JSON is left alone, as before |
| KI-101 | **Low.** The two update keys that TGOS's rule names are files in `/etc/pki/containers`, and nothing checked them. With somebody else's key there, `tgos-update-rule` said "updates are accepted only with TGOS's signature" at every start. An update keeps a changed `/etc` file, so a new key after a theft (threat model R8) would never reach such a PC. Precondition: root changed the file once. (second audit, U-3) | 0.1.6 and 0.1.7 (read, not run on them) | UNIT: the foreign key is kept, and the journal says "signed" ([audit](../evidence/audit-2026-12-15/second-audit/updates-audit.md)). | Fixed on `dev` (0.1.8), unreleased (UNIT, `tests/test_audit2_updates.py`, `test_u3_*`, E-152, [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md); [D-072](decisions.md#d-072)): at every start `tgos-update-rule` compares each key file with the image's copy in `/usr/etc` and puts it back if it differs, is missing or is a link; the unit may now write `/etc/pki/containers`. Not shown: the `/usr/etc` copy and SELinux on a running system ([lab checks](../evidence/audit-2026-12-15/second-audit/fixes/updates.md#what-a-lab-run-must-check)) |
```

### DEVELOPMENT.md, section 4

```markdown
| E-152 | 2026-12-15 | **second audit fix: the update path (UNIT).** U-1 (rpm-ostree changes the next start without a password), U-2 (`tgos-update-rule` stops on a byte that is not UTF-8), U-3 (the update keys in `/etc` are never checked). `image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules` (new), `image/build/polkit-check.py` (new), `image/build/build.sh` (step 3 keeps existing folders; step 7b runs the check), `image/files/usr/libexec/tgos/tgos-update-rule`, `tgos-update-rule.service` ([record](evidence/audit-2026-12-15/second-audit/fixes/updates.md), [audit](evidence/audit-2026-12-15/second-audit/updates-audit.md), `tests/test_audit2_updates.py`, [D-071](docs/decisions.md#d-071), [D-072](docs/decisions.md#d-072)) | **KI-96, KI-100 and KI-101 fixed on `dev`.** 31 new tests: 27 fail on `cf58885`, 4 pass (controls) ([old](evidence/audit-2026-12-15/second-audit/fixes/updates-tests-on-old.txt)); 31 pass on the fix ([output](evidence/audit-2026-12-15/second-audit/fixes/updates-tests-on-new.txt)). The auditor's tests: 3 fail and 1 passes on `cf58885`, 3 pass on the fix; its U-3 test needs `/usr` key paths and still fails by design ([old](evidence/audit-2026-12-15/second-audit/fixes/proof-tests-on-old.txt), [new](evidence/audit-2026-12-15/second-audit/fixes/proof-tests-on-new.txt)). 25 of 25 planted faults caught ([output](evidence/audit-2026-12-15/second-audit/fixes/updates-mutants.txt)). 24 of 24 facts about polkit 127 and rpm-ostree 2026.3 hold in their sources ([output](evidence/audit-2026-12-15/second-audit/fixes/polkit-source.txt)). Whole suite 3354 passed, 61 skipped | node stood in for polkitd's duktape. No polkitd, rpm-ostree, VM, SELinux or PC ran any of it. Not shown: that polkitd loads the rule; which of Bazzite's own `ujust` recipes now ask for a password (not read); the owner and mode of `rules.d` in the base; the `/usr/etc` key copy and the SELinux write on a running system; that skopeo accepts a non-UTF-8 policy. The record lists the lab checks. Not independently reviewed yet |
```

### docs/decisions.md

Index rows:

```markdown
| [D-071](#d-071) | rpm-ostree asks for an administrator's password before it changes what the next start runs | accepted; UNIT | 2026-12-15 |
| [D-072](#d-072) | The update keys stay in `/etc` and are put back from the image's copy at every start | accepted; UNIT | 2026-12-15 |
```

Records:

```markdown
### D-071

**rpm-ostree asks for an administrator's password before it changes what the next start runs**

- **Status:** accepted. UNIT: node stood in for polkitd's duktape; no running polkitd has shown it.
- **Decided:** 2026-12-15 (E-152).
- **Context:** Bazzite's polkit rule `org.projectatomic.rpmostree1.rules` answers yes, without a password, for
  rpm-ostree's `rollback`, `cleanup`, `cancel`, `install-uninstall-packages`, `upgrade`, `repo-refresh`, `reload-daemon`
  and `client-management` (recorded in the lab images of 2026-12-03). rpm-ostree's own `.policy` file asks for an
  administrator's password for all of them except `client-management`. So any program of the logged-in administrator could
  make the previous, older version the next start (it still gets `met`, KI-29), drop the update that the daily updater
  loaded, stop root's update, or layer packages ([KI-96](known-issues.md), second audit U-1). TGOS closed Bazzite's own
  rollback tools for a different reason ([D-029](#d-029)), but not rpm-ostree's D-Bus interface.
- **Decision:** `image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules`, which polkitd reads before the base's
  file (the files of all folders sorted by name, the first rule that answers decides), answers for 11 actions as rpm-ostree's
  `.policy` does: `AUTH_ADMIN_KEEP` in an active local session, `AUTH_ADMIN` otherwise. The actions are `rollback`,
  `cleanup`, `cancel`, `install-uninstall-packages`, `install-local-packages`, `override`, `deploy`, `rebase`, `bootconfig`,
  `finalize-deployment` and `repo-modify`: every action that changes what the next start runs, or where packages come
  from. `upgrade`, `repo-refresh`, `reload-daemon` and `client-management` are left to the base. `upgrade` loads only the
  newest version that the PC's rule accepts (signed, from its own address), and its one known harm, KI-08 (an upgrade by
  hand skips `tgos-update-kargs`), gives `not_met`, not a false `met`. Every rpm-ostree command needs `client-management`,
  and rpm-ostree never asks for it interactively. `image/build/polkit-check.py` stops the build if a rules file that
  polkitd reads earlier names rpm-ostree's actions. Step 3 of `build.sh` no longer changes the mode of a folder that the
  base has.
- **Rejected alternatives and why:**
  - Leaving the base's rule and documenting it: a silent rollback to an older version that still gets `met`, or a daily
    `cleanup -p`, needs no privilege at all. A password for commands that an owner rarely types costs little.
  - `polkit.Result.NO` for these actions: going back must stay possible from the desktop ([D-028](#d-028); the
    coordinator's constraint). With `NO`, a desktop user would need a terminal and `sudo`.
  - Replacing or editing the base's file (the same name in `/usr` or `/etc`): a file in `/usr` would hide every later
    change of the base's rule, and a file in `/etc` survives updates, so a change of TGOS's would never arrive (the
    problem of KI-101). A separate file read first changes only the 11 actions.
  - `AUTH_SELF` (the user's own password): an account outside `wheel` could then roll back with its own password, which is
    more than rpm-ostree's own default allows. For the installer's first account, which is in `wheel`, the window is
    the same.
  - `AUTH_ADMIN` without keep: rpm-ostree's own default keeps the authorization for a few minutes in an active
    session. Matching it is the least surprise; the harm is the same whether one or two commands follow.
  - A password for `upgrade` too: no concrete harm beyond KI-08's `not_met` was found. It would add a prompt to the
    everyday way of getting fixes.
- **Consequences:** `rpm-ostree rollback`, `cleanup`, `cancel`, `install`, `uninstall` and `override` typed without
  `sudo` now ask for the password in the desktop's window. A text console needs `sudo`. Root is never asked: the daily
  update, the updater app's "Start update", TGOS's services and `ujust` recipes (`pkexec`) are unchanged. Bazzite's own
  `ujust` recipes were not read; one that runs these commands as the user now asks. A later base whose rule is named
  before `49-tgos-rpm-ostree.rules` and names rpm-ostree stops the build, and a person decides. A rule that answers for
  every action without naming rpm-ostree is not seen by the check.
- **Evidence:** E-152; [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md);
  [audit](../evidence/audit-2026-12-15/second-audit/updates-audit.md); `tests/test_audit2_updates.py` (`test_u1_*`);
  [INV-16](security-invariants.md#inv-16); [KI-96](known-issues.md).

### D-072

**The update keys stay in `/etc` and are put back from the image's copy at every start**

- **Status:** accepted. UNIT. That `/usr/etc` holds the keys on a running TGOS, and that SELinux lets the unit write
  `/etc/pki/containers`, are not shown.
- **Decided:** 2026-12-15 (E-152).
- **Context:** TGOS's rule for updates names two key files, `/etc/pki/containers/tgos-updates.pub` and
  `tgos-updates-backup.pub`. An update keeps a changed `/etc` file (ostree's 3-way merge), and `tgos-update-rule`
  compared only the rule, so a PC whose key file was changed once kept that key across every update. A new key after a
  theft (threat model R8) would never reach it, and the journal said "signed" ([KI-101](known-issues.md), second audit
  U-3).
- **Decision:** the key paths stay in `/etc`. At every start `tgos-update-rule` compares each key file that the running
  version's rule names under `/etc` with the image's copy in `/usr/etc` (ostree keeps the image's own `/etc` there), and
  writes the image's bytes if the file differs, is missing or is a link. It logs each one, says "signed" only if nothing
  was put back, and fails the unit if a copy cannot be read or written. The unit may write `/etc/pki/containers`.
- **Rejected alternatives and why:**
  - Option A, key paths in `/usr` (`/usr/etc/pki/containers/...` or `/usr/share/tgos/keys/...`), as the auditor
    suggested. It is the cleaner end state, but not now:
    - the `/etc` path is the one shown PHYSICAL to accept updates (E-064, E-069); a `/usr` path is shown with no real
      bootc, rpm-ostree and SELinux;
    - a mistake there fails closed on every PC at once, and the fix for it would have to be accepted under the broken
      rule;
    - the switch tool from stock Bazzite ([D-063](#d-063)) writes the rule into a running Bazzite, whose `/usr` it cannot
      write;
    - `lab/github-update-test.sh` swaps the `/etc` keys to show a refusal;
    - every PC's `policy.json` would be rewritten once, with a journal line that reads like a repair.

    It can follow once a lab run has shown a `/usr` path with the real tools.
  - Logging a different key without putting it back: the stolen key would stay trusted, and the journal is not read on
    a game PC.
  - Doing nothing: the finding stays.
- **Consequences:** on a PC whose keys are the image's, nothing is written and the journal is unchanged. A key that root
  put at TGOS's path is replaced at the next start; images of one's own need another key file and another address. Root
  can still change the key between two starts, as with the rule itself (outside the threat model). When the image's keys
  change, every PC gets them at the first start of the new version.
- **Evidence:** E-152; [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md);
  `tests/test_audit2_updates.py` (`test_u3_*`); [INV-16](security-invariants.md#inv-16); [KI-101](known-issues.md);
  `/usr/etc` seen on installed systems:
  [VIRTUAL](../evidence/fixes/real-pc/menu/update-and-key-file.txt),
  [PHYSICAL](../evidence/physical/settings-2026-12-15.txt).
```
