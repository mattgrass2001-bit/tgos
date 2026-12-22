# Independent review of D-176

2026-12-22. The reviewer (a separate agent that did not write the change) had the diff, the program and the simulation, wrote programs of its own,
ran the program in a mount namespace with a real ext4 `/boot`, and was asked to break it. Verdict: "not ready", no blocker, seven findings. All
were confirmed and handled before the pull request. The reviewer's scenarios were run again on the new code, and behaved as wanted.

| No. | Finding | What was done |
|---|---|---|
| 1 | An update that is loaded after three starts that were cut off inherits a count that is nearly at its end, and is listed as failed after one start | `settle` tells whether the count's end was taken by GRUB (`taken`) and lists only the version that was counted. Test: `test_an_update_loaded_after_three_starts_that_were_cut_off_is_not_listed` |
| 2 | A name in `tgos_counted` that an older TGOS left behind makes a healthy version one that "was left before it passed" | `went_back` asks the journal of the start before for greenboot's own line, and does not conclude it from names alone. Test: `test_a_name_that_an_older_tgos_left_behind_is_no_failed_version` |
| 3 | After `rpm-ostree cleanup -r` in a session the count goes on although only one version is left; its end is the firmware's settings | The count is taken back at the shutdown (`arm-next`) and at the next start (`settle`). What is left: a cleanup, then a power cut, then four starts that die before `unfinalized` (limit (b) of D-176). Test: `test_the_only_version_left_is_not_counted_any_more` |
| 4 | When no version passes the check, the PC changes from one to the other for ever, with four restarts each time | `rest`, from `ExecStopPost=` of greenboot's check: GRUB stays with the running version. Tests: `test_with_no_version_that_passes_the_check_the_pc_comes_to_rest`, `test_rest_changes_nothing_else` |
| 5 | GRUB reads ext4 without its journal. After `grub2-editenv` the change was not in its place on the disk for about 30 s | `sync -f` after each change. Test: `test_every_change_of_grubs_environment_goes_to_the_place_where_grub_reads_it` |
| 6 | A PC that hibernates again and again with a loaded update ends its count, although each start was a wake-up | The run after each wake-up starts the count again also with a loaded update, and reads GRUB's file past the kernel's cache. Test: `test_hibernating_with_an_update_loaded_does_not_end_the_session_either` |
| 7 | (a) An update that greenboot itself took back is a possible end for a later count. (b) A power cut in greenboot's own clearing leaves its trigger without a count; a later choice in the menu then becomes the default | (a) The version is noted in `tgos_left`. (b) `unfinalized` clears a trigger without a count. Tests: `test_an_update_that_greenboot_took_back_is_no_end_for_a_later_count`, `test_a_choice_in_the_menu_after_a_cut_in_greenboots_own_clearing_stays_a_choice` |

Also noted, and left as it is: a GRUB environment whose 1,024 bytes are full and hold no `#` takes no further value. TGOS writes four short names,
greenboot three; the block is not close to full.
