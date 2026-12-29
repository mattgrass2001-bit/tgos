# Round 9: the new start menu and status panel as built (E-828)

### SM-01 A wireless mouse or controller makes a desktop PC show "Battery 0%" with a charging sign

medium, common, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A PC without a battery of its own, with a wireless mouse, headset, keyboard or controller that reports its charge to UPower. Log in and look at the bar, then open the status panel.
- **What happens:** The PC has no battery of its own, but a wireless mouse, headset or controller reports its charge. The bar shows a charging battery, the tooltip says "Battery: 0%", and the panel has a line "Battery 0%" in the place of Power Mode; by the code the power modes stay reachable behind that line, and nothing is lost.
- **Smallest repair:** Replace hasBatteries by hasInternalBatteries in main.qml, Panel.qml and PowerPage.qml. This was tried with both kinds of PC and works.
- **Test:** UNIT: a check in tests/test_look.py that refuses the word hasBatteries in the plasmoid. In the container: dbusmock's UPower with one mouse gives no battery sign, with BAT0 it gives "Battery: 63%". Real hardware: one wireless mouse on a desktop PC.
- **Seen in:** Ran the base's plasmashell 6.8.4 in a throwaway overlay (a scratch folder, case j01) at 1572832c and at faeeecdc, with dbusmock's UPower holding only a mouse (37 %) and a controller (62 %), both PowerSupply=false. The screen reader's view, the same at both commits: "button 'Status' desc='Wi-Fi: Not connected. Battery: 0%'", "button 'Battery' desc='0%'", and on the page "button '0%' desc='Plugged in'". The pictures show a charging battery in the bar. Cause: org.kde.plasma.volume/contents/ui/main.qml:33 and 219, Panel.qml:166-169, PowerPage.qml:15, 27, 35 ask hasBatteries. The base's module also offers hasInternalBatteries. With that name put in at all these places, the same mouse and controller gave no battery sign and no battery line, and a mock laptop battery still gave "Battery: 63%". No record of the project names it.

### SM-02 Turning the wheel to scroll the Sound page changes the microphone's or a program's volume as soon as a slider lies under the pointer

medium, common, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Several programs play sound, so that the Sound page is longer than the panel. Rest the pointer over the page and turn the wheel down.
- **What happens:** With two outputs, a microphone and two programs the Sound page is already longer than the panel; after about two notches a slider lies under the pointer, the page stands still, and every further notch takes 5 points from that microphone or program. An ordinary turn costs 15 to 30 points; about 19 notches on one slider bring it to 0, and it is then muted.
- **Smallest repair:** Give Slide.qml a property for the wheel that is off in SoundPage.qml, so that the page takes the wheel there. The main sliders on the first page, which does not scroll, keep it.
- **Test:** UNIT: plasmashell in a virtual KWin with PipeWire, two outputs, a microphone and two silent streams; 15 notches of the wheel over one spot of the Sound page, at three heights. The volumes of all streams and of the microphone are the same before and after, and the page has scrolled.
- **Seen in:** Ran the base's plasmashell and KWin with PipeWire, two null outputs and a null microphone (a scratch folder, w50.sh). 1572832c, six silent streams, pointer still: the page scrolled for two turns, then 'notch 3 Discord 90%' ... 'notch 15 Discord 0% muted' (each turn sent was 1.5 real notches, so about 19 real notches from 95 % to 0). With real notches (120 units), pointer at 1650,800, one every 0.4 s, on faeeecdc with two programs and on 1572832c with six: 'notch 2 mic Volume: 0.90', 'notch 3 mic 0.85' ... 'notch 8 mic 0.60'; the programs stayed at 95 %. Code: org/tgos/look/Slide.qml:63-72 (WheelHandler on every slider, unchanged in faeeecdc) inside the Flickable of SoundPage.qml:45-113; plasmoids/org.kde.plasma.volume/contents/ui/main.qml set() mutes below 1 %. No record in docs or in the look's branch names it.

### SM-04 Fortnite and all games of Epic's own launcher never appear under "Keep playing"

medium, common, shown by a run, about a part that is being built

- **When:** Install Epic's launcher with `ujust install-epic-games-launcher`, play Fortnite, open the start menu.
- **What happens:** A player whose last game was Fortnite from Epic's own launcher sees older games of Steam, Heroic or Lutris in the start menu, or no row of games at all. Epic's launcher itself can still be found by the menu's search, so nothing is lost or stuck.
- **Smallest repair:** Add a fourth reader to recent-games: the last start from whygame.epic_logs with gamelogs.EpicLog, installed games and titles from games.read_epic_log. Let the card open the launcher until a real PC has shown that an address of com.epicgames.launcher starts the game; only then add the MimeType to the menu entry.
- **Test:** UNIT: a made-up home with installations.jsonl, a launcher log and an older Steam game; Fortnite must be first, and a deleted or incomplete installation must not appear. Real hardware: press the card once with Epic's launcher closed and once with it open.
- **Seen in:** packaging/look/files/usr/libexec/tgos/recent-games:147 (faeeecdc: line 161) loops over heroic, lutris and steam only. We ran it from 1572832c and from faeeecdc on a made-up home with Epic's installations.jsonl, a launcher log that says Fortnite started one hour ago, and a Steam game played 90 days ago. Both print only: [{"name": "Old Steam Game", "open": "steam://rungameid/570", "picture": ""}]. On the same home games.read_epic_log returns OtherApp(launcher='epic', id='Fortnite', fully_installed=True), and gamelogs.EpicLog returns ('Fortnite', 3600 s ago). image/files/usr/share/ublue-os/just/60-custom.just writes the launcher's menu entry without MimeType, the same in v0.1.10; Epic's own entry has x-scheme-handler/com.epicgames.launcher (evidence/M7/eac/epic-launcher-appimage.txt:45). packaging/look/README.md names only Steam, Heroic and Lutris and does not list Epic's launcher as a gap; no record covers it.

### SM-05 After a game, the start menu opened with the Meta key still shows the list from before the game

medium, common, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Close the menu, play a game that is not the first in the row (or the first game ever on this PC), end it, press the Meta key.
- **What happens:** A game is played and ended while the menu is closed, then the Meta key is pressed: the row shows the three games from before, and on a new PC no row at all. The next opening is right, and with the mouse the list is usually right because a look starts when the pointer reaches the button.
- **Smallest repair:** Also call lookForGames() when the menu opens and take that result while nothing has been pressed, pointed at or typed yet. Or look again when a full-screen window closes, which leaves the open menu untouched.
- **Test:** UNIT: base's plasmashell on a virtual KWin; write a newer LastPlayed while the menu is closed, call activateLauncherMenu once, read the names over AT-SPI. Then the same in the lab case (VM).
- **Seen in:** Ran the base's plasmashell 6.8.4 with the look of 1572832c on a virtual KWin and made-up Steam manifests, 'Doom' getting the newest LastPlayed while the menu was closed. recent-games gave 'Doom, Hades, Portal' at once (0.156 s). Opened as the Meta key does, 6 s later: 'Hades' 'Portal' "Baldur's Gate 3"; still so 3 s later; only the second opening: 'Doom' 'Hades' 'Portal'. First game ever: first opening had no game, second had 'Doom'. Code: main.qml:72-76 (4 s after login), :139 (pointer), :80 (after closing); nothing at opening. Read at faeeecdc: the same three moments. Not confirmed: the mouse race. A press 0.3 s after the pointer reached the button already showed the new list in the one try. Not in v0.1.10, which has no look.

### SM-07 GOG games played through Heroic never appear in the start menu, although installed and just played

medium, common, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Install and play a GOG game in Heroic, then open the start menu.
- **What happens:** Heroic's stored list of GOG games always says is_installed false; which games are installed stands only in gog_store/installed.json. recent-games believes the list and leaves out every GOG game, while `tgos games` shows it as installed.
- **Smallest repair:** For GOG, take the installed ids from gog_store/installed.json (appName, not is_dlc), as launchers.read_heroic does, and ignore is_installed there. Write the test's file in the form that Heroic writes.
- **Test:** UNIT: gog_library.json with is_installed false plus gog_store/installed.json: the game appears; without its entry in installed.json it does not. Then one real GOG game in Heroic on a PC.
- **Seen in:** Ran recent-games of 1572832c and of faeeecdc on a made-up home: gog_library.json with is_installed false, gog_store/installed.json with the game, timestamp.json with lastPlayed one minute ago. Both print `recent-games: []`, while tgos.games.read_library on the same home gives OtherApp(launcher='gog', name='A GOG game', fully_installed=True, through='heroic'). Cause: recent-games:97 drops every entry with is_installed False. Heroic main, src/backend/storeManagers/gog/library.ts: line 1162 writes is_installed false; lines 598-608 set it to true only on a copy ('Create new object to not write install data into library store') and then store the unchanged objects; line 824 stores the same list again. The unit test passes because heroic_game() in tests/test_look.py writes is_installed True. No record found in the documents of the repository. packaging/look is not in v0.1.10.

### SM-12 The status panel no longer shows the charge of a wireless mouse, headset or controller

medium, common, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A wireless device with a USB receiver. Open the status panel to see how full its battery is.
- **What happens:** A PC with a wireless device on a USB receiver shows neither its name nor its charge in the panel; on a desktop PC the page says "0%, Plugged in" instead. KDE's notice at a low charge still comes, and the Energy page of "About This PC" still lists the devices.
- **Smallest repair:** On the power page repeat over BatteryControlModel and show PrettyName and Percent for every entry that is not a power supply. Show the PC's own line and the sign in the bar only when hasInternalBatteries (or hasCumulative) is true.
- **Test:** UNIT: plasmashell in the container with a UPower stand-in: a mouse and a controller without a PC battery, and again with one. Both names and percentages must stand on the page, and there must be no "0%".
- **Seen in:** The base's plasmashell with the look of faeeecdc and a stand-in for UPower with "G Pro Wireless" at 37 % and "DualSense Wireless Controller" at 62 %. `upower -d` lists both. The panel shows "button 'Battery' desc='0%'" and its page "button '0%' desc='Plugged in'"; neither device name nor value is anywhere (PowerPage.qml:25-35 has one line, from battery.percent). KDE's widget draws one BatteryItem for each device (org.kde.plasma.battery.so, batteryPrettyName and batteryPercent from the model). But "nowhere" is wrong. With the mouse at 8 % KDE's notice "Mouse Battery Low (8% Remaining)" came up, and the Energy page (kcm_energyinfo, part of "About This PC") listed both devices with 62 % and 8 %.

### SM-03 One press on a connected Bluetooth device disconnects it, and one press on the switch turns off a Bluetooth mouse and keyboard, both without asking

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Open the Bluetooth page and press the line of a connected mouse, keyboard, controller or headset, for example to see its charge. Or turn the page's Bluetooth switch off while mouse and keyboard are connected by Bluetooth.
- **What happens:** A press on the line of a connected mouse, keyboard, controller or headset sends Disconnect at once; a second press connects it again. The page's switch turns the adapter off at once, and on a PC with only Bluetooth input nothing is then left to turn it on again, by reading also not after a restart.
- **Smallest repair:** Let a press on a connected line open it with a button Disconnect, as NetworkPage.qml does. Ask before the switch turns Bluetooth off while a connected device has the icon input-mouse or input-keyboard.
- **Test:** UNIT: plasmashell without a screen and dbusmock bluez5 (its /org/bluez must list org.bluez.ProfileManager1, and Connected must be set as a property) with a connected mouse: one press must not write Disconnect to the log. Then a real Bluetooth mouse and keyboard: press the line, press the switch, restart.
- **Seen in:** Run at 1572832c in the base's plasmashell with dbusmock bluez5. One press on the connected line gave in bt.log `1798145520.266 Disconnect`, the second press `1798145523.909 Connect`. One press on the switch gave `Set /org/bluez/hci0 org.bluez.Adapter1.Powered False`. Code: BluetoothPage.qml:16-19 and 41-51. KDE's own bluetooth plasmoid (read from the base's .so) opens the line on a press and has Disconnect as a separate button on it. Its switch sends the same two settings at once, without asking.

Corrected: the base has BlueZ 5.87, and src/device.c:2315-2322 stops automatic reconnection only for a device that is not trusted. KDE's bluedevil-wizard calls Device::setTrusted (symbol seen; when it does so was not checked). So a mouse paired there should come back when it is moved. Read only: the switch also sets the rfkill block, which systemd-rfkill saves and restores after a restart (99-systemd.rules:77-79).

### SM-06 Two monitors: one touch of the brightness slider sets both to the same level

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Two monitors whose brightness the desktop can change (DDC/CI or HDR), set to different levels, for example 80 % and 30 %. Move the panel's brightness slider by one notch.
- **What happens:** Two monitors whose brightness the desktop can change stand at different levels, for example 80 % and 30 %. The panel shows only the first one's level, and every move of the slider writes one percentage to both; the panel cannot set them apart again, only System Settings, Display can, or the monitors' own buttons.
- **Smallest repair:** Show one slider for each screen, with the screen's name when there is more than one, as KDE's widget did. If one slider is to stay, move all screens by the same step with the module's adjustBrightnessRatio instead of writing one value.
- **Test:** UNIT: the base's plasmashell headless with a stand-in for org.kde.ScreenBrightness, two screens at 8000 and 3000 of 10000, one step on the slider: the two values must still differ. Real hardware: two monitors with DDC/CI.
- **Seen in:** Ran the base's plasmashell and kwin 6.8.4 headless with the look installed, and a stand-in for org.kde.ScreenBrightness with two screens at 8000 and 3000 of 10000 (a scratch folder, runs b06 at 1572832c and b06t at faeeecdc). The panel had one slider, 'Brightness', at 80. One press of the Right key gave 'SET AOC 24G2 (144 Hz) 8000 -> 7500' and 'SET Dell U2720Q 3000 -> 7500' in both runs. A press to the right made both screens 75, because Slide.by() starts from the shown value and moves 5 points; the direction was odd here, the leveling was not. Code: org.kde.plasma.volume/contents/ui/main.qml:116-117 (only index 0 is shown) and :121-127 (the same percentage goes to all); Panel.qml:116. KDE's own widget, unpacked from org.kde.plasma.brightness.so, has a Repeater over screenBrightnessControl.displays with setBrightness(displayName, value) for each, and its wheel uses adjustBrightnessRatio. install.sh removes that .so. Not named in the known records or in D-418.

### SM-08 With games shown, the thirteenth and later pinned programs are hidden without a hint

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** At least one recently played game and more than 12 pinned programs. The system pins 10 to 11 itself, and old accounts bring their favorites. For example pin three more programs.
- **What happens:** With at least one game shown, the pinned area is exactly two rows of six high and has no scroll bar, so pin 13 and later are seen only after the wheel or the arrow keys. A new pin goes to the end, so "Pin to start" seems to do nothing; the program is still in All apps and in the search.
- **Smallest repair:** Add `Bar { view: pins }` and use 2.4 rows instead of 2 when there are more than 12 pins, so that a part of row three shows. After a pin, scroll to the last one the next time the first page is shown.
- **Test:** UNIT: base plasmashell without a screen, one made-up Steam game, 15 favorites in kicker-extra-favoritesrc. A picture of the open menu must show part of row three or a scroll bar, also after one more pin through the right-click menu.
- **Seen in:** Own run of the base's plasmashell (Plasma 6.8.4, software rendering) with the look of 1572832c, one made-up Steam game and 15 favorites. The menu window was 616x529 and the picture showed exactly two rows of six, with no scroll bar and no part of row three, also with the pointer over the pins. We then right-clicked Text Editor in the search and chose 'Pin to start': the first page looked the same as before. Four presses of Down scrolled the list, and 'About This PC, Remote Desktop, Desktop Sharing, Text Editor' appeared. Without a game the same 15 pins showed three rows (2.9 rows high). Code: Menu.qml:34 (`withGames ? 2 : 2.9`) and 309-327 (GridView without a Bar); lines 374 and 397 have one. The height rule (line 39 there) and the two bars (408, 433) are the same at faeeecdc. install.sh pins up to 11 programs; the menu here showed 9, because the base has no Dashboard and no browser.

### SM-09 Pinned programs in the start menu cannot be put into another order

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Drag a pinned tile to another place, look for "move" in its right-click menu, or drag a file or program onto the start button.
- **What happens:** Dragging a pinned tile does nothing, and its right-click menu has no way to move it. The order changes only by unpinning the programs that should stand later and pinning them again; a file held over the start button opens the menu, but nothing there takes it.
- **Smallest repair:** Add "Move to front", or "Move left" and "Move right", to Actions.qml with the favorites model's moveRow, and dragging inside the grid later. Take out the DropArea on the start button until the menu can accept something.
- **Test:** UNIT, the base's plasmashell without a screen: drag the first tile onto the third with automated input, or press the new action, and read the ordering line in kactivitymanagerd-statsrc.
- **Seen in:** Case j09 at both commits with automated input: the tile Files was dragged by two places. The line "ordering=org.kde.dolphin.desktop,preferred://browser,steam.desktop,..." in kactivitymanagerd-statsrc is the same before and after, and the menu shows the same order. Reading: the kickoff folder has no Drag and no moveRow at 1572832c or faeeecdc; the only DropArea is on the start button and has no onDropped (main.qml, "a file that is held over the button opens the menu"); Actions.qml offers only pinning and the program's own actions. KDE's own menu in the base has DropAreaGridView.qml and KickoffDropArea.qml. The held file was read, not run.

### SM-10 After "Starting ..." is gone, nothing says that the game is coming, and a second press sends the start to the launcher again

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Press a game while Steam is closed or slow, so that no window comes for 10 to 60 s. Open the menu again and press the same game.
- **What happens:** The message stands for under 2 seconds, and neither the bar nor the card shows afterward that a game is starting. Whoever opens the menu again before the launcher shows a window and presses the same game sends the same address a second time; whether Steam then starts it twice, ignores it or shows an error was not tried.
- **Smallest repair:** In main.qml remember the address and the time of the last start. For about 20 s (as in klaunchrc) let the card say "Starting ..." when the menu is opened again, and send no second address for the same game.
- **Test:** UNIT: plasmashell with a stand-in for the steam address that logs and sleeps 20 s; press, reopen after 3 s, press: one line in the log, and the card says "Starting". Real PC once: press a game twice with Steam closed, 5 s apart, and note what Steam does.
- **Seen in:** Ran 1572832c and faeeecdc with a stand-in for /usr/bin/bazzite-steam that logs and sleeps 25 s. Both logs hold two calls for one game: '20:55:16.315 steam called: steam://rungameid/400', '20:55:28.332 steam called: steam://rungameid/400'. Pictures: 'Starting Portal' stands in the first one after the press and is gone in the next, about 2 s later; the bar shows no starting sign at Steam's icon in any picture, also with faeeecdc's /etc/xdg/klaunchrc (Timeout=20). Code: kickoff main.qml:48-55 (showText, then Qt.openUrlExternally); Menu.qml:86-93 refuses a second press only until the menu closes (games.starting is reset in Menu.qml:54-64). UI-32 is about programs in the bar and does not cover this way. Not shown: what the real Steam does with two addresses, and how soon its own window comes.

### SM-14 The status panel says "Connected" when the PC has no internet

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A cable is plugged in and the PC has an address, but NetworkManager reports no way to the internet (connectivity none, limited or portal).
- **What happens:** The PC has an address, but NetworkManager reports limited, portal or no connectivity. The panel, its tooltip and the screen reader's text say only "Connected", or the Wi-Fi's name; the only hint is a tiny exclamation mark on the sign for limited and portal, and for portal also a line that opens the login page.
- **Smallest repair:** In net.value, add KDE's own words when status.connectivity is 1, 2 or 3, for the cable and for Wi-Fi, or use net.status.activeConnections, which already holds the finished sentence. Use the marked sign for "none" too.
- **Test:** UNIT: python-dbusmock for NetworkManager with Connectivity 1, 2, 3 and 4, once with a cable and once with Wi-Fi: only 4 may give the plain word or the plain name.
- **Seen in:** Same headless desktop with python-dbusmock for NetworkManager (runs c14 and c14w at 1572832c; main.qml:50-60 is unchanged at faeeecdc). Cable, Connectivity 4, 3, 1 and 2: each time "button 'Status' 'Network: Connected. '" and "button 'Network' 'Connected'", while nmcli said 'connected (site only):limited' or 'connected (local only):none'. Wi-Fi: 'Wi-Fi: Home' in all four states. Pictures for the cable: a small exclamation mark on the sign for 3 (limited) and 2 (portal), none for 1. For portal the panel also shows the line 'Open Network Login Page…' (Panel.qml:140-148), so that state is partly handled. The base checks the connection (usr/lib/NetworkManager/conf.d/20-connectivity-fedora.conf: enabled=true, interval=300). KDE's text exists: NetworkStatus.activeConnections gives 'Connected to %1 (limited connectivity)', '(log in required)' or '(no connectivity)', and KDE's widget has it in its tooltip. Correction: a router without internet is normally 'limited', which has the mark; 'none' means that there is no way out at all.

### SM-16 The Dark Mode switch shows "off" on Breeze Dark and Vapor, and a press replaces the theme that somebody chose

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** An account with Breeze Dark or Vapor chosen by hand. Open the status panel and press Dark Mode.
- **What happens:** In an account with Breeze Dark or Vapor chosen by hand the switch stands on off although the desktop is dark. The first press changes the account to TGOS dark and the second to TGOS light; the chosen theme comes back only through System Settings, Global Theme.
- **Smallest repair:** When the current look is not one of the two default looks, show the switch by whether the colors are dark. Before the first change, store that look as the default for its side (DefaultDarkLookAndFeel or DefaultLightLookAndFeel in the account's kdeglobals), so that the switch leads back to it.
- **Test:** UNIT: in the session without a screen apply org.kde.breezedark.desktop. The switch must read checked, and after two presses LookAndFeelPackage must be org.kde.breezedark.desktop again.
- **Seen in:** Own run at 1572832c. After `plasma-apply-lookandfeel -a org.kde.breezedark.desktop`: `look=org.kde.breezedark.desktop colors=BreezeDark`, and the switch read `STATE Dark Mode unchecked`. First press: `look=org.tgos.dark.desktop colors=TGOSDark icons=TGOS-Dark plasma=tgos`. Second press: `look=org.tgos.light.desktop colors=TGOSLight`. The same with com.valve.vapor.desktop (switch unchecked, then TGOS dark, then TGOS light). Code: Panel.qml:183-192 binds to KDE's DarkModeControl, and install.sh sets DefaultDarkLookAndFeel and DefaultLightLookAndFeel to TGOS's looks. Panel.qml is unchanged at faeeecdc. KDE's own brightness widget in the base uses the same kind of switch, but there the default dark look is not TGOS's.

### SM-20 Two outputs of one sound chip (front headphones and rear speakers, or two screens on one card) cannot be switched in the panel itself

medium, now and then, read in the code, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Headphones in the front socket and speakers at the back of the same mainboard, or two screens on one graphics card's sound device. Open the Sound page and try to change over.
- **What happens:** With headphones and speakers both plugged into one sound chip, the Sound page shows one line that is already chosen and does not say which socket is in use. The change needs the line "Settings" at the foot of the page and there the box "Port" or "Profile"; KDE's own widget had it in the device's menu.
- **Smallest repair:** When a sink has more than one available port, show one line for each port with the port's description, and set ActivePortIndex and default together. Leave profiles to the Settings line.
- **Test:** VM with an emulated HDA card with two outputs, to see the model's Ports. Then real hardware with something in the front and the rear socket, and two monitors with speakers on one graphics card.
- **Seen in:** SoundPage.qml:34-43 and 58: one Device line for each sink. Its text is model.Description, a press sets only PulseObject.default, and `port` serves only to choose the picture. KDE's widget opens ListItemMenu (org.kde.plasma.volume.so, QML line 394) with the headings "Ports" and "Profiles" (libplasma-volume-declarative.so). The settings module kcm_pulseaudio has "Port:" and "Profile:" boxes, and Subpage.qml's last line "Settings" opens exactly that module from the Sound page (module: "kcm_pulseaudio"). Not run: the container has no sound card with ports.

### SM-21 KDE's switch that keeps the PC awake is gone, and the panel does not show which program blocks sleep

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Start a long download, then look for a way to keep the PC awake overnight.
- **What happens:** Somebody wants the PC to stay awake for a long download. The status panel has no switch for it and does not say what blocks sleep; what is left is to change the times for good in the power settings, which the page's line 'Settings' opens.
- **Smallest repair:** Add one line 'Stay awake' with a switch to the panel on InhibitionControl of org.kde.plasma.private.batterymonitor (inhibit, uninhibit, isManuallyInhibited, requestedInhibitions), and show a sign in the bar while it is on.
- **Test:** UNIT: plasmashell with powerdevil on a virtual KWin: press the switch, ask org.kde.Solid.PowerManagement.PolicyAgent for the block, switch off, ask again. VM: sleep set to one minute, the switch on, the PC stays awake.
- **Seen in:** Ran the panel of faeeecdc with stand-ins for the power profile service and logind; its page Power Mode has only 'Back', 'Power Save', 'Balanced', 'Performance', 'Settings', and 0 lines with sleep, awake or block (PowerPage.qml:21-50 of 1572832c has the same lines). KDE's widget, unpacked from the base's org.kde.plasma.battery.so: 'Manually Block Sleep and Screen Locking' (003.qml:93), the list of programs that block (:144), and the tooltip 'Middle-click to disable automatic sleep and screen locking' (005.qml:171). install.sh:32-34 removes it; main.qml:183 gives the middle click to mute. 5 and 15 minutes: docs/linux-annoyances.md item 16. D-418 says that what the panel lacks 'is in the settings, one press away'; it does not name this switch, and the settings have only the lasting change. Not settled: whether Steam or Epic's launcher keep the PC awake during a download. v0.1.10 still has KDE's widget.

### SM-68 An arrow key pressed while results arrive: the mark ends on another program and Enter opens that; the repair on the branch is only partial

medium, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Type a few letters in the start menu, press the Down key at once and then Enter.
- **What happens:** Somebody types, presses Down at once and marks a program; when the list changes a moment later, the mark jumps to the first result (1572832c) or stays on the row number while another program moves into it (faeeecdc), and Enter opens that one. On the newest commit, Down pressed before any result came leaves no row marked at all.
- **Smallest repair:** Remember which result was chosen (its name and address), look its row up again after each change of the list, and fall back to the first row when it is gone. Set `moved` only when the list has rows.
- **Test:** UNIT: a list model that grows, shrinks and changes its order after 100 ms: the choice must stay on the same program. A second case with Down before the first result: the first row must be marked. In the container: "st", Down twice within 0.1 s, Enter.
- **Seen in:** Base plasmashell, with log lines added to Menu.qml: typed "st", pressed Down twice while results came in, and Enter 0.8 s later. 1572832c: "chosen 2 System Monitor of 306", then the count changes, "chosen 0 Steam of 105", "OPENS row 0". faeeecdc still fails, in two other ways. (1) "chosen 2 System Monitor of 306", then "chosen 2 Store of 105", "OPENS row 2 2 Store": bc2fe305 keeps the row number, not the result. (2) Down pressed before the first result: "DOWN pressed, before -1 - of 0", then "chosen -1 - of 105", so nothing is marked and Enter gives "OPENS row 0". Code at faeeecdc: Menu.qml:112, 222, 247, 422. No test in tests/test_look.py names it.

### SM-24 In the Wi-Fi list the arrow keys work for the first network only, and Tab leaves the visible part after five

medium, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A house with many networks. Open the Wi-Fi page and go down with the arrow keys or Tab.
- **What happens:** With two or more networks the second Down in the list puts the keyboard on an unmarked frame, and Enter does nothing. Tab reaches the first 14 networks but does not scroll, so from the sixth on the marked line is out of sight, and the 15th and later are never reached; System Settings is the way around it.
- **Smallest repair:** Set `keyNavigationEnabled: false` on the lists of the Wi-Fi and Bluetooth pages, so that Panel.step() moves from line to line with a mark. Scroll the focused line into view with positionViewAtIndex(index, ListView.Contain) when it gets the keyboard.
- **Test:** UNIT: 46 networks from python-dbusmock. After each of 20 Down presses the focused element must be a named line inside the visible list, and Enter must open that network's line. Repeat with three devices on the Bluetooth page and look for the mark in a picture.
- **Seen in:** Own run at 1572832c with 46 made-up networks (python-dbusmock). Down 1 to 3 went to Back, the switch and Net00, each marked. From Down 4 the keyboard was on an unnamed frame (`FOCUS filler '' 1553 735 314 40`): the list scrolled, no line was marked in the picture, and Enter at Down 13 opened nothing. With Tab the lines were reached and marked, but the list did not scroll: Net05 was already below the five visible lines, Net07 to Net13 read `hidden`, and after Net13 Tab went to Settings. Cause: the ListView takes the arrow keys itself and gives the keyboard to the delegate, which is an Item around the Line (NetworkPage.qml:36-45), so Panel.qml:45-53 is not asked. On the Bluetooth page Down does reach the devices (`FOCUS check box 'Xbox Wireless Controller'`), but the picture shows no mark there. NetworkPage.qml and Panel.qml are unchanged at faeeecdc.

### SM-25 The Wi-Fi list stops taking new networks after a password line was opened and scrolled away

medium, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Open a network's password line, scroll it far out of sight, press another network, close that one.
- **What happens:** With many networks in reach, a person opens a password line, scrolls it far out of sight and closes the panel or opens another line. From then on no new network appears; it lasts until the first network's line is opened and closed again, or until the next login.
- **Smallest repair:** Add Component.onDestruction to the delegate that sets DelayModelUpdatesRole to false when the line was open. That covers the scrolled-away line; page.close() then needs no change.
- **Test:** UNIT, plasmashell without a screen and dbusmock with 40 networks: open Net 01, scroll to the end, close the panel, add a network with strength 99; it must stand at the top.
- **Seen in:** Cases r25other and r25panel at faeeecdc with dbusmock's NetworkManager and 40 networks. Net 01's password line was opened, the list scrolled to its end, and either Net 38 opened and closed, or only the panel closed and opened. Then "Phone hotspot" was added with strength 99: the pictures still show Home, Net 01, Net 02 at the top, also after the panel was closed and opened again (r25other). Control without these steps (j25control): the new network appears. In r25panel, opening and closing Net 01 again made "Phone hotspot" appear at once. Cause: NetworkPage.qml:83-87 takes the hold back only in the delegate's onOpenedChanged, and a line that was scrolled away no longer exists; page.close() (line 24) does not do it.

### SM-11 The line of a Wi-Fi network never says "Couldn't connect", and its busy sign turns for up to 10 s after a refusal

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Press a network, type the password, and the connection is refused or fails.
- **What happens:** When a connection is refused, KDE's own notice says so, but the busy sign in the panel turns on until 10 s have passed and the line then looks untouched. With a wrong password KDE's separate password window opens; the panel's own text for a failure can never appear.
- **Smallest repair:** Keep the key of the pressed network. When its state goes from connecting back to deactivated, or a refusal is reported, clear `asked` and set `failed`. Match by name as well, because the key changes from SpecificPath to Uuid once the connection is saved.
- **Test:** UNIT: plasmashell without a screen and dbusmock for NetworkManager whose AddAndActivateConnection raises an error: the text stands on the line within 1 s. Real hardware: a wrong password on real Wi-Fi.
- **Seen in:** Run at 1572832c with dbusmock NetworkManager whose AddAndActivateConnection raises an error. KDE's notice `Failed to add Cafe Free` was there at 1.2 s. The busy sign still turned in the picture at 8.8 s and was gone at 11.3 s. The line's description stayed empty up to 23 s, so "Couldn't connect" never appeared.

Code: NetworkPage.qml:29-33 waits for connectionActivationFailed. plasma-nm 6.8.4 emits it only in Handler::secretAgentError (handler.cpp:1002-1007), which is called only when showPasswordDialog is off (kded/secretagent.cpp:423-427).

Overdrawn: the player does see something. A refused request gives KDE's notice, and by secretagent.cpp a wrong password opens KDE's password window again (read, not run).

### SM-15 A half-typed Wi-Fi password is lost when another window takes the keyboard, and the panel cannot be pinned open

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Open a network's line, type part of the password, then switch to another window to look it up, or any window opens and takes the keyboard.
- **What happens:** Any window that takes the keyboard closes the panel; 0.25 s later it is back on its first page, the network's line is closed and the typed text is deleted. KDE's pop-up also lost the text when it closed, but it could be pinned open. Copying the password first and pasting it avoids the problem.
- **Smallest repair:** While a password field holds text, set hideOnWindowDeactivate to false; Escape and a press on the button still close the panel. Or keep the page, the opened line and its text for about a minute after such a closing.
- **Test:** UNIT: plasmashell without a screen and python-dbusmock for NetworkManager: type 8 letters, start a window, look at the panel or open it again: the line is open and the text is still there.
- **Seen in:** Ran the base's plasmashell 6.8.4 and KWin without a screen, with a mock NetworkManager, on 1572832c: opened 'FRITZ!Box 7590', typed 8 letters, started kwrite. The list of pop-ups was empty afterward. When opened again the panel stood on its first page, and on the Wi-Fi page the line was closed with no password field. The pop-up also closed in the same run on faeeecdc. Code: volume/main.qml hideOnWindowDeactivate: true; Panel.qml timer `afterwards` sets page = 'home'; NetworkPage.qml onHereChanged calls close(), and onOpenedChanged sets password.text = ''. Correction: KDE's own pop-up loses the text too when it closes (plasma-nm v6.8.4 applet/PopupDialog.qml:112: `model: mainWindow.expanded ? appletProxyModel : null`); only its pin prevented that.

### SM-17 A press on a Heroic game after Heroic was removed asks which program should open a technical address

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Play a game in Heroic, uninstall Heroic but keep its data, press the game in the start menu.
- **What happens:** Heroic was uninstalled and its data stayed, so its last game is still among the three games. The press says that the game starts, and then KDE's window "Choose Application" shows the address heroic://launch?... and a list of all programs; nothing says that the launcher is gone.
- **Smallest repair:** In recent-games, leave out Heroic's games when no .desktop file in XDG_DATA_DIRS names x-scheme-handler/heroic, and the same for lutris and steam.
- **Test:** UNIT: a home with Heroic's files and an XDG_DATA_DIRS without a program for heroic: no Heroic game in the list; with such a .desktop file the game is there.
- **Seen in:** recent-games of both commits on a home with Heroic's files and no Heroic program: [{"name": "Alan Wake 2", "open": "heroic://launch?appName=abc123&runner=legendary"}]. Pressed in plasmashell at faeeecdc with the desktop portals started as in a real session (case p17): "Starting Alan Wake 2", then the window "Choose Application" with "Choose an application to open 'heroic://launch?appName=abc123&runner=legendary'" and every installed program. In our container the press without a working portal window gave nothing at all, so the claim's "no message" very likely comes from the test set-up, and its KIO error probably too. A Steam game with its launcher present started without a question (case pst: "STEAM steam://rungameid/620"). Code: recent-games heroic() asks for no program; kickoff main.qml:54 ignores the answer. At faeeecdc a person can hide the card (Menu.qml:537).

### SM-22 With a virtual sound output in use, for example Bazzite's virtual headphone surround, the Sound page marks no output as chosen

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** EasyEffects, a mixer or a loopback device is the default output, or KDE's option "Show virtual devices" was on before the update.
- **What happens:** The default output is a virtual device: a mixer, a loopback, or the surround output that the Bazzite Portal sets up. The Sound page leaves it out and shows the real outputs without a tick, as KDE's widget does by default; KDE's option to show such devices is gone, so after a press on a real output the way back is only in System Settings, Sound.
- **Smallest repair:** Let the two filters keep a virtual device while it is the default one, and respect KDE's old setting showVirtualDevices for the others. Name the output in the tooltip.
- **Test:** UNIT: PipeWire null output with node.virtual=true as the default in the headless desktop: exactly one output line has a tick, and it has that device's name.
- **Seen in:** Run c22: PipeWire null output 'Voice Mixer' with node.virtual=true as the default. The Sound page lists 'HDMI TV' and 'Built-in Speakers' without CHECKED, and the wheel on the first page's slider changed voice_mixer from 100% to 85%. Run c22c: the same with a filter chain named as in Bazzite's own 'Virtual Headphone Surround' (83-bazzite-audio.just and yafti.yml, whose text says to select it as the default device); PipeWire marks it node.virtual = "true" by itself. Code: SoundPage.qml:17-18 and :41, unchanged at faeeecdc. Overdrawn: KDE's own widget with its default settings does the same. Run c22b on the plain base: both outputs listed, none CHECKED (showVirtualDevices is false by default, filterVirtualDevices: !main.showVirtualDevices). What is really lost is KDE's option 'Show virtual devices', and the device's name in the tooltip ('Voice Mixer' in KDE's). System Settings, Sound does not filter virtual devices (read in kcm_pulseaudio.so) and is one press away on the same page. That EasyEffects makes itself the default output was not seen.

### SM-27 Pressing the result of a calculation in the search does nothing

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Type 2+2 (or 6/2=) into the start menu and press Enter or click the result. Or type "spell" and a word.
- **What happens:** After typing 2+2 the menu shows 4, but Enter or a click on it changes nothing and copies nothing. The answer can be read, and a right-click offers to copy it; unit conversions and spelling lines copy their value on a press.
- **Smallest repair:** Connect requestUpdateQueryString of the result model in Menu.qml and put the text into the search field, as KRunner does. Or run the result's own copy action on a press.
- **Test:** UNIT: plasmashell without a screen: type 2+2, press Enter, then the search field says 4 or wl-paste gives 4.
- **Seen in:** Run at 1572832c (a scratch folder, v27b.sh). `2+2` and `6/2=` with Enter: the menu stays, the field still says 2+2, `clipboard: [before]`. A press on the result 4 did the same. Cause: calculatorrunner.cpp:167-174 asks for a new text (requestQueryStringUpdate), and neither Menu.qml nor KDE's own menu listens.

Two parts of the claim are wrong or missing. The spelling line does work: `spell hous` and Enter closed the menu and gave `clipboard: [sous]`, `spell house` gave `[house]`. And a right-click on the result offers "Copy to Clipboard" (picture rc.png).

### SM-28 TGOS's texts name programs by their old names, which the tiles and the bar no longer show

low, now and then, shown by a run, about a part that is being built

- **When:** Follow a text of TGOS that says "System Settings", "Konsole" or "TGOS Security Dashboard", and look for that name in the menu or the bar.
- **What happens:** A text says "System Settings", "Konsole" or "TGOS Security Dashboard", while the tile says "Settings", "Terminal" or "Security". Whoever types the old name gets the right program as the first result with the old name below it; whoever only looks at the tiles has to guess.
- **Smallest repair:** Name both once where a text sends somebody to a program ("Security (TGOS Security Dashboard)"), and add update, updates, problem and crash to Keywords in packaging/dashboard/org.tgos.Dashboard.desktop.
- **Test:** UNIT: a test that searches the texts for players for the old names in names.NAMES without the new one beside them. In the container: search for "updates" and expect the dashboard among the results.
- **Seen in:** names.py:12-19 renames the menu entries. The old names stay in texts for players at faeeecdc: dashboard/notice.py:86, 114, 116, 148 ("TGOS Security Dashboard"), tgos-failed-updates:227-242 ("in Konsole"), docs/when-something-goes-wrong.md:30, 257, 271. we typed the names into the start menu of faeeecdc. "tgos" and "tgos security dashboard" give one result, "Security" with "TGOS Security Dashboard" below it. "system settings" gives first "Settings / System Settings", and "konsole" gives first "Terminal / Konsole". "updates", "problems" and "crash" do not find the dashboard. The help page tells people to type TGOS or konsole, and both work.

### SM-30 Amazon games played through Heroic never appear among the last played games, because their ids contain dots

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Play a game of Amazon Games in Heroic, open the start menu.
- **What happens:** Heroic's settings library splits an Amazon id such as amzn1.adg.product.<uuid> at its dots and stores the time of playing in nested entries. recent-games looks for the whole id as one key, finds nothing and leaves every Amazon game out of the start menu's row; games of the other stores are shown.
- **Smallest repair:** When times.get(app) is no dictionary, follow app.split(".") through the nested dictionaries, and use the entry only if the end is a dictionary with lastPlayed.
- **Test:** UNIT: timestamp.json with the nested id, as conf writes it, and nile_library.json with the whole id: the game must be in the list, and an id without dots must still work.
- **Seen in:** Read in Heroic's main branch: src/backend/launcher.ts:155, 296 and 302 write tsStore.set(`${appName}.lastPlayed`, ...), the store is an electron-store ^8.2.0 without other options, and nile/library.ts:103-104 takes app_name from product.id. Ran conf 10.2.0, the library below electron-store 8.2.0, with the id 'amzn1.adg.product.<uuid>': timestamp.json became {"amzn1": {"adg": {"product": {"<uuid>": {"lastPlayed": ...}}}}}. recent-games of 1572832c and of faeeecdc on that home printed only the Epic game beside it ('Rocket Test'); with the same id as one flat key it printed 'Amazon Test Game' first. Code: recent-games:95, times.get(app). The id's form also stands in tests/test_launchers.py:198. Lowered: the other stores and launchers still appear, and nothing is lost.

### SM-31 Games that were added to Steam by hand never appear among the games played last

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Add a program to Steam with "Add a Non-Steam Game", play it, open the start menu.
- **What happens:** recent-games reads only Steam's appmanifest files, so an entry made with 'Add a Non-Steam Game' is missing from the row, although `tgos games` names it. Nothing breaks: the row shows other games, or is not there.
- **Smallest repair:** Read userdata/*/config/shortcuts.vdf with launchers.parse_binary_vdf, use LastPlayTime, leave out hidden entries and launchers, and open steam://rungameid/ with (appid << 32) | 0x02000000.
- **Test:** UNIT: a home with a shortcuts.vdf and a LastPlayTime: the game appears with the right address. Then one real entry in Steam: does Steam write LastPlayTime, and does the address start it?
- **Seen in:** Ran recent-games of 1572832c and faeeecdc on a home with userdata/12345678/config/shortcuts.vdf (AppName, Exe, appid, LastPlayTime two minutes ago). Both print `recent-games: []`; tgos.games.read_library on the same home gives ('steam-shortcut', 'A game added by hand', True), and launchers.parse_binary_vdf returns LastPlayTime and appid from the file. recent-games:51-75 reads only appmanifest_*.acf. The file was made from the known format, not by a real Steam. The README and D-416 name Steam, Heroic and Lutris as sources and do not say that Steam's own shortcuts are left out.

### SM-35 Two sounds of the same program have the same name on the Sound page

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Play two tabs with sound in Firefox, open the Sound page.
- **What happens:** When one program plays two sounds, for example two tabs of a browser, the page shows its name twice with a slider each. Nothing says which slider belongs to which sound, while KDE's widget added the sound's title.
- **Smallest repair:** Build the name as KDE does: the program, then " · " and Properties["media.name"], with the same filter for meaningless names.
- **Test:** UNIT: two pacat streams with the same client name and different media.name: two different texts on the page.
- **Seen in:** Run at 1572832c with PipeWire and two pacat streams, application.name Firefox, media.name `Rick Astley - YouTube` and `Twitch stream`. The Sound page has two lines `slider 'Firefox'`, and the picture shows "Firefox" twice with nothing else. Code: SoundPage.qml:83 takes only Client.name. KDE's StreamListItem.qml (plasma-pa 6.8.4) adds media.name behind " · ", except for names like playback, audio or stream.

### SM-36 With Do Not Disturb on, the bar shows the same crossed-out bell twice

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Switch on Do Not Disturb and look at the bar.
- **What happens:** While Do Not Disturb is on, KDE's notification item appears in the tray with a crossed-out bell, and the status button shows the same sign a few points beside it. Both are true; it only looks odd and takes some room.
- **Smallest repair:** Remove the bell from the status button and leave it to KDE's notification item, which also opens the list of missed notices.
- **Test:** UNIT: plasmashell in the container with Do Not Disturb on, picture of the bar: one bell.
- **Seen in:** plasmoids/org.kde.plasma.volume/contents/ui/main.qml:211 (faeeecdc: line 236). Plasmashell of the base with the look of faeeecdc, Do Not Disturb pressed in the panel: the picture of the bar has a crossed-out bell on the left of the tray's arrow and the same one on its right, in the status button. The screen reader's list has "button 'Notifications' desc='Do not disturb mode active; middle-clic..." beside "button 'Status'". Switched off again, both are gone.

### SM-37 'Configure Status…' in the right-click menu opens a window without any setting for sound or network

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Right-click the status panel's button and choose "Configure Status…".
- **What happens:** A right click on the status button and 'Configure Status…' opens a window with a keyboard shortcut and 'About' only. The real settings are in the panel itself, behind the line 'Settings' at the foot of each page.
- **Smallest repair:** Give the widget contextualActions for the settings of sound, network, Bluetooth and power with KCMLauncher.openSystemSettings, and take the empty entry out with Plasmoid.removeInternalAction("configure"), as KDE's brightness widget does.
- **Test:** UNIT: read the entries of the right-click menu; each opens a settings page that is in the image, and 'Configure Status…' is not there.
- **Seen in:** Ran 1572832c: the right-click menu has 'Configure Status…', 'Add or Manage Widgets…', 'Show Panel Configuration'. The first opens the window 'Status Settings' with two pages only, 'Keyboard Shortcuts' and 'About'. The menu is the same at faeeecdc. The base's KDE volume widget sets its own configure action, 'Configure Audio Devices…', which opens kcm_pulseaudio (org.kde.plasma.volume.so, 004.qml:788-798), and has the switch 'Raise maximum volume' (:744). Overdrawn: 'nothing says so'. Each page of the panel ends with the line 'Settings', which opens the page for sound, network, Bluetooth or power (Subpage.qml:60, module in each page). Not in v0.1.10.

### SM-38 The Wi-Fi page reopens where it was scrolled to, with the connected network out of sight

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Scroll the Wi-Fi list down, close the panel, open the Wi-Fi page again.
- **What happens:** A person scrolls down a long list of networks, closes the panel and opens the Wi-Fi page again. The list still stands at the old place without a scroll bar, so the connected network on top is not seen; the first page of the panel does name it.
- **Smallest repair:** In NetworkPage's onHereChanged, call list.positionViewAtBeginning() when the page is opened; on the Sound and Bluetooth pages set the view back in the same way.
- **Test:** UNIT: 46 networks from python-dbusmock in the headless desktop: scroll, close, open again; the connected network must be the first line in sight.
- **Seen in:** Headless desktop with 46 Wi-Fi networks from python-dbusmock, 'Home' connected (runs c38 and c14w at 1572832c; Panel.qml and NetworkPage.qml are unchanged at faeeecdc). First opening: "check box 'Home' CHECKED" on top. After 14 steps of the wheel, closing the panel and opening the page again: "Home is not in sight"; the pictures show the list still at Net-23 to Net-26, also 12 seconds later, after a scan, and with no scroll bar in sight. Code: Panel.qml:19-20 and 196-203 keep a page once made, NetworkPage.qml:22-24 resets only the opened line and the failure. Softened: the first page, which one has to pass, names the connected network ("button 'Wi-Fi' 'Home'" in the same run), so the belief that the PC is offline is unlikely. The other pages are kept in the same way (read).

### SM-39 After closing a network's line, a gap can stay in the Wi-Fi list and two names can lie on each other, when a network came or went meanwhile

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Open a network's line, wait until the strength of some networks has changed, close the line.
- **What happens:** Networks that appeared or vanished while a line stood open are put into the list while that line is still getting smaller. In about one closing in eight of that kind, lines stay 44 points too low: an empty place, and sometimes two names almost on the same spot, until the list is laid out again. Changes of strength alone did not do it.
- **Smallest repair:** Release the held changes only when the height has reached its end (when the animation of `height` stops), or call list.forceLayout() about 300 ms after a line was closed.
- **Test:** UNIT: python-dbusmock adds and removes access points while a line is open; after closing, each line's y must equal the sum of the heights above it. Repeat at least 30 times, because it depends on timing.
- **Seen in:** Ran plasmashell with a mock NetworkManager. The trigger in the claim is wrong: with changed strengths alone there was no gap in 45 rounds of opening and closing (15 with the unchanged page, 30 with a copy of NetworkPage.qml that logs each line's y). When networks appeared or vanished while the line stood open, 3 of 23 rounds went wrong, e.g. rows [[Home,0,40],[Cafe Free,84,40],...]. In some, two lines lie on each other: [New7,124,40],[Cafe Free,120,40]. A second run stopped at a gap: [New5,120,40],[Printer-Setup,204,40],[Neighbor5G,200,40], the same after closing and reopening the panel, and the picture shows the empty place. Likely cause: the held changes are released at the press (NetworkPage.qml onOpenedChanged, setData DelayModelUpdatesRole), so the `displaced` movement aims at places reckoned with the old height. NetworkPage.qml is unchanged at faeeecdc.

### SM-40 Some renamed programs have English names in eight languages, "Store" first of all

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Choose one of these languages and look at the pinned programs and the list of all programs.
- **What happens:** names.py takes the words of GenericName for the other languages; where the base has none, the new English name stands there. Store is English in Danish, Spanish, Italian, Korean, Norwegian, Dutch, Portuguese and Russian, and Passwords, Find Files, Desktop Sharing and Help in one to three languages each.
- **Smallest repair:** Extend the table SHORT in names.py (it is there since bc2fe305) by Store, Passwords, Find Files, Desktop Sharing and Help. Give Security names only if the dashboard itself gets other languages.
- **Test:** UNIT: run names.py on the base's desktop files. For each name and each language of words.js the name must exist and differ from the English one, except for a short list of words that are the same on purpose (Terminal).
- **Seen in:** we ran install.sh (with names.py) of both 1572832c and faeeecdc over the base and read the written desktop files for the 20 languages other than English. The result was the same for both: `Store English in: da es it ko nb nl pt ru`; `Passwords English in: da nb pt`; `Find Files English in: ja nb`; `Desktop Sharing English in: ja nb`; `Help English in: nb`. Terminal is the same word in most languages. In Spanish the store had a name of its own before (Name[es]=Bazar). In a session with pt_PT the pinned programs read 'Gestor de Ficheiros, Steam, Lutris, Store, Definições de Sistema'. Security (read, not in this run's image): org.tgos.Dashboard.desktop has no translated names, so it is English in every language.

### SM-41 Lutris and Heroic games on an unplugged drive or in a deleted folder stay among the last played games

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Play a game of Lutris or Heroic that lies on a USB drive, unplug the drive (or delete the folder), press the game in the menu.
- **What happens:** The launcher's own list still calls the game installed, so the card stays while the game's folder is missing. A press opens the launcher, which cannot start the game; Steam's games are not affected.
- **Smallest repair:** Read directory in the Lutris query and install.install_path in Heroic's entry, and leave the game out when L.there() says no. there() already answers yes when no absolute path is known.
- **Test:** UNIT in tests/test_look.py: a Lutris row and a Heroic entry that name a missing folder are not in the list, and are there again when the folder exists.
- **Seen in:** recent-games of both commits, run on made-up homes. Lutris game with directory=/run/media/p/USB/x that does not exist: [{"name": "Battle Net Thing", "open": "lutris:rungameid/7"}]. Heroic game with install_path=/run/media/p/USB/AlanWake2 that does not exist: listed too. The query in lutris() does not read the column directory, and heroic() does not look at install. tgos games asks there() for the same games (src/tgos/launchers.py:405, 428-430, 507-511). Steam's games on a missing drive are not listed, because their manifests lie on that drive (read). What Lutris and Heroic say after the press was not run.

### SM-44 On a Linux account shared by several Steam users, one sees the games the other played

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Two people use the same Linux account with two Steam users. One plays, the other opens the menu.
- **What happens:** Two people share one Linux account and change the user inside Steam. The start menu shows the last games of both, whoever is logged in to Steam, and a press can lead to a game that this user does not own.
- **Smallest repair:** Find the user with MostRecent 1 in config/loginusers.vdf and use the LastPlayed times and hidden games of that user's localconfig.vdf; use the manifest's time only when that file cannot be read or has no entry.
- **Test:** UNIT: a made-up Steam folder with two users, different LastPlayed values and one game hidden by only one of them. Then once with a real Steam that has two users.
- **Seen in:** recent-games:51-75 takes LastPlayed from appmanifest_*.acf and reads no user from loginusers.vdf or localconfig.vdf. We ran it from 1572832c and faeeecdc on a made-up Steam folder with two users: Ben is the one logged in last, and each has one game in his own localconfig.vdf. Both print: Ben is logged in, the menu shows: ["Anna's game", "Ben's game"]. From faeeecdc on hidden(root) also joins the hidden games of all users, so a game that one user hid is missing for the other. The files are made up; no real Steam with two users was read.

### SM-45 The power button's menu has no 'Switch User' and no 'Hibernate'; both are found only by typing

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A PC with two accounts, or one on which hibernation is set up. Open the start menu's power button.
- **What happens:** On a PC with two accounts, or one on which hibernation was set up, the power button does not offer these two. Typing 'switch user' or 'hibernate' in the same menu shows them.
- **Smallest repair:** Add two entries to the menu 'choices': 'Switch User' with visible: session.canSwitchUser (best only with more than one account) and 'Hibernate' with visible: session.canHibernate.
- **Test:** UNIT: plasmashell with python-dbusmock's logind that can hibernate and has two users: both entries are there, and without them they are not. VM with two accounts: 'Switch User' leads to the login screen.
- **Seen in:** Ran both menus with a stand-in logind that has two sessions and CanHibernate 'yes'. TGOS's power button (picture): Lock, Log Out, Sleep, Restart, Shut Down. KDE's menu: Sleep, Hibernate, Restart, Shut Down as buttons. Against the claim: typing in TGOS's menu finds both: 'switch user' gave "button 'Switch User'", 'hibernate' gave "button 'Hibernate' desc='Suspend to disk'". Code: Menu.qml:480-490. canSwitchUser and canHibernate are in the base's sessions module. TGOS sets up no hibernation, and KI-34 names it as a limit of Protected Gaming Mode. Not in v0.1.10.

### SM-46 Airplane mode, the hotspot button and sharing a Wi-Fi password are gone with KDE's network widget, and airplane mode is not named

low, now and then, shown by a run, about a part that is being built

- **When:** Look for airplane mode or a hotspot in the panel or in the search. Or press the airplane key of a laptop and open the panel.
- **What happens:** With airplane mode on, the panel says only "Off" for Wi-Fi, and switching Wi-Fi on ends airplane mode without saying so. Airplane mode, the one-press hotspot and the QR code of a network have no button in the panel, are not found by the start menu's search, and have no page of their own in System Settings.
- **Smallest repair:** When Network.Configuration.airplaneModeEnabled is true, show KDE's text "Airplane mode is enabled" as the value of the line and on the page. Add a hotspot line at the foot of the network page where handler.hotspotSupported is true, or correct the sentence in D-418.
- **Test:** UNIT: AirplaneModeEnabled=true in plasma-nm in the headless desktop: the line and the page must name airplane mode. Real hardware: a laptop's airplane key, then read the panel.
- **Seen in:** Run c46 at 1572832c (the lines are unchanged at faeeecdc): with AirplaneModeEnabled=true in ~/.config/plasma-nm the panel says "button 'Wi-Fi' 'Off'" and the tooltip 'Wi-Fi: Off.'; the switch on the page wrote AirplaneModeEnabled=false and WirelessEnabled True without a word. Run c46s: the search for 'hotspot' and for 'airplane' offered only 'Search DuckDuckGo for ...'. KDE's widget, unpacked from the base's .so, had an airplane button, 'Hotspot', 'Share' (password or QR code) and the text 'Airplane mode is enabled'. D-418 says that what is missing is 'in the settings, one press away'. That does not hold here: `systemsettings --list` has only kcm_networkmanagement of the network pages, not kcm_mobile_hotspot, and no words for airplane mode or a hotspot were found in it. Not shown: what the airplane key of a laptop sets; this run used KDE's own setting. Such a key may only block the radios, and the panel then also says 'Off' (main.qml:53, read).

### SM-47 In 41 languages the start menu and the status panel mix English words with KDE's translated ones

low, now and then, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Choose a language that KDE knows and TGOS's own list of words does not, for example Romanian, and open the menu.
- **What happens:** For a language without a row in words.js, all of TGOS's own words fall back to English, also those that KDE has translated (Search, Power, Off, Connecting). In about 25 of these languages everything around them is translated.
- **Smallest repair:** Keep the 21 rows, and for every other language ask KDE's catalogs (i18nd/i18ndc) for the words that exist there before using English. Correct the sentence in the README and in words.js.
- **Test:** UNIT: for every language in the base's /usr/share/locale without a row in words.js, no word may be English when one of the named catalogs has a translation.
- **Seen in:** Ran the look on 1572832c with LANG=ro_RO.UTF-8: 'Search', 'All apps', 'Power', 'Account: p' and 'Sound' are English beside 'Configurări de sistem', 'Volum audio', 'Nu deranja', 'Regim întunecat'. Counted in the base: 63 languages have a catalog for KDE's start menu, 41 of them (not 42) have no row in words.js; for the status panel 34 of 56. About 25 of the 41 have the menu's catalog at least 85 % translated. KDE does have some of the words, in Romanian for example: Power -> Alimentare, Search -> Caută, Off -> Dezactivat, Connecting -> Se conectează, Plugged In -> Atașat, Connection Failed -> Conexiunea a eșuat. So the comment in words.js and the README ('the few that KDE does not have') are not right for these. No KDE text was found for 'All apps', 'Starting %1', 'Keep playing' and 'Account'.

### SM-13 KDE's network, battery, Bluetooth or brightness widget that somebody put directly into the bar becomes a dead button named 'Unknown'

low, rare, shown by a run, about a part that is being built

- **When:** An account from before the update has one of these four widgets directly in the bar or on the desktop. Update and log in.
- **What happens:** An account has one of these four widgets directly in the bar, not inside the tray, where KDE has them. After the update each is a colored square named 'Unknown' that does nothing; the status panel stands beside them, so no function is lost, and a right click can remove them.
- **Smallest repair:** Where the status panel is added or already there, drop parts of the four removed kinds from every bar and from the desktop, in floating_bar() and in status_panels(). Keep the list of kinds equal to the one in install.sh.
- **Test:** UNIT: a settings file with the four widgets in a bar and on the desktop: none is left in the file and in AppletOrder. A second check compares the list with install.sh:32.
- **Seen in:** Ran look-for-this-account of 1572832c and faeeecdc on a bar with the four widgets: AppletOrder=3;4;26;5;27;7;28;22;23;24;25;9 and 3;4;5;6;7;26;22;23;24;25;9;10, so 22 to 25 (network, battery, Bluetooth, brightness) stay in both. Plasma then showed four times "button 'Unknown'" and logged 'Could not find requested component: org.kde.plasma.battery' (and the other three). The picture shows four equal colored squares beside the clock. install.sh:32-34 removes the widgets; GONE (look-for-this-account:17) does not name them. Widgets on the desktop itself: left in the file by the script, not seen drawn by me. A volume widget placed by hand becomes the status panel and is fine. UI-21 is about the tray and does not name this. Not in v0.1.10.

### SM-18 Games hidden in Lutris or Heroic still stand with name and picture under "Keep playing"

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Hide a game in Lutris or Heroic, play it, then open the start menu in front of others or in a stream.
- **What happens:** A game that somebody hid in Lutris or Heroic and played as one of the last three is shown in the start menu like any other. The newest commit reads only Steam's hidden list, but lets the person take a single game out with a right-click.
- **Smallest repair:** In recent-games leave out Lutris's games that are in the category '.hidden' (join games_categories and categories, only when the tables exist) and Heroic's ids in games.hidden of store/config.json.
- **Test:** UNIT: made-up homes of Lutris and Heroic with one hidden and one normal game each, also with an older pga.db without the category tables: only the normal games appear.
- **Seen in:** Ran recent-games of both commits on made-up homes (a scratch folder; the pga.db has the tables of the base's lutris/database/schema.py:57-64, with the hidden game in the category '.hidden'; Heroic's hidden list as games.hidden in store/config.json). Output on 1572832c and faeeecdc: "SM-18 lutris ['Hidden Lutris Game', 'Open Lutris Game']", "SM-18 heroic ['Hidden Epic Game', 'Open Epic Game']". Heroic's type for it: src/common/types/electron_store.ts:41, read from its repository. Lutris itself leaves .hidden out (lutriswindow.py:638-639). Eased in faeeecdc: a right-click on a game takes it out of the menu for good (Menu.qml 'aside', main.qml hideGame). UI-05 names only Steam, GL-52 only the page Games.

### SM-19 When the first look for games after the login takes longer than 5 s, the start menu has no row of games until the next look

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A Steam library on a hard disk or USB drive that needs more than about 5 s for its first answer. Log in, or bring the pointer to the start button.
- **What happens:** If a drive with a Steam library needs more than 5 s for its first answer right after the login, the reader is ended without output and the menu opens without the games. The next look, when the pointer comes to the button or the menu closes, brings them; once a list was there, a slow drive no longer takes it away.
- **Smallest repair:** Print what was found so far when the time is up (a handler for SIGTERM or SIGALRM in recent-games), and read the main library first. A stored last list would also cover the login.
- **Test:** UNIT: recent-games with a second library whose first access waits 8 s must still print the games of the first one within 5 s. Real hardware: a USB hard disk put to sleep before the login.
- **Seen in:** Reader run with an LD_PRELOAD that makes the first access to a second library wait. 8 s gave `exit 124`, no output, after 5.0 s. 3 s gave the three games of the main drive. Both the same at faeeecdc.

The menu's part is overdrawn. main.qml:57-70 keeps the old list when the answer is empty. Run in plasmashell with looks 2 and 3 slow: openings 1 to 4 all showed `'Portal 2' 'Hades' 'Celeste'`. With look 1 slow: opening 1 had no games, openings 2 to 4 had all three.

### SM-23 Several sound outputs of one card look the same, because the end of a long name is cut off

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A sound card with several outputs whose names differ only at the end, for example two screens on one AMD card or a mainboard with professional outputs.
- **What happens:** A name longer than about 35 letters loses its end, and there is no tooltip. When one card offers several outputs at once (profile 'Pro Audio', some laptops), their lines are identical; with a card's normal profile there is only one line per card.
- **Smallest repair:** Cut in the middle instead of at the end for these lines (Text.ElideMiddle), or put the port's description into the second line that Line.qml already has (`about`).
- **Test:** UNIT: three null outputs whose names differ in the last word; a picture must show three different texts. Real hardware: a card set to 'Pro Audio'.
- **Seen in:** Ran the Sound page on 1572832c with null outputs. The picture shows 'Starship/Matisse HD Audio Controll…' for '... Pro 3', '... Pro 7' and '... Analog Stereo' alike; only the text for screen readers is whole. SoundPage.qml gives Line only `text: model.Description` (elided at the right, Line.qml), no `about` and no tooltip. Correction of the trigger: base usr/share/alsa-card-profile/mixer/profile-sets/default.conf has no [Profile] with several outputs, so a normal card offers one output at a time. Two screens on one AMD card therefore give one line, not two (read, not run on a card). Several long names of one card need the profile 'Pro Audio', chosen by hand, or a laptop whose sound chip lists HDMI 1, 2 and 3 separately. The usual pair, 'Navi 31 HDMI/DP Audio …' and 'Starship/Matisse HD Audio …', is cut but can be told apart. KDE's widget also cuts names at the end (ListItemBase.qml:163), but it is wider.

### SM-26 "Keep playing" stands over an empty strip when the menu is opened in the first seconds after login and the first look finds no game or fails

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** The last session had games. Log in, open the menu in the first seconds, and the reader then finds nothing or fails (for example the drive with the games is not there).
- **What happens:** Only before the first look of a session has ended (it starts 4 s after login or when the pointer comes to the button), and only when the last session had games and this look finds none or fails: the heading stays over an empty strip until the menu is closed. The next opening is right; after a failed look the row is missing until a look succeeds.
- **Smallest repair:** In the catch branch do not set games to be known, and start one more look. When the first answer comes while the menu is open and holds no game, show one quiet line in the strip in place of nothing.
- **Test:** UNIT: games=true and a reader that fails, or prints [], after 3 s; the menu is opened before the answer. The picture has no heading over an empty strip, and a good reader afterward brings the games back at the next opening.
- **Seen in:** Ran faeeecdc with games=true in the menu's settings and a stand-in reader that ends after 3 s, once with an error and once with '[]'. Pictures share/o/k26/fail3-b.png and empty3-b.png: the heading 'Keep playing' with nothing below it, then 'Pinned'. fail3-c.png and empty3-c.png: closed and opened once more, the heading and the strip are gone. Code (same in 1572832c): kickoff main.qml:65-68 sets gamesKnown also after an error; Menu.qml:148 decides withGames only when the menu opens, and Menu.qml:264-296 shows heading and height by withGames alone.

### SM-29 On a screen lower than about 475 points the start menu shows games but no pinned programs

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A screen of 1920x1080 at 200 % (960x540 points), or smaller, with at least one recently played game. Open the start menu.
- **What happens:** With recently played games and a very low screen (for example 1280x800 at 200 %), the heading 'Pinned' stands with nothing below it. At 1920x1080 and 200 % one full row is there and the second is cut in half; the list can be scrolled, but no bar shows it.
- **Smallest repair:** Leave the row of games out (withGames false) when less than one cellHeight would be left for the pinned programs, and add the look's Bar to the GridView as the other lists have it.
- **Test:** UNIT: plasmashell on a virtual KWin at 640x400 and 960x540 points with three games: one full row with names is inside the visible area.
- **Seen in:** Pictures from the base's plasmashell with three games. 1920x1080 set to 200 % (screenGeometry 960x540) and 853x533: one full row of six pinned programs with names, below it the upper half of the second row. 640x400: 'Pinned' and 'All apps' with nothing below. So the claim's own test (one full row with names) passes at the first two sizes, and the half row is itself a hint that the list goes on. Code: Menu.qml:33-34 and 39 (height limited by start.room), :309-327 (the GridView gets the rest and has no Bar). By the sizes in the pictures the first row's names go below about 475 points of height, for example 1280x800 at 175 % or more. The arrow keys move the list (Menu.qml:134), 'All apps' and the search work. Not in v0.1.10.

### SM-33 The page for power modes does not say why a mode was refused, held by a program or limited by heat

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Choose a power mode that the system refuses, or open the page while a program (for example a game helper) holds a mode or the PC is limited by heat.
- **What happens:** A refused choice ends the busy sign and the mark stays where it was; a mode that a program holds moves the mark, and a limit by heat changes nothing on the page. The reason, which PowerDevil knows and KDE's widget named, is shown nowhere.
- **Smallest repair:** Add one text line below the modes in PowerPage.qml from profileError, inhibitionReason, degradationReason and profileHolds, with KDE's own translated sentences.
- **Test:** UNIT, plasmashell without a screen, org_kde_powerdevil and a stand-in for org.freedesktop.UPower.PowerProfiles that refuses a change and then reports a hold and a limit: the page must have a line with the reason each time.
- **Seen in:** Case j33 at faeeecdc with the base's org_kde_powerdevil and a stand-in for the power profile service that refuses every change. Pressing Performance reached the service ("Set ActiveProfile performance"), and the page afterward has only Power Save, Balanced, Performance and Settings, with the mark on Balanced. Then PerformanceDegraded=high-operating-temperature and a hold on power-saver: PowerDevil reported "high-operating-temperature" and "power-saver", the mark moved to Power Save, and the page has no other line. No file of the look names inhibitionReason, degradationReason or profileHolds; profileError is used only to end the busy sign (PowerPage.qml:18). KDE's widget in the base has the texts, for example "Failed to activate %1 mode" and "Performance may be reduced because the computer is running too hot."

### SM-34 Online through a phone by Bluetooth or a mobile modem, the status panel says "Not connected"

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Connect the PC to the internet through a phone by Bluetooth, or through a mobile modem, without cable and Wi-Fi.
- **What happens:** The PC is online over Bluetooth or a modem, without cable and Wi-Fi. The button's text and the panel's line say "Network: Not connected", while the page behind that line shows the active connection.
- **Smallest repair:** In main.qml let `value` fall back to the name of NetworkManager's active main connection, or at least to "Connected" when the sign begins with network-mobile- (but not network-mobile-available) or network-wireless-bluetooth. Say "Not connected" only when there is none.
- **Test:** UNIT: python-dbusmock for NetworkManager with a Bluetooth device, a modem and, as the control, a cable as PrimaryConnection; read the text of the button Status.
- **Seen in:** Ran faeeecdc with a python-dbusmock NetworkManager (a scratch folder, nmteth.py). Cable: "button 'Status' desc='Network: Connected. '". Phone by Bluetooth: "desc='Network: Not connected. '" while nmcli says 'connected:full' and 'Pixel 9 Network:bluetooth:activated', and the page lists 'Pixel 9 Network'. Modem, now run too: 'Network: Not connected' with 'Mobile internet:gsm:activated'. Code: plasmoids/org.kde.plasma.volume/contents/ui/main.qml, `wired` needs a sign that begins with network-wired, and `value` else knows only the Wi-Fi name; plasma-nm 6.8.4 libs/connectionicon.cpp:379-390 and 454-481 give network-wireless-bluetooth and network-mobile-*. By reading, a phone tethered by USB is an Ethernet device and is not affected.

### SM-42 When Heroic's list of an Epic library is larger than 4 MiB, none of its Epic games appears in the start menu

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** An Epic account with about 1,500 or more titles in Heroic. Play one, open the menu.
- **What happens:** Heroic keeps the whole Epic library in one file, with every add-on's record; made-up lists passed 4 MiB between 600 and 2,700 titles, depending on the add-ons. The reader then refuses the file and leaves out all Epic games without a word; games of the other stores and launchers still appear.
- **Smallest repair:** Let read_json take a limit and use 32 MiB for Heroic's lists in recent-games. In the made-up lists a 3.6 MiB file was read and searched in 0.14 s.
- **Test:** UNIT: a legendary_library.json of 6 MiB with one played game: it appears, and the reader stays below its two seconds.
- **Seen in:** Ran recent-games of both commits with made-up lists in Heroic's form: '2000 titles, 0 DLC each file 3.03 MiB' shows the games, '2700 titles, 0 DLC each file 4.08 MiB []'; '600 titles, 2 DLC each 3.63 MiB' shows them, '900 titles, 2 DLC each 5.44 MiB []'. Code: src/tgos/games.py:66 (4 MiB), read_small raises 'too large', recent-games:129-133 turns that into None. The number of titles depends on the add-ons: Heroic writes the store's whole record of every add-on into the file (dlcList: dlcItemList in src/backend/storeManagers/legendary/library.ts), so a library with many of them reaches the limit with fewer titles. No real file of this size was seen.

### SM-43 Programs from Steam that are not games take places in "Keep playing", and a game whose name begins with "Proton" is hidden

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Use Wallpaper Engine, Lossless Scaling or OBS from Steam every day, open the menu.
- **What happens:** Every installed Steam program with a last time of playing counts as a game, so three often used programs fill the row. A game such as Proton Pulse is taken for Steam's own tool and never appears.
- **Smallest repair:** Leave out a short list of known program ids, or read the type from Steam's appinfo. Narrow the name rule to Proton followed by a version, Experimental, Hotfix or an anti-cheat runtime.
- **Test:** UNIT: manifests of 1905180, 993090, 620 and one named "Proton Pulse": only the last two are listed.
- **Seen in:** recent-games run on made-up manifests, all played before now: OBS Studio (1905180), Lossless Scaling (993090), Wallpaper Engine (431960), then Portal 2 and Proton Pulse. At 1572832c the output is exactly the first three; Portal 2 is pushed out. Proton Pulse, although played last of all, is missing at 1572832c and at faeeecdc, because games.py:77 TOOL_NAME matches `^(Proton\b`. At faeeecdc the reader gives up to 12 entries and a person can take a card out of the row.

Less likely than claimed: from general knowledge, not checked here, these programs are Windows programs that few people start daily through Steam on Linux.

### SM-48 Danish, Norwegian and Portuguese show four to six English texts in the menu and the panel, and no check would see more of them

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Choose one of these languages and open the status panel and its pages.
- **What happens:** 39 texts are borrowed from 13 catalogs of KDE, and KDE itself has no translation for a few of them in these three languages. If a later KDE changes one of these texts, it is English in every language, and neither a test nor the build says so.
- **Smallest repair:** Let check.py look up every borrowed text in the base's catalogs and stop when one is missing in a language that is not on a short list of known gaps. Give own words in words.js for Back, Dark Mode and Pair Device….
- **Test:** UNIT: the script described here, run against the .mo files of the base at the end of install.sh; it must fail when one text in a QML file is changed by a letter.
- **Seen in:** we took every i18nd text out of the QML files of 1572832c and looked it up in the base's .mo files: `39 texts from 13 catalogs`. Missing in Danish 4 (Pair Device…, Dark Mode, Edit Applications…, Back), in Norwegian 4 (Pair Device…, Dark Mode, Input Devices, Output Devices), in Portuguese 6 (Pair Device…, No devices paired, Dark Mode, Brightness, Keyboard Backlight, Back), and 0 in the 17 other languages. faeeecdc adds one more for Portuguese (Clear search). In a session with pt_PT the panel showed `check box 'Dark Mode'`, `button 'Back'` and `button 'Pair Device…'` among Portuguese lines. tests/test_look.py:694 checks only words.js, and the new check.py checks modules, icons, fonts and looks, but no texts.

### SM-49 A pinned program whose name has a long first word and more words after it is drawn over its neighbors

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Large letters (14 points) in German, and pinned programs whose first word is long.
- **What happens:** A name such as "EmulationStation Desktop Edition" or "AppImageLauncher Settings" has a first word wider than its tile, and that word is painted over the names beside it. It happens with the usual letter size and in English too; larger letters make it reach shorter words, and a name of one long word is cut with dots as intended.
- **Smallest repair:** Use Text.Wrap for the tile (it breaks at words and inside a word only when the word does not fit), or allow only one line with dots when the first word is wider than the tile.
- **Test:** UNIT, plasmashell without a screen: a pinned program named "EmulationStation Desktop Edition"; the label's paintedWidth must not be larger than its width. One picture with three such names beside each other.
- **Seen in:** Case j49 at both commits, usual letters of 10 points, English session, with four pinned programs renamed by .desktop files. The picture shows "EmulationStation", "AppImageLauncher" and "Dienstprogrammverwaltung" running into each other ("EmulationStationAppImageLauncherDienstprogrammverwaltung"), while the single word "Systemeinstellungen" ends in dots. Cause: Entry.qml:63 at 1572832c (Text.WordWrap, two lines, ElideRight): dots come only on the last line, so a first line that is too wide is painted over its neighbors. The rule is unchanged at faeeecdc.

### SM-50 Arrow key presses on a slider that come faster than the system answers are lost

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Move the keyboard to the volume slider and press the right arrow key several times quickly, or hold it.
- **What happens:** Each step counts from the last volume that the sound system has confirmed. Presses 50 ms or more apart, faster than a person usually types, all count; only a held key loses steps, so it moves the slider about 40 to 50 points a second in place of 125.
- **Smallest repair:** Keep the value that was asked for last in Slide.qml and count from it until the source has reached it or half a second has passed.
- **Test:** UNIT: a QML test with a source that answers after 100 ms: four presses 30 ms apart give four steps, and a value that the system changes later still wins.
- **Seen in:** Ran faeeecdc on the main volume slider with a real PipeWire, on a machine under heavy load. Four presses from 40 %: '11 ms apart 0.45', '30 ms apart 0.50', '50 ms apart 0.60', '110 ms 0.60', '310 ms 0.60'. Right arrow held from 10 %: 1 s gave 0.35, 1.4 s gave 0.50 (about 5 and 8 steps, where KDE's default repeat of 25 a second would give about 11 and 21). Six notches of the wheel 12 ms apart: 5 of 6 counted. 1572832c gave the same. Code: org/tgos/look/Slide.qml:51 and 57-62.

### SM-51 Reopening the start menu within about 0.3 s after a game was pressed leaves all games dead until the menu is closed again

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Press a game, and open the menu again within about 0.3 s after it has closed.
- **What happens:** The mark that a game is starting stays when the menu is opened again before its closing timer has run. Every game then ignores presses until the menu is closed and opened once more.
- **Smallest repair:** Set games.starting = -1 in the branch of onExpandedChanged for opening as well, or call reset() there when the timer `afterwards` is still running.
- **Test:** UNIT: plasmashell without a screen: press a game, open the menu again 0.2 s after it closed, press another game: a second address must be in the log.
- **Seen in:** Run at 1572832c with three made-up Steam games. Portal 2 pressed, menu gone at 0.39 s, opened again at 0.71 s. The next press on Hades and two later presses on Hades and Celeste gave no new entry in the log of started addresses. The picture still says "Starting Portal 2" on its card. After closing and opening again, Hades started. With the reopening 0.57 s after the closing, the second game started at once.

Code: Menu.qml:86-93 and 144-159, the mark is taken back only by a timer of longDuration + 50 ms while the menu is closed. At faeeecdc that code is unchanged; the two runs there reopened after 0.32 s and 0.39 s and the second game started.

### SM-53 When the network service is stopped or no longer starts, the panel goes on saying 'Connected'

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** NetworkManager stops or crashes while the session runs.
- **What happens:** NetworkManager was stopped, or fails again and again until systemd gives up. The panel keeps the last state, 'Network: Connected' with the cable's sign, while KDE's widget says that the service is not running.
- **Smallest repair:** Watch the name org.freedesktop.NetworkManager on the system bus with DBusServiceWatcher (org.kde.plasma.workspace.dbus, in the base) and show KDE's text 'NetworkManager service is not running' while it is not registered.
- **Test:** UNIT: end the python-dbusmock of NetworkManager while plasmashell runs and read the button's description over AT-SPI; start it again and read 'Connected'.
- **Seen in:** Ran the panel with python-dbusmock's NetworkManager and a cable, then ended it (no owner of the name on the bus): the button still said 'Network: Connected', the line in the panel 'Network' 'Connected', and the picture still had the cable's sign. The same at faeeecdc. KDE's widget in the same run changed to 'NetworkManager service is not running'. Code: main.qml:44-58 reads only the sign's icon and connectivity. Overdrawn: 'or crashes'. The base's NetworkManager.service has Restart=on-failure (line 15), so systemd starts it again after a crash. Not in v0.1.10.

### SM-54 While the sound service is down, the Sound page says that no devices were found

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** PipeWire's PulseAudio service stops or crashes while the session runs. Open the Sound page.
- **What happens:** PipeWire's PulseAudio service has stopped or crashed. Until it is back, the Sound page says "No output or input devices found" instead of naming the lost connection; systemd normally starts the service again at once, and the page then fills by itself.
- **Smallest repair:** When the module's Context.state is not Context.State.Ready, show KDE's own two texts, "Connection to the Sound Service Lost" and "Trying to reconnect…". A button to start the service is not needed, because systemd does that.
- **Test:** UNIT: end pipewire-pulse in the headless desktop and read the page, then start it again: the text must name the lost service, and the devices must come back.
- **Seen in:** Run c22: after pipewire-pulse was ended the Sound page showed 'No output or input devices found' (pictures a4 and a5). KDE's widget has 'Connection to the Sound Service Lost' and 'Trying to reconnect…' for this state (read in org.kde.plasma.volume.so). SoundPage.qml:115 looks only at the number of devices; unchanged at faeeecdc. Overdrawn: when pipewire-pulse ran again, the open page had all devices back within 7 seconds, without a login. On a real session systemd starts it again by itself: pipewire-pulse.service has Restart=on-failure, and pipewire-pulse.socket is enabled in etc/systemd/user/sockets.target.wants (read; the test session had no systemd). So the wrong sentence normally stands for seconds, and longer only if the service fails again and again.

### SM-55 The line for a network's login page comes into the open panel and moves the lines below it by up to 31 points

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** In a hotel or café, connect to the Wi-Fi with the panel open. NetworkManager finds the login page some seconds later.
- **What happens:** When NetworkManager finds a login page while the panel stands on its first page, a new line is put between network and Bluetooth, and a press at that moment can hit the wrong line. Somebody who has just connected is usually on the Wi-Fi page and does not see it.
- **Smallest repair:** Take over the state for this line only when the panel opens or another page is shown, or show it in the network line itself instead of adding a line.
- **Test:** UNIT: python-dbusmock changes Connectivity from 4 to 2 while the panel is open on its first page: the other lines keep their y; after closing and opening, the login line is there.
- **Seen in:** Ran the panel on 1572832c with a mock NetworkManager, open on its first page, and set Connectivity to 2: 'Open Network Login Page…' appears at y 787; Bluetooth moves from 798 to 829, Battery from 848 to 872, 'Do Not Disturb' from 898 to 914, 'Dark Mode' from 948 to 956; each line becomes about 8 points lower and the panel 3 points higher. A pointer resting on the middle of Bluetooth (822) is then on the login line. Back at Connectivity 4 everything moves back. Panel.qml and `needsSignIn` are the same at faeeecdc. Limits: whoever has just chosen a network is on the Wi-Fi page, where the first page is not seen; the shift matters only when the login page is found while the first page is open and just before a press. The base's networkmanagement.so (kded) also has a message of its own for this ('Detected captive portal', 'Log in').

### SM-56 A right-click action other than Pin to start can hit another program when the search results change behind the open menu

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Search in the start menu, right-click a result at once, and choose an action after more results have come in.
- **What happens:** The right-click menu remembers the row, so when the results change behind it, Pin to Task Manager, Add to Desktop, Edit Application or the page for uninstalling belong to the program that is in this row now. Late results come below the programs, so it needs a right click in the moment after the last letter; pinning to start is not affected.
- **Smallest repair:** Keep the favoriteId from the right click, and in run() close without doing anything when the model's row no longer has this id. Or close the right-click menu when the model's rows change.
- **Test:** UNIT: base plasmashell, search one program, open its right-click menu, set the search text to another program through AT-SPI, and choose Pin to Task Manager. The line `launchers=` must not get the second program.
- **Seen in:** Own run at 1572832c: searched 'konsole', right-clicked Terminal, then changed the list behind the open right-click menu by writing 'ark' into the search field through the accessibility interface. The right-click menu stayed open, and its 'Pin to Task Manager' added `applications:org.kde.ark.desktop` to the task bar, not the terminal. Code: Actions.qml:24-36 keeps `row = entry.index` and later calls model.trigger(row, ...). Two corrections. Pin and Unpin from start use the id taken at the right click (Actions.qml, action.id), so they are right. With a made-up search source that answered 6 seconds late the programs stayed at the top and only rows below them moved, and Pin to Task Manager still hit the right program. Actions.qml is unchanged at faeeecdc.

### SM-57 With the data of two copies of Lutris, a press can start a different game

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Lutris from the system and from Flathub, both with games. Press a game that only the second one has.
- **What happens:** Lutris was used from the system and from Flathub, or one of them was removed and its data stayed. Both copies count their games themselves, so two cards can have the same address, and the press starts the game with that number in the copy that is registered. Steam is not affected.
- **Smallest repair:** Take Lutris games only from the data folder of the copy whose .desktop file comes first in XDG_DATA_DIRS: the Flatpak's folder when it is found below flatpak/exports, otherwise ~/.local/share/lutris.
- **Test:** UNIT: a home with two pga.db files, each with a game of id 7, and one registered copy: only that copy's game is in the list, and no address stands there twice.
- **Seen in:** recent-games of both commits with two pga.db files, each with a game of id 7: [{"name": "Diablo IV", "open": "lutris:rungameid/7"}, {"name": "World of Warcraft", "open": "lutris:rungameid/7"}]. Pressed at faeeecdc with stand-ins for both Lutris programs. Flathub's copy registered: the press on the system copy's World of Warcraft gave "FLATPAK lutris lutris:rungameid/7", which is Diablo IV there. Only the system's copy registered and the other's data left: the press on Diablo IV gave "NATIVE lutris lutris:rungameid/7", which is World of Warcraft there. Corrected for Steam: steam://rungameid/ carries Steam's own number of the game, which is the same in every copy, so another game cannot start (read).

### SM-58 When the look at the games hangs in a drive that never answers, "Keep playing" is not renewed until the drive answers or the next login

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A drive or network folder with a Steam library hangs for good (for example a network drive whose server is gone). Bring the pointer to the start button.
- **What happens:** A Steam library lies on a file system that has stopped answering (shown with one that runs as a program, as sshfs does) and the reader cannot be ended, not even by force. The menu never starts a second look while the first one runs, so the row keeps the old games, or gray fields when no look had ended before.
- **Smallest repair:** A timer in main.qml that calls disconnectSource after 6 s and counts the look as failed, so that the next visit starts a new one, at most one a minute while it keeps failing. `timeout -k 1` may be added, but does not settle this case.
- **Test:** UNIT: a stand-in for the reader that ignores the signal and sleeps; put the good one in place, wait 7 s, bring the pointer to the button: the new list appears.
- **Seen in:** Ran faeeecdc with a reader that ignores the polite signal: 'deaf' started at 20:59:14; after three more visits of the pointer and one opening, with the good reader back in place, the log at 20:59:36 still held only that start; after the hanging process was ended by hand the next visit ran the reader at once. Then the real reader with a Steam library on a file system that never answers (fuse.py, fuserun.sh): after `timeout 5` 'python D request_wait_answer', '3 s after SIGKILL: python D request_wait_answer'; it ended only with the file system. So `timeout -k` does not help there. An ordinary program without a handler for the signal dies from the polite one already. Code: kickoff main.qml:36-38 and 57-70. UI-66 covers only a reader that the signal can end.

### SM-59 On a desktop of 640x360 points the last line of the status panel is cut off

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** A laptop with 1280x720 at 200 % (640x360 points) that has screen brightness, Wi-Fi, Bluetooth and a battery. Open the status panel.
- **What happens:** With screen brightness, Wi-Fi, Bluetooth and a battery the first page needs about 320 points, but only 270 are free, so the line Dark Mode lies outside and cannot be scrolled to. Such a size needs for example 1280x720 at 200 %; the setting is still in System Settings.
- **Smallest repair:** Put the first page into a Flickable with the Bar that the other pages use, active only when the content is higher than the room.
- **Test:** UNIT: plasmashell without a screen at 640x360 with the stand-ins, and with keyboard light at 640x400: every line lies inside the window or can be scrolled to.
- **Seen in:** Run at 1572832c on a virtual screen of 640x360 points with stand-ins for brightness, Wi-Fi, Bluetooth and battery. The panel is `geo=241,8,356,287`, so it ends at 295, and `Dark Mode` is at 283 with a height of 40. The picture shows no Dark Mode at all, and the page is a plain ColumnLayout without a Flickable (Panel.qml:69-194). At 640x400 the line lies at the same place and fits. Screen brightness, keyboard light and a login page together were not run.

### SM-60 With a thick bar on a very small screen, the start menu covers the top edge of the bar

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Set the bar to a height of 90 on a screen of 540 points and open the start menu.
- **What happens:** On a screen of 540 points with the bar set to 90, the open start menu lies over the upper 16 points of the bar. The start button and the icons can still be seen and pressed below it, and the status panel did not overlap in this run.
- **Smallest repair:** Replace the fixed 90 by the bar's real thickness plus its margins, for example from the containment's available screen rectangle, in both files.
- **Test:** UNIT: plasmashell in the container at 960x540 with bars of 52 and 90: the bottom of the menu and of the panel must be above the visible top of the bar.
- **Seen in:** kickoff main.qml:26 and volume main.qml:30 use Screen.height - 90, unchanged at faeeecdc. Plasmashell at 960x540 with the bar set to 90: the bar's window starts at y=434 and its visible edge at 442, while the start menu is at 8,8 616x450 and ends at 458. The picture shows the menu over the top 16 points of the bar. The status panel in the same run was at y=101, 333 high, and ended at 434, so it did not touch the bar. With the usual bar of 52 the menu ended at 475 and the visible bar began at 480.

### SM-61 A screen reader's press on the start button does nothing after the menu was last closed with the mouse, and can never close the menu

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Press the start button with a screen reader's command while the menu was last closed by a click on the button.
- **What happens:** The menu was last closed by a click on the button, and then a screen reader presses it: nothing opens, however often it is pressed, until the mouse is used again. Without a click before, the press opens the menu but a second press does not close it.
- **Smallest repair:** Accessible.onPressAction: root.expanded = !root.expanded, as the status panel has it.
- **Test:** UNIT: plasmashell on a virtual KWin: click the button twice, then the AT-SPI action must open the menu and a second one must close it.
- **Seen in:** Ran 1572832c on a virtual KWin with AT-SPI. After one mouse click that opened and one that closed the menu, the screen reader's press did nothing three times in a row ('press Start True', then 'closed', three times). Without any mouse click before: first press 'open', second press still 'open', so it cannot close. The status panel in the same run: 'open', then 'closed'. Code: main.qml:137 calls clicked(null), :141 uses wasExpanded, which only a mouse press sets (:140). faeeecdc has the same line; its new condition with openedAt does not change this. The Meta key opens and closes the menu correctly. UI-09 is about the arrow keys inside the menu, not this. Not in v0.1.10.

### SM-62 With the language Chinese (Hong Kong) or (Macau), TGOS's own words come in simplified characters

low, rare, shown by a run, about a part that is being built

- **State:** repaired in pull request 387 (E-832)
- **When:** Choose the language zh_HK or zh_MO and open the menu.
- **What happens:** The system's language is zh_HK or zh_MO itself, without zh_TW in KDE's list of languages. The start menu and the status panel then show TGOS's own words in mainland China's writing, beside KDE's words, which are English for this language; with KDE's traditional Chinese and the region Hong Kong everything is right.
- **Smallest repair:** In line 29 of both words.js files, use WORDS.zh_TW when the locale matches /^zh_(HK|MO|Hant)/, before the fallback to zh_CN.
- **Test:** UNIT: call of("zh_HK"), of("zh_MO") and of("zh_Hant_HK") in both files and compare with of("zh_TW"); of("zh_SG") must stay equal to of("zh_CN").
- **Seen in:** Ran both words.js files in node, at 1572832c and at faeeecdc: of('zh_HK'), of('zh_MO') and of('zh_Hant_HK') are 'same as TW: false, same as CN: true' (line 29 of each). On the headless desktop with LANG=zh_HK.UTF-8 (run c62) the start menu shows 搜索, 已固定 and 所有应用 in simplified characters. Correction: KDE's words beside them were not traditional there but English ('Files', 'Settings', 'Show hidden icons', 'Network: Connected'), because the base's zh_HK folder has no catalogs of Plasma. With KDE's traditional Chinese and Hong Kong only as the region (LANGUAGE=zh_TW, LANG=zh_HK.UTF-8, run c62b) TGOS's own words were right: '帳戶: p', '電源'. So the case needs zh_HK or zh_MO as the language itself.

## Checked, and nothing to do

- SM-69 The row 'Keep playing' cannot be switched off as a whole (the open half of UI-05) (covered): UI-05 in the round-4 record (evidence/edge-case-rounds/round-4-interface.md:103 in the worktree wt-list, the same as round-4-interface-checked.md) says 'the menu has no way to take it out or to switch the row off', and its smallest repair is 'add one switch for the row Keep playing'. State at faeeecdc, read: a single game can be hidden (Menu.qml:537, main.qml:48-57) and all brought back (main.qml:
- SM-63 Settings of KDE's start menu (label, sorting, names, small lines, keep open) have no effect in the new menu (covered): D-416 in docs/decisions.md at faeeecdc (line 9125, the newest commit of the same branch) says it as an accepted consequence: 'KDE's own settings for that menu are gone.' The facts are right (read): KDE's kickoff main.xml v6.8.4 has menuLabel, appNameFormat, alphaSort, compactMode, pin, favoritesDisplay, applicationsDisplay, primaryActions, systemFavorites and others; TGOS's config/main.xml has onl
- SM-32 The Sound page has no choice of output for one program; its Settings line leads to the page that has it, and the tray names who listens to the microphone (handled): Own run with two outputs, a playing program 'Game' and a recording program 'Discord'. The bar's tray showed `button 'Microphone' desc='Discord is using the microphone'` (main.qml starts KDE's MicrophoneIndicator on purpose). The Sound page listed only the slider for Game, as claimed. Its line Settings (SoundPage.qml module kcm_pulseaudio, Subpage.qml foot) opened KDE's Sound page, where the screen
- SM-64 Accounts with a moved or second bar had no network, sound or Bluetooth after the update; repaired on the branch in 95fdad7c (handled): The looked-at commit 1572832c has the fault: with a bar at the top the session showed `2 top kickoff pager icontasks marginsseparator systemtray digitalclock showdesktop`, and the screen reader found no Status button. The branch repaired it in 95fdad7c. At faeeecdc look-for-this-account gave the status panel to every tray in all cases we tried: top, left, right, two bars (`bar 40: kickoff systemtra
- SM-66 A new bar from "Add Panel" or another theme's layout has network and sound again: the status panel stands in its tray (repaired in faeeecdc) (handled): Repaired on the branch in faeeecdc and run there (a scratch folder, second part): all bars removed, loadTemplate("org.kde.plasma.desktop.defaultPanel") gave 'kickoff pager icontasks marginsseparator systemtray digitalclock showdesktop'; the picture shows one status sign in the tray, and a press on 'Status' opened the panel with sound, Wi-Fi, Do Not Disturb and Dark Mode (share/o/k58/dp
- SM-67 With another icon theme the start button was a blank sheet; repaired on the branch (handled): Run on both states with `plasma-changeicons breeze` and a new start of plasmashell. At 1572832c the bar shows a blank sheet in place of the shield. At faeeecdc, the present head of the branch, the shield stays. The repair is icons.py:261-262 there, which writes hicolor/scalable/places/tgos-start.svg, with tests/test_look.py:347 test_whoever_chooses_other_icons_keeps
- SM-52 After the first monitor goes away, the brightness slider takes the value of the remaining one (handled): we ran it with the base's plasmashell and a stand-in for org.kde.ScreenBrightness with two screens (80 % and 30 %), then took the first away through the PropertiesChanged signal that KDE's module listens to. faeeecdc, panel closed: slider 80.0 before, 30.0 after. 1572832c, panel open during the change: 80.0, then 30.0. Log lines added to main.qml:109-118 show why: "DBG made 0 display1 30", then "DB
- SM-65 Going back, removing one of two volume signs and updating again: the tray now shows the status panel (handled): Ran the whole order with the base's plasmashell (cases c1, c2, c3): an account of the base, look-for-this-account of 1572832c, a session with the look, a session without it in which the bar's volume part was removed, then the look again. At 1572832c the bar then has only "Show hidden icons" and "Digital Clock", so the claim was true there. With the same account at faeeecdc the tray adds org.kde.pl
