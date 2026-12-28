# Round 4: the new interface, before it is built (E-823)

### UI-01 Each switch between TGOS light and dark deletes the person's own text size, icons, pointer and border size

high, now and then, shown by a run, about a part that is being built

- **When:** The person set their own font (for example 16 pt), icon set, mouse pointer, border size or window frame in System Settings. Then light changes to dark or back: by the button, by plasma-apply-lookandfeel or by 'Switch to dark in the evening'.
- **What happens:** The person has set their own font, icon set, pointer or border size and changes between light and dark (Dark Mode line in the pushed status panel, System Settings, plasma-apply-lookandfeel). KDE deletes their entry for every key that the look's 'defaults' file names, and switching back does not restore it.
- **Smallest repair:** Delete the lines font, menuFont, toolBarFont, smallestReadableFont, fixed, activeFont, cursorTheme and BorderSize from both 'defaults' files. Tried: font 16, Oxygen_White and Large then survived light and dark. The usual fonts already come from /etc/xdg/kdeglobals (install.sh:70). An icon set of the person's own is still replaced, as with KDE's own light and dark.
- **Test:** UNIT: the keys in both 'defaults' files against an allowed list. UNIT with the image's Plasma and QT_QPA_PLATFORM=offscreen (about 5 s): set own font, pointer and border, apply light, then dark, compare with kreadconfig6. VM: the Dark Mode line in the status panel, and an update from 0.1.10 with own settings.
- **Seen in:** Ran the image's own Plasma 6.8.4 with the look installed from with the new look (88e5165c). Before: font Noto Sans 16, icons oxygen, pointer Oxygen_White, border Large. After 'plasma-apply-lookandfeel -a org.tgos.light.desktop': 'font = Adwaita Sans,10', 'Icons Theme = TGOS', 'cursorTheme = breeze_cursors', 'BorderSize = None'. The same after dark again. Cause: klookandfeelmanager.cpp writeNewDefaults(), group.revertToDefault. Corrections: (1) The update alone deletes nothing: an account made on the base with these settings kept all four at its first login with the look. (2) 'Every evening' holds only if the person turned the automatic change on: lookandfeelsettings.kcfg:20-22 has AutomaticLookAndFeel=false and the branch does not set it. (3) The loss of font and border size comes from TGOS's file. KDE's own breeze and breezedark packages name neither, and in the same run on the released base font 16 and border Large survived both switches; icons and pointer were lost there too. Lines: org.tgos.dark.desktop/contents/defaults:6-13, 25, 36.

### UI-12 If the new window frame becomes an Aurorae theme, going back to an older version leaves KDE and X11 windows without title bars

high, rare, shown by a run, about a part that is being built

- **When:** The rounder frames are made as an Aurorae theme. The account logs in once. Then the PC runs a version without the theme (back by hand or by itself, or the look left out), or an SVG of the theme is missing or damaged.
- **What happens:** KWin falls back to Breeze only when the frame plugin is missing, not when the theme is; with library=org.kde.kwin.aurorae it also writes aurorae.v2 into the person's own kwinrc, which outlives the way back. Windows then have no title bar and no buttons; moving with Meta and the mouse, Alt+F4 and programs that draw their own title bar (GTK, the dashboard) are not affected.
- **Smallest repair:** Keep Breeze's frame, or build a KDecoration3 plugin with its own id, which falls back to Breeze by itself. If a theme is used all the same, name org.kde.kwin.aurorae.v2 and never org.kde.kwin.aurorae.
- **Test:** UNIT with the image's KWin: a home that used the look, then the theme or plugin removed; an X11 and a Wayland window must have clientGeometry.y above frameGeometry.y, and the own kwinrc must not contain 'aurorae'. VM: update, change dark and light, go back to 0.1.10, look at the first window.
- **Seen in:** Own run with the image's KWin 6.8.4 (script a scratch folder), one Wayland and one X11 window. Breeze: 'title 28' (Wayland window). library=org.kde.kwin.aurorae with a missing theme: 'title 0', 'Could not find decoration svg for "TGOS"', and the own kwinrc then holds 'library=org.kde.kwin.aurorae.v2'. Defaults back to Breeze: still 'title 0' for both windows, 'Failed to initialize decoration theme "Breeze"'. A missing plugin org.tgos.decoration: 'title 28' for both. aurorae.v2 named directly, then back: 'title 28', nothing in the own kwinrc. Source: kwin src/decorations/decorationbridge.cpp:43-56, 106-128, 249-274. The pushed branch names org.kde.breeze (look-and-feel/org.tgos.dark.desktop/contents/defaults:33-36).

### UI-03 The lab's virtual machines never run KWin's own window and pop-up animations, so a lab run says nothing about them

medium, common, shown by a run, about a part that is being built

- **When:** Any run of the new interface in the lab's virtual machines, on GitHub, or on a PC that draws without its graphics driver.
- **What happens:** With virtio-vga KWin draws with llvmpipe and refuses its effects for opening, closing, minimizing, maximizing, full screen, sliding pop-ups and login. Animations inside Plasma's own windows (the menu's fades, the pressed look, the splash) and the overview still run, so it is not true that no animated frame exists; the gap is in the tests, not in what a player gets.
- **Smallest repair:** Add KWIN_EFFECTS_FORCE_ANIMATIONS=1 to the environment.d file that the lab case the_look_on_the_desktop already writes, and let the case fail if loadedEffects lacks scale, squash, maximize, slidingpopups or fadingpopups. Keep one run without the variable, since a PC without a graphics driver looks like that.
- **Test:** VM: read org.kde.kwin.Effects loadedEffects without and with the variable, as was done here. Smoothness and dropped frames need real hardware.
- **Seen in:** Ran the base's kwin_wayland 6.8.4 (the base) headless on llvmpipe, the drawing that lab/vm-start.sh:122 (-device virtio-vga, no 3D) leads to; the sandbox needed a stand-in for /dev/udmabuf. As the lab is now, loadedEffects = shakecursor, outputlocator, colorpicker, zoom, screenedge, windowview, tileseditor, overview, highlightwindow, systembell, kscreen, and KWin logs 'Effect is not supported: "scale"', also for squash, maximize, fullscreen, fadingpopups, slidingpopups, login, logout. KWIN_COMPOSE=O2, which the look's lab case uses, changes nothing. KWIN_EFFECTS_FORCE_ANIMATIONS=1 loads all of them; blur also needs blurEnabled=true ('Enabled by default function disables effect: "blur"'). Source: kwin v6.8.4 effecthandler.cpp:1412-1419, workspacescene.cpp:861-864, blur.cpp:411-416. The branch's lab case sets blurEnabled since 1572832c (19:36), but nothing in the repository sets KWIN_EFFECTS_FORCE_ANIMATIONS (git grep).

### UI-17 From the second login on the start menu is about 110 points too low on every account with a game, new accounts too

medium, common, shown by a run, about a part that is being built

- **When:** An account from 0.1.10 or Bazzite logs in on the new look and opens the start menu. Or: a menu opened once on a small screen is later opened on a large monitor.
- **What happens:** Plasma stores the menu's size and never lets it grow again, only shrink; while the menu is built its maximum is smaller for a moment, so with games it stays 419 or 399 points high in place of 529 and the second row of pinned programs is cut off. An account from before the look is cut in width too (576x416), but only if KDE's menu had never been opened there: the claimed 560x400 is not what an opened old menu leaves.
- **Smallest repair:** In Menu.qml set Layout.minimumHeight to Layout.preferredHeight and Layout.minimumWidth to 600. That one change healed accounts that were already cut, without removing any key.
- **Test:** UNIT with the image's own Plasma: log in twice with one game in Steam's folder and compare the pop-up's size of both logins; then with popupHeight=300 in the file, with an account of the base that never opened its menu, and with a first login at 853x533 followed by one at 1280x800.
- **Seen in:** Runs with the branch at 88e5165c at 1920x1080, sizes read by a KWin script. New account with one Steam game: first login 616x529, second and later logins 616x419 (popupHeight=403 in the account's file). New account without a game first, then one game: 616x399 (popupHeight=383). Account of the base whose old menu was never opened (stored 560x400): 576x416. Account of the base whose old menu had been opened (stored 647x509): 616x476 without a game, the same as a new account, and 616x419 with one. First login at 853x533 stored 444, and at 1280x800 the menu stayed 616x460 where 476 fits. Cause: libplasma 6.8.4 src/plasmaquick/appletpopup.cpp, updateSize() returns when the size came from the settings, updateMaxSize() still shrinks it, hideEvent() stores it. Menu.qml:36-38 gives minimum 360, maximum = preferred. Setting minimumHeight to preferredHeight and minimumWidth to 600 gave 616x529 and 616x476 in the same two damaged accounts.

### UI-19 Typing a program's name in the new start menu and pressing Enter at once starts nothing, or a different program

medium, common, shown by a run, about a part that is being built

- **When:** Open the start menu, type 'konsol' and press Enter directly after the last letter, as people do from Windows.
- **What happens:** When Enter follows the last letter within about 0.05 to 0.25 s, the menu either ignores it or opens a result of the text typed before, for example KDE Connect instead of the terminal or Kate. KDE's own menu, which 0.1.10 has, opens the right program each time.
- **Smallest repair:** Do what KDE's list does: while runnerModel.querying is true and the first row's name does not contain the typed text, remember the Enter, and open the first row when the query has finished if the text is unchanged.
- **Test:** UNIT with the image's Plasma and KWin's fake input: 'konsol', 'kate' and 'spectacle', Enter 0, 0.05, 0.1, 0.2, 0.3 and 1 s after the last letter, also under load: the named program starts each time, once, and no other. Shorten the 3 s wait in the lab case.
- **Seen in:** Ran the pushed look (1572832c) on the image's Plasma with KWin's fake input, letters 80 ms apart. 'konsol' + Enter after 0 and 0.1 s: 'konsole=0 menu_open=1'; after 0.3 and 0.6 s: konsole=1. Worse than claimed, another program can start: 'Enter 0.12 s: menu_open=0 windows: org.kde.kdeconnect.app|KDE Connect', again at 0.16 s, and in a further run "typed 'kate', Enter 0.05 s after: opened: KDE Connect". KDE's own menu on the base, same script and load: konsole=1 at 0, 0.1, 0.2, 0.3 and 0.6 s. Cause: Menu.qml:99-101 opens the first row that is there, also one that belongs to the text typed before, and does nothing without a row. KDE's KickoffListView.qml:269 and 335-349 (6.8.4) waits with launchMatchTimer until the query is finished or the row's name contains the text. The lab case waits 3 s before Enter (lab/edge-cases.py, the_look_on_the_desktop), so it cannot see this. The machine was busy (load 7 to 27), so the exact times are longer than on an idle PC.

### UI-23 'Dark in the evening' asks an outside service where the PC is, or means 18:00 all year

medium, common, shown by a run, about a part that is being built

- **When:** The switch 'Switch to dark in the evening' is on. In the design it is on already in the window 'Pick your look'.
- **What happens:** With KDE's defaults, switching it on starts knighttimed, which asks api.beacondb.net for the place without telling the person; with no Wi-Fi in reach the request still goes out and is answered by the internet address. Without an answer it becomes dark at 18:00 and light at 06:00 in every season.
- **Smallest repair:** When TGOS's switch is turned on, write Source=Times into knighttimerc and show the two times beside the switch. Offer 'follow the sun' as a separate choice that names the service, and do not have the switch on beforehand.
- **Test:** UNIT: the run described here, with Source=Times and without: the local server must get no request. That the names of nearby Wi-Fi networks go along is known from geoclue's design and was not seen here (no Wi-Fi card).
- **Seen in:** Ran the base's geoclue 2.8.2, its demo agent (/etc/xdg/autostart/geoclue-demo-agent.desktop has NotShowIn=GNOME, so it runs in KDE) and knighttimed in a closed network, with the locate address changed to a local test server. With default settings: 'REQUEST /v1/geolocate geoclue/2.8.2 (Bazzite; 45.20261221 (Kinoite)) b'{}'', and the answer was stored in ~/.local/state/knighttimestaterc (Latitude=52.5), with no question to the person. With Source=Times in knighttimerc: no request, 'Geolocation service not in use'. The base's real address is https://api.beacondb.net/v1/geolocate (/etc/geoclue/conf.d/99-beacondb.conf). Defaults: knighttime v6.8.4 kdarklightsettings.kcfg (Location, Automatic=true, 18:00, 06:00). The switch is drawn as on in 4-the-other-screens.png; the pushed branch has no such switch yet.

### UI-26 The browser's button is lost from the bar for good when no browser is installed at the first login

medium, common, shown by a run, 0.1.10 has it

- **State:** repaired for 0.9 ([D-531](../../docs/decisions.md#d-531)); in a container the button became Firefox's by itself ([record](../everyday-programs/README.md))
- **When:** The first login happens before a browser is installed, or without internet. The base has no browser as a package, and an installation from the ISO brings none (round 3, IN-06).
- **What happens:** A TGOS installed from its ISO has no browser, so Plasma drops the pinned browser at the first login and saves the shorter list. A browser that is installed later gets no button in the bar until the person pins it.
- **Smallest repair:** Note at the first login that the browser could not be pinned, and add preferred://browser once at a later login when a program for http is there and the person has not changed the list. The browser's place in the start menu's list stays saved (kactivitymanagerd-statsrc).
- **Test:** UNIT with the image's own Plasma: first login without a browser, add a .desktop file with x-scheme-handler/http, log in again: launchers= holds the browser. A second case where the person took it out: it stays out.
- **Seen in:** Ran first logins with the base's own startplasma-wayland, KWin and plasmashell. Branch 88e5165c, new account, no browser: the layout asks for preferred://browser, and the saved list is 'launchers=preferred://filemanager,applications:steam.desktop,...' without it. Then org.mozilla.firefox.desktop was added (xdg-mime query default x-scheme-handler/http gave it) and the same account logged in again: the same list, still no browser. The base alone, which 0.1.10 also uses, loses it the same way: 'launchers=applications:steam.desktop,...,preferred://filemanager'. bazzite-pins.js is noted as done in plasmashellrc (performed=...) and fills only an empty list. Cause: launchertasksmodel.cpp setLauncherList() skips an address that it cannot resolve. An entry by file name stays (applications:org.tgos.Dashboard.desktop stayed when the file was missing, drawn as a blank sheet). IN-06 of round 3 names the missing browser, but not the lost button.

### UI-32 The bar's 'starting' sign ends after five seconds, and a second press then starts a slow program again

medium, common, shown by a run, 0.1.10 has it

- **When:** Press Steam, or a Flatpak on a cold hard disk, in the bar or the start menu. Its window needs longer than 5 seconds.
- **What happens:** While a program starts, the bar shows it for 5 seconds and ignores more presses. After that the icon looks unpressed, and the next press starts a second copy; Steam does get the sign, because a missing StartupNotify line counts as yes.
- **Smallest repair:** Ship /etc/xdg/klaunchrc with a longer Timeout in [TaskbarButtonSettings] and [BusyCursorSettings]. About 20 to 30 seconds is a fair middle: a program that ends without a window would keep the sign for the whole time.
- **Test:** UNIT with the image's Plasma: a desktop file whose program opens its window after 12 s; the row stays STARTING until the window comes, and presses at 3 s and 8 s give one start. Also a program that ends at once: note how long the sign stays.
- **Seen in:** Own run with the image's TasksModel, the list behind the bar, and a program whose window comes after 12 s. Without klaunchrc: 't=0.2s slow STARTING', a press at 3.0 s does nothing, 't=4.9s slow LAUNCHER', a press at 8.0 s starts it again, 'started: 2 times'. With /etc/xdg/klaunchrc Timeout=60: STARTING until the window at 12.6 s, 'started: 1 times'. Source: plasma-workspace libtaskmanager/waylandstartuptasksmodel.cpp:113-140 (default 5) and kwin src/plugins/startupfeedback/startupfeedback.cpp:56,104. No klaunchrc in base etc/xdg, in v0.1.10 or in the branch.

### UI-02 The planned status panel must not show TGOS's modes as an on/off switch, because a mode changes only with a restart

medium, now and then, read in the code, about a part that is being built

- **When:** The planned status panel gets a switch for Protected Gaming Mode beside Wi-Fi and dark mode. The person presses it. By the rule 'an answer the moment it is pressed' it shows the new state at once.
- **What happens:** Nothing is wrong today: the pushed panel has no entry for the modes, and the dashboard offers 'Restart into ...' with a question. A switch that shows its new state at the press would show the wrong mode after a canceled password or a refused restart.
- **Smallest repair:** In the panel, show the running mode as text, taken from root's status or from /proc/cmdline, and one line that opens the dashboard's restart question. Leave out 'after the next restart' unless a root program publishes it, because an ordinary user cannot read the boot menu's selection.
- **Test:** UNIT: the panel's entry with a stand-in for pkexec that is canceled (126), refuses the restart, and succeeds: the mode shown stays that of the running start. VM: press, cancel the password, look at the panel.
- **Seen in:** with the new look at 88e5165c: plasmoids/org.kde.plasma.volume/contents/ui/Panel.qml has sound, brightness, network, Bluetooth, power, do not disturb and dark mode. A grep of packaging/look for protected|general mode|tgos-mode|pkexec finds nothing, so no mode switch exists yet. The facts hold: src/tgos/mode.py:241-279 (select) only writes next_entry for one start; image/files/usr/share/polkit-1/actions/org.tgos.mode.policy:14-16 is auth_admin; src/tgos/dashboard/app.py:1311-1345 asks first; mode.py:282-297 undoes a refused restart. New fact: mode.py:203-206 (root_only) gives next_boot 'unknown' to an ordinary user, so a panel cannot read what is selected for the next start.

### UI-04 With two screens an ordinary TGOS notice appears behind the full-screen game and counts as told

medium, now and then, shown by a run, 0.1.10 has it

- **State:** repaired ([D-492](../../docs/decisions.md#d-492), [E-983](../dashboard-and-notices/README.md), UNIT); not in 0.1.10; repaired in the look: while a game fills the screen of the bar and somebody works on the other screen, the notice lies above the game; seen in a VM ([E-1033](../notices-and-pop-ups/README.md))
- **When:** A game fills the main screen, the one with the bar. The player clicks a chat or browser window on the second screen. TGOS then has something to say (a crash, a failing disk, an update), or a waiting notice was held for the end of the full screen.
- **What happens:** A game fills the screen with the bar and the player uses a window on the second screen: Plasma then says that nothing is held back, so TGOS sends the ordinary notice, which lies behind the game, and notes it as told. Urgent notices (a failing disk, a stopped graphics card) do lie above the game, a crash notice stays until it is closed and is seen after the game, but a login or update notice is gone after a minute and is then only in Plasma's list.
- **Smallest repair:** In held(), also treat the screen as busy while any full-screen window lies on the output that shows the notices, whoever has the focus (a small KWin script can read workspace.stackingOrder). Use the same question in tgos-show-notice.
- **Test:** UNIT with the image's own Plasma: kwin_wayland --virtual --output-count 2, a full-screen window on output 1, the focus on output 2: no notice is sent and no mark is made until the game leaves the full screen. Once on a real PC with two monitors.
- **Seen in:** Ran dev's notice.show() on the image's Plasma 6.8.4 with two virtual outputs (a scratch folder, ui04b.sh). Game in front: Inhibited 'b true'. A window on the second screen or its desktop in front: 'b false'. Then 'TOLD after 0.6 s', and the stacking order was: 'plasmashell|layer=4|geo=1552,862,332,120|out=Virtual-0' under 'game|layer=5|geo=0,0,1920,1080|full=true|out=Virtual-0'. tgos-show-notice sent its notice too, after 5.5 s. An urgent notice got layer=7, above the game. Code: src/tgos/dashboard/notice.py:260-271, 289-293, 324; image/files/usr/libexec/tgos/tgos-show-notice:9-14. v0.1.10: show() at notice.py:194 sends at once and never asks Inhibited, and first_time() at :251 notes it as told. D-386 and the known lists do not name two screens.

### UI-05 A game that a person hid in Steam can stand first in 'Keep playing'

medium, now and then, shown by a run, about a part that is being built

- **When:** A person hid a game in Steam, or marked it private, and played it. Then the start menu is opened where others see it: a shared PC, a stream, a call with a shared screen.
- **What happens:** A person hid a game in Steam and played it last. TGOS's start menu shows its name and picture first to everybody who sees the screen, and the menu has no way to take it out or to switch the row off.
- **Smallest repair:** Leave out the ids of Steam's list 'hidden' and add one switch for the row 'Keep playing'. First find out on a real Steam where the list is today: reports from 2023 say that localconfig.vdf held collections mainly for added programs and that those of Steam's own games were in a database of Steam's web part, so the file that the claim names may not be enough.
- **Test:** UNIT: recent-games on a made-up home with one hidden game played last, with a damaged list and with none. Real Steam once: hide a game, mark one private, and see which files change.
- **Seen in:** Ran recent-games of the branch (88e5165c) on a made-up Steam home. The list 'hidden' named app 100001, both in localconfig.vdf and in cloudstorage/cloud-storage-namespace-1.json. Output: [{"name": "Hidden Game", ...}, {"name": "Private Game", ...}, {"name": "Open Game", ...}]. Same in the newest commit 1572832c: recent-games:55-77 looks only at the appid, name, StateFlags and LastPlayed of appmanifest_*.acf. src/tgos/games.py and launchers.py read no list of hidden games (userdata is read only for shortcuts.vdf). Game.qml:99 has a plain MouseArea without a menu. No record names it. The two list files are our own mock-ups, not files of a real Steam.

### UI-06 TGOS's dashboard stands still for about 3.5 seconds each time it reads the games from a disk that is slow to answer

medium, now and then, shown by a run, 0.1.10 has it

- **State:** repaired ([D-490](../../docs/decisions.md#d-490), [E-981](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** A game library on a sleeping hard disk or on a share that is gone. Press 'Try again' on the page Games, press 'Check now', come back to the window, or open the dashboard.
- **What happens:** A game library lies on a sleeping disk or a share that is gone. Opening the dashboard, 'Check now', coming back to a window that has been open for a while, and 'Try again' (new in dev) each block the window for up to 3 s plus drawing, with no sign that the press was taken, and each reload leaves one more waiting thread until its read ends.
- **Smallest repair:** Build the pages at once without the library, read it in one thread that is kept, and hand the result to the page with GLib.idle_add. Show 'Try again' as busy meanwhile, and correct the sentence in D-045.
- **Test:** UNIT with the base's GTK under Xvfb: read_library replaced by one that sleeps 60 s. A 10 ms timer must never pause for more than 100 ms after 'Try again', after 'Check now' and at the start, and at most one thread named tgos-games-library may exist.
- **Seen in:** Ran src/tgos/dashboard of dev with the base's GTK 4.24 under Xvfb, with games.read_library replaced by one that sleeps 60 s. Output: 'clicked handler returned after ms: 3297', 'first picture after the click, ms: 3559', 'longest gap of a 10 ms timer, ms: 3455', 'library threads: 2' (1 before the click). With a library that answers, the same reload took 572 ms. v0.1.10's code, run the same way through reload(): 'handler returned after ms: 3815', timer gap 3818 ms, 2 threads. Cause: sources.py:278 t.join(seconds) inside app.py reload(), called in GTK's main thread. render() ends with refresh_btn.grab_focus(). The wait itself is on record: D-201 in docs/decisions.md says 'The dashboard's window waits for the reading, at most 3 s'. D-045 says the opposite ('a sleeping or missing disk cannot hold up the window'). Neither calls it a fault.

### UI-16 The drawn notice 'An update is ready' has a 'Restart now' button, and nothing says that it must ask first

medium, now and then, read in the code, about a part that is being built

- **State:** repaired in the look: a new notice takes no click for its first half second, and none has a button that restarts the PC; seen in a VM ([E-1033](../notices-and-pop-ups/README.md))
- **When:** The designed notice 'An update is ready' with the buttons 'Restart now' and 'Later' comes up while the person works, exactly where they are about to click, or while a second account is logged in.
- **What happens:** Nothing restarts the PC from a notice today. If the drawing is built as a direct restart, one click that was meant for something else loses unsaved work, because Plasma passes a click on to the notice as soon as it appears.
- **Smallest repair:** Write down before it is built: 'Restart now' opens the dashboard's existing question (Cancel is the default) or KDE's own restart screen, and the action 'default' never restarts.
- **Test:** UNIT: a stand-in notification service answers with 'default' and with the restart action; no restart command may run without the second question. VM: an editor with unsaved text, press the button.
- **Seen in:** The notice exists only as a drawing: 4-the-other-screens.png, middle row, 'An update is ready' with 'Restart now' and 'Later', and no word on what the button does. The newest state of the look's branch (88e5165c) has no such notice: git grep for 'restart now' in packaging/look finds nothing, and the start menu's Restart goes through KDE's session.requestReboot(). TGOS's own notice offers only 'Open the dashboard' (src/tgos/dashboard/notice.py, actions = [...]). The dashboard asks first, with set_default_response('cancel') (app.py, on_mode and ask); v0.1.10 does the same (app.py:884, 905). The danger in Plasma is real: in the base's notification popup a click on the notice's text calls defaultActionInvoked() at once (QML taken out of org.kde.plasma.notifications.so, file 006.qml:141-143), and no guard against an early click was found there.

### UI-18 The dashboard's own check at opening closes a row that was just opened on the page Games and moves the keyboard to the refresh button

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired ([D-490](../../docs/decisions.md#d-490), [E-980](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** Open the dashboard more than 15 minutes after the last check, so that it checks by itself after 0.3 s. Meanwhile open a row on the page Games and scroll.
- **What happens:** When the last result is older than 15 minutes, the dashboard checks by itself 0.3 s after it opens and builds every page anew three times. A row opened on the page Games in those seconds is closed, the simple view then jumps to the top because the page became short, and the focus lands on the refresh button; the Advanced view keeps its scroll position.
- **Smallest repair:** Let set_busy() change only the spinner and the buttons instead of calling render(). Use keep_open() for the rows of the page Games too, and call grab_focus() only at the first drawing.
- **Test:** UNIT with the image's GTK under Xvfb: open a row, scroll, let on_refresh run with a stand-in for run_command; the open row, the scroll value and the focused widget are the same afterward, in both views.
- **Seen in:** Ran src/tgos/dashboard/app.py of dev with the image's GTK under Xvfb, with a stand-in for the check that ends after 4 s. Simple view: 'before the check ends: open rows=[Open to Linux (71)] scroll=500 of 4502', then 'after the check: open rows=[] scroll=0 of 798 focus=Button(refresh button)'. Advanced view: the scroll value stayed at 500, focus went to the refresh button, one render took 242 to 534 ms (software drawing on a busy machine). Code: set_busy app.py:1209-1216 calls render(), which ends with refresh_btn.grab_focus(); on_refresh renders again in reload(). keep_open (1100) is used only by the page Problems. v0.1.10 has the same set_busy, rebuild and grab_focus, but its app.py has no rows that open. Not checked: the 867 ms to the first picture, and how long the real check takes.

### UI-21 A player cannot leave the new look out: the bar, wallpaper and font stay, and KDE's own status items are gone from the image

medium, now and then, shown by a run, about a part that is being built

- **When:** A person does not want the new look and chooses the old theme (Vapor) in System Settings, or looks for a switch.
- **What happens:** A person who chooses the old theme Vapor gets its colors, icons and Plasma style back, but the bar, TGOS's wallpaper and its font stay, also after the next login. The saved panel files are read by nothing, and putting them back by hand gives a tray without KDE's network, sound, battery, Bluetooth and brightness items.
- **Smallest repair:** One command and button that puts back the saved panel files, wallpaper, fonts and theme, and the other way around. It must also add TGOS's status panel (org.kde.plasma.volume) to the restored bar, or the image must keep KDE's five applets, else the old bar shows no network and no sound.
- **Test:** UNIT with the image's own Plasma: account from the base, login with the look, take it back, log in again: panel height, parts, picture, font, colors and icons equal those of before, and a network and a sound control are there.
- **Seen in:** Ran an account from the base (bar 46 px, convergence.jxl, Noto Sans), then a login with the look, then plasma-apply-lookandfeel -a com.valve.vapor.desktop. Result: 'Icons Theme = breeze-dark', 'ColorScheme = Vapor', but 'panel height 52', spacers and status panel still there, 'picture /usr/share/wallpapers/TGOS/', 'font = Adwaita Sans,10'. The same at the next login. '.before-tgos-look' is only written (look-for-this-account:146); git grep finds no reader. New: we put both saved files back and logged in on the look. The bar was 46 px with the old picture, but Plasma took volume, networkmanagement, battery, bluetooth and brightness out of the tray's extraItems, because install.sh:32-33 removes those KDE applets. The build can leave the look out (install.sh:3); a player cannot.

### UI-24 The start menu closes while typing when another program opens a window, as the Bazzite Portal does after a new account's login

medium, now and then, shown by a run, 0.1.10 has it

- **When:** Right after the login the player opens the start menu. Steam or the Bazzite Portal, which start by themselves for new accounts, then shows its window.
- **What happens:** A new window that nobody clicked for gets the keyboard at KWin's default setting, and the open start menu closes at once. The next keys go to that window; KDE's own menu in 0.1.10 does the same.
- **Smallest repair:** Try FocusStealingPreventionLevel=2 in the look's kwinrc: it kept the menu open here, but every window without an activation token then opens behind, so test it with games started from Steam, Heroic and Lutris. If that harms games, a KWin script that holds back new windows only while the menu is open.
- **Test:** UNIT with the image's own Plasma: menu open, one key pressed, start a window without an activation token: the menu stays open and active. VM: a new account, open the menu before the Bazzite Portal appears; then a game from each launcher comes to the front.
- **Seen in:** Ran the pushed menu and KDE's own menu of the base. With the menu open and active, a GTK 4 window started without a click: 'active -> portal' and 40 ms later 'removed plasmashell[POPUP]'; the base gave the same (58 ms). Cause: kwin 6.8.4 src/activation.cpp, mayActivateOnMap() returns true at level Low, the default (kwin.kcfg:112). With FocusStealingPreventionLevel 2, 3 and 4 and one key pressed in the menu it stayed open and active each time. Trigger: /etc/skel/.config/autostart/bazzite-portal.desktop opens a GTK 4 window at each login until the person turns it off; Steam starts with -silent. An X11 window such as Steam's could not be tried.

### UI-25 In a full-screen game the Windows key opens the start menu over the game

medium, now and then, shown by a run, 0.1.10 has it

- **When:** The player hits the Windows key next to Ctrl or Alt during a match, in a full-screen game that does not hold the keyboard for itself.
- **What happens:** A player hits the Windows key in a full-screen game that does not hold the keyboard for itself. The menu and the bar come up over the game and the next keys go into the search field; a second press or Escape gives the keyboard back.
- **Smallest repair:** Let the menu ask whether the active window is full screen and then open only at a second press within a second, with a switch for people who use the key to leave a game. It is KDE's own behavior, so it is an improvement and no fault of the new look.
- **Test:** UNIT with the image's own Plasma: full-screen window, the key once and twice, a KWin script reads the active window and its layer. Real PC: a Proton game and a game in gamescope.
- **Seen in:** Pressed the Windows key with KWin's fake input over a full-screen window in the image's own Plasma. With the branch's look: 'meta1 active=org.kde.plasmashell/plasmashell', game layer=2, bar and a menu of 608x468 in layer 3, client log 'KEYBOARD LEAVE'. A second press or Escape gave the focus back (layer=5). The same with the base's own desktop, which v0.1.10 ships (lab/bases.sh of the tag: Bazzite 45.20261221): 'meta1 active=org.kde.plasmashell/plasmashell', game layer=2. A game that holds the shortcuts for itself is not affected (kwin input.cpp, isKeyboardShortcutsInhibited). The window was a test window, not a game.

### UI-44 An account that chose another global theme such as Breeze gets TGOS's bar and wallpaper under that theme's colors

medium, now and then, shown by a run, about a part that is being built

- **When:** The person once chose a global theme in System Settings (Breeze, or Vapor again), which writes LookAndFeelPackage into their own kdeglobals. They still have the delivered bar and wallpaper. The update brings the look.
- **What happens:** At the first login with the look, the panel and the delivered wallpaper are changed without a look at the theme that the person chose. An account on Breeze then has TGOS's floating bar and picture with Breeze's colors, icons and panel style; an account on Vapor gets the complete new look.
- **Smallest repair:** In look-for-this-account, read [KDE] LookAndFeelPackage from the person's own kdeglobals first and change nothing if it names a theme other than com.valve.vapor.desktop or one of TGOS's two.
- **Test:** UNIT in tests/test_look.py: homes with the key unset, Vapor, Breeze and an own theme; both files stay byte for byte for the last two. Once with the image's own Plasma.
- **Seen in:** Ran it (a scratch folder, ui44.sh): an account on the base where plasma-apply-lookandfeel -a org.kde.breeze.desktop was used, then its first login with the pushed look. Result: LookAndFeelPackage=org.kde.breeze.desktop, ColorScheme=BreezeLight, icons breeze, plasma theme default, but 'panel h=52 fl=true ... panelspacer,panelspacer,org.kde.plasma.volume' and 'desktop 0 /usr/share/wallpapers/TGOS/'. The same with com.valve.vapor.desktop chosen gave the whole new look (org.tgos.dark.desktop, TGOSDark, TGOS-Dark), so no mixture there. Code: tgos-look.sh and look-for-this-account main() never read kdeglobals; unchanged at 1572832c.

### UI-51 With large text the clock shrinks to 10 pt after the update, and names in the start menu run into the next row

medium, now and then, shown by a run, about a part that is being built

- **When:** The person sets KDE's font to 15 or 20 pt, before or after the update.
- **What happens:** A person with KDE's font at 20 pt had a large clock before the update; the look sets it to a fixed 10 pt. In the start menu, tiles stay 104 px high, so two-line names run over from 13 pt on, and the search rows of 52 px run over at 20 pt.
- **Smallest repair:** Leave the clock's size alone in old accounts whose font is not 10 pt, and write the size from the person's font otherwise. Compute the heights of tiles and rows from FontMetrics of Kirigami.Theme.defaultFont, not from gridUnit.
- **Test:** UNIT with the image's own Plasma and the font at 10, 13, 15 and 20 pt: label.y + contentHeight against the tile and row, and the clock's width before and after the look for an account at 20 pt.
- **Seen in:** Ran an account at 20 pt. Released base: 'bar 46 ... clock auto= width=203'. After the login with the look: 'bar 52 ... clock auto=false size=10 width=125'; the pictures show the time at about half the size. The pushed Entry.qml in a 97x104 tile, 'Plasma System Monitor': 13 pt 'ends at 107 of 104', 15 pt 115, 20 pt 131. Search row at 20 pt: 'from -7 to 57 of 52'. Corrections: KDE's bar does not grow either; the released bar stayed at 46 px after 20 pt was set and at the next login, so the bar's height is no loss. Kirigami.Units.gridUnit stayed 18 at 10, 13, 15 and 20 pt, so the proposed repair with gridUnit would change nothing. Lines: look-for-this-account:102-105, desktop-layout.js:30-33, Menu.qml:311, 388.

### UI-61 Arabic names of two lines run 17 px out of their tile in the start menu; Thai ones by 1 px

medium, now and then, shown by a run, about a part that is being built

- **When:** The language is Arabic or Thai, or a game or app has such a name in an English system. The font (Adwaita Sans) has no such letters, so another font stands in.
- **What happens:** In an Arabic system at the normal text size, names that need two lines are higher than the tile and run into the row below. One-line names fit, and Chinese, Japanese, Korean, Hindi and Bengali names fit at 10 pt.
- **Smallest repair:** Set one fixed line height for the labels (lineHeightMode: Text.FixedHeight), or take the tile's height from FontMetrics of the tallest script; the same change settles UI-51.
- **Test:** UNIT with the image's own Plasma: the real names of the pinned programs in ar, th, hi, bn, ja and ko, label.y + contentHeight against 104 and 52, and one picture of an Arabic menu.
- **Seen in:** Ran the pushed Entry.qml (97x104 tile, Adwaita Sans 10 pt) in the image's Plasma with the base's own Arabic names. Spectacle's, Kate's and Filelight's GenericName[ar]: 'lines 2 text needs 56 ends at 121 of 104 OVER by 17'. Files, Settings, Terminal: 'ends at 93 of 104'. Thai, two lines: 105 of 104. Japanese and Korean 103, Hindi 99, Bengali 101. Search rows in Arabic: from -1 to 53 of 52, which is hardly visible. The row of games gives a name 26 px with a 6 px gap (Menu.qml:269, Game.qml:89), and Arabic needs 28 px: calculated, not run. Limits: heights are the font's line height, not the ink, and some fontconfig files of the unpacked base are damaged, so the stand-in font can differ in a real image.

### UI-07 One renamed Plasma module replaces the whole start menu, or the whole status panel, by Plasma's error box

medium, rare, shown by a run, about a part that is being built

- **When:** A new base renames or removes a private module of Plasma that the menu uses (org.kde.plasma.private.kicker, org.kde.plasma.private.sessions), or a file that a Loader in the bar or status panel names.
- **What happens:** If a new base renames a private module that the menu or the status panel imports, the button stays and a press opens Plasma's own error box with the name of the missing module; programs, search, power button or Wi-Fi are then not reachable there. There is no empty pane and no button of 0 px as claimed, because Menu.qml and the pages are compiled together with main.qml, and it can only reach players if somebody pins a new base and the lab case for the look is skipped.
- **Smallest repair:** In the image build, start the finished image's plasmashell in kwin_wayland --virtual (about 20 s here), open both pop-ups and stop on 'error when loading applet' or on a QML warning with a path of TGOS. A reserve menu is not needed if this check is there.
- **Test:** UNIT in the build: as in the suggestion, with a second run in which private/kicker is renamed and which has to fail. VM: keep the case the_look_on_the_desktop in every release run and let it open the status panel too.
- **Seen in:** Ran the pushed look (with the new look at 88e5165c, put into the base with its own install.sh) with the image's startplasma-wayland, kwin_wayland --virtual and plasmashell. Module org/kde/plasma/private/kicker renamed: plasmashell.log 'error when loading applet "org.kde.plasma.kickoff" ... main.qml:10:1: module "org.kde.plasma.private.kicker" is not installed'. Module sessions renamed: 'main.qml:117:25: Type Menu unavailable ... Menu.qml:9:1: module "org.kde.plasma.private.sessions" is not installed'. In both runs the start button stays 44 px wide with its icon, and a press opens a window of 448x449 with 'Sorry! There was an error loading Start.', the missing module's name and 'Copy to Clipboard' (picture taken). With batterymonitor renamed the new status panel fails in the same way (org.kde.plasma.volume/contents/ui/main.qml:221 'Type Panel unavailable'), and install.sh:32-34 has deleted KDE's own network, volume, bluetooth, battery and brightness items. No build check loads QML: image/build/build.sh:375 and 397 only look for unit names, and tests/test_look.py checks names and brackets. The base is pinned by digest in lab/bases.sh, and the branch's lab case the_look_on_the_desktop (lab/edge-cases.py) opens the menu, starts a program from it and reads plasmashell's journal for errors.

### UI-09 In the new start menu a screen reader is not told what the arrow keys choose; KDE's menu tells it today

medium, rare, shown by a run, about a part that is being built

- **When:** A blind person uses Orca (it is in the base) and moves with the arrow keys through games, pinned programs or search results. The same for a tile in the coming status panel that is made of a rectangle, a picture and a mouse area.
- **What happens:** With a screen reader on, the arrow keys move the choice through games, pinned programs and search results, but the keyboard focus stays in the search field and no accessibility event is sent. Enter then opens a program that was never named; the status panel does this right.
- **Smallest repair:** Call Accessible.announce with the name of the newly chosen tile (and its state) in step() and when the current row of a list changes, or move the real focus to the tile as Panel.qml does. Give the clear button a text.
- **Test:** UNIT: the image's Plasma with QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 and an AT-SPI listener: each arrow key in the menu gives a focus or announcement event with the right name, and no button has an empty name. Orca with sound once on a real PC.
- **Seen in:** Ran the pushed look (88e5165c; the lines in question are unchanged in 95fdad7c) on the image's own KWin and Plasma 6.8.4 without a screen, with the image's AT-SPI and a script that listens for focus, selection, announcement and active-descendant events. Start menu open, keys Down, Down, Right, Right, Left: not one event, and 'Search' stays the FOCUSED item. After typing 'kon', Down in the results also gives none. Esc, Down, Down, Enter then opened System Monitor, so the choice did move unheard. Same script on KDE's own menu of the base: 'object:state-changed:focused role=page tab name=Places' and, in the results, 'role=list item name=KDE Connect SMS'. Code: Menu.qml:2, 27, 112-136 (choice is only zone/place), Entry.qml:21-31 (role and name, no focus). Refuted for the status panel: it is pushed now, uses real buttons and check boxes and moves the real focus (Panel.qml:46-51); Down gave focused events for 'Sound', 'Network', 'Do not disturb'. Extra: the button that clears the search is in the tree as button '' without a name (Menu.qml:244). packaging/look is neither in v0.1.10 nor on dev.

### UI-10 A widget that stands in the bar and later turns bad leaves the PC without bar and menu at every login

medium, rare, shown by a run, 0.1.10 has it

- **When:** A person adds a widget with 'Get New Widgets'. Its code never finishes loading or crashes the shell. The person logs in again.
- **What happens:** A widget that has been in the bar for a while begins to hang or crash when it loads, for example after its own update or with a new Plasma: at each login the bar never appears, or plasmashell stops after three crashes, and nothing tells the person. A widget that hangs or crashes while it is being added is not saved, so the next login is normal.
- **Smallest repair:** Add to the help page: no bar after the login, press Ctrl+Alt+T, move ~/.local/share/plasma/plasmoids to another name, log out and in. Then a small user unit that does the same once when no bar window exists about 30 s after the login or the service has failed, and names the widget.
- **Test:** VM: a widget with an endless loop in Component.onCompleted and one that aborts, each written into the saved bar beforehand (adding it live does not reproduce it): a usable bar and a message within a minute. UNIT: the same two in the headless run.
- **Seen in:** Own headless run of the base's KWin and plasmashell 6.8.4 with the look (a scratch folder, scripts share/b1.sh and share/c1.sh). (1) Added to the running bar through Plasma's scripting call, the looping and the crashing widget were NOT kept: 'saved in the settings: 0' both times, and the next start had a whole bar ('docks=1'). A good widget is saved only between 1 and 3 s after it was added. (2) A looping widget that already stands in the saved bar: 'T23 shell alive=yes 0 docks, 1 desktops, cpu=58.6 name owner: string ":1.8"'. The bus name is owned, so systemd's start limit of 40 s never applies. (3) A crashing one that is saved: 'start 1 ended rc=134 after 5583 ms', then 4577 and 3173 ms, so StartLimitBurst=3 in 60 s is used up (plasma-plasmashell.service:5-6, 11). No WatchdogSec, no OnFailure; TGOS's two drop-ins set only the stop time and the memory score. (4) After the widget's folder was removed and the settings left alone: '1 docks'. The keys Ctrl+Alt+T (Konsole) and Meta+E (Dolphin) are in the base's .desktop files; not pressed here. The help page has no word about a missing bar. The words of the crash notice for a taskbar that stays away are already named in attack-on-crash-notices-4e318810.md:519-524.

### UI-14 If TGOS's future lock screen loads its password part through a Loader, a missing module leaves no password field and no rescue screen

medium, rare, shown by a run, about a part that is being built

- **State:** repaired with the pages themselves: a page of ours that can't be loaded gives way to KDE's own ([D-510](../../docs/decisions.md#d-510)), and the build tries it; VIRTUAL, [record](../the-look/ways-in.md)
- **When:** TGOS's lock screen loads its password part through a Loader, for a placeholder or an animation. A later base renames a module that this part imports. The PC locks itself.
- **What happens:** KDE's built-in lock screen comes only if the main file itself does not load. An error inside a Loader leaves a locked screen without a password field; this needs both a Loader in TGOS's future lock screen and a module that a later base renames, and today's lock screen has neither.
- **Smallest repair:** Write down as a rule for the lock screen: the password part stands directly in LockScreen.qml's own tree, never behind a Loader, a StackView with an address or Qt.createComponent. The build starts the image's kscreenlocker_greet --testing and stops if it falls back or has no password field.
- **Test:** UNIT in the build: kwin_wayland --virtual with kscreenlocker_greet --testing, as shipped and with each imported module taken away: a password field or the line about the built-in locker each time. VM: a wrong and a right password.
- **Seen in:** Ran the image's kscreenlocker_greet --testing with a missing import in MainBlock.qml. Used directly, as shipped: 'Failed to load lockscreen QML, falling back to built-in locker'. The same file behind a Loader: 'loader status 3 (1 ready, 3 error)', 'fields: 0', and no fallback line. Loader with nothing missing: 'fields: 1 PasswordField'. Code: kscreenlocker 6.8.4 greeter/greeterapp.cpp, view->status() after setSource. The base's LockScreen.qml:25 uses the part directly, and no pushed branch touches a lock screen file.

### UI-29 If the rounder frames are made as an Aurorae theme, the lower corners stay square and tiled windows get holes at the screen's edge

medium, rare, shown by a run, about a part that is being built

- **State:** does not happen: the frame is a plugin of our own, not an Aurorae theme ([D-505](../../docs/decisions.md#d-505); VIRTUAL, E-1014)
- **When:** The rounder frames are drawn as an Aurorae theme (SVG) with borders of 1 px. A window is normal, maximized or tiled.
- **What happens:** This happens only if the coming frames are drawn as an Aurorae theme; the look today uses KDE's Breeze frame, which is right in each state but fixed at 5 px. With Aurorae the program's own picture keeps square lower corners, and a tiled window keeps round corners.
- **Smallest repair:** Keep Breeze, or make the rounder frame a KDecoration3 plugin derived from Breeze's that sets setBorderRadius per free corner and 0 at touching edges. Do not ship an Aurorae theme.
- **Test:** UNIT with the image's own KWin and OpenGL: pictures and frame/client geometry of a window that is normal, maximized, tiled left and tiled bottom right, at 100, 125 and 150 percent.
- **Seen in:** Built a round Aurorae theme with 1 px borders and ran it on the image's KWin 6.8.4 with OpenGL pictures. Automatic border size: frame 1052 wide, client 1044, so 4 px a side. Tiny: 'frame=114,39,1052,722 client=115,71,1050,689', 1 px. None: 0 px, and the picture shows round upper and square lower corners. Tiled left: 'frame=0,0,640,800', and the picture shows a round upper left corner with a hole at the screen's edge. Breeze with BorderSize=None in the same run: lower corners round when free, square when tiled. Sources: aurorae v2/decoration.cpp:379-398 (never calls setBorderRadius, knows only maximized), v2/decorationtheme.cpp:157-205, v2/aurorae.json; breeze.h:29 (2.5 x 2 = 5 px). Overdrawn: the grab edge is thin only with Tiny; with None Aurorae adds a wide invisible edge like Breeze. The pushed look does not use Aurorae: its contents/defaults set library=org.kde.breeze, BorderSize=None.

### UI-52 With KDE's font at 15 pt or more, the dashboard's Advanced view is wider than a small screen, and its right edge and close button cannot be reached

medium, rare, shown by a run, 0.1.10 has it

- **State:** repaired ([D-490](../../docs/decisions.md#d-490), [E-980](../dashboard-and-notices/README.md), UNIT); not in 0.1.10
- **When:** KDE's font at 15 or 20 pt, the dashboard in the Advanced view on a 1280x800 screen at 150 percent (853 px wide) or in a narrow window.
- **What happens:** At 15 pt the Overview needs 908 px, but a 1280x800 screen at 150 percent has 853. The window is cut on the right without a scroll bar, including the close button; the Simple view, which is the default, is affected only on Updates at 20 pt in a very narrow window.
- **Smallest repair:** Let the Overview wrap: the verdict's badges and the tiles are what makes it wide. Set the horizontal scroll policy to AUTOMATIC as the last resort. 'sp' does not help here: it does not follow the font size that KDE sets.
- **Test:** UNIT with the image's GTK: gtk-font-name at 15 and 20 pt; for each page compare measure(HORIZONTAL) with 853 and with the smallest window, and check that the header bar's close button lies inside the window.
- **Seen in:** Own run with the image's GTK 4.24.2 and tests/fixtures/status-dash-fc45-default-noattest.json, Advanced view, window 853x533: Overview needs 651 px at 10 pt, 754 at 12, 908 at 15, 1165 at 20. The picture at 15 pt shows the right edge and the window's close button cut off; at 20 pt the view switch is gone too. Simple view: only Updates is too wide, 566 px at 20 pt in 480. src/tgos/dashboard/app.py:48, 369, 421. v0.1.10 maximized on an 853 px screen: 'frame 0,0,908,533', so its right 55 px lie off the screen. '100sp = 100.0 px' at every font size.

### UI-56 A disk that is full at the first login after the update: the old bar stays for good, only the colors come right later

medium, rare, shown by a run, about a part that is being built

- **When:** The home folder has no free space at the first login after the update.
- **What happens:** With no free space the new colors cannot be written, but the next login with room sets them right. The step that turns the old panel into the floating bar fails too, yet it is marked as done, so the account keeps the old panel under the new look for good.
- **Smallest repair:** Make the mark look-1 only after look-for-this-account has ended with success, and limit the tries (for example three) so that a fault cannot run at every login. The comparison for the colors can stay as it is.
- **Test:** UNIT in a container: an old account on a small full tmpfs and on a full btrfs in a file: log in, make room, log in: the panel's file holds two panelspacer entries and ColorScheme is TGOSDark.
- **Seen in:** Ran startplasma-wayland on an old account with the branch's newest files (88e5165c). Home on a full tmpfs: 'kdeglobals General ColorScheme = Vapor', 'package: org.tgos.dark.desktop'. Next login with room: 'ColorScheme = TGOSDark', 'Theme name = tgos', so the colors repair themselves. Home on a full btrfs in a file: KDE's file 'package' was left empty, and the next login repaired the colors too. What does not repair itself is the bar: after both runs ~/.config/tgos/look-1 exists with 0 bytes, and the count of panelspacer in the panel's file is 0 after the full login and still 0 after the login with room; the control account without a full disk has 2. Cause: tgos-look.sh makes the mark look-1 before it starts look-for-this-account and ignores its failure ('|| :'). The branch's own test covers only that both files stay as they were on a full disk.

### UI-63 A borderless X11 window the size of the screen that does not ask for full screen is made smaller, or lies under the bar

medium, rare, shown by a run, 0.1.10 has it

- **When:** An X11 program opens an undecorated window of exactly the screen's size without asking for full screen: older native games, emulators, Java games. Proton games mostly ask for full screen themselves.
- **What happens:** KWin maximizes a resizable one into the area above the bar, and one with a fixed size has the bar drawn over its lower edge. Games that ask for full screen are not affected, and 0.1.10 with KDE's bar behaves the same.
- **Smallest repair:** Name the way out on the help page: Alt+F3, More Actions, Fullscreen. A KWin script that sets full screen for undecorated normal X11 windows covering a whole screen is possible, but needs a list of exceptions and its own tests.
- **Test:** UNIT with the image's Plasma: the three windows used here, on one and two screens, with fullScreen, layer and size read by a KWin script. Which real games open such a window needs real games.
- **Seen in:** Ran undecorated X11 windows (Motif hint) of 1280x720 in the image's KWin at 1280x720. Pushed look: resizable: [0,0,1280,668] fullScreen=false layer=2 maximizeMode=3; fixed size: [0,0,1280,720] fullScreen=false layer=2, with the bar's window at [0,652,1280,68] layer=3 above it; one that asks for full screen: [0,0,1280,720] fullScreen=true layer=5. Base of 0.1.10 with the old bar: the same, 1280x674 and a bar of 62. Source: kwin v6.8.4 x11window.cpp:587-640. That notices are not held back was read (fullscreentracker.cpp: only IsFullScreen counts), not run.

### UI-22 The pinned 'Security' icon is a green shield with a check mark in every state, also when the PC does not meet the requirements

low, common, read in the code, about a part that is being built

- **When:** The PC does not meet the requirements, runs in General mode, or has not been checked yet. The person looks at the bar.
- **What happens:** The bar always shows TGOS's logo, a shield with a check mark, whatever the last check said. It is a logo and not a state, but beside the name 'Security' it can be read as 'protected'; the window behind it shows the true result.
- **Smallest repair:** Keep the logo on the start button. Give the pinned program 'Security' a picture without the green check mark, or write down as a decision that the logo stays, since the logo was chosen on purpose.
- **Test:** UNIT: a test that the pinned program's icon contains no check mark, or that the state shown follows a stored 'met', 'not met' and old result. Ask a few people who do not know TGOS what the icon says.
- **Seen in:** packaging/dashboard/org.tgos.Dashboard.svg is a green shield with a white check mark, the same picture in v0.1.10 (git show v0.1.10:packaging/dashboard/org.tgos.Dashboard.svg). In the branch, packaging/look/draw/icons.py:47 draws the tile and line 104 names the start button 'tgos-start', a one-color shield with a check mark; both are fixed files and no code changes them with the state. packaging/look/names.py:15 names the program 'Security', and the layout pins it in the bar. How people read the sign was not tested.

### UI-30 X11 programs that ask for no frame stay square and without a shadow, although one KWin rule repairs it

low, common, shown by a run, 0.1.10 has it

- **When:** An X11 program that asks for no frame is open beside other windows: Steam's main window, further launchers, older programs.
- **What happens:** An X11 program that draws its own title bar and asks for no frame gets hard corners and no shadow from KWin, beside windows that have both. It is only a matter of looks; the window works.
- **Smallest repair:** Ship /etc/xdg/kwinrulesrc with one rule per known program (window class, normal windows only, decorationpolicy=shadow, forced). It works with Breeze, which the look keeps; a later frame plugin must list the style 'shadow' too.
- **Test:** UNIT: an undecorated X11 window with and without the rule, one picture each. VM: Steam's main window, friends list, menus and login window, to find the right window class and to see that menus stay as they are.
- **Seen in:** Own run of the base's KWin 6.8.4 with Xwayland and the look (a scratch folder, pictures t/rule.png and t/rc.png). A GTK 3 window over X11 with _MOTIF_WM_HINTS '0x2, 0x0, 0x0, 0x0, 0x0' has square corners and no shadow beside a Konsole that has both. With a kwinrulesrc entry decorationpolicy=shadow, decorationpolicyrule=2, types=1 the same window gets round lower and upper corners, the thin outline and the shadow, and its size stays 500x300. The frame plugin of the branch is org.kde.breeze (contents/defaults), whose breeze.json:120-121 lists the style 'shadow', so no plugin of TGOS's own is needed. Steam itself was not run. The base has no kwinrulesrc, and 0.1.10 uses the same KWin and Breeze.

### UI-31 GTK 4 windows, TGOS's dashboard included, keep a fixed 7 px corner from a file in each home folder

low, common, shown by a run, about a part that is being built

- **When:** The new frames get a radius of about 12 px. The player opens the TGOS Security Dashboard, the app store Bazaar or another GTK 4 program.
- **What happens:** Every account carries Bazzite's kde_window_geometry.css with 7 px corners for GTK 4 windows. When TGOS's frames get another radius, the dashboard and the store Bazaar keep 7 px, and an update does not change the file in existing accounts.
- **Smallest repair:** With the new frames, ship an own /etc/skel/.config/gtk-4.0/kde_window_geometry.css with the frame's radius. In the once-per-account step, exchange the person's file only if it is byte for byte Bazzite's.
- **Test:** UNIT: the radius in the CSS equals the one in the frame's file. UNIT with the image's GTK: the clip radius of a window in a home from /etc/skel and in a home with Bazzite's file after the login step.
- **Seen in:** Ran a libadwaita 1.10 window of the image in two homes and read the clip from its render node: with /etc/skel's files 'rounded clips [7.0, 7.0, 7.0, 7.0]', without them '[15.0, 15.0, 15.0, 15.0]'. File: base etc/skel/.config/gtk-4.0/kde_window_geometry.css, imported by gtk.css. KDE's own settings service keeps the import (kde-gtk-config custom_css.cpp:52-76 only adds colors.css). bazzite-flatpak-manager:42-44 opens the folder to Flatpaks. Neither image/ nor packaging/look has a file for gtk-4.0. Only the look of corners is affected. Today's frames are KDE's Breeze, so nothing is wrong in 0.1.10 or on the branch yet.

### UI-34 The blurred area behind round corners has steps of one logical pixel that stick out of the drawn corner, visible on scaled screens

low, common, shown by a run, about a part that is being built

- **When:** The bar or menu with a corner radius of 15 or 16 px, glass and blur, at 125, 150, 175 or 300 percent, over a bright or detailed background.
- **What happens:** KWin gets the blurred area as rectangles in whole logical pixels, so at the round corners of bar and menu it reaches up to 1.2 logical pixels past the drawn edge. At 150 to 300 percent that is 2 to 4 real pixels of blurred steps around a smooth corner; it is only a matter of looks.
- **Smallest repair:** Give the mask a larger radius than the visible edge, in style.py about 18 to 19 for a drawn 15 and 19 to 20 for a drawn 16. By calculation that leaves at most 0.3 to 0.5 pixel outside and an unblurred sliver of 1 to 2 pixels under the border line.
- **Test:** UNIT: compute the mask's rows from the drawn file and fail if a corner lies more than half a logical pixel outside the visible arc. A PC or VM with 3D: pictures of a corner over a chequered window at 100, 150, 200 and 300 percent.
- **Seen in:** Read the region that the pushed menu hands to KWin with WAYLAND_DEBUG=1 at scales 1, 1.5 and 3 (a scratch folder, reg.py). The same 17 rectangles in whole logical pixels each time; left insets of the top rows 10, 8, 6, 5, 4, 3, 2, 1, the right ones equal. 'farthest blurred corner outside the drawn arc: 1.20 logical px', which is 1.81 real px at 150 percent and 3.61 at 300. libplasma plasmawindow.cpp:156-165 uses this same region for the blur. packaging/look/draw/style.py:109, 122, 129 (still so at 1572832c): the mask has the radius of the visible edge. Not confirmed: uneven left and right corners at 150 percent. The picture itself was not seen, because KWin draws nothing without a graphics device.

### UI-71 TGOS's dashboard shows the missing-picture sign for Games under KDE's Breeze icons

low, common, shown by a run, 0.1.10 has it

- **When:** Open TGOS's dashboard on the image's desktop, today or with the new icon theme.
- **What happens:** The page Games asks for the icon input-gaming-symbolic, which Breeze does not have, so GTK draws its sign for a missing picture in the window's row of pages. The pushed icon themes TGOS and TGOS-Dark have the name by now, so the new look repairs it and a build without the look does not.
- **Smallest repair:** Add an own drawing tgos-games-symbolic.svg to src/tgos/dashboard/icons and name it in PAGES, as for Updates and Problems. That works under every icon theme, with or without the look.
- **Test:** UNIT in the image build: Gtk.IconTheme with breeze, breeze-dark, TGOS and TGOS-Dark, has_icon for every name in the dashboard and the notices.
- **Seen in:** Ran the image's own GTK 4 over the 13 symbolic icon names of src/tgos/dashboard with TGOS's icon folder added. 'breeze-dark | window: missing [input-gaming-symbolic] of 13 | input-gaming-symbolic becomes image-missing | gamepad: True'. 'TGOS-Dark | window: missing [] of 13'. So the claim is no longer right for the pushed themes (88e5165c, draw/lines.py:86). Released: git show v0.1.10:src/tgos/dashboard/app.py line 38 has the same name; on dev it is app.py:44. The two icon names of the notices (drive-harddisk, input-keyboard) are found in all four themes.

### UI-72 With two monitors only the main one has the bar, as in every KDE desktop

low, common, shown by a run, 0.1.10 has it

- **When:** Two monitors: a game or a full-screen film on the main one, work on the other. Or a second monitor is connected later.
- **What happens:** There is one bar, on the main screen, and it moves with the main screen. A person can add one to the second screen with 'Clone Panel' in the bar's settings, but nothing points to it.
- **Smallest repair:** Decide it and write it down. The smallest step is one sentence in the guide that names 'Clone Panel'; a bar on every screen by itself needs code that also removes doubles.
- **Test:** UNIT with two outputs: change the main screen, switch one output off and on several times, count the bars per screen, also after a panel was cloned.
- **Seen in:** Own run of the branch's layout (commit ec6067af) with the image's Plasma and two outputs (a scratch folder, ui72b.sh): 'screens 2', one panel, 'bar on Virtual-0 at x=0'; after the main screen changed: 'bar on Virtual-1 at x=1280'. The layout script makes one 'new Panel' (org.kde.plasma.desktop-layout.js:2; the newest commit has the same line). The base's defaultPanel layout.js:1 also makes one, so v0.1.10 behaves the same. Plasma has a button for it: PanelConfiguration.qml has clonePanelButton and panel.clonePanelTo(...).

### UI-74 A start picture of TGOS would be shown at one or two times its size only: coarse on 4K, small on a 2560x1600 laptop

low, common, shown by a run, about a part that is being built

- **When:** Start the PC on 3840x2160, on a 2560x1600 laptop or on 5120x1440 with a Plymouth theme made of a logo and a line in fixed pixels.
- **What happens:** Plymouth knows only the factors 1 and 2 and decides by the resolution, not by the screen's real size. A logo of fixed pixels is doubled at 4K and stays small on a sharp laptop, and the desktop's loading picture then follows in another size; no such start picture exists yet.
- **Smallest repair:** Build it with the two-step plugin, which the image has (the script plugin is missing), with a mark that still looks good doubled, and match place and size with Splash.qml.
- **Test:** VM: pictures of the start at 1920x1080, 2560x1600 and 3840x2160, beside the loading picture after the login.
- **Seen in:** Called the image's own libply.so.5: ply_get_device_scale gives 1 for 1920x1080, 2560x1440, 2560x1600, 3440x1440 and 5120x1440, and 2 for 2880x1800, 3840x2160 and 5120x2880; 3840x2160 gives 2 for a 15 inch, a 27 inch and a 55 inch screen alike. usr/lib64/plymouth holds only details, text, tribar and two-step (no script plugin), and the default theme is bgrt. No branch has a Plymouth theme. The desktop's loading picture in the branch is gridUnit * 5 (Splash.qml).

### UI-75 The line of the loading picture never gets full; on a fast PC it stops early

low, common, shown by a run, about a part that is being built

- **When:** The desktop is ready within about 0.8 seconds after the loading picture appears.
- **What happens:** The picture closes the moment the desktop is ready, with the line at about a quarter on a very fast start and at 82 percent at most on a slow one. KWin then fades the picture out over half a second, so it does not vanish at once.
- **Smallest repair:** Fill the line at stage 5, the last one that is still drawn, with a shorter movement, or use a mark without an end in place of a line. The claim's 'let the last stage fill the line' cannot work, because the program ends at stage 6.
- **Test:** UNIT: ksplashqml, org.kde.KSplash.setStage with 0, 0.25 and 1 s between the stages, log the line's last width. Real PC once with a camera for the fade.
- **Seen in:** Ran the branch's Splash.qml with the image's ksplashqml and KWin. All stages at once: last state 'opacity 0.62 line 0.23'. Stages 0.25 s apart: 'line 0.76'. 1 s apart: 'line 0.82'. It is never full, however slow the PC is. splashapp.cpp:113-114 ends the program as soon as stage 6 comes, so a last stage cannot be animated. 'Torn away at full strength' is not right for a real PC: KWin's effect 'login' is on by default and fades the closing window over 500 ms (usr/share/kwin/effects/login/contents/code/main.js:20, 65; metadata.json: EnabledByDefault true); the window's class in our run is the one it looks for, 'ksplashqml ksplashqml'. This KWin has no graphics device and so no effects, so the fade was read, not seen; a headless test sees a hard cut.

### UI-78 In many languages names in the start menu's tiles are broken inside a word or cut with dots, and the whole name is shown nowhere

low, common, shown by a run, about a part that is being built

- **When:** The system runs in German, Finnish, Hungarian, Dutch or Japanese, and Settings is among the pinned programs in six columns.
- **What happens:** A long single word such as 'Systemeinstellungen' is broken at any letter over two lines, and long names such as the German one for the screenshot program end with three dots. English fits; there is no tooltip with the whole name.
- **Smallest repair:** Show the whole name as a tooltip when label.truncated is true. In names.py keep the program's own name where GenericName is long, for example 'Spectacle' instead of 'Dienstprogramm für Bildschirmfotos'.
- **Test:** UNIT: for every pinned program and language measure the name at 85 px in two lines and list what is cut; a picture of the menu in German, Dutch and Japanese.
- **Seen in:** Measured with the image's Qt and Adwaita Sans 10 (13 px) and the desktop files as names.py of 88e5165c writes them, at the label width of 85 px (menu 600 px, six columns): of 404 names in all languages 61 have a word wider than the tile and 69 are cut with dots, in 46 languages. Systemeinstellungen 128 px, Järjestelmäasetukset 131, both broken over two lines inside the word. Newly cut since names.py took GenericName: Spectacle is 'Dienstprogramm für Bildschirmfotos' in German (222 px), 'Hulpmiddel voor het maken van een schermafdruk' in Dutch (287), スクリーンショット撮影ユーティリティ in Japanese (232). A search for a tooltip in the menu's folder finds none. Entry.qml: Text.Wrap, maximumLineCount 2, ElideRight.

### UI-27 The date in the bar is in an unusual form in Japanese, Korean, Chinese and Hungarian, and keeps its order after a change of language

low, now and then, shown by a run, about a part that is being built

- **When:** The system runs in Japanese, Korean, Hungarian, Arabic or another language, or the language is changed after the first login.
- **What happens:** For these four languages the bar writes weekday, month, day without the signs for month and day, where the weekday stands last; the date can still be read. An account whose language is changed later keeps the order of the first one ('Do. Dez. 24' in German); Arabic is right, and the place of the Korean word for afternoon is KDE's own.
- **Smallest repair:** Give ja, zh, ko and hu their own strings, for example "M月d日(ddd)", "M월 d일 (ddd)" and "MMM d., ddd", in the layout script and in look-for-this-account. For a later change of language, rewrite the string at login when it is still one of TGOS's own.
- **Test:** UNIT with the image's own Plasma: a first login in ja_JP, ko_KR, zh_CN, hu_HU, de_DE and en_US, read the picture of the clock; then change LANG in plasma-localerc and log in again.
- **Seen in:** Ran new accounts of the pushed look and took pictures of the bar: ja_JP '木 12月 24 19:28', ko_KR '목 12월 24 7:28 오후', hu_HU 'Cs dec. 24', de_DE 'Do. 24 Dez.', en_US 'Thu Dec 24', ar_EG weekday, day, month. Compared with the usual short form of 44 languages in node's Intl (weekday, month, day): ja '12月24日(木)', ko '12월 24일 (목)', zh-CN '12月24日周四', hu 'dec. 24., Cs'. Arabic, German, French, Finnish, Hebrew and Thai have the order weekday, day, month that the bar shows. After the account's language was changed from ja_JP to de_DE in plasma-localerc the bar said 'Do. Dez. 24' and the file still held customDateFormat=ddd MMM d. Code: org.kde.plasma.desktop-layout.js:34, look-for-this-account:23 and 104. The branch's test test_the_date_is_in_the_order_of_the_language fixes the wrong form for ja_JP.

### UI-35 On narrow screens, or with many open programs at 1024 px, the icons are left of the middle

low, now and then, shown by a run, about a part that is being built

- **When:** The bar of the branch (start, spacer, icons, spacer, tray, clock with the date) at 1024 px (1280x720 at 125 percent), 853 px (1280x800 at 150), 800 px (upright handheld) or 720 px.
- **What happens:** Below about 1000 px of width, or at 1024 px from about nine icons on, the right side of the bar is full while the left still has empty space, so the icons stand 20 to 105 px left of the middle. Every program still gets an icon, only a smaller one.
- **Smallest repair:** Accept it or leave out the date below about 1000 px, which gives most of the missing width back. Nothing has to be done for programs that are not pinned.
- **Test:** UNIT with the image's own Plasma: position and width of each part at 1920, 1366, 1024, 853, 800 and 720 px, with 0, 2 and 6 more programs that are open before Plasma starts.
- **Seen in:** Measured the branch's bar (88e5165c, now with the status button) in the image's Plasma, 7 pinned programs, English clock. In the middle at 1920, 1366 (13 icons) and 1024 px (511 of 512). At 853 px the middle is 391 of 426.5. With more open programs: 1024 px 9 icons 493, 13 icons 436 of 512; 853 px 13 icons 321; 800 px 13 icons 294 of 400. Two parts of the claim are wrong: the clock is 147 px in English and 121 px in German, not 248; and open programs do find room: 'TASKS 13 visible 13' at 800 px, the left spacer goes to 1 px and the icons shrink from 58 to about 35 px each. Widths were given directly, not through a scale setting.

### UI-36 The login screen does not follow a scale, rotation, color or font that the person changed

low, now and then, read in the code, 0.1.10 has it

- **When:** A player sets 200 percent, a rotation, another main screen or light mode in the session and restarts the PC.
- **What happens:** The login screen uses the scale that KWin chooses for each screen, which usually fits. Who has changed the scale or turned a monitor sees the old size or a turned picture there, until they press 'Apply Plasma Settings...' in System Settings.
- **Smallest repair:** One sentence in the guide that says where KDE's button is; perhaps the same hint in the first-start window after the choice of light or dark.
- **Test:** VM with a turned or differently scaled display: restart and compare pictures of the login screen before and after KDE's button. Real hardware: a 4K laptop with untouched settings, to confirm the scale that KWin chooses.
- **Seen in:** The login screen runs its own KWin (base usr/lib/systemd/user/plasma-login-kwin_wayland.service) in its own home. The person's settings get there only through 'Apply Plasma Settings...' in System Settings (plasma-login-manager 6.8.4 kcm/ui/main.qml:28 and 64-66: 'Screen arrangement, scale, and orientation settings', fonts, colors; kcm.cpp:241 kwinoutputconfig.json). TGOS adds only a cache repair to that service, and no document of TGOS names the button. Overdrawn: 'on a 4K laptop the password field is tiny' is wrong as a rule. Without saved settings KWin picks the scale itself from the screen's size (kwin outputconfigurationstore.cpp:747 and 878 chooseScale: laptop target 125 dpi), about 225 percent for a 15.6 inch 4K panel, and it takes the panel's own rotation. The main monitor matters little, because the greeter opens a window on every screen (greeter main.cpp:45-47).

### UI-46 After going back to a version without the look the desktop is black; the bar works

low, now and then, shown by a run, about a part that is being built

- **When:** An account's bar holds a widget that only the new version has, for example the coming status panel. The PC goes back to 0.1.10 or older.
- **What happens:** The account keeps the address of TGOS's wallpaper, which the older version does not have, so its desktop stays black until the person picks a picture or goes forward again. Start button, network, sound and clock are there, and no widget is an error box.
- **Smallest repair:** Use the same trick for the picture: save an address that every version has (for example the base's /usr/share/wallpapers/convergence.jxl or /usr/share/backgrounds/default.jxl) and put TGOS's picture there in the image. Keep a test that every widget name in the layout exists in the plain base.
- **Test:** UNIT in a container with one home and two system trees: log in new, then old: no 'error when loading applet', no 'Unknown or unsupported background', and the desktop's picture has more than one color. VM once with 0.1.10.
- **Seen in:** The widget part is already solved in the newest state of the branch (88e5165c): start menu and status panel carry KDE's names org.kde.plasma.kickoff and org.kde.plasma.volume. Run: first login on the new system, second on the plain base with the same home: no 'error when loading applet', and a picture of the bar with start button, network, sound (twice) and clock. A made-up widget org.tgos.start did give 'Could not find requested component: org.tgos.start' and KDE's icon in its place. What is left: the older system logs 'Unknown or unsupported background type for "/usr/share/wallpapers/TGOS/"', and the desktop's picture is one color, black (all 921600 pixels 0,0,0). The same was seen with an old account that the look had converted (branch state ec6067af), because look-for-this-account writes NEW_PICTURE = /usr/share/wallpapers/TGOS/ over the base's convergence.jxl.

### UI-53 Two presses of the start key during a stall cancel each other, and no menu appears

low, now and then, shown by a run, 0.1.10 has it

- **When:** The bar stands still for a second or more (full load, a cold disk). The player presses the start key or button, sees nothing and presses again.
- **What happens:** If the bar stands still and the player presses the start key twice, both presses are carried out afterward, and the menu ends closed, mostly without even a flash. One more press opens it; KDE's own menu in 0.1.10 does the same.
- **Smallest repair:** In the pushed menu, ignore a request to close that comes less than about 150 ms after the opening. This covers the presses that pile up during a stall and hardly touches a wanted closing.
- **Test:** UNIT with the image's Plasma: stop plasmashell for 3 s, send 1, 2 and 3 openings, let it go on; the menu must be open one second later each time. Repeat with real clicks in a VM.
- **Seen in:** Stopped the image's plasmashell for 3 s (SIGSTOP) and sent openings through activateLauncherMenu, the call behind the start key. Pushed menu: 1 press opens it; 2 presses: no menu window appears at all; 3 presses: opened 443069, closed 443183, opened 443258. The base of 0.1.10 with KDE's own menu: 1 opens, 2 nothing, 3 opens. The button was read, not pressed: with the new look main.qml:140-141 (onPressed: wasExpanded = root.expanded; onClicked: root.expanded = !wasExpanded).

### UI-59 On upright and very wide screens the new wallpaper is cropped, and upright the default one shows arcs instead of a shield

low, now and then, shown by a run, about a part that is being built

- **When:** The new wallpaper on 5120x1440 or 3440x1440, on an upright 1080x1920 monitor, or on a handheld turned to 800x1280.
- **What happens:** On a 9:16 or 10:16 screen the default wallpaper shows only two or three curved bands, and the shield can no longer be recognized. On 21:9 and 32:9 it stays recognizable; it is a matter of looks only.
- **Smallest repair:** Let draw/wallpapers.py also draw 1440x2960 with the shield moved to the middle, in light and dark; 7680x2160 is optional.
- **Test:** UNIT: each TGOS wallpaper package has the upright shape in images and images_dark; crops to 32:9, 21:9, 16:10, 9:16 and 10:16, looked at once.
- **Seen in:** All three packages have only 3840x2160.jxl in images and images_dark (find on the installed look). KDE's Next has 1440x2960, 5120x2880 and 7680x2160 twice. Plasma's default FillMode is 2, fill and crop (org.kde.image main.xml:35-37). Cropped the real files with the base's magick: 32:9 keeps half of the height, 9:16 keeps 32 percent of the width. Looked at them: on 32:9 the default picture TGOS still shows two shield points and TGOS-Shield all points or their tips; on 9:16 TGOS and TGOS-Graphite show only arcs without a point, TGOS-Shield keeps its points. None looks broken. Overdrawn: there is no text or logo to cut, and the lock and login screens use the dark picture with KDE's shadow, so the clock stays readable. Bazzite's picture in 0.1.10 also has one shape only (convergence 3940x2160).

### UI-77 An open GTK 3 program keeps its light or dark window but takes the other icons when light and dark change, and the look's setting for it has no effect

low, now and then, shown by a run, 0.1.10 has it

- **When:** A GTK 3 program is open, for example Lutris or the key remapper, and light changes to dark.
- **What happens:** A GTK 3 program that is open during the change keeps its ground and text and gets the icon set of the other mode, in both directions, until it is started again. Icons with a name on -symbolic are drawn by GTK in the text's color and stay readable, so only plain small line icons become hard to see.
- **Smallest repair:** Call setGtkTheme Breeze of org.kde.GtkConfig once per account at login where the theme is still 'Adwaita', or ship a gschema override for gtk-theme. Decide it knowingly: an open plain GTK 4 program then keeps the old colors instead.
- **Test:** UNIT with the image's own session and kded6: print ground, text and icon theme of an open GTK 3, GTK 4 and libadwaita window before and after plasma-apply-lookandfeel, for a new and an updated account. VM once with Lutris open.
- **Seen in:** Ran GTK 3 and GTK 4 windows in the image's own session and printed theme, ground, text and icon theme. Pushed look, a new account and an updated one: gsettings gtk-theme is 'Adwaita' although /etc/xdg/gtk-3.0/settings.ini says Breeze, so the line in install.sh:75 has no effect on Wayland. The open GTK 3 window after the change to dark: bg #f6f5f4, text #2e3436, icon theme TGOS-Dark; after the change to light: bg #353535, text #eeeeec, icon theme TGOS; opened anew it is right, and GTK 4 changed at once. The unchanged base does the same with breeze and breeze-dark. After org.kde.GtkConfig.setGtkTheme Breeze the open GTK 3 window changed completely within half a second (#20232a to #f3f5f8 and back), but the open plain GTK 4 window kept its old colors.

### UI-08 Only a very large number of tray icons (about 30) squeezes the app icons out of the bar; with 8 they only move off the middle

low, rare, shown by a run, about a part that is being built

- **When:** Steam, Discord, launchers, chat, RGB and sound tools run at once; at the extreme 30 tray icons with 12 pinned apps on 1280x720 or 1920x1080. The layout is start, spacer, icons, spacer, tray, clock, as in the pushed branch.
- **What happens:** Plasma's tray puts every active icon directly into the bar, 30 px each, without a limit. With 30 icons on a 1280 px screen the app icons shrink to 4 to 8 px; with 8 icons at 1280, or 15 at 1920, they stay large enough to use and at most leave the middle.
- **Smallest repair:** Give the row of app icons a minimum width per icon that wins over the tray, or let the tray show only a few icons directly and the rest behind its arrow. Wi-Fi and sound already have a fixed place in the branch: the status panel beside the tray.
- **Test:** UNIT: headless Plasma of the image with 0, 8, 15 and 30 StatusNotifierItems at 1280 and 1920 px; each app icon stays at least 32 px wide. VM once with an X11 tray icon.
- **Seen in:** Ran the image's Plasma and KWin 6.8.4 headless with the look of branch tip 88e5165c, a script registering StatusNotifierItems, and each item's width read from plasmashell. 1280x720 with 30 icons: 'systemtray w=926', 'icontasks w=48', 6 app icons at 8 px each, 11 at 4 to 5 px. 1280 with 8 icons: tray 266 px, 6 apps at 55 px or 11 at 44 px. 1920x1080 with 4, 8 and 15 icons: apps stay 59 to 60 px and centered. 1920 with 30: 44 px and moved left (x=476 instead of 780). Panel template of the base (stock layout) at 1280 with 30 icons: tray 926 px too, apps 25 px. Not run: an old X11 icon through xembedsniproxy.

### UI-13 A loading picture with a missing password image or an unknown plugin turns into plain text, and the build does not notice

low, rare, shown by a run, about a part that is being built

- **When:** TGOS replaces the start picture (Plymouth) by a theme with a logo and a line. The PC has an encrypted disk that the security chip does not open: after a firmware update, with a PIN, or without automatic unlocking.
- **What happens:** If TGOS ships a Plymouth theme without lock.png, or one written for 'script', Plymouth drops it at every start and shows its text screen. The question for the disk password is not hidden: it stands there as text and takes the password, but the new picture is never seen on such a build.
- **Smallest repair:** Build the theme on two-step, with the spinner theme's lock, entry, bullet, capslock, keyboard and keymap pictures in its ImageDir. Let the check that reads the initramfs back (build.sh, section 7c) stop when the theme's plugin or one of these files is missing.
- **Test:** UNIT: run plymouth-populate-initrd for the theme and compare the files; run plymouthd on a pseudo-terminal and look for 'showing text splash screen'. VM: a picture of the question on a disk with a password. A missing entry.png was only read (view_load in two-step's plugin.c:649), because it needs a graphics device.
- **Seen in:** Ran the base's plymouthd with a theme 'tgos' on a pseudo-terminal, without a graphics device. Without lock.png the debug log says 'Trying system default splash', 'loading lock image', 'Could not start default splash screen,showing text splash screen'; the screen shows 'Please enter passphrase for disk:' and the typed password is returned ('password taken: secret'). With ModuleName=script: 'Could not load module script.so', then the same text question, and the password is taken. The base's plymouth-populate-initrd: exit 0 without a word when lock.png is missing; exit 1 'The default plymouth plugin (script) doesn't exist' for script; text.so is in the initramfs in every case. dracut's 45plymouth/module-setup.sh sends that message to /dev/null, and build.sh:497-522 checks only tgos-pin and the disk unlock. The branch has no Plymouth theme (git grep plymouth in packaging: nothing).

### UI-33 Opening the menu again within 0.2 s of closing it shows two copies for a moment

low, rare, shown by a run, about a part that is being built

- **When:** Press the start button to close the menu and again within 0.6 s, at normal animation speed.
- **What happens:** KWin slides the old menu window away for 200 ms while a new one slides in, so a press within that time shows doubled text for less than 0.2 s. The menu then stands correctly; nothing is lost, and KDE's own menu and pop-ups do the same.
- **Smallest repair:** Accept it, or let the start button wait with a new opening until the closing window is gone (about 200 ms, Kirigami.Units.longDuration). A KWin effect of our own is not worth it for this.
- **Test:** VM or sandbox with KWIN_EFFECTS_FORCE_ANIMATIONS=1 and AnimationDurationFactor=10: close, open after 0.8 s, take pictures; a scripted effect that counts the menu's windows, closing ones included.
- **Seen in:** Ran the pushed menu on the base's plasmashell and KWin with forced effects and blur. Animations slowed 10 times, menu closed and opened again after 0.8 s (0.08 s at normal speed): a small KWin script logged 'added ... | closing,live', and picture b03 shows every program name and icon twice, about 11 px apart. At normal speed the closing copy lived 253 ms (closed 422970, deleted 423223). The cause named in the claim is wrong: slidingpopups takes the closing (slidingpopups.cpp: slideOutDuration 200ms, WindowClosedGrabRole), so fadingpopups' 600 ms are not used. Opened again 0.15 s after closing (factor 8), no picture showed two menus. KDE's own menu in the 0.1.10 base goes through the same path.

### UI-37 A program whose menu entry names an icon that is not there is an empty button in the bar

low, rare, shown by a run, 0.1.10 has it

- **When:** A window whose name matches no installed app is opened: a script, an AppImage that was not added to the menu, some Windows programs and emulators.
- **What happens:** A window that matches no installed program has a stand-in: the outline of a window in TGOS's look, Wayland's sign in 0.1.10, so the claim is the wrong way around there. Only a program with a menu entry whose icon does not exist, for example after its picture was deleted, is an empty tile, and that is KDE's behavior in 0.1.10 as well.
- **Smallest repair:** If it is to be closed, let a login step or tgos list the menu entries of the account whose icon is not found, or patch the task's icon with a fallback to 'application-x-executable'. A tile with a letter needs a row of programs of TGOS's own and is not worth it for this alone.
- **Test:** UNIT with the image's own Plasma: open the windows before plasmashell starts (without a real screen the bar does not draw a second time), one without a desktop file and one with a missing icon, in light and dark, and look at the bar's picture.
- **Seen in:** Ran one window at a time in the image's own Plasma. Pushed look, GTK 4 window org.example.g4unknown without any desktop file: the bar shows a white outline of a window. Pushed look, window whose desktop file has Icon=there-is-no-such-icon: an empty tile with only the mark of the active window. Unchanged base: the same empty tile for the missing icon, and Wayland's yellow W for a Python GTK 3 window (g3.py) without a desktop file. Reason: kwin 6.8.4 src/xdgshellwindow.cpp:1351-1363 gives a window without a desktop file the icon 'wayland', and the look draws that name and 'xorg' in both icon themes (packaging/look/draw/lines.py:371, files TGOS and TGOS-Dark/lines/22/wayland.svg), already in ec6067af.

### UI-38 If TGOS ever carried its own copy of Plasma's Panel.qml, a later base could leave the PC without a bar; no such copy exists today

low, rare, shown by a run, about a part that is being built

- **When:** TGOS ships its own copy of a file of Plasma's shell package, for example Panel.qml for the floating bar. A later base has a Plasma in which a module that the copy uses is gone.
- **What happens:** A Panel.qml that no longer fits the base gives a desktop without a bar and a window 'Error Starting Plasma'. TGOS replaces no file of the shell package today, only the start menu and the volume control, so this cannot happen now; but the lab's check of the bar asks Plasma's scripting, which says that the bar is there.
- **Smallest repair:** Add to tests/test_look.py that packaging/look/files has nothing under usr/share/plasma/shells, and let the lab case look for a window with dock=true in KWin's list beside asking Plasma.
- **Test:** UNIT: the assertion about the folder. VM: in the lab case D-415 a small KWin script lists the windows; one has dock=true and the width of the screen.
- **Seen in:** Ran the image's Plasma headless with a copy of views/Panel.qml that imports a missing module. KWin's list had the desktop window and no window with dock=true; Plasma's scripting still named the panel with all its parts. But the claim 'no error appeared' is wrong: KWin listed a window 'Error Starting Plasma' (531x158) in the middle of the screen, and plasmashell's log had 'There was a problem loading ... Panel.qml:8:1: module "org.kde.gone.module" is not installed'. TGOS has no such copy: neither the branch's packaging/look nor image/files has a file under usr/share/plasma/shells. The lab case D-415 on the branch (lab/edge-cases.py:7109) asks only evaluateScript about the bar, so that check would pass without a bar; its pictures would show it to a person.

### UI-42 The change to the floating bar is tried only once: if the disk is full at that login, the account keeps the old bar for good

low, rare, shown by a run, about a part that is being built

- **When:** An old account logs in for the first time after the update, and the home folder is full, the step takes more than 10 s, or the power goes in that moment.
- **What happens:** tgos-look.sh notes the change as done before it runs it. If the home folder is full, or the step is stopped after 10 seconds, the desktop opens with the new colors and the old bar, works normally, and later logins do not try again.
- **Smallest repair:** Write the mark after success, and count failed tries so that it stops after about three. Replace plasmashellrc before the appletsrc file: with only the appletsrc file replaced, a second try skips the panel because it finds spacers, and the height stays 46 instead of 52 (run here).
- **Test:** UNIT: the login step on a full tmpfs, then with room: the second login changes the bar. Also with only the first of the two files replaced, and with a step that always fails: it stops after three logins.
- **Seen in:** Own run of the branch's newest commit 88e5165c on a full tmpfs with an old account's files. First login: 'No space left on device', 'mark: look-1 ; spacers 0'. Second login with room: 'mark: look-1 ; spacers 0', so it is not tried again. With 24 KB free: 'spacers 2'. tgos-look.sh:4-6 writes the mark first. The empty backup of the claim is gone in this commit, which now writes and syncs both new files before it replaces either. The mark after a failure or a hang is on purpose: tests/test_look.py test_a_program_that_fails_or_hangs_does_not_stop_the_login asserts it.

### UI-45 After one switch of light and dark, a version without TGOS's look shows plain KDE and not its own look

low, rare, shown by a run, about a part that is being built

- **When:** The person uses light or dark mode once. Later the PC goes back to a version without TGOS's look, by itself or by hand.
- **What happens:** The switch writes the name of TGOS's look into the person's own settings. A version without the look (0.1.10 and older, or a build that leaves it out) then stays on that name and shows KDE's standard theme and Breeze icons with TGOS's colors; all icons are there and everything works.
- **Smallest repair:** Say in the help for going back to 0.1.10: choose a theme once in System Settings. The proposal to keep the name out of the person's own settings does not fit KDE's own dark mode control, and the case ends once every kept version has the look.
- **Test:** UNIT in a container: new version, the Dark Mode tile once, then the older system with the same home: note the look, icon theme, colors and Plasma theme, and look up a few icons.
- **Seen in:** Ran the real startplasma-wayland on one home. Without a switch the older system (the base alone) went back by itself: 'lnf = com.valve.vapor.desktop, icons = breeze-dark, plasma = Vapor'. After one plasma-apply-lookandfeel -a org.tgos.light.desktop in the new system it kept 'lnf = org.tgos.light.desktop', 'theme dir MISSING: tgos', 'icon dir MISSING: TGOS', 'scheme MISSING: TGOSLight'; Plasma's log: 'Could not locate plasma theme "tgos"', 'Icon theme "TGOS" not found.' The title is too strong: kiconfinder6 found all nine icons asked for there, eight from Breeze and Steam's own; the colors are copied into the person's kdeglobals, and the frame is still Breeze's. The branch now has a Dark Mode tile (Panel.qml:190-191), so the switch is one click; the tile itself was not pressed. Side effect of our test: a stub was written to /usr/bin/plasma_session of this container by mistake and removed again.

### UI-47 Start menu open while its screen goes away: on a lower second screen it stays partly below the edge, and one press is lost

low, rare, shown by a run, 0.1.10 has it

- **When:** Open the start menu. Then unplug the monitor with the bar, or change the scale of the only screen. Then press the start button.
- **What happens:** When the screen with the open menu goes and the next one has fewer points in height, Plasma keeps the menu's old place, so its lower part is outside the screen; the next press closes it and the one after opens it in the right place. KDE's own menu in 0.1.10 does the same, and with equal screens or a change of scale the menu is moved into the screen.
- **Smallest repair:** In main.qml set expanded to false when Plasmoid's screen geometry changes, for the menu and the status panel. That is a few lines and settles both.
- **Test:** UNIT with the image's own Plasma: two outputs, the second with scale 1.5, open the menu, switch the first one off: the pop-up is closed, and one call opens it inside the screen. VM once with two heads and a mouse.
- **Seen in:** Ran the pushed menu with two outputs. Second screen 1280x720 (scale 1.5): after kscreen-doctor output.Virtual-0.disable the bar was at 0,652 and the open menu still at 8,536 616x476, also 9 s later; press 1 closed it, press 2 opened it at 8,176. The unchanged base with KDE's own menu does the same: left at 8,501 655x517, press 1 closed it, press 2 opened it at 8,141. Two screens of the same size: the menu went along to 8,176, fully visible. Scale 1 to 2 on one 1920x1080 screen with the pushed menu: moved to 8,8 inside the 960x540 screen in two of three runs; in the third it was still at y=541 after 3 s, before Plasma had moved the bar. No mouse or keyboard was there, so whether a loss of focus closes it on a PC was not seen.

### UI-54 If Plasma hangs for a moment, a start menu that is closed and opened again in that time shuts itself

low, rare, shown by a run, 0.1.10 has it

- **When:** The start button is pressed to close the menu and at once to open it again, while Plasma and KWin answer slowly.
- **What happens:** Both presses are handled in one go, and the late loss of the keyboard from the first closing hides the newly opened menu about a tenth of a second later. Without such a hang of Plasma, fast presses work every time.
- **Smallest repair:** In main.qml set hideOnWindowDeactivate to a property that is false at each change of expanded and becomes true when the menu's window has become active (Window.active in Menu.qml). Tried here: open 6 of 6 times, and another window still closes the menu.
- **Test:** UNIT with the image's own Plasma: stop plasmashell for 0.3 s (SIGSTOP), press the start button twice, let it go on: the menu is open 2 s later, 10 times; and it still closes when another window takes the focus.
- **Seen in:** Ran real presses of the start button through KWin's fake input. Plasma running normally: closing and opening again with gaps of 5 to 120 ms ended open 15 of 15 times. plasmashell held for 0.15 to 0.3 s while both presses came: the pushed menu ended closed 12 of 12 times, with 'added [POPUP]' and about 120 ms later 'removed [POPUP]'. KWin held for 0.1 to 0.4 s: open 4 of 4. KDE's own menu in the base: closed 4 of 8. Cause: libplasma popupplasmawindow.cpp handleFocusChanged() hides the window, then CompactApplet.qml Timer expandedSync (100 ms) writes the state. At 1572832c the pushed menu still fails 6 of 6.

### UI-55 KDE's automatic change to dark, if a person has switched it on, can come during a game

low, rare, shown by a run, 0.1.10 has it

- **When:** 'Switch to dark in the evening' is on. The time comes while a game runs in full screen and the player touches nothing for five seconds: a film scene, a loading picture.
- **What happens:** The option is off by default. With it on, the look changes at the set time after five seconds without input, also behind a full-screen game; the game keeps the keyboard and its place, and whether it stutters was not measured.
- **Smallest repair:** If TGOS offers its own evening switch, set AutomaticLookAndFeelIdleInterval to 60 in /etc/xdg/kdeglobals. More only if a measurement on a real PC shows a disturbance.
- **Test:** UNIT with the image's own Plasma: a time 15 s ahead, a full-screen window, no input, note when LookAndFeelPackage changes. Real PC once with bench/gameperf.py across the change.
- **Seen in:** Ran the image's kded6 with AutomaticLookAndFeel=true and Source=Times behind a full-screen window without input: set time 19:29:28, '19:29:33.1 org.tgos.dark.desktop', 5.1 s later. At that moment 'active=wayland.game/full screen game', layer=5, so the game kept the keyboard and its place. lookandfeelautoswitcher.cpp (updateIdle) asks nothing but the idle time; lookandfeelsettings.kcfg: AutomaticLookAndFeel default false, interval 5. Nothing in TGOS switches it on: 'AutomaticLookAndFeel' is nowhere in the branch, and its panel has only a Dark Mode button by hand. The hold against locking could not be set in our run (no such service there). v0.1.10 has the same base (lab/bases.sh: 45.20261221).

### UI-57 Nobody tells a player how to bring TGOS's bar back, and 'Add Panel' offers KDE's old one

low, rare, shown by a run, about a part that is being built

- **When:** The person removes the bar by mistake in the edit mode, or its settings file is damaged or restored in part.
- **What happens:** An account whose bar is gone stays without one at every login, but TGOS's bar can be brought back with one command of KDE or with 'Desktop and window layout' on the page for the global theme, both of which use the look's own layout script. What is missing is the way there: the help page does not name it, and 'Add Panel' gives the base's bar.
- **Smallest repair:** Name the command and the settings page in docs/when-something-goes-wrong.md, and put the same layout as a template named 'TGOS bar' into layout-templates, or replace defaultPanel in install.sh.
- **Test:** UNIT with the image's own Plasma: take the bar's groups out of the file, log in, run the command, compare the parts and AppletOrder with those of a new account. VM once by mouse: desktop menu, Add Panel, the template.
- **Seen in:** Ran the pushed look with an account whose bar was taken out of plasma-org.kde.plasma.desktop-appletsrc: 'panels 0' after the login, so nothing makes a new one. Then in the same session 'plasma-apply-lookandfeel --apply org.tgos.dark.desktop --resetLayout' gave 'bottom | 52 | fill | true | center | kickoff pager panelspacer icontasks panelspacer systemtray volume digitalclock', the bar of a new account. The same command repaired a file cut at 40 percent, which had lost the tray and a spacer. The settings page for the global theme offers the same (kcm_lookandfeel.so: 'Desktop and window layout'). After a removal by hand Plasma shows 'Panel Removed ... Undo' (strings of libPlasma.so.6.8.4). Not there: a template of TGOS's own in usr/share/plasma/layout-templates (only appmenubar, defaultPanel, emptyPanel), and a line in docs/when-something-goes-wrong.md.

### UI-58 On a 32:9 monitor (5120x1440) the bar spans the whole width, so start button and clock are 2,400 px and more away from the app icons

low, rare, shown by a run, about a part that is being built

- **When:** First login on 5120x1440 or 3440x1440. Or: the length is limited in pixels, and then the scale changes or another monitor becomes the main one.
- **What happens:** The layout sets lengthMode 'fill', so on 5120x1440 the start button and the clock sit in the far corners. A fixed length in pixels would not solve it by itself, because Plasma keeps the number when the scale changes.
- **Smallest repair:** For screens wider than about 21:9 set lengthMode 'custom' with a length worked out from the height, and work it out again when the screen or its scale changes. 3440x1440 needs nothing.
- **Test:** UNIT with the image's Plasma at 5120x1440: the bar's rectangle at 100 and 150 percent and after a change to 1920x1080 and back.
- **Seen in:** Ran the image's Plasma with the branch's look at 5120x1440: 'bottom 52 fill 5120', start button at x=16, app icons from x=2381, clock ending at x=5103. KDE's own panel template there: scripting says 'fill ... 3360 3360', but its items reach from x=16 to x=5104, so it is as wide as the screen too. With lengthMode custom and 3360 px, after changing the scale to 150 percent the bar stayed 3360 px on a screen of 3414 points; 21:9 would be 2240. plasmashellrc keeps the length per width ([Horizontal5120]) and in [Defaults], and a new width takes the default. 3440x1440 was not run: the 21:9 limit there is 3360 px, so a limit would change almost nothing.

### UI-60 With 25 or more apps in the bar on a 1280-wide screen the icons shrink without a lower limit

low, rare, shown by a run, 0.1.10 has it

- **When:** 40 pinned apps or many different programs open on a 1280 px screen; at 1920 px it begins with about 25.
- **What happens:** The bar gives each app an equal share of the room, so 40 different apps on a 1280-wide screen get about 23 px each and 60 get about 15 px. All stay reachable, but they are hard to tell apart; the bar starts with 7.
- **Smallest repair:** Leave KDE's row as it is and repair the running mark (LK-14). A smallest width with a 'more' button is only worth building if TGOS ever writes a row of its own.
- **Test:** UNIT with the image's Plasma: 10, 25, 40 and 60 pins at 1280 and 1920 px, one picture each, together with the test for LK-14.
- **Seen in:** Own run with the look and test apps pinned (a scratch folder, picture t/pins.png). At 1280x720: 10 pins have about 59 px each, 25 about 37 px, 40 about 23 px (icon about 16 px), 60 about 15 px. At 1920x1080: 25 about 57 px, 40 about 39 px, 60 about 26 px. The row then begins right beside the start button; no 'more' appears and nothing is hidden or cut. It is KDE's own row of icons, which the released bar uses too (base layout-templates/org.kde.plasma.desktop.defaultPanel/contents/layout.js:27). The look pins 7 programs. A neighbor is already recorded: LK-14 in round-5-first-part-of-the-look-checked.md (the running mark goes below 40 units).

### UI-62 A cut-off JPEG of a game is shown with a gray area in the start menu instead of the game's name

low, rare, shown by a run, about a part that is being built

- **When:** Steam was ended while it saved a picture, or the disk was full. Then the start menu shows this game under 'Keep playing'.
- **What happens:** Qt counts a half-written JPEG as ready and draws the missing part gray, so the tile does not show the name. The name still stands below the tile and the game starts; a cut PNG or a wrong file already falls back to the name.
- **Smallest repair:** In recent-games, picture(): take a JPEG only if its end mark (FF D9) stands in the last bytes, otherwise try the next picture. PNG needs no check.
- **Test:** UNIT: recent-games with a JPEG cut at a third, one cut after 700 bytes, and a whole one: only the whole one is named.
- **Seen in:** Own run with the image's Qt (plasmawindowed, Image set up as in Game.qml): 'cut-whole.jpg status Ready 460x215', 'tiny-whole.jpg status Ready 460x215', drawn gray below the cut. A cut PNG gives 'status Error', 'Unable to read image data', and a web page saved as .jpg gives 'status Error', so the name is shown for both. recent-games run on a made-up Steam home names the cut JPEG as the picture. The newest commit 88e5165c changes nothing here. Whether Steam ever leaves a half-written picture was not shown.

### UI-64 A compiled KWin effect for round corners is left out with only a warning when the base's KWin has another version, down to the third number

low, rare, read in the code, about a part that is being built

- **When:** The round corners of all windows come from a compiled KWin effect, and the base moves from KWin 6.8.4 to 6.8.5 before the effect is built anew.
- **What happens:** If TGOS ships an effect that was compiled for KWin 6.8.4 and the base brings 6.8.5, KWin skips it with one line in the log and all windows have square corners. It cannot happen if the effect is compiled in the image's own build against that base, and nothing else breaks.
- **Smallest repair:** Prefer a scripted effect. If a compiled one is needed, compile it in the image build and stop the build when the IID in the .so differs from the string EffectPluginFactory<version> in the image's libkwin.so.6.
- **Test:** UNIT in the build: compare the two strings, and show that it fails with a changed version. loadedEffects needs a graphics device, so check that in a VM with 3D or on a real PC.
- **Seen in:** kwin 6.8.4 src/effect/effectloader.cpp:298-303 compares the plugin's IID with EffectPluginFactory_iid (effect.h:1134), which ends with KWIN_PLUGIN_VERSION_STRING = major.minor.patch (config-kwin.h.cmake:4), and only writes a warning. In the image's own library: strings -el usr/lib64/libkwin.so.6 gives 'org.kde.kwin.EffectPluginFactory6.8.4'. No branch has a compiled effect or an own frame. The proposed test does not work in a container: without /dev/dri the image's KWin says 'Compositing is not active' and there is no object /Effects, so loadedEffects gives an error.

### UI-65 Animator types are somewhat late under load, and too fast on a monitor that is quicker than the main one

low, rare, shown by a run, about a part that is being built

- **When:** A part of the interface uses OpacityAnimator, ScaleAnimator or XAnimator. The PC gives only 5 pictures per second, or the main monitor has 60 Hz and the bar is on one with 240 Hz.
- **What happens:** Under heavy load a fade of 200 ms made with an Animator type takes about 0.5 to 0.8 s. With a main monitor of 60 Hz and the bar on one of 240 Hz, TGOS's turning mark, the only part that uses such a type, would turn four times too fast; nothing stays half transparent.
- **Smallest repair:** Use NumberAnimation in Busy.qml and add a unit test that refuses the Animator types in TGOS's QML. Do not set QSG_USE_SIMPLE_ANIMATION_DRIVER for load; it did not help.
- **Test:** UNIT: search TGOS's QML for (Opacity|Scale|Rotation|X|Y|Uniform)Animator. Real PC with a 60 Hz main and a 240 Hz second monitor: time one turn of the mark.
- **Seen in:** The numbers are wrong. Measured in the image's Qt 6.12.1 (ksplashqml, offscreen, software renderer, threaded loop) with an OpacityAnimator of 200 ms: 249 ms at 60 pictures per second; under load, at about 6 to 15 pictures per second, 781, 543 and 767 ms, not 2.4 s. Log: 'animation driver switched to timer mode': Qt changes to real time after the third slow picture (qtdeclarative v6.12.1 qsgcontext.cpp, QSGDefaultAnimationDriver::advance). QSG_USE_SIMPLE_ANIMATION_DRIVER=1 was no better under load (995, 596, 1399 ms). NumberAnimation uses the same kind of driver when a program has one window. Read, not run: on a second monitor that is faster than the main one an Animator does run too fast; no check covers that. The branch now has one Animator, the turning mark: org/tgos/look/Busy.qml:11.

### UI-67 An opening effect of TGOS's own would run together with KDE's 'scale' unless it takes the window or 'scale' is switched off

low, rare, read in the code, about a part that is being built

- **When:** TGOS ships a KWin effect for opening and closing windows that is on by default, and leaves KDE's 'scale' as it is. Or the player had chosen another one, such as 'glide'.
- **What happens:** If TGOS ships such an effect that is on by default and only copies the pattern of 'scale', KWin loads both and their size and opacity multiply; with 'glide' chosen earlier, glide and TGOS's effect run together. Nothing of this exists yet, and an effect that grabs the window makes KDE's scale and glide step back by themselves.
- **Smallest repair:** Let the effect call effect.grab for WindowAddedGrabRole and WindowClosedGrabRole, and ship scaleEnabled=false in the look's kwinrc defaults. Where the person's own kwinrc has another effect of the group switched on, leave TGOS's off.
- **Test:** UNIT: read the metadata and kwinrc defaults of the finished image and fail when two effects of one X-KWin-Exclusive-Category are on. VM with a graphics card that KWin can draw with: glideEnabled=true from before the update, then loadedEffects.
- **Seen in:** No branch has a KWin effect of TGOS's own (git ls-tree of the 14 newest remote branches: nothing below kwin/effects). kwin 6.8.4 src/effect/effectloader.cpp:53-71 loads an effect by its <name>Enabled key or its default and knows no category; usr/share/kwin/effects/scale/metadata.json has EnabledByDefault true and the category toplevel-open-close-animation. But KWin does have a way to keep two effects apart, against the claim: scale's main.js returns when effect.isGrabbed(window, Effect.WindowAddedGrabRole) and cancels its own animation in slotWindowDataChanged, glide.cpp:200, 218 and 244 does the same, and a script can take the window with effect.grab (src/scripting/scriptedeffect.cpp:590). Not run: kwin_wayland --virtual has no compositing here ('Found no render device'), so no effect is loaded.

### UI-68 A spring or a movement with a speed would ignore 'animations off'; the look has none today, and the test would not notice one

low, rare, shown by a run, about a part that is being built

- **When:** AnimationDurationFactor=0, and a part uses SpringAnimation, SmoothedAnimation with a speed, or a fixed number of milliseconds.
- **What happens:** Qt's springs and movements with a speed do not follow Plasma's animation setting and run on for 0.5 to 1 s with the factor 0. TGOS's look uses neither, so all its movements stop today; only a later change could bring this in unnoticed.
- **Smallest repair:** Extend the existing test to SpringAnimation, SmoothedAnimation and 'velocity:' in all .qml files of packaging/look, the loading picture included.
- **Test:** UNIT: the wider search in tests/test_look.py; it fails when a SpringAnimation without the 'enabled' guard is put into a copy.
- **Seen in:** Ran a test part in the image's plasmawindowed with AnimationDurationFactor=0: 'Number longDuration 17 ms', 'Smoothed velocity 400 545 ms', 'Number fixed 700 705 ms', 'Spring 3/0.2 994 ms'; with 'enabled: Kirigami.Units.longDuration > 1' on the Behavior the end was reached after 1 ms. But a search of every .qml file in packaging/look of 88e5165c finds no SpringAnimation, SmoothedAnimation or velocity. All movements use Kirigami.Units; Skeleton.qml, Busy.qml and Splash.qml have fixed numbers and stop or take 0 ms when longDuration is 1. The test (tests/test_look.py, test_the_bars_files_name_only_what_is_there) now covers the menu, the status panel and org/tgos/look for 'duration: <number>', but not springs, speeds or the loading picture.

### UI-69 A KWin effect that holds a value for good, or a see-through full-screen window left behind, would take a game's direct way to the screen

low, rare, read in the code, about a part that is being built

- **When:** A panel's closing animation runs in a full-screen see-through window that stays at opacity 0, or a KWin effect of TGOS holds a value with set() for good. Then a game fills the screen.
- **What happens:** If a later step adds a KWin effect that uses set() without cancel(), or a full-screen helper window that stays open, KWin copies every picture of a full-screen game instead of handing it straight to the monitor. Today's look adds no effect and leaves no window behind.
- **Smallest repair:** Keep a test that the look ships no KWin effect and no window of its own. If one is added, it must end with cancel() or visible=false on a timer.
- **Test:** UNIT with the image's own KWin and KWIN_EFFECTS_FORCE_ANIMATIONS=1: open and close each panel 50 times, then activeEffects is empty and only the desktop and the bar are left. Real PC: direct scanout in KWin's debug console before and after.
- **Seen in:** KWin 6.8.4 source: effect.cpp:535 blocksDirectScanout() returns true by default; effecthandler.cpp:1325-1330 any active effect counts; animationeffect.cpp:86-89 active while its list is not empty; workspacescene.cpp:417 then draws everything itself. Ran a small scripted effect with set() on the image's KWin: 5 s later activeEffects was still ['hold']. Corrected: a window whose opacity in KWin is exactly 0 is skipped (findOverlayCandidates, 'item->opacity() == 0.0'); only a see-through surface that the program itself draws at opacity 0 stands in the way. The pushed look has neither: no KWin effect and no window of its own (no file under kwin, no Window or Dialog in its QML). Run with animations forced on, 25 quick openings and closings of the menu and of a panel in the bar: 'activeEffects: []' and only the desktop and the bar left. The loss in a game was not measured, and no program filled the screen in these runs.

### UI-73 Pictures of the games are blurred after the bar moves to a screen with a larger scale

low, rare, shown by a run, about a part that is being built

- **When:** Scale 125, 150 or 175 percent, or the bar moves to a screen with another scale. QML uses Screen.devicePixelRatio.
- **What happens:** Game.qml loads a picture at card width times Screen.devicePixelRatio, which stays at the old screen's value after a move, so on a 200 percent screen the picture has half the pixels it needs. At 125 and 150 percent alone the value is too large, so the picture is only loaded bigger than necessary; the vanishing line does not exist in this code.
- **Smallest repair:** Use the window's own value in Game.qml:51 (Window.window.devicePixelRatio, with 1 while there is no window), and let a test in tests/test_look.py refuse Screen.devicePixelRatio in TGOS's QML.
- **Test:** UNIT: search the QML for Screen.devicePixelRatio. Sandbox or VM with two screens at 100 and 200 percent: move the bar and print the picture's sourceSize.
- **Seen in:** Printed both values from the pushed bar and menu in the image's Plasma. Scale 1.25: Screen.devicePixelRatio 2, window 1.25; scale 1.5: 2 and 1.5. Bar moved from a screen at 1 to one at 2: Screen.devicePixelRatio stays 1, window 2, in the bar and in the open menu. Used in one place of the branch: org.kde.plasma.kickoff/contents/ui/Game.qml:51, sourceSize for a game's picture. No line of the look uses 1 / devicePixelRatio (git grep).

### UI-88 If the mark look-1 is lost, one kind of own bar (a single one at the bottom without spacers) gets TGOS's spacers back

low, rare, shown by a run, about a part that is being built

- **When:** ~/.config/plasmashellrc or ~/.config/tgos/look-1 is lost (a reset, a cleaning tool, a partly restored backup) after the person arranged the bar anew.
- **What happens:** The step that changes old accounts runs again and puts the spacers back into a single bottom bar without them, takes 'show desktop' out, and overwrites the first backup. Every other arrangement, and TGOS's own bar, stays as it is.
- **Smallest repair:** In main(), change the bar only when plasma-org.kde.plasma.desktop-appletsrc.before-tgos-look does not exist, and never overwrite that backup.
- **Test:** UNIT in tests/test_look.py: a changed account without spacers and with a .before-tgos-look beside it, the mark deleted; the step leaves both files and the backup as they are.
- **Seen in:** Ran look-for-this-account of 88e5165c on made-up accounts with the marks and plasmashellrc gone. TGOS's bar as it is: changed=False. Two panels: changed=False. One bottom bar from which the person took the two spacers: changed=True, both spacers are back, 'first backup kept: False'. One bottom bar without spacers, with an added bin and 'show desktop': the bin stays, the spacers come back, 'show desktop' is taken out, and .before-tgos-look is overwritten. A chosen height of 60 stays when plasmashellrc is still there. The branch has no Plasma update script; scriptengine.cpp:284-303 keeps that list in plasmashellrc, as claimed.

### UI-92 The dark-mode button holds every window that is not full screen still for about 0.8 seconds

low, rare, read in the code, 0.1.10 has it

- **When:** The player presses 'Dark' while a game runs in a window or borderless, or a video plays on the second screen. The button uses KDE's way to apply a look.
- **What happens:** KWin shows a still picture of each window for 0.8 seconds and then fades to the live one in 0.4 seconds; the game or video goes on behind it, and full-screen games are left out. KDE's own dark-mode button and System Settings do the same.
- **Smallest repair:** Accept it and write it down, or let the panel's button apply the look without the blend while a game runs, as KDE's evening switch does.
- **Test:** VM with OpenGL or real hardware: a clock with milliseconds in a window, press the button, record the screen and measure how long the clock stands still; repeat in full screen.
- **Seen in:** The chain is complete in source: the pushed Panel.qml sets Brightness.DarkModeControl.darkMode; powerdevil v6.8.4 applets/brightness/plugin/darkmodecontrol.cpp starts 'plasma-apply-lookandfeel -a'; plasma-workspace kcms/lookandfeel/tool/lnftool.cpp:99 adds BlendChanges; libklookandfeel/klookandfeelmanager.cpp:399-408 calls BlendChanges.start(800); kwin src/plugins/blendchanges/blendchanges.cpp:44-70 redirects every window that is not full screen and fades for 400 ms; src/effect/offscreeneffect.cpp:365-383 draws only the old picture while the progress is 0. The evening switch leaves it out (lookandfeelautoswitcher.cpp:134). Not run: it needs OpenGL, and this machine has no render device.

### UI-93 A TV that cuts off the picture's edges hides most of the bar and the start button, and no TGOS page names the TV's setting

low, rare, shown by a run, 0.1.10 has it

- **When:** A TV over HDMI with overscan on, 2.5 to 5 percent per side, at 1920x1080 and 100 percent.
- **What happens:** With overscan on in the TV, a cut of 2.5 percent per side hides half of the bar and nearly the whole start button. The start key still opens the menu; KDE's old bar in 0.1.10 lies at the same edge, so this is not new.
- **Smallest repair:** One sentence on the help page: if the edges of the picture are missing on a TV, turn on 'Just scan', 'Screen fit' or '1:1' in the TV's picture settings. A check picture at the first start is more than this needs.
- **Test:** Real hardware: a TV at 1080p over HDMI with overscan on. Until then the cut pictures, made as here.
- **Seen in:** Took a picture of the pushed look at 1920x1080 in the image's Plasma, with the menu open, and cut 2.5 and 5 percent off each side. At 2.5 percent the lower half of the bar is gone and only a 12 px strip of the start button is left; at 5 percent a line of a few pixels of the bar remains. The open menu's power button stays visible in both, but the button that opens the menu does not. KWin's kwinoutputconfig.json has 'overscan': 0, and kwin v6.8.4 drm_output.cpp:209-210 offers the setting only where the driver has it. No document names overscan (git grep on dev and main). Not seen on a TV.

## Checked, and nothing to do

- UI-20 With a maximized or touching window the floating bar becomes a full-width strip, as Plasma intends (covered): Named on the look's branch (1572832c): packaging/look/README.md:50 'When a window is maximized or touches the bar, Plasma moves the bar to the edge and makes it opaque', and lab/edge-cases.py:7305 takes the picture look-06-maximized. Run with that commit at 1920x1080: the bar's window stays at 0,1012,1920x68; the maximized Konsole is 0,0,1920x1028 and ends exactly where the attached bar begins, so
- UI-48 The design picture of the lock screen lacks Caps Lock, layout, on-screen keyboard and 'Switch user'; the lock screen that is built still has them (handled): The pushed branch changes only the picture behind the lock screen (packaging/look/install.sh:73 writes kscreenlockerrc) and keeps KDE's lock screen. Ran 'kscreenlocker_greet --testing' of the image with the branch's look and the layouts de,us, and read its parts through the accessibility interface: button 'Virtual Keyboard' (showing), button 'German', 'Switch layout' (showing), button 'Switch User
- UI-11 A program started from a Loader that empties when the status panel closes would be killed; the pushed panel has no such place (handled): Ran three test widgets in the image's own plasmashell: a 2 s program, panel closed after 0.3 s. DataSource in the full representation: 'full finished', 'TT answer full 0', and 'full representation destroyed' only when plasmashell ended. DataSource in the root: 'root finished', 'TT answer root 0'. DataSource in a Loader with active: root.expanded: 'loader started', 'TT loader item destroyed', never
- UI-15 Rule for the builders: a window of TGOS's own with 'keyboard on demand' would take the keys from a running game (handled): The fact about KWin is right. Ran the image's KWin 6.8.4 with a small Wayland client: 'layer_top_ondemand active=python3.15/' and 'glxgears layer=2 full=true'; with keyboard mode none 'active=/glxgears', layer=5; in the layer overlay without keys the bar is in layer 9 above the game (layershell_v1.cpp:244-247, layershellv1window.cpp:314-328). TGOS has no such window: 'layershell' appears nowhere i
- UI-39 A bar without KDE's system tray would show no message of any program, but TGOS's bar keeps the tray and tests hold it there (handled): The mechanism is real. Ran the pushed layout: 'owner=true', notify-send rc=0 in 0.2 s. Tray removed, same session: owner=true. After the next start of plasmashell: 'owner=false', 'notify-send rc=124 after 12 s', no window. But the look does not do this: its layout adds org.kde.plasma.systemtray (org.kde.plasma.desktop-layout.js), tests/test_look.py pins the row with systemtray for new and old acco
- UI-41 An endless animation without a guard would flicker with animations switched off; every loop pushed so far has the guard (handled): Ran in the image's Plasma with AnimationDurationFactor=0: 'units long 1 verylong 2 short 0 | unguarded changes 320 jumps>0.3 320 | Skeleton 0 | Busy 0' in each 2 s. With normal speed: 'unguarded changes 130 jumps>0.3 0 | Skeleton 123'. The branch at 88e5165c has two loops, usr/lib64/qt6/qml/org/tgos/look/Skeleton.qml and Busy.qml, both with 'visible && Kirigami.Units.longDuration > 1'. Vapor's spl
- UI-49 On a white lock screen picture the clock stays readable, because TGOS keeps KDE's lock screen with its shadow and darkening (handled): The pushed look ships no lock screen of its own; it sets only TGOS's dark picture (packaging/look/install.sh, kscreenlockerrc; plasmalogin.conf.d/50-tgos-look.conf for the login). Ran the image's kscreenlocker_greet --testing with OpenGL, the look installed and a plain white picture. At rest the clock and the date stand in a dark shadow and can be read (LockScreenUi.qml DropShadow, 'visible: ... c
- UI-50 A lock screen of TGOS's own with fixed places would lose the password field on low screens; KDE's, which the look keeps, does not (handled): The look has no lock screen of its own: it only sets the picture (packaging/look/install.sh:73, kscreenlockerrc) and keeps KDE's LockScreenUi.qml. Ran the base's kscreenlocker_greet --testing with the look at 640x360 with 10 and 20 pt and at 960x540 with 20 pt: picture, name, password field and its button are whole on the screen each time; at 640x360 with 20 pt the 
- UI-79 Start menu and status panel fit on small and strongly scaled screens; no test holds the rule yet (handled): The menu and the status panel both have the rule now: 'Math.min(home, start.room)' (Menu.qml:39) and 'Math.min(Math.max(...), status.room)' (volume Panel.qml:27) with room = Screen.height - 90. Ran both on the image's Plasma with real scaling set by kscreen-doctor. 1280x800 at 150 percent (853x533): menu y=46 h=419, status panel y=132 h=333, bar window from 465. 1920x1080 at 200: menu y=53 h=419.
- UI-81 Without blur the pushed theme draws solid surfaces, so no text lies on text (handled): packaging/look/draw/style.py at 88e5165c: GLASS = {"translucent/": .72, "": 1, "solid/": 1, "opaque/": 1}. We read the shipped files: widgets/panel-background, dialogs/background and widgets/tooltip have opacity 1; translucent/ has 0.72, 0.86 and 0.9. Ran the bar in KWin without 3D: its pixels are (32, 35, 42), exactly the scheme's Window color, so nothing shines through. The menu and the status p
- UI-85 A changed look reaches old accounts; only a new arrangement of the bar needs a step of its own (handled): Ran the real startplasma-wayland with a second version of the look under the same name (other icons, theme and frame). With TGOS's step: 'icons = breeze-dark plasma = breeze-dark border=BorderSize=Normal', for an account on the dark look and for one that had chosen the light one. With the step taken out: 'icons = TGOS-Dark plasma = tgos border=BorderSize=None'. The step is files/etc/xdg/plasma-wor
- UI-90 Names from outside are shown as plain text everywhere, but the test watches only the start menu and not the status panel (handled): Read at 1572832c, status panel included: every Text in the menu, the status panel and the shared parts that shows a name from outside has textFormat: Text.PlainText; the ones without it hold fixed words only (Menu.qml:195, 421 and NetworkPage.qml:135). KDE's tooltip heading, which now shows the network's name (org.kde.plasma.volume/main.qml:32), and its on-screen message, which shows a game's name
- UI-91 An own row of icons would have to report each icon's place to KWin; the pushed bar uses KDE's list, which has this code (handled): desktop-layout.js of the branch adds org.kde.plasma.icontasks; plasma-desktop 6.8.4 taskmanager main.qml:128-139, 279-291 and 339-347 publish the places; squash/contents/code/main.js iconGeometry() falls back to the window's middle when width or height is 0. One open point: in our headless run a KWin script read iconGeometry of Dolphin, Konsole and KWrite as width 0 at the row's left edge, 5 s afte
- UI-43 The height, length and position that a person gave the bar stay (repaired on the branch) (handled): The claim was true for commit ec6067af and is repaired in 88e5165c (December 24, 19:13). Ran both versions of look-for-this-account on a plasmashellrc with thickness=80, floating=0, alignment=1, panelLengthMode=2, panelVisibility=1, maxLength=900. Old: thickness=52, floating=1, alignment=132, panelLengthMode=0. New: every value as before. The new code writes floating, alignment and panelLengthMode
- UI-28 After an update KDE does rebuild its list of programs; only after going back to an older version can the list stay that of the newer one (handled): KDE also watches /etc/xdg/menus (kservice 6.33.0 kbuildsycoca.cpp:253-267, vfolder_menu.cpp:1365; the path stands in the built ksycoca6 file). ostree makes the folders of /etc anew for each version without copying their time (ostree-sysroot-deploy.c:189-216). Tried with the base's own ostree 2026.4: after 'ostree admin deploy', etc/xdg/menus had the time of the deployment and usr/share/application
- UI-40 The bar keeps KDE's tray, so a program that hides on close can be reached (handled): The look keeps KDE's tray: layout script line 24 'bar.addWidget("org.kde.plasma.systemtray")'. Run of 1572832c: the bar holds '...,org.kde.plasma.systemtray,org.kde.plasma.volume,org.kde.plasma.digitalclock', org.kde.StatusNotifierHost-460 has an owner, and the arrow is in the picture. It is guarded: tests/test_look.py:269 and :281-285 compare the bar of an old and of a new account part by part, a
- UI-66 A helper program that hangs no longer blocks the start menu: it is ended after five seconds (handled): True for the branch at ec6067af: with a recent-games that sleeps 600 s, three openings of the menu gave one start of the helper and the placeholders never ended. The newest state (88e5165c, found after a git fetch, which moved only the remote names) calls 'timeout 5 /usr/libexec/tgos/recent-games' and always disconnects (kickoff main.qml). Same run: starts at 19:33:24, 19:33:40 and 19:33:50, 'no l
- UI-76 Placeholders in a closed menu move only for the first seconds after the login (handled): The fact is right: Skeleton.qml runs while shape.visible, which stays true in a closed menu ('steps: 92 item visible: true window visible: false' per 1.5 s). At ec6067af with a helper that hung, a menu that was never opened cost 'processor time in 10 s: 0.08 s, wake-ups 641', against '0.02 s, wake-ups 24' with a helper that answers. In the newest state (88e5165c) the helper is ended after 5 s: the
- UI-80 The Windows key opens the start menu, and a test and a lab case watch it (handled): The line is there (plasmoids/org.kde.plasma.kickoff/metadata.json:15), and two checks guard it. tests/test_look.py:676 'the key with the logo finds the menu by this' fails when the line is emptied (run in a copy: AssertionError). lab/edge-cases.py:7271 presses the real key meta_l on a real start and then checks the games that the open menu shows, which is the run that the claim asks for. Own run o
- UI-83 An account from 0.1.10 gets the whole new look at its first login, also on a screen that is connected later (handled): Made an account with the base of 0.1.10 on two screens (bar 46 high, convergence.jxl twice, Vapor) and logged it in on the branch (88e5165c) with a third screen connected, through the image's own startplasma-wayland. Before: 'bottom | 46 | fill | true | center | kickoff pager icontasks marginsseparator systemtray digitalclock showdesktop'. After: 'bottom | 52 | fill | true | center' with two space
- UI-84 The automatic switch between light and dark keeps TGOS's look, because the two keys are set (handled): packaging/look/install.sh writes DefaultDarkLookAndFeel=org.tgos.dark.desktop and DefaultLightLookAndFeel=org.tgos.light.desktop into /etc/xdg/kdeglobals; tests/test_look.py:201 checks the light key. Ran startplasma-wayland with AutomaticLookAndFeel=true: with the two keys 'LookAndFeelPackage=org.tgos.dark.desktop icons=TGOS-Dark plasma=tgos' in every run; with t
- UI-86 The login screen can take only a picture and a few settings, and the branch already keeps to that (handled): The fact is right. The login program loads qrc:/qt/qml/org/kde/plasma/login/Main.qml (plasma-login-manager 6.8.4 greeter main.cpp), and the qmldir of org.kde.breeze.components says 'prefer :/qt/qml/...'. Run: the base's plasma-login-greeter --test with a changed Clock.qml on the disk (text 'CHANGED') still showed the normal clock '19:30'. The builders do not walk into it: the branch, also at 88e51
- UI-87 The input method button is there for the same 31 languages as in KDE's bar; only a check against a later change of KDE's list is missing (handled): Compared the two lists by program: the 31 languages in base usr/share/plasma/layout-templates/org.kde.plasma.desktop.defaultPanel/contents/layout.js and in the branch's org.kde.plasma.desktop-layout.js:20-22 are the same, in the same order. Ran it: new accounts with ja_JP and ko_KR have kimpanel in the bar (44 px wide), hu_HU, de_DE, en_US and ar_EG do not. An account made by the base in
- UI-89 An account with its own light colors stays readable under TGOS's dark look (handled): Ran one account in a throwaway overlay: first a login on the base with `plasma-apply-colorscheme BreezeLight`, then a login with the pushed look (1572832c). Before: ColorScheme BreezeLight, icons breeze-dark, style Vapor. After: ColorScheme BreezeLight (own file), icons TGOS-Dark, style tgos. So dark icons beside a light scheme are not new: Bazzite's look, which 0.1.10 has, gives the same pair. Pi
- UI-94 A second screen that comes later gets TGOS's picture, because the look has its setup script and its default picture (handled): Ran the pushed look at 1572832c on the image's Plasma. An account that had one screen logs in with two outputs: 'desktop 1 screen 0 ... Image=/usr/share/wallpapers/TGOS/' and 'desktop 24 screen 1 ... Image=/usr/share/wallpapers/TGOS/'. An account from the base's old look (convergence.jxl) that gets the look and a second output: both desktops have TGOS's picture. T
- UI-95 The corners of the screen work with KDE's panel; a bar of TGOS's own would lose them (handled): Ran the branch's look in the image's Plasma with KWin's fake input: a quick click at 1,1078 and at 0,1079 opened the start menu ('org.kde.plasmashell/plasmashell geo=8,544,608,468'), and one at 1918,1078 and at 1919,1079 opened the calendar. A test bar of its own with a gap of 8 px lost the clicks at 1,1078 and 960,1078 to the window behind it ('full BUTTON'), as claimed. The branch keeps KDE's pa
- UI-82 The look leaves KWin's own choice about blur alone, and must keep doing so (handled): A grep for blurEnabled in the branch's packaging/look (88e5165c) finds nothing, and none of the base's files under etc/xdg and kde-settings sets it. The mechanism is as claimed, by reading kwin 6.8.4: src/effect/effectloader.cpp:53-71 (a written key gives Load without CheckDefaultFunction), src/plugins/blur/blur.cpp:411-430 (enabledByDefault is false for a software renderer and for Intel before Sa
