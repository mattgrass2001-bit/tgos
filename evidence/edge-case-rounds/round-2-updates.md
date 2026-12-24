# Round 2: updates, the way back, the boot menu and the boot loader (E-821)

### UP-01 Starting the older version once lets the daily update replace the newer one and delete its system settings, passwords and accounts

holds a release, now and then, shown by a run, 0.1.10 has it

- **When:** A PC without added packages. The newer version NEW was installed days ago and is first in the boot menu. In NEW a password was changed, or an account or a network for all users was added. One day the older version OLD is chosen in the boot menu, the daily update runs in it (soon after the start when 04:00 was missed), then the PC is shut down normally.
- **What happens:** No added packages, the newer version is first in the boot menu and not on the list of skipped ones, and the older one is started once while the daily update runs (soon after the start when 04:00 was missed). bootc loads the newer version again with /etc from the older one, and the shutdown deletes the first copy with every change made in its /etc; home folders stay, and nothing says so.
- **Smallest repair:** In `offered bootc`, return UNWANTED (77) and log why when the offered digest is that of the boot menu's first entry that is not a loaded one. Add one sentence to the guide for a `sudo bootc upgrade` typed by hand in the older version.
- **Test:** UNIT: stand-in with [NEW, OLD booted] and the registry at NEW: `offered bootc` must return 77 and nothing may be staged. VM: change a password and add an account in NEW, start OLD, start uupd.service, shut down, start NEW and look for both.
- **Seen in:** Two runs and one read link.
(1) Copy of tests/test_failed_updates.py with [0.1.10, 0.1.9 booted] and the server at 0.1.10: 'offered bootc -> 0 []', 'after -> 0 []', list = [0.1.10 staged, 0.1.10, 0.1.9 booted]. Cause: tgos-failed-updates:1135 takes only the loaded or the running version for bootc, 1144 compares only with that one, 1148 returns 0, and 1200 finds nothing on the list.
(2) The base's own ostree 2026.4 on a small test system, started in the older entry. 'ostree admin deploy --stage NEW' gives 'NEW.1 (staged), NEW.0, * OLD.0'. After 'ostree admin finalize-staged' only NEW.1 and OLD.0 are on the disk. NEW.1/etc has 'player:OLDPASSWORD', and the added account and the network file are gone.
(3) Read, not run: uupd 1.5.10 cmd/update.go:293-294 and 339 runs 'bootc upgrade' also when its check says 'No changes in'. bootc v1.17.1 crates/lib/src/cli.rs:1467-1514 compares only with the staged and the booted image and then stages with MergeState::from_stateroot (deploy.rs:1117-1122), which is the booted version. tgos-keep-version does not help: it never keeps a version that is newer than the running one or has the loaded one's image.
Not covered: docs/install-and-recovery.md:583-585 and 697 only say that the OLDER version lacks newer settings.

### UP-05 A removed second drive that /etc/fstab still names without `nofail` keeps the PC from the desktop

high, rare, shown by a run, 0.1.10 has it

- **When:** A second drive has a line in /etc/fstab without `nofail`. The drive is taken out, dies, or gets a new UUID by being formatted.
- **What happens:** Each start waits 90 s for the drive and stops in emergency mode with a locked root account; after four such starts the older version is tried and stops too if its /etc/fstab has the line. If an update had just been loaded, it goes on the list of skipped versions once the older version starts healthy again, and no TGOS page explains emergency mode.
- **Smallest repair:** Add a row 'emergency mode' to the help page (connect the drive again, or take its line out of /etc/fstab from the rescue stick), and warn in the running system about fstab lines for other drives without `nofail`. Say in criterion 3.4 that it was shown with `nofail`. This is ordinary systemd behaviour, and it is rarer than claimed: the base mounts drives without fstab (ublue-os-media-automount.py), so such a line is mostly written by hand.
- **Test:** VM: a data disk with an fstab line without `nofail`, remove it, start six times, connect it again. UNIT: softboot with both versions 'dies' after a healthy N, and the same right after an update was loaded.
- **Seen in:** Two runs; no whole start was run. (1) The base's own systemd-fstab-generator on an fstab with two lines: the line with `defaults` became `local-fs.target.requires/var-mnt-games.mount`, the one with `nofail` only `local-fs.target.wants/var-mnt-two.mount`. /srv/base/root/usr/lib/systemd/system/local-fs.target has `OnFailure=emergency.target`. The root account is locked (`root:*` in etc/shadow), and coreos-sulogin-force-generator opens the shell only when emergency mode is asked for on the kernel command line. (2) A copy of tests/softboot.py with the dev program, both versions 'dies' after a healthy N: `N dies` four times, then `A dies` at each of the next 5 starts. With an update N just loaded and the drive back after six starts: `A healthy listed ['N'] told ['count_ended']`, so a healthy update is listed. With the drive back after two starts N runs and nothing is listed. When only N has the line in its /etc, A starts. 90-tgos-device-timeout.conf:8-9 and docs/decisions.md:5185 name the consequence. `grep nofail` finds nothing in the help page or the guide. Criterion 3.4 (docs/release-criteria-0.9.md:90) was shown with `nofail` only (lab/edge-cases.py:1711) and does not say so.

### UP-11 Where the boot menu does not count starts, a failed start check restarts the PC without end

high, rare, shown by a run, 0.1.10 has it

- **When:** grub.cfg has no greenboot part (an older Bazzite that was changed to TGOS with the switch tool), or GRUB cannot write to /boot (btrfs, RAID, LVM). An update then fails its start check, or hangs.
- **What happens:** The PC has bootupd's fixed grub.cfg from before greenboot's part was in it (a Bazzite of that time changed to TGOS), or a /boot that GRUB cannot write, which the guide does not support. The counter stays at 4, so greenboot restarts the PC after every failed check and never goes back; the older line in the boot menu is the only way out, and the help page names it.
- **Smallest repair:** In `unfinalized`, before greenboot reads it, compare boot_counter with the number that TGOS wrote. If GRUB did not lower it, lower it there and note it for the page Updates. The switch tool can look for the counting lines in /boot/grub2/grub.cfg.
- **Test:** UNIT: softboot with a grub() that writes nothing and a version that 'fails': the restarts must end in the older version. VM: take greenboot's block out of grub.cfg, add a required check that fails, count the restarts. An update that hangs before greenboot cannot be helped this way.
- **Seen in:** Ran tests/softboot.py with a grub() that writes nothing, with the program of dev and of v0.1.10: nine of nine starts ('again', '4'); 12 of 12 on dev; an update that dies starts 12 of 12 times with the counter still 4; a version that worked and then fails its check restarts 10 of 10 times. The restart is greenboot's own: evidence/fixes/boot-counting/sources/v0.16.7-main.rs, health_check, 'Some(counter) if counter > 0' -> handle_reboot. TGOS writes the number in tgos-failed-updates:1696 (arm) and 1825 (count_next) and never compares it later. KI-10 (docs/known-issues.md:124) and docs/decisions.md:3084 name the state only as 'gets no count'. Narrower than claimed: a menu made by grub2-mkconfig counts too (/srv/base/root/etc/grub.d/08_fallback_counting; E-420 in a VM), and docs/install-and-recovery.md:293-295 asks for an ext4 /boot of its own.

### UP-17 Nothing in the build stops a base whose daily update timer is no longer switched on, and PCs would then stop updating without a notice

high, rare, shown by a run, 0.1.10 has it

- **When:** A later base no longer enables uupd.timer (today only a link in /etc/systemd/system/timers.target.wants does) or renames it. ostree's merge of /etc removes the link on installed PCs.
- **What happens:** This is a missing guard, not a present fault: today's base has the timer on. If a later base drops the link or renames the timer, an update takes it off every PC on which nobody changed it, no notice comes because TGOS takes 'off' for the person's choice, and a repair would only arrive by `ujust update`.
- **Smallest repair:** Next to the check for greenboot in build.sh, stop unless `systemctl --root=/ is-enabled uupd.timer` says 'enabled' and the timer starts uupd.service.
- **Test:** UNIT: run that check of the build on a folder with and without the link; it must fail without it. VM: after the release's update, `systemctl is-enabled uupd.timer` on a PC whose timer nobody touched.
- **Seen in:** Base: the only thing that enables the timer is /srv/base/root/etc/systemd/system/timers.target.wants/uupd.timer. Run with the base's ostree 2026.4, version 1 with that link and version 2 without: 'version 1: fstrim.timer uupd.timer', then 'Copying /etc changes: 0 modified, 0 removed, 0 added', 'version 2: fstrim.timer'.
image/build/build.sh does not name uupd.timer at all (grep), while line 469 checks greenboot-healthcheck.service for 'enabled'.
Unit run with UnitFileState=disabled: kinds of 60 days {'none'}, overdue() = {}, page: 'Daily update: switched off (uupd.timer is disabled); `sudo systemctl enable --now uupd.timer` turns it on again'.
Partly noticed today: lab/compare-bases/compare.sh:378 prints the timers that are on, and tools/first-start-report.py:695 records the timer's state without judging it. The lab starts uupd.service or the timer by hand, so a release run need not notice.

### UP-02 Starting Windows four times in a row from GRUB's own menu makes the PC leave a good TGOS version

medium, now and then, shown by a run, 0.1.10 has it

- **When:** Windows and TGOS on one PC. `ujust regenerate-grub` (Bazzite's remedy, also a button in its Portal) has added a Windows line to GRUB's menu through os-prober. Windows is chosen in that menu four times in a row without a TGOS start in between: (a) with an update loaded at the last TGOS shutdown, (b) without one.
- **What happens:** After `ujust regenerate-grub`, GRUB's menu has a Windows line, and each pass through GRUB takes one off the count that TGOS sets after every healthy start. After four Windows starts in a row the next TGOS start is the older version, which becomes the default; an update that was loaded but never started goes on the skip list (why=count), and the notice says that it didn't finish starting.
- **Smallest repair:** At the build, let 30_os-prober's entry for Windows put the count back (set boot_counter and save_env inside that menuentry), and correct D-112. Name the cause and the command `boot-windows` (not `ujust boot-windows`) in the notice and the guide. The claim's other way, 'no journal of failed starts, so list nothing', does not work alone: a version that stops in the initrd leaves no journal either.
- **Test:** UNIT: tests/softboot.py with a pass through GRUB that runs a Windows entry, four and five times, with and without a loaded update. VM: a menu written by grub2-mkconfig with a second chainload line, chosen four times.
- **Seen in:** Ran tests/softboot.py on a copy: pc.grub() after shut_down. (a) Update N loaded and 4 passes: `runs=A menu=['A','N'] listed=[('sha256:4e00','count')] told=['count_ended']`. (b) Nothing loaded and 4 passes: `runs=A menu=['A','N'] told=['start_count_ended']`. With 3 passes N runs healthy and the count is 4 again. Notice text, run: `The update 0.1.9 didn't finish starting, several times in a row, so this PC runs 0.1.8 again. Updates skip 0.1.9`. The menu that grub2-mkconfig writes counts too (/srv/base/root/etc/grub.d/08_fallback_counting:12-25). os-prober is in the base and not switched off (30_os-prober:29; image/files/etc/default/grub sets only GRUB_TERMINAL_OUTPUT). Partly on record: D-135 (docs/decisions.md:4437) says that a start of another system from GRUB's menu counts, while D-112 (3079-3080) says that Windows does not. No record names the wrong skip-list entry, the false notice or this cause for the player. TGOS's guide itself advises `ujust regenerate-grub` (docs/install-and-recovery.md, the row on K-10 and gfxterm). The code of v0.1.10 gave the same output.

### UP-22 When the day's update meets a metered line, it is not tried again that day

medium, now and then, shown by a run, 0.1.10 has it

- **When:** In the morning the laptop is on a metered line, in the evening on Wi-Fi, in the same session.
- **What happens:** uupd ends with success on a metered connection, so TGOS's hourly second try does not start and the next run is the next day at 04:00 or at the next wake-up after it. A laptop whose first connection of the day is always a phone gets its update only on a day that begins on another line; one such day is enough.
- **Smallest repair:** When tried() has judged a run of uupd as 'metered', start tgos-update-retry.timer, and let the retry service also accept the line 'network is metered'. It shows no message, so an hourly look is harmless.
- **Test:** UNIT with the image's systemd (evidence/fixes/real-systemd/retry.sh with a metered case). VM: mark the connection metered, run the updater, unmark it, wait two hours: a second run must come.
- **Seen in:** Ran the base's systemd 262.2 with uupd.service, uupd.timer and TGOS's drop-in, the command printing 'Skipping updates, network is metered' and exit 0: 'runs=1 result=success OnFailure=tgos-update-retry.timer retry.timer=inactive next=Fri 2026-12-25 04:00:00 UTC'. Real uupd source, cmd/update.go:222-227, returns nil for ErrMeteredNetwork; checks count NetworkManager's guess 'metered' too. No dispatcher script in the base or in TGOS starts uupd. For 0.9 a notice after 14 days names the metered line and `ujust update` (TROUBLE, tgos-failed-updates:229); 0.1.10 has no such notice. D-163 and KI-188 cover only refusals that end with an error.

### UP-23 A phone's hotspot that NetworkManager does not recognise gets the full update, and no document says how to mark a network as metered

medium, now and then, read in the code, 0.1.10 has it

- **When:** An iPhone's hotspot (read in NetworkManager's source), over Wi-Fi or cable, on a day with an update on a new base.
- **What happens:** uupd skips the update only when NetworkManager says metered (set or guessed). NetworkManager 1.58.1 guesses that from a cost mark of the access point, Android's DHCP mark, Bluetooth and modems, and has nothing for iPhones, so on such a hotspot a version on a newer base (up to a few GB) would be loaded, although the guide says 'Nothing is loaded over a metered connection'.
- **Smallest repair:** One sentence in the guide and on the help page: a phone's hotspot may not be recognised; set 'Metered' to Yes in that network's settings (or `nmcli connection modify NAME connection.metered yes`). Change the promise to 'a connection that is marked as metered'.
- **Test:** Real hardware: `nmcli -f GENERAL.METERED device show` on an iPhone's and an Android phone's hotspot, over Wi-Fi and cable. VM: a connection marked as metered must stop the daily update.
- **Seen in:** uupd 1.5.10 checks/hardware.go, network_once: only Metered 1 or 3 stops it. NetworkManager 1.58.1 (the base's version) nm-device.c:16821-16888, nm-core-utils.c:4963 (cost level > 1), nm-dhcp-nettools.c:759 and nm-dhcp-utils.c:577 (ANDROID_METERED); neither these sources nor the base's program name iPhones. Public manifest of tgos:stable: 258 parts, 5,190,508,085 bytes, the largest 436,894,391. docs/install-and-recovery.md:505 has the promise, and already the size ('a few GB'). No document says how to mark a network; the base's KDE connection editor has a field 'Metered:' (libplasmanm_editor.so). Not shown: what a real iPhone sends; if its access point carried the cost mark, it would be recognised. KI-429 is another case (Homebrew's programs).

### UP-24 While the daily update runs, Sleep is refused without a word and a laptop with a closed lid stays on

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A slow line and a battery above 20 percent. The update starts, then the lid is closed or Sleep is chosen (at 1 Mbit/s the download takes about 11 hours).
- **What happens:** uupd holds logind's locks for sleep and for the lid during its whole run and looks at the battery only before it begins. In that time Plasma's Sleep and its action for a closed lid are refused by logind, also on battery; with a slow line and a new Bazzite base that can last hours.
- **Smallest repair:** First a line in docs/when-something-goes-wrong.md: Sleep does nothing while an update loads, and what to do. Then a small watcher beside uupd.service that stops the run when the PC is on battery and the lid is closed; the next run goes on with the parts already loaded.
- **Test:** VM: a slow registry, `systemctl start uupd`, then `systemd-inhibit --list` and Plasma's Sleep. The lid, and what happens after the run ends with the lid closed, need a real laptop on battery.
- **Seen in:** Ran the base's uupd 1.5.10 against a stand-in for logind and a bootc whose upgrade takes 6 s: "Inhibit ('sleep', 'uupd', 'System update in progress', 'block')", "Inhibit ('handle-lid-switch', ...)", 'released sleep after 6.0 s'. Read for the part that the claim left open: PowerDevil 6.8.4 marks the lid's action as Explicit (handlebuttonevents.cpp, triggerAction), so its own policy check is passed over, and calls logind's Suspend(true) (sessionmanagementbackend.cpp:192). logind 262 refuses outright while a block lock is held: 'Operation denied due to active block inhibitor' (logind-shutdown.c, manager_verify_shutdown_creds). The battery is checked only in checks/hardware.go, once, after the locks are taken. No drop-in in image/files/usr/lib/systemd/system/uupd.service.d/ changes this, and the help page and the guide have no word on it. Milder than claimed: most runs last minutes, and PowerDevil adds logind's lock to its own list of inhibitions with uupd's reason, so it is not wholly hidden. Not settled: whether Plasma sends the PC to sleep by itself after the run with the lid still closed. The base of v0.1.10 is the same (lab/bases.sh is unchanged).

### UP-25 With added packages, one dead package source stops all updates, and TGOS's message names neither the source nor the step

medium, now and then, shown by a run, 0.1.10 has it

- **When:** A package was added, and one package source does not answer: a third-party source closed, it has nothing for the new Fedora, or a filter blocks it.
- **What happens:** On a PC with added packages, rpm-ostree gives up as soon as one switched-on source does not answer, also when that source is marked as skippable. The page, and the notice after two weeks, only say that the update did not work and to run `ujust update`; its last lines name the source, but no text says how to switch it off.
- **Smallest repair:** Add a reason to GAVE_UP for `cannot update repo '(NAME)'` that names the source and says to set enabled=0 in its file under /etc/yum.repos.d or to remove the package. Add one row to the guide's table.
- **Test:** UNIT: judged() with the three texts above must give the new reason and the source's name. VM: one added package and a source with a dead address, then the daily update.
- **Seen in:** Ran the base's own rpm-ostree (container mode, one package source): 'error: Updating rpm-md repo 'extra': cannot update repo 'extra': Cannot download repomd.xml: ... All mirrors were tried; Last error: Status code: 404 for ...', rc=1. The same with 'Curl error (7): Could not connect to server' and 'Curl error (6): Could not resolve hostname'. With skip_if_unavailable=True in the source's file it stopped with the same error, so that setting does not help.
Gave these three real texts to judged() (tgos-failed-updates:245-251, 689): 'refused -> failed', '404 -> failed', 'resolve -> failed'. The person then reads "The last update didn't work. ... To see why, run `ujust update` in Konsole."
Softened: that command prints rpm-ostree's line, which names the source, and docs/when-something-goes-wrong.md says 'The last lines say why'. uupd also shows 'Some System Updates Failed' at each failed run. No record names the case.

### UP-03 After an automatic return, passwords, accounts and system settings are those of the older version, and no notice says so

medium, rare, shown by a run, 0.1.10 has it

- **When:** A version ran well for days. In that time a password was changed, or an account or a Wi-Fi network for all users was added. Then TGOS goes back by itself, because the count of starts ended or the start check failed.
- **What happens:** When a version that already ran well fails four starts in a row, TGOS goes back by itself, and changes made to /etc since the update (a password, an account, a Wi-Fi network for all users) are not there and do not come with the next update either. The notices name only lost packages; an update that never started well loses next to nothing, because its /etc was copied at the shutdown, and until the next update takes its place the left version still holds the newer settings and can be chosen in the boot menu.
- **Smallest repair:** Put the sentence of KEPT into the four notices and on the Updates page when the running version is older than the one left. Better: compare the accounts in the two /etc folders in `record` and name the lost ones while the left version is still on the disk.
- **Test:** UNIT: the texts of the four notices, and `record` with two /etc folders that differ by one account (real ostree in a scratch sysroot works). VM: update, change the password, make the check fail four times, log in.
- **Seen in:** Ran the base's own ostree 2026.4 (/srv/base/root/usr/bin/ostree) in a scratch sysroot: deploy 8 and 9, account 'ben' added in 9, `set-default 1`, deploy 10. Output: 'v8: anna', 'v9: anna ben', 'v10: anna'. `useradd` on version 8's passwd gave a new account 1001, the number that owns ben's folder. tests/softboot.py with a version that passed and later fails its check: ['healthy', ('N','again') x3, ('N','back'), ('A','healthy')], told ['start_count_ended']. src/tgos/dashboard/notice.py update_notice_for for went_back, count_ended, start_count_ended and not_started: 'password named: False' four times, in the v0.1.10 source and on dev. The sentence exists only in the question before a chosen way back (src/tgos/dashboard/updates.py:35-36) and generally in docs/when-something-goes-wrong.md:25-26 and docs/install-and-recovery.md:584, 697. None of the records named in the task has it.

### UP-04 An older version that is kept as the third line of the boot menu is never started by itself

medium, rare, shown by a run, 0.1.10 has it

- **When:** A package or a kernel parameter is added, so the menu is: A with the package, A, and the older version P, which TGOS pinned. Later A stops starting. Second form: a pinned good P, an update N that failed, menu A, N, P.
- **What happens:** After a package or a kernel parameter the menu is A with the change, A, and the kept older version P; if the image A no longer starts at all, GRUB tries the first line four times and then the second one for ever, never P. If a person pinned P and an update N failed (menu A, N, P), A's starts are not counted at all; in both forms choosing the third line by hand works and lasts.
- **Smallest repair:** Where the second entry has the same image as the first or is the version in tgos_left, and a later entry is another image that is not on the skip list, put that entry second (for example at the shutdown, by ostree admin set-default twice) and count again. At the least, let the short guide and the text for a PC that does not start name the third line (ostree:2). The claim that a notice calls N 'the only other version' is wrong: that sentence is only a journal line of rest().
- **Test:** UNIT: tests/softboot.py with a pinned third entry kept in shut_down(), both A entries 'dies', and the menu A, N (left), P: P must be reached within 14 starts. VM: layer a package on the second version, stop both A entries with a lab unit before greenboot, and watch which entry starts.
- **Seen in:** Ran the repository's tests/softboot.py with the real tgos-failed-updates and a third, pinned entry O, menu A' / A / O. Both A entries 'dies': starts 1-4 are A', starts 5-14 are all A with boot_counter=-1; O never starts. Both 'fails': the PC alternates between A and A' ('again'/'stays'), usable, O never. Second form (O pinned by a person, update N died, menu A / N / O): the log says 'the next starts are not counted: at the end of a count GRUB starts sha256:4e..., which this PC left', and 12 further dead starts of A follow without a way back. Controls: with only A' / O the fifth start is O and healthy; choosing the third line by hand gives O healthy, first in the menu, and the next start is O by itself. Code: /srv/base/root/usr/lib/bootupd/grub2-static/configs.d/08_greenboot.cfg (default=1), tgos-failed-updates count_next() 1819-1824, rest() 1494-1505, tgos-keep-version main() (only pins). D-157 and D-158 mention three entries, but not this. v0.1.10 run the same way for the first form: same result.

### UP-06 A PC that only sleeps gets no message when the daily update is put off or held back for weeks

medium, rare, shown by a run, 0.1.10 has it

- **When:** The PC is only put to sleep and never restarted. The daily update fails every day (full disk, signature, package, always metered).
- **What happens:** When uupd refuses to run (metered, offline, low battery, busy) or the server offers only an old version, nothing appears on the desktop until the next start and login. A full disk, a refused signature, an unfitting package or a server error is different: uupd itself shows the critical message 'Some System Updates Failed' to everybody logged in at every such run, but without TGOS's reason or step.
- **Smallest repair:** Call overdue() at the end of tried() as well and write the note, and let a small timer in the person's session (as tgos-disk-errors.timer does) show a new 'no_updates' note with the existing weekly limit and full-screen wait.
- **Test:** UNIT: 15 days of `before`/`after` with a refusal and no `record`: the note must become 'no_updates'. VM: clock forward 15 days in one session with the connection metered: one notice.
- **Seen in:** Ran the unit test's PC with `before`/`after` for 40 days of 'network not online' and no `record`: 'UP06 note unchanged after 40 days of failures: True none', tries 'told: 0'; the next `record` said 'no_updates', weeks 5. overdue() is called only at tgos-failed-updates:526 (record) and the notice only at a login (notice.py:372). Correction by reading: uupd cmd/update.go:418 notifies all sessions when a part failed (the string is in /srv/base/root/usr/bin/uupd; tgos-update-retry.service:7 and docs/install-and-recovery.md:682 say the same), but it returns before that at line 222-225 when the hardware check refuses. The page Updates and `ujust tgos-updates status` do name the reason. v0.1.10 has neither tried() nor overdue(), so it never tells at all.

### UP-07 Apps whose source is dead or signed with another key stop updating, and the daily update is called successful

medium, rare, shown by a run, 0.1.10 has it

- **When:** The Flatpak part of the daily update fails every day (a dead remote, an expired key), while the system part works.
- **What happens:** The base's flatpak only prints 'Warning: Treating remote fetch error as non-fatal' for an installed app or runtime whose remote is dead or signed with another key, and ends with 0. So uupd ends with success, shows no notice, and TGOS's page says 'successfully'.
- **Smallest repair:** The proposed repair (note the failed parts) would miss this case, because no part fails. Read uupd's flatpak lines for 'Treating remote fetch error as non-fatal' as well as for exit_code 1, note the app and since when, and tell after two weeks. Also say in the guide that 'Systems Failed: ... Apps' means the apps.
- **Test:** UNIT: the base's uupd and flatpak in a container with two small signed remotes, one of them gone or re-signed. The note must name it after 15 days although the exit code is 0.
- **Seen in:** The base's flatpak and uupd 1.5.10 in an overlay of /srv/base/root, with small signed test remotes on a local web server. With the remote gone (404), re-signed with another key, or no server at all: 'F: Warning: Treating remote fetch error as non-fatal since runtime/org.two.Rt/x86_64/1 is already installed', 'exit 0', and the item stays at v1. uupd then: 'Flatpak module has completed', 'Updates Completed Successfully', exit 0. judged() gives '' and daily() says 'last run ended today, successfully.' (image/files/usr/libexec/tgos/tgos-failed-updates:675-685, 2113-2114). The mechanism in the claim is wrong: when flatpak itself fails (exit 1), somebody is told. The real uupd then ran `notify-send --urgency critical ... Some System Updates Failed Systems Failed: System Apps, Apps for User: player, Unused Runtimes` for the logged-in user, and it does so after each failed try. In that case TGOS's page says only 'with an error in another part (apps, for example)', overdue() stays {} after 90 simulated days, and docs/install-and-recovery.md:516 explains the notice only by the system's address or signature.

### UP-08 When an update's first start restarts itself for a kernel parameter and the disk is short of space, the version before leaves the PC before the new one was checked

medium, rare, shown by a run, 0.1.10 has it

- **When:** Own case. A new version's bazzite-hardware-setup (new HWS_VER, Fedora version or branch) finds that a kernel parameter for this hardware is missing (handhelds, Framework, a PC on clocksource hpet or acpi_pm, nomodeset, or a new common one). It runs `rpm-ostree kargs` and `reboot` in the update's first start, before the login and before greenboot's check. The disk has less free space than TGOS wants for keeping a version (about 25 GiB on a 500 GiB disk, more on larger ones). The new version then does not work.
- **What happens:** Bazzite's hardware setup in the new version N adds a kernel parameter and restarts before greenboot's check; tgos-keep-version then drops the version before when the disk has less than 10 GiB plus 3 % free. If N then fails its check, the boot menu holds only N twice: the PC rests in N when N can be used, and there is no older version to go back to.
- **Smallest repair:** In tgos-keep-version, when the running version has not passed its check in this start (no note of `record` for this boot id) and a count of its starts runs, keep the version before with a much smaller limit: only what the loaded version's kernel needs on /boot, and a small reserve on the disk.
- **Test:** UNIT: stand-in of tests/test_keep_version.py with 20 GiB free and no note of a passed check: v8 must stay pinned; with a passed check the old rule holds. VM: a build whose bazzite-hardware-setup needs one more parameter, on a nearly full disk; look at `ostree admin status` after the second start.
- **Seen in:** Ran tgos-keep-version with the stand-in of tests/test_keep_version.py, disk of 465 GiB, update v8 to v9, then v9 with a parameter. 24 GiB free: "['v9+karg*', 'v9', 'v8 pinned']". 23 GiB free: "45.1-tgos.0.1.8 (...) is not kept on this PC: the disk has 23 GiB free, and an update may need 24 GiB" and "['v9+karg*', 'v9']". Only free space is asked (tgos-keep-version:163-166, 228-233); nothing there reads whether the running version ever passed. Ran tests/softboot.py: N and N' both "fails" end in "N stays ['N', \"N'\"]"; both "dies" never end in a working version. Corrections: (1) 'Neither copy starts' is unlikely, because N had just come as far as Bazzite's setup right before the login; when only the parameter is bad, softboot goes back to N, healthy. A PC that rests in N can still take a newer update. (2) The base in lab/bases.sh is the same as in v0.1.10 (HWS_VER 93), so an update from 0.1.10 does not run the setup again in general. From 0.1.9 or older it does (91 to 93, evidence/M4/0.1.10/base/comparison.tar.xz). (3) TGOS causes the state itself: image/build/build.sh:171-184 (D-243, not in v0.1.10) sends every Framework laptop with an Intel processor and the old word module_blacklist=hid_sensor_hub through that setup and restart in the first start of the next version. D-157 records 'Space comes first', but not for a version that was never checked. KI-181 rates the same loss (no older version left) Medium. tgos-keep-version of v0.1.10 has the same space rule.

### UP-09 When the update signature rule cannot be repaired, updates go on under the weaker rule and the Updates page does not say so

medium, rare, shown by a run, 0.1.10 has it

- **When:** /etc/containers/policy.json holds a weaker rule for TGOS's namespace (insecureAcceptAnything), and tgos-update-rule cannot put it right: the file cannot be written, or the unit is masked or failed.
- **What happens:** Root once wrote a weaker rule, and at this start the file cannot be written or the unit is masked or fails. The program logs an error and exits with 1, uupd still runs with the weaker rule, and the page Updates and `ujust tgos-updates status` still describe the address as signed; only K-14 on a protected start hints at it in the version being built.
- **Smallest repair:** Before an upgrade let the two tgos-ask-first programs compare the rule in policy.json with /usr/share/tgos/update-rules.json, leave the update out when it differs, and give `status` a sentence for it.
- **Test:** UNIT: weaker rule in a read-only folder: the question before the update must leave it out, and facts() must carry a warning. The same with the unit masked.
- **Seen in:** Ran the repository's tgos-update-rule on a policy.json with insecureAcceptAnything for the namespace. Folder read-only: '<3>... cannot be written ([Errno 30] Read-only file system ...): the rule that updates must be signed is not put back', 'rc of the program: 1', rule in force afterwards insecureAcceptAnything. Full disk: the same with Errno 28. Writable: repaired, rc 0.
tgos-update-rule.service only has Before=uupd.service, and its comment says that the updates go on under the rule as it is. facts() and follows() (tgos-failed-updates) judge by the address `ostree-image-signed:` and never read the rule.
Overdrawn: 'only the journal knows'. On a measured protected start of the version being built, check K-14 names changed settings, and containers/policy.json is on its list (image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-read-settings.sh:74-75, kind 'rights'; a masked unit is kind 'switches'). It is shown by `sudo tgos status` and not counted.

### UP-10 With greenboot's start-up check switched off after a healthy start, the PC keeps returning to an old version, or never starts an update again

medium, rare, shown by a run, 0.1.10 has it

- **When:** greenboot-healthcheck.service is disabled or masked after a healthy start (a tip against slow starts, or done on Bazzite before the change to TGOS), or TGOS's `record` fails at every start.
- **What happens:** The last healthy start left boot_counter=4, and only greenboot's passed check clears it, so after four good starts GRUB starts the older version at every start. With `mask` each update gets four good starts and then the old version again; with `disable`, which also removes greenboot's trigger unit and TGOS's `arm`, no later update is ever started, and nothing tells the person.
- **Smallest repair:** In tgos-count-next-starts.service, which does not depend on greenboot: at the shutdown, when greenboot-healthcheck.service is masked or not enabled, remove boot_counter and TGOS's names and start no count. `status` and the page Updates say then that the automatic way back is off, with the command that switches it on.
- **Test:** UNIT: softboot with starts that pass GRUB but run neither the check nor `record`, once with `arm` at the shutdown (mask) and once without (disable), 20 days and two updates; facts() with a systemctl stand-in that says masked. VM: disable it, restart six times, load an update.
- **Seen in:** Ran softboot without the check, one start a day for 20 days. Masked: `5 runs O starts entry 1 menu ['A','O'] counter -1`, N on days 7 to 10, then O again. Disabled: from day 5 on O at every start, although `menu ['N','O']` and later `['M','O']`. `systemctl --root=COPY disable greenboot-healthcheck.service` on the base's units: `Removed .../ostree-finalize-staged.service.requires/greenboot-set-rollback-trigger.service`; after `mask` that unit stays enabled. `status` with greenboot masked asks only uupd.service and uupd.timer, says nothing about greenboot, and says `The next start runs TGOS 0.1.9`, which is not what GRUB does. The login program waits 600 s for a note and then ends without a word (src/tgos/dashboard/notice.py:50, 372-377). Two parts of the claim are wrong. Switched off on Bazzite before TGOS's first healthy start, no count exists and the newest version keeps running (run: 8 days, counter None). When only `record` fails, greenboot clears the count itself (run: 7 healthy starts of N). The code of v0.1.10 gave the same output.

### UP-12 A version that passes its first start and never starts again is loaded again by each daily update

medium, rare, shown by a run, 0.1.10 has it

- **When:** The first start of update N passes its check. Every later start of N stops before the check. GRUB goes back to A, and A's daily update loads N again.
- **What happens:** N passes its check once, then four starts die, GRUB goes back to A, and A's next daily update loads N again, because the end of a running version's count never puts it on the skip list. The PC comes back by itself each time and the login notice names N, but the round repeats until the person presses 'Keep TGOS ...' or runs `ujust tgos-updates back`, or a newer version comes.
- **Smallest repair:** Note the digest when arm-next's count of a version ends, and put it on the skip list when a count of the same version ends a second time; change the sentence in D-135.
- **Test:** UNIT: tests/softboot.py with N 'ok' at the first start after each shut_down('N') and 'dies' afterwards: N must be listed after the second round, and a version whose count ended only once must not be.
- **Seen in:** Ran tests/softboot.py: N 'ok' at the first start after each shut_down('N'), then 'dies'. Three rounds, each: N healthy, four dead starts, then 'A healthy [start_count_ended] listed []'; the same with 'fails' instead of 'dies', and the same with the files of v0.1.10. docs/decisions.md D-135, rejected alternative 2, says 'The cost is at most one more count of four starts when the next update brings it again', which holds only if the update never passes its first start. Not true in the claim: 'without a word that the version is the cause'. src/tgos/dashboard/notice.py:185-189 says 'Version N didn't finish starting, or didn't pass its checks at the start, several times in a row, so this PC now runs A. Updates can load N again. If this happens again, the help page ... says what to do', and docs/when-something-goes-wrong.md:301-303 names the button 'Keep TGOS ...', which puts N on the list.

### UP-13 When no version passes the start check, the same failed update is loaded again and costs six starts each time

medium, rare, shown by a run, 0.1.10 has it

- **When:** The start check fails for a reason of the PC, in every version (rpm-ostree does not answer, a check of the person's own, a damaged file). Update N is loaded, the PC goes back and comes to rest in A. The next daily update, or the advised `ujust update`, loads N again.
- **What happens:** On a PC whose check fails in every version, the update that was just left is not on the list, so the next daily update or `ujust update` loads it again. The next restart then runs it four times and the older version twice (five restarts by itself) before the PC rests again; it can be used in between, nothing is lost, and a different version that works ends it.
- **Smallest repair:** In `offered` and `after`, treat the version named in tgos_left with `ended:` (an update's, not `running:`) like an entry of the list while the running version has not passed its check. In check_failed(), advise `ujust update` only when another version than that one is offered.
- **Test:** UNIT: softboot PC with N, A and O 'fails', shut_down('N') twice; the second round must not start N, and a new version M must still be tried. v0.1.10 has the same loop, but not the notice with that advice.
- **Seen in:** A copy of tests/softboot.py, first with the dev program and then with v0.1.10's: A works once, then N, A and O all fail the check. Three rounds of shut_down('N') each gave `starts: ['N', 'N', 'N', 'N', 'O', 'O']` with `listed []`; on dev tgos_left was `ended:sha256:N` after each round. A different version M that works then started at once (`M healthy`). With the unit tests' stand-in, `offered bootc` for the same N gave `offered rc 0 list []`, and N was loaded. Only `record` writes the list after a failed check, and greenboot runs it only after a passed one. `arm` counts a loaded update on purpose when the check has failed for good (D-176; docs/install-and-recovery.md:658 'the next update is tried as usual'), but it does not see that it is the same version again. The advice `run ujust update` is in check_failed() and in docs/when-something-goes-wrong.md:311. KI-227 does not name this repeat.

### UP-14 A new GRUB replaces the old one before the new version has passed its start-up check, and no copy is kept

medium, rare, shown by a run, 0.1.10 has it

- **When:** An update brings a new GRUB (0.1.10 did). Its first start reaches multi-user.target. The new GRUB does not work on this firmware, or the version then fails its check.
- **What happens:** At the first start of a version with a newer GRUB, bootloader-update.service writes it to the EFI partition without waiting for greenboot's check, and also when that check fails; bootupd then deletes the old folder. If that GRUB did not start on some firmware, neither version could be reached and only the USB stick would help; no such GRUB is known.
- **Smallest repair:** Add After= and Requisite=greenboot-success.target to 30-tgos-update.conf, as tgos-count-after-check.service has, so a version that fails its check leaves the boot loader alone. For a GRUB that does not start, keep the old folder under another name and describe in the guide how to put it back from the stick.
- **Test:** UNIT: read the order from the unit files with the base's systemd. VM: an update with another grubx64.efi and a failing check; the EFI partition must be unchanged after the way back.
- **Seen in:** Real PC, first start of 0.1.10: evidence/M5/0.1.10/real-pc/start-1/boot-loader.txt has 'Previous EFI: grub2-1:2.12-83' / 'Updated EFI: grub2-1:2.12-84' at 13.186 s, and greenboot.txt starts the check at 20.520 s. Ran the base's systemd 262.2 with TGOS's unit files: bootloader-update.service has 'After=-.mount basic.target systemd-journald.socket sysinit.target system.slice', nothing of greenboot; with a stub check that takes 3 s and fails, 'boot loader written at 2282.43, the check failed at 2285.43'. Deletion of the old folder: evidence/boot-loaders/e472/bootupd-0.3.2-source/filetree.rs, 'finally remove the temp dir' after the exchange. The guide says only that a way back never replaces GRUB by an older one (install-and-recovery.md:762). Limits of the claim: the order alone does not protect against a GRUB that does not start, since the first start still uses the old one; the same GRUB is in the installer and in the release tests.

### UP-15 A missing, empty or doubled signature-store file, or a slip in another file of that folder, stops all updates, and TGOS neither repairs nor names it

medium, rare, shown by a run, 0.1.10 has it

- **When:** /etc/containers/registries.d/tgos.yaml is missing or empty, a second file names the same namespace (a copy such as tgos-old.yaml), or any file in that folder has a YAML slip.
- **What happens:** With /etc/containers/registries.d/tgos.yaml missing or empty every update is refused as unsigned; with a doubled entry or a YAML slip in any .yaml file there the container tools read no image. tgos-update-rule logs 'updates are accepted only with TGOS's signature' and exits 0 at each start, and the advice given (restart, or `ujust update`) does not repair it.
- **Smallest repair:** Let tgos-update-rule treat tgos.yaml like the key files: put it back from /usr/etc when it is missing or different. For a doubled entry or a slip, name the file from skopeo's own words in the journal and in a TROUBLE text of its own.
- **Test:** UNIT with the base's skopeo: missing, empty, doubled, slip; each must be repaired or named. VM once: remove the file, restart, load a signed update.
- **Seen in:** The base's skopeo 1.25.1 against a local registry with a signed test image. Right file: exit 0. Missing or empty: 'Source image rejected: A signature was required, but no signature exists'. Copy tgos-old.yaml: '"docker" namespace ... defined both in'. Slip in other.yaml: 'mapping values are not allowed in this context'. The real tgos-update-rule in the missing, doubled and slip states: '<6>updates are accepted only with TGOS's signature', exit 0; for comparison an emptied policy.json was repaired. judged() gives 'signature' for missing and empty, 'failed' for doubled and slip. image/files/usr/libexec/tgos/tgos-update-rule never names registries.d; the file is written only by image/build/update-source.py:149-151. Overdrawn in the claim: nothing unsigned is accepted, a copy with another ending (.bak) does no harm, the person is told (uupd's critical notice at each failed run, TGOS's notice after 14 days), and only root can change the folder. For v0.1.10 the program was read, not run: it does not name registries.d either and has the same log line (224).

### UP-16 A default rule that accepts everything in policy.json ends all updates, and TGOS neither repairs it nor names the cause

medium, rare, shown by a run, 0.1.10 has it

- **When:** The default rule in /etc/containers/policy.json is set to insecureAcceptAnything (`podman image trust set -t accept default`, or an edit). TGOS's own rule stays right.
- **What happens:** With `default` set to insecureAcceptAnything, tgos-update-rule finds TGOS's own rule right, says so in the journal and changes nothing, while bootc refuses every update. The page Updates says only 'The last update didn't work ... To see why, run `ujust update`', and a notice says the same after two weeks.
- **Smallest repair:** In tgos-update-rule, put the default of the image's own copy back when the default accepts everything, keep all other rules and log it. Add 'specifies a default of' to the reason `policy` in GAVE_UP, whose advice (restart, then `ujust update`) then fits.
- **Test:** UNIT: a policy with that default must get [{"type":"reject"}] again and keep a rule of the person's own; judged() with bootc's sentence must give `policy`. Then the base's `bootc internals ostree-ext container image pull` without network must reach the connection error.
- **Seen in:** Ran the base's bootc 1.17.1 and tgos-update-rule in a private overlay of /srv/base/root without network. Right file: the pull gets as far as 'pinging container registry ghcr.io ... network is unreachable'. After setting the default: tgos-update-rule prints 'updates are accepted only with TGOS's signature', exit 0, the default stays, and the pull ends with 'error: Preparing import: Fetching manifest: containers-policy.json specifies a default of `insecureAcceptAnything`; refusing usage'. The code asks only whether a default exists (tgos-update-rule:163). judged() with that text gives 'failed' (tgos-failed-updates:242; GAVE_UP at 246 knows only 'invalid policy in'). Correction: TGOS does not report that all is well. uupd shows the critical notice 'Some System Updates Failed' after each failed run (cmd/update.go:418 of 1.5.10), the page and the notice after 14 days say that updates don't work, and `ujust update` shows bootc's words, which name the file. No unsigned TGOS image is accepted: TGOS's own rule stays. v0.1.10's tgos-update-rule, run on the same file: exit 0, default unchanged. D-388 covers damaged files only.

### UP-20 A kernel parameter that waits for the restart is lost without a word when the daily update loads a new version first

medium, rare, shown by a run, 0.1.10 has it

- **When:** A PC without added packages. `rpm-ostree kargs --append=...`, a ujust recipe or `ujust tgos-restore-parameters` is run, and the PC is not restarted. The daily update then finds a new version.
- **What happens:** On a PC without added packages a parameter was set (also by `ujust tgos-restore-parameters`) and the PC was not restarted; if the daily update finds a new version before the restart, bootc builds it from the running version's parameters and replaces the waiting change. Nothing says so, not even the journal; after the restart `tgos status` still names a missing protection parameter, so no protection is wrongly shown as on.
- **Smallest repair:** In after_locked(), where a new unlisted version was loaded and before's note has the kind 'change' on the bootc path, write replaced()'s words to the journal and a note for the login; better, compare the waiting entry's options with the running one's and append the difference to the loaded version with `rpm-ostree kargs`.
- **Test:** UNIT: a loaded copy of the running version, `before`, the update to an unlisted version, `after`: a line that names the lost change must come. VM: `rpm-ostree kargs --append=x=1`, a newer version in the registry, uupd.service, restart, read /proc/cmdline.
- **Seen in:** Ran `before`, the update and `after` with the stand-in of tests/test_failed_updates.py: the running 0.1.10 with a kernel parameter loaded, the update brings an unlisted 0.1.11: 'loaded now: ...0.1.11 True | journal lines of before/after: []', although before's note holds {'kind': 'change'}. The same with v0.1.10. The return without a word is tgos-failed-updates:1201-1206; replaced() is said only for a listed or older version (KI-92, KI-351). That the parameter is lost was read, not run: bootc v1.17.1 crates/lib/src/bootc_kargs.rs get_kargs() starts from the merge deployment's options (its comment: 'This starts from the booted karg'), and tgos-update-kargs adds only what differs between two kargs.d. The recipe tgos-updates guards against the same loss (60-custom.just:254-259, 'would be replaced by the switch without a trace'). No record names the case of an unlisted version.

### UP-21 A PC that is switched off hard after every session never gets its loaded update, and TGOS does not say why

medium, rare, shown by a run, 0.1.10 has it

- **When:** A power strip, the held power button, or a shutdown that hangs, every evening: ostree never gets to write the loaded update at an orderly shutdown.
- **What happens:** The loaded update is written into the boot menu only at an orderly shutdown, so it is lost at each hard power-off and loaded again the next day, and TGOS notes every run as one that worked. The person is told to restart, but never that switching off hard is what loses the update.
- **Smallest repair:** Let `after` note the digest that it leaves loaded, with the boot id. When a later `record` runs in the old version and the noted one is not in the boot menu for the third time, tell the person to choose Restart in the menu once.
- **Test:** UNIT: 30 days of record, before, update, after with the loaded version lost each time; a notice must come, and none after one orderly restart. VM: load an update and cut the power three times.
- **Seen in:** A test in a copy of the repository with the `days` stand-in of tests/test_failed_updates.py: 60 days, each with the loaded version lost, then record, before, a run that loads 0.1.10, and after. Output: `notices of 60 starts: {'none': 60}`, tries `'why': ''`. `status` said `Loaded for the next start: TGOS 0.1.10. A restart starts it.` and `last run ended ..., successfully`. ostree writes a loaded version only in ExecStop= of ostree-finalize-staged.service, and not_written() looks only at a failed ostree-boot-complete.service. Corrections: the dashboard does say `It starts after the next normal restart or shutdown.` (src/tgos/dashboard/updates.py:121). By uupd 1.5.10's source, which was read and not run for this, 'System Update Ready | Restart your computer ...' comes on each day that loads the version anew (60-tgos-update-ready.conf, dev only), and once the running version is 90 days old it warns 'There hasn't been an update in over a month. Consider rebooting' (after a month in 0.1.10). That gigabytes are downloaded again each day was not shown.

### UP-27 When a replaced base package blocks updates, the advice names a command that does not fit

medium, rare, shown by a run, new since 0.1.10

- **When:** `rpm-ostree override replace` was used (mesa or a kernel from another place), and a later base does not fit it.
- **What happens:** A person replaced a base package with `rpm-ostree override replace`, and a later version does not fit it, so every update stops at the dependency check. TGOS says that an added package is at fault and to uninstall it, which rpm-ostree refuses for a replaced package; the right command, `rpm-ostree override reset NAME`, is named nowhere.
- **Smallest repair:** When the running version has replaced or removed base packages, name them in the message and give `sudo rpm-ostree override reset NAME`. Add the same line to the table in when-something-goes-wrong.md.
- **Test:** UNIT: the message for 'depsolve' with a running version that has requested-base-local-replacements. VM: replace a package by an older one that the next version conflicts with, then follow the advice.
- **Seen in:** Ran judged() of tgos-failed-updates with 'error: Could not depsolve transaction; 1 problem detected ...' -> 'package', no 'tries again', with the advice '`rpm-ostree status` lists what you added (LayeredPackages). Remove it with `sudo rpm-ostree uninstall NAME`' (lines 238-239, 247). The base's rpm-ostree library has the texts "is not currently requested" and 'Use "rpm-ostree override reset" to undo overrides'; the uninstall itself was not run here. No document names `override reset` (grep over the docs and the named records: nothing). The program already reads replaced packages (own_changes, line 851), but not for this advice. docs/when-something-goes-wrong.md has the same advice in its table. v0.1.10 has no such advice at all.

### UP-30 A PC used less often than every ten days is never told by TGOS that its updates do not come

medium, rare, shown by a run, 0.1.10 has it

- **When:** The PC is used every 11 days or less often (every second weekend, for example), and every update fails.
- **What happens:** With more than 10 days between two runs the count of days begins anew each time, so the notice after 14 days never comes. When a part of the update fails, uupd's own 'Some System Updates Failed' still appears at every run; when uupd refuses to run (metered, offline, battery, busy) or the server offers only an old version, there is no message at all.
- **Smallest repair:** Keep 'since' over a pause and also count the runs in a row that did not work; tell when 14 days and at least three such runs have passed. A clock that jumped back still begins anew.
- **Test:** UNIT: runs 14 days apart that all fail: a notice from the third one on; a single pause of 60 days between two failures still gives none.
- **Seen in:** Ran 280 simulated days of refused updates: 'step 10: notices 26 of 28 starts', 'step 11: notices 0 of 25', 'step 12: notices 0 of 23', 'step 14: notices 0 of 20', each with 'since' equal to 'last'. Code: tgos-failed-updates:737 and AWAY = 10 at line 224. D-387 item 2 and the test test_a_pc_that_was_off_or_had_a_wrong_clock_begins_anew mean one long pause, not a repeated one. Correction by reading: uupd cmd/update.go:418 tells every failed part; its month warning (line 312) comes after the hardware check (line 222), so a refused run never reaches it, also after 90 days. v0.1.10 has no such notice for any PC.

### UP-34 The first TGOS start after the change from Bazzite is not counted, so a TGOS that hangs there starts again at every restart

medium, rare, shown by a run, 0.1.10 has it

- **When:** Own case. A Bazzite PC is changed with tools/switch-from-bazzite.py and restarted. TGOS hangs before greenboot's check on this hardware.
- **What happens:** Bazzite has no program that starts the count at the shutdown, and tools/switch-from-bazzite.py sets none. If TGOS stops before greenboot's check on that PC, every restart starts it again although Bazzite is the second line of the boot menu, and the tool does not mention that line.
- **Smallest repair:** First add to the tool's last lines: if TGOS does not start, choose the second line in the boot menu, which is Bazzite. Then let the tool write boot_counter=4 and boot_success=0 into GRUB's environment after a successful switch, if grub.cfg has greenboot's part.
- **Test:** UNIT: softboot with a first version that has no TGOS program, N `dies`, with and without the count. VM: stock Bazzite, the switch, a TGOS image that stops in the initrd; the fifth start must be Bazzite.
- **Seen in:** Ran softboot with A as stock Bazzite, without TGOS's program: after shut_down('N') the environment has greenboot's trigger and fallback=1 but no boot_counter, and ten starts in a row gave `('dies', 'N')`. With boot_counter=4 and boot_success=0 set before the restart: four dead starts, then `('healthy', 'A')`, menu ['A','N']. A TGOS that reaches greenboot's check and fails it does go back to A without this, and so does one whose kernel GRUB cannot load (both run). The tool contains neither `greenboot` nor `boot_counter` nor `boot menu` (grep: no hit), and neither does the tool in v0.1.10. KI-10 describes this hang for updates that an older TGOS loads and names the boot menu as the way out, but not the change from Bazzite. D-176 (docs/decisions.md:5437) says that the first start after an installation has nothing to go back to, which is not so here.

### UP-36 With GRUB's 'remember my last choice' set, a PC whose last start was the older (or the only) line does not come to its updates

medium, rare, shown by a run, 0.1.10 has it

- **When:** GRUB_DEFAULT=saved and GRUB_SAVEDEFAULT=true in /etc/default/grub, then `ujust regenerate-grub`, then an update, or the older line chosen once.
- **What happens:** A person wrote GRUB_DEFAULT=saved and GRUB_SAVEDEFAULT=true into /etc/default/grub and ran `ujust regenerate-grub`; once the lowest line was started, GRUB starts that place again after every update, so with one start a day the older version runs and the daily update loads the new one again and again. Each login says that the update couldn't start; two restarts in a row without a daily update in between do start it.
- **Smallest repair:** At the shutdown, or in `unfinalized`, remove saved_entry from GRUB's environment when it names an ostree-N entry (another system's name stays), so that the first line starts; name the setting in the notice 'not_started' when saved_entry is such a name.
- **Test:** UNIT: softboot with a saved name as above: after the older line was chosen once, the next update must run. VM: both settings, `ujust regenerate-grub`, choose the older line once, then two updates.
- **Seen in:** Extended tests/softboot.py with GRUB's saved entry (names ostree-2, ostree-1 by place) and the real tgos-failed-updates. Older line chosen once: 'ran O healthy told not_started, saved ostree-1, daily update loads A' on every following day, then the same with N. Fresh installation with one version: the first update never runs, the same each day. Refuted parts: with two versions and ordinary starts the saved name is ostree-2, and updates N and M start normally; and when the PC is restarted twice without a daily update in between, N does start (saved ostree-1 is N then). Read: Fedora's blscfg.c adds 'savedefault' when save_default=true and names entries by file name; /srv/base/root/etc/grub.d/00_header:45 and 124, 10_linux:305. The base's 00_header run with both settings gives `set default="${saved_entry}"`. The real GRUB was not started with it. The files of v0.1.10 give the same result.

### UP-46 After a daily run at a wrong date in the future, a PC that is off at 04:00 gets no daily update, and nothing says so

medium, rare, shown by a run, 0.1.10 has it

- **When:** The timer's stamp lies in the future (the clock was once years ahead) and the PC is always off at 04:00. Or greenboot's check never ends, and the updater waits behind it.
- **What happens:** systemd ignores the timer's stamp from the future, plans only the next 04:00, and leaves the stamp as it is, so a PC that is off at that hour never runs the update until it is once on or asleep then. TGOS's notice stays silent and the page says 'on, next run ...; no run since the PC started'.
- **Smallest repair:** At a healthy start, set a stamp of uupd.timer that lies in the future to an old date before the timer starts. Also let `record` compare the last run in update-tries.json with today and tell when the daily update is on and none has run for 14 days of use.
- **Test:** UNIT with the image's systemd: a stamp of 2035 must lead to a run at the next start. VM: the same with a restart at noon.
- **Seen in:** Ran the base's systemd 262.2 with uupd.timer and a stamp of 2035: three starts gave 'runs=0 next=Fri 2026-12-25 04:00:00 UTC stamp=2035-01-01' and 'Not using persistent file timestamp ... as it is in the future'; a stamp of two days ago ran at once. Ran tgos-failed-updates: `record` 60 and 200 days after the last run said 'none', also after a failed last run (line 748), and `status` said 'Daily update: on, next run ...; no run since the PC started.' (line 2116). Partly known: the VM case wrong_clocks (lab/edge-cases.py:727-750, evidence/update-recovery-edges/out/vm/wrong-clocks.txt:20) shows the same line and checks only that the next run is due within two days, not a PC that is off then. The second trigger is overdrawn: a check that never ends leaves the count of starts running, and after four starts GRUB goes to the version before (D-112, D-176; read).

### UP-48 An SELinux module of the person's own that no longer fits the new base keeps every update out of the boot menu

medium, rare, shown by a run, 0.1.10 has it

- **When:** The person installed an own SELinux module (`semodule -X 300 -i`, as Bazzite's help page shows). A later base's policy lacks a type that the module names.
- **What happens:** At the shutdown ostree rebuilds the SELinux policy of the loaded version; when a module of the person's own names a type that is gone, this fails and the PC keeps its version. The daily update loads it again each day, and TGOS tells it at the next start in ostree's words, without a step that would help.
- **Smallest repair:** In could_not_be_written() and in the notice, recognise 'Finalizing SELinux policy' and say: `sudo semodule -lfull` lists the modules; remove your own with `sudo semodule -X 300 -r NAME`, then run `ujust update` and restart. Add one row to the help page.
- **Test:** UNIT: not_written() with ostree's line must give the new words. VM: install a module that names a type which only a test build has, update to a build without it, restart, read the notice, remove the module, and the next update must start.
- **Seen in:** Ran the base's semodule in a private overlay, with a module at priority 300 that names a missing type: 'Failed to resolve typeattributeset statement at /etc/selinux/targeted/tmp/modules/300/mine/cil:1', 'semodule:  Failed!', 'refresh: exit 1'. ostree 2026.4 runs that very command while it writes the version (ostree-sysroot-deploy.c:3426, called at 3518) and returns its error; the base's libostree has 'Finalizing SELinux policy'. Ran not_written() and could_not_be_written() with a line put together from ostree's source: 'The last update couldn't be installed: Finalizing deployment: Finalizing SELinux policy: failed to run semodule: Child process exited with code 1. This PC stays on its version until that works. To try again now, run `ujust update` in Konsole, then restart the PC.' That advice cannot work. The help page (docs/when-something-goes-wrong.md:306-308) knows only a full disk or /boot. Milder than claimed: the person is told and SELinux is named. D-090 says that whether a local module survives an update was not looked at. A module made by Bazzite's recipe names common types that hardly go away, so it is rare. A whole shutdown was not run. v0.1.10 reads the same line (NOT_WRITTEN, not_written).

### UP-51 When the update address is closed or gone, TGOS says that it tries again by itself

medium, rare, shown by a run, new since 0.1.10

- **When:** ghcr.io answers 401, 403 or 404 for TGOS's address: the package became private, the account was renamed or blocked, the tag was deleted.
- **What happens:** The registry answers 401, 403 or 404 for TGOS's address because the package is private, renamed, blocked or deleted. The page says that the last update did not work and that TGOS tries again, and after two weeks a weekly notice says the same; that waiting does not help is said nowhere, the person sees only the registry's words when running `ujust update`.
- **Smallest repair:** Add a reason for 'unauthorized', 'denied', '403 (Forbidden)', 'manifest unknown' and 'name unknown' that does not promise another try and leads to the project's page. Because a registry can give such an answer for a short time, use it only after several days in a row.
- **Test:** UNIT: judged() with the four lines of skopeo above. A local registry that answers 401, 403 and 404 with the image's own bootc and skopeo gives the exact lines.
- **Seen in:** Ran the real skopeo (1.13.3 of this machine, not the base's) against a small local registry and gave its lines to judged(): 401 'unable to retrieve auth token: invalid username/password: unauthorized', 403 'Requesting bearer token: invalid status code from registry 403 (Forbidden)', 404 'manifest unknown' and 'name unknown', each -> 'failed', tries again: True (line 242: 'The last update didn't work.' ... 'To see why, run `ujust update` in Konsole'). tgos-ask-first-* lets the update go on when the question fails, so bootc or rpm-ostree gives the same kind of error. release-criteria-0.9 9.14 covers only the way to Bazzite when the server is gone; docs/install-and-recovery.md:1003 explains 'unauthorized' only for `hold`. v0.1.10 has no reasons at all, only that the last run ended with an error.

### UP-26 After `back`, a player who starts the newer version again and wants to keep it is not told how

low, now and then, shown by a run, 0.1.10 has it

- **When:** `ujust tgos-updates back` was run in NEW. Later NEW is chosen in the boot menu and wanted after all.
- **What happens:** With the newer version running from the boot menu and the older one first, the status, the page and `back` say only that the older version starts next and that this is done already. `ujust tgos-updates` changes nothing then, and `hold` keeps the newer version but stops updates.
- **Smallest repair:** When the running version is the newer one, is on the list with by=user and is not the next start, let `status`, the page and `back` name `sudo /usr/libexec/tgos/tgos-failed-updates put-first`, or offer it as a button `Keep this version`. The next healthy start then takes the version off the list by itself.
- **Test:** UNIT: menu [OLD, NEW booted] with NEW listed by=user: facts(), the page and back() must name the way to keep NEW; after put-first and a start the list is empty.
- **Seen in:** Ran softboot with back, then start(choice=1). show_status(): `The next start runs TGOS 0.1.8, not the version that runs now` with no command that changes it. back(): `Already done: ... starts next, and updates do not load ... again. Restart the computer now.` Page: `done | Done already: 0.1.8 starts next, and updates skip 0.1.9`. The next restart ran A. The recipe was read, not run: with both entries at one address and no hold it goes on to `bootc switch` to the same address and prints `Nothing had to be loaded` (60-custom.just:232, 303). A way exists in the version being built: `tgos-failed-updates put-first` made the menu ['N','A'], the next start ran N healthy, and N came off the skip list (run). Only the text for an added kernel parameter names it (docs/when-something-goes-wrong.md:58-60). v0.1.10 has the same texts and has no `put-first` command.

### UP-29 The help page and the guide that several messages name can be opened only with internet

low, now and then, read in the code, 0.1.10 has it

- **When:** The network does not work: an update broke it, a Wi-Fi driver is missing, or there is no internet at all.
- **What happens:** Without a network the link on the page Updates leads nowhere, because neither document is in the image. Going back to the version before still works from the page itself, and the help page can be read on a phone, but its address is not written out in the messages.
- **Smallest repair:** Install both documents as local HTML under /usr/share/doc/tgos and open the local copy, or fall back to it when there is no network. Write the address of the online page in words beside the link.
- **Test:** UNIT: a check in build.sh or a test that the image holds both pages and that the link leads to them. VM: network off, press the link.
- **Seen in:** src/tgos/dashboard/updates.py:27-28: HELP_URL is a github.com address, and src/tgos/dashboard/app.py:968 opens it with a Gtk.LinkButton. image/Containerfile:25-28 copies only image, src, data and packaging, so docs/ is not even in the build; image/build/build.sh:78 installs image/README.md alone. Texts that send the person to that page or the guide: notice.py:176, 189 and 194, tgos-failed-updates:236-241 and 2181, tgos-disk-health:427 and 461. Not every message does: most TROUBLE texts name the step themselves, and the page Updates shows the way back, its button and the boot menu steps (NOT_STARTING) without a network. v0.1.10 has the same link (its app.py:647, updates.py) and installs only the README (its build.sh:76). No existing record was found.

### UP-55 Bazzite's button to hide the boot menu has no effect, and a menu time of 1 second becomes 5; the other times work

low, now and then, shown by a run, 0.1.10 has it

- **When:** `ujust configure-grub hide` or `ujust grub-timeout 1-second`, or the buttons for them in the Portal.
- **What happens:** `ujust configure-grub hide` only writes menu_auto_hide, which the fixed boot menu never reads; a menu written by grub2-mkconfig reads it, but hides only with boot_success=1, and TGOS sets that to 0 while it counts the next starts. `ujust grub-timeout 1-second` says 'set to 1 seconds', and TGOS's block in the boot menu makes it 5.
- **Smallest repair:** Take the choices 'hide', 'unhide' and '1 second' out of the Portal, and say in the guide that TGOS always shows the menu for five seconds or longer, because it is the way back.
- **Test:** UNIT: evidence/fixes/grub-mkconfig/menus.sh with GRUB_TIMEOUT=1 and the evaluated time. VM: both buttons, two starts each, with a picture of the menu.
- **Seen in:** The base's recipe and grub2-mkconfig in an overlay (stand-ins for grub2-probe, sudo and the question), then the parts of the menu that set the time read by bash with TGOS's block after them: 'instant -> timeout=0', '1-second -> timeout=5', '3-seconds -> timeout=3', '10-seconds -> timeout=10'; menu_auto_hide=2 with boot_success 0 -> 'style=menu', with 1 -> 'style=hidden'. No file under /srv/base/root/usr/lib/bootupd/grub2-static names menu_auto_hide. src/tgos/bootentries.py:653-658; count_next writes boot_success=0 (tgos-failed-updates:1785-1840; seen in softboot's environment after a healthy start). 'Change nothing' is overdrawn: every time but 1 second takes effect. The menu stays visible on purpose, as the way out (bootentries.py:49-52). The configure-grub recipe itself was read, not run to its end (grub2-editenv cannot work in the overlay), and no real GRUB ran. v0.1.10 has the same block. KI-185 is about the verdict, not about this.

### UP-18 The check before publishing uses each older version's keys, but only the newest base's skopeo

low, rare, shown by a run, 0.1.10 has it

- **When:** A later base's skopeo or cosign writes sigstore bundles, or new kinds of layers or manifests. The publishing workflow takes its tools from the newest base.
- **What happens:** If a later base's skopeo signed in a format that older PCs do not read, or its podman wrote layers they cannot read, the publishing jobs would accept the image and older PCs would refuse it. Those PCs would keep their version until a signature or an image in the old format is published, so it can be repaired from the publishing side.
- **Smallest repair:** Correct the sentence in docs/update-keys.md: the check uses the keys of every version and the newest programs. In sign-in-container.sh and dev-in-container.sh, stop when the tag sha256-HEX.sig is missing or has no layer of type application/vnd.dev.cosign.simplesigning.v1+json, or when the image's layers are of a type outside a short known list.
- **Test:** UNIT: a local registry with a bundle-only signature and with an unknown layer type; the new check must refuse both.
- **Seen in:** Ran the base's skopeo 1.25.1 against a small local registry with an image that has only a sigstore bundle: `bundle -> 1 Error: Source image rejected: A signature was required, but no signature exists`. The tools are the pinned base being built (.github/scripts/common.sh:7), and `accepts` changes only the keys (registry.sh:9-14). docs/update-keys.md:123 says `judges them as a PC of every version would`, which is more than the check does. Against the claim: tested versions are signed by hand, and attach.py writes the old format itself (attach.py:19, 56, 62). The release run updates a VM from the previous version with that version's own programs (lab/release-test.sh:69-85), and the lab case `published-VERSION` repeats it from GitHub after `stable` has moved. `No update can repair that` is wrong: the signature lies beside the image and can be added in the old format. No skopeo that writes only bundles was shown to be in use. The scripts of v0.1.10 take their tools the same way (common.sh:7 there); docs/update-keys.md is newer than v0.1.10.

### UP-19 The build does not stop when a later base switches on a second updater

low, rare, read in the code, 0.1.10 has it

- **When:** A later base enables bootc-fetch-apply-updates.timer (Fedora's documentation: on by default in its bootc images) or rpm-ostreed-automatic.timer. Both are in today's base and off.
- **What happens:** Today both other updaters are off in the base, so no PC has this. If a later Bazzite switched one on, the build would pass, and only a printed line in the comparison of the bases would show it; bootc's own unit would then restart PCs after each update that it loads.
- **Smallest repair:** In build.sh, stop when bootc-fetch-apply-updates.timer or rpm-ostreed-automatic.timer is enabled in the image (one `systemctl --root=/ is-enabled` line for each).
- **Test:** UNIT: run that build check on a folder with the timer's link in timers.target.wants: it must stop, and pass without the link.
- **Seen in:** /srv/base/root: both timers exist, and neither is in etc/systemd/system/timers.target.wants or usr/lib/systemd/system/timers.target.wants (only uupd.timer is), nor named in a preset. bootc-fetch-apply-updates.service: 'ExecStart=/usr/bin/bootc upgrade --apply --quiet'; the timer: OnBootSec=1h, OnUnitInactiveSec=8h, RandomizedDelaySec=2h. image/build/build.sh:92-95 only adds the ostree setting to that service, no line checks the timers, and v0.1.10's build.sh names neither unit. What exists already: lab/compare-bases/compare.sh section 6b prints 'timers switched on' for the old and the new base, but docs/build-and-test.md does not list it among the findings that a person must read.

### UP-28 When an added package makes an update fail its start, the update itself is skipped too

low, rare, shown by a run, 0.1.10 has it

- **When:** Update N is loaded, and in the same session a package is added with `rpm-ostree install`. The start check then fails because of the package, and the PC goes back to A.
- **What happens:** A package was put on a loaded update N and N's start failed; the PC goes back to A, tells the person that N did not pass and that the package is gone, and skips N's image until a newer version comes, although N was never tried without the package. The PC works on with A, the next version comes as usual, and the command for another try is in the journal and in `ujust tgos-updates status`.
- **Smallest repair:** When own_changes(N, running) is not empty, write that into the list's entry and let the notice and the page say that the package may be the cause and how to load N again without it. An automatic second try costs up to four more failed starts and needs a decision.
- **Test:** UNIT: `record` with requested-packages only on the entry that was left: the entry and the notice must name both possible causes; with the same package on the running version too, nothing changes.
- **Seen in:** Ran `record` with the stand-in: running 0.1.10, left 0.1.11 with requested-packages ['foo'], greenboot's FALLBACK line. 0.1.11's digest goes under 'entries' of failed-updates.json with no word of the package; the notice is ('went_back', lost='package foo'); the journal says 'package foo: added on this PC ... so it went with the version that was left' and 'Updates will not load it again ... To try it once more: sudo bootc upgrade'. v0.1.10 lists it too and does not name the package. Code: tgos-failed-updates:415-490; the exception for a second entry of the same image (`twins`, D-158) does not apply, because N alone is not on the PC. KI-416 covers the lost package and the message, not the skipped image.

### UP-31 `ujust update`, which TGOS names to see why an update failed, always reports success, and for some causes prints nothing

low, rare, shown by a run, new since 0.1.10

- **When:** `ujust update` is run as advised, and uupd reports the cause in its field `error`, for example after a slip in /etc/uupd/config.json.
- **What happens:** Bazzite's recipe sends uupd's lines through jq without pipefail, so it ends with 0 also when the updater failed. The usual reasons (what bootc or rpm-ostree print) are shown; a cause that stands only in uupd's fields `msg` or `error`, such as a slip in /etc/uupd/config.json, becomes an empty line.
- **Smallest repair:** For the reason 'failed' name a command that shows uupd's own words, for example `journalctl -u uupd-manual.service -n 20 -o cat`, or replace the recipe with one that also prints `msg` and `error` and keeps the exit code.
- **Test:** UNIT: the recipe with the real uupd and a slip in config.json, and with a bootc that fails: the text must hold the reason and the exit code must not be 0.
- **Seen in:** The base's just and 10-update.just with the real uupd behind a stand-in for /usr/libexec/uupd-update. Slip in config.json: 'updater exit 1, ujust update exit 0; lines it printed, non-empty: 0', while uupd wrote 'failed to init config ... invalid character'. bootc refuses a signature: updater exit 1, recipe exit 0, but 'error: ... A signature was required, but no signature exists' is printed, followed by empty lines. All works: 'Updates Completed Successfully' is dropped too. Recipe: /srv/base/root/usr/share/ublue-os/just/10-update.just, last line. The advice stands in image/files/usr/libexec/tgos/tgos-failed-updates:242 and docs/when-something-goes-wrong.md:328. The wrong exit code comes with every failure; a missing reason only with rare causes. The recipe is Bazzite's; v0.1.10 named the journal instead.

### UP-35 An automatic updater that a person switched on ignores TGOS's list of skipped versions

low, rare, shown by a run, 0.1.10 has it

- **When:** bootc-fetch-apply-updates.timer or rpm-ostreed-automatic.timer (AutomaticUpdatePolicy=stage, an old habit from Fedora or Bazzite kept in /etc) is switched on. A version is on the skip list, or the server names an older one.
- **What happens:** Somebody has switched on bootc's or rpm-ostree's own timer, or kept it in /etc from an earlier system. It loads a version again that failed here, the PC goes through four failed starts and back each time, although the notice says that updates skip that version; bootc's unit also restarts the PC when it has loaded something.
- **Smallest repair:** Give both units the `before` and `after` steps of uupd, and let the page Updates name each other updater that is on, with the command that turns it off.
- **Test:** UNIT: every unit that can load a version has the drop-in, and daily() with rpm-ostreed-automatic.timer on names it. VM: switch the timer on and offer a listed version.
- **Seen in:** Ran `offered`, `before` and `after` of tgos-failed-updates with the listed version already loaded by another updater: offered -> 0, after -> 0, journal 'version ...0.1.10 ... failed its start-up health check ... but it was loaded before this update (by hand?): it stays' (line 1210), still loaded. softboot with the listed version loaded again: in each of three rounds four starts that die, then back. daily() with uupd.timer off: 'Daily update: switched off (uupd.timer is disabled)'. UPDATERS (line 159) names bootc's unit, which only matters for `back`. Only uupd and uupd-manual have 20-tgos-failed-updates.conf; bootc-fetch-apply-updates has only 10-tgos-policy.conf, and rpm-ostreed-automatic has no drop-in. Both are off in the base (AutomaticUpdatePolicy=none); tools/switch-from-bazzite.py does not look for them. Not run: the restart by `bootc upgrade --apply`.

### UP-37 After a change to a system without greenboot, TGOS can start again by itself and make itself the default

low, rare, shown by a run, 0.1.10 has it

- **When:** `bootc switch` or a rebase to an image without greenboot (Fedora Kinoite, assumed), then four sessions shorter than two minutes.
- **What happens:** TGOS counts the first starts of whatever is loaded, and a system without greenboot never ends that count. After four sessions shorter than two minutes, also spread over weeks, GRUB starts the older entry; if that is still TGOS, TGOS makes itself the default and puts the other system on its list.
- **Smallest repair:** In `arm`, look for greenboot's program and its enabled unit in the loaded deployment. Without them, start no count and clear greenboot's trigger and any old count.
- **Test:** UNIT: softboot with a kind of version that never runs a check, short and long sessions mixed; it must stay the default. VM: switch to an image without greenboot and start it five times for under two minutes.
- **Seen in:** A copy of tests/softboot.py with a version K that never runs greenboot, using the dev program and then v0.1.10's, same result. After shut_down('K') GRUB's environment holds `boot_counter 4, greenboot_next_deployment_id K, tgos_counted K`. Four short sessions of K, then `T healthy menu ['T', 'K'] ... listed ['sha256:K'] ['count_ended']`. The four need not be in a row: Fedora's grub-boot-success only writes boot_success=1 and never clears boot_counter, so with long sessions in between K still ended after the fourth short one (start 13 ran TGOS). GRUB's rule is in 08_greenboot.cfg of the base; `arm` (tgos-failed-updates:1651-1700) does not look at what the loaded version contains. The documented way out, stock Bazzite (docs/install-and-recovery.md 7.1), is not affected: it ships and enables greenboot, which clears the count. That Fedora Kinoite has no greenboot was not checked.

### UP-38 A Fedora-based Linux installed later on the same disk takes TGOS's boot folder, and no document says how to repair it

low, rare, read in the code, 0.1.10 has it

- **When:** Fedora, Bazzite or Nobara is installed after TGOS and shares TGOS's EFI partition.
- **What happens:** The other installer writes its own boot files into EFI/fedora, so the firmware's entry for TGOS then starts the other Linux. TGOS and its files stay on the disk but no menu lists it; the PC itself does start.
- **Smallest repair:** Say in section 1 of the guide that a Fedora-based Linux must not be installed onto TGOS's disk later either, and add one row to the recovery table: how to recognise it, that the files are still there, and how to put TGOS's boot files back from the stick.
- **Test:** VM: install TGOS, then a second Fedora or Bazzite on the free space of the same disk, and look at EFI/fedora/bootuuid.cfg and the menu; then try the repair that the guide names.
- **Seen in:** docs/install-and-recovery.md:108-111 says that all of them use EFI/fedora and to give TGOS a disk of its own, but only for installing TGOS second; image/installer/shared-efi.ks:9 says of the same installation method 'The installation replaces the folder EFI/fedora' and guards only that direction. /srv/base/root/usr/lib/bootupd/grub2-static/grub-static-efi.cfg finds /boot only through the folder's bootuuid.cfg. No known issue or release criterion names the later installation. Overdrawn in the claim: the guide's row 'Nothing boots' does not fit, because the other Linux starts, and the row before it and when-something-goes-wrong.md:347-358 say how to save the files and warn that reinstalling erases. Not run: this machine has no FAT driver, and no second installer was tried.

### UP-39 An update that failed its check is not listed or told when the log of its last start is not on the disk

low, rare, shown by a run, 0.1.10 has it

- **When:** Update N fails four times and the PC goes back. The journal of the last start is not on the disk: less than 64 MB free (TGOS's own rule), or a volatile journal.
- **What happens:** After greenboot's way back both greenboot and TGOS look for 'Rollback successful' in the journal of the start before. If that journal was kept only in memory, the result is 'none', the version is not put on the list, and the next daily update can load it again.
- **Smallest repair:** Before greenboot restarts after its last failed check (ExecStopPost= of its unit runs then), write the version's name to tgos_left in GRUB's environment, so that the next start needs no journal.
- **Test:** UNIT: softboot with rolled_back=False after the way back: N must be listed and told. VM: the case of a failing update with Storage=volatile.
- **Seen in:** tests/softboot.py copied and run with the real tgos-failed-updates, N failing its check, rolled_back set to False after the way back: 'day 0 start 4 back', 'start 5 healthy runs A told [none] listed []', and the same on days 1 and 2; with the journal there: told ['went_back'], N listed. The same result with v0.1.10's program and its own softboot.py. The base's journalctl without a kept journal: 'No journal boot entry found for the specified boot (-1)', rc 1. Code: greenboot_went_back and went_back, image/files/usr/libexec/tgos/tgos-failed-updates:1415-1445. Overdrawn: the base sets Storage=persistent (usr/lib/systemd/journald.conf.d/10-persistent.conf), so a journal in memory needs a change by hand or less than 64 MB free; ostree loads no update with less than 3% free (tgos-keep-version:42), so on a full disk the update can come back only once there is room, and then its failure is noted (read, not run). A version that never reaches greenboot's check is not affected: GRUB's own count shows it.

### UP-41 When an update broke the network, the notice after two weeks advises `ujust update` and does not mention going back

low, rare, shown by a run, new since 0.1.10

- **When:** Update N passes its start check (the base's network checks are off), but the network card or the name lookup no longer works in N.
- **What happens:** The new version passes its check but has no working network. The first notice after the update names the way back, but the one two weeks later only says that the PC wasn't online and to run a command that cannot work; a click on it still opens the page with the button to go back.
- **Smallest repair:** When the reason is 'offline' or 'server' and no run has worked since the running version came, add one sentence to the notice: if the internet stopped working with this version, go back on the page Updates.
- **Test:** UNIT: 15 days 'network not online' from the first start of a new version: the text must name the way back. After one run that worked in that version it must not.
- **Seen in:** Unit run with the repository's module, a PC newly on 0.1.10 and every run 'network not online': day 1 kind 'updated'; days 16, 23, 30 and 37 kind 'no_updates' with "The last update didn't run, because this PC wasn't fully online. To try now, run `ujust update` in Konsole."
Mostly softened by what is there. The notice at the first start of the new version (src/tgos/dashboard/notice.py, kind 'updated') says: 'If something stopped working since then, open the Updates page ... It says whether this PC can go back, and lets you do it.' A click on the later notice opens the same page with its button to go back. docs/when-something-goes-wrong.md has 'A game (or something else) stopped working after an update' with the steps.

### UP-42 When Linux cannot write /boot but GRUB can, a healthy version is left after four good starts and the notice blames that version

low, rare, shown by a run, 0.1.10 has it

- **When:** A count was set. Then /boot becomes read-only for Linux (a fault in its file system), while GRUB can still write.
- **What happens:** The check passes at each start, but neither greenboot nor TGOS can clear the count. The fifth start is the older version, which then starts every time, and the notice says that the newer one didn't finish starting; no message names /boot.
- **Smallest repair:** In check_failed(), when the check passed but greenboot's unit failed, write a note that this PC cannot save to its boot partition (/boot), instead of returning without a word.
- **Test:** UNIT: softboot in which set, unset and rollback fail except in grub(): the first such start must leave a note that names /boot. VM: a /boot that cannot be mounted writable, six starts.
- **Seen in:** Ran softboot in which every write outside grub() fails. Update loaded: four starts of N with `unit failed after the check passed: Read-only file system`, counter 3 to 0, then `5 runs A | counter -1 | told ['count_ended'] | listed ['count']`, and A again at starts 6 and 7. Nothing loaded: the same with `start_count_ended` and nothing listed. greenboot's unit does fail at each of these starts (v0.16.7-main.rs, `with_boot_rw(|| set_boot_status(true))?`), but TGOS's check_failed() stays silent because `record` has run (its checked_now() test). It needs a fault that lasts over four starts; one that the file system check repairs at the next start does not lead here. The code of v0.1.10 gave the same output.

### UP-43 A wrong clock is told as an update server that cannot be reached

low, rare, shown by a run, new since 0.1.10

- **When:** The clock's battery is empty and time servers are blocked, or the clock was set wrong by hand.
- **What happens:** The PC's clock is far off and no time server answers, so the certificate of the update server is not valid for it. The page says that the server could not be reached and that TGOS tries again; when the clock starts at the same day each time, the notice about weeks without an update never comes.
- **Smallest repair:** Give 'certificate has expired or is not yet valid' its own reason that names the PC's date and says to set the clock. Count failed runs as well as days for the notice.
- **Test:** UNIT: judged() with that line, and 20 runs of tried() with a clock that does not move on must give a notice. VM: clock set to 2025 without a time server.
- **Seen in:** Ran judged() with 'x509: certificate has expired or is not yet valid' -> 'server', 'tries again by itself: True', 'the update server couldn't be reached'. Ran tried()/overdue() over 120 days: 15 notices with a right clock, 0 when each start has the same day (line 744: last - since must reach 14 days). Overdrawn: the page Updates shows the last trouble all the time, so it is not silent. The hotel case is mostly handled: uupd starts no update unless NetworkManager says full connectivity ('network not online', upstream checks_hardware.go:153-160), which judged() names 'offline', and the base has the connectivity check on; a foreign certificate was put under 'server' on purpose (tests/test_failed_updates.py:1529). That TGOS starts and updated in a VM with a clock in 2001 is recorded (release-criteria-0.9, 1.10), but not this message.

### UP-44 An update run that hangs has no time limit, and the page only says 'it runs now'

low, rare, read in the code, 0.1.10 has it

- **When:** A server or proxy that goes silent, or a flatpak, bootc or container step that hangs, on a PC that only sleeps.
- **What happens:** If a step of the daily update never ends on a PC that only sleeps, uupd.service stays active, the timer starts no other run, `back` refuses, and the page says 'it runs now' without since when. A restart ends it, and the older line in the boot menu works at any time.
- **Smallest repair:** TimeoutStartSec=6h in the drop-ins of uupd.service and uupd-manual.service (the kill then counts as a failed run, which `after` notes), and let daily() and RUNS say since when the run goes on when that is more than some hours, and that a restart ends it.
- **Test:** UNIT: the page's facts with ExecMainStartTimestamp some hours old. A container with the image's systemd: UUPD_BOOTC_BINARY that sleeps for ever and a short TimeoutStartSec: the unit must fail and tgos-failed-updates must note it.
- **Seen in:** /srv/base/root/usr/lib/systemd/system/uupd.service is Type=oneshot without TimeoutStartSec=, for which systemd sets no limit; none of TGOS's drop-ins for uupd and uupd-manual sets one, in dev or in v0.1.10 (only TimeoutStopSec=600). uupd 1.5.10's source runs its steps with exec.Command and no deadline. Ran with the stand-in, uupd.service 'activating' since 2026-12-01: 'An update is running right now.', 'Daily update: on, next run ...; it runs now.', and back: 'An update is running right now. Nothing changed. Try again when it has finished'; daily() does not ask for the start time (it reads LoadState, ActiveState, SubState, Result, ExecMainExitTimestamp). No step was seen to hang for long: with a changed network card the update went on after some minutes (release-criteria-0.9.md case 2.9).

### UP-45 A network that blocks Fedora's connectivity test page stops the automatic daily update

low, rare, shown by a run, 0.1.10 has it

- **When:** A filter, ad blocker or VPN blocks http://fedoraproject.org/static/hotspot.txt, or that page is down. The connection itself works.
- **What happens:** NetworkManager then calls the connection limited, and uupd refuses every automatic run although the update server can be reached. From 0.9 on a notice after two weeks says that the PC wasn't fully online and names `ujust update`, which works; neither the test page nor a network's sign-in page is mentioned, and 0.1.10 has no such notice.
- **Smallest repair:** Add a sentence to the `offline` text and its help row: sign in to the network in the browser if it asks for that, and a filter that blocks fedoraproject.org has the same effect. Optionally let tgos-update-retry start the update without uupd's network check when the registry answers.
- **Test:** VM: block fedoraproject.org, leave ghcr.io reachable, run uupd.service. UNIT: the words for 'network not online'.
- **Seen in:** The base's real uupd 1.5.10 (`uupd hw-check --json`) on a private bus with a stand-in for NetworkManager: with connectivity 3 (limited) and 2 (portal) it printed `Hardware checks failed ... network not online` and ended with rc=1; with 4 (full) `Hardware checks passed`, rc=0. The dev program's judged() makes `offline` of that line: `The last update didn't run, because this PC wasn't fully online.` with `To try now, run ujust update in Konsole.` The test address is http://fedoraproject.org/static/hotspot.txt (20-connectivity-fedora.conf in the base). That NetworkManager says limited or portal when only this page is blocked is its documented behaviour and was not run. uupd-manual.service runs with `--hw-check=false`, so the advised `ujust update` works; the notice comes after two weeks and then weekly (D-387), and tgos-update-retry tries every hour.

### UP-49 If bootc ever changed the default form of its status, the count of the next starts would stop with only a line in the journal

low, rare, shown by a run, 0.1.10 has it

- **When:** bootc makes format version 2 or later the default of `bootc status --json` (its manual says that this may come and that `--format-version` asks for one).
- **What happens:** No bootc does this today, and none has announced a new default. If one did, TGOS could not name the running version, would start no count for the next starts, and would say so only in the journal; a release run in the lab with a broken update should notice it first.
- **Smallest repair:** Ask with `--format-version=1` in the four places and adapt the exact filter in tgos-ask-first-bootc. A bootc that no longer knows version 1 then gives a clear error.
- **Test:** UNIT: a stand-in for bootc that gives another shape unless version 1 is asked for; the count must still be written.
- **Seen in:** Unit run of count_next() with a stand-in for bootc. Version 1 shape: writes boot_counter=4, boot_success=0 and tgos_counted. Another shape: KeyError('status') or 'the running deployment cannot be named from bootc's status: the next starts are not counted', and 'written to GRUB: []' both times. The calls without a version are tgos-failed-updates:1006, 1278, 1707 and 1737; build.sh:240-242 compares only the answer to --version.
Overdrawn: bootc's help text (v1.17.1 cli.rs:294-299) says only that a version 2 'will be supported in the future', not that the default changes, and status.rs:484 takes no request as version 1. uupd 1.5.10 reads the same answer without a version too. The lab's cases with an update that cannot start (lab/edge-cases.py:591 and 2857) would fail on such a base if they are run for the release.

### UP-50 If a later ostree words its message differently, a full /boot is no longer told, and the build does not notice

low, rare, shown by a run, 0.1.10 has it

- **When:** /boot is full, on a base whose ostree words the line 'failed on previous boot:' differently.
- **What happens:** The program recognises an update that was not written only by ostree's words `failed on previous boot:`. With other words it returns nothing and writes no line in the journal; no ostree with other words is known, and every base used so far has these.
- **Smallest repair:** One line in image/build/build.sh: stop when libostree-1.so.1 no longer contains `failed on previous boot`. In not_written(), when the unit failed with unknown words, write its last line to the journal and use it as the reason.
- **Test:** UNIT: the failed unit with unknown words must give a message and a journal line. The build check must fail on a library without the phrase.
- **Seen in:** Ran not_written() with the unit in the state failed. Today's words give `'there was no room for it'` and a journal line; other words for the same fault give `'' | journal: []`. The phrase is in the base's libostree-1.so.1 (grep), so the version being built and v0.1.10, which has the same expression, both work today. image/build/build.sh checks uupd's words (the lines before `--- 8. self-checks`) and no words of ostree. The VM case 2.3 (lab/edge-cases.py, full_boot_partition) checks that the PC keeps its version and why, but not the message, so it would not notice either.

### UP-52 The build does not notice when the base has no rpm-ostree or no bootc any more

low, rare, shown by a run, new since 0.1.10

- **When:** A later base no longer contains rpm-ostree (Fedora moves to bootc and dnf).
- **What happens:** If a later base dropped rpm-ostree, the build's comparison of two empty `--version` answers would pass, and in that image the skip list, the notes, the status and `back` could not work. A developer build could be published so; a release would have to pass the lab's cases that use rpm-ostree first.
- **Smallest repair:** In the loop require `[[ -x /usr/bin/$t ]]` and a version that is not empty before the comparison. A second source from bootc is only worth the work when a base without rpm-ostree is announced.
- **Test:** UNIT: run the loop's lines from build.sh with a stand-in folder in which rpm-ostree is missing, or prints nothing: it must end with an error.
- **Seen in:** Ran the loop of image/build/build.sh:239-244 on a machine that has neither program: 'PASSED for bootc; /usr/bin/bootc exists: no', 'PASSED for rpm-ostree; /usr/bin/rpm-ostree exists: no', rc=0. `tgos-failed-updates back` there: 'The update system doesn't answer right now. Nothing changed. Try again in a minute.' polkit-check.py and dbus-check.py also pass on a copy of the base's files without rpm-ostree's. The present base has the program (/srv/base/root/usr/bin/rpm-ostree). What stands in the way: a new base has to be read first and can run in a whole VM before it is on dev (docs/build-and-test.md, 'Changing the base' and `on-this-build`), and the release run uses rpm-ostree in many cases, so `stable` would hardly get such a version. v0.1.10 has neither the wrapper nor any check that rpm-ostree is there.

### UP-53 The room check for the boot loader relies on exact words of bootupd that the build does not check

low, rare, shown by a run, 0.1.10 has it

- **When:** A later bootupd words its status differently, on a PC whose small EFI partition is shared with Windows.
- **What happens:** No version has the fault today. If a later bootupd words its list of updates differently, the check lets the update go on without looking at the room, and on a nearly full EFI partition shared with Windows KI-230 comes back: the old boot loader stays, and a half copy fills the partition.
- **Smallest repair:** Let build.sh stop when /usr/libexec/bootupd no longer contains 'Updates available: ', as it does for other programs. In the script, look at the room for every answer that is neither empty nor BIOS alone.
- **Test:** UNIT: other wordings with a small partition must end with 1, 'Updates available: BIOS' and no output with 0; and a test of the new build check.
- **Seen in:** tgos-boot-loader-room with stand-ins, 3 MB free and 12 MB needed: rc=1 for 'Updates available: BIOS EFI' and 'Updates available: EFI'; rc=0 for 'Updates available: EFI, BIOS', 'Update available for EFI: grub2-2.12' and 'Updates available: efi'. No bootupd with other words was found: the base's program holds 'Updates available: ', and bootupd's main branch still prints the names joined by spaces (src/bootupd.rs:966). The base is pinned by digest, so new words can come only with a new TGOS build. The VM case for KI-230 (lab/edge-cases.py:1096-1125) covers this check on a nearly full EFI partition; whether it runs at every change of the base was not checked. build.sh checks the unit and the option of `bootupctl update`, but not these words. By D-179 a missing check leaves the old loader whole and a half copy that fills the partition; the PC still starts. The script is the same in v0.1.10.

### UP-54 The build does not stop when the base changes greenboot's list of checks without a new greenboot version

low, rare, read in the code, 0.1.10 has it

- **When:** A later base adds a script to greenboot's required.d, or renames a check that is switched off by name, without a new version of greenboot. Or a PC has an old /etc/greenboot/greenboot.conf of its own.
- **What happens:** A later base could add a required check, or stop switching one off, under the same greenboot version, and TGOS's build would go on. If that check fails on many PCs, they go back to the version before and skip the new one; they keep working.
- **Smallest repair:** In build.sh, next to the version, compare the file names in check/required.d and check/wanted.d and the DISABLED_HEALTHCHECKS line with a short list written there, and stop on a difference.
- **Test:** UNIT: run that part of build.sh on a copy of the base's greenboot folders with one more file in required.d, and with one name missing from DISABLED_HEALTHCHECKS: both must stop.
- **Seen in:** image/build/build.sh compares only `rpm -q --qf '%{VERSION}' greenboot` with 0.16.4 to 0.16.7 (v0.1.10: build.sh:280, the same); no file under image/ or tests/ compares check/required.d, wanted.d or DISABLED_HEALTHCHECKS, and running that part of build.sh with a stand-in rpm passed without looking at them. What already helps: lab/compare-bases/compare.sh:359-360 prints every change of usr/lib/greenboot and etc/greenboot for each new base, people read it (evidence/M4/0.1.10/base/reviews.md:31, a section on greenboot 0.16.7), and the VM case a_month_without_the_internet (lab/edge-cases.py:1143) demands a passed check without a network. The base's network check is switched off by name in /etc/greenboot/greenboot.conf. No such change without a new version is known.

### UP-57 Homebrew silently leaves out programs from a tap that it does not trust, and the daily run counts as good

low, rare, shown by a run, 0.1.10 has it

- **When:** A program from a tap that is not Homebrew's own. Since Homebrew 6.0.0 such taps need `brew trust`.
- **What happens:** A program from a foreign tap was installed before Homebrew asked for trust (June 2026), or the trust was taken back. The daily run then skips it without a word and ends with success, so it stays old and not even the journal says so; anything installed by its full name since then is trusted and updated.
- **Smallest repair:** Let tgos-homebrew-update also run `brew doctor check_untrusted_taps` and write its words to the journal, or say it once in a notice. TGOS should never trust a tap by itself.
- **Test:** UNIT with a stand-in for brew: the output of check_untrusted_taps must reach the journal or the note. VM: a program from a local tap, `brew untrust`, a newer version, then the service.
- **Seen in:** Ran the Homebrew of the base (homebrew.tar.zst, 'Homebrew 7.0.21') with a tap of our own. 'brew install foreign/tools/fortool' trusts the program by itself ('Trusted formulae: foreign/tools/fortool'). After 'brew untrust' and a new version 2.0 in the tap, 'brew upgrade -y' printed nothing and ended with rc=0, the program stayed at 1.0, and 'brew outdated' printed nothing. Only 'brew doctor' says 'The following taps are not trusted ... Homebrew is currently ignoring formulae'. After 'brew trust' the upgrade brought 2.0.
So the claim is wrong in two points. The service does not fail and its journal has nothing, so 'a notice after several failed days' would never come. And it needs a program from before Homebrew 6.0.0 (2026-06-11), as on a PC switched over from Bazzite, or a trust that was taken back. KI-429 and D-279 are about other things.

### UP-58 When another part of the daily update fails every day, Homebrew's programs are not updated either

low, rare, read in the code, 0.1.10 has it

- **When:** One part of the daily update fails every day (a dead Flatpak remote), while the system part works.
- **What happens:** tgos-homebrew-update.service is started only by OnSuccess= of uupd and uupd-manual. When uupd ends with an error because of an app source, for example, Homebrew's programs stay as they are although the system part worked.
- **Smallest repair:** Add OnFailure=tgos-homebrew-update.service beside OnSuccess=, and let the service go on only when `tgos-failed-updates` has noted that the system part worked. That note could settle KI-429 (metered connection) as well.
- **Test:** UNIT with systemd in a container: a stand-in for uupd that logs a good system part and ends with 1; the Homebrew service must start, and must not when the system part failed.
- **Seen in:** image/files/usr/lib/systemd/system/uupd.service.d/50-tgos-homebrew.conf and the same file for uupd-manual.service: `OnSuccess=tgos-homebrew-update.service`, the only starter. uupd's own part for Homebrew is switched off (image/build/homebrew-owner.py sets modules.brew.disable). uupd ends with an error when only another part failed (tgos-failed-updates, daily(): `with one when only another part of it failed`). Partly on record: D-279 accepts that Homebrew waits when the system's update failed, but not this case. The person gets a hint: the page Updates says that the last run ended `with an error in another part (apps, for example)`; it does not name Homebrew. v0.1.10 has the same OnSuccess= line. Not run in systemd; whether a dead Flatpak remote alone makes uupd fail was not tried.

### UP-59 The weekly notice about missing updates counts as told before anybody saw it

low, rare, shown by a run, new since 0.1.10

- **When:** The notice is due at a start, but nobody logs in during that start (the PC is started and switched off, or stands at the login screen).
- **What happens:** The notice is due at a start in which nobody logs in, or in which a game fills the screen until the PC is switched off. It is noted as told all the same and, unlike the other notices, is not kept for the next start, so the next one comes a week later.
- **Smallest repair:** Add 'no_updates' to LASTS, and drop the kept note when an update has worked since. That covers the full-screen case; for a start without a login, `record` can note 'told' only once a later start finds it shown, or repeat it at the next start.
- **Test:** UNIT: update_main() with a no_updates note that is never shown, then a start with 'none': the notice must come; and not after an update that worked.
- **Seen in:** tgos-failed-updates:541-545 writes 'told' in `record`, at the start and before any login; overdue() (line 744) is then silent for 7 days. Ran update_main() of src/tgos/dashboard/notice.py with a notice that a full-screen program holds back until the PC is switched off: no_updates -> next start: []; went_back -> next start: ['TGOS went back to the previous version']. LASTS (line 392) does not name 'no_updates'. The page Updates shows the reason all the time (daily()), so only the notice is missed.

### UP-60 When the end mark of TGOS's block in the boot menu's extra file was removed by hand, the General mode lines are never renewed

low, rare, shown by a run, 0.1.10 has it

- **When:** The END line of TGOS's block in /boot/grub2/custom.cfg is damaged or removed by an edit.
- **What happens:** Somebody edited the block marked 'do not edit this block' in /boot/grub2/custom.cfg and lost its last line; every start and shutdown then refuses to write the file. After the next update the General lines are stale: first they name a system folder that is gone, later they vanish with their kernels, and asking for General mode by command or button ends with an error that tells to fix the file by hand.
- **Smallest repair:** When a BEGIN mark has no END mark, keep the file as custom.cfg.damaged and write a new block in place of everything from the BEGIN mark on (the rest before it stays); correct the unit's comment. If the refusal stays, let the message name the path of the file and the command that removes the block.
- **Test:** UNIT: the system of tests/test_bootentries.py without the END line: after regenerate the new General lines are there, the bytes before the BEGIN mark are unchanged, and the old file is kept; the test of the refusal is changed with it.
- **Seen in:** Ran bootentries.regenerate() on the system of tests/test_bootentries.py with the END line removed, then after an update: both times 'custom.cfg contains a TGOS BEGIN marker without END marker; refusing to edit (fix the file by hand or remove the partial block)', and the file stays as it was. The old lines tgos-general-0 and -1 then name /ostree/boot.1/default/.../0, a link that is gone after the update, while their kernels are still in /boot, so for a while they are shown and cannot start. It is not without a message: tgos.mode.select('general') (behind `ujust tgos-mode general` and the dashboard's button) raises the same error, and bootentries.status() has up_to_date False with the reason, which `tgos mode status` prints. The refusal is wanted (tests/test_bootentries.py:227 test_unterminated_block_is_refused); the comment in tgos-bootentries.service ('repairs a missing or hand-edited one') claims more. v0.1.10: the same result.

### UP-61 A power cut between the exchange of GRUB and bootupd's note of it stops later GRUB updates on a PC without Microsoft's 2023 certificate

low, rare, shown by a run, 0.1.10 has it

- **When:** A PC with Secure Boot whose firmware lacks Microsoft's 2023 certificate. The power fails after the new GRUB is on the partition and before bootupd's state file is written.
- **What happens:** The new GRUB is on the EFI partition and starts, but it is not the one that bootupd recorded, so TGOS takes it for one put there by hand and leaves the decision to bootupd, which refuses. bootloader-update.service then fails at each start, and later GRUB versions do not arrive until the certificate is in the firmware's db or somebody runs the update by hand.
- **Smallest repair:** In only_grub_changes(), also accept a GRUB on the partition that is byte for byte the one in the update. The next start then lets bootupd write its state again, before a later update comes.
- **Test:** UNIT: the stand-ins of tests/test_boot_loader_update.py with the new GRUB on the partition and the old state file must skip the check; a GRUB that is neither must still be left to bootupd. VM with the 2011 certificates only: put the old state file back after an update and start twice.
- **Seen in:** The stand-ins of tests/test_boot_loader_update.py in a copy, with the new GRUB on the partition and the state file still naming the old one: `same update, start after the cut: ['update']`, `a later GRUB: ['update']`; control with the state written: `['update --skip-ms-2023-cert-check']`. The cause is the comparison with the recorded SHA-512 in only_grub_changes(). bootupd 0.3.2 writes its state after run_update (src/bootupd.rs:501-506), so the gap is short. The plain update is refused while Secure Boot is on and db lacks Microsoft UEFI CA 2023 (KI-260, read in bootupd's source and seen in a VM there). Correction to 'never again': it ends when the certificate gets into db, or by `sudo bootupctl update --skip-ms-2023-cert-check` by hand, and the new GRUB of the cut update is already in place. The script is the same in v0.1.10. No existing record names this.

### UP-64 If a later base brings one more part of the boot loader, GRUB repairs stop on PCs whose firmware lacks Microsoft's 2023 certificate

low, rare, shown by a run, 0.1.10 has it

- **When:** A later base has one more component in /usr/lib/efi besides GRUB and shim. The PC's firmware lacks Microsoft's 2023 certificate.
- **What happens:** tgos-boot-loader-update skips bootupd's check only when every file but GRUB is on the EFI partition already; a new component is not there, so plain `bootupctl update` runs and is refused on such firmware. GRUB then stays old until the firmware has the certificate.
- **Smallest repair:** Let image/build/build.sh stop when the folders in /usr/lib/efi are not exactly grub2 and shim, with a line that says to read D-217 again.
- **Test:** UNIT: run the build's check on a folder with a third component, it must stop; and keep a test that the script leaves such an update to bootupd.
- **Seen in:** Ran the script with the stand-ins of tests/test_boot_loader_update.py and a newer GRUB: "CALLS ['update --skip-ms-2023-cert-check']"; with one more component (fwupd-efi/1.7-1/EFI/fedora/fwupdx64.efi): "CALLS ['update']" (tgos-boot-loader-update:60, the file is not on the partition). The build looks only for the option (image/build/build.sh:372). It is the safe side, chosen in D-217 ('In every other case ... bootupd decides'), and the base has only grub2 and shim in /usr/lib/efi, so no version is affected today. 'Nobody notices' is wrong: bootloader-update.service fails at each start, SB-5 warns and says why `bootupctl update` refuses, K-1 refuses a GRUB with published flaws from the day set in D-332, and lab/compare-bases/compare.sh:57-80 lists and compares /usr/lib/efi when the base changes. The program is identical in v0.1.10.

### UP-67 After adding a package, a watchdog restart within the hour costs one more restart

low, rare, shown by a run, 0.1.10 has it

- **When:** Own case. A PC with an added package. Within an hour of the install or update the hardware watchdog restarts the PC (a shutdown that hangs for 10 minutes, for example), or the board always reports a set watchdog flag.
- **What happens:** On a PC with own packages the base's check takes the time when this PC built the entry, so within an hour of that a start after a watchdog restart fails the check once. greenboot restarts the PC, the flag is gone, and the next start passes; only a board that reports the flag at every start would lose the version or the package after four starts.
- **Smallest repair:** Nothing is needed for the usual case. If a board with a flag that stays is ever seen, switch the check off by GREENBOOT_WATCHDOG_CHECK_ENABLED=false in greenboot.conf, or compare with rpm-ostree's base-timestamp.
- **Test:** UNIT: the script with stand-ins as above, and softboot with one failed check. Real hardware: `wdctl` at two starts in a row after a watchdog restart, on an AMD board.
- **Seen in:** Ran the base's 02_watchdog.sh with stand-ins for wdctl, rpm-ostree and date: entry 10 minutes old and flag set -> exit 1 'Watchdog triggered after recent update'; flag clear -> 0; entry 2 hours old -> 0; clock before the entry's time -> exit 1. But one hang costs one restart, not the version: Linux clears the flag when the driver loads at that start (sp5100_tco.c, 'WatchDogFired flag is cleared here') and iTCO_wdt always reports 0 ('p->wddev.bootstatus = 0'; both read in Linux 6.12, the base has 7.3.9). softboot with a check that fails once and then passes: 'again healthy N listed []'. Four failures need a board whose flag stays set, which nobody has shown.

### UP-47 When a person has switched the system part of the updater off, the page still says that the daily update ended successfully

low, only on purpose, shown by a run, 0.1.10 has it

- **When:** /etc/uupd/config.json holds "system": {"disable": true}.
- **What happens:** With "system": {"disable": true} in /etc/uupd/config.json uupd starts no upgrade and ends with success. TGOS keeps its last note, and the page says 'successfully' (or 'without an error' when there is no note yet), without a word that the system is left out.
- **Smallest repair:** In daily(), ask `uupd config-dump` for modules.system.disable and say: 'The daily update leaves the system out, because /etc/uupd/config.json says so.'
- **Test:** UNIT: the base's uupd with a stand-in for bootc and this setting; the page's text must name the file.
- **Seen in:** The real uupd with this setting: '"enabled":false,"disabled_by_config":true', 'Updates Completed Successfully', exit 0; the bootc stand-in was asked only for `status`. judged() gives None; after 60 simulated days overdue() is {} and daily() says 'last run ended today, successfully.' That such a run changes the note in no way is a decision (docs/decisions.md:8285, D-396; evidence/stuck-updates/README.md); the word on the page is not covered. 'Never overdue' is overdrawn: with a version 100 days old and the same setting, uupd through tgos-ask-first-bootc showed 'There hasn't been an update in over a month' as a critical notice; at 40 days it did not. v0.1.10's daily() says 'successfully' for every run that ended without an error (read).

### UP-66 `systemctl soft-reboot` with a loaded update undoes the update, and the notice says the update may not have started

low, only on purpose, shown by a run, 0.1.10 has it

- **When:** `systemctl soft-reboot` while an update is loaded.
- **What happens:** The update is written into the boot menu and counted, but the old version's programs start again without GRUB. TGOS takes that for a choice in the boot menu, makes the old version the default and says that this start runs the old version instead of the update.
- **Smallest repair:** In `unfinalized`, end at once and leave the menu, the trigger and the count alone when systemd's property SoftRebootsCount is above 0; greenboot's own step back would have to be kept from running in such a start too.
- **Test:** UNIT: softboot that starts the old version again without grub(): the menu must stay [N, A]. VM: load an update, run the command, then restart: the update must run.
- **Seen in:** Ran softboot with a second start of the same version without grub(): `healthy runs A menu ['A','N'] told ['not_started'] listed []`, and the next real restart also ran A. The journal line says `a kernel that GRUB could not start, or a choice in the boot menu`. The update is not put on the skip list, and the notice says `If you didn't pick 0.1.8 in the boot menu, the update couldn't start. Updates can load 0.1.9 again`, so the claim that it is called bad is too strong. With nothing loaded a soft reboot changes nothing (run). In the base only the typed command was looked at; no record for updates names a soft reboot. The code of v0.1.10 gave the same output.

### UP-62 If TGOS were ever published as an index for several platforms, a skipped version would not be recognised before its download

-, rare, shown by a run, new since 0.1.10

- **When:** TGOS is one day published as an index for several platforms, and a version of it is on the skip list.
- **What happens:** No PC can meet this today: TGOS publishes one x86-64 image, not an index. If that changed, the question before the update would compare the index's digest with the image's digest on the skip list and let the download go on; `after` would still remove the version.
- **Smallest repair:** One line in the publishing scripts that refuses an address whose raw manifest has a list 'manifests'. Resolving the index in offered() is needed only when a second platform is planned.
- **Test:** UNIT: the publishing check with an index must fail; if several platforms ever come, offered() with an index that holds a listed image must return 77.
- **Seen in:** Ran offered() with the list holding an image: the address naming the image itself gave 77, an index with that image gave 0; an index with an older version number still gave 77. Ran real skopeo 1.13.3 on a public index: `inspect` gave sha256:ba1ed829..., the digest of the index, while the image proxy that bootc and rpm-ostree use gave sha256:4cbc55eb..., the amd64 image. The publishing scripts copy the one image of the build by its digest (.github/scripts/build.sh:12, sign-in-container.sh:34); they do not check for an index. 0.1.10 has no question before the update at all and loads a skipped version again each day in any case (KI-351).

## Checked, and nothing to do

- UP-56 A PC that is kept on one version gets uupd's critical 'no update in over a month' message at each daily run once the version is 90 days old (covered): Ran the base's uupd 1.5.10 with TGOS's tgos-ask-first-bootc and a held address (tgos:0.1.10): at 100 days '"level":"WARN","msg":"There hasn't been an update in over a month. Consider rebooting or running updates manually"', at 40 days nothing. It is recorded: docs/decisions.md:8186 (D-387 point 4: 'After that the warning comes'; to silence it for good was rejected) and docs/install-and-recovery.md
- UP-32 The text of the boot menu is written once, at the installation, so repairs of it in later bases do not reach installed PCs (covered): Recorded in evidence/fixes/boot-counting/README.md:34-36 ('an update does not rewrite the static grub.cfg (VIRTUAL). Which PCs carry the line depends on the greenboot that wrote their grub.cfg', also seen on the development PC, E-205), docs/decisions.md:5415 (D-176: 'installed PCs keep their GRUB fragments') and KI-117. Read in bootupd 0.3.2 (bootupd.rs, client_run_migrate_static_grub_config): a g
- UP-40 A good update is skipped when its first four starts end because of a fault of the PC (covered): Ran tests/softboot.py with both versions stopping for eight starts and then repaired: 'repaired: A healthy listed [{... 'why': 'count'}] told ['count_ended']', and N gets no further try by itself. The result is a recorded cost: docs/decisions.md:3078 (D-112: 'A version that works but whose first four starts all end before greenboot's check passes ... is left and skipped like a failed one until the
- UP-63 If a later uupd renamed a log field, TGOS could not tell how updates went; the VM run for a release checks this with the image's own uupd (handled): Run: 'module renamed: good run -> None | disk full -> failed (unrenamed: full)', the same for exit_code; a noted 'server' stays after a good run that cannot be read. Handled by: lab/edge-cases.py, case '2.8 D-387' (weeks_without_an_update, from line 3960; the check of update-tries.json is at line 3979): daily_update('on the first day', 'server') needs 'why=server' and daily_update('the server is b
- UP-65 If GitHub does not answer the question for a newer version, for example after the repository was renamed, the PC says nothing (covered): docs/decisions.md D-396, decision 5: 'No answer changes nothing: what the last run found stays, and a PC that has never had an answer from GitHub's API is told nothing.' evidence/stuck-updates/README.md lists 'a refusal by GitHub' among the PCs that are told nothing, and tests/test_failed_updates.py has that case ('API rate limit exceeded').
The state itself is as claimed. Unit run of held_back():
- UP-33 After an NVIDIA driver change the base fetches the matching driver for Flatpak apps at the next start by itself (handled): Read in Bazzite's source; the unpacked desktop base has no NVIDIA files. At tag 45.20261221, the base of both TGOS images (lab/bases.sh), system_files/nvidia/shared/usr/lib/systemd/system/ublue-nvidia-flatpak-runtime-sync.service is there (HTTP 200), and build_files/bazzite-nvidia/03-finalize.sh:50-51 enables it and ublue-nvidia-flatpak-runtime-verify. The other file contents were read on the main
