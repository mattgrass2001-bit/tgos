# Updates, the way back and the boot menu: the second round of cases (E-856 to E-864)

2026-12-24 to 2026-12-29. Level: UNIT unless a line says otherwise. The cases were thought up and tried with the programs of 0.1.10 and of the developer build of that day. "UP-" numbers name a case in this list only.

The first of them, UP-01, has [a record of its own](../older-version-once/README.md): the daily update in an older version, picked once in the boot menu, lost the newer one's settings (KI-490, D-430).

## Repaired for version 0.9

| Case | What happened | Repair | Shown by |
|---|---|---|---|
| UP-02 | Four starts of Windows in a row through GRUB's own line send the PC back to an older version | [D-431](../../docs/decisions.md#d-431), KI-492: a menu that is written from now on does not count them. On a PC with an older menu updates wait for the version that was in use | [record](../windows-from-the-menu/README.md), `test_updates_wait_for_the_version_that_was_in_use` |
| UP-03 | After the PC went back by itself, passwords and accounts are the older version's, and nothing says so | KI-497: the notice says it, where the version that was left had been in use. Where starts of Windows were counted, it says that the help page gives the settings back | `test_the_notice_says_that_the_settings_are_older_only_where_they_can_be` |
| UP-10 | greenboot's check is switched off: the PC ends in the older version again and again | [D-432](../../docs/decisions.md#d-432), KI-497 | `test_with_greenboots_check_switched_off_nothing_goes_back`, `test_the_page_says_that_the_check_is_off_and_how_to_turn_it_on` |
| UP-12 | A version passes its first check and then never starts again; each daily update brings it back | [D-432](../../docs/decisions.md#d-432), KI-497 | `test_a_version_that_stops_again_after_a_second_try_is_skipped` and the nine after it |
| UP-15, UP-16 | A damaged file for the signatures, or a default rule that accepts everything, stops all updates | KI-496 | `tests/test_update_source.py`, with the words of the image's real `skopeo` in `tests/test_failed_updates.py` |
| UP-17 | A base whose daily update timer is no longer switched on | KI-491: the build stops | `tests/test_daily_update_stays_on.py` |
| UP-19, UP-50, UP-52, UP-53, UP-54, UP-64 | Six other changes of a base that updates and the way back rely on | KI-493: the build stops | `tests/test_base_guards.py` |
| UP-22 | The day's update meets a metered connection and is not tried again that day | KI-495, and KI-429 with it | `tests/test_metered_updates.py`, and the image's real systemd: [output](../fixes/real-systemd/retry-metered.txt) |
| UP-21 | A PC that is switched off hard after every session loads the same update every day and never gets it | KI-499: the third time in a row a message says why, and what to do | `test_a_pc_that_is_always_switched_off_hard_is_told_why_its_update_never_comes` and the five after it |
| UP-48 | An SELinux module of the person's own does not fit a new base: no update gets into the boot menu | KI-499: the message and the page name the modules that were added on this PC, and the command that removes one | `test_a_module_of_selinux_that_does_not_fit_is_named_with_the_way_out` |
| UP-25, UP-27, UP-43, UP-51 | The reason for a failed update is missing or does not fit | KI-494 | `tests/test_failed_updates.py` |
| UP-26 | After `back`, somebody starts the newer version again and wants to keep it | KI-497: `status` names the command | `test_the_newer_version_started_again_names_the_way_to_stay` |
| UP-30 | A PC that is used less often than every ten days is never told that its updates fail | KI-497: a pause counts as ten days at most, and only one of more than 30 days begins anew | `test_a_pc_that_is_used_every_second_weekend_is_told_too`, `test_one_long_pause_is_still_no_reason` |
| UP-34 | TGOS does not start after the change from Bazzite | KI-497: the tool says how to come back before it changes anything. The first start is still not counted | `tests/test_switch_from_bazzite.py` |
| UP-44 | A daily update that hangs has no end | KI-497: `uupd` is stopped after a day, and the run counts as failed. On a PC with added packages `rpm-ostree`'s service can go on loading | `test_a_daily_run_that_hangs_ends_after_a_day` and the one after it |
| UP-04, UP-05, UP-23, UP-24 | The third line of the boot menu; a second drive that was taken out (not one that broke or was formatted: root's account is locked, so the emergency mode has no way to edit `/etc/fstab`); a phone's hotspot; Sleep while an update loads | told in [the guide](../../docs/install-and-recovery.md) and [the help page](../../docs/when-something-goes-wrong.md); TGOS itself is as before | read |

How many tests fail with the files of before (the developer build of 2026-12-29, e35ec45e): all 22 of `test_daily_update_stays_on.py`, 16 of 18 of `test_base_guards.py`, 31 of 44 of `test_windows_in_the_boot_menu.py`, 8 of 19 of `test_metered_updates.py`, 55 of 65 of `test_update_cases_round_two.py`,
22 of 267 of `test_update_source.py`, 15 of 461 of `test_failed_updates.py`, 7 of 211 of `test_unfinalized_trigger.py` and one of 56 of `test_switch_from_bazzite.py`. The others there hold what was right before.

## A second review of the waiting updates

[The older version for one start](../older-version-once/README.md) was attacked once more after its repair (27 finds, R366-01 to -27). UNIT, in tests with stand-ins for `bootc`, `rpm-ostree` and the registry (E-863).

| Find | What happened | Now |
|---|---|---|
| R366-05 | Bazzite or 0.1.8 was in use, and 0.9 was picked once: its update did not wait, because neither of the two notes its starts | A version that writes no such note and starts next counts as the one in use |
| R366-02, R366-18 | After the seven days the page said nothing more about the settings, also with the new version loaded | The page works its sentence out from the boot menu, until the restart, and names what keeps the settings |
| R366-07 | The sentence was gone after each new start of the picked version, until the next daily update | It stays while another version starts next |
| R366-10 | greenboot's check is switched off, so no start of the newer version was noted: it counted as never used | An update that runs there leaves a small note |
| R366-11 | `bootc status` gave no answer once while the PC started, and greenboot made the picked version the default | Asked a second time after 5 seconds. Without any answer for the whole start it is as before |
| R366-13 | `ujust tgos-updates dev` and `nvidia` in a picked version did not say that the other version goes | They name it and ask |
| R366-15 | The picked version's own address named that version: no update came, and the seven days ran out all the same | No day counts then, and the page does not speak of waiting |
| R366-17 | A PC that is used every fifth week, always in the picked version, never got an update | The days begin anew after half a year without an update that waited, not after four weeks |
| R366-08 | `ujust update` said "completed" and not that it had loaded nothing | It shows the page's sentence |
| R366-20 | The page said that a pinned version's settings will be lost | It says that the version stays in the boot menu with them |
| R366-21 | The build did not notice another time in Bazzite's timer | It stops |
| R366-09, -14, -16 | The guide lacked the way between two developer builds, the exception when an update waits for the restart, and Bazzite as the older version | Added |
| R366-22 to -27 | Six planted faults that no test noticed | A test notices each |

R366-01, -03 and -04 were settled by the first change itself ([D-430](../../docs/decisions.md#d-430), points 7, 2 and 6): the pinned third line, and how the seven days are counted. R366-06 was about its documents, which were corrected. R366-12, an update after `sudo bootc rollback`, is as intended: that command
says which version the person wants. R366-19 is left: `rpm-ostree` gives no answer before and none after an update, for more than three minutes, and the next run takes that update for one that a person loaded.

## The third line on a PC with an added package

E-864, UNIT. The walks through every start and every power loss (`tests/softboot.py`) had one gap: their PC had no added package. With one, greenboot goes back with `rpm-ostree` and not with `bootc`, and `rpm-ostree` makes the entry after the running one the first line
(its source, 2026.3: `rollback_transaction_execute`). The model follows that now, and it asks after each start and each power loss whether a third line that nobody picked is the next start.

With the program of before it was, within a few steps: an update that never finishes a start, then the second line, and the power goes after greenboot's step, or the check fails once. The next daily update then runs in the old, pinned version and removes the one with the settings in use, as in
[the case of the older version](../older-version-once/README.md). TGOS now makes the running version the first line before greenboot's check ([D-430](../../docs/decisions.md#d-430), item 8). `test_with_an_added_package_the_third_line_never_becomes_the_first` and `test_the_second_line_with_an_added_package_and_a_third_one`
(`tests/test_edge_recovery.py`) and six in `tests/test_unfinalized_trigger.py` fail with the program of before.

The same walks with up to three power losses in a row, with a change of the boot menu that fails, and with a `bootc` that gives no answer at the shutdown found no other way for the third line. Two known limits stay: when neither of the first two lines works (D-430, limit 7), and the second between
greenboot's passed check and TGOS's note after it (limit 1).

## A third review

2026-12-29, UNIT. Four reviewers took one area each of all that is above, and each find was run again by somebody else: 28 finds. One was refuted. Two are limits that are now written down ([D-430](../../docs/decisions.md#d-430), limit 13, and the end of item 8). Eight were about texts and counts. The others are repaired, each with a test. Those that change what a PC does or says:

| What happened | Now |
|---|---|
| After four starts of Windows on a PC with an old boot menu, the help page gave a day to get the settings back. The daily update can come a quarter of an hour after that very start | Updates wait there for the version that was in use, as after a pick |
| On a PC with an added package, `ujust tgos-updates` in a picked version did not ask before it took the place of the version in use | It asks |
| `hold`, `nvidia` and `dev` did not ask when the version in use is the same image with one more kernel parameter | They ask |
| A version was loaded by hand in a picked one, and then the pinned third line was started: the daily update removed both newer versions | Updates wait there too, on seven days at most |
| An update that was put off was tried again after an hour, but not when the PC was restarted meanwhile | An hour after each start as well, once ([output](../fixes/real-systemd/retry-after-restart.txt)) |
| The notice promised "the next version as usual" on a PC that was on hold again | It says that the PC is on hold, and which command ends that |
| With Bazzite as the other version the page named a command that Bazzite does not have, and called it "TGOS" | It names one that works there |
| The notice for a PC that is always switched off hard named a step that does nothing at that moment | It says why the update never comes, and how to switch the PC off |
| greenboot's check was switched off after a start of the third line, and switched on again later: an old count led away from a good version | What was set aside goes when the check is switched off |
| The build let a daily timer without `Persistent=true` pass, and a required check of greenboot that is a link | It stops |
| One power loss after TGOS had turned the boot menu around, with a count of greenboot's own that had ended: the broken version started for good | The count begins anew first |
| `ostree` cannot turn the menu around, and GRUB cannot load the first line: the PC waited at the boot menu for up to four starts | GRUB starts the second line until a check has passed |
| The report about a first start said PASS for a start in which the PC went back | It says FAIL |

## A test of the way back, and random lives

2026-12-29, UNIT. An independent tester took the way back of [D-430](../../docs/decisions.md#d-430), item 8, and let one program after the other give no answer, in one call or for a whole start, with a power loss at each write. The finds, and what a PC does now:

| What happened | Now |
|---|---|
| N does not start and `ostree` cannot turn the menu around: A runs, and GRUB is told to start the second line until a check passes. In a later start the menu *is* turned around, by TGOS or with `ujust tgos-updates` or its `back`, which the help page names for this moment. The second line was N from then on. After `back` no power loss was needed: the PC started N at the next restart and at every one after it | The count begins anew before the menu is turned around |
| greenboot alone had counted a version, or GRUB could not load it. A ran well, and later four of its starts ended early: the broken version again, for good | What was left is noted there too |
| One slow answer of `bootc` in the start that comes back, and a power loss: the broken version for good | It is asked twice, and without an answer the count begins anew |
| Somebody picked A at the first start of a good N, `ostree` failed, and the power went: N was listed as one that had not finished starting | It is not |
| `ostree` fails in every start: four starts of N after each start of A | N is not started again |
| `ostree` fails and A fails its check: a restart after each, without end when GRUB cannot load N | One restart, then A stays |

Then a simulated PC went through random lives of ten starts each: updates that work or are broken in one of three ways, picks in the boot menu, `back`, power losses, and programs without an answer, with the same course of events for the old and the new program. After each step the copy of the PC goes on without any fault, and it is asked whether a version that works is reached.
@@LIVES@@ Each life in which the new program did worse than the old one was looked at. They showed the `back` of the first line of the table, and two gaps that are older than this work: an update that never starts was not counted when `record` had no answer in the session that loaded it, and it was tried
again and again when it had no added package and the version before had one. What stays are the limits of D-430 and D-112, first of all the second between greenboot's passed check and `arm-next`.

`tests/test_edge_recovery.py`, from `without` on, has a test for each. With the program of `dev` 140 of 154 cases fail there.

## Left for later

Each is rare, or its repair is a larger change than fits before 0.9 ([KI-498](../../docs/known-issues.md)). No case here loses a file of a person, and in each the PC starts, or the boot menu starts it.

| Case | What happens | What helps until then | Smallest repair |
|---|---|---|---|
| UP-06 | A PC that only sleeps gets no message while its updates are put off (metered, busy, low battery) | A restart shows it | Look for the note in the person's session too, as for disk errors |
| UP-07 | An app whose source is gone or has another key stops updating, and the daily update counts as good | `flatpak update` names it | Read uupd's lines about apps, and tell after two weeks |
| UP-08 | The disk is short of space, and an update restarts itself once for a kernel parameter: the version before leaves the PC before the new one passed its check | 20 GB or more free | Keep the version before with a smaller limit while the running one has not passed its check |
| UP-09 | The rule for signatures cannot be repaired (the file cannot be written): updates go on under the weaker rule | The journal names it | Compare the rule before each update and leave the update out |
| UP-11 | A boot menu that does not count (an old Bazzite that was changed to TGOS, `/boot` on btrfs or RAID): a failed check restarts the PC without end | The second line of the boot menu | Count in TGOS where GRUB did not |
| UP-13 | No version passes the check, for a reason in the PC itself: each daily update costs six starts | Repair the reason, or `ujust tgos-updates hold` | Treat the version that was left like one on the list until the running one has passed |
| UP-14 | A new GRUB replaces the old one before the new version has passed its check | None is needed today: no such GRUB is known | Wait for the check, and keep the old folder |
| UP-18 | The check before publishing uses the newest tools, not those of older versions | None on a PC | Look at the form of the signature and of the layers too |
| UP-20 | A kernel parameter that waits for a restart is lost when the daily update brings a new version first | Set it again after the restart | Say so, or carry it over |
| UP-28 | An added package makes an update fail, and the update itself is skipped too | `ujust tgos-updates status` has the command for another try | Name the package as a possible cause |
| UP-29 | The help page and the guide need the internet | Read them on a phone | Put both on the PC |
| UP-31 | `ujust update` always ends without an error, and prints an empty line for some causes | `journalctl -u uupd-manual.service -n 20 -o cat` | A recipe of TGOS's own |
| UP-35 | Somebody switched on the automatic updater of `bootc` or `rpm-ostree`: it does not know the list of skipped versions | `sudo systemctl disable --now bootc-fetch-apply-updates.timer rpm-ostreed-automatic.timer` | Ask the list there too |
| UP-36 | GRUB is set to remember the last choice: the older version starts again after each update | Take `GRUB_SAVEDEFAULT` out of `/etc/default/grub`, then `ujust regenerate-grub` | Forget a remembered line of TGOS at the shutdown |
| UP-37 | TGOS was changed to a system without greenboot, and starts again by itself after four short sessions | `sudo grub2-editenv - unset boot_counter` there **[UNTESTED]** | Count nothing for a system without greenboot |
| UP-38 | Another Fedora-based Linux is installed onto TGOS's disk and takes its place in the boot folder | Put TGOS's boot files back from a USB stick; not described yet | A row in the guide |
| UP-39 | An update that failed its check is not listed when the log of its last start was only in the memory | Free space on the disk | Note the version in GRUB's environment |
| UP-41, UP-42 | An update broke the network, or `/boot` cannot be written: the notice does not name the cause | The page Updates has the way back | One more sentence each |
| UP-45 | A filter blocks the page with which the PC tests its connection: no automatic update | `ujust update`; the help page names it | Ask the registry instead |
| UP-46 | The clock was years ahead once, and the PC is off at 4 a.m. each day: no daily update | `ujust update` | Repair a stamp that lies in the future |
| UP-47 | The system part of the updater was switched off by hand, and the page still says that the update went well | `/etc/uupd/config.json` | Say so |
| UP-49, UP-62 | bootc changes the form of its answers, or TGOS is published for several platforms | None is needed today | Ask for the form by its number; refuse to publish an index |
| UP-55 | `ujust configure-grub hide` does not hide the boot menu, and one second becomes five | None: the menu is the way back | Take the two choices out of the Portal |
| UP-57, UP-58 | Homebrew leaves out programs from sources that it does not trust, and waits when another part of the update failed | `brew upgrade` | Say so; start it after a failure too |
| UP-59 | The weekly message about missing updates counts as told although nobody was logged in | The next one comes a week later | Keep it for the next start |
| UP-60 | The end mark of TGOS's block in `custom.cfg` was removed by hand: the lines for General mode get old | Remove the block; the next start writes a new one **[UNTESTED]** | Write it anew by itself |
| UP-61 | The power fails between the exchange of GRUB and bootupd's note of it, on a PC without Microsoft's certificate of 2023 | None is needed for the start itself | Take a GRUB that is byte for byte the new one for the new one |
| UP-66 | `systemctl soft-reboot` with a loaded update takes the update back | An ordinary restart | Leave such a start alone |
| UP-67 | After a package was added, a restart by the board's watchdog within the hour costs one more restart | None is needed | None |

## What was not shown

No case ran on a real PC. Most ran in tests with stand-ins for `rpm-ostree`, `bootc` and GRUB, or with single programs of the image in a container; [Windows in the boot menu](../windows-from-the-menu/README.md) and
[the older version for one start](../older-version-once/README.md) also ran in a whole virtual PC.
