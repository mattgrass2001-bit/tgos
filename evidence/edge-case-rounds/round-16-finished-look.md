# Round 16: the finished look of the desktop (E-945)

### LO-01 When one screen has a larger scale than the one with the game, X11 and Proton games draw many more points than their screen has

high, now and then, shown by a run, 0.1.10 has it

- **When:** Main screen Full HD at 100 %, second screen at 150 % (or 200 %). Start an X11 game (nearly every Windows game through Proton) full screen on the main screen, or plug the scaled screen in while the game runs.
- **What happens:** KWin gives every X11 program the largest scale of all screens: with one Full HD screen at 100 % and the other at 150 %, a full-screen X11 window on the 100 % screen went from 1920x1080 to 2880x1620, both when it was already running and when it was newly started. TGOS says nothing about it; everything went back when both scales were equal again.
- **Smallest repair:** Add a line to the help page, and a note in the dashboard when the scales of the screens differ, naming Display settings > Legacy applications (X11) > 'Scaled by the system', or one scale for all screens. A changed default needs a decision record.
- **Test:** UNIT (container desktop, OUTPUTS=2, KWARGS=--xwayland): set one output to 1.5, then the note must appear; with the setting off, xwininfo of a full-screen X11 window on the other output must say 1920x1080. Real hardware for the loss of frame rate.
- **Seen in:** Own Log of the run (OUTPUTS=2, Xwayland, glxgears -fullscreen on the output that stayed at 'Scale: 1'). 'game at 100/100' gave Width 1920 Height 1080, Xft.dpi 96. 'second at 150, game running' and 'game new' gave Width 2880 Height 1620, Xft.dpi 144, xrandr 2880x1620. 'second at 100 again' gave 1920x1080. Cause: KWin 6.8.4 src/workspace.cpp:668-681. The way out works at once: in the log of the run, XwaylandClientsScale=false ('Scaled by the system') brought the 100 % screen back to 1920x1080; the scaled screen then gets 1280x720, which is less sharp. No record covers it: KI-190 is about one pixel at odd scales and names the same setting. The loss of frame rate was not measured (no graphics card). 'common' is overdrawn: it needs two screens of different scale and the game on the smaller one, for example a laptop at 150 % with a monitor at 100 %.

### LO-02 Title-bar buttons of GTK 3 programs show four tiny signs each while another window is active

medium, common, shown by a run, new since 0.1.10

- **When:** Open a GTK 3 program with its own title bar (Disks, Lutris, Input Remapper, Web Apps). Give the keyboard to any other window, also to a question of the program itself.
- **What happens:** A GTK 3 program with its own title bar (seen with Web Apps) is open and another window has the keyboard: each of its window buttons shows its sign four times. With the pointer on it, the close button is red with a cut-off piece of a large cross when KDE's button pictures are in use; the buttons still work and the active window is right.
- **Smallest repair:** In draw/gtk3.py write 'background-color:' in place of 'background:' in adw-gtk3's two rules for 'button.titlebutton:backdrop' and ':backdrop:hover'. Tried in a copy of the theme: it settles both states.
- **Test:** UNIT in tests/test_look_other_apps.py: no rule for titlebutton:backdrop in the written gtk.css uses the shorthand 'background:'. Also a kit picture of a GTK 3 header bar behind another window, with and without the pointer on the close button.
- **Seen in:** packaging/look/draw/adw-gtk3.css:2757-2764 ('background: alpha(...)' in the two ':backdrop:not(.appmenu)' rules) counts more than packaging/look/draw/gtk3.css:18-28. Run rf3-02 (the picture apps2.png, kded6 running, KDE's window_decorations.css present): the real program webapp-manager ('Web Apps') behind Text Editor shows four lines, four squares and four crosses in its three buttons. Run rf3-D: asis-behind.png shows the same with a GTK 3 test window; asis-hover.png shows a red close button with a large cross that is cut off at the corner. In a copy of the theme with 'background-color:' in these two rules, fixed-behind.png and fixed-hover.png are right. v0.1.10 has no packaging/look (git ls-tree v0.1.10).

### LO-05 The chosen file or line is almost invisible while the list lacks the keyboard

medium, common, shown by a run, new since 0.1.10

- **When:** Choose a file or a line, then click elsewhere in the window or bring another window to the front (Files, Archives, settings lists).
- **What happens:** With the keyboard in another field of the window, or with another window in front, the chosen file or row is drawn with 22 % of the already pale Inactive highlight: 1.09:1 in light, 1.05:1 in dark. Behind another window KDE's own Files is almost as pale (1.11:1), so the new loss is in the active window and in lists such as Archives; the status line of Files still names the file, and the color comes back with the keyboard.
- **Smallest repair:** In drawPanelItemViewItemPrimitive take QPalette::Active for the highlight in every enabled state, with a slightly lower share without the keyboard (for example 0.16 in place of 0.22), and hold a lowest contrast in a test.
- **Test:** UNIT: in the kit with NOSHELL=1, `dolphin --select FILE`, then Ctrl+I, then a second window in front; read the pixel of the ground beside the file's picture in light and dark, at least 1.2:1.
- **Seen in:** Runs a run (light), h-rlobH (dark), h-rlobI (Archives), against KDE's base in h-rlobAk and h-rlobIk; colors read from the pictures. Files, light: with the keyboard 207,222,243 on white = 1.36:1; filter field has the keyboard 242,245,252 = 1.09:1; another window in front 1.09:1. Dark: 28,45,70 on 26,28,33 = 1.23:1, without the keyboard 25,33,46 = 1.05:1. Archives, light: 1.36:1 and 1.09:1. KDE's base: Files 1.33:1 with the filter field focused, but only 1.11:1 behind another window; Archives 1.37:1 behind another window. Cause: packaging/look/build/style/patches/0001-tgos.patch:2904 (22 % of Highlight from colorGroup, which is Inactive).

### LO-03 On a screen 720 points high (1920x1080 at 150 %), the settings window of Files is squeezed until one choice and two buttons lie behind the path field

medium, now and then, shown by a run, new since 0.1.10

- **When:** Screen 1920x1080 at 150 % (720 points high) or 175 % (617), a small laptop, or large letters. Open Files > Properties (Alt+Enter), Files > Configure, or Terminal > Configure.
- **What happens:** With TGOS's style Files > Configure needs 683 points and KWin gives it 628, so the second choice of 'Show on startup' is cut and the buttons 'Use Current Location' and 'Use Default Location' lie behind the path field; with KDE's style it needs 603 and fits. Properties at 150 % is only pressed together without overlap (669 needed, 628 given), and at 175 % words and controls overlap with KDE's style too, only less.
- **Smallest repair:** In pageWindow() of the style put a page of a KPageDialog that is higher than the free height of the screen into a scroll area, or use KDE's margins and spacing (10, 6, 6) when less than about 750 points are free. The first page of Files > Configure is the one that matters at 150 %.
- **Test:** UNIT: open Files > Configure and Properties in the container at 1280x720 and fail when the window is lower than its minimumSizeHint; one picture.
- **Seen in:** Runs refC-03b (1280x720) and refC-03c (1097x617), sizes read inside the programs, Log of the run. TGOS: 'DolphinSettingsDialog size 853x628 smallest 923x683', 'KPropertiesDialog size 565x628 smallest 565x669', Terminal Configure 699. Breeze: 603, 592, 667. files-TGOS.png shows the covered choice at 150 %, files-Breeze.png does not. In refC-03c Breeze also gets 525 of 603, with the choice covered and the folder picture over 'Type:'. Cause: packaging/look/build/style/patches/0001-tgos.patch:1482-1489 (height 32, margins 16, spacing 8).

### LO-09 Messages that arrive while the notification list is open are drawn over each other

medium, now and then, shown by a run, new since 0.1.10

- **When:** Open the clock's panel. A program sends two notices 0.15 to 0.3 seconds apart.
- **What happens:** The clock's panel is open and a program sends two or more messages up to at least 1.5 seconds apart. The second line from the top stays too high: with longer texts or buttons its title cannot be read and the first message's buttons cover its text, until another change moves it or the panel is closed; with one-line texts only the gap is missing.
- **Smallest repair:** Take the 'displaced' transition out of List.qml (tried, settles it), or give a line its final height before it is inserted. forceLayout() after the change does not help (tried).
- **Test:** UNIT or kit: panel open, two notices with a text of three lines and two buttons, 0.3 s and 1.5 s apart, also with a list that already fills the screen; after 3 s each line's y is at least the y plus the height of the line above.
- **Seen in:** packaging/look/files/usr/lib64/qt6/qml/org/tgos/notices/List.qml:74-77 and :91. Runs rf3-D (q0.15, q0.3, q0.6, r, r5) and rf3-G (q2, r, s): with texts of three lines the second line of the list stands at the height of an empty card (52 points), so its time and title lie under the text of the first, and the first one's buttons lie on its text; still so 8 s later (r5.png). It also happens with 1.5 s between the messages (rf3-G/s.png). With one-line texts the lines only touched and stayed readable (rf3-09b/f1.png), or were right. Tried repairs: a timer with forceLayout() (rf3-F) and leaving out only the y motion (rf3-F2) still overlap; without the whole 'displaced' transition all four pictures are right (rf3-J).

### LO-10 Paused music shows 0:00 after another player came and went, and the next arrow key jumps almost to the start

medium, now and then, shown by a run, new since 0.1.10

- **When:** Music is paused. A video in the browser starts and ends, or the player is chosen again, or the paused player corrects the length of its track (3:20 to 4:20, or 200 to 201 seconds). Then press the right arrow key or drag.
- **What happens:** Music is paused at 1:00 and a video starts and ends: the media panel then shows 0:00 / -3:20, and the right arrow key sends second 5 instead of 65. A corrected length does the same, and it stays wrong after the panel is opened again; pressing Play alone goes on at the right place.
- **Smallest repair:** In Position.qml let onLengthChanged and onPlayerChanged set now = held(told) after asking, and use 0 only when the track id has changed.
- **Test:** UNIT: two paused stand-in players, let the second come and go, then change the length; the panel shows the true time and the right arrow sends the true time plus 5 s.
- **Seen in:** Run refC-10b with two stand-in players: 4-b-gone.png shows 0:00 / -3:20 at a true 60 s, then a.log 'CALL SetPosition (/lab/1, 5000000)'. After the length went from 200 to 201 s, 6-length.png and 7-again.png show 0:00 / -3:21 at a true 0:05. Cause: Position.qml:25 sets now = 0 and asks, and :24 onToldChanged does not run because the answer is the same number. KDE's player of the base (0.1.10), run refC-10k: right after another player came and went (1:00), 0:00 only after a changed length.

### LO-11 Enter in the start menu waits without a limit for the slowest search helper when the result was found by a key word

medium, now and then, shown by a run, new since 0.1.10

- **When:** Type a word that finds a program by its key words or description ('browser' finds Firefox) and press Enter while one search helper is slow, for example the store's (over D-Bus).
- **What happens:** The typed word finds a program by its key words or description, so its name does not contain the word, and one helper such as the store's has not answered. The program is marked, Enter does nothing however often it is pressed, and the program starts by itself when the helper answers or D-Bus gives up (47 s in the run); KDE's menu in 0.1.10 opened it within 0.9 s.
- **Smallest repair:** Do as KDE's menu does: after Enter open the marked result at the latest 750 ms later, and at once at a second Enter.
- **Test:** UNIT with the base's Plasma: a stand-in that owns both D-Bus names and never answers, plus a .desktop file with a key word; Enter must start it within 1 s. VM: the first search after a login with the real store, to learn its usual time.
- **Seen in:** Menu.qml:113-131 and 136-137 (openFound opens only when `fits || !searching`; there is no time limit, and a second Enter runs the same test). Run r8-11m on the look with a stand-in that owns io.github.kolunmi.Bazaar and .SearchProvider and never answers, and a .desktop file with Keywords=zebra: 'Enter at 1798507706.69, started at 1798507754.34', which is 47.6 s after the first of two presses; the picture one-enter1.png shows 'Lab Viewer' marked and nothing opened. Without the stand-in (r8-11n) it started 0.12 s after Enter. KDE's own menu on the plain base, which 0.1.10 has, with the same stand-in (r8-11b): 'Enter at 1798509064.41, started at 1798509065.27', so 0.86 s; its KickoffListView.qml has launchMatchTimer with 750 ms and opens at once at a second Enter. UI-19 is another cause. The base starts the real store's helper by D-Bus at the first question (io.github.kolunmi.Bazaar.SearchProvider.service, bazaar-daemon --no-window). How long that takes was not measured.

### LO-12 A game that quits at once cannot be started again from the start menu for 20 seconds, and the screen says that it starts

medium, now and then, shown by a run, new since 0.1.10

- **When:** Press a game under 'Keep playing' in the start menu. It crashes, is closed, or its question is canceled. Press it again within 20 seconds.
- **What happens:** The start menu drops every press on the same game within 20 seconds after the first one, also when the game or its launcher has already ended, but still shows 'Starting ...'. After the 20 seconds the next press works; the program's own button and the launcher are not affected.
- **Smallest repair:** Shorten the block to a few seconds. For a dropped press, return before the message, or say that the game was already sent.
- **Test:** UNIT: in the kit, a stand-in for /usr/libexec/tgos/recent-games with an 'app:' entry whose program writes a line and ends; two presses 10 s apart, two lines.
- **Seen in:** a run with a stand-in for recent-games that names one 'app:' entry whose program ends at once. Presses at 8301.281, 8310.388 (9 s later) and 8326.698 (25 s later); starts.txt has only 'start 8301.956' and 'start 8327.248'. after1.png shows 'Starting Crashy Game' for the second press, which started nothing. packaging/look/files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff/contents/ui/main.qml:83 (20000 ms), 86-89 (message), 90-92 (return after the message).

### LO-15 At a shared edge, the last 8 points of the left window belong to the neighbor that was used last

medium, now and then, shown by a run, 0.1.10 has it

- **State:** repaired for 0.9 (E-1018), not merged yet
- **When:** Two windows side by side with the right one used last; or a maximized window on the left screen and a window tiled left on the right screen, used last. Press within the last 8 points of the left window's right edge.
- **What happens:** The invisible edge for resizing reaches 8 points over the neighbor when that one was used last. A press there does nothing to the left window (also on its close button in the corner of the screen, when the window on the next screen touches that edge and is not maximized), and a drag moves the dividing line.
- **Smallest repair:** In Frame::recalculate(), use no outside reach on sides named in adjacentScreenEdges(), and about 3 points between two tiled windows; the dividing line can still be taken from inside.
- **Test:** UNIT with OUTPUTS=2: Right tiled at the shared edge and used last, a press at (1916,12) closes the maximized left window. With one screen: presses at 953 and 957 activate the left half.
- **Seen in:** Own runs. Log of the run: presses at x=940 and 950 gave active=Left, at 953 and 957 active=Right; a drag from 955 to 800 changed Left from 960 to 800 wide. Log of the run (two screens, Left maximized, Right tiled at the shared edge and used last): the press at 1916,12 left the window open, the press at 1908,12 closed it; a drag from 1914 to 1700 moved Right from 1920 to 1706. With both windows maximized the press at 1916,12 closed the left one. Cause: packaging/look/build/frame/frame.cpp, recalculate(), setResizeOnlyBorders without adjacentScreenEdges(). KDE's own frame does the same and reaches further: a run (without TGOS's frame) gave active=Right at x=950 too. So 0.1.10, which has KDE's frame, has it as well (0.1.10 itself was not run).

### LO-16 An older account that once tried other icons or colors and went back gets half the look after the update

medium, now and then, shown by a run, new since 0.1.10

- **When:** In 0.1.10, try another icon set, color scheme, Plasma style, program style or window frame, and choose the usual one again. Update and sign in. (Simulated with KDE's own tools.)
- **What happens:** In 0.1.10 a person tried other colors, icons or a Plasma style and chose the usual ones again, so KDE keeps the usual names (Vapor, breeze-dark) as the person's own choice. After the update Settings names TGOS dark, and these parts stay Vapor's or Breeze's beside TGOS's bar and picture.
- **Smallest repair:** In the step that runs once, for an account whose look is TGOS's, remove own entries that equal what the old Vapor look named (ColorScheme with its copied color groups, Icons Theme, widgetStyle, plasmarc name, window frame), keep a copy and log it. Leave every other value.
- **Test:** UNIT: a home with these entries and without the mark look-2; afterward they are gone, the copy is there, and Theme=Papirus stays.
- **Seen in:** Run without a desktop: a new account of the plain base signed in with startplasma-wayland, then plasma-apply-colorscheme BreezeDark and back to Vapor, plasma-apply-desktoptheme breeze-dark and back to Vapor, plasma-changeicons oxygen and back to breeze-dark. KDE then has ColorScheme=Vapor and Theme=breeze-dark in ~/.config/kdeglobals and name=Vapor in plasmarc. After startplasma-wayland on the root with the look: LookAndFeelPackage -> org.tgos.dark.desktop, but ColorScheme -> Vapor, Icons Theme -> breeze-dark, plasma theme -> Vapor. An account without these entries got TGOSDark, TGOS-Dark, tgos. look-for-this-account:258-299 reads kdeglobals only for the look, the font and the pair of looks; tgos-look.sh:41-81 cleans only kdedefaults/kwinrc. No branch in the repository changes that. Not run: the settings pages themselves, and the entries for program style and window frame.

### LO-17 The Do Not Disturb switch says off while a program holds notices back, and one press turns notices off for a year

medium, now and then, shown by a run, new since 0.1.10

- **When:** A program (recorder, presentation, call) inhibits notices. Open the status panel.
- **What happens:** While a program holds notices back, the clock shows the crossed bell, the switch in the status panel stands at off, and nothing names the program. One press sets Do Not Disturb for a year and it stays after the program has ended; a second press ends both.
- **Smallest repair:** Let quiet.on follow Notices.Server.inhibited, let a press while it is on call set(false), and write the program's name and reason (notificationInhibitionApplication and its reason) as the value of the line.
- **Test:** UNIT: call Inhibit of org.freedesktop.Notifications, compare the switch with the bell, press once: Inhibited is false and Until is empty.
- **Seen in:** Run refC-17: 'Inhibited=b true', 2-panel.png shows the crossed bell beside a switch at off. Run refC-all, case.log: 'pressed once: Inhibited=b true until=2027,12,29', 'pressed twice: Inhibited=b false until=', 'program gone after one press: Inhibited=b true until=2027,12,29'. volume/contents/ui/main.qml:206 looks only at notificationsInhibitedUntil. KDE's own switch in the base follows Globals.inhibited and names the program (FullRepresentation.qml:84 and 212-249), so 0.1.10 does not have it. Read, not run: the same service value also covers full-screen programs and mirrored screens, which a second screen could show.

### LO-23 With a few light color schemes from the store, the clock, name and password field of the lock page are hardly readable

medium, rare, shown by a run, 0.1.10 has it

- **When:** Choose a color scheme whose Colors:Complementary is light (MateriaLight with 242/68, WhiteSurAlt), keep TGOS's lock picture, and lock.
- **What happens:** A person uses a color scheme whose 'Complementary' colors are light, such as MateriaLight or WhiteSurAlt, with TGOS's dark lock picture. The lock page writes dark gray on dark blue; typing the password still works. KDE's page in 0.1.10 has the same fault for clock and date, but its password field is light.
- **Smallest repair:** Use fixed light letters and a fixed dark veil on the lock, sign-in and restart pages, or fall back to them when the scheme's Complementary background is light.
- **Test:** UNIT: the lock page with Complementary 242/68; clock, name and placeholder have at least 4.5:1 against the picture.
- **Seen in:** packaging/look/files/usr/lib64/qt6/qml/org/tgos/signin/Front.qml:49-50, Veil.qml:10. MateriaLight.colors and WhiteSurAlt.colors from their projects have Colors:Complementary 242/68 and 255/54. Run rf3-C, lock-MateriaLight.png against lock-own.png: clock 68,68,68 on 20,27,39, which is 1.77:1; date, name, 'Password' and the arrow are as dark, while the field's edge and the red error text can be seen. Plain base (rf3-E/lock-MateriaLight.png): KDE's own page has the same dark clock and date, but a light password field. WhiteSur (51/239) and Arc (no such colors) are not affected.

### LO-24 After going back a version, icons, Plasma style or program style of TGOS that somebody chose by hand leave the bar without its signs

medium, rare, shown by a run, new since 0.1.10

- **When:** In System Settings, press Defaults and Apply on Icons, Plasma Style or Application Style after another value was there, or choose TGOS's entry again. Then start 0.1.10.
- **What happens:** Somebody had other icons for a while and then took TGOS's again, or pressed Defaults and Apply, so TGOS's names stand in the account's own files. In 0.1.10 the signs for sound, network and the arrow, the settings icon in the bar and many signs in Files are then empty, until icons are chosen again.
- **Smallest repair:** In look-is-gone.sh also delete Theme=TGOS* in kdeglobals, name=tgos in plasmarc and widgetStyle=TGOS when the named folder or plug-in is missing, and copy the script into every account that names any of them.
- **Test:** UNIT: run look-is-gone.sh on the base with such a home; the three entries are gone; one picture of the bar.
- **Seen in:** Run refC-fin: in kcm_icons after Defaults and Apply kdeglobals holds '[Icons] Theme=TGOS-Dark'. Run refC-24m on the plain base after look-is-gone.sh and with the base's default look copied: 'kf.iconthemes: Icon theme "TGOS-Dark" not found.', back.png has no sign beside the clock. The control refC-24k, the same account without the three entries, shows them all (ctl.png). look-is-gone.sh:6-15 removes only the name of the look, the window frame, the picture and the GTK 4 colors. LK-04 covers only the name of the look.

### LO-28 Text being edited in the clipboard cannot be saved anymore after 20 new copies

medium, rare, shown by a run, new since 0.1.10

- **When:** Edit an entry of the clipboard and leave it unsaved. Copy about 20 things. Come back and save.
- **What happens:** When the edited entry has left the list of 20, the page still shows the typed text, but Save is gray and Enter goes back to the list without saving it. Until then the text can still be marked and copied by hand.
- **Smallest repair:** Keep the uuid instead of the model object in Change.qml, and let 'unsaved' depend only on the text. In Board.exchange() put the text on the clipboard as a new entry when the old one is gone.
- **Test:** UNIT with the kit: edit an entry, close the list, copy 25 texts, open it again, press Enter; wl-paste gives the edited text.
- **Seen in:** a run. Entry 'a long note' edited to 'a long noteabc', list closed and opened again: the text is there and Save is blue (a3-back-0-copies.png). After 25 copies the page shows the same text with Save gray (a4-back-25-copies.png), and after Enter 'on the clipboard: another 25'. It is the same while the page stays open (a run: m2-open-entry-gone.png, then m3-after-enter.png shows the list and 'on the clipboard: more 25'). Cause: Change.qml keeps the row's model object in 'entry'. It becomes null when the row leaves the list of 20, so 'unsaved' is false and save() calls leave(). Board.qml's exchange() also does nothing when the old entry is gone.

### LO-06 In the light look, the selected part of a name that is being renamed in Files is dark text on strong blue

low, common, shown by a run, new since 0.1.10

- **When:** Light look. Press F2 in Files, or open Properties, where the name starts selected.
- **What happens:** F2 in Files selects the name and draws it in the ordinary dark text color on the blue of a selection, 3.3:1 instead of 5.4:1 with white. It can still be read, but badly; the dark look is fine at 4.8:1.
- **Smallest repair:** Keep the changed HighlightedText for the drawing of rows only (in the style's item drawing or the view's own palette) and give QLineEdit and QTextEdit inside such a view the normal selection color again.
- **Test:** UNIT: a QLineEdit and a KTextEdit as children of a QListView and of Dolphin's container; HighlightedText against Highlight at least 4.5:1 in light and dark. Picture of F2 in Files in the light look.
- **Seen in:** Ran Files (dolphin) in the light look, selected a file with a click and pressed F2 (run refa2light, ren.png): the selected part of the name is (21,24,30) on (36,104,200) = 3.29:1; white there would be 5.40:1. The dark look measures 4.81:1 (run refa2dark). Cause: Adapt::colors() in packaging/look/build/style/patches/0001-tgos.patch:4160-4178 sets HighlightedText to Text for QAbstractItemView and KItemListContainer. The part about Properties is wrong: with Alt+Enter the name field opens without a selection (runs refa1 and refa2light, prop.png). The checks in lists (:726) and other accent colors were not run.

### LO-07 In the light look, minimize, maximize and close are pale gray signs in GTK 3 programs with their own title bar, and checks are gray

low, common, shown by a run, new since 0.1.10

- **When:** Light look, a GTK 3 program with its own title bar, in an account whose own ~/.config/gtk-3.0/settings.ini names no theme (TGOS names it only in /etc/xdg). For the checks: any checked GTK 3 box.
- **What happens:** In the light look the three signs have the fixed color 190,190,190 on 243,245,248 (1.7:1), also in the front window, because GTK 3 recolors only files whose name ends in '-symbolic.svg'. This is a fault of looks only; checks and radio dots are gray on blue as well.
- **Smallest repair:** Write the pictures as '<name>-symbolic.svg' in draw/gtk3.py and point gtk3.css and line 81 at them. That alone repaired signs, checks and dots in the run, so a gtk-theme-name in new accounts is not needed for it.
- **Test:** UNIT: every url inside -gtk-recolor() in the written gtk.css ends in '-symbolic.svg' and the file exists. Also a picture of a GTK 3 HeaderBar window in light, in an account without gtk-theme-name (the kit without GTK3=1): the signs have at least 4.5:1.
- **Seen in:** a run (light look, new account, kded6 with its module gtkconfig loaded). KDE wrote ~/.config/gtk-3.0/settings.ini without gtk-theme-name, and gsettings said 'Breeze', so a new account is in this state by itself. Picture front.png, measured in the window's own title bar: 'ground (243, 245, 248) strongest (190, 190, 190) 1.7'. The same theme with the files copied to '<name>-symbolic.svg' and the urls changed (repaired.png): 'strongest (21, 24, 29) 16.29', and the check and the radio dot were white. With gtk-theme-name=Breeze in the own file (named.png) the window buttons were dark, but the check stayed gray. Cause: packaging/look/draw/gtk3.py:81 renames adw-gtk3's check-symbolic.svg to check.svg, main() writes the files with fill #bebebe, and draw/gtk3.css:23-26 points at window-*.svg. The default look is dark (/etc/xdg/kdeglobals), and dark was not run. gnome-disks and lutris, which is pinned in the bar, are in the base; lutris has a HeaderBar in lutris-window.ui.

### LO-37 The word on a main button that cannot be pressed yet is almost unreadable in the light look

low, common, shown by a run, new since 0.1.10

- **When:** Light look. Open a file window and choose no file yet.
- **What happens:** In the light look a file window is open and no file is chosen: 'Open' is gray on pale blue at 1.4:1. The button gets its normal look as soon as a file is chosen, and the marked field 'Name' shows what is missing.
- **Smallest repair:** Draw a default button that cannot be pressed on the gray ground of an ordinary one, or keep its word in the color for text on blue.
- **Test:** UNIT: a disabled default QPushButton in the light palette; the word has at least 2.5:1 against its ground.
- **Seen in:** Run rf3-C with MODE=light, open1.png (kdialog --getopenfilename) and open2.png (Text Editor, Ctrl+O): the button 'Open' with no file chosen has the ground 149,182,226, and the darkest part of its word is 150,152,153, which is 1.39:1. Cause: packaging/look/build/style/patches/0001-tgos.patch:487-505 draws the blue ground at 45 percent, and the word keeps the gray of a control that cannot be used. The empty field 'Name' has the blue ring at that moment.

### LO-39 TGOS's value for thin lines is replaced by KDE's 0.2 as soon as a color scheme is applied

low, common, shown by a run, new since 0.1.10

- **When:** Any account after its first login: kreadconfig6 --group KDE --key frameContrast.
- **What happens:** Applying TGOS dark or light writes frameContrast=0.2 into the account, which counts more than the 0.1 in /etc/xdg. Dividing lines and card edges in QML programs such as Settings are then twice as strong as meant; bar, menus and ordinary programs draw their lines from TGOS's own value.
- **Smallest repair:** Write frameContrast=0.1 below contrast=3 in packaging/look/draw/colors.py line 48, which draws both color files, and draw them again.
- **Test:** UNIT: both color files have frameContrast=0.1 in the group KDE; with the base: plasma-apply-colorscheme TGOSDark in an empty home, then kreadconfig6 --group KDE --key frameContrast says 0.1.
- **Seen in:** install.sh:191 writes frameContrast 0.1 to /etc/xdg/kdeglobals; TGOSDark.colors:139-140 and TGOSLight.colors have only contrast=3. Run r8/refLO-39 with the base's own programs in empty homes: before, kreadconfig6 says 0.1; after 'plasma-apply-colorscheme TGOSDark' the account's kdeglobals has frameContrast=0.2 and the answer is 0.2; the same after TGOSLight and after 'plasma-apply-lookandfeel -a org.tgos.dark.desktop'. With frameContrast=0.1 in the scheme the answer stays 0.1. Smaller than first reported: TGOS's style for ordinary programs does not read the key (0001-tgos.patch:211-216 replaces KColorScheme::frameContrast() with Tone::Line = 0.10). Only QML parts that TGOS did not change use it, such as Kirigami's Separator.qml:68 and the card and chip backgrounds. Not run: a real first login; startplasma applies the look through libklookandfeel, which writes the same key.

### LO-04 The fill bar of a full ext4 drive stays blue, because the share that only root may use counts as free

low, now and then, shown by a run, new since 0.1.10

- **When:** Fill an ext4 drive (a usual second drive for games, with the 5 % reserve) until nothing fits anymore. Look at it in the side list of Files or in a file window.
- **What happens:** On an ext4 drive with the usual 5 % reserve the bar in the side list of Files stops at about 94 to 95 % when nothing more fits, and never turns red. It looks nearly full, and KDE's own warning about little disk space is separate from it; btrfs drives, TGOS's default, have no such reserve.
- **Smallest repair:** Compute the share from the space a person can use: used = 1 - bytesAvailable / (bytesTotal - bytesFree + bytesAvailable).
- **Test:** UNIT: a small ext4 image with mkfs defaults, filled by a normal user; the function must return more than 0.95.
- **Seen in:** packaging/look/build/style/patches/0001-tgos.patch, Places::used (1 - bytesFree/bytesTotal) and Places::draw (red only when used > 0.95). we compiled that exact expression against the base's libQt6Core 6.12.1 and ran it on a 2 GB ext4 image with mkfs defaults that user 65534 had filled until dd stopped: 'shipped 0.938935 red 0 available 446464'. The same image computed with the available space gives 0.9998. With the default 5 % reserve the value cannot reach 0.95 on any size of drive, because the reserve is 5 % of all blocks and bytesTotal leaves the file system's own blocks out. Not as first reported: the bar is still drawn 94 % long, and the base's kded module freespacenotifier.so (autoload, minimumSpacePercentage 5, reads Solid's StorageVolume devices) has the text 'Your %1 partition is running out of disk space', so the bar is not the only sign. The 'quarter blue' came from the test machine's own disk, where 48 of 66 million blocks are reserved; that is not a usual PC.

### LO-08 On a small or strongly scaled screen, the settings window of Files is squeezed and two buttons lie over the path field

low, now and then, shown by a run, new since 0.1.10

- **When:** Open Files > Configure for the first time; worse in German or with letters of 14 pt.
- **What happens:** The claimed state (540 points wide, cut buttons) does not come on the desktop: on Full HD the window opens 923 points wide in English and 1073 in German, wider than with Breeze, with every button whole. On a screen of 1280x720 points the first page needs more height than there is, and the buttons 'Use Current Location' and 'Use Default Location' are drawn over the path field; with Breeze it fits.
- **Smallest repair:** Drop the claim about the width. For the squeeze, give the page a scroll area when its height does not fit, or smaller distances in windows of pages on low screens.
- **Test:** UNIT in the container desktop with W=1280 H=720 (not the offscreen platform): open Files, Ctrl+Shift+comma, and check that no two controls of the page overlap.
- **Seen in:** Own runs. Log of the run (1920x1080): TGOS 923x723 (en) and 1073x723 (de), Breeze 896x643 and 1020x643; in files-tgos.png and files-tgos-de.png all words and buttons are whole. a run (14 pt): 1251x841 (en) and 1280x841 (de), buttons whole; only one long German line is cut at its end, with Breeze too. a run (1280x720): 853x668; en.png and de.png show the two buttons over the field, de-breeze.png (853x643) does not. The 540 is most likely from Qt's offscreen platform: its screen is 800x800, Qt limits a first size to 2/3 of the screen (533), and Dolphin's own minimum is 540 (dolphinsettingsdialog.cpp:39). That last link was read, not run. An earlier run in the same desktop saw the same window at 731x565 with a minimum height of 683, so another case may name the squeeze already.

### LO-13 When a player ends while its panel is open, the panel becomes an empty box titled 'Hidden Icons'

low, now and then, shown by a run, new since 0.1.10

- **When:** Open the media player's panel from its sign in the bar. The player ends (tab closed, program quit).
- **What happens:** The panel shrinks to a title line 'Hidden Icons' with nothing below and stays. One press on the arrow closes it, and the next press shows all hidden icons, so nothing is lost.
- **Smallest repair:** In onAppletRemoved also close when tray.open is true and tray.current is null while the board still has a sheet; and set board.sheet to null when its applet goes.
- **Test:** UNIT (desktop without a VM): an MPRIS stand-in on its own bus connection, open its panel, end it; after 3 s no pop-up is there, or the list is in it. Once more with 'Keep Open' and with a second player.
- **Seen in:** Run refaA2 with a made-up MPRIS player: its panel was open (window 356x241); 1.5 s and 8.5 s after the player ended the pop-up was still there as 356x60, with the title 'Hidden Icons' and nothing below (m-after1.png, m-after8.png). The first press on the arrow closed it, the second showed the seven hidden icons. Code: main.qml's onAppletRemoved closes only when tray.current is not null; Board.qml's list is shown only while board.sheet === null, and nothing resets sheet when its applet is destroyed. 'Keep Open' and a second player were not run. Note: /dev/null of this shared machine has been crw-r--r-- since 01:20:16 (changed by something else); new desktops of the kit fail with 'Failed to open /dev/null', so from then on we ran with a private null device in a separate copy of the kit.

### LO-14 Closing a window with the cross in Alt+Tab moves the choice one window further

low, now and then, shown by a run, 0.1.10 has it

- **When:** Hold Alt and press Tab until a window is chosen. Press the cross on a card before the chosen one, or on the chosen one. Let go of Alt.
- **What happens:** When the closed card is the chosen one or stands before it, KWin keeps the row number, so the frame moves visibly to another window. That window opens when Alt is let go; KDE's own page does the same when the chosen card is closed.
- **Smallest repair:** In Pictures.qml remember the windowId of the chosen card. After the list has changed, set switcher.currentIndex to that window's new row, or to the neighbor that took the closed one's place.
- **Test:** UNIT with the kit (NOSHELL=1): five windows, Alt+Tab to the fourth, press the cross of the second, let go: the fourth is active. Second case: close the chosen third card; the window that took its place is active.
- **Seen in:** a run with real keys and pointer. Fourth card T1 chosen, cross of the second (T3) pressed: 'A closed-T3-chosen-was-T1 active=T0'. Third card U2 chosen, its own cross pressed: 'B closed-U2-which-was-chosen active=U0 open=U1,U3,U4,U0', so U1 was skipped. Closing a card behind the chosen one is right: 'C closed-V0-chosen-was-V2 active=V2'. Pictures A2.png and B2.png show that the frame has already moved to T0 or U0 before Alt is let go. With the base's own thumbnail_grid page case B gives the same 'active=U0', so KWin does it. Case A was not hit there, because KDE's cross stands elsewhere. packaging/look/.../thumbnail_grid/contents/ui/Pictures.qml only follows switcher.currentIndex.

### LO-22 A small window kept above others lies behind the full-screen game that is being played

low, now and then, shown by a run, 0.1.10 has it

- **When:** Set a small window (picture-in-picture, chat, timer) to 'Keep Above Others'. Start or click a full-screen game.
- **What happens:** While a full-screen game has the keyboard, KWin puts it in a higher layer (5) than windows with 'Keep Above Others' (3), so a small video or chat is covered completely. This is KDE's rule in every version and TGOS does not explain it; a window rule for the layer brings the small window back above the game.
- **Smallest repair:** Name the way in the help: System Settings > Window Rules, Layer: Overlay for that window. Ship a rule for picture-in-picture windows only after its cost in frame times was measured.
- **Test:** UNIT: a 400x225 window with keepAbove and the rule, then a full-screen X11 and a Wayland window; the small one must be in the picture. Real hardware for frame times.
- **Seen in:** Own Log of the run: 'Small video keepAbove=true layer=3', 'Game fs=true layer=5' (Wayland) and 'glxgears fs=true layer=5' (X11); wl.png and x11.png do not show the small window. rule.png, after a rule layer=overlay in kwinrulesrc, shows it above the game. Code: KWin 6.8.4 src/window.cpp, belongsToLayer(): isActiveFullScreen() comes before keepAbove(). No rule file of ours exists. It is a missing convenience with a way out, not a fault: with a windowed game, or when the game does not have the keyboard, the entry does what it says.

### LO-30 The preview's play and pause buttons are missing unless the first window plays

low, now and then, shown by a run, 0.1.10 has it

- **When:** A browser with several windows, music in the second or a later one. Rest the pointer on its button in the bar.
- **What happens:** A program has several windows and the one that plays is not the first. The preview above its button is only as high as the first window's entry, so the player's buttons lie outside it and cannot be seen or pressed.
- **Smallest repair:** Take the height of the tallest entry (for example the largest implicitHeight of the list's contentItem.children) in place of currentItem's.
- **Test:** UNIT with the kit: three windows of one program and an MPRIS stand-in with the title of the second; the preview is as high as with the title of the first.
- **Seen in:** Built ToolTipDelegate.qml:123 takes the height from groupToolTipListView.currentItem (the first window); taskbar/ToolTipInstance.qml:33 and :127-132 put the player into the window whose title has the song. Run rf3-A: with the song in the second of three windows the preview is 195 high and shows no player buttons (p1.png); with the song in the first window it is 233 high with the buttons (p2.png). KDE's own file has the same line, and on the plain base the buttons are missing for the second window too (rf3-E/p80.png).

### LO-31 The preview shows no play buttons when it was opened before the music began, until another program's preview was opened in between

low, now and then, shown by a run, 0.1.10 has it

- **When:** Rest the pointer on the browser's button in the bar, start a video, rest on the button again.
- **What happens:** Somebody rests on a program's button, starts a video or a song in it and rests on the button again: the play buttons are missing, also when a player goes and a second one comes. They come back once the preview of another program's window was shown in between; the media player in the tray works all the time.
- **Smallest repair:** In taskbar.py change the line so that playerData also depends on the number of players (a counter raised by rowsInserted and rowsRemoved of mpris2Source) and is asked again at each opening.
- **Test:** UNIT: rest on the button, start an MPRIS stand-in, rest again; the buttons are in the picture.
- **Seen in:** Run refC-31c: buttons with the player there first (1-player-first.png), none after it went and came again (3-player-again.png), there again after resting on Files with a window (5-after-files.png). Run refC-31b: none on the second, third and later visits without another window. Cause: KDE's ToolTipDelegate.qml:59 asks playerForLauncherUrl() only when the address or process changes, and taskbar.py keeps that line. The base of 0.1.10 with KDE's own bar does the same (run refC-24k, 2-again.png).

### LO-32 A preview cuts the last part of a window title also when that part is not the program's name

low, now and then, shown by a run, 0.1.10 has it

- **When:** Windows whose titles hold ' - ' and do not end in the name of the program.
- **What happens:** A window whose title holds ' - ' and does not end in the program's name loses its last part in the preview above the bar, so two such windows of one program can have the same words there. Their pictures still differ, and KDE's previews in 0.1.10 do the same.
- **Smallest repair:** Cut the last part only when it contains, or is contained in, toolTipDelegate.appName or genericName.
- **Test:** UNIT: the expression with about ten titles and a program name, among them the two chapters and '~ : bash — Konsole <2>'.
- **Seen in:** packaging/look/taskbar/ToolTipInstance.qml:36-44. Its expression, run with 13 titles in node: 'Daft Punk - One More Time' gives 'Daft Punk'; 'Chapter 1 - Draft' and 'Chapter 1 - Final' both give 'Chapter 1'. Right in the usual case: 'Chapter 1 - Draft — Kate' gives 'Chapter 1 - Draft', 'YouTube - Daft Punk — Mozilla Firefox' gives 'YouTube - Daft Punk'. KDE's file in the base cuts in the same way (text.match(/.*(?=\s+(—|-|–))/)), so 0.1.10 has it. Titles usually end in the program's name, and each preview also shows a picture of its window.

### LO-33 Closing one window in the preview turns the pictures of the later windows gray for a moment

low, now and then, shown by a run, new since 0.1.10

- **When:** A program with three or more windows. Close the first one with the cross in the preview of the bar.
- **What happens:** After the first of several windows is closed in the preview, all later ones ask for a new picture and show a gray area with the program's sign until it comes: about one second on a busy machine without a graphics card, not measured on a real one. Names and crosses stay right the whole time, so the next window can still be told apart and closed.
- **Smallest repair:** Take the window's id from the entry itself (model.WinIdList[0]) in place of toolTipDelegate.windows[index], so that a preview whose window stays keeps its stream.
- **Test:** UNIT with PipeWire: four windows of different colors, press the first cross, pictures every 100 ms; the other three colors are never missing.
- **Seen in:** a run: four windows of one program in four colors, the cross of the first one pressed at 0 s. Pictures at 0.49 s and 1.05 s have the three remaining previews gray with the program's sign (film-01.png, film-02.png); at 1.68 s all three pictures are back. The machine had a load of about 9. KDE's own bar in h-rlobCk (window closed by a KWin script) had all pictures in the first look after the closing, 0.32 s. ToolTipInstance.qml:31 takes windows[index]; KDE's own ToolTipInstance.qml:254-255 does the same.

### LO-34 Searching emoji for 'heart' puts the winking face first, and Enter copies it

low, now and then, shown by a run, new since 0.1.10

- **When:** Press Meta+period, type 'heart', press Enter.
- **What happens:** Results keep the order of the catalog, so key words count as much as names, and Enter takes the first one. The marked sign and its name are visible before Enter, but whoever types and presses Enter at once copies the wrong sign and the window closes.
- **Smallest repair:** Set the first mark on the best match instead of index 0: a name equal to the word, then one that begins with it, then one that contains it as a word. The order of the grid can stay.
- **Test:** UNIT (desktop without a VM): plasma-emojier, type 'heart', 'fire' and 'dog', Enter, read wl-paste: the name of the copied sign contains the word.
- **Seen in:** Run refaA: plasma-emojier, typed 'heart', pressed Enter; wl-paste gave f09f9889 (winking face). In the picture e1.png the winking face is first and marked, its name 'winking face' stands in the bottom line, and the plain hearts begin in the second and third row. Emojier.qml: hit() sets currentIndex to 0, and 'found' keeps the catalog's order.

### LO-35 The calendar's month name stands 6 points too low in a month that is much longer than the one before

low, now and then, shown by a run, new since 0.1.10

- **When:** Press the arrow for the next month from June 2027 on, or come to a month with a longer name.
- **What happens:** Going from August to September 2027, the name dropped 6 points below its arrows and was back in line with the next month. Nothing else is affected.
- **Smallest repair:** Give the button 'name' in Month.qml a fixed implicitHeight of 36, because its text is always one line.
- **Test:** UNIT: Month.qml with go(1) eighteen times in English, German and French; the height of the name's button stays 36.
- **Seen in:** a run (English, light, 1920x1080), 18 presses on the arrow from December 2026 to June 2028. Rows of the name's dark pixels: '8 name (730, 741) arrow (730, 737)' (August 2027), '9 name (736, 747) arrow (730, 737)' (September 2027), '10 name (730, 738)' (October 2027). Only September 2027 stood 6 points lower; all 17 other months were in line, so 'from August until May' did not happen in the real panel. German and French were not run. Cause, from reading: Month.qml replaces the contentItem of Push but not its implicitHeight (Push.qml: Math.max(36, word.implicitHeight + 16)), and 'word' wraps at the button's old width.

### LO-36 Question boxes and file windows carry the names KDialog and Portal in their titles

low, now and then, shown by a run, new since 0.1.10

- **When:** A question by kdialog or zenity, a file window from the portal, or Properties opened by the desktop's helper.
- **What happens:** TGOS's style sets the program's name from its .desktop file, so a box of kdialog with the title 'Steam' reads 'Steam — KDialog' and a file window of the portal 'Open File — Portal'. With KDE's style the same windows read 'Steam' and 'Open File'.
- **Smallest repair:** In Adapt::name(), leave the name as the program set it when the .desktop file has NoDisplay=true (both kdialog's and the portal's have it).
- **Test:** UNIT in the container desktop: 'kdialog --title Steam --yesno x' has the title 'Steam', and a file window of the portal has 'Open File'.
- **Seen in:** Own runs. Log of the run: 'kdialog, TGOS style -> Steam — KDialog', 'kdialog, Breeze -> Steam'. Log of the run: 'portal, TGOS -> Open File — Portal', 'portal, Breeze -> Open File'. Two parts of the first report fall: zenity keeps 'Steam' (it is GTK), and the Properties window of kioclient says 'KIO Client' with Breeze too, so that one is KDE's. Code: Adapt::name() in packaging/look/build/style/patches/0001-tgos.patch, called from polish(). TGOS makes such boxes itself: packaging/look/install.sh turns boxes of Steam and Snapshots into kdialog. KI-610 names other programs, not these.

### LO-38 The save window shows the gray option 'Automatically select filename extension' that TGOS means to hide

low, now and then, shown by a run, new since 0.1.10

- **When:** Save a file from a program that uses the portal and names no file types.
- **What happens:** When a program saves a file without naming file types, the option is there, gray and unchecked. It happens in the window for browsers and Flatpaks and in the ordinary save window too; with file types named, the option can be used.
- **Smallest repair:** Let GoneWhileUnusable look once more after the window is shown (a queued call on Show and on EnabledChange) and hide the box while it cannot be used.
- **Test:** UNIT: a KFileWidget for saving without filters, alone and inside another dialog; the box is not visible.
- **Seen in:** Run refC-38: 1-none.png (portal without types) shows the gray box, 2-filters.png (with types) shows it usable and checked. The ordinary window of 'kdialog --getsavefilename': spy.log "box 'Automatically select filename extension' visible 1 enabled 0 checked 0", so hiding does not work there either. Cause: patches/0001-tgos.patch:4365-4409, GoneWhileUnusable. KDE's window has the option without any hiding, so in 0.1.10 it is gray there as well (read, not run).

### LO-40 A pinned program that was uninstalled stays in the bar as a blank sheet

low, now and then, shown by a run, 0.1.10 has it

- **When:** Pin a program to the bar (or keep one of the default pins). Uninstall it in the store, or let an update remove or rename its .desktop file.
- **What happens:** The button of a program whose .desktop file is gone becomes a white sheet, and a press on it does nothing and says nothing, also after a restart of the desktop program. 'Unpin from taskbar' in its right-click menu removes it; KDE's bar in 0.1.10 behaves the same way.
- **Smallest repair:** In taskbar.py let a press on a launcher without a program show 'This program is no longer installed' with KDE's on-screen message, or hide such a button and keep its entry. If a later version drops one of its default pins, take that entry out in tgos-look.sh.
- **Test:** UNIT: a launcher list with a test .desktop file, delete it, run kbuildsycoca6, a press and a picture; after the file is back the button starts the program again.
- **Seen in:** a run: pinned org.test.Zebra.desktop, deleted the file, ran kbuildsycoca6. pin2.png: white sheet with a question mark; pin3.png and 'windows before 2, after the press 2': a press opens and says nothing; pin4.png: the right click offers 'Unpin from taskbar'; pin5.png: still there after plasmashell was started again, and the saved launchers still name it. KDE's bar of 0.1.10 does the same: h-rlobG pin1.png and pin2.png. The tooltip was not looked at.

### LO-42 A missed notice of a script or program without a desktop file is not in the list

low, now and then, shown by a run, 0.1.10 has it

- **When:** A script, launcher or game sends a notice without the 'desktop-entry' hint, and it disappears unseen.
- **What happens:** A notice without the 'desktop-entry' hint shows its card for its time and then is nowhere: no bell, and the list says 'No unread notifications'. This is KDE's default, which the look follows.
- **Smallest repair:** Either set ShowInHistory=true for [Applications][@other] in install.sh, beside the other lines for plasmanotifyrc, or name this limit in D-515.
- **Test:** UNIT with the kit: one notice with and one without the hint, both left to expire; both are in the list.
- **Seen in:** a run. notify-send without the hint, 1.5 s: the card came (n1-card.png), then no bell (n2-gone.png), and the list said 'No unread notifications' (n3-list.png). The same with desktop-entry org.kde.dolphin: the bell was there (n4-bell.png). The cause is KDE's own default, base etc/xdg/plasmanotifyrc: '[Applications][@other] ShowInHistory=false', with the comment "Non-configurable applications don't deserve to be in history by default". The look keeps to it on purpose: Popup.qml handles '@other', and D-515 says that KDE's settings hold. v0.1.10 does not touch that file. Scripts of the base that send without the hint: ntfs-exfat-monitor-script, bazzite-announcement, smartdnotify. TGOS's own notices send the hint.

### LO-45 Enter answers No or Cancel in windows that name no main button, where KDE's style answers Yes or OK

low, now and then, shown by a run, new since 0.1.10

- **When:** Open a window that names no main button (Properties, a plain Yes/No question) and press Enter.
- **What happens:** In a plain Yes/No question without a named main button, and in Properties that were just opened, the keyboard is on No or Cancel, so Enter answers that while OK is drawn blue. Nothing is lost: after a click on a check box Enter saves, and KDE's own questions, OK/Cancel and Save/Discard/Cancel answer as before.
- **Smallest repair:** When a dialog opens and the focus fell on a rejecting button that the program did not name as the main one, let the style move the focus to the accepting button.
- **Test:** UNIT: a QMessageBox with Yes and No and no default, and KPropertiesDialog; the same button has the focus as with Breeze.
- **Seen in:** A small Qt program, offscreen: TGOS "QMessageBox Yes|No, no default: focus=button '&No' | Enter -> result 65536 &No", Breeze and Fusion '&Yes'. Run refC-45: Properties ended after Enter with 1 (TGOS) and 0 (Breeze); the focus was on Cancel. Refuted part, run refC-fin: with TGOS's style click 'Allow executing file as program', Enter: 'closed with 0' and the file is -rwxr-xr-x. Run refC-all: kdialog --yesno and --warningcontinuecancel answer 0 with both styles. Cause: patches/0001-tgos.patch:1990-1991 (GnomeLayout puts the rejecting button first).

### LO-46 After choosing one of KDE's looks, programs made with GTK 4 keep TGOS's colors, corners and buttons

low, now and then, shown by a run, new since 0.1.10

- **When:** Choose Breeze Dark or another scheme, sign out and in, open a GTK 4 program.
- **What happens:** An account changes to Breeze Dark, or to another look or scheme, and signs in again. The rest of the desktop changes, while programs made with GTK 4, such as the store and many from Flathub, keep TGOS's grays and shapes; light and dark still follow.
- **Smallest repair:** In the branch of tgos-look.sh for looks that are not TGOS's, put Bazzite's small file back when the account's file is TGOS's unchanged one; the org.tgos branch must then bring TGOS's file again.
- **Test:** UNIT: a home with org.kde.breezedark.desktop and TGOS's file; after tgos-look.sh it is Bazzite's. Then the look org.tgos.dark.desktop; after the next run it is TGOS's again.
- **Seen in:** tgos-look.sh:92-99 touches gtk-4.0/kde_window_geometry.css only when the look is org.tgos.*, and look-is-gone.sh works only in a version whose own file is not TGOS's. Run r8-25, part LO-46: a home with LookAndFeelPackage=org.kde.breezedark.desktop and TGOS's file; after tgos-look.sh its first line is still "/* TGOS's look for programs made with GTK 4" and it holds #1a1c21 and #15181d. That a program shows these colors is read in the file, not run. Smaller than first reported: with Breeze Dark the difference is slight; light and dark still follow, because the colors stand in prefers-color-scheme queries; and Bazzite's own file, which 0.1.10 has, sets only the corners, so GTK 4 programs did not take the colors of another scheme there either. UI-21 is the wider case (the look cannot be left) and does not name these programs.

### LO-47 The mouse pointer and the letters of another theme stay after going back to TGOS

low, now and then, shown by a run, new since 0.1.10

- **When:** Choose a global theme with its own pointer (WhiteSur-dark), then TGOS dark, then sign out and in.
- **What happens:** Plasma leaves in ~/.config/kdedefaults what the next look does not name, and TGOS's looks name neither pointer nor letters on purpose, so both stay as the other theme set them, also after the next sign-in. Choosing the pointer by hand repairs the pointer, so it does not stay forever; themes that name Breeze's pointer leave nothing foreign.
- **Smallest repair:** In tgos-look.sh, when the look is one of TGOS's, delete cursorTheme from kdedefaults/kcminputrc and the font lines from [General] of kdedefaults/kdeglobals, as is done for kwinrc. What a person chose is in other files and stays.
- **Test:** UNIT: a home with kdedefaults of another theme and package=org.tgos.dark.desktop, run tgos-look.sh; kreadconfig6 answers breeze_cursors and TGOS's font, and a pointer in ~/.config/kcminputrc stays.
- **Seen in:** Ran the image's plasma-apply-lookandfeel: TGOS dark, then a test theme that names the pointer KDE_Classic and the font 'Other Sans,14', then TGOS dark again, then tgos-look.sh. kdedefaults/package is org.tgos.dark.desktop, but kreadconfig6 still answers pointer=KDE_Classic and font=Other Sans,14. org.tgos.dark.desktop/contents/defaults names neither, and tgos-look.sh:66-73 cleans only kwinrc. After `plasma-apply-cursortheme breeze_cursors` the answer is breeze_cursors.

### LO-50 With a yellow accent, the main buttons of GTK 3 programs have white words on yellow

low, now and then, shown by a run, new since 0.1.10

- **When:** Choose a yellow, green or teal accent color and open a GTK 3 program or zenity.
- **What happens:** The theme writes the word of the main button, and of the default button of a question, always in white, although KDE hands over black for a bright accent. With the yellow that the settings offer, the contrast is about 1.4:1 in light and 2.6 to 3:1 in dark; Qt programs write black.
- **Smallest repair:** Write @accent_fg_color instead of white in the rules for button.suggested-action and in gtk3.css:100, and use the same color for the check and choice signs.
- **Test:** UNIT: with an accent of #e8cb2d in light and dark, the color of a GTK 3 suggested-action button and of a default button equals theme_selected_fg_color_breeze.
- **Seen in:** Own runs with the accent #e8cb2d. Light, Log of the run: 'suggested text #ffffff ground #f0de7a', 'dialog OK text #ffffff ground #eeda6b', while KDE's words for it are 0,0,0; in yellow.png 'Install' can hardly be read, the check sign is faint, and kdialog beside it has black words. Dark, a run: white on #b2a03e and #aa9629. The container's KDE did not rewrite colors.css after the change, so we wrote KDE's own two colors there by hand. Rules: draw/adw-gtk3.css:705-725 (button.suggested-action) and draw/gtk3.css:100; the lines 559-668 are buttons on a dark ground and are right. zenity is GTK 4 and not concerned. Lutris and Orca use such buttons (their code names suggested-action). Green and teal were not seen on screen.

### LO-18 The third of three very long notices covers the clock and the status button

low, rare, shown by a run, new since 0.1.10

- **When:** Screen 1920x1080. Three notices with long text or several answers arrive at the same moment, for example after login or waking. It lasts when they stay (critical, or without a time limit).
- **What happens:** Three notices with more than about 600 letters each are open at the same time on a 1920x1080 screen, at once or one after another. The third card lies over the right end of the bar until it is closed or its time is over; the cross on the card still works.
- **Smallest repair:** Popup.qml should not show a card whose lower edge lies below Globals.screenRect, and should ask again after a height change; or limit `room` so that three cards always fit above the bar.
- **Test:** UNIT with the base's Plasma: three notices with timeout 0 and 5000 letters, at once and one after another; the lower edge of every visible card is above the bar.
- **Seen in:** KDE's Globals.qml in the base: onObjectAdded runs positionPopups() and then sets object.visible = true, whatever the room was. Popup.qml:98-106 reports a height change only while the window's height changes. Run r8-18 at 1920x1080, three notices with 5000 letters and no time limit: cards at y 8, 368 and 728, each 352 high, so the third reaches 1080 over the bar (from 1012 with its shadow, 1020 as drawn); unchanged 10 s later; a3.png shows clock, volume and tray covered. One after another gave the same three places, not as first reported. With 700 letters the third reaches 1041. With 345 letters, the most that TGOS's own notices have, the cards are 211 high and four end at 876. Two cards can never reach the bar (720 at most). KDE's own cards (run r8-18k) stop at 214 high, and three of them end at 714, so 0.1.10 does not have it. At 1280x720 only one of the tall ones was shown, which is right.

### LO-19 On a small screen, long notices that wait behind others that stay have no sign anywhere

low, rare, shown by a run, 0.1.10 has it

- **When:** Screen 1280x720. Four notices that stay until they are closed arrive one after another.
- **What happens:** Notices may fill 80 % of the height, so at 1280x720 the third long notice that stays until it is closed waits unseen, without a bell or a number; four short ones fit. It comes as soon as one of the shown ones is closed, so none is lost, and KDE's own desktop in 0.1.10 behaves the same way.
- **Smallest repair:** In Store.count() also count those that are neither expired nor on the screen: Popup.qml knows it from `visible` and can tell Store.
- **Test:** UNIT with W=1280 H=720: four critical notices with long text and two buttons (short ones all fit); the bell is there while two of them have no window, and gone when all have one.
- **Seen in:** Four critical notices at 1280x720. With short texts all four are on the screen (h-rlob19: windows at y=8, 115, 222, 329). With four lines of text and two buttons each, two of four (h-rlob19b: y=8 and 211, each 195 high), and the clock shows no bell. After the first was closed, two were on the screen again. KDE's base does the same: h-rlob19k has two windows of four and no sign in the tray. Cause: KDE's Globals.qml, positionPopups (popupMaximumScreenFill 0.8); Store.qml:57 counts only expired or held-back ones, as KDE's updateCount counts none while one is active.

### LO-20 After the clock is set back, missed notices give no bell until the old time is reached or the list is opened

low, rare, shown by a run, 0.1.10 has it

- **When:** The desktop starts with the clock ahead (Windows keeps local time in the clock chip) and network time then sets it back, or somebody sets it back. A notice comes and goes unseen.
- **What happens:** If the clock goes back after the desktop started or the list was last seen, notices still show their card and stand in the list, but the bell does not appear for as long as the step was. On a PC installed beside Windows the installer already keeps the clock right, so it takes a clock set by hand, a Windows installed later, or a wrong clock chip.
- **Smallest repair:** In count(), when list.lastRead lies in the future, set it to now (list.lastRead = undefined) and count again.
- **Test:** UNIT: Store.count() with lastRead two hours ahead and one missed notice gives 1. VM: start with the clock two hours ahead, let network time set it back, send a notice.
- **Seen in:** Run refaC, plasmashell with its clock 2 h ahead, then set right: a control notice gave the bell (c1); the list was opened and closed; after the step back 'Missed one' showed its card (d0) but no bell came (d1), and it was in the list (d3); after the list was opened again the next missed notice gave the bell (d4). Code: Store.qml:43-61, 'when > since'. KDE's own count compares the same way ('date > notificationsModel->lastRead()', and lastRead starts as the current time; read in KDE's source of plasma-workspace 6.5), so 0.1.10 has it too. The main trigger is mostly handled: image/installer/clock.ks and Anaconda set /etc/adjtime to LOCAL when a Windows is found (fixed since 0.1.8, KI-03; rest in KI-50), so the clock is right at the start.

### LO-25 Each time a version raises the number of the look's mark, spacers, status panel and picture that a person took away come back

low, rare, shown by a run, new since 0.1.10

- **When:** An account has the floating bar (mark look-1 from build 012ec784), and its person removed the spacers or the status panel and went back to Bazzite's picture. A version with a new mark number arrives (look-2 since d93f032d), or any later raise of it.
- **What happens:** The mark's number is raised and an account has a single bottom bar without spacers or without the status panel, or Bazzite's old picture chosen again. At the next login all steps run anew and put the three back; today this concerns only PCs that ran a developer build of 2026-12-24.
- **Smallest repair:** Give every step a mark of its own, so that a new step does not repeat the old ones, or do not raise the number again without that. Keep a second copy for a later change.
- **Test:** UNIT: a home with the marks of the earlier steps, a bar without spacers and status panel, and Image=/usr/share/wallpapers/convergence.jxl; a raised number leaves bar and picture as they are.
- **Seen in:** tgos-look.sh:6, 11-18 (one mark, look-2) and look-for-this-account main(). Run r8-25: the bar that Plasma had made from the look, with both spacers and the status panel taken out, Image=/usr/share/wallpapers/convergence.jxl and the mark look-1; after tgos-look.sh AppletOrder went from 3;4;6;8;24 to 3;4;25;6;26;8;27;24, two panelspacer parts and the status panel were back and Image was /usr/share/wallpapers/TGOS/ again. Limits: look-1 existed only in developer builds between 012ec7846 (2026-12-24 17:13) and d93f032d2 (20:07 the same evening); no release has had the look, and 0.9 starts with look-2, so players meet it only if a later version raises the number. A copy is kept when none exists yet (it was written in the run), so the arrangement is lost without a copy only in accounts from before the look, which already have one. Near neighbors, not the same: UI-88 (mark lost) and LK-35, which names 'a later step of the look with a new mark' for the copy only.

### LO-26 The light look is lost after one start of a version without the look

low, rare, shown by a run, new since 0.1.10

- **When:** Choose TGOS light, sign in once in 0.1.10, then start the new version again.
- **What happens:** An account that chose TGOS light and signs in once in 0.1.10 gets TGOS dark when it returns to the new version, because the name of the look is deleted and not remembered. The wallpaper is put back, other settings stay, and one press on Dark Mode brings the light look back. The part about the automatic change between light and dark was not tried.
- **Smallest repair:** In look-is-gone.sh write the deleted name to ~/.config/tgos/look-before, and in tgos-look.sh put it back once when kdeglobals names no look, as is done for the wallpaper.
- **Test:** UNIT: extend the test of both scripts in tests/test_look.py: light look, look-is-gone.sh without the look's folder, tgos-look.sh with it; the line is back, and a look chosen meanwhile stays.
- **Seen in:** Ran the image's own scripts in two chroots over one home: the base with the look (new), the base (without the look), then new again. Before: 'LookAndFeelPackage=org.tgos.light.desktop'. After the older version's sign-in the line and kdedefaults/package are gone, and ~/.config/tgos holds no note of it. In the new version again: `kreadconfig6 --file kdeglobals --group KDE --key LookAndFeelPackage` answers org.tgos.dark.desktop. packaging/look/files/usr/share/tgos/look-is-gone.sh:9-11 deletes, 17-23 remember only the wallpaper; tgos-look.sh:33-39 brings back only the wallpaper.

### LO-27 One of KDE's network, Bluetooth, battery or brightness widgets that comes into the bar after the first login with the look stays an error sign

low, rare, shown by a run, new since 0.1.10

- **When:** The step that runs once has run (look-2). Afterward a bar gets KDE's network, Bluetooth, battery or brightness widget: by a theme's layout from the store, a bar changed in the older version, or restored settings. Sign in. (The state was made by hand; the ways to it are by reading.)
- **What happens:** The step that takes these widgets out runs once per account. A bar that gets one later (restored settings, a theme's layout, a bar changed in 0.1.10 after going back) shows an error sign for it until somebody removes it; the status panel still works wherever the bar has a tray.
- **Smallest repair:** Run without_the_gone() and status_panels() at every login, apart from the step for the floating bar that runs once; they change nothing when there is nothing to do.
- **Test:** UNIT: a home with look-2 and a panel with org.kde.plasma.networkmanagement: gone after tgos-look.sh; without a tray, org.kde.plasma.volume stands in its place; a second run changes nothing.
- **Seen in:** Run refaB: with ~/.config/tgos/look-2 there and four of KDE's widgets written into the bar, tgos-look.sh changed nothing (AppletOrder=...901;902;903;904;24), and the bar showed four colored error signs (bar.png; shell.log: 'Could not find requested component: org.kde.plasma.battery' and the other three). After look-2 was removed the same script took them out (AppletOrder=3;4;5;6;7;8;23;24). tgos-look.sh:14 runs look-for-this-account only without the mark. The status panel stood beside them, so the network could still be chosen. The state was made by hand; no ordinary way to it was shown. It is what remains of SM-13 after its repair.

### LO-29 While the choice of screens is open, arrow keys and Space can switch a screen off

low, rare, shown by a run, new since 0.1.10

- **When:** Two screens. The choice opens (Meta+P, or by itself when a screen is connected) while keys meant for a game are pressed: Down, then Space.
- **What happens:** The choice takes the keyboard; without a built-in screen Down marks 'Only use external screen' and Space switches the other screen off. By itself it opens only on a laptop with exactly one other screen that KWin has no arrangement for yet, and there the present arrangement is marked first, so Down and Space only open Display Settings.
- **Smallest repair:** Ignore keys for about half a second after the choice appears, and let Space do nothing on a line that switches a screen off until the arrow keys have rested.
- **Test:** UNIT with OUTPUTS=2 and one output counted as built-in: call showActionSelector, send Down and Space within 300 ms, 'kscreen-doctor -o' must be unchanged. That it opens by itself needs a VM with an eDP output or a laptop.
- **Seen in:** Own runs. Log of the run: after showActionSelector, Down and Space, 'Virtual-1 ... disabled', with a full-screen window active before. Log of the run, with Virtual-0 counted as the built-in screen: Down and Space gave active='Display Configuration - Settings' and both outputs enabled; only a second Down marks 'Only use external screen' (osd-down2.png). When it opens by itself: KWin 6.8.4 src/workspace.cpp:713-726, only for a newly generated arrangement, with an internal output and outputs.size()==2 (read, not run). So a monitor that wakes up on a desktop PC never opens it. begin() in OsdSelector.qml guards the marked line. After Meta+P the person opened it on purpose.

### LO-41 Two quick presses on the cross close the maximized window and the one below it, as with KDE's own frame

low, rare, shown by a run, 0.1.10 has it

- **When:** Two maximized windows on top of each other. Press the close button twice quickly.
- **What happens:** The first press closes the upper window, and the second lands on the cross of the maximized window below, which closes too. This is how KDE has always done it; a program with unsaved work still asks before it closes.
- **Smallest repair:** If wanted at all: remember in the frame plugin when a close button was last released, and ignore a close press in another window at the same place within the double-click time. Otherwise leave it as KDE has it.
- **Test:** UNIT (desktop without a VM): two clicks at (1905,14) 120 ms apart leave the lower window; a click 1 s later closes it.
- **Seen in:** Run refaA: two maximized windows, two presses at (1905,14) 0.12 s apart: 'Lower' and 'Upper' before, no window after. Run refaD with KDE's own frame Breeze, which 0.1.10 has: the same presses closed both windows too. So the look and its large target do not cause it. packaging/look/build/frame/frame.cpp has no rule for a second press.

### LO-43 Dragging the volume down from above 100 % makes it jump from 100 to 65 %

low, rare, shown by a run, new since 0.1.10

- **When:** Another program has set the volume above 100 % (130 or 140), and 'raise maximum volume' is off. Drag the slider slowly to the left.
- **What happens:** When the volume stands above 100 % and 'raise maximum volume' is off, the slider ends at 150 until the value reaches 101 and then at 100, while the knob is still held. The next small move sets about 65 %; the volume goes on from there and can be raised again in a second pull.
- **Smallest repair:** In Slide.qml, keep the end of the scale from the moment of the press until the knob is let go.
- **Test:** UNIT: set 130 % with wpctl, drag in steps of 4 points; no step of the volume may be larger than about 3 percentage points.
- **Seen in:** Own Log of the run, volume set to 1.3 with wpctl, steps of 4 points: 'x 1768 Volume: 1.03', 'x 1764 Volume: 1.00', 'x 1760 Volume: 0.65'. Code: main.qml:130 'most: ... volume > 101 ? 150 : 100', bound to 'to' in Panel.qml, and Slide.qml does not hold 'to' while the knob is pressed; SoundPage.qml:139 has the same rule (read). The louder key at 140 % set 100 % ('key for louder Volume: 1.00'), which is KDE's behavior. The state needs another program, or an option that was switched off again, to have set more than 100 %, and the jump goes to quieter, so 'rare' fits better.

### LO-44 A notice that slid away from under a resting pointer stays until the mouse moves

low, rare, shown by a run, 0.1.10 has it

- **When:** Two notices are on the screen and the pointer rests on the lower one. The upper one leaves, the lower one slides up and away from the pointer. The mouse is not touched (playing with a gamepad).
- **What happens:** Two notices are on the screen and the pointer rests on the lower one. The upper one leaves, the lower one slides up and still counts as touched, so it stays until the mouse is moved and leaves 3 seconds later. KDE's own notices in 0.1.10 do the same.
- **Smallest repair:** Count a card as touched only while the pointer has moved in the last few seconds, for example with a timer that each change of the HoverHandler's point restarts.
- **Test:** UNIT with the kit: two notices of 3 s, the pointer on the second; both are closed 10 s later. Keep one Fake() open for the whole case: each call of fake.py is a mouse that is unplugged again, and then a card never leaves (seen in rf3-44, rf3-F and rf3-G).
- **Seen in:** Popup.qml:154 stops the count while card.touched, and Card.qml:27 takes touched from HoverHandler.hovered. Run rf3-I with one pointer that stays connected: 'closed (1, 1) at 3.5', 'resting at 150: STILL THERE 12.9', then after a move by 8 points 'closed (2, 1) at 15.9'; y150-rest.png shows the second card moved up with its cross still drawn. Plain base with KDE's own notices (rf3-H, pointer at y 830): 'resting at 830: STILL THERE 12.7', then 'closed (2, 1) at 15.6'.

### LO-48 An older account that uses another icon set keeps Bazzite's logo on the start button

low, rare, shown by a run, new since 0.1.10

- **When:** An account from Bazzite or 0.1.10 that uses an icon set other than TGOS's.
- **What happens:** Accounts from Bazzite or 0.1.10 have the logo's name stored, and an icon set other than TGOS's draws Bazzite's logo for it. The button works; only the picture is the old one.
- **Smallest repair:** In look-for-this-account, take the key icon out of the start button's settings when it is exactly distributor-logo-steamdeck. Or let main.qml treat that name as empty, which needs no change to the account.
- **Test:** UNIT: a home with icon=distributor-logo-steamdeck: the key is gone after look-for-this-account; icon=my-own stays.
- **Seen in:** Run refaB: an account with icon=distributor-logo-steamdeck and the icon set breeze-dark: the start button shows Bazzite's logo (bar.png), and look-for-this-account leaves the key (the line was still there after a full run without the mark). kickoff main.qml:31 takes the stored name first; hicolor's distributor-logo-steamdeck.svg is byte for byte the base's. With TGOS's icon set the same name is the shield (draw/icons.py:110; the two files are equal). The reason given is wrong: none of README, the guide, the help page or the texts of the look and the image speaks of a shield on the start button (git grep).

### LO-49 In KDE's calendar field the chosen day is white on very pale blue in the light look

low, rare, shown by a run, new since 0.1.10

- **When:** Light look. Open KDE's calendar field (the date of a search, 'kdialog --calendar').
- **What happens:** The chosen day has a contrast of 1.36:1 and can hardly be read in the grid. The date also stands in the field below the calendar.
- **Smallest repair:** Add KDE's date table to the names in Adapt::colors(), or keep the strong accent as the ground when the calling widget is not an item view.
- **Test:** UNIT: a KDatePicker drawn offscreen with the style, light and dark; the chosen day has at least 4.5:1.
- **Seen in:** a run, 'kdialog --calendar' in the light look (cal.png): the chosen day is white letters on (207, 222, 243); computed 'chosen day 1.36'. Cause, from reading 0001-tgos.patch: the ground of a chosen row became the thin accent (Tone::Row, around line 2904), and Adapt::colors() (around line 4164) sets HighlightedText to the text's color only for QAbstractItemView and KItemListContainer, while this table still writes in white. KI-610 names the same widget in the page Date & Time, but only its red Sundays. The dark look and that page were not run.

### LO-51 The old song's cover stays beside the new title while the picture server does not answer

low, rare, shown by a run, 0.1.10 has it

- **When:** The cover of the next song is on a web server that takes the connection and never answers.
- **What happens:** The next song's cover is on a web server that takes the connection and does not answer. The old cover stays beside the new title for as long as the loading lasts (seen for 20 seconds).
- **Smallest repair:** Start a timer of about 2 seconds when the source changes. If the status is still Loading then, show the program's sign until the picture is ready.
- **Test:** UNIT: Cover.qml in plasmawindowed (offscreen) with such a local server and the loopback up; 'there' is false after 3 s.
- **Seen in:** Cover.qml:25 and :29 (retainWhileLoading). Run of the repository's Cover.qml in plasmawindowed with a local server that takes the request and never answers: 'the server was asked: GET /cover.png', then at 2, 5, 10 and 20 s 'status Loading, there true, painted 64', so the old picture stays; a refused connection gives 'status Error, there false'. KDE's AlbumArtStackView.qml:73 of the base also returns while the new picture is loading, so 0.1.10 keeps the old cover too (read). In the kit's desktop the loopback is down, and there the sign came at once ('Network unreachable', rf3-B/b1-hang3.png).

### LO-54 A native Wayland program that starts full screen and then becomes a window stands in the corner, and partly outside when it grows

low, rare, shown by a run, 0.1.10 has it

- **When:** A native Wayland program starts full screen, then changes to a window, then makes it larger.
- **What happens:** KWin has no earlier place for such a window, puts it at the top left corner of the screen, and lets it grow to both sides, so its left part ends outside the screen. The title bar stays in reach and the window can be moved; X11 programs, among them Windows games through Xwayland, are not affected, and it is KWin's own behavior in 0.1.10 too.
- **Smallest repair:** Draft a report for KWin in docs/upstream: use the normal placement in that branch in place of the corner. No script of our own.
- **Test:** UNIT: the kit with NOSHELL=1 and a GTK window that starts full screen, unfullscreens and resizes; x and y are not below 0. Real hardware: one SDL 3 game on Wayland.
- **Seen in:** a run with a GTK 3 window that starts full screen, leaves it after 3 s and asks for 1280x720 after 7 s: geo=0,0,1920,1080, then 0,0,800,680, then -240,0,1280,760. KDE's base does the same (h-rlobAk: -240,0,1280,748). As an X11 program it is right (h-rlobI: 560,200,800,680, then 560,200,1280,760). KWin 6.8.4 src/xdgshellwindow.cpp, XdgToplevelWindow::setFullScreen, the branch with the comment 'the window was first shown already fullscreen' puts it at the top left. No game was tried.

### LO-55 A long drop-down list opened with the keyboard shows no sign that it goes on until it moves

low, rare, shown by a run, new since 0.1.10

- **When:** Open a long list with the keyboard, or with the pointer elsewhere (time zones, encodings).
- **What happens:** With the pointer elsewhere, a list of 70 entries opens with ten entries and no mark for scrolling. The mark comes as soon as the arrow keys move the list or the pointer is over it.
- **Smallest repair:** In Marks, show the mark when the bar's area is shown and the bar has a range, and start the same timer of one second as after scrolling.
- **Test:** UNIT: a QComboBox with 70 entries opened with the keyboard, the pointer outside: the first picture holds a mark, and one after 2 s does not.
- **Seen in:** Run refa1: kdialog --combobox with 70 entries, opened with the space bar and the pointer in the corner of the screen: ten entries and no mark 0.25 s and about 1 s later (cb1.png, cb2.png). After twelve presses of the down key the list moved and the mark was there (cb3.png), so 'until the pointer is over the list' is wrong. tgosmarks.cpp: valueChanged and Enter show the mark, and an opened list calls neither. The header says this is meant: 'there while the pointer is over the list or somebody scrolls'.

### LO-56 After the program behind the bar crashes, unseen notices are gone without a sign

low, rare, shown by a run, 0.1.10 has it

- **When:** A notice was missed and the bell shows it. Then the program behind the bar crashes or is started again.
- **What happens:** KDE keeps the notices only in the memory of the program behind the bar. After a crash and its new start the bell is gone and the list says 'No unread notifications'.
- **Smallest repair:** Smallest step: add this consequence to the record about crashes of the bar (KI-479). A repair would keep the unread notices in a file under XDG_RUNTIME_DIR and show them again after a new start in the same session.
- **Test:** UNIT with the kit: notify-send with desktop-entry and -t 1500, wait for the bell, end the test's own plasmashell with SIGSEGV, start it again; the bell is there, or a line says that earlier notices were lost.
- **Seen in:** a run. After an unseen notice the bell was there (n4-bell.png). 'kill -SEGV' on the test's own plasmashell ('Segmentation fault plasmashell --no-respawn'), then a new start: no bell (n5-after.png), and the list said 'No unread notifications' (n6-list.png). Store.qml reads KDE's list in the same process and writes nothing to disk. KI-479 names only that the bar is gone for about two seconds. That 0.1.10 has it too is read, not run: its base is the same and KDE's service for notices lives in the same program.

### LO-57 Searching the clipboard makes the desktop hang briefly at each letter when it holds texts of many megabytes

low, rare, shown by a run, new since 0.1.10

- **When:** Copy a text of 10 MB a few times. Press Meta+V and type three letters.
- **What happens:** Each letter of a search goes through the whole of every entry in the desktop's main thread. With four texts of 10 MB one letter stopped the desktop for 0.11 to 0.16 seconds; with texts of 200 KB nothing was felt.
- **Smallest repair:** Search only the first 20,000 letters of an entry and start about 100 ms after the last letter.
- **Test:** UNIT: four texts of 10 MB, type three letters, the longest answer of GetServerInformation stays below 50 ms on a quiet machine.
- **Seen in:** Own runs with four texts of 10 MB, three letters, the longest answers of the notification service. Log of the run: 'opening longest [17, 20, 39, 48, 92]', 'three letters longest [10, 12, 115, 124, 157]' ms. Log of the run: 'opening [7, 7, 14, 21, 30]', 'three letters [5, 8, 113, 124, 155]'; with 200 KB 'three letters [10, 11, 11, 15, 16]'. So 536 ms for the opening and 3.1 s for the search did not come again in two runs and were most likely the busy machine; both values stay below 250 ms. Code: Board.qml finds() does toLowerCase().includes() over the whole text of each row at each letter. More or larger entries would take longer in proportion (reasoned, not run).

### LO-58 The Dark Mode switch does nothing any more while its helper hangs

low, rare, shown by a run, new since 0.1.10

- **When:** plasma-apply-lookandfeel does not end. (Made with a stand-in; no real cause was seen.)
- **What happens:** plasma-apply-lookandfeel does not end (made with a stand-in; no real case was seen). The switch moves, goes back after 8 seconds, and later presses start nothing until the helper ends or the person signs in again.
- **Smallest repair:** End the helper with 'exec timeout 20 plasma-apply-lookandfeel ...' in dark-mode, so that a later press starts it again.
- **Test:** UNIT: a sleeping plasma-apply-lookandfeel in PATH; dark-mode ends by itself, and a press after that starts it again.
- **Seen in:** org.kde.plasma.volume/contents/ui/main.qml:170-184: next() starts nothing while 'doing' is set, and only the end of the program clears it. Run rf3-A with a sleeping stand-in for /usr/libexec/tgos/dark-mode: presses at 01:31:11, 01:31:25 and 01:31:37 gave one start (01:31:12). The switch moved, went back and moved again (d1 to d3.png). After the stand-in was ended, the next press started it again (01:31:41). No real cause for a hang is known.

### LO-59 The browser's place in the bar is gone for good after one login in the older version without a browser

low, rare, shown by a run, new since 0.1.10

- **When:** No browser is installed. Sign in once in 0.1.10, then go back to the new version.
- **What happens:** With no browser installed, one login in 0.1.10 makes Plasma save the bar without the browser's place. Back in the new version the mark ~/.config/tgos/browser says that the place was already given back, so it does not return, also when a browser is installed later; it can be pinned by hand.
- **Smallest repair:** Let look-is-gone.sh, which runs in the older version, remove ~/.config/tgos/browser when the bar's launchers= still begins with preferred://browser.
- **Test:** UNIT: a home with the mark and the full list, look-is-gone.sh, the list without the browser, then tgos-look.sh; the entry is back.
- **Seen in:** Run refC-24b on the plain base without a browser: a bar that began with preferred://browser is saved as 'launchers=preferred://filemanager,applications:steam.desktop,...'. tgos-look.sh in the look's root with zz.tgos.Browser.desktop beside it: the first login creates the mark, a second run with the shorter list leaves it as it is, and the same run without the mark writes 'launchers=preferred://browser,preferred://filemanager,...'. Cause: tgos-look.sh:26-30. UI-26 and LK-10 cover only the first login.

### LO-60 If NetworkManager restarts while a Wi-Fi password is half typed, a press outside no longer closes the status panel

low, rare, shown by a run, new since 0.1.10

- **When:** A Wi-Fi password is half typed when NetworkManager restarts. Then press anywhere outside the panel.
- **What happens:** The line with the password is thrown away with the service, the text is gone, and `typing` stays true. The panel then stays above other windows until Escape or a press on its button, after which all is right again.
- **Smallest repair:** Add Component.onDestruction: if (typed) { page.panel.status.typing = false } to the row in NetworkPage.qml.
- **Test:** UNIT with the base's Plasma: the row with half a password, then the model null; `typing` must be false. VM with mac80211_hwsim: type half a password, restart NetworkManager, press on the desktop; the panel closes.
- **Seen in:** NetworkPage.qml:88 is the only place that writes `typing` from a row; main.qml:46 has hideOnWindowDeactivate: !typing; Panel.qml:70-80 clears it only when the panel closes; main.qml sets `there` false when the service leaves the bus, and the list then gets the model null. Run r8-60 with the real Rows.qml and Fold.qml, the delegate's lines for `typed` copied, and the model set to null as the page does: 'typed half a password: typing true', 'row destroyed Net 1 typed true', 'the service is gone, rows 0 typing true', 'the service is back, rows 2 field has [] typing true', 'the row was closed, typing true'. Not run: the whole panel with a real NetworkManager; that a press outside does not close it follows from main.qml:46. SM-15 and SM-25 are other cases.

### LO-61 Without a bar, notices stand in the top left corner, and from the next sign-in on none comes at all

low, rare, shown by a run, 0.1.10 has it

- **When:** Remove the only bar. A notice comes.
- **What happens:** After the only bar is removed, notices come at 0,0 without a margin until the desktop program ends. After its next start nothing offers the service for notices: programs that send one wait for more than half a minute and nothing is shown, which by the same service also holds for TGOS's own warnings; KDE without the look does the same.
- **Smallest repair:** In Popup.qml use the corner and margin of the screen while Globals has no plasmoid. For the next sign-in, let the part of the look that always runs take the notice service when no bar has it, or say in the help page how to get the bar back.
- **Test:** UNIT: remove the bar with a script, notify-send, read the window's place; then start plasmashell again without a bar and ask NameHasOwner for org.freedesktop.Notifications.
- **Seen in:** a run: with the bar the notice is at 916,8; after the only bar was removed at 0,0,356,83 (nobar-notice.png). KDE's base: 0,0,332,81 (h-rlobG, nobar.png). KDE's Globals.qml, positionPopups returns at once without a plasmoid. New in run h-rlobJ: after plasmashell was started again without a bar, NameHasOwner org.freedesktop.Notifications answers (false,), and notify-send was still waiting after 35 s with no window on the screen; h-rlob19b and KDE's base (h-rlob19k) also ended with 'notify-send rc 124' after 5 s.

### LO-62 The time of another city is an hour wrong for one hour on the evening before summer time begins

low, rare, shown by a run, 0.1.10 has it

- **When:** A PC in Berlin with Tokyo added to the clock, on March 27, 2027, at 18:19.
- **What happens:** While the other city's time falls into the hour that is skipped here that night, the clock's panel shows it an hour too late: Tokyo from 18:00 to 19:00 in Berlin. After that hour it is right again. It happens once a year, and only to somebody who has added a city.
- **Smallest repair:** Work the text out from the present moment and the zone's offset, or format the time in that zone in the C++ part, instead of formatting a date that was moved into local time.
- **Test:** UNIT: TZ=Europe/Berlin with the clock at 2027-03-27 17:19 UTC: Tokyo shows 02:19 Sun; the same for a city on the evening before the clocks go back.
- **Seen in:** Run refa4b: TZ=Europe/Berlin, the desktop's clock at 2027-03-27 17:19 UTC, Tokyo added: the clock's panel says 'Berlin 18:19' and 'Tokyo 03:19 Sun'; date(1) says 02:19 JST. digitalclock main.qml:45-49 formats zone.dateTime with Qt.locale().toString(), as a local time that does not exist that night. KDE's own clock in the base formats the same kind of value the same way (strings of org.kde.plasma.digitalclock.so, formatTime()), so 0.1.10 should have it too (read, not run).

### LO-63 A copied picture that was too large to keep shimmers in the clipboard as if it were still loading

low, rare, shown by a run, new since 0.1.10

- **When:** The clipboard is set to keep pictures (off by default). Copy a picture of 9000x9000 and press Meta+V.
- **What happens:** With saving of pictures on (off by default), a picture above Qt's limit of 256 MB, such as 9000x9000, is stored empty. Its place in the list shimmers as long as the list is open and never says that the picture was not kept.
- **Smallest repair:** In Entry.qml show the Skeleton only while the picture is loading and its size is known; otherwise show a still sign for a broken picture.
- **Test:** UNIT: the picture part with imageSize 0x0 and with a file that cannot be read; no animation runs after 2 s.
- **Seen in:** a run with saving of pictures turned on: a picture of 900x900 shows, one of 9000x9000 is a gray placeholder (p1.png to p3.png, its shade goes 198, 200, 204 to 200, 202, 205). shell.log: 'QImageIOHandler: Rejecting image as it exceeds the current allocation limit of 256 megabytes' and 'Entry.qml:164:9: QML Image: Error decoding'. The shell used 73 ticks (0.73 s) in 4 s with the list open and 0 ticks with it closed, drawn by the processor on a shared machine and without a baseline for an open list. Cause: Entry.qml shows Skeleton while shot.status !== Image.Ready, also for an error or an unknown size, and Skeleton.qml repeats without end while it is visible.

### LO-64 With title letters of 18 pt, a window about 60 points wide shows no close button

low, rare, shown by a run, new since 0.1.10

- **When:** Letters of 18 pt and a window about 60 points wide.
- **What happens:** The buttons grow with the letters, and one that finds no room is left out, the close button too. At 18 pt a window of 60 points had none and one of 74 points had it; a right click on the title bar still offers Close, and Alt+F4 closes the window.
- **Smallest repair:** In placeButtons(), never leave out the close button: make it as narrow as the room that is left.
- **Test:** UNIT: title letters of 18 pt, a window 60 points wide; a press at the right end of its title bar closes it.
- **Seen in:** Own runs. the picture narrow.png (18 pt): windows of 60, 74, 120 and 300 points; only the first has no button, and a press at the right end of its bar did not close it (it is still in the list). a run: menu.png shows 'Close  Alt+F4' after a right click on that bar, and after Alt+F4 the window is gone ('after Alt+F4: 0'). So 'cannot be closed with the mouse' is wrong. By the sums in frame.cpp placeButtons() the close button fits from about 72 points on at 18 pt, and at the standard 10 pt a window of 60 points still has room for it. No ordinary program with so narrow a window was found.

### LO-65 With large letters the window for a Windows program cuts the searched name off its button

low, rare, shown by a run, new since 0.1.10

- **When:** Letters of 16 pt or more. Double-click an .exe file.
- **What happens:** With letters of 16 pt or more somebody opens an .exe file that TGOS does not know. The button reads 'Search the Store for “…', also for a name of four letters; it still searches for the right name, which the person sees in the Store.
- **Smallest repair:** Give the button a label that wraps, or put the two buttons one above the other when they do not fit in one row.
- **Test:** UNIT: the window at 16 and 22 pt with a name of 20 letters; the button's label is not ellipsized (Pango layout is_ellipsized is false).
- **Seen in:** packaging/apps/files/usr/libexec/tgos/small-window:26 (can_shrink=True) with two buttons in one row. Run rf3-B with open-installer: at 16 pt the button reads 'Search the Store for “…' for 'Paint Tool Professional' (exe-16.png) and for 'Acme' too (short-16.png), and at 22 pt 'Search the St…' (exe-22.png, short-22.png).

### LO-66 Alt+Tab shows an almost empty card for a window that is only a few points large

low, rare, shown by a run, new since 0.1.10

- **When:** A program with a helper window of 1x1 point that is in the list of windows.
- **What happens:** A program with an ordinary window of about one point gets a card with a thin line in place of a picture. Its name and its small icon stand below, so it can still be told apart.
- **Smallest repair:** In Card.qml show the 48 point icon also when the picture is narrower or lower than about 32 points, and hide the picture then.
- **Test:** UNIT: open a 1x1 window, hold Alt+Tab, look at the picture of its card.
- **Seen in:** Run refC-66: a GTK window of 1x1 ('Tiny helper', geo=959,493,1,41 with its frame); tab.png shows the chosen card with one thin vertical line, the small icon and the name. Card.qml:51-52 makes the picture never larger than the window, and Card.qml:46 shows the large icon only for minimized windows. No real program with such a window was looked for.

### LO-68 Two copies within a few thousandths of a second can leave an empty line in the clipboard list

low, rare, shown by a run, 0.1.10 has it

- **When:** A program copies one text and replaces it with another within about 50 ms, or the PC is so busy that the first text was not read yet.
- **What happens:** When a program replaces its text before KDE's Klipper has read it, Klipper sometimes stores an entry without text, and TGOS's list shows it as '…'. The newer text is always there and is what Ctrl+V pastes; at 20 ms and more it did not happen here, so it needs a very fast program or a very busy PC. KDE's own Klipper in 0.1.10 stores the same empty entry.
- **Smallest repair:** Let the filter of the list in Board.qml leave out entries of the type text whose text is empty.
- **Test:** UNIT: a GTK program that copies twice 1 ms apart, thirty times; the list shows no line for an entry whose text is empty.
- **Seen in:** Runs a run (look) and h-rlobG (KDE's base): one GTK program copies two texts, then asks Klipper for getClipboardHistoryMenu. 1 ms apart: one empty line in 10 pairs in both, and in the look the first text was missing in five more pairs. 3 ms apart (base): no empty line in 10. 20 and 50 ms apart (look): 20 of 20 pairs right. Ten pairs of wl-copy with 50 ms between: no empty line, one first text missing. packaging/look/files/usr/lib64/qt6/qml/org/tgos/clipboard/Entry.qml:93 draws an empty text as '…'. TGOS changes nothing in Klipper itself.

## Checked, and nothing to do

- LO-52 A maximized window pulled down with a very quick flick can jump to its old place (KWin, with any window frame) (not ours): Runs refC-52 (TGOS's frame) and refC-52k (TGOS's frame file removed, KDE's Breeze): 10 pulls each from (1500,12) to (1500,300) in 3 steps of 8 ms. In both exactly 1 of 10, the first one, ended at the old place (geo=640,254 and geo=640,286), the other 9 below the pointer (geo=1000,294); 4 of 4 with steps of 60 ms were right. 0.1.10 has the same base and so the same KWin.
- LO-53 KWin shows a program's question without its minimized window (not ours): Run r8-53 with GTK 4 windows in the base's KWin 6.8.4. Modal question, main window minimized: 'Main minimized=true', 'Question minimized=false active=true'; KWin never hides the question, Alt+Tab shows only it (tab-modal.png), and choosing it leaves the main window minimized. A question that comes after minimizing also stands alone, modal or not. Not as first reported: a question that is not modal
- LO-21 A program that wants attention does not bring a hidden bar over the full-screen window in use (handled): Two runs with panels().hiding = 'autohide'. a run: attention asked for 20 s behind an active full-screen window, and no picture shows the bar. a run with controls: without a full-screen window the bar comes out ('2-attention-no-full'). '5-film-active-attention | active=Film | Chat layer 2 ATTENTION < Other layer 2 < BAR layer 3 < Film layer 5 full', and the pixels at the b
- LO-69 A program that ends while its right-click menu is open leaves one error line in the log, and no menu (handled): Run refaA2 with one line of log added to onCompleted and onDestruction of ContextMenu.qml in a copy; menu open, then the program ended, two times of two: 'ContextMenu.qml:46: TypeError: Cannot call method 'toString' of undefined' and directly after it 'TGMENU destroyed'. The menu is made as a child of the button (main.qml:655-662, createObject(rootTask, ...)) and goes with it, and onDestruction di
- LO-67 KWin puts a window that cannot change its size into the corner when it is told to go full screen (not ours): Run r8-53, a GTK 3 window that cannot be resized and w.fullScreen = true from a KWin script: 'Fixed ... full=true canFull=true geo=0,0,1100,200', while a normal window beside it became 0,0,1920,1080. That is KWin 6.8.4 placing a client that keeps its size; packaging/look/build/frame/frame.cpp has no part in it (a full-screen window has no frame), and v0.1.10 has the same base, Bazzite 45.20261221.
