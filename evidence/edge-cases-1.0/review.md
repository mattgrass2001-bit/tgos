# Independent reviews of D-176

Both on 2026-12-22, by separate agents that had not written the change.

## First review

The reviewer had the diff, the program and the simulation, wrote programs of its own,
ran the program in a mount namespace with a real ext4 `/boot`, and was asked to break it. Verdict: "not ready", no blocker, seven findings. All
were confirmed and handled before the pull request. The reviewer's scenarios were run again on the new code, and behaved as wanted.

| No. | Finding | What was done |
|---|---|---|
| 1 | An update that is loaded after three starts that were cut off inherits a count that is nearly at its end, and is listed as failed after one start | `settle` tells whether the count's end was taken by GRUB (`taken`) and lists only the version that was counted. Test: `test_an_update_loaded_after_three_starts_that_were_cut_off_starts_next` |
| 2 | A name in `tgos_counted` that an older TGOS left behind makes a healthy version one that "was left before it passed" | `went_back` asks the journal of the start before for greenboot's own line, and does not conclude it from names alone. Test: `test_a_name_that_an_older_tgos_left_behind_is_no_failed_version` |
| 3 | After `rpm-ostree cleanup -r` in a session the count goes on although only one version is left; its end is the firmware's settings | The count is taken back at the shutdown (`arm-next`) and at the next start (`settle`). What is left: a cleanup, then a power cut, then four starts that die before `unfinalized` (limit (b) of D-176). Test: `test_the_only_version_left_is_not_counted_any_more` |
| 4 | When no version passes the check, the PC changes from one to the other for ever, with four restarts each time | `rest`, from `ExecStopPost=` of greenboot's check: GRUB stays with the running version. Tests: `test_with_no_version_that_passes_the_check_the_pc_comes_to_rest`, `test_rest_changes_nothing_else` |
| 5 | GRUB reads ext4 without its journal. After `grub2-editenv` the change was not in its place on the disk for about 30 s | `sync -f` after each change. Test: `test_every_change_of_grubs_environment_goes_to_the_place_where_grub_reads_it` |
| 6 | A PC that hibernates again and again with a loaded update ends its count, although each start was a wake-up | The run after each wake-up starts the count again also with a loaded update, and reads GRUB's file past the kernel's cache. Test: `test_hibernating_with_an_update_loaded_does_not_end_the_session_either` |
| 7 | (a) An update that greenboot itself took back is a possible end for a later count. (b) A power cut in greenboot's own clearing leaves its trigger without a count; a later choice in the menu then becomes the default | (a) The version is noted in `tgos_left`. (b) `unfinalized` clears a trigger without a count. Tests: `test_an_update_that_greenboot_took_back_is_no_end_for_a_later_count`, `test_a_choice_in_the_menu_after_a_cut_in_greenboots_own_clearing_stays_a_choice` |

Also noted, and left as it is: a GRUB environment whose 1,024 bytes are full and hold no `#` takes no further value. TGOS writes four short names,
greenboot three; the block is not close to full.

## Second review

Of the whole branch, after the first review's faults were handled. The reviewer wrote a second walk on top of the simulation: three entries in the
boot menu, both ways back (bootc's and rpm-ostree's), restarts before the check has passed, two deployments of one image, `back`, and greenboot's
real words in the journal. Verdict: "ready after fixes". Handled before the pull request:

| No. | Finding | What was done |
|---|---|---|
| 1 | `settle` cleared the count when the counted version ran as the second entry. (a) `rpm-ostree kargs` makes a second deployment of the same image, which greenboot cannot tell from the first. If it never starts and the power goes in the start that came back, it started for good. (b) The same after `ujust tgos-updates back` with a power cut instead of a restart, when the older version no longer starts | The boot menu's first entry is counted instead. `back` starts that count itself, right after it has turned the menu round. Tests: `test_the_same_version_with_another_kernel_parameter_that_never_starts`, `test_a_power_cut_after_a_kernel_parameter_that_does_not_start`, `test_an_older_version_that_a_person_went_back_to_and_that_stops_working`, `test_back_and_a_power_cut_instead_of_a_restart` |
| 2 | An update that took over the running version's count also took over its low number, so one start that was cut off could list it | It gets all of its own starts. Test: `test_an_update_gets_all_its_starts_after_starts_that_were_cut_off` |
| 3 | Finding 7 (b) of the first review was handled for the running version's count only, not for an update's first passing start | Both. Test: `test_a_choice_in_the_menu_after_an_update_whose_clearing_was_cut_stays_a_choice` |
| 4 | Limit (c) of D-176 said less than is true: a power cut during the check ended the rest for good, and so did a second update that never starts | The rest is written before the check too, and an update that is loaded meanwhile is counted. The limit that is left is described as it is. Tests: `test_a_resting_pc_stays_when_the_power_goes_during_the_check`, `test_an_update_that_never_starts_does_not_hold_a_pc_that_rests` |
| 5 | Without an event log that can be read, a TPM that hangs counted as one that answers | One PCR is read then. Test: `test_without_an_event_log_one_pcr_is_read` |
| 6 | Seven checks of `lab/edge-cases.py` could pass although the case had not happened (no sleep, a full `/boot` that was mounted read-only, another device looked at) | Each case now checks that it happened. Test: `test_a_case_that_did_not_happen_does_not_pass` |

The simulation has two deployments of one image, `back` and greenboot's real words now. The reviewer also noted two rare ways to the version that
does not start which need restarts before the check has passed and a choice in the boot menu that is cut off; they are as before D-176.

## The release thread's review of pull request 216

It read the change to the image, ran the tests and added walks with a second update of each kind. "OK to merge", with one finding that did not stop it:

| No. | Finding | What was done (E-356) |
|---|---|---|
| W-1 | A version that a person chose in the boot menu fails the check, and the next update never starts: the older version is gone, and the PC does not come to rest in the one that can be used | The walk now knows PCs on which no version passes, and asks for rest there. That showed KI-227, which needs no power cut: greenboot's own count of a single version that fails the check ends in the firmware's settings. Both are fixed. Tests: `test_an_update_that_turns_bad_and_another_one_after_it`, `test_an_installed_pc_whose_check_fails_from_the_start_can_always_be_used`, `test_two_versions_that_fail_the_check_and_an_update` |

## The release thread's review of pull request 219

That is the change for W-1 and KI-227. It wrote tests and walks of its own again. Two findings and a remark, and two more faults that turned up while they
were handled (E-357):

| No. | Finding | What was done |
|---|---|---|
| R219-1 | The boot menu is turned round, and the power goes before the ended count is cleared, when no note says whose count it was. GRUB then starts the second entry at every start; when that one fails the check, the first one, which works, never runs again | The first entry gets its starts again, counted. Test: `test_the_first_entry_gets_its_turn_when_nothing_says_that_it_does_not_work` |
| R219-2 | On a PC at rest, an update that never starts holds the PC when `arm` could not name it at the shutdown | It is counted without a name, on every PC. Test: `test_an_update_that_nothing_can_name_at_the_shutdown_is_counted_all_the_same`. When nothing can be written at all, it stays so: limit (f) of D-176 |
| | `chosen_by_hand`, the walk's one exception, excused a PC after any choice in the boot menu | It asks for a choice of just that version after the good update was written into the menu. Walks without any choice by hand have no exception: `test_without_a_choice_in_the_boot_menu_there_is_no_exception` |
| own | The running version worked and never starts again, and the older one fails the check. One damaged disk can cause both. The older version gave the other one its turn, and GRUB started it at every start, for good | A version that used up a whole count gets no further turn. Tests: `test_a_version_that_worked_and_never_starts_again_does_not_hold_a_pc_whose_older_one_fails_the_check`, `test_the_running_version_later_breaks_and_the_older_one_fails_the_check` |
| own | A person takes the older version at the last start of a count: the running version's count ended with that | It keeps one start. Test: `test_a_choice_in_the_boot_menu_does_not_end_the_count_of_the_other_version` |
| own | The limit that was written down for `ujust tgos-updates back`: a power cut between turning the menu round and starting the count left the older version uncounted | It is counted before the menu is turned round. Tests: `test_an_older_version_that_a_person_went_back_to_and_that_stops_working`, `test_a_boot_menu_that_back_cannot_turn_round_leaves_the_running_version_counted` |

It read the second version too and ran 712 tests on it: "OK", with a note on `first_again`, which is now one of D-176's consequences.
