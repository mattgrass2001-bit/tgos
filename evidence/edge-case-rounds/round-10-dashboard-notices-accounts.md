# Round 10: the dashboard, the notices, accounts and passwords (E-930)

### DB-07 The first click into a dashboard that waited behind another window for more than a minute does nothing

medium, common, shown by a run, 0.1.10 has it

- **State:** repaired ([D-490](../../docs/decisions.md#d-490), [E-980](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** The dashboard is open behind another window for more than a minute. Click directly on one of its buttons, for example "Restart now..." on Updates.
- **What happens:** The click brings the window forward, on_return() sees pages older than 60 s and builds all of them again (about a quarter of a second), so the pressed button no longer exists when the mouse button is released. Nothing happens, no text says so and the focus moves to Refresh; the next click works.
- **Smallest repair:** In on_return() read the data first and build pages again only when something on them changed (tell_ages() can update the ages). When a rebuild is needed, put it off until no mouse button is down, and keep the focus where it was.
- **Test:** UNIT with real GTK on Xvfb: set built_at 61 s back, put another window in front, click a button with XTest; its handler must run, also with the press 16 ms before the activation. Then once in a VM under KWin on Wayland.
- **Seen in:** Ran the real window (src/tgos/dashboard/app.py of dev with the base's own GTK 4 and libadwaita, on Xvfb, real XTest clicks, page Updates, simple view, answer of tgos-failed-updates made up). Page built 5 s ago: 'press reaches the window / release reaches the window / BUTTON HANDLER RAN: on_restart'. Page built 61 s ago: 'reload(): all pages built again, 0.243 s; focus now on Button Check this PC again / is-active -> True / press ... release reaches the window' and no handler; 'same widget: False'. The same loss when the press comes 16 ms before the window becomes active. A second click after a small mouse move worked: 'BUTTON HANDLER RAN'. Code: app.py:469-480 (on_return -> reload), 588-612 (render, refresh_btn.grab_focus), model.py:53-62. v0.1.10 has the same on_return (its app.py:321-331). Wayland not settled: the base's KWin with a virtual screen draws no frames here without a graphics device.

### DB-10 TGOS's dashboard, notices and commands are in English only, whatever language was chosen at the installation, and no document says so

medium, common, shown by a run, 0.1.10 has it

- **State:** the guide says it; no translation ([KI-594](../../docs/known-issues.md))
- **When:** The installer is set to German, French, Polish, Japanese or another language. The person opens the dashboard, gets a notice (disk fails, home read-only, keyboard plugged in at the locked PC) or runs `tgos why`.
- **What happens:** The person installs in German, French or Japanese, and the desktop is in that language. Every text of TGOS stays English, dates and the urgent notices about disks included, while the guide says that TGOS will use the same language.
- **Smallest repair:** Record the decision and correct the sentence in docs/install-and-recovery.md:175 ('The desktop uses the same language; TGOS's own messages are in English'). If anything is translated for 0.9, start with the few urgent notices about disks and saving.
- **Test:** UNIT: if urgent notices get translated, each one under LANG=de_DE.UTF-8 differs from the English one and stays within 95 and 280 characters. Otherwise a check that the guide's sentence names the limit.
- **Seen in:** Run in the base's userland with LC_ALL=de_DE.UTF-8 (a scratch folder lang): 'date' gave 'Dezember' and setlocale 'de_DE.UTF-8', but TGOS gave 'This PC's security check didn't finish | January 15 at 08:00' and 'The disk sda couldn't save some data ... Copy your important files to another disk now'; 'translated names of the dashboard: 0'. No gettext, .po or .mo and no Name[xx]= in src, image/files or packaging. docs/install-and-recovery.md:175 says 'TGOS will use the same language'. The base names System Monitor 'Systemmonitor' [de] and 'Surveillance du système' [fr]. v0.1.10 has the same fixed English strings. No record names it as a limit; docs/roadmap.md:286 asks only about the language of the installer's own page. Overdrawn: in the Python code only whygame.py:585 names System Monitor; most of the other program names stand in the help pages, which are English documents.

### DB-01 The restart questions don't say that another person is still logged in

medium, now and then, shown by a run, 0.1.10 has it

- **State:** repaired ([D-493](../../docs/decisions.md#d-493), [E-984](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** Two accounts. Anna has a game or an unsaved document open. Ben uses "Switch user", opens the dashboard and presses "Restart now" on Updates, a mode button, or "Restart now" after going back; or he runs `ujust tgos-mode general`.
- **What happens:** A second person's desktop is still open behind the switched user, and somebody restarts from the dashboard or with `ujust tgos-mode`. The question names only the reader's own work, and the restart ends the other session with everything that wasn't saved there.
- **Smallest repair:** One helper that counts logind sessions of class user with another uid, and one more sentence in the three questions: "Somebody else is still logged in and loses what isn't saved." `ujust tgos-mode` prints the same and asks before pkexec if there is such a session.
- **Test:** UNIT: a stand-in for logind's list with a second person's session; all three questions and the recipe name it, and with one person nothing changes. VM: two desktops, unsaved text in the first, restart from the second.
- **Seen in:** Ran the window on the base's Plasma in a container (a scratch folder, case q): QUESTION 'Restart the PC?' | 'The PC restarts right away. Save your work first.\n\nAfter the restart, this PC runs TGOS 0.9.1.', and the same first sentence in 'Restart into General mode?'. The third question (after going back) was read only: src/tgos/dashboard/app.py:1378-1379. Nothing in src or image/files lists sessions; loginctl is used only in tgos-keyboard-notice:12 and tgos-screen-open:6-7, for the active session. The base's org.freedesktop.login1.policy gives reboot-multiple-sessions allow_active yes, and no rule in rules.d changes it. The source of systemctl (v261.2 and main; the base has 262.2) checks nothing without a terminal, and for root 'keeps ignoring sessions by default', so `ujust tgos-mode` (pkexec, src/tgos/mode.py:378) does not warn either. Plasma's own restart screen does warn (LogoutControls.qml:119). The restart itself with two desktops was not run. /mnt/project-files could not be read (mount gone), so the lists of earlier rounds were not searched for this id or any other.

### DB-02 Switching off TGOS's pop-ups in KDE because of the login notice also silences 'disk is failing' and 'can't save your files'

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired ([D-491](../../docs/decisions.md#d-491), [E-983](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** A PC that can't meet the requirements shows the login notice at every login. The person opens the notice's settings (System Settings, Notifications, TGOS Security Dashboard) and unticks "Show popups". Weeks later the disk fails or the home folder becomes read-only.
- **What happens:** A person whose PC does not meet the requirements unticks 'Show popups' for the TGOS Security Dashboard in KDE's notification settings. From then on no TGOS notice pops up, urgent ones about the disk included, and TGOS notes them as told.
- **Smallest repair:** Give the urgent notices about disks and saving a desktop entry of their own, as they were separate in 0.1.10. Add a switch for the login notice to the dashboard (it writes the Hidden=true file), and take 'the desktop's autostart settings' out of docs/install-and-recovery.md:285, D-062 and D-110.
- **Test:** UNIT: the desktop entry sent by tgos-disk-health's urgent notices differs from that of the login notice, and its .desktop file is in the image. Container with the base's Plasma: ShowPopups=false for org.tgos.Dashboard, send the notice about a failing disk, a window must appear.
- **Seen in:** Run in the base's own Plasma and KWin 6.8.4 (overlay on the base, a scratch folder mute) with [Applications][org.tgos.Dashboard] ShowPopups=false. Sent: login, update and crash notice, 'The disk X is failing' (critical) and tell_read_only() (critical). Output: 'tgos-show-notice critical rc 0', 'WIN mute end' (no notification window), Inhibited 'b false', and the marks login-notice-*, update-notice-*, read-only-told and crash-told exist. Control without the setting: two critical windows and one ordinary one. Cause: the same desktop-entry in src/tgos/dashboard/notice.py:313 and image/files/usr/libexec/tgos/tgos-show-notice:19; notificationfilterproxymodel.cpp of v6.8.4 returns false for a blacklisted entry before it reads the urgency. autostartmodel.cpp of v6.8.4 lists only ~/.config/autostart (lines 97-98, 118), so D-062 (docs/decisions.md:1806), D-110 (2989) and also the players' guide (docs/install-and-recovery.md:285) name a setting that is not there. Corrections: (1) A switch for the login notice alone does exist, the terminal line in the guide right after that sentence. (2) The disk part is new since 0.1.10: there tgos-disk-health called notify-send without a desktop entry, so muting the dashboard did not silence it. (3) By the source, a muted notice still goes into Plasma's list (read, not run). KI-431 (b) knows that the login notice repeats, not that muting it silences the others.

### DB-03 After the restart no notice says that the disk had stopped saving files, and the saved report about that start blames a freeze or a power loss

medium, rare, shown by a run, 0.1.10 has it

- **State:** repaired ([D-395](../../docs/decisions.md#d-395), [E-982](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** The home folder's file system becomes read-only during a session. The person restarts as told, or the game hangs and the PC is switched off before the notice was read. Then they log in again.
- **What happens:** The home folder's file system becomes read-only, the PC is restarted or switched off, and it works again. No notice comes at the next login, and the page Problems is not green as claimed: when /var lies on the same file system, it lists 'This PC stopped without being shut down' and says that there may be nothing to fix.
- **Smallest repair:** Let tgos-crash-report stop leave a small mark on /boot when its folder is read-only, and catch the error of the unlink. The next start then saves a report 'The disk stopped saving files' with a notice that says to copy the important files.
- **Test:** UNIT: stop() with its folder on a read-only tmpfs, then collect(): one report that names the disk, with a notice, and no words about a freeze. VM: the case a-disk-that-had-errors-is-told-of with /var and /home on the failing disk, then a restart and a login.
- **Seen in:** Ran copies of the repository's programs on a tmpfs that was switched to read-only and back. tgos-disk-health: session 1 read-only: ["TGOS can't save your files right now"]; after the restart, writable: [] exit 0. tgos-crash-report: stop() ended with a traceback ([Errno 30] Read-only file system, the unlink at line 887), and the next collect() saved unclean-end-...: 'Most likely the PC crashed, froze, didn't wake up from sleep, lost its power or was turned off with the power button ... there's nothing to fix'; crash_notice_for() gave None. Code: tgos-disk-health:454-464, tgos-crash-report:870-895 and 677-711. The severity is lower than claimed: the urgent notice comes over a game too, stays until it is closed, and says to restart and then copy the files; new disk errors after the restart are counted and told again. D-395 item 2 says that btrfs's counts come back older, but not this consequence, and KI-425 does not list it under what is left. v0.1.10 has no such notice at all (KI-425), neither during the session nor after it.

### DB-04 A login name that the image already uses for a system account or group (power, video, users, wheel) installs TGOS without any account

medium, rare, shown by a run, 0.1.10 has it

- **State:** waits in pull request 374 (E-872)
- **When:** On the installer's page User Creation, type a login name that is a system account or group of the image: power, video, input, man, clock, render, gamemode, audio, flatpak, pipewire, dbus, mysql. The page accepts it.
- **What happens:** The page User Creation accepts the name, useradd refuses it, Anaconda only logs a warning, and the installation ends as a success without a normal account. Nobody can log in, nothing says why, and a new installation with the same name ends the same way; no existing data is lost by it.
- **Smallest repair:** In a %post --erroronfail, stop with a sentence that names the cause when /etc/passwd has no account from 1000 on that is in wheel. Better in addition: a page of the TGOS add-on before the installation starts that compares the name with the image's /usr/lib/passwd and /usr/lib/group.
- **Test:** UNIT: every name of the base's passwd and group files through the new check, with the real useradd on an overlay. VM: install from the ISO with the login name power and take a picture of what the installer and the login screen say.
- **Seen in:** Ran Anaconda 45.30's real check_username() and create_user() with the base's own useradd on an overlay of the base. Output: 'power page ok | ValueError: User power already exists | useradd 9: group power exists ... | in /etc/passwd: False'. The same for video, input, man, clock, render, gamemode, audio, flatpak, pipewire, dbus, mysql, users and plugdev; anna, tgos and anna.b were created. Of 88 names in the image's passwd and group files the page's check accepts 74, among them wheel, disk, lock and users. pyanaconda/modules/users/installation.py:105-106 turns the ValueError into log.warning and goes on. No %post in image/installer/interactive.ks looks for an account. The base has no plasma-setup or initial-setup unit (only the account plasma-setup and a preset line). Not recorded: the documents have nothing, and round 3's IN-71 is another cause with the same end. Not shown: a whole installation and its login screen.

### DB-11 An administrator account without a password passes every password question of TGOS, and neither the dashboard, tgos status nor a notice says so

medium, rare, shown by a run, 0.1.10 has it

- **State:** repaired ([D-493](../../docs/decisions.md#d-493), [E-984](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** The owner runs `sudo passwd -d NAME`, or came from Bazzite with an account without a password and without the switch tool. (KI-07's repair covers only the installer's page.)
- **What happens:** The account has no password: it was removed, it came from 0.1.7's or Bazzite's installer, or the PC changed to TGOS without the switch tool. sudo and the questions of polkit are then accepted without one being asked, and nothing in TGOS names the state after the installation.
- **Smallest repair:** When root measures, look whether a member of wheel has an empty password field, and show one line under 'What needs your attention' with `passwd` as the step, outside the verdict. Add to KI-07 that PCs installed with 0.1.7 or changed from Bazzite keep the state.
- **Test:** UNIT: made-up shadow and group files: empty field, locked, normal, and a person who is not in wheel. VM: `passwd -d` on the test account, then the dashboard and `tgos status`.
- **Seen in:** Ran the base's PAM files and modules (the base in an overlay) with two made-up accounts: 'polkit-1 nopw questions: [] result: 0 (0 = accepted)', 'sudo nopw questions: [] result: 0', and with a password and a wrong answer 'result: 7'. Cause: base etc/authselect/system-auth, 'pam_unix.so nullok'. No Python file in src/tgos reads /etc/shadow or an account's password state; only tools/switch-from-bazzite.py:192-197 and 303 looks. The weakness itself is public as KI-07 (docs/known-issues.md:220), with 'Give the account a password' as the way out. New is that nothing tells PCs that are in this state today. Not run here: polkitd and its helper. The verdict is not affected.

### DB-23 Cards in a built-in SD reader, and drives named steamgames, are always mounted for the account with the number 1000

medium, rare, shown by a run, 0.1.10 has it

- **When:** (a) The second account sits at the screen and puts in a card or disk named steamgames. (b) The account with the number 1000 was deleted.
- **What happens:** When a second person is at the screen, their card is mounted under the first person's folder in /run/media, so they most likely cannot even open it, and taking it over needs an administrator. When account 1000 was deleted, the script stops with an error in the journal only and the card stays unmounted; a click in the file manager can still mount a removable card.
- **Smallest repair:** Let the script take the person from the active session (tgos-screen-open already finds the number) for as-user, uid= and gid=, pass that number to tgos-card-folders, and fall back to 1000. Until then, one line in the guide.
- **Test:** VM: two accounts and an emulated SD card, once ext4 and once exFAT: the second person opens it and writes on it. Then delete account 1000 and plug the card in again.
- **Seen in:** Ran the base's steamos-automount.sh, after TGOS's card-folders.py, with stand-ins for udisks, lsblk, id and fsck. Account 1000 there: 'UDISKS CALL: ... Mount a{sv} 4 as-user s anna ... options s rw,noatime,lazytime,uid=1000,gid=1000,rw', whoever is at the screen. Account 1000 deleted: "id: '1000': no such user", 'exit 1', and udisks is never called (set -e, line `USER=$(id -nu 1000)`). tgos-wait-for-unlock only waits until somebody is logged in, not for whom. udisksd holds '/run/media/%s' and 'Adding read ACL for uid %d to `%s' failed', so the folder above the mount is opened for account 1000 (read in its strings, not run). The rule 99-steamos-automount.rules takes every mmcblk* card, not only game cards. In the base's UDisks2 policy an active person may mount a removable drive without a password. No record names this.

### DB-09 Bazzite's notice about an exFAT or NTFS drive is urgent, so it stands over a running game until it is clicked away

low, common, shown by a run, 0.1.10 has it

- **When:** During a full-screen game, or at any time after the login, a stick, SD card or drive with exFAT or NTFS is mounted.
- **What happens:** A stick, card or drive with exFAT or NTFS is mounted after the login. Bazzite's red notice "Unsupported filesystem" comes, also over a full-screen game and also for a stick with photos, and stays in the corner until somebody closes it.
- **Smallest repair:** One more entry in EDITS of image/build/quiet-start.py that takes `-u critical` out of the script's notify-send line. Then Plasma keeps it back during a game and it leaves the screen by itself.
- **Test:** The base's Plasma in a container with stand-ins for lsblk and findmnt and a full-screen window: no notice above it. UNIT: the edit is made exactly once in the base's file.
- **Seen in:** Ran the base's /usr/libexec/ntfs-exfat-monitor-script on the base's Plasma with stand-ins for lsblk and findmnt (a scratch folder, case ntfs): 'Inhibited: b true', then "CRITICAL-NOTICE 'plasmashell' ... 332x183+1552+799 layer=7 active=false" above the game's window at 'layer=5 ... fs=true', still there 20 s later. The unit is on in the base (etc/systemd/user/xdg-desktop-autostart.target.wants/ntfs-nag.service), and nothing under image/ names it. Corrections: the notice covers a corner and does not take the focus; the script waits for the answer, so a second drive adds no second notice while one is open; a drive mounted before the script starts gives none; `ujust _disable-ntfs-service` of the base (80-bazzite.just:4-7) turns it off for good, and Bazzite's help page names it. docs/linux-annoyances.md item 7 is about the check of game folders, not about this notice.

### DB-31 The Advanced page Games says "Platform requirements satisfied (locally verified)" in green for the 94 games that name no requirements, also on a PC that fails TGOS's checks

low, common, shown by a run, 0.1.10 has it

- **When:** Advanced view, page Games, with Secure Boot off or in General mode, a game whose profile has `checks: []` (about 70 titles).
- **What happens:** For a game whose profile lists no checks, readiness() finds nothing failing and returns 'satisfied' with the green look, although nothing was verified. That is 94 of the 124 games, not about 70, with Secure Boot off or in General mode too.
- **Smallest repair:** In readiness(), when `required` is empty, return a state of its own with a neutral look and the label 'No platform requirements published for this game'.
- **Test:** UNIT: readiness([], checks with SB-1 failed, 'local') has neither the state 'satisfied' nor the look 'pass'; no game of games.yaml with an empty list shows 'locally verified'.
- **Seen in:** Ran build_model() with data/games/games.yaml and the project's states. 'Secure Boot is off | games 124 | satisfied 94 | label {Platform requirements satisfied (locally verified)} | look {pass} | with no required checks 94'; the same 94 in General mode. The first of them is Goose Goose Duck, profile proton-runtime. Code: src/tgos/dashboard/model.py:251, 1178-1194; shown by app.py:933. games.yaml has two profiles with `checks: []`. v0.1.10 has the same label (its model.py:248, 1135) and the same two profiles. The row 'Requirement profile' further down in the same group says 'no platform security requirements published', and the simple view shows no such line. KI-106 is only about a foreign list.

### DB-05 The Updates page, the small windows and the notice about failed updates show commands between raw backticks, and the text cannot be copied

low, now and then, shown by a run, 0.1.10 has it

- **When:** A daily update fails (disk full, an added package doesn't fit, no network) or none has worked for two weeks. The person opens Updates or reads the notice.
- **What happens:** After a failed daily update, on a held version or with a skipped version, the page prints commands as `ujust update` with the marks, not selectable and without the group that explains Konsole, while Overview and Problems do all three. A person who types the marks too still runs the command, but its output is hidden and an error follows.
- **Smallest repair:** In build_updates and alert() send the texts through rich_label(marked(...)), and add help_group(simple.help_for(...)) below the first card. In update_notice_for() replace the backticks by plain quotation marks.
- **Test:** UNIT: tests/test_dashboard_window.py, the page Updates with every reason of TROUBLE, a held version and a skipped one, and alert() with interpret_restart(): no text contains a backtick. The same for the body of each update_notice_for() kind.
- **Seen in:** Ran dev's real window with the base's GTK 4.24.2 and tgos-failed-updates' own TROUBLE text for 'package'. Output: "RAW selectable=False :: The last update didn't work, because a package that you added doesn't fit it. In Konsole, `rpm-ostree status` lists ... Remove it with `sudo rpm-ostree uninstall NAME`, then run `ujust update`."; the same for the line about a held version and for "Want the newest version anyway? Run `sudo bootc upgrade`"; "help group on the page: False"; the small window "Not restarted": "DIALOG selectable=False :: ... (`systemd-inhibit --list` shows which one)". update_notice_for() with kind no_updates gives a body with the same backticks. Code: src/tgos/dashboard/app.py:992-1016 uses label() and action_row(), alert() at 1223-1233 passes the text as it is; marked() and help_for() are used only on Overview and Problems. No record names it. v0.1.10: its updates.py:101, 128, 203 have backticks too, but it has no reasons for failed updates (TROUBLE) and no page that shows commands in another way. Not as claimed: a command typed with its backticks does run; in bash the shell then only adds an error such as "Upgrade: command not found". So a PC that stays on its old version because of this is overdrawn.

### DB-06 On Plasma, closing the password window gives the sentence for a refused or wrong password, never the one for a closed window

low, now and then, shown by a run, 0.1.10 has it

- **When:** Press "Go back" or change the mode, then close or cancel Plasma's password window.
- **What happens:** Somebody presses "Go back" or a mode button and closes Plasma's password window. pkexec ends with 127 and not 126, nothing is changed, and TGOS says that an administrator's password is needed and to "type it carefully".
- **Smallest repair:** Give 126 and 127 with "Not authorized" one sentence that is true for both: "No administrator's password was given, so nothing was changed. This step needs the password of an administrator on this PC." Use it in simple.py WHY_NOT, in the recipes and in tgos-failed-updates.
- **Test:** UNIT: a stand-in pkexec that ends with 127 and pkexec's two lines, for the dashboard, the recipes and `back`: no text may say that something was typed. VM with Plasma: press, close the window, read.
- **Seen in:** Own run in a scratch folder (base unpacked as an overlay; the image's own polkitd 127, pkexec, kwin_wayland and polkit-kde-authentication-agent-1; only the lookup of the login session was a stand-in; the window was closed by a KWin script with closeWindow()): "pkexec: exit 127 after 6.02 s | 'Error executing command as another user: Not authorized\n\nThis incident has been reported.'", then "why: 'password' | simple view: The system didn't allow it. It needs the password of an administrator on this PC. Try again, and type it carefully." The agent's log says "Dialog cancelled". Code: src/tgos/dashboard/actions.py:116-128, simple.py:816-818, 60-custom.just (tgos-status, tgos-mode, tgos-restore-parameters, allowed()), tgos-failed-updates back(). The recipe tgos-status with a stand-in pkexec that ends with 127 prints the administrator sentence too. Softer than claimed: the window's title "Nothing was changed" is right, nothing is changed, and the person knows that they closed the window. v0.1.10 decides by the same numbers in the dashboard and in `back` (there: "no password window could be shown, or the password was not accepted"); the words "type it carefully" and the sentences in the other recipes are new. The records only say that Plasma's password window is [UNTESTED] (docs/decisions.md:8596, release-criteria-0.9.md 13.3). Limit: /mnt/project-files was not connected during this work, so the lists of rounds 1, 2, 3, 6 and 7 were read from the local cache of that mount (complete copies).

### DB-08 Fortnite keeps a green tick with the tooltip "PASS" on a PC that fails the check at this moment

low, now and then, shown by a run, 0.1.10 has it

- **When:** Simple view, page Games, with Secure Boot off, in General mode, or with one check unanswered. Fortnite is installed, or its line is seen in the full list.
- **What happens:** With Secure Boot off or in General mode, the icon beside Fortnite is green with the tooltip "PASS", because its color depends only on the recorded match. The same row says in words that this PC doesn't meet the check, and Overview and the notice at the login say it too, so only a person who looks at the icon alone is misled.
- **Smallest repair:** In build_simple_games and build_games, use the green look only when gm.platform.state is satisfied and the result is not old; otherwise use gm.platform.status. Give these icons the tooltip of the headline ("Played on TGOS") in place of "PASS".
- **Test:** UNIT: the states 'Secure Boot is off', 'General mode' and 'one check gave no answer' of tests/test_dashboard_simple.py with Fortnite in the library; the look of its row must not be 'pass' in either view.
- **Seen in:** Ran the dev app.py with the base's GTK 4.24 and libadwaita 1.10 under Xvfb. Status: Secure Boot off, Fortnite in the library. Output: 'row: Fortnite (Epic's launcher): Played on TGOS | icon tgos-status-pass-symbolic | tooltip PASS | css [success]', 'Right now this PC doesn't meet it: see the Overview page.', 'overview look: fail'. The same without GTK for General mode. Cause: src/tgos/dashboard/simple.py:727 (KIND_LOOK) and app.py:730, 114. v0.1.10 colors the row the same way (git show v0.1.10:src/tgos/dashboard/app.py, line 586), and its row does not say that this PC fails. D-325 wants the page never milder than the verdict. No record names this case.

### DB-13 The Updates page that stays in view does not notice a new update, and stops following a running one after one failed read

low, now and then, shown by a run, 0.1.10 has it

- **When:** (a) Updates is open while no update runs; then `ujust update` in Konsole or the daily update loads a version. (b) One read of the state fails (rpm-ostree takes longer than the limit), also in the middle of an update that the page follows.
- **What happens:** While the page stays open and in front, an update that gets loaded is not shown, and no restart button appears until the page is changed, refreshed or left for over a minute. If one read fails while it follows an update, the promise "This page refreshes by itself" ends silently at "Try again in a minute" without a button for it.
- **Smallest repair:** In read_updates' done(): start the timer again also when the state is unavailable, and keep a slower one (about 60 s) while the page is in view. Give the page a button "Try again" when it could not be read.
- **Test:** UNIT: stand-in that answers idle, updating, an error, then "0.9.1 is loaded"; without a click the page has to end at the last answer (the test window of tests/test_dashboard_window.py with its timers, or GTK on Xvfb).
- **Seen in:** Ran dev's real window with a stand-in for tgos-failed-updates (a scratch folder; UPDATES_AGAIN and WATCH_SECONDS cut to 2 s). (a) "2.21 0.9.1 is loaded by the daily update now", "22.21 20 s later | asked 1 | ['No newer version is waiting for a restart.']", and after another page and back: "asked 2 | ['TGOS 0.9.1 is loaded...'] ['Restart now...']". (b) "asked 1 | ['An update is running right now. This page refreshes by itself.']", one failed read, then 20 s later, when reads would work again: "asked 2 | [\"The state of updates can't be read right now ... Try again in a minute...\"]" with the help link as the only button. Code: src/tgos/dashboard/app.py:572-573 sets the timer only if new.updating; watch() at 482-503 never calls read_updates(); root_files() (sources.py:162-172) lists no file about updates. v0.1.10 has the same code (its app.py:332-400). What softens it: coming back to a window older than 60 s reads again (on_return), the header's button reads again, 'Go back' is refused as root while an update runs (RUNS, tgos-failed-updates:1928-1940), and a loaded update starts at the next restart anyway.

### DB-14 Until the restart, the Updates page doesn't say where updates will come from after a hold was ended or set, or the NVIDIA edition was chosen

low, now and then, shown by a run, 0.1.10 has it

- **When:** The PC is on hold. The player reads "To get updates again, run `ujust tgos-updates` in Konsole", runs it, doesn't restart, and opens Updates again. The other way around too (a hold was just set), and when the NVIDIA edition was just chosen.
- **What happens:** After `ujust tgos-updates` on a PC on hold and before the restart, the page still says "This PC is on hold ... To get updates again, run `ujust tgos-updates`" beside "A change of this version is loaded". The terminal adds "Updates then follow: the tested versions"; the page leaves that out, and also the word NVIDIA.
- **Smallest repair:** In view(), when `follows` of what is loaded or starts next differs from the running one's, add "After the restart, updates follow: ..." (or "... this PC is on hold") and leave out the sentence "To get updates again, run ...".
- **Test:** UNIT: updates.view() with four inputs: hold ended with the same build, hold ended with a newer version, hold just set, NVIDIA edition loaded.
- **Seen in:** Own run (a scratch folder: updates.view() with the words of dev's own follows()). Hold ended: page "This PC is on hold: it stays on version 0.9.0 of the desktop image. To get updates again, run `ujust tgos-updates` in Konsole." and "A change of this version is loaded."; terminal "Updates then follow: the tested versions of the desktop image." Hold just set: page "Updates follow: the tested versions of the desktop image." NVIDIA chosen: page "TGOS 0.9.0 is loaded", terminal "... the NVIDIA image". Code: src/tgos/dashboard/updates.py:113 reads only the top `follows`; loaded.follows and next.follows are read nowhere. Overdrawn: the page describes the version that runs now, and that part is true; the terminal prints the same hint as well; the recipe itself ends with "Restart the computer now."; the page offers the restart, and it is right afterward. v0.1.10's updates.py ignores the two fields in the same way, with other words. No record names it.

### DB-17 A notice about an update counts as told although a program fills the screen a few seconds later

low, now and then, shown by a run, 0.1.10 has it

- **When:** A PC at the TV with automatic login and Steam starting in Big Picture. TGOS went back a version or couldn't save an update. The notice comes 2 to 10 s after the login, before Big Picture. The same when a game is left for more than 4 s (Alt+Tab) and entered again.
- **What happens:** The notice "TGOS went back", "was updated" or "couldn't install the last update" comes just before Big Picture or a game fills the screen. It is visible for seconds and noted as told; if the full screen lasts longer than about two minutes from then, it doesn't come back and stands only in the desktop's list and in part on the Updates page.
- **Smallest repair:** In show(), call on_sent only after the notice has been visible for about 10 s: look at Inhibited again then, and if the screen was taken, close the notice, wait for the desktop and send it once more.
- **Test:** UNIT: a stand-in bus whose Inhibited turns true 2 s after Notify; no mark is made and the notice is sent again. The base's Plasma in a container: --update-notice, then a full-screen window for 3 minutes.
- **Seen in:** Ran `tgos-dashboard --update-notice` on the base's Plasma (a scratch folder, case bpm; on_screen shortened to 5 s): at 2.9 s NOTICE on the screen; at 5.3 s, with a full-screen window, no notice, 'Inhibited: b true', 'marks: update-notice-...; kept note:' (empty, so it counts as told). When the full screen ended after 63 s the notice came back, so a short stay in full screen loses nothing. That it is gone later was read, not seen: abstractnotificationsmodel.cpp:244 (KDE's main branch) gives it 60 s plus its own time, so two minutes for a 60 s notice. Code: src/tgos/dashboard/notice.py:260-262 (returns at once if the first look is free), 324-325, 389. If Big Picture is already there when the note comes, the notice waits; that part is handled (D-386). The notice stays in the desktop's list, and the Updates page shows the skipped version. The crash notice stays until closed and comes back. KI-431 (i) names a similar limit only for the disk warnings.

### DB-21 A restart from the dashboard does not let open programs ask about unsaved work, unlike the restart in the start menu

low, now and then, read in the code, 0.1.10 has it

- **When:** One person, an editor or drawing program with unsaved changes behind the dashboard. Press "Restart now..." on Updates or a mode button, and confirm.
- **What happens:** The dashboard warns "The PC restarts right away. Save your work first." and then runs systemctl reboot, which ends the programs from outside. By the base's programs, a restart from the start menu closes the windows first, so an editor can ask and stop it.
- **Smallest repair:** For the restart on Updates and after going back, call org.kde.Shutdown logoutAndReboot on the session bus, and use systemctl reboot only when nobody answers there. For a change of the mode do the same after root has set the choice, and take the choice for General mode back when the person stops the restart.
- **Test:** VM with Plasma: unsaved text in Kate, restart once from the start menu and once from the dashboard, and compare. UNIT: which call the button makes, and the fallback without Plasma.
- **Seen in:** src/tgos/dashboard/updates.py:22 RESTART_COMMAND = ["/usr/bin/systemctl", "reboot"], run at app.py:1413; src/tgos/mode.py:376-378 runs `systemctl reboot` as root. In the base (Plasma 6.8.4) closeWaylandWindows stands in /usr/bin/ksmserver, /usr/bin/plasma-shutdown and libkwin.so.6 only, that is on Plasma's own way out (org.kde.Shutdown with logoutAndReboot; org.kde.LogoutPrompt). plasma-ksmserver.service and plasma-kwin_wayland.service have no ExecStop=, and the string PrepareForShutdown is in none of ksmserver, plasma-shutdown and kwin_wayland, so nothing found there asks the windows when logind restarts the PC. Not run with a real desktop. Both questions of the dashboard say "The PC restarts right away. Save your work first.", with Cancel as the default (app.py:1312-1335, 1395-1398). v0.1.10 does the same (updates.py:22, app.py:868, 934, 959). No record names it.

### DB-32 Turning the crash notices on or off makes the page Problems jump away from the button when there are several reports

low, now and then, shown by a run, new since 0.1.10

- **When:** Page Problems with several reports. Scroll to the end and press "Turn these notices off" or "on".
- **What happens:** With enough reports to scroll, a press builds the page again: it jumps up, the button and its new sentence leave the screen, and the focus moves to a text. No message says that it worked, though the setting is saved.
- **Smallest repair:** In on_game_notices remember the scroll value and call go_back_to afterward, as look_for_reports does, and show a short message such as "Notices are off".
- **Test:** UNIT with GTK under Xvfb: seven reports, window 1000x620, the scroll value before and after the press. Without GTK: the stand-in window must get go_back_to and one toast.
- **Seen in:** Ran the dev app.py with the base's GTK under Xvfb, seven saved reports, window 1000x620: 'before: scroll 460 of 460 ... button on the screen: True', after the press 'scroll 94 of 442 button Turn these notices on | on the screen: False | focus Label | toasts []'. At 1280x900 with seven reports: 174 to 94, button off the screen. With one report at 1280x900 nothing scrolls and the changed button stays in view. Cause: src/tgos/dashboard/app.py:1110-1116 calls render_page('problems') without go_back_to, which look_for_reports (app.py:503) does. The button is not in v0.1.10.

### DB-33 The dashboard's help for commands doesn't say how to paste one into Konsole

low, now and then, shown by a run, new since 0.1.10

- **When:** Simple view: a card names a command. The person marks and copies it, opens Konsole as the help says, and presses Ctrl+V.
- **What happens:** A card names a command, and the entry "The commands" says to type it and press Enter. Somebody who copied it and presses Ctrl+V in Konsole gets nothing; only the help page on the web says to use the button Paste.
- **Smallest repair:** Add to KONSOLE_HELP: "To paste a command that you copied, use the window's Paste button (Ctrl+V doesn't work there)."
- **Test:** UNIT: the text of KONSOLE_HELP names how to paste, with the same button as the help page.
- **Seen in:** Ran a scratch folder: the text of KONSOLE_HELP is printed whole and 'paste named: False' (src/tgos/dashboard/simple.py:40-42). The only other word about pasting in the dashboard is the toast after "Copy this report" (app.py:1108). docs/when-something-goes-wrong.md:19 and docs/install-and-recovery.md:361-362 do say how to paste, and the page Updates links to the first. v0.1.10's dashboard has no help entry about Konsole, so the entry is new.

### DB-39 System Settings asks for an administrator's password when an ordinary account changes its own password, and no page names `passwd`

low, now and then, read in the code, 0.1.10 has it

- **When:** A child or second person was given a first password. They open System Settings, Users, Change Password.
- **What happens:** An account without administrator rights presses Change Password in System Settings and is asked for an administrator's password, not its own. `passwd` in Konsole should do it, but no text of TGOS says so. The harm is small: whoever set the first password is normally an administrator, who can reach the account anyway.
- **Smallest repair:** One line in the guide where accounts are named: 'To change your own password, open Konsole and run `passwd`.'
- **Test:** VM: an account outside wheel changes its password once in System Settings (note which password is asked for) and once with `passwd`, then logs in with the new one.
- **Seen in:** base usr/share/polkit-1/actions/org.freedesktop.accounts.policy, read with a parser: 'org.freedesktop.accounts.change-own-password [allow_any auth_admin, allow_inactive auth_admin, allow_active auth_admin]'; accounts-daemon holds that action's name. No rule in the base's rules.d or in image/files/usr/share/polkit-1/rules.d names accounts; the administrators are unix-group:wheel (50-default.rules). /usr/bin/passwd keeps its setuid bit in the base, and image/build/root-programs.py:60 keeps it with 'a person changes the own password'. grep in docs/install-and-recovery.md, docs/when-something-goes-wrong.md and README.md finds no word about changing a password. Not run in the settings window or with passwd. v0.1.10 changes none of this either; its older base was not unpacked here.

### DB-40 An account without administrator rights learns only after the press that "Go back" and the mode buttons need an administrator

low, now and then, shown by a run, 0.1.10 has it

- **When:** A child's or guest's account outside wheel logs in after an update, a crash or a failed update, reads the notice, opens the dashboard and follows it.
- **What happens:** The notices about updates come to every account, and the one after an update promises that the page Updates "lets you do it". For a person outside the group wheel the button leads to a password window for somebody else, and nothing says so beforehand; nothing is changed and the refusal then names an administrator.
- **Smallest repair:** Put one sentence beside "Go back" and the mode buttons for everybody: "This asks for the password of an administrator on this PC." In the notice write "says whether this PC can go back, and how". That needs no look at the groups.
- **Test:** UNIT: the pages Overview (General mode) and Updates (going back possible) name the administrator before a press, and the text of the kind 'updated' does not promise more.
- **Seen in:** Ran the dev app.py (base GTK) in General mode with a way back: 'overview | buttons: [(Restart into Protected Gaming Mode..., True)] | lines that name an administrator: []'; on Updates 'Go back to TGOS 0.1.10...' is active, and no line says that it needs an administrator. update_notice_for(updated): 'It says whether this PC can go back, and lets you do it.' grep over src/tgos and the helpers finds nothing that looks at the person's groups. After the press the password window offers only administrators (real polkitd, see DB-24), and WHY_NOT['password'] in simple.py:818 names an administrator. The part about sudo commands was repaired in E-760 (simple.py:41; evidence/error-messages/README.md:207). D-155 decided on purpose that going back needs an administrator. Same buttons and sentence in v0.1.10.

### DB-44 Searching the start menu for 'update', 'crash', 'problem' or 'version' does not find the dashboard

low, now and then, shown by a run, 0.1.10 has it

- **When:** Type update, crash, problem, game or version into the start menu. Or look at the entries in Autostart.
- **What happens:** The entry has only technical keywords and a technical description, so the everyday words for its pages Updates and Problems do not lead to it. Two entries that the desktop does not show carry record numbers in their descriptions.
- **Smallest repair:** Add the keywords update, go back, version, problem, crash, game and security to org.tgos.Dashboard.desktop, write the description in plain words, and take the record numbers out of the two notice entries.
- **Test:** UNIT: read the installed entries, look for these words and for 'E-' or 'D-' numbers. VM: type update, crash and problem into the start menu and see the dashboard in the list.
- **Seen in:** Read packaging/dashboard/org.tgos.Dashboard.desktop with a small program: 'update -> in no field, crash -> in no field, problem -> in no field, version -> in no field, game -> [Comment]'. The start menu's search module in the base (krunner_services.so) reads the comment too (it imports KService::comment), so 'game' probably does find it. 'update' finds Bazzite's 'System Updater' (io.github.rfrench3.bazzite-updater.desktop), a right place for loading an update, but not for going back. The record numbers are in LoginNotice.desktop:4 (E-135) and UpdateNotice.desktop:4 (E-222, E-311), but the claim that the Autostart page shows them is not supported: kcm_autostart.so imports only QStandardPaths::writableLocation, so it reads the person's own folder and not /etc/xdg/autostart. The search itself was not run. v0.1.10 has the same three files.

### DB-45 A notice that comes due while the screen is locked is sent behind the lock, runs out after a minute and counts as told

low, now and then, shown by a run, 0.1.10 has it

- **When:** The person locks the screen with a game running or right after the login, and an ordinary notice becomes due: the game ends, or the wait for a free screen ends ("TGOS went back", "was updated", "couldn't install the last update").
- **What happens:** Plasma does not hold notices back while the screen is locked, so TGOS sends one that was waiting, for example when a player locks the PC in the middle of a game, and notes it as told. After 60 s it has left the screen unseen and stands only in Plasma's list; the pages Updates and Problems still have the facts.
- **Smallest repair:** In held() and in tgos-show-notice also count org.freedesktop.ScreenSaver GetActive == true as "not now", so that two free looks mean an unlocked screen.
- **Test:** UNIT: a stand-in bus with Inhibited false and GetActive true: nothing is sent and no mark is made until GetActive is false. The base's Plasma in a container without --no-lockscreen: Lock, tell(), look for the mark.
- **Seen in:** Ran dev's notice.tell() on the base's Plasma 6.8.4 with its real lock (a scratch folder; kwin_wayland --virtual without --no-lockscreen, time on the screen cut to 6 s): "7.3 locked: Inhibited (False,) GetActive (True,)", "7.5 the mark says TOLD; GetActive (True,)", "21.4 14 s later, still locked: GetActive (True,) Inhibited (False,)". Code: src/tgos/dashboard/notice.py:260-270 and 289-293 ask only Inhibited, 324-325 makes the mark; image/files/usr/libexec/tgos/tgos-show-notice:9-14 is the same. Plasma's own QML (org.kde.plasma.notifications.so, checkInhibition) counts Do Not Disturb, programs that ask for it, a full screen and mirrored screens, not the lock. It goes against D-386, item 2 (told only when it was on the screen), and neither D-386 nor KI-431 names it. Crash notices stay until they are closed, so they should still be there after the unlock (not run). v0.1.10's show() does not wait at all, so it has it too. What the glass shows during the lock was not seen.

### DB-12 While a question, a message or a password window is open, the dashboard's page behind it keeps an old result and an age that stands still

low, rare, shown by a run, 0.1.10 has it

- **When:** Press a mode button and leave the question or the password window open (the window "About" does it too). Meanwhile root's check writes "not met".
- **What happens:** With a small window open or an action running, watch() does nothing, so a new 'not met' does not show and 'Last checked 0 s ago' does not move on, for as long as the window stays open. Within ten seconds after it is closed the page is right.
- **Smallest repair:** In watch(), go on with reload() or at least tell_ages() while only a dialog is open, and hold back only the automatic check (on_refresh), which is what the guard was made for. Change the assertion in tests/test_dashboard_window.py:491 with it.
- **Test:** UNIT with the stand-in and once with real GTK: open the question, replace the result with 'not met', wait 15 s, read the headline and the age; the question must still be open and must still work.
- **Seen in:** Ran the real window (the base's GTK 4.24 and libadwaita 1.10 in an overlay, Xvfb). Mode question open, then status.json replaced by a 'not met' result at 3 s: '[27.0s] 24 s later: This PC passed the checks | Last checked 0 s ago. dialog=True'; 11 s after closing the question: 'This PC doesn't meet the security requirements'. Without a question the page had changed at the next look, 11 s later. Code: src/tgos/dashboard/app.py:487 (watch) and app.py:470-476 (on_return). It is deliberate and pinned: tests/test_dashboard_window.py:491 '# not behind an open question'; the reason stands in on_return's docstring. v0.1.10 has the same guard in watch(). KI-205 and KI-414 do not name this rest. Corrections: root's check writes a new file only after sleep, on request or from a terminal, and few checks can change within one start, so a hidden change for the worse is rare. The frozen age is the ordinary effect.

### DB-15 In General mode with another fault that a restart does not repair, the login notice and `tgos status` say that a restart is enough to play

low, rare, shown by a run, new since 0.1.10

- **When:** General mode runs, and a check fails that a restart doesn't repair: IOMMU off in the BIOS, an unsigned driver, an added kernel parameter, a start record that doesn't match.
- **What happens:** General mode runs and Secure Boot or the IOMMU is off in the BIOS, or a start option was added. The notice and the end of `tgos status` promise that a restart is enough, while the dashboard says to fix one thing first; after that one restart the next notice names the fault correctly. A start record that does not match is a weaker example, because its own advice also begins with one restart.
- **Smallest repair:** In notice_for(), when whygame.read_checks() has failed checks outside OF_THE_MODE or with _more_than_a_restart(), add one sentence: 'A restart doesn't fix NAME: the TGOS Security Dashboard says what to do.'
- **Test:** UNIT: notice_for() for General mode with the IOMMU off, with Secure Boot off and with mitigations=off names the check; plain General mode keeps today's text.
- **Seen in:** Ran notice_for() and simple.build() on the project's own test states. 'General mode, IOMMU off in the BIOS': notice '... To play them, restart the PC: that takes you back to Protected Gaming Mode.'; dashboard '1 thing needs your attention: see below. Fix that, then restart into Protected Gaming Mode to play them.' (IO-1). The same with Secure Boot off and with mitigations=off. cli._in_short() ends `tgos status` with the notice's text. After the restart the next login notice is right: 'Not met: the memory protection (IOMMU). ...'. Code: src/tgos/dashboard/notice.py:104-106, src/tgos/cli.py:167-175. `tgos why` already separates this (src/tgos/whygame.py:612-613). v0.1.10's notice also returned early in General mode, but said only 'the next start is Protected Gaming Mode' and promised no play; it had no simple view and no such end of `tgos status`.

### DB-16 On a small screen a notice that waits behind two others that stay counts as told, and is lost when the session ends

low, rare, shown by a run, 0.1.10 has it

- **When:** A logical screen of 1280x720 (1080p at 150 %, a TV). At the login come two notices that stay (failing disk, two equal disks) plus a crash, an update that went back, a failed check or btrfs errors. The person leaves the two open or shuts down.
- **What happens:** At a logical 1280x720 Plasma shows two notices and keeps the rest waiting until one is closed, but TGOS notes them as told when Plasma accepts them. If the person leaves two that stay open (a failing disk with a second equal disk, or with a crash) and shuts down, the others never come again; the pages Problems and Updates still have the facts of a crash and of a version that went back.
- **Smallest repair:** Note a notice as told at NotificationClosed or ActionInvoked, not when Notify returns. In a run Plasma sent NotificationClosed (reason 1) for a notice with a time only after it had been on the screen, and none while it was hidden. tgos-show-notice needs `notify-send --wait` or the same signal; correct the sentence in evidence/error-messages/README.md.
- **Test:** UNIT: a stand-in for the notification service that never sends NotificationClosed; crash-told and the mark must not exist afterward. VM or container: the base's Plasma at 1280x720 with two urgent notices, then --crash-notice and --update-notice, then end the session.
- **Seen in:** Ran the base's own KWin and Plasma 6.8.4 headless at 1280x720 with TGOS's real tgos-show-notice and notice.py. Two urgent disk notices plus a crash and a 'went back': '[16.0 s] TGOS counts as told: This PC crashed and had to restart', '[16.1 s] TGOS counts as told: TGOS went back to the previous version', then 'POPUPS 2', both crit=true, unchanged 6 s later; crash-told was written and update-notice.json deleted. One urgent notice plus the crash is enough to hide 'went back'. After one was closed the next came up, so within the session they wait. 1920x1080 with six notices: 'POPUPS 4'. Cause: notice.py calls on_sent() as soon as Notify returns; positionPopups() in Plasma's applet uses popupMaximumScreenFill 0.8. evidence/error-messages/README.md:230 says 'the others wait and none is lost', which is not true once the session ends. Neighbors in earlier rounds, not the same case: CR-34, CR-69, UI-04. v0.1.10 sets its mark even before it sends (notice.py, tell()).

### DB-18 With 'Do Not Disturb' left on for good, the notice that data came back damaged never appears, and no page of the dashboard shows it

low, rare, shown by a run, new since 0.1.10

- **When:** The person once pressed Do Not Disturb (Plasma stores it for one year). Weeks later the PC crashes, updates fail for two weeks, data came back damaged, or an update went back.
- **What happens:** Plasma's 'Do Not Disturb' stays on for weeks and btrfs counts read errors or damaged data. TGOS waits six hours, puts the notice into Plasma's list, does not note it as told and starts again, and the dashboard says nothing about the disk.
- **Smallest repair:** Show disk errors and a disk's warning signs as one line in the dashboard, read from the same counts that tgos-disk-health uses. That also helps in the Steam session, which has no notices.
- **Test:** UNIT: a stand-in /sys with counted errors gives a line in the dashboard's view while Inhibited stays true. Container: the base's Plasma with Until ahead, three rounds with the wait cut short.
- **Seen in:** Run in the base's Plasma 6.8.4 with [DoNotDisturb] Until one year ahead and the six hours cut short (a scratch folder dnd): Inhibited 'b true'; 'ordinary disk notice rc 1'; 'WIN ordinary end' (no window for login, update, crash or damaged data); the critical one: 'WIN critical critical plasmashell 332x90'; no told marks, only update-notice.json kept for the next start. Most of this is decided: D-386 (docs/decisions.md:8172) says that 'Do Not Disturb' for longer than six hours leaves the notice to the next login, and rejects waiting without an end; D-395 item 7 says the same for disk errors. The person asked for silence, urgent notices come through, a crash stands on the page Problems, and updates that fail stand on the page Updates. What no record names: with the setting on for good the next login never helps, and disk errors and damaged data have no page (nothing in src/tgos reads disk-errors.json or disk-health.json).

### DB-19 A crash or a switch-off from heat is not told when the next login is more than seven days later

low, rare, shown by a run, new since 0.1.10

- **When:** Saturday 22:00 the PC switches off for heat or crashes. The next login is on the following Saturday at 22:30, or after a holiday.
- **What happens:** The PC goes off, nobody logs in again that evening, and the next login is more than 7 times 24 hours later: no notice comes. The report stays on the page Problems for up to 90 days, and whoever starts the PC again on the same day is told.
- **Smallest repair:** For heat and hardware errors use 30 days in place of seven; the text already names the day where it is known. The list crash-told keeps each one from being told twice.
- **Test:** UNIT: crash_notice_for() with a too_hot report of 8 days that is not in crash-told: a notice; with its id in crash-told: none; an ordinary crash of 8 days: as decided.
- **Seen in:** Ran crash_notice_for() of src/tgos/dashboard/notice.py: too_hot, machine_check and a panic at 6.98 days give their notice, at 7.02 and 8 days 'None'. CRASH_DAYS = 7 at notice.py:63, used at line 475. D-251 item 1 decides 'up to seven days old' and does not name this consequence. The claim is overdrawn: 'a weekly player never learns' needs every such evening to end without another login and every gap to be longer than seven days. v0.1.10 has no notice and no report about a crash.

### DB-20 The mode buttons and their question do not say that an update is loading, while the page Updates hides its restart button for it

low, rare, shown by a run, 0.1.10 has it

- **When:** An update is loading (the daily one or `ujust update`). On the page Overview or in the menu, choose the other mode and confirm. Also an update that starts while the restart question of Updates is open: `_restart` does not look again.
- **What happens:** When an update is being loaded, the menu entry and the button for the other mode restart the PC after a question that does not mention the update. The update is stopped and the daily update loads it again later; the shutdown takes seconds, in some cases about 24 s.
- **Smallest repair:** Before the question, ask tgos-failed-updates status --json, and when it says updating add one sentence to the question: an update is loading, it is stopped by the restart and comes again. Look once more in _restart().
- **Test:** UNIT: updating=true, press the mode button and read the question; an update that begins while the restart question is open. VM: start `ujust update`, change the mode, measure the shutdown and see the update arrive the next day.
- **Seen in:** Ran the real window with stand-ins for tgos-failed-updates (updating: true), pkexec and systemctl. Output: 'Updates page: updating = True | An update is running right now.' without a restart button, then 'menu entry Restart into General mode enabled: True', the question says only 'The PC restarts right away. Save your work first...', then 'STUB pkexec /usr/libexec/tgos/tgos-mode general --reboot'. src/tgos/dashboard/updates.py:137 is the only place that looks; app.py:1312-1346 (on_mode), app.py:1400-1413 (_restart) and src/tgos/mode.py:378 do not. Overdrawn: the wait of up to 600 s. The drop-in 30-tgos-update-kargs.conf says uupd catches no signal and only a running change of kernel parameters is waited for, and evidence/fixes/update-stopped/README.md:47-57 measured 2 to 24 s for restarts during an update. The restart itself is on record as harmless with 0.9's repair (release-criteria-0.9.md 12.5, KI-285: none of 174 stops and restarts did harm). In 0.1.9 and 0.1.10 KI-285 can make the disk read-only until the next start.

### DB-22 `ujust check-game-drives` offers chown also for a library that belongs to another person on the PC

low, rare, shown by a run, 0.1.10 has it

- **When:** Two accounts share a drive for games. The folder belongs to the first. The second adds it in Steam and runs `ujust check-game-drives`.
- **What happens:** A second account has a library in its Steam list that belongs to the first one. The check says that a drive mounted by root belongs to root and offers `sudo chown "$USER"`; after that the first person gets the same advice, and the second one is told "Nothing wrong found" although the games' folder below still refuses to be written.
- **Smallest repair:** Look at os.stat(folder).st_uid. For an owner of 1000 or more who isn't the caller, say that the folder belongs to another person on this PC and that each person needs a library folder of their own, without chown. Look at steamapps too when judging whether the person can write.
- **Test:** UNIT (as root in the lab, or with a stand-in for os.stat): owner 1000 and caller 1001 gives no chown; owner root gives chown; a top folder of one's own with a steamapps folder of somebody else is a PROBLEM.
- **Seen in:** Own run of a copy of tgos-game-drives as 1001 on a folder of 1000: "PROBLEM: You cannot write in this folder ... A drive that was mounted by root belongs to root; the owner of the folder can be changed with `sudo chown "$USER" ...` (it changes this folder only, not what is in it)." After the chown, as 1001: "Nothing wrong found.", but "touch: cannot touch '.../steamapps/x': Permission denied"; as 1000: the same PROBLEM with the same advice. Code: image/files/usr/libexec/tgos/tgos-game-drives:172-174; it never looks at the owner. Overdrawn: chown is not recursive, so the first person can still write in steamapps (run: "first-can-still-write-in-steamapps") and loses only the top folder; the command needs an administrator's password; whether Steam lets the second account add a folder that it cannot write in was not tried. v0.1.10 has the same advice with another ending. KI-76 names other limits, not this one.

### DB-24 The button back to Protected Gaming Mode asks an ordinary account for an administrator's password, and its messages don't say that a normal restart does the same

low, rare, shown by a run, 0.1.10 has it

- **When:** An administrator started General mode. A child's or guest's account presses "Restart into Protected Gaming Mode...".
- **What happens:** A person without administrator rights who presses "Restart into Protected Gaming Mode..." in General mode is refused and told to type an administrator's password carefully. A restart from the start menu needs no password and leads there too; the notice at the login says so, the button and its refusal don't.
- **Smallest repair:** Add to the text for a refused and for a closed password window, when the target is Protected Gaming Mode: "Restarting the PC from the start menu normally takes you back too." Leave the password as it is: it guards the change that root makes.
- **Test:** UNIT: did_not_work('protected', 'password' and 'cancelled', ...) names the plain restart. By hand with the real polkitd: evidence/together/by-hand, a person outside wheel.
- **Seen in:** Ran the project's own rig (evidence/together/by-hand/polkit_pc.py, the real polkitd) with the base's login1 policy and rules added, for 'ben' outside wheel at the screen: `tgos-mode protected` offered 'people': ['anna', 'carl'], 'ben's own password accepted: False', answer 127 'Not authorized.'; 'org.freedesktop.login1.reboot yes', 'reboot-multiple-sessions yes'. The refusal text from simple.did_not_work: 'It needs the password of an administrator on this PC. Try again, and type it carefully.' The question before it names no administrator and no plain restart. What already helps: the notice at every login in General mode says 'To play them, restart the PC: that takes you back to Protected Gaming Mode' (notice.py, notice_for), and so does docs/when-something-goes-wrong.md:71, 169, 193. v0.1.10 has the same button and policy (auth_admin_keep there).

### DB-25 With a font of 14 pt or more in a narrowed window, the names of the pages are cut and the bar at the bottom doesn't come

low, rare, shown by a run, 0.1.10 has it

- **When:** KDE's general font at 14, 16 or 20 pt, the window at its ordinary size or 900 to 1100 px wide.
- **What happens:** KDE's general font is 14 pt or larger and the window is made narrower than usual, or the Advanced view is open at the ordinary size. Names of pages end in "..." beside their icons, because the limit for the bar at the bottom ignores the font's size.
- **Smallest repair:** Multiply the numbers in NARROW by the font's size over the ordinary one when the condition is set, and set it again when gtk-font-name changes.
- **Test:** UNIT on a virtual screen: 'Noto Sans 14' and 'Noto Sans 20' at 900, 1100 and 1280 px in both views; no name is shortened, or the bar at the bottom is shown.
- **Seen in:** Ran the window on the base's Plasma, GTK and libadwaita 1.10, a fresh start for each size (a scratch folder, case font, with pictures). Simple view: 'Noto Sans 14 window 900x800 ... bottom bar False | cut: [Overview, Problems]', 'Noto Sans 20 window 1100x800 ... cut: [Overview, Problems]', 'Noto Sans 20 window 900x800 ... cut: [Overview, Games, Updates, Problems]'. At the ordinary 1280 px the simple view cut nothing at 14, 16 and 20 pt. Advanced view at 1280 px: 14 pt cuts 'Attestation', 16 pt cuts 'All checks' and 'Attestation'. The word Advanced beside the switch was whole in every run, so that part of the claim is not confirmed. Cause: NARROW in app.py:47 is in sp, which does not follow the font's size. v0.1.10 cuts names too: 14 pt at 900 px 'Overview, All checks, Attestation'.

### DB-26 If the disk stops saving in the seconds after a game's end, the notice blames the game and does not say why the report couldn't be saved

low, rare, shown by a run, new since 0.1.10

- **When:** The home folder becomes read-only while a game runs. The game ends with an error in its first minute, or crashes.
- **What happens:** A game ends with an error and the home folder turns read-only within about ten seconds after it. The notice advises to check the game's files and says only 'The report couldn't be saved'; a game that still runs when the disk stops gets no notice at all, and the urgent one about the disk follows within about 11 minutes.
- **Smallest repair:** In whygame.check(), when saving fails with EROFS, start tgos-disk-errors.service with --no-block and leave the game's notice out. That gives the urgent notice at once.
- **Test:** UNIT: check() with a log that holds the game's end and a home folder on a read-only mount: no notice about the game, and the disk check is started.
- **Seen in:** The trigger as claimed does not lead to the notice. Run on a real btrfs on a loop device whose disk stopped taking writes (a scratch folder, t/db26.py): 'home read-only: True', 'Steam's end line for the game that ran: Read-only file system', 'ends that the watcher hands over for the game that ran: []'. TGOS learns of a game's end only from the launchers' logs, which lie in the home folder (gamelogs.steam_logs, whygame.epic_logs), and btrfs refuses a line also to a file that is already open. What is left: for a game whose end was logged before the disk stopped, check() gave 'closed after 40 seconds with an error (code 1)' with 'Start it again. If it keeps happening, check the game's files in Steam. ... The report couldn't be saved.' and no reason (whygame.py:1325-1329 knows only a wrong clock and a full disk). The watcher judges a game about 6 to 9 seconds after its end (SETTLE 6, STEP 3), so the disk has to stop within that time. The up to 11 minutes before the urgent notice are true and follow from the ten minutes decided in D-395 item 2. v0.1.10 has no such notice.

### DB-27 Closing the dashboard's window right after the password of a mode change cancels the restart without a word

low, rare, shown by a run, new since 0.1.10

- **When:** Press a mode button or "Go back", type the password, and close the window while the spinner turns.
- **What happens:** The window is closed in the seconds between the password and the restart. The mode program then cannot print, takes the choice of General mode back and does not restart; going back a version is finished all the same, and only the question 'Restart now?' is missing.
- **Smallest repair:** Keep the application alive with hold() until the running command has ended and send the result as a notice if the window is gone. In mode.py, treat a reader that is gone (BrokenPipeError) unlike a full disk and go on with the restart.
- **Test:** UNIT: cli_main general and protected with --reboot and a closed output pipe: the restart is asked for; with /dev/full: as today. VM once: type the password, close the window at once.
- **Seen in:** Ran `tgos mode general --reboot` and `protected --reboot` of a copy against the tests' made-up /boot with a stand-in for systemctl. Window open: ['REBOOT', 'rc=0']. Output pipe closed: ['rc=1'], no REBOOT, and General mode is not left selected ({'boot_success': '1'}). With v0.1.10's mode.py the restart comes in both cases, so this half is new (src/tgos/mode.py:365-373). A run of the kernel calls showed that the parent-death signal is cleared when the group changes to root, so the program lives on after the window. No close-request handler or hold() in src/tgos/dashboard/app.py. Correction for going back (read, tgos-failed-updates:2371-2447): all is saved before the first print; the question had already said 'From the next restart on, this PC runs TGOS X' (updates.py, question()), and the page Updates then says 'Done already'. So no version starts that nobody had announced.

### DB-28 With a screen reader, the Tab key never reaches the dashboard's headline, the age of the result, or the sentence that an update failed

low, rare, shown by a run, 0.1.10 has it

- **When:** Orca is on. Press Tab through the dashboard with Secure Boot or IOMMU off, or through Updates after a failed update.
- **What happens:** Tab goes from button to button and through the rows, which do name each failed check and its repair, but it passes over the headline with the overall result and, on Updates, over every sentence about the state of updates. A blind player has to know Orca's keys for reading the whole window to hear them.
- **Smallest repair:** Give 'Check now' and the round check button a described-by relation to the headline and its sentence, and make the first card's labels on both pages focusable (or announce the headline after a check with Gtk.Accessible.announce).
- **Test:** UNIT with Xvfb and an AT-SPI listener: Tab through Overview and Updates, and expect the headline, the age and the failed update among the texts or descriptions that got the focus. Once by ear with Orca on real hardware.
- **Seen in:** Ran the real window with AT-SPI and moved the focus with Tab. Secure Boot and IOMMU off: the focus reached 'Check this PC again', the tab, the switch, the menu, 'Check now', then the rows 'Secure Boot is off or not set up' and 'Devices could read the PC's memory freely', each with its text 'What to do: ...'. So the claim that Orca never says what is wrong is refuted. Never focused: the headline, the sentence below it and 'Last checked'. Updates page: only 'What's new in this version', 'Go back to TGOS 0.1.8...', the help link and the row 'None' were focused; 'The last update did not work: the disk was full. Delete a game.' was not. All these texts are on the accessibility bus as labels that are showing ('TREE label This PC doesn't meet the security requirements showing'), so Orca's flat review, which the base has (orca/flat_review.py), can reach them; Orca itself was not run. Code: app.py:94-107 (label), 675-695, 966-1016; no update_relation or announce in app.py except row names at :218. evidence/simple-dashboard/README.md:54 says only that a screen reader is untested.

### DB-29 After "Check now" a screen reader is told that the check ran, not what it found

low, rare, shown by a run, 0.1.10 has it

- **When:** Orca is on. Press "Check now" and wait until the check has ended.
- **What happens:** The page is built again, the focus moves to the button in the header, and the only announcement is "This PC was checked again." A person who does not see the page has to go back into it to find the new headline.
- **Smallest repair:** Put the new headline into the toast in on_refresh's done(), for example f"Checked: {self.simple.title}."; the toast is announced already.
- **Test:** UNIT: on_refresh() with a result that is met and one that is not; the toast contains simple.title of the new model.
- **Seen in:** Ran dev's real window with an AT-SPI listener beside it (a scratch folder, lis.py). After "--- press" on 'Check now' and a check that found a PC that does not meet the requirements, the only announcement was: "AT-SPI object:announcement | role grouping | name '' | 'A toast appeared: This PC was checked again.'", and the focus had gone to "role button | name 'Check this PC again'". Code: src/tgos/dashboard/app.py:1283 (the text of the toast) and 612 (refresh_btn.grab_focus()). Orca itself was not run. v0.1.10 announces no result either (its app.py:835 toasts the message of the refresh). evidence/simple-dashboard/README.md:54 only says that a speaking screen reader is untested; UI-18 of round 4 names the moved focus, not the missing result.

### DB-30 Nothing in the build notices if Bazzite changes the recipe on which the dashboard's steps for the blue screen rest

low, rare, read in the code, new since 0.1.10

- **When:** A later base changes the recipe enroll-secure-boot-key: its line `sudo mokutil --timeout -1`, the password universalblue, or its name.
- **What happens:** The steps are right with today's pinned base. If a later base drops `mokutil --timeout -1` from the recipe, the first screen waits 10 seconds for any key: the arrow key is then used up, or the time runs out and the request is gone, and no check of TGOS would have said so.
- **Smallest repair:** Add a check to the build beside the one for check-anticheat (build.sh:475): `ujust --show enroll-secure-boot-key` must hold `mokutil --timeout -1` and `universalblue`. Add to the help text: "If it counts down, press any key first."
- **Test:** UNIT: run the check on a copy of the recipe without the timeout line, with another password and with another name; each must stop the build. The recipe of today must pass.
- **Seen in:** src/tgos/dashboard/simple.py:32-35 describes fixed key presses; base usr/share/ublue-os/just/00-default.just:32-38 has the name, `sudo mokutil --timeout -1` and the password today. grep over image/build, tests, lab, tools and .github: no check reads that recipe (rollback-check.py and homebrew-owner.py read other things in the .just files; tests/test_installer.py:495 is about the lab's kickstart). shim 16.1's MokManager.c (the base ships 16.1-7): draw_countdown() starts with timeout = 10, reads MokTimeout and deletes it; check_mok_request() deletes MokNew when it reads it. Overdrawn: the base is pinned by its digest and changes only with a new TGOS version; the recipe itself prints the password; the help text says to run the command again if the blue screen was left; the installer has its own `mokutil --timeout -1` (image/installer/interactive.ks:37) and does not depend on the recipe; TGOS fails to start only if the person then also turns Secure Boot on without the key, and since 0.1.8 the boot menu leads back to the key. The dashboard's text is new since v0.1.10, whose guide rests on the same recipe (section 7.2).

### DB-34 After about ten checks within a minute, 'Check now' says to restart the PC and to report a fault, although waiting a minute is enough

low, rare, shown by a run, new since 0.1.10

- **When:** Press "Check now" or Refresh about eleven times in a minute; the window's own checks and those of another account count too. One check takes about 0.3 s.
- **What happens:** Somebody presses 'Check now' about ten times in a minute, and systemd refuses the next start of tgos-status.service. The window says that the check didn't finish and advises a restart and a report; the real reason stands only in the technical line below.
- **Smallest repair:** In actions._unit_failed() recognize 'attempted too often' (systemctl of the base's systemd 262 says exactly that) and return a why of its own, with the text 'This PC was checked many times just now. Wait a minute, then press Check now again.'
- **Test:** UNIT: a CommandResult with exit code 1 and systemctl's text 'attempted too often' gives the new sentence, and other failures keep the old one. VM: eleven presses in a minute.
- **Seen in:** Run with the base's own systemd 262 as a user manager in namespaces of its own, a stand-in unit with StartLimitIntervalSec=60 and StartLimitBurst=10 as in packaging/dashboard/tgos-status.service:23-24, and the trigger's own flags: presses 1 to 9 'rc 0', presses 10 to 12 'rc 1: Job for tgos-status.service failed because start of the service was attempted too often' (the unit's own start at the beginning counts as one). An 'rc 1' result (text of systemd 255) put into actions.interpret_refresh() and simple.did_not_work() gave 'The check didn't finish. Restart the PC and try again. If this comes back, report it to TGOS.', and below it 'In technical words: tgos-status.service failed (exit 1) ...'. _unit_failed() (actions.py:132-141) treats every such failure alike. The dashboard takes no second press while a check runs (app.py, on_refresh: 'if self.busy'), so it takes about ten finished checks within a minute. v0.1.10 has the limit too, but its window only said that the unit failed, without the advice to restart and report.

### DB-35 A required check without an answer is called 'Not met' by the login notice and the last lines of tgos status, while the page says 'couldn't be fully checked'

low, rare, shown by a run, 0.1.10 has it

- **When:** One required check has the state `unknown`, and none failed.
- **What happens:** One required check is unknown and none failed. The dashboard says 'This PC couldn't be fully checked', the login notice and the end of `tgos status` say 'This PC doesn't meet the anti-cheat requirements. Not met: ...'.
- **Smallest repair:** When nothing failed, use the page's title and 'Couldn't be checked: ...' in notice_for(). When both kinds are there, name only the failed ones after 'Not met'.
- **Test:** UNIT: for each counted check, once as unverified and once as not_evaluated with an empty failing: the title of the notice equals that of the page, and 'Not met' is not in it.
- **Seen in:** Ran notice_for() and simple.build() on the same made-up result. K-5 unknown, failing [], unverified ['K-5']: page "This PC couldn't be fully checked | Couldn't be checked: ...", notice "This PC doesn't meet the anti-cheat requirements | Not met: the guard for system programs." The same for SB-2, IO-1 and TPM-1; for PM-2 the title is 'doesn't meet the security requirements'. notice.py:99-115 joins failing, unverified and not_evaluated; cli.py:167-175 prints the same words, although cli.py:37-38 says 'Not proven, and that counts as not met' above. v0.1.10's notice says 'Not met: K-5 (BPF LSM is active)' too, but its dashboard said NOT MET as well, so the contradiction is new. By D-009 such a check does count as not met, and the notice sends the person to the page that has the right step.

### DB-36 The button in the line 'The last security check is old' does nothing and says nothing while another action runs

low, rare, shown by a run, 0.1.10 has it

- **When:** The result is old, so the line above the pages offers "Check now". Start "Go back" (or leave its password window open), then press "Check now" in that line.
- **What happens:** With an old result and another action running, for example Go back with its password window open, the line above the pages still offers an active 'Check now'. A press has no effect and no answer, while the round check button beside it is gray.
- **Smallest repair:** In render(), take the button out of the line while busy (set_button_label with an empty text), or let a press while busy show the toast with upd.BUSY.
- **Test:** UNIT: set busy with an old result, press the button of the line, and expect a message or no button. The stand-in for GTK in tests/test_dashboard_window.py is enough.
- **Seen in:** Ran the real window with an old result on the page Updates and Go back's password window open: 'line above the pages: True The last security check is old. button: Check now', then 'busy True | banner button [(Check now, True)] | refresh button sensitive False', and after the press 'new commands 0 dialog False checking False' with no message. Code: app.py:361 connects the line to on_refresh, which returns at once when busy (app.py:1260-1262); set_busy() and render() gray out the other buttons but not this one. v0.1.10 has the same line (button 'Refresh') and the same return. Rare, because the window renews an old result by itself without a password (auto_refresh_wanted, on_return, watch), so the line stays only where that failed or while an action runs.

### DB-37 With several hundred installed games, "Not on TGOS's list" is one paragraph as high as the window

low, rare, shown by a run, 0.1.10 has it

- **When:** Many installed games that are not on TGOS's list. Tried with 5,000; a few hundred already give more than a screen.
- **What happens:** All names that TGOS does not know stand in one row, in alphabetical order, each in quotation marks. With 300 installed games it is 833 px high and TGOS's own list begins below it; with an ordinary library it is a few lines.
- **Smallest repair:** From about 20 names on, use a row that opens (details_row) with the number in its title and the names inside.
- **Test:** UNIT: the page Games with 300 names in lib.not_listed; the closed row has a short text with the number, and all names are inside it.
- **Seen in:** Ran dev's real window with made-up Steam libraries (a scratch folder, window 1270 x 890). 60 games not on the list: "longest label 1555 chars, 167 px high; page 798 px; TGOS's list begins at 376". 300 games: "longest label 8106 chars, 833 px high; page 1431 px; TGOS's list begins at 1042", reload 385 ms. So even 300 installed games give about one screen, and TGOS's list comes right after it; 5,000 installed games is not a real library. The freeze of about 3.5 s at the change to Advanced has nothing to do with the size: 3572 ms with 60 games and 3480 ms with 300, drawn in software on a busy machine. The names already come in alphabetical order (src/tgos/games.py:1107) and the text can be selected. Code: app.py:732-733 and 917-918. v0.1.10 has the same single row (its app.py:596).

### DB-38 When `ujust tgos-status` gets no administrator's password, it doesn't say that the dashboard shows the same without one

low, rare, shown by a run, 0.1.10 has it

- **When:** An ordinary account types `ujust tgos-status`.
- **What happens:** An account without administrator rights runs `ujust tgos-status`, can't give an administrator's password and reads "It needs the password of an administrator on this PC." The dashboard does the same check for that account without a password, and the recipe doesn't name it.
- **Smallest repair:** Add one sentence to the cases 126 and 127 of the recipe tgos-status: "The TGOS Security Dashboard shows the same without a password."
- **Test:** UNIT: the recipe with a stand-in pkexec that ends with 126 and with 127: the text names the dashboard.
- **Seen in:** Own run with the image's polkitd, pkexec and KDE agent and a player who is not in wheel (a scratch folder, stand-ins for the two programs of TGOS): "dashboard's way: exit 0 after 0.04 s: /usr/libexec/tgos/tgos-dashboard-trigger status ran as 0" and "the recipe's way: waits for a password: True". The recipe's body with a stand-in pkexec that ends with 127: "The system didn't allow it, so this PC wasn't checked. It needs the password of an administrator on this PC." Policy: packaging/dashboard/org.tgos.dashboard.policy:17-19 (auth_admin) and 32-34 (allow_active yes). Partly handled: `tgos status` without rights names the dashboard (src/tgos/cli.py:125). The password for the command line is on purpose (KI-99, D-074: its arguments can name other folders or another verifier). v0.1.10 asks for the same password and says nothing of its own. Near PG-38 of round 7 (no terminal), but another cause.

### DB-42 Each new account on a PC is told once to copy its files now because of disk errors that were dealt with long ago

low, rare, shown by a run, new since 0.1.10

- **When:** A disk counted errors months ago; the owner was told and repaired it. Then comes a new account, a new home folder, or a guest whose home is empty at each login.
- **What happens:** btrfs keeps its error counts for good, and TGOS notes per person what was told. So a new account, or a home folder that starts empty, gets 'Copy your important files to another disk now ... This may have happened a while ago' although the owner has already dealt with it.
- **Smallest repair:** Name the command that sets the counts back on the help page, as the last step after the repair (`sudo btrfs device stats -z /`, marked [UNTESTED] until it was tried in a VM). The notice then stops for everybody, without a root service.
- **Test:** UNIT: errors() with the counts at 0 says nothing to a new home folder (seen here). VM: damaged data, the notice, the command from the help page, then the first login of a second account: no notice.
- **Seen in:** Run of errors() from image/files/usr/libexec/tgos/tgos-disk-health with a stand-in /sys and seven old errors: 'day 1 owner: Some data from the disk sda came back damaged', 'day 2 owner: nothing', 'day 40 child: Some data ... came back damaged', 'day 41 child: nothing', 'day 41 guest' and 'day 42 guest' told again (home folder emptied each time), and after the counts were set to 0 'day 43 guest: nothing'. Each of these texts has the sentence 'This may have happened a while ago.' Partly decided: D-395 item 2 keeps the note per person, item 6 tells old errors once at the first look, and rejected alternative 1 is a root service that writes one note for all. Overdrawn: the base has no guest session, so the repetition at each login needs a guest account that somebody set up by hand; a normal new account is told once. The help page (docs/when-something-goes-wrong.md:332-346) indeed names no way to reset the counts. v0.1.10 has no such notice.

### DB-43 A notice, `tgos why` and two help pages name the button 'Check now', which is called 'Refresh' in the Advanced view

low, rare, read in the code, new since 0.1.10

- **When:** Advanced is on (the choice is remembered). The notice "This PC's security check didn't finish" comes, or `tgos why` or a report has no checks.
- **What happens:** Advanced is on and this start has no result. The texts say to press 'Check now'; the window measures by itself when it is opened, and if that fails its top line says 'measure this machine with Refresh' beside a button 'Refresh'.
- **Smallest repair:** Use the label 'Check now' for the button and in the tooltip in both views, and in the Advanced texts that say 'Refresh'.
- **Test:** UNIT with the stand-in for GTK of tests/test_dashboard_window.py: in both views one control is named 'Check now' whenever the result is missing or old.
- **Seen in:** src/tgos/dashboard/notice.py:85-86, src/tgos/whygame.py:127, docs/when-something-goes-wrong.md:189 and docs/install-and-recovery.md:284 name 'Check now'. app.py:411-412 gives the Advanced view the tooltip 'Re-measure this machine ...' and the button label 'Refresh'. But app.py:463-467 (auto_refresh_wanted) measures without a press whenever the result is missing or old, which is just the state of that notice, and app.py:592 names Refresh in the line above the pages. So a restart for nothing is unlikely. v0.1.10 has neither the simple view nor these words. GTK is not installed here, so the window was not opened.

### DB-46 While another password window is open, TGOS's request is refused at once with the words for a wrong password

low, rare, shown by a run, 0.1.10 has it

- **When:** Another program's password window is open, perhaps hidden. Press "Go back" or a mode button.
- **What happens:** Another program's password window is open, perhaps behind other windows, and somebody presses a mode button or "Go back". KDE's agent takes one request at a time, so no second window comes and the dashboard says at once to "type it carefully"; each new try ends the same way until the other window is closed.
- **Smallest repair:** Add to the one sentence of DB-06: "If another password window is open, close it first, then try again." Judging by the time (under half a second) also works, but CommandResult holds no time today.
- **Test:** UNIT: a stand-in pkexec that ends at once with 127 and pkexec's two lines. VM with Plasma: `pkexec true` in Konsole, leave its window open, press the button, read, close the window, press again.
- **Seen in:** Own run with the image's polkitd, pkexec and KDE agent, with `pkexec /usr/bin/true` waiting in another window: twice "pkexec: exit 127 after 0.02 s", "why: 'password' | simple view: The system didn't allow it. It needs the password of an administrator on this PC. Try again, and type it carefully.", "the other one still open: True". The agent's log: "Another client is already authenticating, please try again later." After the other window was closed, a new press asked again ("waiting for a password: True"). Nothing is changed or lost. Code: src/tgos/dashboard/actions.py:125-128, simple.py:818. v0.1.10 ends the same way, with "Not authorized by polkit, or the tgos command was not found". The same root as DB-06: 127 is read as a wrong password.

### DB-47 A restart that fails for another reason than a block gets the text about a program that installs firmware

low, rare, shown by a run, 0.1.10 has it

- **When:** "Restart now" while a shutdown or sleep is already under way, when access is denied, or when the system bus doesn't answer.
- **What happens:** When a shutdown is already under way, the session is not the active one or the system bus does not answer, the text says that another program 'may' be blocking, 'for example' with new firmware, and tells the person to wait. It is a guess and not a false statement, the true reason stands in brackets, and the start menu is named as another way.
- **Smallest repair:** Use the sentence about firmware only when the error names an inhibitor. For 'already in progress' say 'The PC is already shutting down or going to sleep', and otherwise 'The PC didn't restart. Try the start menu.' with the reason.
- **Test:** UNIT: interpret_restart() with 'Operation denied due to active block inhibitor', 'already in progress' and a missing bus: only the first names firmware.
- **Seen in:** Ran upd.interpret_restart() with four errors of systemctl. "There's already a shutdown or sleep operation in progress", 'Access denied' and 'Failed to connect to system scope bus' all give "The PC didn't restart. Another program may be blocking it right now, for example because it's installing new firmware ... Don't switch the PC off. Wait until that's done, then try again, or restart from the start menu. [the real error]". Code: src/tgos/dashboard/updates.py:207-213, src/tgos/mode.py:385. How the other reasons can come up: the base's login1 policy lets the person at the screen restart without a question, also with several people logged in, and systemd 262 answers a block with 'Operation denied due to active block inhibitor' (logind-shutdown.c of v262; the same words are in the lab's logs, evidence/edge-cases-1.0/vm/the-worst-possible-tuesday.txt). v0.1.10 has a similar single text.

### DB-48 The question "Restart now?" after going back is dropped when "About" is open at that moment

low, rare, shown by a run, 0.1.10 has it

- **When:** Press "Go back", type the password, and open "About" while it runs.
- **What happens:** If another small window of the dashboard is open when going back ends, the question about the restart never comes and no message replaces it. The page Updates, where the person pressed the button, does say that the older version starts next and has a button "Restart now...".
- **Smallest repair:** In on_back's done(), when dialog_open() is true, show out.message as a toast instead of calling ask().
- **Test:** UNIT: tests/test_dashboard_window.py with a dialog opened between the command and its end; a toast with the result must come.
- **Seen in:** Ran the dev app.py (base GTK) with a stand-in for pkexec that takes 2 s. Without "About": 'small window now: (Restart now?, ...)'. With "About" opened meanwhile: 'small window now: (About, ...)', 'after closing it: None | toasts []'. The page behind it then has the heading 'The next start runs TGOS 0.1.8, not the version that runs now.', the button 'Restart now...' and 'Done already: 0.1.8 starts next ...', so the claim's 'only a line on Updates changes' is too strong. Cause: ask() returns when dialog_open() (src/tgos/dashboard/app.py:1350-1354, called at 1387-1389). The same code is in v0.1.10.

### DB-49 If the desktop's password window can't open, "Go back" answers in jargon and without a next step

low, rare, shown by a run, 0.1.10 has it

- **When:** The desktop's password agent has crashed. Press "Go back" in the simple view.
- **What happens:** The desktop's password agent isn't running and systemd could not bring it back. "Go back" in the simple view then says that no polkit authentication agent is available, without saying what to do.
- **Smallest repair:** Give this outcome a reason of its own (why="no window") and one entry in simple.WHY_NOT: "The password window couldn't open. Restart the PC, then try again."
- **Test:** UNIT: exit code 127 with pkexec's text for both buttons gives the plain sentence. VM: stop plasma-polkit-agent.service and press "Go back".
- **Seen in:** Ran a scratch folder with exit code 127 and pkexec's own words. Going back, simple view: 'No polkit authentication agent is available to ask for the administrator password (desktop sessions normally run one). Nothing was changed.' Change of the mode: 'Changing the mode didn't finish. Restart the PC and try again. If this comes back, report it to TGOS.' with the same words below as technical detail. Code: src/tgos/dashboard/actions.py:117-119, app.py:1376. A crash of the agent is mostly handled: the base's plasma-polkit-agent.service has Restart=on-failure, so only an agent that cannot start at all, or was stopped by hand, leads here. The advice for the mode (restart) does cure it. v0.1.10 has the same message (actions.py:116-117).

### DB-50 When an update crashes at its start and TGOS goes back, two notices tell the one event, and neither says that they belong together

low, rare, shown by a run, new since 0.1.10

- **When:** A new version crashes once with a saved report at its first start and hangs in its other counted starts. The PC goes back to the version before. Log in.
- **What happens:** The new version crashes once with a saved report, and its other starts hang until the PC goes back to the version before. After the login one notice tells of the crash, in some cases with 'just this once', and another one of the return to the previous version.
- **Smallest repair:** In crash_notice_for(), when this start's update note says went_back, count_ended or start_count_ended and its 'left' is the version that crashed, replace the 'just this once' sentence with 'That's why TGOS went back to 0.9.0.'
- **Test:** UNIT: a crash report of 0.9.1 together with a count_ended note for 0.9.1: the crash notice names the return and does not contain 'just this once'.
- **Seen in:** Run of crash_notice_for() and update_notice_for() (a scratch folder, t/db50b.py): 'This PC crashed and had to restart - ... This PC was running TGOS 0.9.1, and runs 0.9.0 now. If it was just this once, you don't need to do anything.' and 'TGOS went back to the previous version - The update 0.9.1 didn't finish starting, several times in a row, so this PC runs 0.9.0 again. Updates skip 0.9.1'. crash_main() and update_main() do not know of each other, and no test puts the two together. Overdrawn: the two do not contradict each other; both name 0.9.1 and 0.9.0, and neither asks for anything. The sentence 'If it was just this once' also falls away when three or more starts in a row ended without a shutdown (tgos-crash-report MAX_ENDS = 3, stays_stopped()); with stopped=True the run gave 'If it crashes again, it won't restart by itself' instead. So it appears only when the hanging starts stopped before tgos-crash-report had noted them, or were shut down properly. v0.1.10 has no notice about a crash.

### DB-51 What happened to an update is told only at the start in which it happened; without a login in that start nobody is told

low, rare, shown by a run, 0.1.10 has it

- **When:** An update fails, the PC comes up with the version before and is switched off at the login screen. The login comes at a later start. Or a second administrator logs in later.
- **What happens:** An update goes back, is not written or is refused as older, and nobody logs in to the desktop during that start. At later starts no notice comes, also not for a second administrator; the page Updates still lists the skipped version, but packages that were lost with it are named nowhere on the desktop anymore.
- **Smallest repair:** Let `record` keep the last note of the kinds in LASTS in /var/lib/tgos for as long as the same version runs, and let the login program tell it once per person with a mark in the home folder, as crash-told does.
- **Test:** UNIT: a start with the note went_back and no login, then a start with 'none': the notice comes once for each person, and not after another version has started.
- **Seen in:** Ran update_main() of src/tgos/dashboard/notice.py over two starts for eight kinds of note. went_back: login at once [['TGOS went back to the previous version'], []], first login one start later ['no login', []]; the same for count_ended, older_offered, updated, not_written, not_started, change_not_started and no_updates. The copy in the home folder is made only when that program runs (notice.py:372-392). tgos-failed-updates:533-538 marks the older version as told in `record`, before any login; the page's 'lost' comes from the same note in /run (lines 2158-2165, 2213). Partly recorded: D-156 names it as a consequence for 'was updated' and rejects a mark for each user; UP-59 has it for the two-week notice. For the other kinds no record names it.

### DB-52 A kept update notice has no date and is also shown when it came with a restored home folder or on another PC

low, rare, shown by a run, new since 0.1.10

- **When:** The note was left in the home folder. Later a backup of the home is restored, or the same home is used on a second PC with the same version.
- **What happens:** A note that nobody saw is shown at the next start of the same version, without saying when it happened. If the home folder with such a note is restored later or used on a second PC with the same version, that PC says that it was updated or went back although it did not.
- **Smallest repair:** Write the time and a hash of the machine's id into the kept note, drop it when the machine differs or it is older than 30 days, and name the day when it is older than one day.
- **Test:** UNIT: a kept note with another machine's id, one of 60 days ago and one of yesterday; only the last is shown, with its day.
- **Seen in:** Ran the real update_main() with a kept note of another start and a note of this start that has nothing to tell: 'went_back, note of another start/PC -> TGOS went back to the previous version | The update 0.2.0 didn't pass its checks at the start, so this PC runs 0.1.10 again...' and 'updated ... -> TGOS was updated to 0.1.10'; with another running version: 'nothing'. src/tgos/dashboard/notice.py:395-405 compares only the kind and the version; the note has a boot_id that is not looked at and no time. Very rare: the file exists only from the login until the notice was on the screen (notice.py:388 removes it), so a backup has to be made in that moment or after a login whose notice was never shown. v0.1.10 has no kept note (D-386, E-760 are for 0.9).

### DB-53 After twelve hours of running time the crash notice loses its button but still says "Click to see what to do"

low, rare, shown by a run, new since 0.1.10

- **When:** Leave the crash notice open while the PC runs for more than twelve hours, then click it.
- **What happens:** The program behind the notice ends after 12 hours of running time. Plasma then removes the button "Open the dashboard" and leaves the notice with a text that asks for a click that no program answers; the report still stands on the page Problems.
- **Smallest repair:** Let show() wait without an end for a notice that stays (on_screen == STAYS): the loop ends at NotificationClosed or at the logout anyway. Or close the notice with CloseNotification when the time is over.
- **Test:** UNIT with a stand-in bus: CRASH_WAIT = 1 s; at the end the notice was closed by its id, or the program still listens.
- **Seen in:** Ran dev's crash_main() as a program of its own on the base's Plasma 6.8.4 with CRASH_WAIT cut to 9 s, and read plasmashell's windows by AT-SPI (a scratch folder, c53.py, tree.py). "while the program listens": notification 'This PC crashed and had to restart' with "button 'Open the dashboard' ['Press', ...]". "after it has ended": the same notification is still there with 'Close', and the button 'Open the dashboard' is gone. So the claim's dead button is wrong: Plasma takes the button away when the sender leaves the bus. What stays is a notice whose own text ends in "Click to see what to do." or "Click to see the report." (notice.py:493, 511), with no program left that listens to a click; a click on the text itself was not tried. Code: notice.py:64 and 564; g_timeout does not count sleep, so it is 12 hours of running time. The unit's comment says "It stays on the screen until it is closed; a click opens the dashboard's page Problems" (tgos-crash-notice.service:5). The crash notice is not in v0.1.10. No record names the 12 hours.

### DB-54 For a disk that is already called failing, a second notice says that it may be failing or its cable is loose

low, rare, shown by a run, new since 0.1.10

- **When:** The SATA disk with TGOS reports that it fails and also returns read errors. Log in in Protected Gaming Mode.
- **What happens:** In Protected Gaming Mode a SATA disk with TGOS on it fails its own health check and also has new read errors. The urgent notice says "is failing ... replace this one", and about two minutes after the login a milder one gives a loose cable as another possible cause.
- **Smallest repair:** In errors(), read this start's disk-health.json. If the only disk concerned is "failing" there, use "This disk is failing: replace it." in place of the sentence about the cable, or leave the second notice out.
- **Test:** UNIT: a result file of this start that calls sda failing, together with a grown count of read errors on sda: the notice must not name a cable. With another disk, or a file of another start, today's text stays.
- **Seen in:** Own run of a copy of tgos-disk-health with one made-up disk: first "The disk ACME HDD 2TB (sda) is failing", "Its own health check says it's failing. Copy your files to another disk now, then replace this one."; second "The disk ACME HDD 2TB (sda) couldn't read some of its data", "Copy your important files to another disk now. The disk may be failing, or its cable is loose. ...". errors() and about_errors() (cable sentence at line 420) never read RESULT. Overdrawn: both notices begin with the same right step, to copy the files now; the first is urgent, stays until it is closed and comes back at every login, while the second comes at most once in seven days for a kind of error (D-395). A third notice from KDE's monitor was only read: the base has its kded plugin smart.so, and TGOS's own notice exists only in Protected Gaming Mode. `errors` is new since v0.1.10. D-395 and KI-425 do not name the two together, and tests/test_together_notices.py checks each notice alone.

### DB-55 A person's own report that was saved while the clock was more than a day ahead is called damaged once the clock is right

low, rare, shown by a run, new since 0.1.10

- **When:** The PC's clock is ahead while a game crashes and TGOS saves a report; later the clock is set right. Also a report above 64 KB.
- **What happens:** A game closes while the PC's clock is more than a day ahead, and TGOS saves the report. After the clock is set right, the page Problems counts the whole file as 'damaged' until that date has come; the Advanced view gives the true reason, and the .txt file beside it stays readable.
- **Smallest repair:** Accept a time ahead for the person's own reports too, as for root's, and sort such a report by the time its file was written. That also fits the repair proposed for CR-87.
- **Test:** UNIT: save a report with the clock three days ahead and read it with the right clock: it is shown, and `bad` is empty; a file that was cut off still counts as damaged.
- **Seen in:** Ran problems.save() with the clock ahead and read_folder() with the right clock: a report from 20 hours ahead is read, and the two others give 'its time is not a possible one' (three days ahead, a year ahead). The simple view then says '2 saved reports are damaged and can't be shown.' (src/tgos/dashboard/app.py:1062-1064; src/tgos/problems.py:43, 158-159). The part about size is refuted: save() refuses a report above 64 KB before it writes anything ('a report over 64 KB: too large | files: []', problems.py:273-275). Reports made by root are accepted with a time ahead. CR-57 and CR-87 of round 1 are neighbors, not this case. src/tgos/problems.py does not exist in v0.1.10.

### DB-56 The top of Overview doesn't mention a finding below it that isn't about the PC's checks

low, rare, shown by a run, new since 0.1.10

- **When:** All checks are met, and /etc/tgos/attestation.conf has a mistake, or $TGOS_GAMES_FILE names another list.
- **What happens:** A mistake in the file for the remote check, or a list of games chosen by hand, stands as a yellow or red line right below a green result, and the count at the top leaves it out. The result itself is correct; only somebody who set up a verifier or a list of their own gets into this state.
- **Smallest repair:** When there are such messages, add half a sentence at the top ("There's also a note about a setting: see below"), or give them a group with a heading of its own.
- **Test:** UNIT: simple.build() with the verdict met and one message of the config; the text at the top must point to it.
- **Seen in:** Ran simple.build on a met status of a real-PC kind. With a mistyped /etc/tgos/attestation.conf: 'pass | This PC meets the security requirements | It passed all 15 security checks that count...' and below it 'warn ...: unknown key VERIFER_PUBLIC_KEY (known: ...)'. With $TGOS_GAMES_FILE: the same green top and 'fail UNTRUSTED TEST DATA: the game list comes from $TGOS_GAMES_FILE'. With Secure Boot off: '1 thing needs your attention' above the two warnings, the failed check and a line about checks without proof. Cause: attention() counts only `found` (simple.py:483-498). The green is right: neither finding touches the 15 checks, and they stand in the first group under the top. v0.1.10 puts such messages above the verdict (its app.py, build_overview).

### DB-58 If TGOS's own list of update addresses can't be read, the page Updates calls the right address a foreign one and leaves out the reason

low, rare, shown by a run, 0.1.10 has it

- **When:** The system's file update-source.json is missing or can't be read.
- **What happens:** The system's file update-source.json is missing or damaged. The page Updates says that the PC follows an address that TGOS does not publish to, and does not show that the file could not be read, which the terminal does.
- **Smallest repair:** In facts(), when source_error is set, make 'follows' the plain address without the words about a foreign one, and let updates.view() show 'TGOS can't tell whose updates these are: one of its own files can't be read.' That repairs the page and the terminal.
- **Test:** UNIT: facts() with SOURCE pointing to a missing file, then updates.view(): the text does not contain 'isn't an address that TGOS publishes to' and names the reason.
- **Seen in:** Run with tgos-failed-updates' follows() and updates.view(): file read: 'the tested versions of the desktop image'; file missing: 'page: Updates follow: ghcr.io/mattgrass2001-bit/tgos:stable, which isn't an address that TGOS publishes to; `ujust tgos-updates` brings the PC back to the tested versions.'; 'page names the file: False'. facts() sets source_error (tgos-failed-updates:2208), show_status() prints it (2258-2259), and updates.view() never reads it. v0.1.10's own files give the same result. Limits: the terminal prints the same wrong sentence too, only with the reason above it; and the file is part of the read-only image (/usr/lib/tgos/data/update-source.json), so it takes a damaged system file or a faulty build. Updates themselves are not changed by this.

### DB-59 The question before going back names the password and Wi-Fi, but not that accounts and administrator rights go back too

low, rare, shown by a run, 0.1.10 has it

- **When:** After an update an account is added, deleted, or loses its administrator's rights. Days later the person presses "Go back".
- **What happens:** After an update an account is added or loses its administrator rights, and later the person presses 'Go back'. The older version starts with its own list of accounts: the new account is missing (its files stay), and the other one is an administrator again; the question says only that system settings are as they were, with the password and Wi-Fi as examples.
- **Smallest repair:** Add to KEPT and to the terminal's question: 'Accounts that were added or changed since then are the way they were, too.' Naming the accounts can come with the repair of UP-03, which needs the same comparison of the two /etc folders.
- **Test:** UNIT: the text of the question on the page and in the terminal names accounts. VM: add an account and take administrator rights away after an update, go back, read the login screen and the group wheel.
- **Seen in:** Ran the base's own ostree in a scratch system with two versions. In the new one an account was added and 'roommate' taken out of wheel, then `ostree admin set-default 1`: 'new: people owner roommate child | administrators owner', 'old: people owner roommate | administrators owner,roommate', and old is first. Printed question() of src/tgos/dashboard/updates.py: 'System settings that changed since the update are the way they were in 0.9.0: if you changed your password since then, the old one is back, and Wi-Fi networks saved for all users since then are gone.' No word about accounts there, in tgos-failed-updates:2330, docs/install-and-recovery.md:587-588 or docs/when-something-goes-wrong.md:25-26. v0.1.10 has the same sentence. UP-03 covers only the return that TGOS makes by itself.

### DB-60 The help page's row about homectl does not say that the login screen cannot open such an account without one more step

low, rare, read in the code, new since 0.1.10

- **When:** Follow the row about homectl on the help page: create /etc/tgos/home-areas, run `homectl create`, and choose the account at the login screen.
- **What happens:** After the command of the row, homectl works and makes an account in a home area, but the login never asks systemd to open that area, because the base's PAM settings lack pam_systemd_home. The new account therefore does not get to a desktop until `authselect enable-feature with-systemd-homed` was run.
- **Smallest repair:** Add half a sentence to the row: to log in with such an account, also run `sudo authselect enable-feature with-systemd-homed`, after one try in a VM; until then say that the login screen does not open these accounts.
- **Test:** VM: follow the row word by word, make an account with homectl create, try it at the login screen, run the authselect command, try again.
- **Seen in:** docs/when-something-goes-wrong.md:240 gives `sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/home-areas` for homectl's error and nothing about logging in. base usr/lib/pam.d/plasmalogin uses password-auth, and base etc/authselect/system-auth and password-auth have no pam_systemd_home line; a search of etc/pam.d, usr/lib/pam.d and etc/authselect finds it only in systemd-run0 and systemd-user. authselect.conf has only with-silent-lastlog and with-mdns4; the profile offers with-systemd-homed. TGOS changes nothing there. The VM case (lab/edge-cases.py:4773-4781) makes, lists and removes a home area and never logs in; evidence/fixes/services-when-used/README.md does not say so. Corrected: the row is about homectl's error and does not promise a login, and the missing step is the base's: the same in Bazzite and in v0.1.10, where the service ran from the start. No login was tried.

### DB-62 No test or release step notices when a web address in the dashboard's texts stops working

low, rare, shown by a run, new since 0.1.10

- **When:** Microsoft retires aka.ms/myrecoverykey, the project's account or repository is renamed, or the heading 7.3 of the guide changes.
- **What happens:** Nothing is wrong today. If Microsoft drops its short address, or the heading of section 7.3 of the guide is renamed together with the guide's own links, all checks stay green and the dashboard's link leads nowhere or to the top of the guide.
- **Smallest repair:** A unit test that compares each anchor in the dashboard's texts with the headings of the guide in the repository. One step in the release run that asks each https address in the texts and reports what does not answer.
- **Test:** UNIT: collect the addresses from simple.py, updates.py, app.py and tgos-crash-report; an anchor without a heading must fail. The release run asks each address once; a failure there is a note and does not stop the build.
- **Seen in:** Own run on a copy: heading 7.3 and the guide's own links to it renamed; `tools/linkcheck.py . docs/install-and-recovery.md` then reports no broken link for 7.3, while src/tgos/dashboard/simple.py still has "#73-removing-an-extra-secure-boot-key-sb-3". tools/linkcheck.py:4 says that links with https: are not checked; tests/test_dashboard_window.py:1359 only tests that an address becomes a link, with the short anchor "#73-removing". Asked today: aka.ms/myrecoverykey leads to account.microsoft.com/devices/recoverykey (the last page did not answer through this machine's proxy), and the three pages of the project answered 200. Overdrawn: a new name for the account or the repository is ruled out by the project itself (data/update-source.json: "NEVER rename or delete this GitHub account"); a wrong anchor still opens the guide; the text says "usually at" and names the thing to look for, the BitLocker recovery key. In v0.1.10 the page Updates has the links to the project's pages, but neither the Microsoft address nor the anchor is in its src or image. UP-29 of round 2 is about the same pages without internet. Note on this check: a pointer file in a scratch folder was overwritten by a parallel worker, so three folders of our own (pk, lk, shim) stood for about two minutes in a scratch folder; they were moved out, and no file there was changed.

### DB-63 The note about system files that are still not sealed ends in a bare command, without Konsole and without a next step

low, rare, shown by a run, new since 0.1.10

- **When:** The check K-11 finds files that are still not sealed after two more restarts (only in a release that is marked for it; KI-314 is open).
- **What happens:** Where TGOS could not seal its files (a file system without fs-verity, a failed run, or more than three days without the seal), the simple view shows a note that ends in a journalctl command as ordinary text. No 'How to do it' entry appears, and nothing says what to do with the output; the PC's result is not affected.
- **Smallest repair:** Write it as 'In Konsole, run `journalctl -b -u tgos-pin-config -u tgos-verity-migrate`, and report it to TGOS with what it prints.' help_for() then adds the entries about Konsole and about reporting by itself.
- **Test:** UNIT: for this state help_for() returns the entries 'The commands' and 'Reporting it', and every command in the texts of plain.py stands in backticks.
- **Seen in:** Ran simple.build() on the test state 'met, and the files are not sealed after days'. K-11's note ends: "If this note is still here after two more restarts, the Advanced view's details and this command say why: journalctl -b -u tgos-pin-config -u tgos-verity-migrate", without backticks, and 'help: []'. The limit in the claim is wrong: the state was judged with an initrd without the mark (pins=False) and still gives only_unsealed True, because judge() returns at 'composefs without fs-verity' before it looks at any list (src/tgos/policy/deployment.py, checks.py:924), so the note can come in any 0.9. D-383 keeps this amber note with the command on purpose. Texts: src/tgos/dashboard/plain.py:73-74, 123. plain.py and simple.py do not exist in v0.1.10.

### DB-65 In Arabic or Hebrew the Overview page points to the wrong corner for the switch Advanced

low, rare, shown by a run, new since 0.1.10

- **When:** A language that is written from right to left, simple view, page Games.
- **What happens:** With a system language that is written from right to left, GTK mirrors the window and the switch Advanced is at the top left. The Overview page still says "at the top right".
- **Smallest repair:** Write "at the top" in place of "at the top right" in app.py:714.
- **Test:** UNIT: no text of the window has "top right" or "top left".
- **Seen in:** Ran the window with the base's locales (a scratch folder, case rtl): 'en_US: direction ltr | switch Advanced at x = 1074 of 1280'; 'ar_EG: direction rtl | switch Advanced at x = 160 of 1280'; the same for he_IL, each with the text 'Turn on Advanced at the top right.' Correction: the sentence stands on the page Overview, not on Games ('page [overview]'; app.py:714, build_simple_overview). It is the only text of the dashboard that names a side. The switch has its name beside it and is still at the top. v0.1.10 has no simple view.

### DB-67 An update that somebody loaded with `--download-only` is announced as starting after the next restart, but it doesn't

low, only on purpose, shown by a run, 0.1.10 has it

- **When:** `bootc upgrade --download-only`, or `ostree admin lock-finalization`.
- **What happens:** An administrator loads an update locked, with `bootc upgrade --download-only` or `ostree admin lock-finalization`. The page and the terminal say that it starts after the next restart and offer the restart, which then ends in the same version.
- **Smallest repair:** In facts(), pass on the lock of the loaded version (finalization-locked, or LOCKED). The page and the terminal then say 'is downloaded, but held back; `sudo bootc upgrade --from-downloaded` lets it start', without the restart button.
- **Test:** UNIT: page() with a loaded version whose finalization-locked is true: other words and no restart button; with false: as today. VM: `bootc upgrade --download-only`, read the page, restart.
- **Seen in:** Ran facts(), show_status() and updates.view() of a copy with the tests' stand-in for rpm-ostree. With finalization-locked true and false the answers are the same: 'TGOS 0.1.10 is loaded. It starts after the next normal restart or shutdown.', 'After the restart, this PC runs TGOS 0.1.10.', terminal 'Loaded for the next start: TGOS 0.1.10. A restart starts it.' facts() (tgos-failed-updates:2189-2218) does not read the lock; keep_out() at 1066 and line 1674 do. v0.1.10 says 'It is used from the next restart on'. 'Always lands in the old version' is overdrawn: by the base's manual page bootc-upgrades(7) a plain `bootc upgrade` takes the lock off, and that is the command of the daily update. TGOS sets this lock itself only during a shutdown (D-086).

### DB-69 Thirty reports of the largest allowed size freeze the dashboard for many seconds on the page Problems

low, only on purpose, shown by a run, new since 0.1.10

- **When:** 30 report files of nearly 64 KB each (12 sections of 50 lines) lie in the player's folder. TGOS's own are far smaller, but any program of the person can write there.
- **What happens:** Every report is built in full, also in closed rows, so 30 files of nearly 64 KB that some program put into the player's folder make the window stand still for 9 to 22 s. Reports of a few KB take well under two seconds even on a busy machine.
- **Smallest repair:** In build_problems fill a row under "Earlier" only when it is opened for the first time (notify::expanded), and at once if it is in self.opened.
- **Test:** UNIT: 30 such files; after build_problems the closed rows have no body, and a row has its body after it was opened. GTK on Xvfb once for the time.
- **Seen in:** Ran dev's real window with 30 made-up reports of 59,894 bytes, 12 sections of 50 lines: "longest standstill s: 22.24" on a busy machine (load 13; the claim measured 9.1 s). With 30 reports of 4,813 bytes, 4 sections of 12 lines: "longest standstill s: 1.71 | page 3232 px", under about the same load. Code: app.py:1039-1053 builds the whole body of each closed row. What limits it: 64 KB a file, 12 sections, 60 lines, 30 reports on the page (src/tgos/problems.py:39-46). Files of that size come only from another program that writes into the player's own folder on purpose, and such a program can annoy that person in many other ways. The page Problems and problems.py are not in v0.1.10.

### DB-64 With very large letters in a very small window the line about a virtual machine loses its last words, which the page repeats

-, rare, shown by a run, new since 0.1.10

- **When:** TGOS sees signs of a virtual machine, the font is at 20 pt and the window about 640x400.
- **What happens:** At 20 pt in a window 640 px wide the line above the pages is cut after "not a real PC, a...". Only the half about anti-cheats is lost, and the note on Overview says the same; making the window wider shows it all.
- **Smallest repair:** Optional: shorten the line to "TGOS sees signs of a virtual machine, so these results may not describe a real PC." and leave the rest to the note on the page.
- **Test:** UNIT with GTK under Xvfb: 20 pt at 640x400, the layout of the banner's label must not be ellipsized; or a limit on the number of characters of whygame.SIGNS.
- **Seen in:** Ran the dev app.py (base libadwaita 1.10): Noto Sans 20 at 640x400 'lines set 3 ellipsize end | shortened: True'. Not shortened at 15 pt and 640, 10 pt and 480, 20 pt and 853x480, 20 pt and 1280x900 (the default size); shortened at 15 pt and 480x400. The picture ends '...In one, the results describe the virtual machine, not a real PC, a...'. So the words that keep a result from being taken for a real PC's are still there, and the card below says 'But TGOS sees signs of a virtual machine. If that's right, this says nothing about a real PC.' The lost words, that anti-cheats may refuse virtual machines, stand in the note 'Signs of a virtual machine' on the same page. The sentence is whygame.SIGNS (whygame.py:128-130), new since v0.1.10.

## Checked, and nothing to do

- DB-66 A TGOS notice that should stay until it is closed is gone when KDE's desktop program restarts, and counts as told (already known as CR-69) (covered): Covered by CR-69 in round-1-crash-checked.md ('A message that the desktop took just before it crashed counts as told, and is not sent again'; low, rare, 0.1.10 has it): same cause (notice.show listens only to ActionInvoked and NotificationClosed) and same repair (watch the owner of org.freedesktop.Notifications). we confirmed what CR-69 had left open, with the base's real Plasma 6.8.4 (a scratch folder
- DB-41 An enrolled finger answers administrator questions, and KDE's page for enrolling one says so (handled): The place where a finger is enrolled says it: the base's kcm_users catalog (base usr/share/locale/pl/LC_MESSAGES/kcm_users.mo) holds the text "Fingerprints can be used in place of a password when unlocking the screen and providing administrator permissions to applications and command-line programs that request them." So "no text says so" is wrong. The feature itself is recorded and jud
- DB-57 Somebody else's build is shown with TGOS's version number, and the next line says that its address isn't TGOS's (handled): Ran the real words(), follows() and updates.view() with the address ghcr.io/other/tgos-desktop:stable: headline 'TGOS 0.9.0', and as the line right below it 'Updates follow: ghcr.io/other/tgos-desktop:stable, which isn't an address that TGOS publishes to; `ujust tgos-updates` brings the PC back to the tested versions.' (tgos-failed-updates, follows(); app.py:986-990). So
