# Round 12: releases, update keys, help texts and the change of names (E-932)

### RL-01 The guide does not say where else the BitLocker key can be, or to stop when there is none

high, now and then, read in the code, 0.1.10 has it

- **When:** Windows stays on the PC. The person opens aka.ms/myrecoverykey as told and sees an empty list, because the key belongs to another family member's account, to a work or school account, to the first owner of a used PC, or was printed or saved to a file. The person goes on to the firmware settings (Secure Boot, TPM, boot order).
- **What happens:** Windows stays on the PC and the list at aka.ms/myrecoverykey is empty: every text says only that the key is 'usually' there, and none names the other places, a command that shows it, or 'change nothing without it'. Somebody who goes on can meet Windows' question for a key that nobody has, and loses the files if the firmware change cannot be undone.
- **Smallest repair:** One paragraph in section 1 of the guide, linked from each place that names the key: look in the work or school account, printouts and USB sticks; in an administrator's terminal `manage-bde -protectors -get C:` shows the key while Windows runs; without a key change nothing in the firmware, and if Windows already asks, put the setting back first.
- **Test:** UNIT: each player page that names the key links to the paragraph, and the paragraph has the command and the stop. Real hardware: a Windows 11 PC with device encryption, Secure Boot changed and changed back.
- **Seen in:** docs/install-and-recovery.md:46-49, 390, 753, 858; README.md:86-87; docs/when-something-goes-wrong.md:22-23, 195, 207, 286; src/tgos/dashboard/simple.py:28. The claim's tools/check-windows-pc.py:705 is wrong: the file has 586 lines, the sentence is at 544-545. A grep of README, both guides and check-windows-pc.py for manage-bde, work or school account, aadrecoverykey and 'no recovery key' found 0; on the remote branches 'manage-bde' stands only in the evidence of of pull request 365. v0.1.10 has the same text (its install-and-recovery.md:56). Two parts of the claim are overdrawn. (1) The guide says to have the key ready BEFORE any change, so somebody without a key who goes on does not follow it word by word. (2) Microsoft's page, as read through a summary, says a reset is needed when the key is missing AND the change cannot be undone, so putting the setting back is a way out that the claim leaves out. A BIOS update, which the texts also advise (when-something-goes-wrong.md:207-210), may not be undoable. Nothing was run on a Windows PC, so the chain to lost data has a gap and this is not holds_release.

### RL-12 The guide says that an update on the same Bazzite is 1 to 2 MB; since 0.1.9 it is about 270 to 290 MB

medium, common, shown by a run, 0.1.10 has it

- **When:** A person on a slow or paid line plans by the guide. Or a PC follows developer builds, where every build is loaded.
- **What happens:** A person on a slow or paid line plans by the guide. Every new TGOS on the same Bazzite, and every developer build, loads one layer of about 270 to 290 MB, nearly all of it TGOS's own initramfs; a connection marked as metered is still left alone.
- **Smallest repair:** Change the sentence to about 0.3 GB. A layer of its own for the initramfs helps only while that file stays the same byte for byte: 0.1.10 and today's developer build are on the same base and have different ones (sha256 b5e382bd... and d0521b17...).
- **Test:** UNIT or release run: sum the layers that the new image does not share with the last version and compare the sum with the number in the guide.
- **Seen in:** docs/install-and-recovery.md:505 (v0.1.10: line 554) says 'A new TGOS on the same Bazzite is 1 to 2 MB'. Own anonymous read of the manifests at ghcr.io: TGOS's layer is 1.4 MB (0.1.7), 1.6 (0.1.8), 270.6 (0.1.9), 272.1 (0.1.10), 285.6 (tgos-dev:latest). New against the version before: 0.1.8 to 0.1.9 270.6 MB, 0.1.7 to 0.1.8 3110.7 MB, 0.1.9 to 0.1.10 3539.0 MB. The cause is now measured: the layer of 0.1.10 holds usr/lib/modules/7.3.9-ogc1.1.fc45.x86_64/initramfs.img with 269,432,875 of 277,146,296 bytes unpacked; the layer of 0.1.8 has no initramfs. DEVELOPMENT.md:391 (E-495) already records 270.6 MB for one update, and KI-351 names 0.27 GB, but neither corrects the guide.

### RL-03 The release run passes a version in which a system service has failed

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A new version or a new base has a system service that fails at every start and is not one of greenboot's required checks.
- **What happens:** The release run records 'system state: degraded' and the failed units, and lab/release_judge.py passes every stage all the same. For 0.9 three VM cases outside the release run would notice it on the desktop image; nothing checks the NVIDIA edition, and the short plan for a version that only brings a newer kernel (docs/build-and-test.md:988-997) does not list those three cases.
- **Smallest repair:** Let the judge read the 'system state' line of update, fallback and leave: only 'running' passes, and a missing line fails. For the NVIDIA log compare the line 'failed units' with a short list with reasons (the two nvidia-cdi-refresh units), and refuse ActiveState=failed in restarts.txt.
- **Test:** UNIT: tests/test_release_judge.py with the recorded logs changed to 'degraded', with the line taken out, and with one more failed unit in the NVIDIA log; each must be refused, and the real logs of 0.1.10 must pass.
- **Seen in:** Ran a copy of lab/release_judge.py on the logs of 0.1.10 with 'system state: running' changed to 'degraded': update 'RESULT: PASS (14/14 facts)', fallback '(6/6 facts)', leave '(10/10 facts)'. The unchanged NVIDIA log (evidence/M5/0.1.10/nvidia-open.txt:14 'system state: degraded', failed units nvidia-cdi-refresh.path and .service): '(7/7 facts)'. restarts.txt with ActiveState=failed for 9 services, among them NetworkManager and greenboot-healthcheck, plus the end line that is asked for since then: '(5/5 facts)'. No judge function reads 'system state' or ActiveState=failed (judge_restarts looks only at NRestarts, auto-restart and activating). lab/release-all.sh:147,159 end with '|| true'; lab/image-install-test.sh:72 prints the failed services, and the judgment of step 4 does not read them. Partly caught elsewhere: docs/release-criteria-0.9.md 'When testing ends', rule 2, wants all VM cases once on the version itself, and three of them do fail on a failed unit: lab/edge-cases.py:7092-7093 (KI-420), 7322-7324 (fifty starts), lab/install-cases.py:151-152.

### RL-04 The documented search for personal data misses most kinds of it, and no test looks at plain text files

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A log of a real PC is committed as a plain text file with a serial number, machine-id, network name, Steam id, public IP address, upper-case MAC address, NVMe id, or an e-mail address ending in .de or .ch.
- **What happens:** A log with a serial number, machine-id, network name, public IP address, upper-case MAC address, NVMe id or a .de address is committed as plain text. The command of rule 4 prints nothing, the unit tests stay green, and only the written advice to cut such things by hand stands in the way.
- **Smallest repair:** Give tools/archive_privacy.py a mode that reads a diff or plain files, add patterns for serials, UUIDs, machine-ids, SSIDs and public IP addresses, and name that command in rule 4. It needs an allow-list from the start (unit names, @openssh.com, QEMU's MAC prefix), or it reports over a thousand harmless files.
- **Test:** UNIT: a file with one made-up line of each kind, every line must be named; and a run over all tracked text files that must be empty with the allow-list.
- **Seen in:** Own run in a scratch folder: the command of CONTRIBUTING.md:33 on 23 made-up lines found 3 (lower-case MAC, ata- id, /home/). The GENERIC rules of tools/archive_privacy.py found 12 of the same 23; both missed serial numbers, SMBIOS UUID, machine-id, SSID, Steam id, IPv4, IPv6 and the host name. tests/test_archive_privacy.py:535 and :590 apply those rules only to archives and to UTF-16 strings of files with zero bytes. No workflow runs a check over plain text (grep for 'personal' and 'privacy' in .github: no hit). Partly documented already: docs/build-and-test.md:1090 says serial numbers in free text are not looked for, and the step for tools/redact.py says to cut serials, disk ids and MACs by hand. v0.1.10: same command in CLAUDE.md:33. We also ran the GENERIC rules over all 11,092 tracked text files: 1,291 files hit as 'e-mail address', and the most frequent hits by far are unit names such as x@1000.service and key types @openssh.com. By their prefixes the MAC addresses are QEMU, random or test values; the one prefix of a real maker stands only in a test and its review. We found no leak, but we did not check every hit.

### RL-11 The guide does not say what to do when Windows offers less than 64 GB to shrink

medium, now and then, read in the code, 0.1.10 has it

- **When:** One disk with Windows. In Disk Management 'Shrink Volume' offers much less than the free space, because of files that Windows cannot move.
- **What happens:** Windows cannot move some files (page file, restore points), so 'Shrink Volume' can offer much less than the free space. The guide allows this way only with 64 GB of empty space and names no next step except, elsewhere, a second disk; the person is stuck, and no data is lost by following the guide.
- **Smallest repair:** Add two sentences at step 4: if Windows offers less than 64 GB, take a second disk, or do what Microsoft's page says (turn the page file and System Restore off for a moment, which deletes the restore points, restart, shrink, turn them on again), with the link.
- **Test:** Real hardware or a Windows 11 VM with a page file and restore points near the end of C:. Follow the new sentences and compare what 'Shrink Volume' offers before and after.
- **Seen in:** docs/install-and-recovery.md:94-95 and 192-193 say only '64 GB or more of unallocated space (in Windows: Disk Management, "Shrink Volume"; back up first)'; v0.1.10 has the same (lines 104, 221). A search for shrink, page file and hibernation in docs, README and the lists of the earlier rounds finds no step for this; IN-11 is about the installer that accepts too little space, not about how to get more. Microsoft's page 'Shrink a basic volume' (read today): 'certain files like the paging file or the shadow copy storage area can't be automatically relocated. Also, you can't decrease the allocated space beyond the point where the unmovable files are located'; event 259 names the file. Already there: the guide calls a disk of its own 'the simplest', and README says the same.

### RL-15 A second newer Bazzite only changes the text of the open issue, and nobody gets a message

medium, now and then, shown by a run, new since 0.1.10

- **When:** The daily base news has already opened its issue. A later Bazzite image brings a kernel that repairs a serious flaw.
- **What happens:** While the issue about a newer Bazzite is open, each later image, also one with an urgent kernel repair, only replaces the issue's text. The first image did send a message and the text names the new kernel, but the later one is seen only by somebody who opens the issue or runs tools/base-news.py, which CONTRIBUTING.md asks for before work starts.
- **Smallest repair:** Read the old text of the issue and add a comment when the digest of the newer image is not in it. Compare the digest and not the whole text, because the ages in days change every day.
- **Test:** UNIT: extend test_the_one_issue: an open issue whose text has another digest gives one POST to /issues/7/comments; the same digest gives none.
- **Seen in:** Ran tools/base-news-issue.sh with stand-ins for gh and base-news.py (open issue 7, a new digest and kernel 7.3.12). The only calls were the GET of open issues and `gh api -X PATCH repos/o/r/issues/7 -f body=...`; no call to comments. tests/test_base_news.py::test_the_one_issue demands exactly this (case 'still'). The workflow runs base-news.py without --records (.github/workflows/base-news.yml), so the text names the kernels but no number of repaired flaws. That GitHub sends no message for an edited text is known behavior and was not tried here. tools/base-news-issue.sh is not in v0.1.10; the workflow is on main.

### RL-18 A PC on hold is not told that a newer version is out or that its own version was withdrawn

medium, now and then, shown by a run, 0.1.10 has it

- **When:** The notes of 0.1.10 tell owners of some ASUS AM4 boards and Fanatec wheels to run 'ujust tgos-updates hold'. Later a repaired version comes out, or the held version is withdrawn or its key stolen.
- **What happens:** TGOS does not ask the page of releases on a held PC and gives no notice. Only Bazzite's general warning comes, after a month up to 0.1.10 and after 90 days from 0.9 on, and the help page's entry for it does not mention a hold.
- **Smallest repair:** On a held PC ask the page too, and say once per newer version, and once when the held version's release is called withdrawn, that `ujust tgos-updates` ends the hold. Add the hold to the help page's entry 'There hasn't been an update', and address the owners of the ASUS boards in the notes of the version with the repaired kernel, because their old version cannot tell them.
- **Test:** UNIT: tests/test_failed_updates.py, a PC held on tgos:0.1.9 with v0.9.0 out gives exactly one message in 40 days, and one more when 0.1.9 is withdrawn; a held PC with nothing newer gets none.
- **Seen in:** Ran dev's tgos-failed-updates with the stand-ins of tests/test_failed_updates.py for 40 days, PC held on tgos:0.1.9, 0.1.10 and 0.9.0 out, 0.1.9 named '(withdrawn)': no notice of any kind. The same PC following stable asked the page 40 times and got the notice 'no_updates'. Code: tgos-failed-updates:717-718 and 751-752. `status` on the held PC says 'nothing newer: held on version 0.1.9 ... (`ujust tgos-updates` ends that)', and the page Updates says it is on hold and how to end that. Corrections: (1) The consequence is partly recorded: the guide, section 6, says of a PC that loaded a version by its number 'TGOS doesn't tell you about newer ones. Look at the page of releases once a week', and D-396's Consequences say the same. (2) The owners whom the notes of 0.1.10 address stay on 0.1.9 or 0.1.8, so no change in 0.9 reaches them. There Bazzite's warning comes after a month (KI-427), not after 90 days. (3) The `hold` command itself says 'This keeps ... and stops all updates.'

### RL-19 Nothing notices when README, the guide, the notes or the deployment list still lack the newest version

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A version is tagged and stable, but the notes, README, the guide, the help page or deployments.json are forgotten, or one of README's three download links stays old.
- **What happens:** Each release needs several changes by hand, and the publishing list leaves out some of them. If README keeps the old link, a newcomer downloads the parts of the old version, and the guide's lines for the new file names fail after 7 GB; if the guide itself is forgotten, the old version is installed and then updates itself.
- **Smallest repair:** One unit test: the newest version in tested-images.json that has an installer checksum in release/ has notes and is the one that README, the guide and the help page name, with a grace for the time before the ISO is out. Add release page, upload, iso.yml, README and guide as steps to 'Publishing a version'.
- **Test:** UNIT: a made-up newest version in a copy of the repository; the test must name each place that still lacks it, and pass on the repository as it is.
- **Seen in:** In a copy of the repository with a made-up 0.9.0 in release/tested-images.json, boot-files.json and kernel-modules.json, 11 test files gave '3 failed, 543 passed': tables kept by hand in test_boot_files.py and test_kernel_modules.py, and one because our copy left out evidence/. None named the missing notes, the links, the guide or deployments.json. With README's three links set to v0.1.8, '.github/scripts/guide-join.py check' printed 'consistent: ... release v0.1.10' and exit 0, and test_player_texts, test_guide_join and the link checks did not notice. guide-join.yml runs for the guide and release/** only. The list 'Publishing a version' (docs/build-and-test.md, steps 1 to 8) does not name the release page, the upload of the parts, iso.yml, README or the guide; D-100's consequences name the upload and iso.yml. deployments.json is in step 4 of the list. So far each release was done right: README, guide and deployments.json name 0.1.10.

### RL-26 No text says how to get Windows back after TGOS was given the only disk

medium, now and then, read in the code, 0.1.10 has it

- **When:** TGOS was installed on the whole disk of the only PC in the home. Later the person wants Windows again.
- **What happens:** The guide says that an erased Windows has to be installed again, but not how, and not to make a Windows stick before the disk is erased. Somebody whose only PC runs TGOS then needs another PC or knowledge that the pages do not give.
- **Smallest repair:** One sentence in README step 1 and in the guide's box: before you erase Windows, make a Windows installation stick with Microsoft's tool, on a second stick. Add a short section after 7.6 for a PC on which only TGOS is left.
- **Test:** UNIT: a text test for the sentence in both places. VM: from a PC with TGOS alone, start a Windows installation stick made in Windows and reach its setup.
- **Seen in:** docs/install-and-recovery.md:116 is the only sentence: 'An erased Windows comes back only by installing it again.' A search of README, guide and help page on dev for 'media creation', 'Windows stick' and 'recovery partition' found nothing, and v0.1.10's guide has the same single sentence (line 128). Branch 3bzw9h adds sections 7.5 and 7.6, but for a Windows that is still on the PC. Its 7.6 step 2 names Microsoft's Media Creation Tool 'on another PC', and step 4 ends with 'Windows was on the erased disk: these steps cannot bring it back.' What weakens the claim: the same box tells the reader to use a spare PC, and README.md advises to stay on Windows or keep both when a game needs it.

### RL-02 The backup step does not say that the installer's stick must not hold the backup

medium, rare, read in the code, 0.1.10 has it

- **When:** The person owns one USB stick, saves photos on it in step 1 (back up), writes the installer on the same stick in step 3, and erases the PC's disk in step 4.
- **What happens:** A person with one stick saves files on it in step 1 and overlooks 'This erases the stick' in step 3. The backup is then gone from the stick, and step 4 erases the originals on the PC.
- **Smallest repair:** Add to README step 1, the guide's box in section 2 and the rescue text of the help page: 'Save it to another disk or to the cloud, not to the stick that becomes the installer.' In the README's list write 'a USB stick with nothing on it that you need'.
- **Test:** UNIT: a text test that the backup sentence in README, guide and help page excludes the installer's stick.
- **Seen in:** Dev and main have the same wording. README.md:79 lists one stick. README.md:86 'Save what you need' does not say where to. README.md:90 '3. Put it on the USB stick. This erases the stick.' Guide: docs/install-and-recovery.md:117 'Back up what you need' and :155 'This erases the stick.' Help page, 'Nothing starts at all': 'Copying them off needs some Linux knowledge', no target named. A search of README, guide and help page for a sentence that excludes the installer's stick found nothing, and branch 3bzw9h adds none for the first installation. What weakens the claim: the warning about the stick stands in step 3, before step 4 erases the PC's disk, so at that moment the files are still on the PC. The guide of v0.1.10 has the same two sentences (lines 129 and 183).

### RL-05 A change to American spelling could make TGOS say that a dead Intel graphics card is working again, with all tests green

medium, rare, shown by a run, about a part that is being built

- **When:** The planned change to American spelling runs over src/ and tests/ with a list of words.
- **What happens:** If the word change touches the kernel's own phrases in graphics.py and in its test, a failed restart of an Intel card is read as a successful one: the player is told that the driver restarted the card, where the right advice is to restart the PC. The code is right today, and 'Failed to reset chip' would still be recognized.
- **Smallest repair:** Put graphics.py line 73 and tests/test_graphics.py lines 215-216 on the spelling tool's list of words that stay. Let the image build check that i915.ko contains the phrases that RULES looks for.
- **Test:** UNIT: a list of the kernel's phrases outside the test's own text, compared with RULES; in the image build, a search for each fixed phrase in the base's i915.ko, amdgpu.ko and xe.ko.
- **Seen in:** Copied origin/dev to a scratch folder, replaced initialize/canceling/canceled by the American forms in src and tests, and ran it. `pytest tests/test_graphics.py`: '293 passed' before and '293 passed' after. stops_in() on the two kernel lines alone: '[(failed, True)]' before, '[]' after. On the order we expect from a failed reset ('GPU HANG', 'Resetting chip for', 'Failed to initialise HW following reset'): before "the driver couldn't restart it | fine: False", after 'the driver restarted it | fine: True'. src/tgos/graphics.py:73 has the British words, and `strings` on the base's i915.ko shows both lines ('Failed to initialise HW following reset (%d)', 'cancelling all in-flight rendering'). tests/test_graphics.py:215-216 holds the same words typed by hand, and nothing compares them with the module. Corrected parts: the key 'cancelled' is harmless, because both files change together (tests/test_dashboard_simple.py after the change: '173 passed'). rc-pinnacle-gray.ko and 'Behaviour Interactive' are in data/, not in src/ or tests/. The tool of that change was not on GitHub yet and was not looked at. v0.1.10 has no src/tgos/graphics.py.

### RL-06 After 0.9.0 with new keys is withdrawn, the command that the guide and the journal name for going back to 0.1.10 is refused

medium, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 376, seen in a VM (E-704, [D-362](../../docs/decisions.md#d-362)); not on a real PC
- **When:** 0.9.0 ships the new update keys (D-360) and is withdrawn; stable goes back to 0.1.10. A PC that has no older entry on its disk runs 'sudo bootc upgrade', as the texts tell it.
- **What happens:** 0.9.0 ships the new keys, stable goes back to 0.1.10, and a PC without an older entry (for example a fresh installation of 0.9.0) runs `sudo bootc upgrade` as the texts say. The signature is refused and the PC stays on 0.9.0 until a version with a higher number comes, which is the planned way back (D-304).
- **Smallest repair:** Say at docs/install-and-recovery.md:636 and in the two journal lines that the command works only when both versions have the same keys, and that after 0.9.0 the way back is the next higher number. Keep a build of the older content under a higher number ready when 0.9.0 becomes stable.
- **Test:** UNIT: the base's skopeo with throwaway new keys against tgos:0.1.10 (done here), and a text test of the three places. VM: a build with test keys, stable set back, then `sudo bootc upgrade`.
- **Seen in:** Run: the base's skopeo 1.25.1 with a policy of two throwaway keys against ghcr.io tgos:0.1.10: 'Error: Source image rejected: cryptographic signature verification failed: invalid signature'. With the present two keys the same command began to copy layers. bootc itself was not run. Texts that name the command: docs/install-and-recovery.md:636, tgos-failed-updates:1155 and 1258. The maintainer is warned: stable-in-container.sh prints 'PCs with $now trust other keys and refuse', and tests/test_update_keys.py:179 (test_stable_can_go_back_past_a_change_of_keys) knows the state. Overdrawn in the claim: the daily update asks first and loads nothing, so no notice about a signature appears, only the error in the terminal; `ujust tgos-updates back` works where the older entry is on the disk; docs/build-and-test.md:873 already says to publish a higher number. sign_version() in tools/update-keys.py would take 0.1.10 (read), but sign.sh wants TAG == v$VER and the tag v0.1.10 has the old script, so nothing attaches the new signature.

### RL-07 A version that was taken back is still called the newer one to install when its release name lacks the word 'withdrawn'

medium, rare, shown by a run, new since 0.1.10

- **When:** stable is moved back. The bad version's release is marked '(pulled)' or '(recalled)', or the withdrawal stands only in its notes. More than a day passes.
- **What happens:** stable was moved back, the documented step of putting 'withdrawn' into the release's name was missed or worded otherwise, and no higher version is out yet: after a day the page Updates of PCs on an older version says that a newer version is out, and after two weeks a notice does. Neither names the number, so the person has to look at the page of releases to load it and can see another wording in the name there; the case ends when the higher version is published.
- **Smallest repair:** Let the run that moves stable to a lower number stop, or at least warn, until the newer version's release has 'withdrawn' in its name (the release can be read without a login), and add 'look whether its name says withdrawn' to step 2 of the guide. Do not search the release notes for the word: the notes of the replacement will probably say that the version before was withdrawn, and that would hide the replacement.
- **Test:** UNIT: tests/test_update_source.py stable() with NOW_STABLE newer than VERSION and a stand-in release name without the word; the run must say so. UNIT: tests/test_failed_updates.py with any further words that are accepted in the name.
- **Seen in:** Ran PC.live(30 days) from tests/test_failed_updates.py in a copy of dev with four release names. 'TGOS 0.1.10 (withdrawn)' -> kinds ['none']. '(pulled)', '(recalled)', and the word only in the body -> 'no_updates' on day 15, why 'behind'. Code: image/files/usr/libexec/tgos/tgos-failed-updates:723 (`"withdrawn" not in str(r["name"]).lower()`). A PC on 0.1.11, with 0.1.10 named '(pulled)', gets only 'updated', so publishing the higher number ends the case. The rule about the word stands in docs/build-and-test.md:874-877 and in D-396 (docs/decisions.md, Consequences). .github/scripts/stable-in-container.sh warns when stable moves to a lower number, but does not mention the release's name. held_back is not in v0.1.10.

### RL-08 Repeating the run that made an older release stable moves stable back for all PCs, with warnings only

medium, rare, shown by a run, new since 0.1.10

- **When:** 0.9.1 is stable. Within 30 days somebody presses Re-run on the run that made 0.9.0 stable, or starts it by hand on the tag v0.9.0, whose tested-images.json does not know 0.9.1.
- **What happens:** 0.9.1 is stable, and somebody with write access repeats the run that gave out 0.9.0, or starts it on the tag v0.9.0, whose list does not know 0.9.1. The script takes the unknown version for one with other keys, warns, moves both editions to 0.9.0 and ends green; PCs that already run 0.9.1 (also from its ISO) keep it, the others stay on or get the older tested version, their page Updates says so after a day and a notice comes after 14 days, and moving stable forward again repairs it.
- **Smallest repair:** In stable-in-container.sh stop when the version that is stable now is not in KEYS. In stable.sh or image.yml refuse a lower number unless a separate input asks for it, which also stops a repeated run.
- **Test:** UNIT: stable() with NOW_STABLE=0.9.1, VERSION=0.9.0 and KEYS without 0.9.1 must end with an error and no copy to :stable. A second case with the extra input and a list that knows 0.9.1 must still move.
- **Seen in:** Ran stable() of tests/test_update_source.py on a copy, with NOW_STABLE=0.9.1, VERSION=0.9.0, KEYS without 0.9.1, and a stand-in skopeo that refuses an empty key list. Output: '::warning::PCs with 0.9.1 trust other keys and refuse tgos:0.9.0 ...', then 'ghcr.io/somebody/tgos:stable is now 0.9.0' and the same for tgos-nvidia, rc 0. The base's real skopeo 1.25.1 does refuse such a policy: '"keyDatas" contains no entries'. The script of v0.1.10 in the same state: 'PCs with 0.9.1 would refuse ghcr.io/somebody/tgos:0.9.0', rc 1, nothing copied. Code: .github/scripts/stable-in-container.sh:32-38 (an unknown version gives an empty list at line 4). docs/build-and-test.md:876-877 warns that the older tag's list does not know the newer version, but only as advice for a take-back done on purpose; nothing covers a repeated run.

### RL-17 The release run starts the NVIDIA edition once and does not judge its restarts, failed units or update rule

medium, rare, shown by a run, 0.1.10 has it

- **When:** A fault that exists only in the NVIDIA edition: an endless restart, an update rule that is not in force, or an update from the previous NVIDIA version that does not start.
- **What happens:** A fault that only the NVIDIA edition has, such as a service that restarts for ever, a failed unit or an update rule that is not in force, does not fail the release run. An update from the previous NVIDIA version is not tried there either.
- **Smallest repair:** In the stage nvidia also record the update rule and the restarts of services, and let the judge fail on a missing rule, a restart loop or a failed unit other than nvidia-cdi-refresh. Add one update from the last published NVIDIA version, or run github-nvidia-test.sh's checks before stable moves.
- **Test:** UNIT: judge_nvidia must fail for a log without 'update rule: in force' and for one with another failed unit. VM: the NVIDIA edition of the last version, update, start, back.
- **Seen in:** Ran judge_nvidia of lab/release_judge.py on the real log evidence/M5/0.1.10/nvidia-open.txt. That log says 'system state: degraded' and lists nvidia-cdi-refresh.path and .service as failed with 'start-limit-hit'; the judge says ok. It also said ok after we replaced the failed units with tgos-update-rule.service and greenboot-healthcheck.service, and after we added '--- update rule: MISSING'. lab/release-test.sh runs judge_restarts and the runtime checks only in the stage runtime (desktop), and the stage nvidia switches from the desktop image of the same version. Corrections: the failed unit in that log is known and harmless in a VM without a card (E-050, evidence/M4/0.1.10/cases/README.md:93). The deployment's digest is judged too. lab/github-nvidia-test.sh does check the update rule, the start and the way to the desktop edition and back, but it is step 7 of publishing, after stable has moved (step 6). No fault of the NVIDIA edition alone is known to have passed. v0.1.10 has the same gap.

### RL-23 About 90 days after a base was made, no job that uses it can run, not even the one that moves stable

medium, rare, shown by a run, 0.1.10 has it

- **When:** The pinned Bazzite base is older than about 90 days (for 45.20261221 around 2027-03-21), or a job runs on an old tag.
- **What happens:** When dev has kept the same Bazzite base for more than 90 days, or a job is started on an old tag, the first step stops because the base is gone, so stable cannot be moved from that commit and nothing can be rebuilt on that base. Moving stable works again from a branch with a newer base in lab/bases.sh; a repair of a version, or a take-back to an older base (D-088), then needs a newer base and its whole test.
- **Smallest repair:** Let tools/base-news.py, which already prints the age of the pinned base, warn from 60 days on. Write into docs/build-and-test.md that the run which moves stable can be started on any branch whose lab/bases.sh names a base that still exists.
- **Test:** UNIT: base-news.py with a pinned base that is 70 days old warns, also when it is still `stable`. UNIT: base-rule.sh with a stand-in podman that says 'manifest unknown' names the cause and the way out.
- **Seen in:** Bazzite's .github/workflows/clean.yml (read today) runs every Sunday: 'Delete Images Older Than 90 Days', older-than: 90 days, keep-n-tagged: 7. The oldest dated tag in ghcr.io/ublue-os/bazzite is 20260920, 95 days old. An unknown digest gives 404 MANIFEST_UNKNOWN. Ran .github/scripts/base-rule.sh with stand-ins for sudo and podman that answer 'manifest unknown': 'podman refused ghcr.io/ublue-os/bazzite@sha256:f465... for another reason than the signature, so the rule was not tried', rc=1. Every job of .github/workflows/image.yml has this step, also 'stable', and common.sh:7 sets TOOLS=$DESKTOP_BASE (the same in v0.1.10). No record names it. All bases of 0.1.7 to 0.1.10 are still there today.

### RL-25 The help for a forgotten disk PIN does not say that Y and Z are swapped on a German keyboard in the boot menu

medium, rare, shown by a run, new since 0.1.10

- **When:** An encrypted disk with a PIN (new in 0.9), a keyboard that is not American, and 'systemd.setenv=SYSTEMD_CRYPTSETUP_USE_TOKEN_MODULE=0' typed in the boot menu as the help page says.
- **What happens:** Somebody with a German, Swiss or Austrian keyboard types the long word as printed and gets 'szstemd.setenv=SZSTEMD_CRZPTSETUP...' even with the page's hint for '_' and '='. The word is then not the one that systemd knows, so the start should ask for the PIN again without a message.
- **Smallest repair:** Add to step 2: 'Y and Z are swapped on a German keyboard, and other keyboards differ in more keys. Compare the line on the screen letter by letter before you press Ctrl and X.' Name the installer stick as the second way.
- **Test:** VM: send the key codes of a German keyboard in the boot menu, read /proc/cmdline, and see whether the start asks for the passphrase.
- **Seen in:** docs/when-something-goes-wrong.md:276-278 names only '_' and '='. Ran libxkbcommon on the base's own keyboard maps (base usr/share/X11/xkb), pressing each national key and reading it as American: de, ch and at differ in '=', 'Y', '_', 'y'; fr in '.', '0', 'M', '_', 'm'; tr in '.', '=', '_'; es, it and se only in '=' and '_'; gb and pl in nothing. No VM was run, so the boot menu's American layout is the page's own statement, and that the start then asks for the PIN is inferred. The claim is overdrawn in two places. 'Nobody can open the disk' stands under 'You have neither the PIN nor the passphrase', which is not this person. It is not the only way to the files: the installer stick's rescue console opens an encrypted disk with the passphrase (docs/install-and-recovery.md:743). The typed line is visible on the screen, and the step is marked [UNTESTED]. v0.1.10's page does not have the step.

### RL-31 The steps for taking a version back say nothing about its installer, README and the guide

medium, rare, read in the code, 0.1.10 has it

- **When:** A version is taken back by the documented steps (a higher version, 'withdrawn' in the release's name) while its installer is public.
- **What happens:** Between the withdrawal and the next higher version, README and the guide still send newcomers to the release page of the bad version, where its installer can still be downloaded; only '(withdrawn)' in the page's title warns them. A PC installed from it keeps the bad version until the higher one comes or the person runs `sudo bootc upgrade`; from 0.9 on a notice says that an older version was offered.
- **Smallest repair:** Add one step to docs/build-and-test.md: put a warning at the top of the release's notes, take the installer's parts away, and set the links in README and the guide on main to the last good version.
- **Test:** UNIT: a list of withdrawn versions in release/; README.md and docs/install-and-recovery.md must not link to the release page of one of them.
- **Seen in:** docs/build-and-test.md:873-880, the steps to take a version back, name the higher number and the word in the release's name, but not the installer's parts, README or the guide. README.md:10,75,88 and docs/install-and-recovery.md:23,33,124 link to releases/tag/v0.1.10. Those are links to the release page, whose title carries '(withdrawn)', and not to the files. No test compares the links with withdrawn versions. The claim that there is no way back is wrong: docs/install-and-recovery.md:631-636 gives `sudo bootc upgrade` and a restart, which take the older stable, and src/tgos/dashboard/notice.py:160-163 tells the person that an older version was offered and that the releases page says whether theirs was withdrawn. Step 8 sets main to the higher version when that is released.

### RL-10 The tested versions carry GitHub's badge 'Pre-release', the word that TGOS now uses for untested builds

low, common, shown by a run, 0.1.10 has it

- **When:** A player opens the page of releases, to which the help page, the updater and the notices lead.
- **What happens:** All three published releases are marked as pre-releases, no version has the badge 'Latest', and releases/latest finds nothing. A reader who knows TGOS's own word can take a tested version for an untested one; installing and updating are not affected.
- **Smallest repair:** Add to 'Publishing a version' in docs/build-and-test.md: from 0.9 on, publish the release without the flag 'pre-release'. The maintainer sets it; the updater needs no change.
- **Test:** After publishing: a GET of releases/latest must name the new tag. UNIT: run the cases of tests/test_failed_updates.py with prerelease False as well as True.
- **Seen in:** Read GitHub's public API on 2026-12-24: v0.1.10, v0.1.9 and v0.1.8 each 'prerelease True | draft False'; /releases/latest answers 404 in the API, and the web address leads back to the list. The three release texts do not contain the word 'pre-release'. docs/decisions.md D-425 point 3 says 'A pre-release gets no page among the project's releases on GitHub', which contradicts the badge for a reader. No file under docs or release explains the badge or tells the publisher which flag to set. image/build/own-name.py on branch 7kk3h3 avoids releases/latest for this reason. Clearing the flag breaks nothing in the updater: tgos-failed-updates:721 reads only draft, name, date and tag. What weakens the claim: README and guide link straight to the page of v0.1.10, so nobody has to choose by the badge.

### RL-13 Texts say Konsole, System Settings and TGOS Security Dashboard while the new start menu shows Terminal, Settings and Security

low, common, shown by a run, about a part that is being built

- **When:** The look on branch with the new look lands. A player follows a notice or the help page and looks for the program in the start menu.
- **What happens:** With the look, a person who reads 'run `ujust update` in Konsole' sees tiles named Terminal, Settings and Security. Typing the old name should still find the program, with the old name in the second line; somebody who only looks at the tiles does not see it.
- **Smallest repair:** Say both names once where a text sends the person to a program, for example 'Terminal (Konsole)' in KONSOLE_HELP, in the notices of tgos-failed-updates and on the help page.
- **Test:** UNIT: for every entry of NAMES in names.py, a player text that uses the old name must also have the new one or say what to type. VM with the look: type konsole, TGOS and system settings in the start menu.
- **Seen in:** Ran names.py of with the new look on the base's menu entries: 'Konsole' -> 'Terminal', 'System Settings' -> 'Settings', 'TGOS Security Dashboard' -> 'Security'. A count of the words on that branch (src/tgos, tgos programs, help page, guide, README) gives Konsole 51, TGOS Security Dashboard 28, System Settings 2. Much is handled there: the help page (line 18), the guide and KONSOLE_HELP (simple.py:40) say to type `konsole` and press Enter, and line 30 of the help page says to type `TGOS`. names.py writes the old name as GenericName, and the base's krunner_services.so uses KService::genericName and setSubtext. A search result is at least 52 px high (Menu.qml:37), so its second line shows (Entry.qml: height > 46). evidence/the-look/README.md of the branch records that typing `konsol`, `dolphin` and `archives` started the right program in a container. We did not run the menu myself. LK-08 covers only the missing icon in the bar.

### RL-14 The release run skips the tests that need node, just, dash or shasum, and passes all the same

low, common, shown by a run, 0.1.10 has it

- **When:** The release run in the lab's container, which has no node, just, dash or shasum.
- **What happens:** The lab's container lacks these four programs, so 25 of the 33 skipped tests of 0.1.10 are ones that tests.yml would not allow to be skipped, and the release run accepts any number of skips. A broken password rule would pass the release run, but the pull request that brings it to dev fails, because tests.yml installs node, just and shasum and refuses such skips.
- **Smallest repair:** Add nodejs, just, dash and perl-Digest-SHA to lab/host-container/Containerfile, and let lab/release-build.sh stop on a skip that is not on the list of tests.yml, with the list in one file that both read.
- **Test:** UNIT: the check of the skip list on 0.1.10's unit-tests.txt must refuse, and on a record with allowed skips only it must pass.
- **Seen in:** evidence/M4/0.1.10/unit-tests.txt: '11334 passed, 33 skipped'; tests.yml's list of allowed skips, put over it, leaves node 6, just 11 (not 10), dash 7, shasum 1. The pattern of release-all.sh's same_as_built accepts 'unit tests:  3 passed, 11364 skipped' (run). In a copy we turned round the condition in 49-tgos-rpm-ostree.rules: without node the two polkit test files gave the same result as with the good rule (6 skipped, no polkit test failed), with node 6 tests failed. lab/host-container/Containerfile has none of the four programs. tests.yml ran for each of the last 12 pull requests (GitHub's list of runs, read only); no rule of the repository requires a pull request. The skips and their reasons do stand in the record (-rfEs). KI-21 speaks only of skips outside the lab.

### RL-16 The list of changed files in the image names only the files that own-name.py changed

low, common, shown by a run, about a part that is being built

- **When:** An image is built from branch claude/project-thread-7kk3h3 and /usr/share/doc/tgos/changed-files.txt is read.
- **What happens:** In an image with both branches, /usr/share/doc/tgos/changed-files.txt leaves out the 21 menu entries that names.py changes and the base files that other build steps change. The sentence in NOTICE is then not true, and the notices that the licenses of changed files ask for are missing there; no PC behaves differently.
- **Smallest repair:** Let the end of the build compare the base's files that TGOS's steps wrote with the originals and write the list from that. The small way: each step adds its file names to the same list, and own-name.py adds to the list instead of writing it anew.
- **Test:** UNIT: run names.py, own-name.py and the other changing steps on a small copy of the base; every file that differs must be in changed-files.txt.
- **Seen in:** Ran own-name.py (origin/claude/project-thread-7kk3h3) and then names.py (with the new look) on a copy of the base's files: 'listed 36 changed 57 changed but not listed 21' (org.kde.dolphin.desktop, org.kde.konsole.desktop, systemsettings.desktop and others). own-name.py writes only its own set (edit(), CHANGED). NOTICE:49-50 of 7kk3h3 promises 'The files whose texts TGOS changes are listed in the image', and D-420 item 8 says 'The image lists the files that were changed, as their licenses ask'. quiet-start.py, sound-profiles.py, remapper-pipes.py, card-wait.py and homebrew-owner.py also write base files and list nothing (read, not run). The list's own first line names only own-name.py, so the list itself is not false.

### RL-43 The guide sends people to Fedora's front page, which does not name Fedora Media Writer

low, common, shown by a run, 0.1.10 has it

- **When:** The person types fedoraproject.org, as README and guide say, to get Fedora Media Writer.
- **What happens:** The front page offers Fedora's own systems and does not mention the program; it is one or two clicks away on the download pages of Workstation or KDE. A newcomer may search for it elsewhere or download Fedora by mistake.
- **Smallest repair:** In step 2 link https://fedoraproject.org/workstation/download/ and say to take 'Fedora Media Writer' for the own system there, not Fedora itself.
- **Test:** UNIT: step 2 of the guide holds a link to a download page and not only the bare address. By hand at each release: that page names Fedora Media Writer.
- **Seen in:** docs/install-and-recovery.md:156 says 'Use Fedora Media Writer (free, from `fedoraproject.org`, ...)', without a link; v0.1.10 has the same (line 184). Loaded today: https://fedoraproject.org/ gives status 200 and 0 matches for 'media writer', also none among its links; /workstation/download/ and /kde/download/ have 9 each. The front page links both of these pages. README does not name the address, unlike the claim: it says 'The guide names the free programs that do it'. The guide also offers dd and tools/write-usb.ps1.

### RL-44 The tested, signed version still calls itself a development build that was not validated on physical hardware

low, common, shown by a run, 0.1.10 has it

- **When:** Somebody reads the label of a stable image in the registry, or /usr/lib/os-release on a PC.
- **What happens:** Every image has the same description and RELEASE_TYPE=development, the one that stable gives too. The words are out of date for a release that ran on the development PC; no program that acts on them was found.
- **Smallest repair:** Choose the end of the description and RELEASE_TYPE by the build id, as PRETTY_NAME already does, and do it before the release run, because the tested image is the published one.
- **Test:** UNIT: in tests/test_pre_release.py ask for RELEASE_TYPE with the build ids 'release' and 'dev-...'; the same for the label's text.
- **Seen in:** Own read of the image configs at ghcr.io: 0.1.7, 0.1.8, 0.1.9, 0.1.10, stable and tgos-dev:latest all end their description with 'Development build for lab evaluation; not validated on physical hardware.' (image/Containerfile, the label org.opencontainers.image.description; v0.1.10: line 66). Own run of image/build/branding.py with --build-id release on the base's os-release: RELEASE_TYPE="development", while PRETTY_NAME is 'TGOS (Bazzite-based)' (branding.py:61; v0.1.10: line 58). image/README.md:121 documents the field as it is. In the base's usr/bin, usr/libexec, usr/share, usr/lib/python3* and etc the name RELEASE_TYPE stands only in two documents and in the YubiKey tools; we did not search every library.

### RL-09 The dashboard's help link always opens main's page, which lacks the newest sections for developer builds and for about an hour after a release

low, now and then, shown by a run, 0.1.10 has it

- **When:** A PC runs a pre-release of 0.9, or a new version in the time between the move of stable (step 6) and the merge into main (step 8). A notice about a failing disk, a forgotten PIN, a crash or a memory shortage names the help page.
- **What happens:** On a pre-release of 0.9, notices about a failing disk or a crash name the help page, and its link opens main's page, which does not have those sections yet. At a release the same holds between the move of stable and the merge into main.
- **Smallest repair:** Build the link from the running version: tag vX.Y.Z for a release, dev for a developer build. Or merge the help page into main before stable moves.
- **Test:** UNIT: the address for build id 'release' and for 'dev-g...'; a check in the stable job that main's page has every heading of the tag's page.
- **Seen in:** src/tgos/dashboard/updates.py:28 HELP_URL = .../blob/main/docs/when-something-goes-wrong.md; the same line is in v0.1.10 and in the 14 newest remote branches. Ran a diff of the '## ' headings of origin/main and origin/dev: 11 sections are only on dev, among them 'A notice says a disk is failing...', the PIN and the crash; a grep of main's page for a failing disk, the PIN and 'out of memory' found nothing. Order: docs/build-and-test.md step 6 (stable) before step 8 (main). For 0.1.10 stable moved at 23:10 UTC and main followed at 00:04:38 UTC (6e2fd98f), 54 minutes. Half of it is on record: D-155's consequences say 'The page's help link names main, where the help page is only from the release on that brings it' (docs/decisions.md:5050). Lowered to low: the disk notice itself says 'Copy your important files to another disk now' (tgos-disk-health:427), and a tested version is affected only for the time between the two steps. 'Common' holds only for developer builds.

### RL-27 A part of the installer that breaks off more than an hour after its start probably has to be loaded again from zero

low, now and then, read in the code, 0.1.10 has it

- **When:** The line is slower than about 7.7 Mbit/s, so that a part of 1.73 GB takes more than 30 minutes. The line breaks, and the person presses Resume.
- **What happens:** The address that a browser gets for a part is good for one hour, so on a line below about 3.8 Mbit/s, or after the PC slept, pressing Resume later is likely to fail. The person has to start that part again (up to 1.7 GB, not the whole 6.9 GB), and the guide does not say that curl can go on.
- **Smallest repair:** One sentence in step 1 of the guide: if a part breaks off and the browser cannot go on, run 'curl.exe -L -C - -O ADDRESS' (macOS and Linux: 'curl') with the part's link from the release page; the finished parts stay good.
- **Test:** By hand: a browser with a throttled line that is cut and resumed after 61 minutes. In guide-join.yml: cut one part short, complete it with the guide's curl line, and check the joined SHA-256.
- **Seen in:** The time in the claim is wrong for browsers. A HEAD request gets an address with X-Amz-Expires=1800, but four GET requests, as a browser makes them, each got an address at release-assets.githubusercontent.com whose token had 'exp' minus 'nbf' = 3600 ('good for 3600 s'). With the token's signature broken the server refused (status 618). So the limit is about 3.8 Mbit/s for a part of 1,727,905,792 bytes, not 7.7. 'curl -L -C -' on the release's own address went on from 1,000 to 1,745,896 bytes, and the first 100,000 were equal to a fresh download. docs/install-and-recovery.md:121-125 and 150, README and the notes of 0.1.10 name no way to continue. Not run: a browser that resumes after the hour, and an address that is really past its time.

### RL-29 With the new menu names, the title of a crash notice reads 'Files crashed', 'Passwords crashed' or 'Security crashed'

low, now and then, shown by a run, about a part that is being built

- **When:** Both the look (branch with the new look) and the general crash notice (branch claude/project-thread-8xclf8) land. Dolphin, KWallet or the dashboard crashes.
- **What happens:** When both branches are in, a crash of Dolphin, KWalletManager or the dashboard gets a title that can be read as lost files, lost passwords or failed protection. The sentence below it says that a program hit an error and can be started again, so the notice misleads only somebody who reads the title alone.
- **Smallest repair:** For a program of the image whose GenericName differs from its Name, use both in the title: 'Files (Dolphin) crashed'. For the dashboard keep 'TGOS Security Dashboard'.
- **Test:** UNIT: names.py on small copies of the base's entries, then explain() for each renamed program; no title may consist of only the new common word and 'crashed'.
- **Seen in:** Ran names.py of q7zag5 on the base's menu entries, then crashed() and explain() of src/tgos/whyprogram.py from 8xclf8 with a made-up crash (signal 11) of each program. Before: 'Dolphin crashed', 'TGOS Security Dashboard crashed', 'KWalletManager crashed'. After: 'Files crashed', 'Security crashed', 'Passwords crashed', also 'Terminal crashed', 'Settings crashed', 'Archives crashed', 'Store crashed'. The text below the title is the same for all: 'It hit an error at 20:44 and had to stop. Start it again. If it keeps crashing, restart the PC. If you were just closing it, nothing's wrong.' The name without quotation marks comes from App.called (whyprogram.py:112-115). Neither branch is in dev.

### RL-41 A push to dev during the publishing step can leave the two editions' developer builds at different commits until the next run ends

low, now and then, shown by a run, 0.1.10 has it

- **When:** A second push to dev while the first run is in its last job.
- **What happens:** The publishing job signs and moves the desktop edition first and the NVIDIA edition minutes later, and a newer push cancels it in between. tgos-dev:latest is then newer than tgos-nvidia-dev:latest until the newer run publishes both.
- **Smallest repair:** Sign both images under their commit first, then move the two 'latest' names directly one after the other as the last two steps.
- **Test:** UNIT: in the stand-in skopeo's record the two copies to :latest are the last two copies to the registry.
- **Seen in:** .github/scripts/dev-in-container.sh publishes tgos, then tgos-nvidia; image.yml has cancel-in-progress for dev. Read the last 100 runs of dev over GitHub's API (reads only): 50 canceled, 50 successful, none failed. The publishing step was canceled 13 times, not 11, and the logs show that only 3 of them left the editions apart: 51624141652 (tgos-dev:latest at 16:40:16, canceled 16:40:17), 51620931823 and 51468249062. In 51446179971 both were already out, and in the other 9 neither. The newer push that cancels a run also builds and publishes both, so it heals by itself: on 2026-12-24 the NVIDIA edition was behind from 16:23 to about 17:01 UTC. Only developer builds are concerned, never stable. D-065 records why a dev run may be canceled, but not this gap. v0.1.10's script has the same order.

### RL-42 The help page says what to send for help, but not where, nor that a GitHub account is needed

low, now and then, shown by a run, 0.1.10 has it

- **When:** A step of the help page does not help, and the player wants to report it.
- **What happens:** Somebody who follows the help page ends with a copied report and no address. The dashboard of 0.9 gives the address and mentions the account in some places, and the README has the link.
- **Smallest repair:** Begin that section with the dashboard's sentence: the link to the issues, 'You need a free GitHub account, and everyone can read what you write'. Add the same half sentence about the account to the README's answer.
- **Test:** UNIT: the section 'What to send when you ask for help' contains the address of the issues and the words 'GitHub account'.
- **Seen in:** Checked the texts of dev: the section 'What to send when you ask for help' has no address, and neither the help page nor the guide contains '/issues'. README.md:121 links the issues without a word about an account. The page for a new issue answers without a login with a 302 to github.com/login. The claim that only README gives the way is wrong for dev: src/tgos/dashboard/simple.py:42 says 'Go to https://github.com/mattgrass2001-bit/tgos/issues and press "New issue" ... You need a free GitHub account, and everyone can read what you write', shown where a text says to report something to TGOS (simple.py:654, app.py:1224-1225 and 1507). Branch 7kk3h3 adds the button 'Ask a question or report a problem'. v0.1.10 has the same section without an address, and no such text in its dashboard.

### RL-45 Some languages lose a translated name in the start menu and get an English word

low, now and then, shown by a run, about a part that is being built

- **When:** The look on branch with the new look lands, and the system runs in Arabic, Spanish, Breton, Burmese, Nepali, Toki Pona or another language with gaps.
- **What happens:** Where KDE's translators wrote a Name but no GenericName, names.py drops the translated name and the menu shows the English word. In widespread languages that is mostly one entry (Spanish and Arabic: 'Store' for Bazaar); only Burmese, Breton, Nepali and Toki Pona lose the name of the settings.
- **Smallest repair:** In named(), keep Name[lang] of the old entry for every language that has neither a GenericName nor an entry in SHORT, when it differs from the English name.
- **Test:** UNIT: an entry with Name[es] and no GenericName[es] must keep a Spanish name; in the image build, no language of the base's entries may lose its name.
- **Seen in:** Ran names.py of q7zag5 on base usr/share/applications and compared the names before and after. Languages that had a word of their own and now fall back to English: Bazaar ar, es; systemsettings br, my, ne, tok; KWalletManager eo, et, hne, mr, nds, pa, sa, th; Krfb bn, hi, hne, ml, mr, nds; the emoji program be, eo, et, fa, id, ie, sa, vi; Konsole ne. The program's own description says 'no language is worse off than before'. Several of the lost words only spell the product's name in the other script or language (Bazar, KRfb). tests/test_look.py checks German and Greek examples, not this. No earlier round names it.

### RL-46 The release pages of 0.1.8 and 0.1.9 offer their installers without saying that a newer version is out

low, now and then, shown by a run, 0.1.10 has it

- **When:** A person reaches the release page of 0.1.8 or 0.1.9 by a search, a bookmark or an old link.
- **What happens:** A person who reaches one of these pages by a search or an old link sees no hint at 0.1.10 and may install the old version. An installed TGOS then updates itself to the newest version with the daily update, so today it does not stay old.
- **Smallest repair:** Add a step to 'Publishing a version': put one line with the link to the newest version at the top of each older release's text.
- **Test:** After publishing, read all releases through the API without a login: the text of every older one must name the newest version.
- **Seen in:** GitHub's list of releases, read on 2026-12-24: all three are pre-releases, /releases/latest answers 404, the text of v0.1.8 has none of the words newer, newest, 0.1.9 or 0.1.10, and v0.1.9's text never names 0.1.10 and uses 'newer' only for other things. Downloads of 0.1.8: 63, 27 and 48; of 0.1.10: 29, 14, 13 and 17 on its first day. Both older texts say 'An installed TGOS updates itself once a day'. docs/release-criteria-0.9.md 9.12: an installation from the 0.1.8 ISO took a developer build of that day (VIRTUAL). README.md and the guide link the page of 0.1.10 directly. The part about two changes of keys is covered: D-177 and install-and-recovery.md section 6 give the way by a version number. No step under 'Publishing a version' in docs/build-and-test.md touches older pages.

### RL-47 The section on going back to Bazzite does not say that added packages are dropped

low, now and then, read in the code, 0.1.10 has it

- **When:** The player added packages with rpm-ostree and then runs 'sudo bootc switch ghcr.io/ublue-os/bazzite:stable' as section 7.1 says.
- **What happens:** A person with packages from rpm-ostree follows section 7.1, and after the restart Bazzite runs without them, for example without a VPN program. No files are lost, the packages can be installed again, and `sudo bootc rollback` brings the old system back with them while it is still in the boot menu.
- **Smallest repair:** One line before the command in section 7.1, as in section 2.1: note what `rpm-ostree status` lists under LayeredPackages, and install it again in Bazzite after the restart.
- **Test:** VM: lab/image-leave-test.sh with one added package; it is gone after the switch and back after the rollback. The line itself needs only a reader.
- **Seen in:** docs/install-and-recovery.md:790-817 (section 7.1) gives `sudo bootc switch ghcr.io/ublue-os/bazzite:stable` and a list of what stays; packages are not mentioned. The same guide says for the other direction, at 326-327, that `bootc switch` starts with nothing but its image and that packages have to be noted, and at 526 that the switch drops them. docs/decisions.md:4883 records that `bootc switch` drops added packages (E-203, VIRTUAL). The run evidence/M5/0.1.10/leave.txt had no added package. Section 7.1 of v0.1.10 lacks the line too, and none of the five branches searched (7kk3h3, g1y2jv, l4zrvf, 3bzw9h, q7zag5) adds it.

### RL-48 Joining the installer a second time on Windows asks whether to overwrite the file, and the guide does not mention it

low, now and then, read in the code, 0.1.10 has it

- **When:** Both lines of the guide are pasted at once, or run a second time while the ISO is already there.
- **What happens:** After a failed check the person joins the parts again, and copy asks whether to overwrite the ISO; answering no keeps the bad file, and the check line then does not print True, so a bad file is not taken for a good one. Pasting both lines at once can also bring up a warning of Windows Terminal, and with the question open the second line is taken as an answer to it.
- **Smallest repair:** Write 'cmd /c copy /y /b ...' in the guide and in the notes of the next release, and 'paste one line at a time'.
- **Test:** guide-join.yml: run the Windows lines twice in the same folder. The questions themselves need a real Windows 10 and 11 window with both lines pasted at once.
- **Seen in:** docs/install-and-recovery.md:126-135 gives two lines ('cmd /c copy /b ...' without /y, then Get-FileHash) and says nothing about a question; line 148 says 'If the check fails, download the parts again', after which the bad ISO is still there. Microsoft's page on copy: 'By default, you are prompted when you replace this setting, unless the copy command is executed in a batch script'. Windows Terminal's largePasteWarning, default true: a dialog for text with several lines. evidence/fixes/guide-join/README.md, 'Not shown', already names that nobody typed the lines into an interactive window, but not these questions. Not run on Windows.

### RL-49 A pull request that changes only the build's judge or its helper tools gets no test build

low, now and then, shown by a run, 0.1.10 has it

- **When:** A pull request changes only lab/release_judge.py, tools/refvalues.py, tools/describe-image.py or lab/ublue-os.pub.
- **What happens:** lab/release_judge.py, tools/refvalues.py and tools/describe-image.py run in every image build, but a pull request that changes only them does not start image-check.yml. A fault that the unit tests miss shows only when the next build of dev stops.
- **Smallest repair:** Add lab/release_judge.py, tools/refvalues.py, tools/describe-image.py and lab/ublue-os.pub to the paths.
- **Test:** UNIT: collect the repository files that .github/scripts/build*.sh and lab/image-build.sh name, and match each against the paths of image-check.yml.
- **Seen in:** Matched the files against the paths of .github/workflows/image-check.yml:14: these three and lab/ublue-os.pub are not in it; image-build.sh, bases.sh, lib.sh and tested-images.py are. Users: build-in-container.sh (release_judge.py build), build.sh (describe-image.py), lab/image-build.sh (refvalues.py). In the last 123 merges to dev, 3 changed one of them and nothing in the paths: d7c64a23, 36a02f48, fda3661b. None of the last 100 runs of dev ended in 'failure'. Corrections: all three programs have unit tests that run on every pull request. A changed ublue-os.pub needs its hash changed in lab/bases.sh, which is in the paths. The lost version number is refuted: a push to release/** starts the same build without any path filter, release/** is in the paths, and the release run uses the same scripts before the tag. v0.1.10 has the same workflow file.

### RL-51 With one maintainer more or less in Bazzite's list, the updater's page calls them only 'Maintainer'

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 373 (E-837, UNIT)
- **When:** A new base whose KAboutData_OS.json names 24 people instead of 23.
- **What happens:** The word 'Maintainer' is changed only when it stands there exactly 23 times. With another number the build goes on with a note in its log, and the page about TGOS lists Bazzite's people as 'Maintainer', though its text still says that the people named there make Bazzite; the address for bugs is TGOS's, as intended.
- **Smallest repair:** For this one edit, change every 'Maintainer' and ask only for at least one, instead of exactly 23. A stop of the build is not needed and was rejected in D-420.
- **Test:** UNIT: tests/test_own_name.py with the list one person longer and one shorter; every task must be 'Maintainer of Bazzite', and a list without the word must give the note.
- **Seen in:** Ran image/build/own-name.py of origin/claude/project-thread-7kk3h3 on a small tree made by its own test helper, with the base's real KAboutData_OS.json. 23 people: every task becomes 'Maintainer of Bazzite'. 24 people: exit 0, 'NOTE: ... has '"task": "Maintainer"' 24 times, not 23: read it again, this text was not changed'; all 24 tasks stay 'Maintainer', while homepage and bugAddress are TGOS's. But otherText on the same page still says 'TGOS is built on Bazzite, and the people named here make Bazzite', and the copyright line names Bazzite. D-420 item 8 decided that a text that does not fit is left and named and does not stop the build, and docs/build-and-test.md:980 on that branch says to look for these notes after the first build on a new base.

### RL-52 Eight tests and one helper stand twice in their files, and only the last copy runs

low, now and then, shown by a run, 0.1.10 has it

- **When:** Two branches add the same tests to one file and both are merged.
- **What happens:** Python keeps the last definition of a name, so the first copy of each test never runs. Today the copies are equal and nothing is lost; a later change to a first copy alone would have no effect, and the suite would stay green.
- **Smallest repair:** Delete the first copies, and add a small unit test over the syntax trees of all test files that refuses a name defined twice in one scope.
- **Test:** UNIT: on today's files the new test must name these 9 places, and none after the repair.
- **Seen in:** Own scan of the syntax trees of tests/*.py and bench/tests/*.py: exactly 9 names are defined twice in one scope, each pair equal: tests/test_guide_join.py 275/384, 284/393, 311/420, 320/429, 342/451, 347/456, 351/460, 356/465, and _self_issued_ca in tests/test_tpm_identity.py 283/291. v0.1.10 has the same 8 tests and the helper twice. No linter is set up: a search for ruff, flake8, pylint and pyflakes in .github and docs/build-and-test.md finds none.

### RL-20 The rule that the real installer is installed before it is published is written down, but no program checks it

low, rare, shown by a run, 0.1.10 has it

- **When:** A change breaks only the interactive installer, and nobody starts the test 'installs-VERSION-of-run-ID'.
- **What happens:** If somebody forgets the installer cases on the finished ISO, the release run and iso.yml still pass, because they install only the unattended twin and compare checksums. A fault that is only in the interactive installer would then be found by the first player.
- **Smallest repair:** Let iso-check.sh or a unit test ask for a recorded PASS of lab/install-cases.py that names the SHA-256 in release/, and add the line 'installs-VERSION-of-run-ID' as a step to 'Publishing a version'.
- **Test:** UNIT: tests/test_iso_check.py with a release that has no such record; it must be refused, and pass with one.
- **Seen in:** .github/scripts/iso-check.sh:16-54 compares only release/*.sha256, artifacts.txt at the tag and the joined parts. Own run of a copy of tests/test_iso_check.py: 25 passed, and its passing cases hold no record of an installation. lab/release-all.sh:101-110 installs only the LAB-unattended ISO, and we found no step for the real ISO in docs/build-and-test.md 'Publishing a version'. What the claim leaves out: docs/release-criteria-0.9.md:281-286 (D-199) requires everything that the three programs list, lab/install-cases.py among them, on the version itself, and that program uses the interactive ISO unchanged. For 0.1.10 it was done and recorded: evidence/M4/0.1.10/cases/README.md:69-78, the ISO 89598fa0... passed two cases with 13 checks each, before it was published.

### RL-21 Re-running an old developer build makes it the newest one again

low, rare, shown by a run, 0.1.10 has it

- **When:** Somebody presses Re-run on an old image.yml run of dev after newer pushes, or dev is force-pushed to an older commit (no ruleset covers dev).
- **What happens:** A re-run of an old push run on dev signs the old commit's images and moves `latest` to them. PCs on the untested developer builds then take the older build without a word, because all builds have one number, until the next push to dev builds again. Tested versions and `stable` are not touched.
- **Smallest repair:** In dev.sh, ask for the present tip of dev (git ls-remote) and stop before the signing job when SHA is not that commit.
- **Test:** UNIT: dev.sh with a stand-in git whose tip is another commit must stop without starting the container; with the same commit it goes on.
- **Seen in:** Ran .github/scripts/dev-in-container.sh with the repository's stand-in skopeo and another commit: status 0, both 'tgos-dev:latest' and 'tgos-nvidia-dev:latest' written, and no question about the tip of the branch in the log. The job's condition (image.yml, job `dev`) is only event push and ref dev, which a re-run keeps, and the group with cancel-in-progress stops a newer run. older('45.20261221-tgos.0.9.0', same number) = False. GitHub's rulesets, read only: one for main and one for version tags, none for dev. docs/decisions.md:1975-1976 names the danger of an older build as latest, but only as a reason to cancel older runs. Against the likelihood: the newest 100 of 348 runs of image.yml all have run_attempt 1, and pages 2 to 5 show no re-run either. v0.1.10 has the same script behavior (dev-in-container.sh:15). No real re-run was made.

### RL-24 When Bazzite's tag 'testing' or the pinned old base is gone from the registry, the daily look ends as failed and new-base.py stops

low, rare, shown by a run, new since 0.1.10

- **When:** Bazzite's tag 'testing' is missing, or the pinned digest was deleted from the registry.
- **What happens:** One missing image ends the whole look with status 2, even when it has already found a newer base; the daily run on GitHub is then red, no issue is opened or updated, and one that is open stays. With the pinned digest deleted (Bazzite keeps images for about 90 days) tools/new-base.py cannot make the change either, until lab/bases.sh is edited by hand.
- **Smallest repair:** Catch the error for 'testing' alone and print it as a note. Treat a 404 for the pinned digest as 'the pinned base is gone, stable is X' with status 1, and let new-base.py go on in that case.
- **Test:** UNIT: tests/test_base_news.py with a 404 for 'testing' and for the pinned digest while stable is newer; expect status 1 and the word NEWER. tests/test_new_base.py with the pinned digest missing.
- **Seen in:** Ran tools/base-news.py with the fake registry of tests/test_base_news.py. 404 for 'testing' while stable is newer: prints 'NEWER: 45.20261228 ...' for the desktop, then 'HTTPError: HTTP Error 404', rc 2. 404 for the pinned digest: prints nothing but the error, rc 2. tools/new-base.py with the pinned digest missing: 'new-base: HTTPError: HTTP Error 404: Not Found', rc 2. base-news-issue.sh with status 2: rc 1, gh never called. But it is not silent: status 1 makes the daily GitHub run fail visibly, and an issue that is already open stays open. Bazzite's own clean.yml deletes images 'older-than: 90 days', so by then the issue would have been open for weeks.

### RL-28 The guide does not say that its Windows steps do not work on a Windows laptop in S mode

low, rare, read in the code, 0.1.10 has it

- **When:** A laptop with Windows 11 Home in S mode.
- **What happens:** A person with a laptop in S mode downloads the four parts (6.9 GB) and is then refused PowerShell and the program for the stick. Nothing is lost; the person needs another PC or has to leave S mode, which cannot be undone.
- **Smallest repair:** One sentence before step 1 of the installation in the guide: if Windows says 'S mode' under Settings, System, Activation, use another PC for these steps or leave S mode first, which cannot be undone.
- **Test:** Real hardware: a laptop in S mode. UNIT: the sentence stands before step 1.
- **Seen in:** A search for 'S mode' in README.md, docs/ and release/ finds nothing, also at v0.1.10. The Windows steps need PowerShell (docs/install-and-recovery.md:55-58 for the check, :129-133 for joining the parts), and Fedora Media Writer or tools\write-usb.ps1 as administrator (:155-159). That S mode refuses these programs and that leaving it is one-way is general knowledge plus the titles of Microsoft's pages in a web search; we could not open the pages (the fetch limit was used up), and nothing was tried on such a PC.

### RL-30 The help page says 'nothing is wrong' about the warning that comes after three months without a new version, while the guide says that security fixes are missing

low, rare, read in the code, new since 0.1.10

- **When:** The project publishes nothing for 90 days, or ends.
- **What happens:** When no TGOS version comes for 90 days, Bazzite's warning appears each day and the help page explains it with 'nothing is wrong' if the PC has the newest version. The guide's section 6 and the dashboard's line on the kernel's security fixes say otherwise, but no text says what to do when the project itself has stopped.
- **Smallest repair:** Replace 'nothing is wrong' by: the PC works, but it has had no security fixes since the date of the newest version; if no new one comes for months, section 7.1 of the guide leads to Bazzite.
- **Test:** UNIT: a text test that the entry for this warning names the missing security fixes and section 7.1, and does not say that nothing is wrong.
- **Seen in:** docs/when-something-goes-wrong.md:313-314 has the sentence, also on the four waiting branches that we read. Against 'no text says': docs/install-and-recovery.md:519-522 ('The PC works, but it misses security fixes') and 'Security fixes of Bazzite reach TGOS when the project publishes a version with them'; docs/threat-model.md:198 names 'the project publishes nothing' as partly solved. The dashboard's K-15 (D-381), run for a day 40 and 90 days on with a missing repair in its list: 'This PC is missing security fixes for the kernel ... and that matters ... The first of these fixes came out on December 27, 2026', as a NOTE; with a list that knows of none: 'TGOS can't say whether this kernel has every published security fix'. SUPPORT_END: no code of TGOS reads it (grep of image, src, tools, lab); in the base systemd's shared library contains the name. The help entry is not in v0.1.10, whose guide says 'it misses security fixes'.

### RL-33 When the registry answers the question for the current stable with an error, the stable job goes on as if there were none

low, rare, shown by a run, 0.1.10 has it

- **When:** 'Run workflow' with a version while ghcr.io answers 500, 503 or 429 to the question which version is stable now. It does harm only when the new version is one that present PCs refuse.
- **What happens:** A 500 or 503 to that one question skips the hard stop for the version that is stable now and the comparison of dates and numbers. The job moves stable and ends green, but still prints a warning for every earlier version whose PCs refuse the new one.
- **Smallest repair:** Take only 'manifest unknown' or a 404 as 'no stable yet'; for every other error try again a few times, then stop with a message.
- **Test:** UNIT: the stand-in skopeo answers the question for stable with a 503 and refuses the older version's key; the job must fail and copy nothing to :stable. A second case with 'manifest unknown' must pass.
- **Seen in:** .github/scripts/stable-in-container.sh:30 '... 2>/dev/null) || now=""'. Ran the script with the unit tests' stand-in skopeo and a version that PCs with 0.1.6 refuse. With an answer: exit 1, 'PCs with 0.1.6 would refuse', nothing moved. With a 503 for stable: exit 0, 'nothing -> 0.1.7 is possible', both images copied to :stable, and '::warning::PCs with 0.1.6 refuse tgos:0.1.7: as long as it is stable, they get no update.' Ran the base's skopeo 1.25.1 against a local server: 503 is asked once and fails; 429 is asked 5 times over 30 s, so that part of the claim is overdrawn. It is not the last guard alone: the signing job already refuses to publish a version that the PCs of any earlier version refuse, unless its signatures file leaves them behind on purpose (sign-in-container.sh, sign()). v0.1.10 has the same line 23.

### RL-34 The summary of the job that moves stable says that earlier PCs get the update, also right after a warning that some refuse it

low, rare, shown by a run, 0.1.10 has it

- **When:** After a second change of keys, stable moves to a version that is signed only with new keys, while PCs with 0.1.6 to 0.1.10 still follow it.
- **What happens:** When a version leaves PCs with old keys behind, the maintainer has had to name them twice before. The last job then warns, but its summary says that PCs with an earlier version get the update, and nothing reminds the maintainer to name the version in between in the notes.
- **Smallest repair:** Let stable-in-container.sh hand on the versions that refuse the image and let stable.sh name them in the summary. Add to the signing steps in docs/update-keys.md that the notes name the last version signed with the old key.
- **Test:** UNIT: tests/test_update_source.py, stable() with an older version of refused keys: the summary must name it and must not say that all earlier PCs get the update. UNIT: a version whose signatures file has `leaves_behind` needs notes that name a version to go through.
- **Seen in:** Ran both steps with the stand-ins of tests/test_update_source.py, version 0.9.5 with new keys and 0.1.10's keys refused. sign-in-container.sh ended with rc 1: 'refused by every PC that runs 0.1.10, 0.1.9, 0.1.8, 0.1.7, 0.1.6 ... Those PCs would never get an update again'. It goes on only when the signatures file names these versions in `leaves_behind`, and tools/update-keys.py:780-782 refuses to sign without `--leave-behind` and those numbers. So a deliberate statement is demanded twice before `stable` can move, and the warning of the stable job, an annotation on the run, is the third reminder. What is left: stable-in-container.sh ended with rc 0 and '::warning::PCs with 0.1.10 refuse tgos:0.9.5: as long as it is stable, they get no update', while stable.sh:10-11 writes in every case 'PCs with an earlier version get it with their next daily update' (ran it too). D-177 point 3 wants the notes to name the last version with the old key; docs/update-keys.md does not list that step and no test checks it. A second change of keys cannot be made yet at all (KI-400).

### RL-35 The tested installer is gone from GitHub after 14 days, and no step says to keep a copy

low, rare, read in the code, 0.1.10 has it

- **When:** Tag, signature, trial start and release page together take more than 14 days, and nobody has downloaded the artifact 'installer' of the release run.
- **What happens:** If more than 14 days pass between the release run and the upload, and nobody has downloaded the file, the tested installer is lost. Its SHA-256 stands in the tagged record, so the version stays without an installer or the release run has to be done again under a new number; no PC and no player's data is touched.
- **Smallest repair:** Set retention-days of the artifact 'installer' to 90, and write in docs/build-and-test.md that downloading, checking and keeping it is the first thing after a passed run.
- **Test:** UNIT: read lab-release.yml and require 90 days for 'installer', and require the step in the list of docs/build-and-test.md.
- **Seen in:** .github/workflows/lab-release.yml: 'retention-days: 14' for the artifacts 'records-*' and 'installer'; v0.1.10 has the same (lines 84, 92). GitHub's API (read only) for run 51347325272: 'installer 6911624450 2026-12-23T18:08:13Z 2027-01-06T18:07:01Z'. .github/scripts/iso-check.sh compares the joined parts with the record at the tag, and an ISO cannot be built again with the same bytes (KI-40). Partly handled: docs/build-and-test.md:492 says 'Three artifacts stay for two weeks', and step 3 of the list after it says to put the installer together before the branch is merged. For 0.1.10 the release page came six hours after the artifact was made (2026-12-24 00:06 UTC).

### RL-36 A registry mirror for ghcr.io makes the PC refuse every TGOS update, and the message does not name the cause

low, rare, shown by a run, 0.1.10 has it

- **When:** A file in /etc/containers/registries.conf.d names a mirror for ghcr.io, also one that carries the signatures.
- **What happens:** An administrator adds a mirror for all of ghcr.io in /etc/containers/registries.conf.d. Every update is then refused, safely; from 0.9 on the person is told so, but the advice (restart, section 6) does not help. 0.1.10 has no such message in words.
- **Smallest repair:** Ship a file in registries.conf.d with an entry for ghcr.io/mattgrass2001-bit without a mirror; in the run above that was enough. Or add one row about mirrors to section 6 of the guide.
- **Test:** UNIT: the base's skopeo with two local registries, as above. VM: the mirror file in place, then the daily update.
- **Seen in:** Own run with the base's skopeo 1.25.1 (from the base), two small local registries, a throwaway key and TGOS's kind of rule. Without a mirror: copied. With a mirror that also holds the signature tag: 'Error: Source image rejected: A signature was required, but no signature exists'. With use-sigstore-attachments also set for the mirror's address: copied. With an own [[registry]] entry for the namespace without a mirror: copied. image/build/update-source.py:124-125 switches the lookup on for TGOS's namespace only (v0.1.10: line 115). TGOS's own table in tgos-failed-updates (GAVE_UP, TROUBLE) turns that line into 'signature': 'This PC refused the last update, because TGOS's signature on it couldn't be verified. ... Restart the PC.' Neither guide mentions a mirror. The base ships no registries.conf in /etc and an empty registries.conf.d, so only somebody who sets up a mirror gets here. bootc and rpm-ostree were not run. By a path slip our test files first lay in HOME/user/reg; we moved them to a scratch folder, and  is unchanged.

### RL-37 Closing the window at the last question of `make` loses the developer key, and only the first build on GitHub says so

low, rare, shown by a run, new since 0.1.10

- **State:** repaired (E-705); waits until the new update keys are made
- **When:** The window is closed or the power fails at the question 'Send it now with the program gh?' of 'update-keys.py make', or Enter is pressed at the way by hand before the secret was saved.
- **What happens:** The two copies and update-keys.json look finished, but the private half of the developer key is gone and nothing says so at that moment. The first push with the new keys then stops with a message that names the missing secret, and no PC gets such a build; the cost is a second run of `make` and a halt of the developer builds until then.
- **Smallest repair:** Turn SIGHUP and SIGTERM into the same exception as Ctrl+C in main(), and write update-keys.json only after to_github() has returned. After the way by hand, ask `gh secret list` for the name if gh is there.
- **Test:** UNIT: World in a child process that gets SIGHUP at the question; afterwards out/update-keys.json must not be there.
- **Seen in:** Ran `make` of tools/update-keys.py with throwaway keys and the tests' World in a child process that gets a signal at 'Send it now'. SIGHUP: 'ended by signal 1', out/update-keys.json stays, no message, and new-update-keys.proven() accepts the file. SIGTERM: the same. Ctrl+C: the file is deleted and 'its new keys are worth nothing ... start again' is printed. A second `make` with the file there ends with status 1 (update-keys.py:527-528). The rest of the claim is wrong: with the new key in the source and no secret, dev.sh stops with status 1, 'the secret TGOS_DEV_SIGNING_KEY is missing', and starts no container, so no developer build with that key is published. A wrong secret ends in a red job too (dev-in-container.sh, the check with KEYS_NOW). KI-400 covers that the program cannot make a second set of keys later. The keys are not made yet: data/update-source.json on dev names no developer key. v0.1.10 has no tools/update-keys.py.

### RL-38 A second `make` where the first one's file is not in the output folder replaces the developer key on GitHub without a question about it

low, rare, shown by a run, new since 0.1.10

- **State:** repaired (E-705); waits until the new update keys are made
- **When:** The new keys are shipped. Somebody runs 'make' again instead of 'copy', on another PC or in another folder.
- **What happens:** If update-keys.json is not in the folder that `make` writes to, and the folder with the old keys still exists, a second run succeeds and sends a new developer key to GitHub; its only question is 'Send it now?'. The next build of dev then fails with a clear message, but tgos-dev:latest has moved already, so PCs on developer builds refuse it until this is repaired; tested versions are not touched.
- **Smallest repair:** Let `make` read release/update-keys.json from dev before it begins, as compare() does, and stop with the name of `copy` when the project has keys already.
- **Test:** UNIT: World with published keys and an empty output folder; `make` must stop before a stick is written and set no secret.
- **Seen in:** Run with the test's stand-ins: 'SECOND MAKE, NO CHECKOUT: rc 0, gh secret set: 2, dev key changed: True, said other keys: False'. Handled in two cases: with a checkout in ~/tgos that has release/update-keys.json it stops ('rc 1, gh secret set: 1'), because output_folder() is the project's release/ folder; after `finish` and the deletion of the old folder it cannot get past step 1. The dev job with a wrong secret: 'rc 1 ... tgos-dev:latest is refused by the keys that this source ships: is the secret another key?', after latest of tgos-dev was written (dev-in-container.sh). The developer key is on no stick, so the overwritten one is gone; the rule for developer builds also accepts the main key (rules_for in image/build/update-source.py). compare() already reads the published keys, but only `check` and `copy` call it. tools/update-keys.py is not in v0.1.10.

### RL-39 A developer build becomes 'latest' before its signature is checked, and `finish` does not check it either

low, rare, shown by a run, 0.1.10 has it

- **When:** The secret on GitHub is not the private half of the developer key that the image ships.
- **What happens:** With a wrong developer key in GitHub's secret, tgos-dev:latest moves to a build that PCs with the new keys refuse, and only then does the run end red. This reaches only PCs that chose developer builds: they stay on their version with a signature message until the secret is right, while PCs with an older developer build still take it as long as the old key signs along, and then refuse the ones after it.
- **Smallest repair:** In publish(), run both checks on $1-dev:$COMMIT and copy to :latest only after them, as stable-in-container.sh does. Let `finish` check the signature of the developer key on 'latest' before it offers to delete the old secret.
- **Test:** UNIT: test_the_developer_step_fails_if_anything_is_wrong with REFUSED '"keyDatas":["now' and WRONG_KEY_RC=0: no copy in the log may end in ':latest'. UNIT: `finish` with a 'latest' that has the right key files and a signature of another key must stop.
- **Seen in:** Ran dev() of tests/test_update_source.py in a copy, with both secrets set and the shipped key refused: exit 1, 'ghcr.io/somebody/tgos-dev:latest is refused by the keys that this source ships: is the secret another key?'. In the log, the copy without a signing key (the one to :latest) comes before the first `--policy` check. Code: .github/scripts/dev-in-container.sh:25-27; v0.1.10 has the same order (lines 15-18). stable-in-container.sh checks both images first. tools/update-keys.py:885-890 (`finish`) runs only check_rule(rule_in(...)) on 'latest', which reads the key files and no signature. tests/test_update_source.py::test_the_developer_step_fails_if_anything_is_wrong wants an error, but does not ask whether 'latest' moved.

### RL-40 The links to Bazzite's handbook do not say that its pages on updates, going back and rebasing are not for TGOS

low, rare, read in the code, 0.1.10 has it

- **When:** The player opens 'Read the Bazzite handbook' in the Portal or 'Documentation' in the greeting, and follows its page on rebasing or going back.
- **What happens:** A player who types the handbook's rpm-ostree rebase command, which names a Bazzite image, gets Bazzite at the next start without a word from TGOS. No files are lost and TGOS stays in the boot menu as the previous version; with rpm-ostree rollback the daily update can load the newer version again.
- **Smallest repair:** Add one sentence to the Portal's text and the greeting: 'For updates and going back, use TGOS's help page instead.' Add one line on the handbook to the guide's section on updates.
- **Test:** UNIT: tests/test_own_name.py checks that each text with the handbook's link also names the exception.
- **Seen in:** own-name.py:74-78 and 114-115 of 7kk3h3: 'TGOS is built on Bazzite, so its handbook covers most of what this system can do', without an exception. The base's handbook page rebase_guide, tab 'Backend Commands', has 'rpm-ostree rebase ostree-image-signed:docker://ghcr.io/ublue-os/bazzite-deck:stable', and rolling_back_system_updates has 'rpm-ostree rollback'. The policy keeps its rule for ghcr.io/ublue-os (update-source.py with_rules()), so TGOS does not refuse the rebase. Already handled: the page's recommended ways (Portal, Updater, brh) stop with an explanation or are switched off (image/files/usr/bin/bazzite-rollback-helper; docs/install-and-recovery.md:598-604), rebase needs an administrator (49-tgos-rpm-ostree.rules:29), and the guide says 'Use bootc switch, not rpm-ostree rebase'. No text names the handbook as differing, although rollback-check.py:38 says that the guide does.

### RL-53 The job that moves `stable` does not ask whether the version was started on the development PC

low, rare, shown by a run, 0.1.10 has it

- **When:** 'Run workflow' with the version is pressed too early.
- **What happens:** If the maintainer starts the job right after the version is published, `stable` moves without the attestation on a real PC that D-140 wants first. The version has passed the release run in virtual machines and has good signatures, so PCs get a tested version that no real PC has started yet.
- **Smallest repair:** Add a second input to 'Run workflow', such as the path of the record of the start on the development PC, and let stable.sh stop when that file is not in the repository. A way back to an older version must stay possible without it.
- **Test:** UNIT: stable.sh for a newer version without the record must stop; for a version that is older than the present one it must go on.
- **Seen in:** Ran .github/scripts/stable.sh with a stand-in for the container and an entry for 0.9.0 in release/tested-images.json and nothing else: status 0, container started, summary '`stable` is now 0.9.0'. Without that entry: status 1, 'has not passed the release test'. Nothing in stable.sh or stable-in-container.sh asks for the start on the development PC, which D-140 (docs/decisions.md:4851) and docs/build-and-test.md step 5 require. The part about boot-files.json is handled: the list must name the version before the release run builds its images, and tests/test_boot_files.py:597 fails when a version in tested-images.json is not listed for both images. The job is started only by hand, and D-140 keeps moving `stable` for the maintainer's word. v0.1.10 has the same scripts in this respect.

### RL-54 A version whose signature comes more than 30 days after its tag can only be published under a new number

low, rare, shown by a run, 0.1.10 has it

- **When:** The signature is made late, or the run that belongs to the tag is gone.
- **What happens:** The job 'sign' runs only for the push of the tag, and GitHub allows that run to be started again for 30 days. After that 'Run workflow' on the tag cannot sign, and the rule for version tags forbids deleting or moving the tag, so a new number and a new release run are needed.
- **Smallest repair:** Add one sentence to docs/update-keys.md, 'At every release': after 30 days the version needs a new number, so sign in the same week as the tag. Or let the job 'sign' also run by hand on a tag; the checks in sign.sh stay the same.
- **Test:** UNIT: the test of the workflow's conditions (tests/test_update_source.py) with one more kind of run, by hand on a tag.
- **Seen in:** Run with the repository's own reader of GitHub's expressions, by hand on the tag v0.9.0: {'build': True, 'sign': False, 'dev': False, 'stable': False}; with version='0.9.0': only 'stable' is True. .github/workflows/image.yml, job sign: github.event_name == 'push' && github.ref_type == 'tag'; v0.1.10 has the same line. evidence/M4/0.1.7/github-protections-2026-12-11.txt: deletion and update of refs/tags/v* forbidden, no bypass. docs/update-keys.md:122 names the limit ('within 30 days') but not what to do after it. That GitHub refuses after 30 days was not tried. Nothing on a PC is at risk, and signing is a matter of minutes that the steps put right after the tag.

### RL-56 The upload of a build, the release and stable are one image on GitHub, and no document warns against deleting it

low, rare, read in the code, 0.1.10 has it

- **When:** Somebody tidies up the list of packages and deletes build-51409818988 of tgos.
- **What happens:** If the maintainer deletes that image while tidying up, its version number and stable go with it, daily updates end with an error and nobody can load that version. PCs run on as before and say after two weeks that updates don't work; GitHub can restore the image for 30 days.
- **Smallest repair:** One sentence in docs/build-and-test.md: never delete anything under tgos and tgos-nvidia, because build-RUN, the version and stable are the same image, and a deleted one can be restored within 30 days. A look at stable and the tested digests could join the daily base-news run.
- **Test:** UNIT for a daily look, with a stand-in registry that lacks one tested digest or its .sig tag.
- **Seen in:** Read from ghcr.io without an account: the tags 0.1.10, stable and build-51409818988 of tgos all answer sha256:221fb451b233c1b4900556e849d68af84f3297f3976f57afcf1e1df5e10b4319. .github/scripts/upload.sh:8 uploads build-RUN, and sign-in-container.sh and stable-in-container.sh copy that digest to the other names. No text in docs/ or .github/ says that uploads must not be deleted, and no scheduled job looks at stable. GitHub's page on deleting packages: a deleted version can be restored within 30 days, and a public version with more than 5,000 downloads cannot be deleted. docs/threat-model.md:198 and UP-51 of round 2 cover what the PC does when the address is gone. Nothing was deleted, so the effect is not shown.

### RL-57 If the GitHub repository is renamed, PCs no longer learn that a newer version is being withheld

low, rare, shown by a run, new since 0.1.10

- **When:** The project's repository on GitHub (not the account) is renamed.
- **What happens:** GitHub's API is expected to answer the old address with a redirect, which the program does not follow. It writes one line to the journal and keeps the last answer: normally no hint, or an old hint that stays until another version starts.
- **Smallest repair:** Add '-L' to the curl call ('--proto =https' keeps every hop on https), and name the repository beside the account in data/update-source.json's warning.
- **Test:** UNIT: a local server that answers 301 and then the list; held_back must return True for a newer version.
- **Seen in:** image/files/usr/libexec/tgos/tgos-failed-updates:253 and held_back(): curl -q -sSf --proto =https without -L. Ran held_back from a copy with the real curl against a local server that answers 301 with a JSON object and then the list at the new place: 'whether a newer version is out could not be asked (TypeError(...))', result False when it was False and True when it was True; with -L it returned True for the newer version. GitHub's own 301 could not be read here (403 from the proxy). That no answer changes nothing is D-396's decision 5; a permanent redirect is not named there. data/update-source.json warns only against renaming the account, not the repository. The updates themselves come from ghcr.io/ACCOUNT/tgos, an address without the repository's name. v0.1.10 does not have this question at all, and only the maintainer can rename the repository.

### RL-58 Each build step chooses its working folder anew, so the upload can look for the image in the wrong one

low, rare, shown by a run, 0.1.10 has it

- **When:** On the build machine / and /mnt are one disk, and the scripts ask df for both in every step.
- **What happens:** / and /mnt are one disk on GitHub's machine, and two calls of df can differ by a few blocks. If build and upload choose differently, the upload finds no image and the job fails; nothing wrong is published, and the job can be started again.
- **Smallest repair:** Use the line of lab/github/run.sh:38 in common.sh: take the folder /var/tgos or /mnt/tgos that exists already, and compare the free space only when neither does.
- **Test:** UNIT: source common.sh twice with a stand-in df that answers 100 and 99 in turn, in a made-up root with the folder of the first call; WORK must stay the same.
- **Seen in:** Ran the choice of .github/scripts/common.sh:11 on a machine where / and /mnt are one file system: /var/tgos was chosen 44 of 300 times in a quiet moment and 163 of 300 times while something wrote. With a stand-in df that answers 100 and 99 in turn, the real common.sh gave WORK=/var/tgos, and with 99 first WORK=/mnt/tgos. GitHub's machine has one disk today: evidence/M5/0.1.10/github-machine.txt:12-13 shows /dev/root for both. build.sh exports to $WORK/oci and upload.sh, a later step with its own choice, reads it there. Among the last 100 runs of the workflow 50 ended with success, 50 were canceled by a newer push, and none failed. lab/github/run.sh:37-38 has the repair already ('chosen once': a folder that exists wins). v0.1.10 has the same line.

### RL-59 After 60 quiet days GitHub switches off the daily look for newer Bazzites, and it stays off when work goes on

low, rare, read in the code, new since 0.1.10

- **When:** There is no activity in the repository for 60 days.
- **What happens:** The issue about a newer Bazzite is already open by then and stays open, so the news is not missed in the quiet time; only its text gets old. When work starts again, the look stays off until somebody turns it on, so the issue does not close and later bases are not announced.
- **Smallest repair:** Let the developer build ask for the state of base-news.yml and print a warning when it is not 'active', or write one line in 'Changing the base' to check it after a long pause.
- **Test:** UNIT: a stand-in gh that answers 'disabled_inactivity'; the warning must come, and not for 'active'.
- **Seen in:** GitHub's documentation (read today): 'In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days.' .github/workflows/base-news.yml has only this schedule and a start by hand, and nothing in .github, tools or docs looks at its state. The main effect in the claim does not hold: tools/base-news-issue.sh keeps one issue open while Bazzite's image differs from the base of dev and closes it only when they are the same. Run with a stand-in gh: exit 1 of base-news gives 'PATCH .../issues/7 -f body=...', exit 0 gives 'state=closed'. Bazzite's regular image comes weekly (base-news.yml:10), so in 60 quiet days the issue is opened within days and stays open. Not settled: whether GitHub sends a mail before it switches a schedule off (the budget for web pages was used up). Today the workflow is 'active' and ran on schedule on 2026-12-24.

### RL-60 A new signing stick has no memory of what was signed before, and 'sign' does not compare with the published signatures

low, rare, shown by a run, new since 0.1.10

- **State:** repaired (E-705); waits until the new update keys are made
- **When:** A stick is lost, 'copy' makes a new one, and then other digests are signed as the same version.
- **What happens:** After a lost stick and 'copy', the new stick signs a second, different pair of images under a version number that the old stick had signed. That needs a changed list at the version's tag first; only the stick's own last check is missing then.
- **Smallest repair:** Let 'sign' fetch release/signatures/VERSION.json from the project and stop when it names other digests. Taking signed.json along in 'copy' helps only when the working stick itself is copied, not when it is lost.
- **Test:** UNIT: World with 'copy' from the safe file, a published signatures file and a second pair of digests for the same version; 'sign' must refuse.
- **Seen in:** Own test in a copy, with the World of tests/test_update_keys.py: 0.9.0 signed; other images as 0.9.0 with the same stick: exit 1, 'this stick has signed OTHER images as 0.9.0 before'. Then the stick lost and 'copy' from the safe file: the new stick holds READ-ME.txt, first-main.key, keys.json, main.key and update-keys.py, no signed.json, and 'sign' for the other images ends with 0. tools/update-keys.py: closed() lists what a new stick gets, sign_version() (from :752) reads only its own signed.json and the tested-images.json at the tag. What still stands in the way: the digests must equal the list at the tag and the ones that the person typed, tools/tested-images.py:73 refuses to record other digests for a known version, and sign.sh publishes only digests on that list. The tool is not in v0.1.10.

### RL-61 When the stick fails during `make`, the program says that nothing is left on it although closed key files are

low, rare, shown by a run, new since 0.1.10

- **State:** repaired (E-705); waits until the new update keys are made
- **When:** The USB stick turns read-only while the keys are written to it.
- **What happens:** The stick turns read-only while the keys are written: deleting fails silently and the program still says 'Nothing is left on it'. The encrypted files stay on the stick, which is of use only to somebody who also has the paper with the passphrase.
- **Smallest repair:** After rmtree, look whether the folder is still there. If it is, say which folder is left, that the stick should be destroyed, and that the paper of this run should be torn up.
- **Test:** UNIT: let write() raise EROFS at the fourth file and let rmtree fail; the message must name the folder and must not say that nothing is left.
- **Seen in:** Ran write_stick() of tools/update-keys.py with throwaway keys on a tmpfs that was made read-only after the third file: 'STOP: the stick could not be written (Read-only file system). Nothing is left on it', then 'left on the stick: [first-main.key, main.key, spare.key]', each beginning with 'BEGIN ENCRYPTED PRIVATE KEY'. Cause: shutil.rmtree(folder, ignore_errors=True) and the fixed sentence at update-keys.py:281-284. No test covers it. The keys are closed with the generated passphrase that is only on paper. main and spare of a stopped run are never used, but first-main is the key that PCs with 0.1.6 to 0.1.10 trust. v0.1.10 has no such tool.

### RL-62 update-keys.py does not see an open USB stick with Btrfs or LUKS as a USB stick and never says why

low, rare, shown by a run, new since 0.1.10

- **State:** repaired (E-705); waits until the new update keys are made
- **When:** A USB stick with Btrfs or LUKS is open during 'make', 'copy' or 'finish'.
- **What happens:** With such a stick `make` and `copy` answer 'There is no USB stick that is open' at each press of Enter, without naming the drive that they left out. Nothing is lost: Ctrl and C ends it, no key was written, and a stick with FAT, exFAT or ext4 works.
- **Smallest repair:** When a drive under /run/media is left out, print its name and that it is not seen as a USB stick with an ordinary file system (Btrfs and encrypted sticks are not), and say the same in docs/update-keys.md.
- **Test:** UNIT: Btrfs on a loop device with drives() pointing to it; the answer must name the drive. Real hardware: one stick with LUKS.
- **Seen in:** Run: a Btrfs file system on a loop device, mounted: '0:80 node exists False /sys/dev/block/0:80 usb_disk -> None' (Btrfs has a device number of its own that is not in /sys/dev/block). `make` with drives that are not seen as USB: 'asked 295 times', always the same sentence, no drive named (tools/update-keys.py:348-353, 363-378). LUKS was only read: /dev/dm-N lies under /sys/devices/virtual, whose path has no '/usb'. Correction: `finish` does not repeat the question for a stick that it runs from; it stops at once with 'this runs from the working stick, with the keys on it' (line 877). docs/update-keys.md does not name the file systems that work. The tool is not in v0.1.10.

### RL-63 No job tries the signing program's check on a build, so another compression of TGOS's own layers would show only at signing

low, rare, shown by a run, new since 0.1.10

- **When:** The form of the base's layers (for example +zstd) or the update rule changes after the signing stick was made.
- **What happens:** If the tools in a new Bazzite base compress TGOS's own last layers in another way than gzip, or the program on the stick is older than a changed update rule, `sign` stops after the tag was pushed. Nothing wrong is signed; the release waits until a reviewed newer program is on the stick.
- **Smallest repair:** Run rule_in() and check_rule() with the keys that the source ships at the end of the job that publishes a developer build. It needs no private key, only the public halves.
- **Test:** UNIT: the stand-in registry of tests/test_update_keys.py with TGOS's own layer as +zstd; the check without a key must name it. The base layer there is x+zstd already and must go on passing.
- **Seen in:** The stated trigger is wrong. Bazzite's pinned base already has 256 layers of tar+zstd, and TGOS's published images have 258 of tar+gzip, because the export compresses again. Ran rule_in() and check_rule() of tools/update-keys.py on the real tgos-dev:latest and tgos-nvidia-dev:latest with today's keys: both pass. With a base layer renamed to +zstd they still pass; only with the last layer as +zstd: 'Stop: a layer of the image has a form that this program does not know'. A changed update rule is caught earlier by tests/test_update_keys.py:1243-1244 (what `sign` looks for is what the build writes). `finish` runs both functions on the real developer builds (tools/update-keys.py:885-890). True is that no job runs them on a build, and that the stick keeps its own copy of the program (line 279).

### RL-64 GitHub does not sign the installer when the release run built it twice, because the check reads the first record

low, rare, shown by a run, 0.1.10 has it

- **When:** Step 3 of the release run is repeated in one checkout.
- **What happens:** Step 3 of the release run is repeated, so artifacts.txt has two records of the installer, and the check compares the published file with the first one. It stops with an error that names both checksums; the installer stays without GitHub's signature, nothing wrong is signed, and the record at the tag cannot be changed any more.
- **Smallest repair:** Let the awk in iso-check.sh keep the last matching entry, or let lab/release-all.sh begin a new artifacts.txt when step 3 starts.
- **Test:** UNIT: tests/test_iso_check.py with two entries of one name: it passes when the last one is right and fails when only the first one is.
- **Seen in:** Ran tests/test_iso_check.py on a copy with two iso-interactive entries of the same name, of which the last is right: rc 1, '::error::the release run recorded aaaa... for tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso at v0.1.8; release/...iso.sha256 says 1956af2c...'. iso-check.sh:25 takes the first entry ('!done'), and lab/image-iso.sh:250 and 354 only append. lab/release-all.sh offers '--start-at 3', which repeats the step in one checkout. evidence/M4/0.1.5/iso/artifacts.txt has two such entries, with the remark that the last one replaces the first. The scripts of v0.1.10 do the same.

### RL-65 The build does not say when its repair of Bazzite's rule for SanDisk cards no longer matches

low, rare, shown by a run, new since 0.1.10

- **When:** Bazzite rewrites a file that TGOS repairs in the build, for example 99-sdcard-rescan.rules.
- **What happens:** If a later Bazzite changes that rule to another wrong path, the build's sed changes nothing, prints nothing and succeeds. Cards that show 30.6 MB (KI-346) would come back unnoticed.
- **Smallest repair:** After the sed, stop the build (or print a line of the kind that the record keeps) when the program that the rule names is not in the image.
- **Test:** UNIT: run the build step on a rule with another path; it must exit with 1 or print the line.
- **Seen in:** image/build/build.sh:225-226. Ran these two lines on copies of the base's rule: with the base's path the rule is corrected; with the path /usr/bin/hwsupport the exit code is 0, nothing is printed and the rule stays. tests/test_card_folders.py uses a fixed copy of the old rule. Narrower than claimed: most of the other changes to base files stop the build when they do not fit (build.sh step 6f checks its edits with grep and exits, and udev-check.py stops for HORI's rule). quiet-start.py does print a NOTE, and D-384 decided on purpose that the build goes on there, because no protection depends on those edits; the lab case a-start-without-warnings fails when such a line comes back. That its NOTE is missing from the short record is right: the pattern at lab/image-build.sh:110 does not match 'quiet-start:'. A rewrite by Bazzite would most likely repair the path itself. v0.1.10 does not have the repair.

### RL-67 The check for links to AI chats finds only Claude's

low, rare, shown by a run, new since 0.1.10

- **When:** A pull request or a file contains a link to a chat with ChatGPT, Gemini or Copilot.
- **What happens:** A link to a chat with another maker's AI tool in a file, a pull request or a commit message passes the check with '0 links'. The rule in CONTRIBUTING.md still forbids it, so only a person who reads the text can notice it.
- **Smallest repair:** Add the chat and share addresses of ChatGPT, Gemini, Copilot and Grok to CHAT and STARTS, or say in the tool's help and in rule 4 that only Claude's links are looked for.
- **Test:** UNIT: tests/test_chatlinks.py with one made-up link of each maker, each found, and with the makers' plain front pages, which must not be.
- **Seen in:** Ran 'python3 -I tools/chatlinks.py text' on made-up links to ChatGPT (/share, /c), Gemini (both addresses), Microsoft Copilot, GitHub Copilot and Grok: '0 links or ids of chats' for each, and '1 links or ids of chats' for a claude.ai/share link. CHAT and STARTS in tools/chatlinks.py hold only Claude's addresses and ids, while its first line, CONTRIBUTING.md rule 4 and pull-request-text.yml speak of chats with 'an AI tool'. The list of what is 'not found' in the tool's help does not say so. In the history every Co-Authored-By line of an AI tool names Claude (3,485 lines), and the names of the other tools occur nowhere in the commit messages. The tool is not in v0.1.10.

### RL-68 In the branch, ujust changelogs does not say that the newest version was withdrawn, and shows a jq error when GitHub gives no list

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 373 (E-837, UNIT)
- **When:** The newest release is withdrawn or not stable yet, or GitHub answers with an error.
- **What happens:** While a withdrawn version is the newest release, its notes appear without the word 'withdrawn', which stands only in the release's name. When GitHub answers with an error, for example its request limit, the person sees a jq error and an empty page.
- **Smallest repair:** Print the release's name above the text, take the first release whose name does not say 'withdrawn', and print one sentence when the answer is not a list.
- **Test:** UNIT: the recipe's line with three recorded answers (withdrawn first, normal, error object).
- **Seen in:** Branch origin/claude/project-thread-7kk3h3, image/build/own-name.py: the recipe becomes curl .../releases?per_page=1 | jq -r '.[0].body'. Own run of that jq filter: an error object gives 'jq: error: Cannot index object with number' (exit 5) and no text; an empty list gives 'null'; a list whose first release is named 'TGOS 0.9.1 (withdrawn)' gives its text without the name. Overdrawn in the claim: the notes of 0.1.8, 0.1.9 and 0.1.10 on GitHub all begin with 'TGOS X.Y.Z is', so the number is visible, and as far as we know GitHub gives no drafts to a request without a login. docs/build-and-test.md:872-876 replaces a bad version with one of a higher number and moves stable on the day of the release, so a withdrawn version is first only for a short time. In v0.1.10 and on dev the command still shows Bazzite's notes.

### RL-69 If the registry fails between the two copies, `stable` is new for the desktop edition and old for the NVIDIA edition until the job is started again

low, rare, shown by a run, 0.1.10 has it

- **When:** The registry fails after three tries while the second of the two copies is made.
- **What happens:** The job ends red after it has moved tgos:stable, and its log names that edition but not that tgos-nvidia stayed behind. PCs with the NVIDIA edition keep the earlier version until the job is started once more, which finishes the move.
- **Smallest repair:** When the copy fails, print one line: which edition has moved, which has not, and 'start this job again with the same version'.
- **Test:** UNIT: the stand-in skopeo refuses the copy to tgos-nvidia:stable; the output must name both editions and the next step, and a second run must move both.
- **Seen in:** Ran .github/scripts/stable-in-container.sh with the stand-in skopeo refusing the second copy: status 1, the first copy to tgos:stable was made, the output ends with 'ghcr.io/somebody/tgos:stable is now 0.1.7' and then the registry's error. So the claim that the job does not say which edition moved is wrong: its log does. What is missing is a line that the NVIDIA edition did not move, and the next step. A second run with `stable` already at that version ended with status 0 and moved both. Both images are checked before the first copy, each copy is tried again up to three times (--retry-times 3), and a copy inside one registry moves little data. v0.1.10 has the same loop.

### RL-70 Two image builds at the same time in one lab delete and fill the same build folder

low, rare, shown by a run, 0.1.10 has it

- **When:** Two release runs or image builds start in one lab, for example from two lines of work.
- **What happens:** Nothing keeps a second build out: it deletes $LAB_ROOT/build/ctx while the first one uses it, so one of them stops with an error or goes on with the other checkout's files under its own digest. A wrong image cannot be published, because GitHub's own build must give the same digest.
- **Smallest repair:** Take a lock (flock on $LAB_ROOT/build.lock) at the start of lab/image-build.sh and lab/release-all.sh, and stop with the name and start time of the run that holds it.
- **Test:** UNIT: start the context step while the lock is held; it must stop before it deletes anything.
- **Seen in:** Run: the steps of lab/image-build.sh:43-61, copied, with two different checkouts and one folder. Start 0.02 s apart: both stopped ('chmod: cannot access', 'rm: cannot remove ... Directory not empty'); 0.05 s apart: the first stopped; 0.1 and 0.2 s apart: both ended with 0 and the folder that the first would build from held all 60 files of the second. The only lock in lab/ is vm-start.lock (lab/vm-start.sh:53), and it covers starting a VM only. What limits it: vm-start.sh:39 and vm-snapshot.sh:20 stop when the VM runs already; same_as_built and same_as_tested in release-all.sh compare the images' ids with the record of step 1, but only when a run is continued; a release run on GitHub has a machine of its own (lab-release.yml). v0.1.10 has the same line 48. Note on this check itself: at the end we removed our work folder with the pattern a scratch folder, which was wider than our own a scratch folder; no running process used another folder of that name, but one that was idle would be gone.

### RL-55 Of two runs that wait in the release queue, GitHub cancels the earlier one

low, only on purpose, read in the code, 0.1.10 has it

- **When:** One run is at work, a release or a move of stable waits, and somebody starts a trial build by hand.
- **What happens:** One run of the group is at work, a release or a move of stable waits, and a third run is started by hand or by a tag: GitHub cancels the waiting one and shows it as canceled. It takes three runs at the same time, all started by the maintainer, and starting the canceled one again repairs it.
- **Smallest repair:** Give trial builds (workflow_dispatch without a version) a group of their own. That is simpler than `queue: max`, which cannot stand next to the cancel-in-progress of the dev builds. Add to docs/build-and-test.md that a third run cancels the waiting one.
- **Test:** UNIT: test_each_kind_of_run_does_what_it_should: the group of 'trial' must differ from that of 'tag' and 'stable'.
- **Seen in:** .github/workflows/image.yml:46-48: every run except a push to dev is in the group 'tgos-image'. Ran test_each_kind_of_run_does_what_it_should: 4 passed; it demands that 'tag', 'trial' and 'stable' share that group. GitHub's documentation on concurrency: by default an existing pending run of the same group is canceled and the new one takes its place; `queue: max` keeps up to 100, and together with cancel-in-progress: true it is a validation error. D-065 (docs/decisions.md, rejected alternative 3) knows that a trial build can hold a release up, but not that it can cancel one. docs/build-and-test.md says only that these runs 'go one at a time'. The same group is in v0.1.10. The canceling was not tried on GitHub.

## Checked, and nothing to do

- RL-22 A PC on developer builds is not told when a newer tested version is out and no developer build comes (covered): D-396 point 4 in docs/decisions.md: 'Not asked, or not counted: on a PC on hold, with developer builds or with another address'; docs/threat-model.md:198: '(not on a PC on hold or with developer builds ...)'; evidence/stuck-updates/README.md:18 lists it as tested. Run with v0.9.2 out since October: 'tgos:stable 0.9.0 held_back -> True', 'tgos-dev:latest 0.9.0 held_back -> False', 'tgos-dev:latest 
- RL-50 Developer builds are published without a run of the unit tests on that commit, as decided (covered): The facts are right: image.yml has `needs: build` for the job dev, tests.yml runs for pull requests and pushes to main, and GitHub's list of checks for the dev commits ae80e48f and 59f3635f shows the builds and 'publish the developer build', but no unit tests. But this is a recorded decision: docs/decisions.md D-425 point 4 'The builds after it come by the daily update, untested'; docs/build-and-t
- RL-32 Nothing on the PC says that the running version was withdrawn (an accepted cost of D-304) (covered): docs/decisions.md:7515 (D-304, 'What it costs'): 'Until then nothing tells such a PC that its version was taken back, except the page for releases'. The same in evidence/fixes/older-update/README.md:45: 'Nothing on the PC says that a version was taken back; the page for releases does.' KI-09 (docs/known-issues.md:123) names it for the version that the way back leads to. My run agrees: tests/test_f
- RL-66 The release run only counts the dashboard pictures; looking at them is a step by hand in the criteria for 0.9 (covered): lab/release-all.sh:163-165 only counts: 24 one-color PNG files that we made passed the same find and comparison. But docs/release-criteria-0.9.md, 'When testing ends', rule 2, demands for the version itself 'the release run, whose pictures of the dashboard are looked at one by one'. So 0.9 is not released on the count alone. Nothing in the run or in 'Publishing a version' asks for a note that some
