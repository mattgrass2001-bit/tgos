# Round 5: the first built part of the new look (E-824)

### LK-07 Nobody is told that the bar was rearranged, nor how to get the old one back

medium, common, shown by a run, about a part that is being built

- **When:** Any account from before the look, at its first login after the update. The person dislikes the new bar and goes back a version, or finds the two .before-tgos-look files and copies them back while the desktop runs.
- **What happens:** Every account from before the look has a different bar after its first login, and no notice, help page or command names the change or the two copies. Going back a version keeps the new arrangement, which still works; copying the files back while the desktop runs holds only if Plasma does not save the panel again in that session.
- **Smallest repair:** Add an undo that takes effect before Plasma starts: a marker file that tgos-look.sh reads at the next login to put both copies back (and to delete plasmashellrc where there was no copy). Name it in the release notes and on the help page.
- **Test:** UNIT for the undo: old files, change, undo marker, source tgos-look.sh, compare both files with the start. VM: update from 0.1.10, follow the help page, compare the bar.
- **Seen in:** `grep -rn before-tgos-look` over HOME/user/wt-look finds only look-for-this-account:126. No .md file except packaging/look/README.md names the bar, and that is not for players. Runs in /tmp/ec/vlk.S9dR: after a login with the look, a login on the plain base kept AppletOrder=3;4;24;5;25;7;23, thickness=52 and no Show Desktop (o7a, seen in the picture of the bar). Copying both .before-tgos-look files back in a quiet session held through the next login: 3;4;5;6;7;23;24 (o7b, o7b2). Copying them back and then adding one widget in the same session gave AppletOrder=3;4;24;5;25;7;23;26, and ;6 behind it after the next login (o7c, o7c2). Line 125 (`if old`) makes no copy of a plasmashellrc that did not exist. We did not see the run in which both spacers lost their place.

### LK-08 The bar of a new account has no Konsole, but the dashboard's help, the help page and the guide say to open it there

medium, common, shown by a run, about a part that is being built

- **When:** A new account in a version with the look: every fresh installation, and every account added later. The person follows any advice of TGOS that needs a command.
- **What happens:** A new account with the look has no Konsole in the bar, while three texts of TGOS send the person to 'the dark icon with a > in the bar at the bottom'. The program is one click further, on the first page of the start menu, but no text says so.
- **Smallest repair:** Add applications:org.kde.konsole.desktop to the launchers of the new layout. Or change the three texts to: open the start menu and type Konsole.
- **Test:** UNIT: when simple.py or one of the two pages says that Konsole is in the bar, the layout script must name org.kde.konsole.desktop.
- **Seen in:** org.kde.plasma.desktop-layout.js:14-15. First start of a new account with the base's plasmashell saved 'launchers=preferred://filemanager,applications:steam.desktop,applications:net.lutris.Lutris.desktop,applications:io.github.kolunmi.Bazaar.desktop,applications:org.tgos.Dashboard.desktop,applications:systemsettings.desktop', without org.kde.konsole.desktop. The same first start on the base alone has applications:org.kde.konsole.desktop. The texts that say it is in the bar: src/tgos/dashboard/simple.py:40, docs/when-something-goes-wrong.md:18, docs/install-and-recovery.md:358-359. Softened: in the picture of the start menu of the new account, Konsole with the same dark icon is on the first page (Favorites). The later commit ec6067af pins it in the start menu, but the bar and the three texts are unchanged there.

### LK-01 A bar that the person resized, shortened, docked or stopped floating is reshaped anyway

medium, now and then, shown by a run, about a part that is being built

- **When:** An account from before the look with one bar at the bottom, KDE's usual parts and no spacer, whose shape the person changed in the bar's settings: another height, 'fit content' or an own length, left alignment, or 'floating' off. Then the first login with the look. Tried shapes: 80 high, not floating, fit content, left; a centred dock 612 long and 80 high; 32 high; 900 long and 34 high with auto-hide.
- **What happens:** An account from before the look has one bottom bar with KDE's usual parts, but the person changed its height, length, alignment or floating. At the first login with the look it becomes a floating bar 52 high and as wide as the screen; auto-hide, the parts and their order stay, and the old file is kept beside it without a message.
- **Smallest repair:** In floating_bar, return False when floating is 0, panelLengthMode is set and not 0, or thickness is set and is not KDE's default. Do not count alignment=132 with minLength=maxLength, because KDE writes these itself on wide screens. The default thickness follows the font size (2*ceil(gridUnit*2.5/2)), so do not compare only with 46. High is overdrawn: nothing is lost for good, and the four settings can be set again in the bar's settings.
- **Test:** UNIT: the base's appletsrc with a plasmashellrc of alignment=1, floating=0, panelLengthMode=2, minLength=maxLength=900, thickness=34; both files must stay byte for byte. A second case with KDE's own values for 5120x1440 must still be changed. The README names tests/test_look.py, but commit c7277b48 does not contain that file, so it has to be added first.
- **Seen in:** Ran the base's own startplasma-wayland and plasmashell 6.8.4 in a throwaway overlay (/tmp/ec/chk.IS8Q). With KDE's scripting the bar was set to a centred dock: 'string "80 custom false 612"'. At the next login with the look the same query gave '52 fill true 612 612 center', and plasmashellrc has floating=1, panelLengthMode=0, thickness=52. At file level (t01.py), bars that were 80 high/fit content/left, 32 high, and 900 long/34 high/auto-hide all ended as floating=1 alignment=132 panelLengthMode=0 thickness=52. Code: look-for-this-account:69-77 checks only number, edge, parts and spacer; :99-103 writes the shape. An untouched bar on a 5120x1440 screen has alignment=132, floating=1, minLength=maxLength=3360, thickness=46 and no panelLengthMode, as claimed. packaging/look is not in v0.1.10.

### LK-02 An account that chose another global theme still gets TGOS's bar, clock, picture, font and terminal profile

medium, now and then, shown by a run, about a part that is being built

- **When:** The person chose another global theme before the update (Breeze, Breeze Dark, Fedora, VGUI2), so ~/.config/kdeglobals has [KDE] LookAndFeelPackage=org.kde.breezedark.desktop or similar, and kept KDE's usual bar. The first login after the update is enough. By another way: /etc/xdg/kdeglobals was once edited by hand on that PC, so the update keeps the old file and TGOS's look applies to nobody there.
- **What happens:** The account uses Breeze or another theme with KDE's usual bar. At the first login its colors, icons and Plasma style stay, but the bar is rearranged, an untouched base picture is replaced, and the system-wide default font and Konsole profile change (the base also sets those two for every account in /etc/xdg/kdeglobals, so that part is a changed default and not a new kind of override).
- **Smallest repair:** In look-for-this-account, read [KDE] LookAndFeelPackage from the person's kdeglobals, then from /etc/xdg/kdeglobals, and do nothing unless it names org.tgos.*. Let tgos-look.sh set the mark only when the program really looked at a TGOS account.
- **Test:** UNIT: a home folder with the base's appletsrc and LookAndFeelPackage=org.kde.breezedark.desktop; run tgos-look.sh in sh; both files unchanged and no mark. The same with /etc/xdg/kdeglobals naming com.valve.vapor.desktop.
- **Seen in:** Real logins with the base's startplasma-wayland, kwin_wayland and plasmashell in a throwaway overlay (/tmp/ec/vlk.S9dR, runs o1, o1n, o1c, o2). On the base we ran `plasma-apply-lookandfeel -a org.kde.breezedark.desktop`, then logged in once with the look installed. kdedefaults/package stayed org.kde.breezedark.desktop, ColorScheme=BreezeDark, icons=breeze-dark, plasma=default. But AppletOrder went from 3;4;5;6;7;23;24 to 3;4;24;5;25;7;23, thickness from 46 to 52, the clock got fontFamily=Adwaita Sans, Show Desktop and the separator were gone, and Image went from convergence.jxl to /usr/share/wallpapers/TGOS/. The general font changed from Noto Sans to Adwaita Sans and Konsole's profile from Vapor.profile to TGOS.profile (install.sh:54-57). Second trigger, with the base's /etc/xdg/kdeglobals kept: lnf=com.valve.vapor.desktop, ColorScheme=Vapor, AppletOrder=3;4;24;5;25;7;23, mark look-1 set. No line of tgos-look.sh:4-6 or look-for-this-account reads the chosen look.

### LK-03 A color scheme that a person chose by itself turns into TGOS dark after two later updates

medium, now and then, shown by a run, about a part that is being built

- **When:** A person chooses only another color scheme, for example Breeze Light, or TGOS light for the colors alone. A later update changes that scheme's .colors file, even by one line. After that TGOS's look arrives, or a TGOS update changes contents/defaults. TGOS can cause both steps itself: a version that corrects TGOSLight.colors, then a version that changes one font.
- **What happens:** When the chosen scheme's .colors file has changed, Plasma moves the choice at the next login from ~/.config/kdeglobals to ~/.config/kdedefaults. The next change of the look's defaults (or the arrival of the look) makes Plasma write that folder again, and the desktop turns dark. Nothing is lost beyond the choice, which can be made again in System Settings.
- **Smallest repair:** In tgos-look.sh, before line 15 removes the package file, compare ColorScheme in kdedefaults/kdeglobals with the one in the kept kdedefaults/tgos-look. If they differ, write it to ~/.config/kdeglobals first. For the first login with the look, compare with the defaults of the look named in kdedefaults/package.
- **Test:** UNIT with the base's programs in an overlay (under a second per login): choose TGOSLight, log in with a changed TGOSLight.colors, log in with one changed line in contents/defaults; ColorScheme must still be TGOSLight. The same once with BreezeLight before the look arrives.
- **Seen in:** tgos-look.sh:7-18 (line 15 removes kdedefaults/package); Plasma startkde/startplasma.cpp:449-466 (the ColorSchemeHash block). Run with the base's startplasma-wayland and plasma-apply-colorscheme in an overlay of /srv/base/root plus install.sh's output. TGOSLight chosen: ~/.config/kdeglobals 'ColorScheme=TGOSLight', window=243,245,248. Login after one comment line was added to TGOSLight.colors: the key is gone from kdeglobals and stands in kdedefaults/kdeglobals. Login after one font changed in contents/defaults: 'eff ColorScheme=TGOSDark window=32,35,42'. Same with BreezeLight: the base's scheme file changes, then the look arrives, 239,240,241 becomes 32,35,42. Control: when the scheme file did not change, BreezeLight stayed. When both changes came in one version it stayed too, but the next change of the look's defaults then turned it dark.

### LK-11 An account that changes between Breeze and Breeze Dark by itself is moved to TGOS's look

medium, now and then, shown by a run, about a part that is being built

- **When:** Before the update the person switched on Plasma's automatic change between a light and a dark look by the time of day, with KDE's usual pair Breeze and Breeze Dark. ~/.config/kdeglobals then has AutomaticLookAndFeel=true and LookAndFeelPackage=org.kde.breeze.desktop or breezedark. It does not hold the pair, because the pair is KDE's default. Then the first session after the update.
- **What happens:** The person had switched on Plasma's automatic light and dark change with KDE's usual pair, which Plasma does not write into the account. A few seconds into the first session with the look the whole desktop changes from Breeze to TGOS's colors, icons and style; the automatic change itself goes on, now between TGOS's two looks.
- **Smallest repair:** In the program that runs once per old account: when the person's kdeglobals has AutomaticLookAndFeel=true, write DefaultLightLookAndFeel=org.kde.breeze.desktop and DefaultDarkLookAndFeel=org.kde.breezedark.desktop there for each of the two keys that is missing. New accounts keep TGOS's pair from /etc/xdg.
- **Test:** UNIT: run the program on a config folder with that kdeglobals and no appletsrc change needed; both keys must be in the file, and a pair that the person set must stay. VM or the base's overlay: one login with kded6 for ten seconds; LookAndFeelPackage must still name a Breeze look.
- **Seen in:** Ran startplasma-wayland and the base's kded6 for 9 s with a home whose kdeglobals has AutomaticLookAndFeel=true and LookAndFeelPackage=org.kde.breezedark.desktop. Two logins of the base: 'end: lnf=org.kde.breezedark.desktop'. First login with the look: 'start: lnf=org.kde.breezedark.desktop scheme=BreezeDark', 'end: lnf=org.tgos.dark.desktop scheme=TGOSDark icons=TGOS-Dark style=tgos'. Controls: with the automatic change off, or with Breeze's pair written into the account, the look stays Breeze Dark. Cause: install.sh:54 sets DefaultDarkLookAndFeel and DefaultLightLookAndFeel in /etc/xdg/kdeglobals; the base has no pair there, and lookandfeelautoswitcher.so has Breeze's pair built in. The switch is also on the first page of System Settings (kcm_landingpage.so has AutomaticLookAndFeel).

### LK-13 A person who chose large letters gets a clock with a fixed size of 10 points

medium, now and then, shown by a run, about a part that is being built

- **When:** The general font in System Settings is large (tried: 16 and 18 points), the clock's own settings are untouched, first login with the look. New accounts have the same fixed size from the layout script.
- **What happens:** At the first login with the look the clock gets autoFontAndSize=false and fontSize=10, whatever the general font is, so for somebody with an 18-point font it shrinks to about half. In new accounts it is fixed from the start, and a larger general font no longer reaches it; the clock's own settings can still change it.
- **Smallest repair:** In look-for-this-account, write the font keys only when the general font in kdeglobals is unset or has 10 points; otherwise write only the date's place and format. In the layout script, take the size from the general font, or leave the size automatic when it is not 10.
- **Test:** UNIT: a kdeglobals with font=Noto Sans,18 beside the base's appletsrc; the clock's group must not get fontSize=10. VM: one picture of the bar with a 16-point font.
- **Seen in:** look-for-this-account:92-97 looks only at the clock's own keys; the layout script has the same fixed size in lines 29-32. An account made on the base, general font set to 'Noto Sans,18', one login without and one with the look: afterwards 'autoFontAndSize=false', 'fontSize=10', while kdeglobals still has font=Noto Sans,18. In the pictures of the bar the clock went from about 174 points wide in large digits to about 123 points, the same size as in the account with the 10-point font.

### LK-15 With the bar at the top, left or right, running and minimised programs have no mark and look like pinned ones

medium, now and then, shown by a run, about a part that is being built

- **When:** The person drags the bar to the top, left or right edge, or already had it there before the look (such a bar is not edited but gets the new style). Several programs are open beside the pinned ones.
- **What happens:** The Plasma style draws the mark of a running or minimised program only for a bar at the bottom. At the other three edges only the active program, one that asks for attention and the one under the pointer are marked, so the person cannot see at a glance what is running.
- **Smallest repair:** Draw the mark for all four edges in tasks() of draw/style.py: in the top, left or right piece, or in the bottom piece of all of them.
- **Test:** UNIT: in tasks.svgz, north-, west- and east-normal and -minimized must each have at least one filled shape. VM: a bar at the top with three windows, one picture.
- **Seen in:** Parsed the installed tgos/widgets/tasks.svgz: 'normal' and 'minimized' have a filled bottom piece, north-, west- and east-normal and -minimized have all 9 pieces and none of them is filled; -focus, -attention and -hover are filled for every edge. The base's default theme fills all pieces of these for every edge. Picture from a real plasmashell with the bar at the top and Dolphin, KWrite and Konsole open: only Dolphin (active) has a light field, KWrite and Konsole have no mark and look like the pinned Steam and Lutris. We did not get a picture of the left bar. Cause: draw/style.py:153-155, 'mark if at == "" else None'.

### LK-04 After going back to a version without the look, an account that chose TGOS light has no tray symbols in the bar

medium, rare, shown by a run, about a part that is being built

- **When:** In a version with the look, choose the global theme TGOS light. Then start the older version (boot menu, rollback, failed update), a later version built without packaging/look, or another Linux with the same home folder. The default account (TGOS dark, chosen by nobody) is not affected. By reading, an icon theme TGOS or a Plasma style tgos chosen by hand has the same effect.
- **What happens:** The account keeps naming the look org.tgos.light.desktop, which the older version does not have, so Plasma copies no other look. The volume, network and arrow symbols and some launchers in the bar are empty until another global theme is chosen; Dolphin still shows its icons.
- **Smallest repair:** Let tgos-look.sh also put a small file into the account's own ~/.config/plasma-workspace/env that removes kdedefaults/package and the key LookAndFeelPackage when the named org.tgos.* folder is missing. The base's startplasma read such a file without the look and fell back to Breeze (icons=breeze, plasma=default), so this would reach 0.1.10 too. Otherwise add one sentence to the help page for going back, and correct README line 5.
- **Test:** UNIT: run the env file with kdedefaults/package naming a look whose folder is missing; both entries must be gone. VM: choose TGOS light, start 0.1.10, take a picture of the tray.
- **Seen in:** Ran the base's startplasma-wayland in a throwaway overlay (/tmp/ec/jl.Zws9). First login with the look (c7277b48) and `plasma-apply-lookandfeel -a org.tgos.light.desktop`, then two logins without the look. Both times: 'icons=TGOS plasma=tgos lnf=org.tgos.light.desktop', and kdedefaults/package stays org.tgos.light.desktop. An account on the default (dark) falls back to 'icons=breeze-dark plasma=Vapor'. plasmashell without the look logged 'Icon theme "TGOS" not found' and 'Could not locate plasma theme "tgos"'. Its bar had no volume, network, arrow or settings symbol in 3 of 3 pictures (lk04.png, lk04e1.png, lk04e2.png); the default account's bar showed the tray symbols (lk04c.png). Correction: Dolphin in the same old version and account shows all its icons from Breeze (o_dol/d0.png), so only the bar was seen to be affected. tgos-look.sh:9-18 and README:5 are the same in the newest commit of the branch, 88e5165c.

### LK-05 When the look's mark cannot be written into an existing ~/.config/tgos, Plasma loses every variable of its start scripts at each login

medium, rare, shown by a run, about a part that is being built

- **When:** ~/.config/tgos exists but look-1 cannot be created in it: the disk or quota is full, the home folder is read-only, or the folder belongs to root (a home folder restored with wrong owners). The folder exists for everybody who switched on the dashboard's Advanced view, and after a login in which mkdir worked and the next write did not. If the folder does not exist, only mkdir fails and nothing is lost.
- **What happens:** ~/.config/tgos exists but look-1 cannot be created in it (folder owned by root, read-only home, quota, or a btrfs whose metadata is full; a disk that is only full of data is not enough). The failed redirection ends the shell that collects the variables, so the desktop starts without the person's own start variables, the SSH agent's address and the second KDE settings folder, at every login until the folder can be written again.
- **Smallest repair:** Replace ': > look-1' by 'touch look-1', or put the whole body of tgos-look.sh into ( ... ) || :, so that nothing in it can end Plasma's shell.
- **Test:** UNIT: as a normal user run 'bash --posix' on a copy of plasma-sourceenv.sh with tgos-look.sh and a second env file, ~/.config/tgos with mode 0500; the second file's variable must be in the output. It fails on today's file.
- **Seen in:** Real startplasma-wayland of the base in an overlay with the look installed, ~/.config/tgos owned by root: env had only XDG_CONFIG_DIRS=...kdedefaults:/etc/xdg and XDG_MENU_PREFIX; SSH_AUTH_SOCK, SSH_ASKPASS, XDG_DATA_DIRS, GTK2/GDK variables and the test account's own MY_OWN_VAR from ~/.config/plasma-workspace/env were gone. Same home with a writable folder: all present. With no ~/.config/tgos and a read-only ~/.config: all present. Cause: tgos-look.sh:5 (': > look-1') run by /bin/sh -> bash through usr/libexec/plasma-sourceenv.sh, whose last line is env -0. In 'bash --posix' the second env file's variable was missing with today's line and present with 'touch' or with '( : > ... )'. Correction for the full disk: on a btrfs with no room left for data ': > look-1' still worked (3 of 3); it failed only after the metadata was full too ('No space left on device', shell ended). Correction for a real login (read, not run): usr/share/plasmalogin/scripts/wayland-session starts a login shell, and etc/profile.d/kde-openssh-askpass.sh and flatpak.sh set SSH_ASKPASS and an XDG_DATA_DIRS already.

### LK-12 Taking only parts of the TGOS look in System Settings is undone once at the next login

medium, rare, shown by a run, about a part that is being built

- **When:** In System Settings, Global Theme, the person chooses TGOS dark or light and ticks only some parts, for example only the colors, and keeps the icons, Plasma style and fonts of another theme. Then the next login. No update is needed.
- **What happens:** The person picks TGOS dark or light under 'Choose what to apply' with only some parts ticked, and kdedefaults/tgos-look is missing or belongs to the other variant. At the next login all parts of the look are applied; the same choice made a second time stays until an update changes the look's defaults, and anything picked on its own settings page is never touched.
- **Smallest repair:** In tgos-look.sh, when kdedefaults/tgos-look is missing or belongs to the other variant, only store the present defaults and leave `package` alone. Remove `package` only when a stored copy of the same variant differs from the new file.
- **Test:** UNIT: kdedefaults with a partial choice, package=org.tgos.light.desktop and no tgos-look; source tgos-look.sh; `package` must still be there. VM once with real ticks in System Settings.
- **Seen in:** Runs in /tmp/ec/vlk.S9dR; the partial state was written by hand after Plasma 6.8.4's kcm.cpp apply() and klookandfeelmanager.cpp save(), the logins are real. Account with Breeze Dark's values, kdedefaults/package=org.tgos.light.desktop and only ColorScheme=TGOSLight taken: after one login icons=TGOS, plasma=tgos, splash=org.tgos.light.desktop, activeFont=Adwaita Sans, BorderSize=None (o12b). Control on the plain base with org.kde.breeze.desktop and only its colors: icons=breeze-dark stayed (o12c). Limits of the claim, also run: the same partial choice made again after that login stayed (icons=breeze-dark, o12e), because kdedefaults/tgos-look then equals the look's file. An icon theme picked by itself (kdeglobals [Icons] Theme=Papirus) stayed (o12f). Cause: tgos-look.sh:14-15.

### LK-22 A bar that was locked against changes is changed anyway, and a read-only file loses its write protection

medium, rare, shown by a run, about a part that is being built

- **When:** The person, or whoever looks after the PC, locked the arrangement: the appletsrc is read-only (0444, also when it belongs to root), or it carries KDE's own mark [$i] for 'may not be changed' in its first line, on the panel's group or on AppletOrder.
- **What happens:** The arrangement is locked with file rights (0444, also as root's file) or with KDE's [$i] on the whole file, on the panel's General group or on AppletOrder. The program replaces the file, the write protection is gone, and with AppletOrder[$i] the bar stands visibly wrong; a lock on the panel's own group does protect the bar.
- **Smallest repair:** Return without a change when os.access(file, os.W_OK) is false for either file or when '[$i]' stands anywhere in them. Otherwise keep the old file's mode.
- **Test:** UNIT: a 0444 file, a file that begins with [$i], one with AppletOrder[$i] and one with [Containments][2][General][$i]; content, mode and owner must stay (run the 0444 case as an ordinary user).
- **Seen in:** Runs in /tmp/ec/vlk.S9dR. A 0444 file of the person's own, and one of root's with 0444, both became mode 0600, owned by the person, with AppletOrder=3;4;24;5;25;7;23 (h22a, h22b). [$i] as the first line: changed all the same (h22c). AppletOrder[$i]: the old line stays and a second line is added; in the base's plasmashell the tasks, tray and clock stood pushed to the left with the spacers behind them (picture of run o22df). [Containments][2][General][$i]: a second group [Containments][2][General] is written (h22e). Correction: with [$i] on the panel's own group [Containments][2] the bar is left alone, because line 67 does not see that panel; only the picture changes (h22f). KDE respects the locks: kwriteconfig6 gave rc=2 on the 0444 file and on the one that begins with [$i], and wrote nothing. Code: look-for-this-account:116-130, chmod 0600 in line 129.

### LK-10 On a PC without a browser yet, a new account's bar loses the browser's place for good

low, common, shown by a run, 0.1.10 has it

- **When:** First login of a new account while no web browser is installed. The base has none: its list names org.mozilla.firefox.desktop, but no such program is in the image, and its folders for preinstalled Flatpaks are empty. The person installs a browser later.
- **What happens:** A fresh TGOS has no web browser, so at the first login Plasma cannot resolve preferred://browser, drops it and saves the bar without it. A browser installed later is in the menu but not in the bar until the person pins it; 0.1.10 with the base's own bar does the same.
- **Smallest repair:** Pin a fixed name that Plasma keeps, for example the .desktop name of the browser that TGOS recommends (applications:org.tgos.Dashboard.desktop stayed in the test although that program was missing), or add the pin once when the first browser appears.
- **Test:** VM: new account on a fresh installation, read launchers= in the appletsrc, install Firefox from Bazaar, log in again and read it again.
- **Seen in:** Full session (startplasma, KWin, plasmashell of the base) with a new account and no browser: launchers=preferred://filemanager,applications:steam.desktop,... without preferred://browser, though layout.js:14 has it in second place. After a browser's .desktop file was added and a second login: still missing. New account with the browser there from the start: preferred://browser stays. The base's own layout without the look loses it in the same way (its file starts with preferred://browser, the saved list with applications:steam.desktop). TGOS installs no browser: lab/handoff-setup-test.sh:72 expects 'web browser before: []', and no Firefox is named in image/. v0.1.10 pins the same base, 45.20261221 (git show v0.1.10:lab/bases.sh, line 2). No record names it.

### LK-27 A program with several windows looks like a program with one window

low, common, shown by a run, about a part that is being built

- **When:** Three windows of the same program are open (tested with Ark), grouped under one icon as is the default.
- **What happens:** Several windows of one program are grouped under one icon, as is the default. TGOS's style draws nothing where KDE's style puts a plus sign, so the bar does not show that there is more than one window; pointing at the icon or clicking it still lists them.
- **Smallest repair:** Draw a small sign in the four group-expander pieces of draw/style.py, for example a second dot beside the running mark.
- **Test:** UNIT: each group-expander piece in tasks.svgz must contain a visible fill. A picture from plasmashell with one and with three windows shows the result.
- **Seen in:** Runs in /tmp/ec/vlk.S9dR with the base's plasmashell and Ark windows open. With the Plasma style set to KDE's 'default', three windows show a blue plus sign under the icon (ohwdf3). With the style tgos, three windows (ohwnf3) and one window (ohwnf1) show the same field and the same one mark. The finished tasks.svgz has group-expander-bottom, -top, -left and -right as an empty 1x1 box with fill none, from draw/style.py:156-158. Plasma 6.8.4's GroupExpanderOverlay.qml draws exactly that piece when IsGroupParent is true, and nothing else in the bar marks a group.

### LK-28 The chosen row in menus and lists of the desktop is hardly marked

low, common, shown by a run, about a part that is being built

- **When:** Open the start menu and move with the arrow keys, or type a name and look which result Enter would start. The same style piece marks the chosen row in other lists of the desktop.
- **What happens:** The row or tile that Enter would open is drawn as 8 per cent of the text color without an outline, a contrast of about 1.1 to 1.25 with the ground. The base's look has an outline around it, so with TGOS's look the place is harder to find for somebody who uses the keyboard, sees badly or sits far away.
- **Smallest repair:** Give 'hover', 'selected' and 'selected+hover' in viewitem.svgz a thin outline in the scheme's Highlight color, drawn as a filled shape like the other frames (no strokes).
- **Test:** UNIT: calculate the contrast of the mark (outline or ground) with the window color in both schemes, at least 3 to 1. One picture of the start menu after two presses of the down key.
- **Seen in:** draw/style.py:165 (hover .08, selected .11, selected+hover .15, no line); base Highlight.qml uses the prefix 'hover' for the current row. Picture of the start menu in the dark look: the chosen row 'Favorites' 53,40,60 on 44,31,53, contrast 1.12. Calculated on the window color: 1.25 dark, 1.17 light; the blue of the scheme as a line would give 4.8 and 4.9. The base's own look, seen the same way: ground 1.10, but with a blue outline of 1.6. So the base does not reach 3 to 1 either; TGOS's mark is weaker because the outline is missing. The row in the picture was marked by opening the menu, not by pressing keys. The later commit ec6067af keeps these values and has a start menu of its own.

### LK-33 The clock of a new account has a lighter letter weight than in the layout script and in old accounts

low, common, shown by a run, about a part that is being built

- **When:** First login of a new account.
- **What happens:** The layout sets the clock's weight to 500, and Plasma's own update script sets it to 400 a moment later. New accounts have 400, old ones 500; the difference is small, and nothing stops working.
- **Smallest repair:** Take fontWeight out of the layout script and out of look-for-this-account, so that both have 400. Do not write 57: it stays 57 (a very thin letter) when somebody applies the layout again later.
- **Test:** VM or container: first start of a new account, then compare the clock's keys in the saved file with those that look-for-this-account writes.
- **Seen in:** layout script line 31 writes fontWeight 500; base updates/migrate_font_weights.js turns every number it does not know into 400. First start of a new account with the base's plasmashell: the saved file has 'fontWeight=400'. An account from the base that then got the look has 'fontWeight=500'. The claimed repair with 57 is wrong: with 57 in the layout a new account got 500, but after 'plasma-apply-lookandfeel -a org.tgos.dark.desktop --resetLayout' in the same account the file said 'fontWeight=57', because the script runs only once. With 500 in the layout the same step gives 500.

### LK-34 The GTK theme that the look sets does not reach GTK 3 programs on Wayland

low, common, shown by a run, about a part that is being built

- **When:** Start a GTK 3 program in the Wayland desktop with the look installed.
- **What happens:** install.sh writes gtk-theme-name=Breeze into /etc/xdg/gtk-3.0/settings.ini, but on Wayland GTK takes the name from the desktop's settings store, where it is Adwaita. GTK 3 programs keep Adwaita, in dark and with TGOS's icons; everything works.
- **Smallest repair:** Ship a GSettings override with gtk-theme='Breeze' for org.gnome.desktop.interface and compile the schemas in install.sh (not tried), or take the line out and say in the README that GTK 3 programs keep Adwaita.
- **Test:** VM: in a real session, a GTK 3 program that prints gtk-theme-name of its Gtk.Settings; it must say Breeze.
- **Seen in:** Ran the base's session with the look, with kwin_wayland and kded6 and its module gtkconfig loaded, then a GTK 3 program (/tmp/ec/jl.Zws9/o_gtk/in.log): 'backend GdkWaylandDisplay, gtk-theme-name Adwaita, gtk-application-prefer-dark-theme True, gtk-icon-theme-name TGOS-Dark', 'gsettings gtk-theme: Adwaita'. GtkConfig's own gtkTheme is empty, and the ~/.config/gtk-3.0/settings.ini that it wrote names no theme. After org.kde.GtkConfig.setGtkTheme Breeze the same program reported 'gtk-theme-name Breeze'. install.sh:60 has the line; it is still there in 88e5165c (line 75). GTK 3 programs under Xwayland were not tried.

### LK-16 In Dolphin, locked and open vaults, warning folders and other marked folders all show the same blue folder

low, now and then, shown by a run, about a part that is being built

- **When:** A folder whose icon says something: the folder of a Plasma Vault (closed: folder-encrypted, open: folder-decrypted), folder-important, folder-locked, folder-crash, or the color black chosen in Dolphin.
- **What happens:** A folder has an icon with a meaning: a closed or open Plasma Vault, folder-important, or black. With TGOS's icons all are drawn as the plain blue folder; the choice stays in the folder's .directory file, and only the vault list in the tray still tells open from closed.
- **Smallest repair:** Take the names without a sign of their own out of the entry "" in FOLDERS, so that Breeze's picture is used, or draw at least encrypted, decrypted, locked, important and black. Dolphin's own menu 'Set Folder Icon' does not offer black, but it offers important, cloud, mail, print, tar, temp, bookmark and development, and all eight are the plain folder in TGOS.
- **Test:** UNIT: folder-encrypted, folder-decrypted, folder-locked, folder-important, folder-black and every name that setfoldericonitemaction.so offers must not lead to the same file as folder.
- **Seen in:** kiconfinder6 of the base with the theme TGOS-Dark: folder-encrypted, -decrypted, -locked, -unlocked, -important, -black, -crash, -git, -docker, -dropbox and -android all lead to TGOS/places/scalable/folder.svg (sha256 cdc144df); with breeze-dark each of them has a picture that differs from folder. icons.py:103-108 is the list. kded's plasmavault.so holds '[Desktop Entry]\nIcon=folder-encrypted\nX-KDE-LockVaultMountPoint=true' and 'Icon=folder-decrypted', so the vault's folder carries these names in Dolphin (read, no vault was made). Partly handled: the vault list in the tray adds the emblem emblem-encrypted-unlocked and another button to an open vault (VaultItem.qml), and Breeze still gives that emblem.

### LK-24 The login screen keeps the settings of an older look after an update that changes the look's defaults

low, now and then, shown by a run, about a part that is being built

- **When:** The login screen has started once with TGOS's look, and a later version changes the look's defaults (font, icons, pointer, Plasma style) without changing its name.
- **What happens:** startplasma-login-wayland copies a look's settings only when the look's name changes, and it does not run tgos-look.sh. After a later version changes a font, the pointer or another default, the login screen keeps the old value, while the pictures behind unchanged names are new; signing in works as before.
- **Smallest repair:** Ship one tmpfiles.d line that removes /var/lib/plasmalogin/.config/kdedefaults/package at every start of the PC (type r!). Plasma then copies the settings again. The copying after the removal was run; the tmpfiles line itself was not.
- **Test:** VM: start one version, change one line of the look's defaults in the next, restart, and compare /var/lib/plasmalogin/.config/kdedefaults with the look.
- **Seen in:** Ran the base's startplasma-login-wayland and startplasma-wayland as uid 1000 with the look, then with a copy whose defaults say smallestReadableFont 8 and coverswitch (/tmp/ec/jl.Zws9, ll.sh). The login screen's starter kept 'smallestReadableFont=Adwaita Sans,9' and 'LayoutName=thumbnail_grid' in both later starts. The person's starter changed to 8 and coverswitch at its next login. After removing kdedefaults/package, the login screen's starter also copied the new values. The file env/tgos-look.sh and the folder usr/lib/plasmalogin are unchanged in 88e5165c, and nothing there handles /var/lib/plasmalogin.

### LK-25 The clock of an old account gets the date order of the system's language, not of the language or region the person chose

low, now and then, shown by a run, about a part that is being built

- **When:** The system's language is US English and the person chose another region for dates in System Settings (~/.config/plasma-localerc, [Formats] LC_TIME=de_DE.UTF-8), or the other way round. An account from before the look, first login with it.
- **What happens:** An account whose language or date region was set in System Settings gets the other date order (day before month, or the reverse) at its first login with the look. The format is stored as fixed text, so a later change of the region does not correct it; the person has to change the clock's own setting.
- **Smallest repair:** Read LC_ALL, LC_TIME and LANG from [Formats] of the settings folder's plasma-localerc first, and use the environment only where the file has none.
- **Test:** UNIT: a settings folder with plasma-localerc LC_TIME=de_DE.UTF-8 and the environment LANG=en_US.UTF-8; the format must be 'ddd d MMM'.
- **Seen in:** Real startplasma-wayland with an account from before the look. plasma-localerc LANG=en_US.UTF-8, LC_TIME=de_DE.UTF-8 and the system in en_US: the session had LC_TIME=de_DE.UTF-8, the file got customDateFormat=ddd MMM d. The language chosen only in System Settings (LANG=de_DE.UTF-8 in plasma-localerc, system en_US): also ddd MMM d. The system in de_DE with LC_TIME=en_US.UTF-8: ddd d MMM. Cause: look-for-this-account:134 reads only the environment, and startplasma applies plasma-localerc after the env scripts.

### LK-26 In Japanese, Chinese, Korean and Hungarian the date in the bar is written in a way nobody uses

low, now and then, shown by a run, about a part that is being built

- **When:** An account with Japanese as its language; the same rule covers Chinese, Korean and Hungarian. New accounts, and old ones whose clock was never changed.
- **What happens:** New accounts, and old accounts with an unchanged clock, get the English pattern 'ddd MMM d' in these four languages. The bar shows the month with its sign and then a bare day number, where the language's own short date stood before; it can still be understood and can be changed in the clock's settings.
- **Smallest repair:** Use one pattern per language in both places: "M月d日(ddd)" for ja, "M月d日 ddd" for zh, "M월 d일 (ddd)" for ko, "MMM d., ddd" for hu. Or keep the language's own short date and set only dateDisplayFormat=BesideTime. It is common only for people with these languages, not for all accounts.
- **Test:** UNIT: run the program with LANG=ja_JP.UTF-8, zh_CN.UTF-8, ko_KR.UTF-8 and hu_HU.UTF-8 and compare the pattern, and check that the layout script has the same table. VM: one picture of the bar with LANG=ja_JP.UTF-8.
- **Seen in:** Program run with LANG=ja_JP, zh_CN, ko_KR and hu_HU: each gets 'dateFormat=custom customDateFormat=ddd MMM d'. Pictures of the bar from the base's plasmashell 6.8.4 with the look: Japanese '木 12月 24' (before: 2026/12/24), Korean '목 12월 24', Chinese '周四 12月 24', all without the sign for day; Hungarian 'Cs dec. 24' without the dot after the day and with the weekday first. Code: look-for-this-account:20 and :95-96, and the layout script line 33 for new accounts. A clock whose date format or font was changed is left alone (line 94).

### LK-31 Disks and Btrfs Assistant, and KRDC and Krfb, have exactly the same icon

low, now and then, shown by a run, about a part that is being built

- **When:** Disks and Btrfs Assistant, or KRDC (view another PC) and Krfb (share this PC), in the launcher or in the bar, which shows icons only.
- **What happens:** In the launcher the two programs of each pair stand under one picture and only the name tells them apart; in the bar, which shows icons only, the name appears when the pointer rests on it. None of the four is in the bar unless the person pins or starts it.
- **Smallest repair:** Take krfb and btrfs-assistant (with org.kde.krfb) out of the two lists in APPS, so that their own icons are used, or give each its own sign. Correct the sentence in icons.py:6 to say which programs of other makers are redrawn.
- **Test:** UNIT: go through the visible .desktop files of the base; no two with different Icon= names may lead to the same TGOS file.
- **Seen in:** kiconfinder6 of the base with TGOS-Dark: krdc and krfb both lead to TGOS/apps/scalable/krdc.svg (19f239c1), btrfs-assistant and org.gnome.DiskUtility both to org.gnome.DiskUtility.svg (ca51c500). With breeze-dark the four have four different files. A pass over the base's visible .desktop files (dups.py) finds these two pairs; the third shared icon, Cardwire and System Settings, comes from the base, where both name preferences-system. icons.py:67 and :76 hold the pairs. icons.py:6 says 'programs of other makers keep their own', but btrfs-assistant, input-remapper, webapp-manager, Bazaar, Disks and firewall-config are redrawn.

### LK-32 System Settings shows a picture of KDE's Breeze for both TGOS looks

low, now and then, shown by a run, about a part that is being built

- **When:** Open System Settings, Global Theme.
- **What happens:** The person opens System Settings, Global Theme. Both TGOS looks show the same light Breeze desktop, so the picture tells neither dark from light nor how TGOS looks; the names below are right.
- **Smallest repair:** Add contents/previews/preview.png and fullscreenpreview.jpg to both packages, each with its own picture of the TGOS desktop.
- **Test:** UNIT: both packages have contents/previews/preview.png and fullscreenpreview.jpg, and the files of the two differ. A look at the page in a VM.
- **Seen in:** Ran `kcmshell6 kcm_lookandfeel` from the base with the look installed (/tmp/ec/vlk.S9dR/o32/fb5_1.png): 'TGOS dark' and 'TGOS light' show the same picture, a light Breeze desktop with KDE's bar, while 'Vapor' and 'VGUI2 Classic' show their own. Neither package has contents/previews, install.sh:22-25 makes none, and the base's plasma_lookandfeel.so names org.kde.breeze.desktop as the fallback package and previews/preview.png as the file.

### LK-06 A first run that fails or is cut off counts as done and is never repeated

low, rare, shown by a run, about a part that is being built

- **When:** First login after the update while look-for-this-account cannot finish: full disk or quota (the empty mark still fits), an unreadable or odd file (seen: a superscript digit in AppletOrder, ValueError in line 73), a start of more than ten seconds on a slow or busy disk, or the PC goes off during it.
- **What happens:** The disk is full, the start takes more than ten seconds, or the PC goes off during the first run. The account keeps KDE's old bar (or, after a stop between the two files, the new spacers in the old 46-point bar) for good; the login goes on and the arrangement is not damaged.
- **Smallest repair:** Write the mark after the program has ended with 0, and count failed tries so that it stops after about three; the mark written first now prevents a ten-second wait at every login, and that must stay so. Replace plasmashellrc before the appletsrc: a cut then leaves no spacers, so a retry does the whole work. Use n.isdecimal() instead of isdigit().
- **Test:** UNIT: source tgos-look.sh with a stand-in program that ends with 1, then with the real one; the second login must change the bar. A second case ends the program after the first os.replace, and a third checks that a program that always fails is started at most three times.
- **Seen in:** tgos-look.sh:5 writes the mark before the program and ends with '|| :'. It was sourced with sh, as the base's /usr/libexec/plasma-sourceenv.sh does. Program that needs 11 s: login held 10.07 s, then 'bar=0 thickness=46 mark=look-1', and the same after a second login with the real program. Full tmpfs: 'OSError: [Errno 28] No space left on device', mark=look-1, a .before-tgos-look of 0 bytes; after space was freed the next login changed nothing. Copy that ends after the first os.replace: 'bar=2 thickness=46' for good, and also after the mark was removed by hand, because line 76 sees the spacers. '²' in AppletOrder: ValueError at line 73.

### LK-14 With about 25 or more places in the bar on a 1280-wide desktop, the running mark disappears and a stripe crosses the active icon

low, rare, shown by a run, about a part that is being built

- **When:** So many programs that a place in the bar is narrower than 40 units. Seen with 16 places on a 1920x1080 screen at 200 per cent, and with 24 places on a screen 1280 wide (also 1920x1080 at 150 per cent). At 22 places on 1280 the mark is only two or three pixels wide.
- **What happens:** When a place is narrower than 40 units, the two 20-wide corner pieces leave no room for the bottom piece that holds the mark, and they overlap. The bar then does not show which programs run; programs can still be opened and switched. The bar starts with 7 pinned programs, so this needs many more, or a small or strongly scaled screen.
- **Smallest repair:** In tasks() make the corner pieces as wide as their radius (10) and keep the mark in the middle piece. Check the look of the mark at the normal width again, because it then becomes wider.
- **Test:** UNIT: the two bottom corner pieces of each prefix in tasks.svgz together must not be wider than the narrowest place. VM: 27 places at 1280x720, one picture.
- **Seen in:** Ran the base's plasmashell with the look at 1280x720 and four open windows (/tmp/ec/jl.Zws9/lk14.png, lk14z.png). 8 places: a wide mark under each running program. 24 places: the mark is one pixel wide. 27 places: no mark at all, and a lighter vertical stripe through the icon of the active program. KDE's default style at 24 places shows a full box behind each running program. tasks.svgz: focus-bottomleft and focus-bottomright are each 20 wide, focus-bottom is 4. style.py tasks() has cap = 20, and the file is unchanged in 88e5165c. Correction: at 24 places on 1280 a mark one pixel wide was still there; it was gone at 27.

### LK-17 The Show Desktop button goes even if the person moved it or gave it a shortcut

low, rare, shown by a run, about a part that is being built

- **When:** The person moved the part 'Show Desktop' (tried: beside the start menu) or gave it a keyboard shortcut (group [Applets][24][Shortcuts], global=Meta+Y). First login with the look.
- **What happens:** The person moved 'Show Desktop' in the bar or set a keyboard shortcut on it. The first login with the look takes the part, its place and its shortcut out; Meta+D still works.
- **Smallest repair:** Drop the part only where it is last in AppletOrder and has no group of its own below [Applets][N] (Shortcuts or Configuration). Drop the separator only directly after the task list.
- **Test:** UNIT: AppletOrder=3;24;4;5;6;7;23 with a [Shortcuts] group for 24; part 24 and the group must stay. (tests/test_look.py, which the README names, is not in commit c7277b48.)
- **Seen in:** Run in /tmp/ec/vlk.S9dR: AppletOrder=3;24;4;5;6;7;23 and [Containments][2][Applets][24][Shortcuts] global=Meta+Y. The base's plasmashell kept both in a normal session and registered 'activate widget 24=Meta+Y' in kglobalshortcutsrc. After one login with the look: AppletOrder=3;4;24;5;25;7;23, number 24 is now a panelspacer, and `grep -c Meta+Y` in the appletsrc gives 0; the shortcut stands only in the .before-tgos-look copy. Code: look-for-this-account:16 and :79-81 take the part out wherever it stands, against its own line 6 'Everything a person arranged stays'. Softer than claimed: Meta+D still shows the desktop (kglobalshortcutsrc: Show Desktop=Meta+D), and the part can be added again from the widget list.

### LK-18 When the change of the bar fails, neither the journal nor a file says so

low, rare, shown by a run, about a part that is being built

- **When:** look-for-this-account ends with an error or is stopped after ten seconds, for whatever reason: a full disk, a file it cannot read, a layout it did not expect.
- **What happens:** If look-for-this-account ends with an error or is stopped after ten seconds, its message is thrown away and the mark says that the work is done, so it is never tried again. The only hint is that the copies *.before-tgos-look are missing, which looks the same as a bar that was left alone on purpose.
- **Smallest repair:** Let the program print one line in every case (changed, left alone and why, failed and why), and pipe its output in tgos-look.sh to 'systemd-cat -t tgos-look'. The same line can be written into the mark file.
- **Test:** UNIT: source tgos-look.sh with an unreadable appletsrc and a stand-in for systemd-cat that writes to a file; the file must hold one line with the reason. VM: the same account, then 'journalctl -b -t tgos-look'.
- **Seen in:** tgos-look.sh:5 ('|| :', the mark is written first). Login with the base's startplasma-wayland and an unreadable appletsrc: ~/.config/tgos/look-1 exists with 0 bytes, and startplasma's whole output has 0 lines with look-for-this-account. An env file that wrote to stdout and stderr ran, and none of its text came out either. Called by hand, the program ends with 'PermissionError: [Errno 13] Permission denied: .../plasma-org.kde.plasma.desktop-appletsrc' and rc=1. No program in packaging/look reads the mark for a result.

### LK-19 No build check says when a new Plasma changes what the look relies on for existing accounts

low, rare, read in the code, about a part that is being built

- **When:** A new base brings a Plasma that keeps the look's name elsewhere than in ~/.config/kdedefaults/package, names the bar's keys in plasmashellrc differently, or no longer reads /etc/xdg/plasma-workspace/env before the settings. Or a base drops something that the look names: the fonts Adwaita Sans and Fira Code, a widget, the window switcher thumbnail_grid.
- **What happens:** tests/test_look.py now exists, and the lab checks the look of a new account. If a new Plasma keeps the look's name elsewhere or names the bar's keys differently, tgos-look.sh skips its work without a word and existing accounts miss later changes of the look.
- **Smallest repair:** Add a few lines to install.sh or build.sh that stop the build when startplasma-wayland no longer contains 'plasma-workspace/env', '/kdedefaults' and '/package' (the first is stored as UTF-16), or when a font, widget or switcher that the look names is missing.
- **Test:** UNIT: run the check against a stand-in startplasma-wayland without one of the words; it must fail. VM: update an account made with 0.1.10 and compare its plasmashellrc and bar with a new account's.
- **Seen in:** First half: true in c7277b48 (no tests/test_look.py), but no longer true of the branch. `git log --all -- tests/test_look.py` lists f494c6d9 (2026-12-24 18:24) and later commits; 88e5165c has the file, with tests of the drawings, the contrast, the icon links, the panel of an old account and tgos-look.sh. bc4bb939 adds the lab case D-415 in lab/edge-cases.py, which checks a new account's bar, color scheme, icon theme and Plasma style on a real start. Second half: `grep -rn 'startplasma|thumbnail_grid|adwaita|Fira' image/build` in 88e5165c finds nothing. The unit tests use made-up panel files. tgos-look.sh run without kdedefaults/package ends with rc=0 and says nothing. In the present base (Plasma 6.8.4) the words, the fonts, the widgets and thumbnail_grid are all there.

### LK-20 Desktop settings files that are links into a dotfiles folder are replaced by ordinary files

low, rare, shown by a run, about a part that is being built

- **When:** ~/.config/plasma-org.kde.plasma.desktop-appletsrc or plasmashellrc is a link into a folder kept with stow, git or a similar tool. The first login after the update is enough.
- **What happens:** plasma-org.kde.plasma.desktop-appletsrc or plasmashellrc is itself a link (not the whole settings folder). At the first login with the look the link becomes an ordinary file: the bar is right and the linked file keeps the old arrangement, but later changes no longer reach the person's folder.
- **Smallest repair:** Use file = Path(os.path.realpath(file)) before the copy and the new file are written, so that the target is replaced and the link stays.
- **Test:** UNIT: both files as links into another folder; after the run they must still be links and their targets must hold the spacers.
- **Seen in:** Ran the program on a folder whose two files were links into another folder: afterwards both were ordinary files (-rw-------), the linked files had their old checksums (387d8d18..., 5237d229...) and no spacer, the new files had 2. When ~/.config itself is the link, the real folder is edited and nothing is lost. The base's kwriteconfig6 on a linked file kept the link and wrote x=2 into its target. Cause: look-for-this-account:127-130 (os.replace on the link's own path).

### LK-21 When Bazzite writes one of the edited settings files differently, the look is half applied and the build still passes

low, rare, shown by a run, about a part that is being built

- **When:** A newer Bazzite base writes one of the edited files a little differently: a locked entry (LookAndFeelPackage[$i]=...), another name of the lock screen's group, or gtk-theme-name with spaces around the equals sign.
- **What happens:** A new base writes a locked entry, another lock screen group or spaces in gtkrc. install.sh ends with 0, and accounts that never chose a look get Bazzite's colors and style with TGOS's fonts, terminal profile and lock picture (or only the old lock picture or GTK 2 theme), unless somebody sees it in the lab before the release.
- **Smallest repair:** After the packaging hooks in build.sh, read LookAndFeelPackage, the lock screen's Image and DefaultProfile back with kreadconfig6 and grep the two GTK files, then stop the build when a value is not TGOS's or the file that it names is missing. build.sh already does this for other edits of the base's files.
- **Test:** UNIT: install.sh plus the new check on copies of the base's etc/xdg with the three changes; each must end with an error or give TGOS's value. The build itself is the second test.
- **Seen in:** install.sh on copies of the base's etc/xdg, rc=0 each time. 'LookAndFeelPackage[$i]=com.valve.vapor.desktop' stays above TGOS's line; a new account then read 'lnf=com.valve.vapor.desktop scheme=Vapor icons=breeze-dark style=Vapor font=Adwaita Sans konsole=TGOS.profile lock=...TGOS...'. Lock screen group with [$i]: a second group is added and KDE reads 'lock=/usr/share/wallpapers/convergence.jxl'. 'gtk-theme-name = "Vapor"' stays in gtk-2.0/gtkrc; in gtk-3.0/settings.ini the same spaces are handled. The hook loop in image/build/build.sh (section 7) has no check of the values afterwards. Overdrawn: no base is changed automatically. base-news.yml only opens an issue ('no image is built'), tools/new-base.py is started by hand, and main gets a version only after a release run in the lab.

### LK-23 A rare line-separator character in a widget's setting cuts that setting off when the bar is changed

low, rare, shown by a run, about a part that is being built

- **When:** Any widget setting in plasma-org.kde.plasma.desktop-appletsrc contains U+2028, U+2029 or U+0085. These come with text pasted from web pages or chats, for example into a command or a label, and the base's kwriteconfig6 writes them raw into the file. First login with the look.
- **What happens:** Where a value in the desktop's settings file holds U+2028, U+2029 or U+0085, the program writes a real line break in its place. KDE then reads only the first part, and settings that follow in the same group can move into another group. The old file is kept whole beside the new one as .before-tgos-look.
- **Smallest repair:** Split only at '\n' (text.removesuffix('\n').split('\n')), and make the kept copy a copy of the bytes with shutil.copy2.
- **Test:** UNIT: a file with U+2028 and U+0085 in values of a widget that is not to change; that group must be the same line for line afterwards.
- **Seen in:** look-for-this-account:28 (splitlines), :35 (join with \n). In the overlay the base's kwriteconfig6 wrote U+2028, U+2029 and U+0085 raw into the file. Before the run kreadconfig6 read 'command=first<U+2028>second; third', 'label=one<U+0085>[Hidden]two' and 'zlast=still here'; after it 'command=first', 'label=one', 'zlast=' (empty). In the file '[Hidden]two' had become a group header and zlast stood below it. The other characters at which splitlines splits (0x0b, 0x0c, 0x1c to 0x1e) are written as \x.. by KConfig and do no harm. The copy was equal byte for byte for a normal file, and not equal for a file with CRLF line ends.

### LK-30 A line that a version takes out of the look's defaults stays in every account that already had it

low, rare, shown by a run, about a part that is being built

- **When:** A TGOS version removes a line from the look's defaults, for example the fixed-width font, so that the base's own value applies again. Or the account starts an older version, whose look Vapor names no fonts.
- **What happens:** tgos-look.sh makes Plasma copy the look's settings again, but Plasma only writes the lines that are there and never removes old ones. A withdrawn setting, or the fonts after a return to a version without the look, stays in old accounts, while new accounts do not have it.
- **Smallest repair:** Never remove a line from defaults: write the base's value there instead, and say so in packaging/look/README.md (a unit test can compare the keys with those of the last release). Deleting the files in kdedefaults needs more care, because Plasma keeps other things there.
- **Test:** UNIT: compare the keys of contents/defaults with a stored list of all keys ever shipped; none may be missing. Or two logins of the base's startplasma-wayland, the second with a look that lacks one key.
- **Seen in:** Logins with the real startplasma-wayland. First with the look, then with a copy whose defaults lack 'fixed=' and have other values for smallestReadableFont and BorderSize: kdedefaults/kdeglobals had the new smallestReadableFont, kwinrc had BorderSize=Normal, and 'fixed=Fira Code,...' was still there, after a third login too; a new account on that version had no fixed= line. Then one login with the base alone: package is com.valve.vapor.desktop, ColorScheme=Vapor and Theme=breeze-dark are back, but font, menuFont, toolBarFont, smallestReadableFont, fixed and activeFont stay (a fresh base account has none of them), and BorderSize stays too. The fonts are part of the base, so nothing is unreadable.

### LK-35 A second run overwrites the only copy of the desktop from before the look

low, rare, shown by a run, about a part that is being built

- **When:** The mark ~/.config/tgos/look-1 is gone (the person deleted ~/.config/tgos or restored a home folder without it), and the person has taken the two spacers out again or chosen the old default picture. Next login. A later step of the look with a new mark and the same file name would do it to every account it changes.
- **What happens:** If the mark ~/.config/tgos/look-1 is gone and the person has undone the change (spacers out, or the old default picture chosen), the next login changes the desktop again and replaces the copy of the original with the arrangement of that day. A later step of the look that uses the same file name would do this to every account that it changes.
- **Smallest repair:** Write the copy only where none exists (open it with mode 'x'), and give the copy of every later step a name of its own.
- **Test:** UNIT: run the program, take the spacers out, run it again; the .before-tgos-look file must still have the checksum of the very first file.
- **Seen in:** Ran the program twice on the files that the base's own layout writes. After the first run the copy had the original's checksum (387d8d18..., AppletOrder=3;4;5;6;7;23;24). Then both spacers were taken out and the program ran again, as it does when look-1 is gone: the bar was changed again and the copy was overwritten (435652a9..., AppletOrder=3;4;5;7;23). Cause: look-for-this-account:125-126 writes the copy without a check whether one exists.

### LK-36 On an ext4 home, a power cut in the first half minute or so after the change leaves the kept copy empty

low, rare, shown by a run, about a part that is being built

- **When:** The home folder is on ext4 (chosen by hand at installation), and the power goes in the first half minute or so after the first login with the look.
- **What happens:** The home folder is on ext4 and the power goes about 5 to 40 seconds after the first login with the look. The changed files are complete and the bar works, but the copy of the old arrangement has 0 bytes; no document or message names that copy yet.
- **Smallest repair:** Write the kept copy through an open file and call os.fsync on it before os.replace. The new file is safe on ext4 already, because the rename writes its data out first; syncing it too costs little and covers other file systems.
- **Test:** UNIT with root: a loop-mounted ext4 image, run the program, copy the image after 10 s without a sync, mount the copy; the kept file must have the size of the old one. Without root: check with a stand-in for os.fsync that it is called on the kept copy before os.replace.
- **Seen in:** Loop-mounted ext4 image, tgos-look.sh run once, the image copied without a sync and mounted. After 6, 12, 20 and 32 s: appletsrc 4675 and plasmashellrc 1931 bytes (complete), look-1 present, both .before-tgos-look files 0 bytes. After 45 s they had 4545 and 1899 bytes. After 2 s everything was still the old state. Code: look-for-this-account:126 uses write_text without fsync. The base's default is btrfs, and docs/install-and-recovery.md says to keep / on btrfs, so this needs an old or hand-made ext4 /home. btrfs and xfs were not run here.

### LK-38 Where a group stands twice in the settings file, the parts of the bar come out in the wrong order

low, rare, shown by a run, about a part that is being built

- **When:** The appletsrc or plasmashellrc has the same group twice, because a person or a script appended settings at the end. First login with the look.
- **What happens:** If a person or a script appended a second group of the same name since Plasma last wrote the file, the program changes the first one and KDE reads the last. The bar then has all its parts on the left and an empty right side; nothing is lost, and the old file is kept beside the new one.
- **Smallest repair:** Leave the bar alone when a group name stands more than once in one of the two files. That is one line in floating_bar().
- **Test:** UNIT: append a second [Containments][2][General] with the old order; the file must stay as it was, or kreadconfig6 must read the new order.
- **Seen in:** look-for-this-account:37-43 and :45-59 take the first group of a name; KConfig takes the last. A second [Containments][2][General] with the old AppletOrder and a second [PlasmaViews][Panel 2] with panelLengthMode=1 were appended to the files of a base account. After the program (rc=0) kreadconfig6 still read '3;4;5;6;7;23;24' and lengthMode 1, while the first group had '3;4;24;5;25;7;23'. In the picture of the base's plasmashell everything stands on the left and the right half of the bar is empty. Any write by KConfig joins doubled groups (2 became 1 after one kwriteconfig6), so the state lasts only from a hand edit until Plasma's next write; a login without a change left it.

### LK-39 A bar that is already centered with the spacer widget from KDE's store gets two more spacers

low, rare, shown by a run, about a part that is being built

- **When:** The bar is start menu, 'Panel Spacer Extended' from KDE's store (id luisbocanegra.panelspacer.extended), tasks, the same spacer again, tray, clock. First login with the look.
- **What happens:** At the first login with the look, the program does not recognize the store's spacer and adds two of KDE's own beside the tasks. It happens once, the old file is kept as .before-tgos-look, and the two spacers can be removed by hand.
- **Smallest repair:** In floating_bar() treat every part whose id contains 'panelspacer' as a spacer, so that such a bar is left alone.
- **Test:** UNIT: a bar with two parts of that id in tests/test_look.py, among the cases of test_what_a_person_arranged_stays; the file must stay unchanged.
- **Seen in:** Ran look-for-this-account of c7277b48 and of 88e5165c on a made-up bar with two parts 'luisbocanegra.panelspacer.extended' around the tasks (/tmp/ec/jl.Zws9/lk39.py). c7277b48: 'AppletOrder=3;50;52;5;53;51;7;23', two org.kde.plasma.panelspacer added. 88e5165c: 'AppletOrder=3;50;52;5;53;51;7;54;23', the same two and the new status part. The same bar with KDE's own spacer stays unchanged in both. Lines 17 and 76 compare only with org.kde.plasma.panelspacer (79 in 88e5165c). The shrinking of the person's spacers was not repeated here, and the store's real widget was not run.

### LK-40 The look's program works in the wrong folder when XDG_CONFIG_HOME is relative or set in the person's own Plasma start files

low, rare, shown by a run, about a part that is being built

- **When:** The person sets XDG_CONFIG_HOME in ~/.config/plasma-workspace/env/*.sh, the folder that KDE provides for such variables, or sets it to a relative path.
- **What happens:** The person sets XDG_CONFIG_HOME in ~/.config/plasma-workspace/env, or to a relative path. The mark goes into a folder that Plasma does not use, so the old bar stays and later changes of the look do not reach the account; nothing is lost, and a path set earlier (for example in .bash_profile) works.
- **Smallest repair:** Take XDG_CONFIG_HOME only when it begins with '/', as settings_dir in whygame.py does, and write the case of the person's own start files down in packaging/look/README.md as a limit.
- **Test:** UNIT: source tgos-look.sh with XDG_CONFIG_HOME=.cfg; ~/.config/tgos/look-1 must exist and ~/.cfg must not.
- **Seen in:** Real startplasma-wayland. (1) ~/.config/plasma-workspace/env/x.sh sets XDG_CONFIG_HOME=$HOME/cfg: look-1 was written to ~/.config/tgos, Plasma used ~/cfg (kdedefaults is there), and the appletsrc in ~/cfg got 0 spacers. (2) XDG_CONFIG_HOME=.cfg in the environment: look-1 in ~/.cfg/tgos, Plasma used ~/.config, 0 spacers there. (3) An absolute path that is set before startplasma: everything right, 2 spacers and the copy in ~/cfg. Cause: tgos-look.sh:2. TGOS's own whygame.py:1028-1030 (settings_dir) already ignores a path that is not absolute.

## Checked, and nothing to do

- LK-09 In GTK programs the first version of the look's small folder icons were filled blobs (repaired on the branch since ec6067af) (handled): True in the named commit c7277b48. The base's GTK 3.24.52 and GTK 4.24.2 drew folder-pictures-symbolic and folder-videos-symbolic as nearly the same plain rectangle, folder-download as a small triangle and network-workgroup as a disc (/tmp/ec/jl.Zws9/lk09.png); Breeze's were right. Already repaired on the same branch: ec6067af (2026-12-24 18:50) draws the small icons as filled outlines, and tests/
- LK-29 Colored and gray text on a selected row was slightly below 4.5 to 1 in the first commit of the look (repaired on the branch since f494c6d9) (handled): True in c7277b48. Calculated from its .colors files, on the selection's BackgroundNormal: dark Inactive 3.87, Negative 3.65, Neutral 3.80, Positive 3.85; light 4.41, 4.16, 4.34, 4.39. Repaired on the same branch in f494c6d9 ('every colored word on a chosen row can be read'): with 88e5165c the same calculation finds no pair below 4.5 on BackgroundNormal. tests/test_look.py:81 test_every_text_can_be
- LK-37 After old settings are copied back, the old bar stays, as intended: the change happens once per account (handled): Run in /tmp/ec/vlk.S9dR (h37, o37): after one login with the look I copied both old files back and left tgos/look-1. The next login gave AppletOrder=3;4;5;6;7;23;24 with ColorScheme=TGOSDark and plasma=tgos, so the restored arrangement stayed as the person put it. The decision is already written down: tgos-look.sh:3 'its panel becomes the floating bar, once', the first line of look-for-this-accoun
