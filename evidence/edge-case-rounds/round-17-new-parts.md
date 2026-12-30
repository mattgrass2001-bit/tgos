# Round 17: the new parts of the developer build of 2026-12-29 (E-946)

### NB-12 "Send To" leaves out a plugged-in USB drive until somebody has opened it

medium, common, shown by a run, new since 0.1.10

- **When:** Plug in a flash drive or a card, do not open it, right-click a file, Send To.
- **What happens:** A flash drive that was plugged in and not opened stands in Files and on the card at the bar, but Send To shows only Desktop and Compressed Folder, without a word about the drive. After it was opened once it is in the list; memory cards in a built-in reader (mmcblk) and drives named steamgames are mounted by the base itself, so mainly USB sticks and disks are affected.
- **Smallest repair:** List a removable volume with a file system also when it is closed; on the press call StorageAccess::setup() and start the copy when setupDone comes without an error, else show its message.
- **Test:** UNIT (desktop kit) with evidence/clear-drives/tools/udisks.py: plug a drive that is not mounted, open Send To, choose it, and look for one Mount call in udisks.log and the file on the drive. Then a real stick once on a PC.
- **Seen in:** A run: e1.png has 32 GB USB, steamgames and My Passport in Files and on the card, and Send To has only two entries; e4.png, after a press on 32 GB USB, has a third entry '28.9 GiB Removable Media'. Code: packaging/look/build/filemenu/items.cpp:318 asks access->isAccessible(). That drives are not mounted when plugged in is intended (docs/tweaks.md:103). Correction to 'nothing mounts drives by itself': base usr/lib/udev/rules.d/99-steamos-automount.rules mounts mmcblk*, 99-framework-steam-automount.rules mounts sd* with the label steamgames. The entry 'plugged-in drives' is promised in packaging/look/README.md:153, not in the main README. Not in v0.1.10.

### NB-01 "Create Shortcut" on a Windows program makes a shortcut that only shows an error

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** Right-click setup.exe or a game's .exe in Files, choose "Create Shortcut" or Send To > Desktop, then open the shortcut.
- **What happens:** The shortcut runs kde-open, which refuses every .exe, so it shows KDE's box "For security reasons, launching executables is not allowed in this context." The .exe itself still opens: after KDE's question it goes to TGOS's window for Windows programs (D-533), or to a program that somebody has added for .exe files.
- **Smallest repair:** Take in pull request 423. At each join, list the branch tips that are not ancestors of the build.
- **Test:** UNIT (desktop kit): create the shortcut of an .exe on the desktop, open it, wait 8 seconds, expect the same as from the .exe. Then VM: the lab case the-menus-of-a-right-click of a6c20730f.
- **Seen in:** A run (a5.sh; x1.png, case.log): the build's makeShortcut wrote Exec=kde-open "file://~/g/setup.exe"; a double click on the desktop gave the window 'Error — KIO Client', and the same command by hand printed 'For security reasons, launching executables is not allowed in this context.' Code: packaging/look/build/filemenu/shortcut.cpp:301. `git merge-base --is-ancestor a6c20730f 598eb3a37` returns 1. With the repaired line 'kioclient exec' the same shortcut led on to the choice of a program (a run/x2.png).

### NB-02 An Xbox controller that was paired with Windows since then can't be paired again in the window "Add Bluetooth Device" until somebody forgets it in Settings

medium, now and then, shown by a run, new since 0.1.10

- **When:** Pair an Xbox controller or another low-energy mouse, keyboard or pad with TGOS, then pair it with Windows on the same PC (same adapter) or with another PC. Back in TGOS open "Pair Device...", put it into pairing mode and press its line.
- **What happens:** BlueZ still lists a low-energy device as paired, so the window only calls Connect, and BlueZ's answer for a key that no longer fits is not the one the window waits for. Every try ends with "It didn't answer. Keep it close, put it in pairing mode again", which can't help; the way out is "Forget" on the Bluetooth page of Settings, and the window does not name it. Classic Bluetooth devices are repaired as intended, and some mice take a new address at each pairing and are not affected.
- **Smallest repair:** When Connect fails for a device that is listed as paired and is heard right now, offer "Pair Again" on the failed page, which runs forget_first(). Do not forget it without a question, because a device that is only busy would lose its pairing.
- **Test:** UNIT: the fixture with the two real words, expect the offer and then RemoveDevice and Pair; let lab/bluetooth-stand-in.py answer them for one device. Real hardware: one Xbox controller, paired with TGOS, then with Windows, then with TGOS again, and keep bluetoothd's words.
- **Seen in:** Ran the program with the fixture of tests/test_look_bluetooth.py and a paired 'Xbox Wireless Controller'. Connect answered with 'Failed: br-connection-canceled' and with 'Failed: le-connection-abort-by-local', three tries each. Every try ended with "Couldn't add Xbox Wireless Controller", "It didn't answer...", and the calls to BlueZ were only ['RegisterAgent', 'StartDiscovery'], never RemoveDevice or Pair. Code: packaging/look/files/usr/libexec/tgos/add-bluetooth-device:143 and choose() (only 'connection-key-missing' leads to forget_first). That BlueZ gives these words is read, not run: BlueZ 5.87 device.c device_remove_connection answers ERR_BREDR_CONN_CANCELED while Connect waits, and att_connect_cb sets err = -ECONNABORTED, which error.c turns into le-connection-abort-by-local. In the kernel (net/bluetooth/hci_event.c, hci_encrypt_change_evt) a missing key on an encrypted link only disconnects and calls no mgmt_auth_failed, so bonding_status never becomes AUTH_FAILED for LE. The base's bluetoothd is 5.87. tests/test_look_bluetooth.py:321 uses 'le-connection-key-missing', which no code path read here gives for this state. GL-44 (round 11) records only that such a device must be paired anew and that no document says so.

### NB-03 A shortcut to a renamed or moved text opens an empty page, and saving there makes a second file

medium, now and then, shown by a run, new since 0.1.10

- **When:** Send To > Desktop for ~/docs/story.txt, then rename or move the file, then double-click the shortcut. The same with a folder, or with a folder on a stick that is out.
- **What happens:** Send To > Desktop makes a plain link; after the text was renamed or moved, a double click opens an empty page in the Code Editor (it hints "New file"), and Ctrl+S writes a new file under the old name beside the real, renamed one. For a folder KDE's "Choose Application" window comes instead; nothing is lost or overwritten, and its box "Set as default app to open Unknown files" is unchecked, so a default changes only if the person checks it.
- **Smallest repair:** Make a starter (.desktop with kde-open and the full address) for documents and folders too: in a run kde-open on a missing file opened a window "Error" and said "The file or folder ... does not exist." and opened nothing. That gives up what D-580 rejected it for (other programs then open the starter's text), so otherwise check the link's target before the desktop and Files open it; correct D-580's sentence in any case.
- **Test:** UNIT (desktop kit): Send To > Desktop for a text and a folder, rename both, double-click, type, Ctrl+S; the target's folder must have no new file, and a message with the old path must be on the screen.
- **Seen in:** A run (case.log, b7.png, b8.png, b9.png): link 'story - Shortcut.txt -> ~/docs/story.txt', target renamed to novel.txt, double click gives the window 'story - Shortcut.txt — Code Editor' (kate -b ...). After typing abc and Ctrl+S the folder holds novel.txt (14 bytes) and a new story.txt (4 bytes). The folder's shortcut gives "Choose an application to open 'Mods - Shortcut'". Code: packaging/look/build/filemenu/shortcut.cpp:295-296 makes the link and nothing looks at the target later. docs/decisions.md:10519 (D-580, "a link opens nothing once its target is gone") is wrong for a text. Not in v0.1.10: packaging/look is not there. Not run: a stick that is out, and "Link Target Not Found".

### NB-04 If TGOS Security is open but minimized or behind another window, a press on a warning does not bring it forward

medium, now and then, shown by a run, new since 0.1.10

- **When:** TGOS Security is open and minimized or behind another window. Press a notice that leads to another of its pages (for example updates).
- **What happens:** The page changes inside the window that stays hidden, its icon in the bar is marked orange, and the notice is gone. It needs TGOS Security to be open already; when it is closed, the press opens it in front.
- **Smallest repair:** In Ways.go(), case "page": after the command also raise the window if there is one already, through the list of windows as start() does, but without starting a second copy. Tried in a copy: minimized and behind both gave 'org.tgos.Dashboard active=true minimized=false', and the first start stayed one program.
- **Test:** UNIT (desktop kit): open the dashboard, minimize it, press a notice with x-tgos-opens:updates, ask KWin whether org.tgos.Dashboard is active and not minimized; the same with another window in front.
- **Seen in:** Log of the run (kit, real KWin/Plasma, one press through one connection). TGOS Security minimized, notice with x-tgos-opens:updates pressed: 'STATE B org.tgos.Dashboard active=false minimized=true attention=true'. Behind another window: 'STATE E org.tgos.Dashboard active=false minimized=false attention=true'. The started line says 'dashboard --page updates token=none'. B.png: no window comes, the icon in the bar is marked orange, the card is gone. Control in the same run: a notice that goes through Ways.start() gave 'STATE D ... active=true minimized=false'. Code: packaging/look/files/usr/lib64/qt6/qml/org/tgos/notices/Ways.qml:86 (engine 'executable', no token), src/tgos/dashboard/app.py run() and on_activate() (present() without a token). Not in docs/known-issues.md or evidence/notice-clicks/README.md. Ways.qml is not in v0.1.10.

### NB-05 Pressing a second warning about the same page does nothing while TGOS Security from an earlier notice is still open

medium, now and then, shown by a run, new since 0.1.10

- **When:** Press a notice that leads to a page (update, disk, a crash), leave the window open, minimized or behind, then press another notice that leads to the same page.
- **What happens:** TGOS Security was opened by a press on a notice and is still open behind another window, and a second notice for the same page is pressed. The notice goes away and nothing else happens: no window comes forward, and there is no sign in the bar.
- **Smallest repair:** Start it so that the source ends at once, for example `setsid -f tgos-dashboard --page X >/dev/null 2>&1`, and bring the open window to the front, because a second start today only gives the orange sign. Do not call disconnectSource first: it would end the open window.
- **Test:** UNIT in the desktop kit: two notices with x-tgos-opens:problems, the dashboard's window covered between the two presses. The log of starts must have two lines, and the window must be active after the second press.
- **Seen in:** packaging/look/files/usr/lib64/qt6/qml/org/tgos/notices/Ways.qml, go(): `runner.connectSource("tgos-dashboard --page " + what)` then `return true`; disconnectSource runs only in onNewData, that is when the dashboard's process ends. A run (desktop kit, UNIT, the real dashboard behind a wrapper that logs each start): three presses on notices with x-tgos-opens:problems while the window was open and covered gave one single line, `02:54:23.208 dashboard --page problems`; each notice left the screen (cards 1 to 0), the dashboard stayed `active=false`, and the picture b1.png has no orange sign in the bar. With the dashboard closed first, the press opened it at once (`02:55:00.988`). A press for another page (updates) did start a second process, `02:54:52.036` to `02:54:53.382 ended`, but the window only got the orange sign and stayed behind (b2.png).

### NB-08 After Esc closes a program's menu in Start, the next right click on the same program opens the start button's menu

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** Open the start menu, right-click a program's tile, close that menu (Esc, or a press beside it), and right-click the same tile again.
- **What happens:** The tile's menu opens during the press, so the tile never gets the release, and Esc does not clear that state. The next right click on that tile opens the start button's menu ("Shut Down or Sign Out", Edit Applications, Show Panel Configuration); the right click after that is correct again.
- **Smallest repair:** Take the change of Entry.qml and Game.qml from 785078c52: open the menu in onClicked instead of onPressed. It was tried here and works.
- **Test:** UNIT (desktop kit, one Fake() for the whole case): right click, Esc, right click on one tile and on one recent game; the second menu must hold "Create Desktop Shortcut".
- **Seen in:** Runs with ONE open pointer connection and presses of 0.12 s and 0.5 s: a run a1 (tile's menu), a2 (tile stays dark after Esc), a3 (start button's menu), a4 (third click correct); again in a run d3 and a run e6. One limit: after closing the menu with a press beside it (a run b2, b3), with a second right click (a run e1, e2), with a right click on another tile (e3, e4) or by choosing an entry (a run d1, d2), the right menu comes. A left click after Esc starts the program (a run c2). So only Esc leads there, and "common" is overdrawn. Cause: Entry.qml:114 calls menuWanted in onPressed; Game.qml has the same line for games (read, not run). With Entry.qml and Game.qml of 785078c52 in the same run the tile's own menu comes (a run e6). v0.1.10 has no such file. No record on dev names it; the branch's evidence/right-click-menus/README.md does.

### NB-11 A shortcut to a program asks each time when it is opened in Files, and one to a Windows program (.exe) then ends in an error

medium, now and then, shown by a run, new since 0.1.10

- **State:** stays as KDE has it, on purpose (KI-730)
- **When:** In Files right-click Game.exe or tool.sh, "Create Shortcut", then double-click "Game - Shortcut.desktop" there. Or "Pin to Start" a script or a program and press the tile.
- **What happens:** In Files the starter gets KDE's question for files that can run, with "Open with Code Editor" as the highlighted button; a script's pinned tile in the start menu asks too. On the desktop the starter of a script runs without a question; the starter of an .exe uses kde-open, which refuses every program, so "Launch" shows an error.
- **Smallest repair:** Use "kioclient exec" in the place of kde-open for what can run (pull request 423 does this). For the question: open starters that carry X-TGOS-Target without it, or say in D-580 that Files asks, and pin a starter in the place of the bare file.
- **Test:** UNIT (desktop kit): "Create Shortcut" for a script that writes a line and for an .exe with a registered program; open each in Files, on the desktop and from the pinned tile; expect the line or the program, and no error.
- **Seen in:** Runs in the desktop kit. A run: "Create Shortcut" for tool.sh made 'tool - Shortcut.desktop' (mode 0755); a double click in Files gave "What do you wish to do with this file?" with Launch, Cancel, and "Open with Code Editor" in blue (a2.png). Cancel has the keyboard focus, so Return starts nothing. The same starter on the desktop ran at once ('SCRIPT ran: ~/g/tool.sh'). A run p3.png: the pinned tile of tool.sh asked the same question. A run g2.png: for Game.exe, after "Launch", came "Error - KIO Client: For security reasons, launching executables is not allowed in this context." Code: packaging/look/build/filemenu/shortcut.cpp makeShortcut (Exec=kde-open for an .exe), items.cpp pin() (pins the bare file). D-580 says a starter that TGOS makes is allowed to run. KI-671(b) covers only the question for the .exe itself.

### NB-23 An open encrypted drive shows its size in place of the name that its owner gave it

medium, now and then, shown by a run, new since 0.1.10

- **When:** A stick or disk with a password and a name (for example "Backup", made in Disks: the name is inside, the closed container has none). Enter the password and look at Files.
- **What happens:** A LUKS stick whose volume is named "Backup" is unlocked. Files calls it "32 GB USB" everywhere, the same as any other stick of that size, where the base shows "Backup", so the person can take one drive for the other.
- **Smallest repair:** For an open container, take the label of the volume inside it (in Solid, the device whose parent is the container) as the name, and put size and kind in the second line.
- **Test:** UNIT with the made-up UDisks2 (container plus inner volume with the label "Backup", and a second plain stick of the same size), then a VM with a LUKS stick made in Disks.
- **Seen in:** image/files/usr/libexec/tgos/tgos-drive-names gives the LUKS container UDISKS_NAME="<size> USB" because the container has no label of its own, and image/files/usr/lib/udev/rules.d/85-tgos-drives.rules:10-11 hides the opened volume (UDISKS_IGNORE=1 for dm-* CRYPT-LUKS and BITLK). A run, picture enc.png (desktop kit, UNIT, made-up UDisks2 with the inner label "Backup"): the window's title, the location bar and the list all say "32 GB USB", "21 MB free"; a second plain stick stands below with the same name. A run with the base's own list and no names from TGOS: title "Backup - Files" and a line "Backup", beside "28.9 GiB Encry...".

### NB-30 A desktop shortcut to a hidden folder such as .minecraft is reported as created but cannot be seen

medium, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** Show hidden files, right-click .minecraft, .local or .steam, Send To > Desktop. Or a game whose name begins with a dot ('.hack//G.U.').
- **What happens:** The shortcut keeps the leading dot of the folder's name, so it is itself a hidden file and no icon appears, while the message says "Shortcut created on the desktop". Each new try adds another invisible one; nothing is lost.
- **Smallest repair:** In freeName() take the leading dots off the name, with a fixed word when nothing is left, as the drafted branch does.
- **Test:** UNIT (desktop kit): Send To > Desktop for .minecraft; no new name in ~/Desktop begins with a dot, and the icon is in the picture. The same with makeGameShortcut and the name '.hack//G.U.'.
- **Seen in:** A run (case.log, h3.png, h4.png): after two presses the desktop's folder holds '.minecraft - Shortcut' and '.minecraft - Shortcut (2)', the message was shown both times, and no icon is on the desktop. Code: packaging/look/build/filemenu/shortcut.cpp:293 (name) and freeName() :80-97, which keeps dots. A game whose name begins with a dot takes the same way (makeGameShortcut, :338 onward): read, not run. A repair is drafted in pull request 423 (freeName takes the dots off) and is not in 598eb3a37. Not in v0.1.10.

### NB-33 After pairing, the window says "From now on it connects by itself" although connecting has just failed

medium, now and then, shown by a run, new since 0.1.10

- **When:** Pair works and Connect is refused: the headphones are busy with a phone, the page times out, or the device has nothing usable.
- **What happens:** The device is paired and trusted but not connected. The window's title says "is paired" instead of "is connected", the text below says that it connects by itself, and only Done and Add Another are offered.
- **Smallest repair:** For connected=False use another text, for example "It isn't connected yet. Turn it off and on, or disconnect it from your phone, then choose Connect.", with a Connect button that calls Device1.Connect again.
- **Test:** UNIT: in tests/test_look_bluetooth.py let Pair succeed and Connect fail, and check the text and the button; lab/bluetooth-stand-in.py needs a device whose Connect fails. Then real headphones that are busy with a phone. Script: a run/test_zz_nb33.py.
- **Seen in:** Ran the program with the harness of tests/test_look_bluetooth.py: Pair answered, Connect refused with br-connection-page-timeout, br-connection-busy and br-connection-profile-unavailable. Each time: `PAGE done ('Old Headset is paired', 'From now on it connects by itself.', ('Done', 'close'), ('Add Another', 'look'))`, and no second try is waiting. Code: packaging/look/files/usr/libexec/tgos/add-bluetooth-device:317-322, the text is fixed whatever `connected` says. tests/test_look_bluetooth.py:191-196 holds only the title "is paired".

### NB-34 With two Bluetooth adapters the pairing window listens on the first one only and doesn't say so

medium, now and then, shown by a run, new since 0.1.10

- **When:** The mainboard has Bluetooth (often without its antenna) and a USB dongle is plugged in; both are on.
- **What happens:** The mainboard's Bluetooth and a USB dongle are both on. The window searches with hci0 only, so a device that only the dongle hears never appears, and nothing says which adapter is in use.
- **Smallest repair:** Start the search on every adapter that is on and list the devices of all of them, each address once, with the adapter that hears it best.
- **Test:** UNIT with lab/bluetooth-stand-in.py and a second adapter hci1 that alone hears a device: it must be in the list. Real hardware: a PC with built-in Bluetooth and a dongle.
- **Seen in:** we ran the window in the real desktop with a stand-in for BlueZ: hci0 and hci1 both on, and a controller heard by hci1 only. The stand-in's log has 'hci0 StartDiscovery' and no search on hci1, and the window stayed at 'Looking for devices…' (the picture a34.png, bz.log). Code: add-bluetooth-device:41-44 (adapter_of takes the first by path among those that are on) and :50 (near leaves out devices of every other adapter). No text names the adapter. KDE's wizard, which 0.1.10 has, also asks for one adapter (bluedevil-wizard imports BluezQt::Manager::usableAdapter; read, not run), so this is not worse than before. Not shown: that sound stutters, or how well a mainboard's adapter without an antenna hears.

### NB-06 A shortcut to a folder on a mounted network drive that stops answering leaves the desktop without icons after the desktop program starts again

medium, rare, shown by a run, new since 0.1.10

- **When:** Folder on a mounted network drive (NFS, sshfs, rclone, or cifs from fstab): right-click, Send To > Desktop. Later the drive is off, and the person signs in or the desktop program restarts.
- **What happens:** "Send To > Desktop" makes a link. If the mounted server stops answering and the desktop program then starts again (sign out and in, or a crash), no icon appears until the server answers or the mount fails (about 50 s with errors after 10 s, without end when it never answers), and Files shows "Loading…" for the Desktop folder too, so the shortcut can't be removed there.
- **Smallest repair:** In makeShortcut() also ask for the file system of the target: for nfs, nfs4, cifs, smb3, 9p, autofs and fuse.* (not fuseblk) make a starter, as is done on drives without links. A USB drive under /run/media needs no change: once it is unplugged its link is only dead.
- **Test:** UNIT (desktop kit): a FUSE program that stops answering, restart plasmashell, count the icons; plus a unit test that a target on fuse.sshfs gets a .desktop file. Scripts: a run/fusehang.py, n06.sh. By reading and not run: smb:// folders opened in Files get a starter already, and after a restart of the PC with the server off an ordinary fstab mount is not there, so the link is only dead. v0.1.10 has no such menu entry; a link made by hand would hang KDE's listing there too.
- **Seen in:** Ran it twice in the desktop kit with this build's look and a FUSE file system of type fuse.sshfs at /mnt/nas. (1) Never answers, a run: Files > Send To > Desktop made `games - Shortcut -> /mnt/nas/games`. With the server off, the running desktop kept its 4 icons, also after F5. After plasmashell was restarted there were 0 icons in the pictures at 6, 14, 23 and 34 s, "Create New" was gray, the start menu worked, and Files on the Desktop folder stayed at "Loading…". (2) Every request fails after 10 s, a run: 0 icons up to 45 s, all icons back in the picture at 54 s. Code: packaging/look/build/filemenu/shortcut.cpp:169-178 asks only about the shortcut's own folder, :295-296 makes the link. Not in the known issues or the edge-case lists.

### NB-07 The second half of a TGOS installed on two disks stands in Files as a closed drive with an ordinary name

medium, rare, shown by a run, new since 0.1.10

- **When:** TGOS is installed across two disks (btrfs over both, IN-20). Both have the same file system id and the mount table names only one of them. Open Files.
- **What happens:** TGOS lies on two disks as one btrfs, and the mount table names only one of them. Files shows the system's drive and below it a second, closed '2 TB SSD', with nothing that says it is part of the running system.
- **Smallest repair:** In tgos-drive-names, take the label away only where the partition is the mounted one. Give any other partition with the running system's file system id UDISKS_IGNORE=1, or a name such as 'Part of TGOS'.
- **Test:** UNIT: tests/test_drive_names.py with two disks of one file system id that is / in fstab. Then VM: install across two disks, look at the list in Files, and try to format the second disk in Disks.
- **Seen in:** we ran image/files/usr/libexec/tgos/tgos-drive-names on a made-up /sys with two NVMe disks whose btrfs carry the same id (R, which is / in fstab) and the label tgos_fedora. Both nvme0n1p3 and nvme1n1p1 answered {'TGOS_DRIVE': '2 TB SSD', 'UDISKS_NAME': '2 TB SSD'}. Cause: lines 55-65, any partition whose id is / in fstab loses its label, and nothing checks whether it is the one that is mounted. Seen in Files of this build (the picture files.png, with a made-up udisks): '2 TB SSD, 250 MB free' and below it a closed '2 TB SSD'. places/patches/0001-drives.patch, systemFolderOf, only answers for a mounted path. Three things make it less likely. (1) The installer makes such a system only when two disks are marked, against the guide's advice (IN-20, medium and rare). (2) Read in the base, not run: udisks' Format calls bd_fs_clean with force=0 (udisksd at 52991 and 54168), which opens the disk with O_EXCL (libbd_fs bd_fs_wipe). By what is known of btrfs, not tried here, the kernel holds every member disk while the system runs, so erasing it from the running TGOS should be refused. (3) Pulling the disk out can be undone by putting it back. What is left is a person who takes the disk out for other use or erases it elsewhere. 0.1.10 has no such helper: it lists the second half as a closed drive too, but under the name tgos_fedora.

### NB-15 Pressing beside the field while a reply is being typed in a notice throws the text away

medium, rare, shown by a run, new since 0.1.10

- **When:** A notice with Reply (KDE Connect, a chat program): press Reply, type, then press the card's title.
- **What happens:** The press counts as a press on the notice: the program opens, the card leaves and the typed text is gone. The list keeps the message without the text; a notice with an action of its own is closed for good.
- **Smallest repair:** In Card.qml: `function open() { if (unsent) { wantsKeyboard(); return } if (ready && openable) { opened() } }`. Card.qml serves the corner and the list, so one change covers both.
- **Test:** UNIT (desktop kit): a notice with inline-reply, type, press the title; the text must still be there, in the corner and in the list. Script: a run/n15.sh. v0.1.10 uses KDE's own cards: there a press beside the field does nothing for a notice without an action of its own (KI-747); with one, KDE's code calls the action too (read, not run).
- **Seen in:** A run (s1.png). Without an action of its own: "hello" typed, the title pressed, `cards: 0`, KWrite started and in front, nothing was sent; the list has the message with an empty Reply. With an action of its own: `ActionInvoked (2, 'default')`, `NotificationClosed (2, 3)`, and the message is in no list. Code: Card.qml:68 open() doesn't look at `unsent` (Card.qml:43); Popup.qml:106-113 closes the card or puts it away; only the timer `leaving` (Popup.qml:194) looks at card.unsent.

### NB-38 "Paste Shortcut" of a program's or game's desktop icon makes a shortcut that opens the first icon's text and does not start it

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** Copy a game's or a program's icon on the desktop, right-click the desktop or a folder in Files, "Paste Shortcut", open the new shortcut.
- **What happens:** The clipboard gives KDE's address desktop:/NAME, the code does not turn it into the file's path, and so it makes a starter around the starter. A press opens the first icon's text in the Code Editor, where a slip and a save would change that icon; a document's shortcut still opens the document but has the ending in its name.
- **Smallest repair:** Take the local addresses at both places (KUrlMimeData::PreferLocalUrls). Pull request 423 has it in items.cpp; check that menus.cpp has it as well.
- **Test:** UNIT (desktop kit): copy a starter's icon on the desktop, "Paste Shortcut" on the desktop and in a folder in Files, double click each; the starter's command must run.
- **Seen in:** A run. A starter's icon copied on the desktop put 'file://~/Desktop/own.desktop' into text/uri-list and 'desktop:/own.desktop' into application/x-kde4-urilist. "Paste Shortcut" on the desktop made 'own.desktop - Shortcut.desktop' with Exec=kde-open "desktop:/own.desktop" and Icon=application-x-desktop. A double click opened 'own.desktop - Code Editor' (b3.png) and the starter's command did not run; the first icon itself ran it. Code: packaging/look/build/menus/menus.cpp and filemenu/items.cpp pasteShortcut() call KUrlMimeData::urlsFromMimeData without PreferLocalUrls; the line in shortcut.cpp with "desktop:/ is a folder too" expects mostLocalUrl() to help, and it does not for an address alone.

### NB-39 A drive mounted inside another account's private folder opens your own Home instead

medium, rare, shown by a run, new since 0.1.10

- **When:** A data drive is mounted by fstab inside another account's private folder (~anna/Games, 0700). Another person opens Files or a save window. The same whenever the mount point cannot be read.
- **What happens:** When fstab mounts a data drive in a folder such as ~anna/Games (home folders have mode 0700), another account's Files takes that drive for the system's drive: a press on it opens the person's own Home, the free space is that of the system, and Unmount is gray. The person can save files in Home and believe that they are on the drive; no file is lost.
- **Smallest repair:** In systemFolderOf() use the mount only when its mountPoint() is exactly the drive's own path (search the list for that path) and return an empty answer otherwise; the drive then keeps its folder and Files says that it may not be opened.
- **Test:** UNIT (desktop kit with made-up drives): a tmpfs from /dev/sdf1 at ~anna/Games, anna's folder 0700; press the line as another account: Files must not go to Home, and the free space must not be the system's.
- **Seen in:** A run (case.log: "pressed anna's drive: Home — Files", "stat: cannot statx '~anna/Games': Permission denied"; e2.png, e2m.png): '1 TB HDD' shows '250 MB free', the same as the system's '2 TB SSD', although the drive has 20 MB, and Unmount is gray. Code: packaging/look/build/places/patches/0001-drives.patch:19-41 (systemFolderOf) and :141; KIO 6.33 src/core/kmountpoint.cpp:641-683 (findByPath) falls back to the parent folder when the path cannot be read. Correction: it needs a folder above the mount point that the person may not enter AND that lies on the system's drive. A stick opened by another account under /run/media/anna is not hit, by reading: that parent is on a tmpfs, whose source does not begin with '/'. Not in v0.1.10.

### NB-42 Pressing a TGOS warning about a disk or a keyboard removes it from the screen and from the list, with the name of the device

medium, rare, shown by a run, new since 0.1.10

- **When:** "Two disks hold the same TGOS", "The disk ... is failing" or "Something that can type was plugged in while the PC was locked": press the warning to see more.
- **What happens:** Disks or USB Devices opens and the warning is gone from both places. The ones about two equal disks and a failing SATA disk come back at the next login; the one about a keyboard plugged in while locked does not, and the one about errors while reading or saving stays away for a week.
- **Smallest repair:** In Card.qml let `goesOn` also be true for a notice with x-tgos-opens that is urgent or has the timeout 0. Then a press opens the place and only the cross closes it. Urgency alone would miss the notice about errors while saving, which has urgency normal.
- **Test:** UNIT (desktop kit): a critical notice with x-tgos-opens:disks and a normal one with --expire-time=0; press each, open the list, both must be there. Script: a run/n15.sh. In v0.1.10 a press on such a notice does nothing, and it stays.
- **Seen in:** A run (s2.png, s3.png) with the hints of tgos-twin-disk:23, tgos-keyboard-notice:22 and tgos-disk-health:500: each warning pressed, `cards: 0`, and afterward none is in the list, not even when Disks failed to start ("Launching Disks (Failed)"). Code: Popup.qml:106-113 and List.qml:140 close whatever has no button (Card.qml:54). Correction: tgos-twin-disk says it again at each login, and tgos-disk-health notify (failing SATA disk) runs at each login. The keyboard warning is noted as told (tgos-keyboard-notice:22-23). "The disk ... couldn't save some data" is normal and not urgent, and is not repeated for 7 days (tgos-disk-health:78, :493, :498-500).

### NB-47 With "Show Desktop Icons" off, a file dropped where a hidden folder's icon stands goes into that folder

medium, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** Right-click the desktop, View, "Show Desktop Icons" off. Drag a file from Files to a spot where a hidden folder's icon stands.
- **What happens:** The icons are only made invisible, and the desktop still finds the icon at the pointer. A file that is moved there goes into a folder that nobody sees on the desktop; it is not lost and stands in Files under Desktop and that folder.
- **Smallest repair:** In desktop.py let safeItemAt() find nothing while the view is not visible: "let item = main.visible ? itemAt(x, y) : null", as pull request 423 does.
- **Test:** UNIT (desktop kit): with the icons hidden dropItemAt() gives -1 at a folder's place. VM with a real drag: the file lands in ~/Desktop.
- **Seen in:** A real drop cannot be finished in the kit, so the desktop's own function was asked. A run: a timer added to a copy of FolderView.qml called dropItemAt() with the place of the folder "Homework". With showIcons=false it still said 'DROPAT 56 45 icons visible: false row: 0 name: Homework', and 'row: -1 name: the desktop itself' for an empty place. main.qml onDrop passes that row to dir.drop() without a look at visible, and packaging/look/desktop.py only sets visible of FolderViewLayer. The record in pull request 423 saw the file go into the folder before its repair.

### NB-09 Pressing the notice of a plugged-in game controller opens Settings without a controller page

low, common, shown by a run, new since 0.1.10

- **When:** Plug in a controller by cable and press the notice "USB Device Detected".
- **What happens:** tgos-newest-usb recognizes the controller, and Ways.qml opens kcm_gamecontroller, which the base locks and tidy.py keeps locked. Settings comes up on its empty first page, or stays on the page that was open; nothing is lost.
- **Smallest repair:** In Ways.qml lead "controller" to "about kcm_usb" as for other devices, or drop the lock for this one page in tidy.py. Let nowhere() in check.py refuse a page that stands with =false under KDE Control Module Restrictions in etc/xdg/kdeglobals.
- **Test:** UNIT: compare every "settings" page in Ways.qml with the restrictions in the image's kdeglobals after tidy.py. Once in the desktop kit: the title of the window after the press.
- **Seen in:** A run rfQ7a (Log of the run, pictures a1.png to a3.png), with packaging/apps/tidy.py run on the base's kdeglobals as in the image: it leaves `kcm_gamecontroller[$i]=false`. tgos-newest-usb answers `controller`. After the press: `systemsettings|Settings` (an empty first page), and with Settings open at Mouse: `systemsettings|Mouse — Settings`. An account can't take the page back (its own kcm_gamecontroller=true still gave `systemsettings|Settings`); with the line removed from a copy of the settings the same command gave `Game Controller — Settings`. Ways.qml:35 names the page; packaging/look/check.py nowhere() looks only whether the .so file exists. The device and the notice were made up. Ways.qml is not in v0.1.10.

### NB-48 The card at the bar and "Send To" call an unnamed stick by another name than Files does

low, common, shown by a run, new since 0.1.10

- **When:** Plug in a flash drive without a name. Look at the card at the bar, at Files, and, once it is open, at Send To. For an encrypted stick also at the password window.
- **What happens:** A stick without a name of its own is "32 GB USB" in Files and in its window's title, but "28.9 GiB Removable Media" on the card at the bar and in Send To; an encrypted one is "28.9 GiB Encrypted Drive" on the card and has maker and model in the password window. Drives with a name have the same one everywhere, so somebody can mix them up only with several unnamed sticks.
- **Smallest repair:** Take StorageVolume::label() first and displayName() only when it is empty, in Send To and on the card, as the two branches do. The password window is KDE's own and can stay as a smaller rest.
- **Test:** UNIT (desktop kit) with udisks.py and the note UDISKS_NAME=32 GB USB: plug, open, and compare the words on the card, in Files and in Send To.
- **Seen in:** A run: e4.png has Send To's third entry '28.9 GiB Removable Media' beside '32 GB USB' in Files; e5.png has the title '32 GB USB — Files' beside the card '28.9 GiB Removable Media'; steamgames and My Passport read the same in both places (e1.png). The encrypted stick we only saw in the earlier picture the picture p0.png ('Lab Drive sdh' needs a password, card '28.9 GiB Encrypted Drive', list '32 GB USB'). Code: packaging/look/build/filemenu/items.cpp:319 (device.displayName()), the devicenotifier's Drive.qml:120, :126, :149 (deviceDescription), and only the list uses StorageVolume::label (places/patches/0001-drives.patch:57-62). Drafted in pull request 423 (Send To) and the next part of the drives (D-591, D-592) (card); neither is in 598eb3a37. Not in v0.1.10.

### NB-49 'Paste Shortcut' is gray at the first right click in a newly opened Files window

low, common, shown by a run, new since 0.1.10

- **When:** Copy a file on the desktop or in another window, open a new Files window, right-click its empty space.
- **What happens:** A file was copied in another window or on the desktop; in a new Files window the first menu shows 'Paste Shortcut' gray beside an active 'Paste One File'. Closing the menu and right-clicking again makes it work.
- **Smallest repair:** Call KSystemClipboard::instance() once when the add-on is loaded, or take the entry's state from QGuiApplication::clipboard(), which KDE's own 'Paste' already has right at that moment.
- **Test:** UNIT (desktop kit): copy a file, start Files anew, right-click once into the empty space; 'Paste Shortcut' must be active.
- **Seen in:** A run: a file was copied in one Files window (wl-paste gives file://~/k/copied.txt), then a new Files window on an empty folder. p1.png, first right click: 'Paste One File' is active, 'Paste Shortcut' is gray. p2.png, second right click in the same program: active. p3.png, another new program that had been open for 9 s before the first right click: gray again. Code: packaging/look/build/filemenu/items.cpp pasteShortcut() asks KSystemClipboard::instance() for the first time in the program and enables the entry from that answer. Pull request 423 changes the function but not this. Not in v0.1.10.

### NB-10 A paired device that connects by itself vanishes from the pairing window without a word

low, now and then, shown by a run, new since 0.1.10

- **When:** Headphones or a controller are paired already. Open "Pair Device..." and switch the device on (or it was connected before).
- **What happens:** near() leaves out every connected device, so the line of headphones or a controller that has just connected disappears while the window goes on looking. The device works and the status panel lists it as connected; only this window suggests that it was not found.
- **Smallest repair:** Keep a connected device in the list as a line that can't be pressed, with the word "Connected".
- **Test:** UNIT with lab/bluetooth-stand-in.py: set Paired and then Connected while the list shows; the line must stay and say "Connected".
- **Seen in:** A run (bt2.sh, lab/bluetooth-stand-in.py): with Paired=true 'Harbor Headphones' is in the list (t2.png); after Connected=true its line is gone and 'Looking for devices...' goes on (t3.png); a window opened afterward does not list it either (t4.png). Code: packaging/look/files/usr/libexec/tgos/add-bluetooth-device:50 (`not d.get("Connected")`).

### NB-13 The rule for older Logitech wheels does not act where hid-logitech-new can load: with Secure Boot on, or in General mode. The wheel then has that other driver

low, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** A G29, G27, Driving Force, Extreme 3D or another of the 28 devices, on a PC with Secure Boot on with Universal Blue's key, or in General mode. Start the PC.
- **What happens:** The initramfs loads hid-logitech-new at every start, before the base's line against it in /etc/modprobe.d counts, so the wheel works with that driver (it knows all 28 devices) and the rule stops. What is wrong is the record: D-552, KI-26 and docs/tweaks.md say that these devices had no driver and now get hid-logitech, and the documented way to switch it off changes nothing; the rule acts only in Protected Mode with Secure Boot off.
- **Smallest repair:** Decide for one driver. For the kernel's: leave new-lg4ff.conf out of the initramfs, or repeat 'blacklist hid-logitech-new' in /usr/lib/modprobe.d. Otherwise keep the rule as a fallback and correct D-552, KI-26, docs/tweaks.md and the expected 'hid_logitech' in lab/edge-cases.py the_settings_that_are_on_by_default.
- **Test:** UNIT in the build: no name in modules-load.d of the built initramfs is one that a blacklist line in /etc/modprobe.d names. VM with Secure Boot on: ls /sys/module | grep hid_logitech right after the start.
- **Seen in:** Listed the base's initramfs.img (45.20261221, kernel 7.3.9-ogc1.1): it has usr/lib/modules-load.d/new-lg4ff.conf ('hid-logitech-new') and extra/new-lg4ff/hid-logitech-new.ko.xz, and no etc/modprobe.d. TGOS builds its own the same way (image/build/build-initramfs.sh:23 --no-hostonly; dracut 80base/module-setup.sh takes /etc/modprobe.d only with hostonly). Ran the base's systemd-modules-load without the right to load modules: with /etc/modprobe.d 'Module 'hid_logitech_new' is deny-listed (by kmod)', without it 'Loading module: hid_logitech_new'. In a Secure Boot VM in Protected Mode (older base, 7.3.6) it was loaded: evidence/fixes/real-systemd/vm-ki186/run-3/C3-first-start-journal.txt:669, switch root at :912. Then 72-tgos-logitech-wheels.rules stops at TEST=="/sys/module/hid_logitech_new". The module's aliases hold all 28 numbers of the rule. No start of a PC with the new base was looked at. The rule is not in v0.1.10.

### NB-14 Copying a folder that holds a shortcut to a FAT32 or exFAT drive stops with a question about a "symlink"

low, now and then, shown by a run, new since 0.1.10

- **State:** stays as KDE has it, on purpose (KI-730)
- **When:** Make shortcuts to a document or a folder, then copy the folder that holds them, or the shortcut itself, to a FAT32 or exFAT drive with Paste or Send To.
- **What happens:** A folder with a shortcut made by the menu's Create Shortcut is copied to a FAT32 or exFAT stick, by Send To or Paste. KDE stops with a question in words that a beginner doesn't know: Skip, which is suggested, copies all the rest, Cancel leaves the rest uncopied, and a shortcut copied alone isn't copied at all.
- **Smallest repair:** In Send To, when the drive can't hold links, write a starter file in place of a link, as makeShortcut does already for such drives. Paste shows KDE's own question and can stay as it is.
- **Test:** UNIT in the desktop kit with a preload for symlink() and mnt_fs_get_fstype(); better a VM with a real exFAT image, Send To and Paste of a folder with one shortcut.
- **Seen in:** packaging/look/build/filemenu/items.cpp:324-337 copyTo() is a plain KIO::copy; KIO 6.33 copyjob.cpp:184-190 and 2170-2186 has the text for FAT and exFAT. A run (desktop kit, UNIT, a preload makes the target folder answer as FAT or exFAT and refuse links): `Could not create symlink ".../essay - Shortcut.txt". The destination filesystem (FAT) doesn't support symlinks.` (also with `(ExFAT)`), with the buttons Skip, Skip All and Cancel and no Retry. Enter is Skip and copied essay.txt and zlast.txt; Esc or Cancel left an empty folder Homework. Send To shows the same window. The words "check permissions" with Retry came from its stand-in, a tmpfs, and are wrong for a real stick.

### NB-17 A press on a notice does nothing when it came through the portal from a program that has ended, unless its action is one that Plasma can start over the bus

low, now and then, shown by a run, new since 0.1.10

- **When:** A Flathub program sends a notice with an action of its own through the portal and ends. Press the notice on the screen or in the list.
- **What happens:** The notice keeps its own action, so Ways.qml answers "default"; Plasma sends ActionInvoked to nobody, the list closes, a busy button of the program shows in the bar for a moment, and the notice stays. Programs whose action begins with "app." (the way of GTK programs) are not affected: Plasma starts them over the bus.
- **Smallest repair:** In Ways.to(), when the program of a notice from the portal has no window and its .desktop file does not say DBusActivatable=true, answer program(note) instead of "default". Do not do it for every ended program: that would lose the action of the GTK programs, which works today.
- **Test:** UNIT (desktop kit) with xdg-desktop-portal, a sender that ends, and the actions "default", "app.show" and none. Then VM with one real Flatpak of each kind.
- **Seen in:** Runs with the base's real xdg-desktop-portal and a sender that had ended. Action "default": a run Own-2 (card stays); a run l1 to l3 (list closes, notice is there again), "asked by the presses: 2" and no window. Action "app.show": a run case.log "started by-bus" and "ActivateAction ('show', ...)", so the ended program was started. Without an action: a run, "framecase|Ended window", the program opened as D-595 says. So "Most programs that people add" is not supported. Code: Ways.qml:44. The gap in D-595 is new; nothing got worse than in 0.1.10, which has no Ways.qml and leaves the press to KDE's own notices (not run). Not tried with a real Flatpak.

### NB-20 A wrong password for an encrypted drive closes the question, and the reason stands only at the end of a long technical line

low, now and then, shown by a run, 0.1.10 has it

- **When:** Press an encrypted stick in Files, type a wrong password and press Return.
- **What happens:** KDE closes the password window after one try and does not ask again by itself. Files names the reason ("Incorrect passphrase") at the end of a technical sentence, the card at the bar only says "Could not mount this device"; nothing is lost, and another press on the drive asks again.
- **Smallest repair:** The list of drives in Files is TGOS's own build now, so show "That password didn't work. Press the drive to try again." there when the error ends in "Incorrect passphrase." To keep the window open would need a change in KDE's service and is not worth it.
- **Test:** UNIT (desktop kit) with a stand-in that answers Unlock with the real words: expect the short sentence and no /dev name. VM with a real LUKS stick for the words themselves.
- **Seen in:** A run with a stand-in for UDisks. After a wrong password the window "Password" (org.kde.kded6) was gone and had not come back three seconds later. Files showed "An error occurred while accessing '32 GB USB', the system responded: The requested operation has failed: Error unlocking /dev/sdh1: Failed to activate device: Incorrect passphrase." and the card "Could not mount this device." A second press on the stick asked again, and the right password opened it (udisks.log: Unlock wor, Unlock right, Mount). The words are the real ones: libbd_crypto.so.3 of the base holds "Failed to activate device: Incorrect passphrase." All of it is KDE's own text and way; TGOS's sources do not contain it, and packaging/look/build/style/patches/0001-tgos.patch password() changes only the window for networks.

### NB-22 Two unnamed drives of one size and kind, or two disks with Windows, have the same words in Files' list

low, now and then, shown by a run, new since 0.1.10

- **When:** Two unnamed disks or sticks of one size and kind, or an old Windows disk beside the new one.
- **What happens:** Two closed drives read exactly the same, for example 'Windows, 500 GB SSD' twice; only the tooltip with the /dev path differs, and the free space once a drive is open. A person opens the wrong one first and sees it by its content; no file is lost by it.
- **Smallest repair:** In Files' list of places, when two drives would have the same name and the same second line, add the drive's model (udisks has it) to the second line.
- **Test:** UNIT (desktop kit with made-up drives): two disks with Windows of one size and two unnamed SSDs of one size; no two lines have the same words.
- **Seen in:** the picture files.png with made-up drives: two closed lines 'Windows / 500 GB SSD' with the same words, and two drives '2 TB SSD', of which only the open one shows its free space. Notes from tgos-drive-names: sdd3 and sde3 both 'TGOS_DRIVE=500 GB SSD, UDISKS_NAME=Windows'; nvme0n1p6 and nvme1n1p1 both '2 TB SSD'. Correction, run with KDE's own words: the two Windows partitions are both 'Basic data partition' there, so they were no easier to tell apart, and in this narrow list the kernel's name of an unnamed drive is cut off ('2.0 GiB Internal Dri...'). Code: image/files/usr/libexec/tgos/tgos-drive-names (last lines), packaging/look/build/places/patches/0001-drives.patch:59. The helper is not in v0.1.10, but two Windows disks would be equal with KDE's words too.

### NB-29 After a program is uninstalled, its desktop shortcut stays as a nameless white sheet, and a press shows a technical error

low, now and then, shown by a run, new since 0.1.10

- **State:** stays as KDE has it, on purpose (KI-730)
- **When:** "Create Desktop Shortcut" for a program from the Store, uninstall it, press the shortcut after the next sign-in or Refresh.
- **What happens:** The shortcut is a link to the program's entry, which the uninstall removes. The icon then loses its name and picture, and a press says that the entry file "has no Type=... entry"; nothing is lost, and the icon can be deleted like any other. Windows leaves such shortcuts behind too.
- **Smallest repair:** At the sign-in, take away links on the desktop that lead to a .desktop file that is gone, and only those in the folders for programs. With copies in the place of links (pull request 423) look for the entry of the same name.
- **Test:** UNIT (desktop kit): an entry in ~/.local/share/applications, its shortcut, delete the entry, start the step of the sign-in; the link is gone and other broken links stay. VM: a Flatpak from the Store, shortcut, Uninstall.
- **Seen in:** A run with the code of shortcut.cpp. The shortcut was a link, '~/Desktop/org.my.Game.desktop -> ~/.local/share/applications/org.my.Game.desktop'. After the entry was deleted and F5 pressed, the icon was a white sheet named "org.my.Game.desktop" (b5.png), and a double click gave "Error - Plasma: The desktop entry file ~/Desktop/org.my.Game.desktop has no Type=... entry." (b6.png). Code: packaging/look/build/filemenu/shortcut.cpp makeProgramShortcut. D-580 names only part of it under Consequences: "a link opens nothing once its target is gone".

### NB-31 Ctrl+Z after 'Create Shortcut' or 'Paste Shortcut' for several files takes back only one of them

low, now and then, shown by a run, new since 0.1.10

- **When:** Choose three files (or a whole folder with Ctrl+A), "Create Shortcut", then Ctrl+Z.
- **What happens:** Each shortcut is an undo step of its own, so three files need three presses, and a slip in a large folder leaves a shortcut beside every file. No file of the person is changed; whoever presses once too often undoes an older action.
- **Smallest repair:** Make the links of one press in one job with one undo record, as KDE's paste does. Until then ask first above about 20 files, and merge the sentence of KI-730 from the branch.
- **Test:** UNIT (desktop kit): three files, Create Shortcut, one Ctrl+Z, no shortcut is left; the same with two .exe files, which get starters and not links.
- **Seen in:** Log of the run: three files, Create Shortcut, then 'after 1 Ctrl+Z: a - Shortcut.txt; a.txt; b.txt; c - Shortcut.txt; c.txt', the third Ctrl+Z took the last one. KDE's own paste of three files in the same run went back with one Ctrl+Z. The maker's run printed 'after one Ctrl+Z: 1999' for 2,000 files. Code: packaging/look/build/filemenu/shortcut.cpp, put() and link() record each file by itself, makeShortcuts() calls them in a loop. The record on dev (evidence/right-click-menus/README.md) says only that Ctrl+Z takes the shortcut away; KI-730 names the case only in pull request 423, not on dev. Not in v0.1.10.

### NB-32 While a pressed Bluetooth device doesn't answer, the list has no Cancel, and only closing the window gets out

low, now and then, shown by a run, new since 0.1.10

- **When:** In "Pair Device..." press the wrong line, or a device that has left pairing mode or was switched off.
- **What happens:** A device in the list is pressed and doesn't answer, for example because it was switched off or the wrong one was pressed. The other lines stay gray until BlueZ gives up, normally within about half a minute, and nothing on the page says that Esc or closing the window ends it at once.
- **Smallest repair:** Show a Cancel button on the list page while a device is chosen (give_up() is there already), and end the wait when the chosen device is removed.
- **Test:** UNIT with lab/bluetooth-stand-in.py whose Pair never answers: Cancel must send CancelPairing and free the list; and the same with InterfacesRemoved for the chosen device during Pair.
- **Seen in:** packaging/look/files/usr/libexec/tgos/add-bluetooth-device: choose() returns while a device is chosen, Pair has a limit of 120 s, the list page has no Cancel, came_or_went() doesn't end the wait for a removed device. A run (desktop kit, UNIT, stand-in for BlueZ whose Pair never answers): spinner on the pressed line, the others gray, a press on another line sends nothing (bt1.png), and it was the same 17 s after the device had been removed (bt2.png, bt3.png). But Esc and the window's X close it at once, Esc sent CancelPairing, and Pair Device... opened again shows the list; when the stand-in answered ConnectionAttemptFailed, the page "Couldn't add Harbor Pad" with Try Again came (bt5.png). Read, not run: the kernel ends a connection attempt after 20 s and a step of LE pairing after 30 s, and BlueZ 5.87 device_remove() (device.c:5491-5499) answers an open Pair, so 120 s is only the window's own upper limit.

### NB-35 With stars on, one Backspace takes back only half of a letter like ö or é at sudo's password question

low, now and then, shown by a run, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** At a password question of sudo type a letter outside ASCII by mistake, press Backspace once, type the rest. Or Ctrl+W and the whole password.
- **What happens:** Such a letter shows two stars and needs two presses of Backspace; after one press the rest of the password is refused with "Sorry, try again", and sudo asks again. Ctrl+W does not clear the line anymore either, while Ctrl+U and slips in ASCII letters work.
- **Smallest repair:** One sentence where the stars are described: a letter such as ö shows two stars and needs two Backspaces, and Ctrl+U clears everything. Add the same to the consequences of D-551; the repair in sudo's own code belongs to sudo.
- **Test:** UNIT with the unpacked base: type-a-password.py extended by the keys 'grü' 0x7f 'öt1', the same with two 0x7f, and 'abc' 0x17 and the password, on a terminal with IUTF8.
- **Seen in:** A run of the base's sudo 1.9.17p2 on a pseudo-terminal with IUTF8, password 'gröt1'. Without the file: 'grü', Backspace, 'öt1' accepted; 'abc', Ctrl+W, password accepted. With image/files/etc/sudoers.d/enable-pwfeedback: the first refused ("Sorry, try again."), with two Backspaces accepted, Ctrl+W refused, Ctrl+U accepted, ASCII slip accepted. v0.1.10 does not have the file (there it happened only after `ujust password-feedback on`). D-551 does not name it. Nothing is lost: typing the password again without a slip works, and `ujust password-feedback off` brings the old way back. Therefore low, not medium.

### NB-50 A pressed notice that came through the portal stays on the screen and in the list, and a second press sends its action again

low, now and then, shown by a run, 0.1.10 has it

- **When:** A running program sends a notice with an action of its own through the portal. Press it.
- **What happens:** A program that sends its notices through the portal, as Flathub programs built with GTK or KDE's libraries can, shows a notice with an action, and it is pressed. The program gets the press, but the notice stays until its time is over and then stands in the list, and pressing it again sends the action again; notices sent the ordinary way close as they should.
- **Smallest repair:** In Card.qml, after the action was sent, close the notice if it is still there and isn't resident. Hold it by a persistent index, because the ordinary model has already removed its row and the same row number would then mean another notice.
- **Test:** UNIT in the desktop kit with xdg-desktop-portal and a small program that stays open: one press, one ActionInvoked, no card and no entry in the list; the same for two ordinary notices, where the second must stay. Then a VM with a real Flatpak.
- **Seen in:** plasma-workspace 6.8.4 portalnotificationsmodel.cpp: invokeDefaultAction() and invokeAction() have Q_UNUSED(behavior), so nothing closes the notice; packaging/look/files/usr/lib64/qt6/qml/org/tgos/notices/Card.qml:69-80 relies on it. A run (desktop kit, UNIT, notice through xdg-desktop-portal from a program that stays open): one card still there after the press, a second press gave a second line "heard ActionInvoked", the card left about 11 s later by its own time and stood in the list (p2.png). A run with KDE's own cards put back does the same: "heard ActionInvoked", the card there at 03:04:47 and 03:04:50, gone at 03:04:52. So it is KDE's behavior. Card.qml isn't in v0.1.10, but that version has the same base (Bazzite 45.20261221, Plasma 6.8.4) and KDE's cards; it was not run on 0.1.10 itself.

### NB-52 A second shortcut with the same name looks exactly like the first on the desktop

low, now and then, shown by a run, new since 0.1.10

- **When:** Shortcuts to index.html of two folders, or "Create Desktop Shortcut" twice for one game. Or rename 'Portal 2.desktop' in Files.
- **What happens:** Two shortcuts for things with the same name get different file names ('... (2)') but the same shown name. A shortcut that is renamed in Files keeps its old name on the desktop; one that is renamed on the desktop itself gets the new one.
- **Smallest repair:** Take the free path first and write its base name into Name=. For a game or program whose X-TGOS-Target is on the desktop already, make no second one.
- **Test:** UNIT: make shortcuts to two files named index.html in different folders and compare their Name= lines. By hand: press 'Create Desktop Shortcut' twice for one game.
- **Seen in:** we called the build's own compiled module (org.tgos.menus, gameShortcut) twice for one game. It wrote 'Portal 2.desktop' and 'Portal 2 (2).desktop', both with 'Name=Portal 2', and the desktop shows two equal icons 'Portal 2'. After a rename under file:/, which is what Files does, P2.desktop still has 'Name=Portal 2' and the desktop still shows 'Portal 2' (renamed.png). Renaming on the desktop itself works: after a move under desktop:/ the file had 'Name=Second'. Code: packaging/look/build/filemenu/shortcut.cpp:303-308 and :364-369, where starter() gets the plain name and only freeName() adds the number. For index.html of two folders we read it only: text/html is in the list of looksBesideItself, so it gets such a file. That a rename in Files leaves Name= alone is KDE's behavior for every program entry. Two shortcuts to the same game open the same thing, so only equal names of different files can mislead.

### NB-54 The USB notice of a mouse's wireless receiver can open the Keyboard page, and that of a webcam with a microphone opens Sound

low, now and then, shown by a run, new since 0.1.10

- **When:** Plug in a receiver whose first part is a keyboard, or a webcam with a microphone, and press the USB notice.
- **What happens:** The first input part that has a type decides, so a receiver that lists its keyboard part first leads to Keyboard although only a mouse belongs to it. A webcam with a microphone counts as a sound device; nothing is lost, only the page is not the expected one.
- **Smallest repair:** If a device has both a keyboard and a mouse part, answer "other", which leads to USB Devices, or keep "mouse" where the mouse part comes first. Answer "other" for a device with a part of class 0e before asking for sound.
- **Test:** UNIT: tests/test_notice_clicks.py, test_the_newest_device_is_named, with the parts 03/01/01, 03/01/02, 03/00/00 and with 0e/01/00, 0e/02/00, 01/01/00. The real numbers of a receiver and a webcam need real hardware.
- **Seen in:** A run of tgos-newest-usb with made-up devices: parts 03/01/01, 03/01/02, 03/00/00 gave `keyboard`; 03/01/02 first gave `mouse`; 0e/01/00, 0e/02/00, 01/01/00, 01/02/00 gave `sound`; a webcam without a microphone gave `other`. Code: kind() asks for AUDIO before anything else about a webcam (there is no constant for class 0e), and the loop over the parts takes the first one with a type. A controller with sound is still `controller`. Real devices were not tried. Not in v0.1.10.

### NB-56 A press on a notice whose picture was deleted or renamed shows an error window titled "KIO Client"

low, now and then, shown by a run, new since 0.1.10

- **When:** Take a screenshot, delete, rename or move the file, then press the notice later in the list.
- **What happens:** The notice still shows the small picture, and a press opens a window that says that the file or folder does not exist, with its full path. The sentence is right and names the picture; only the window's title is a foreign name, and nothing is lost.
- **Smallest repair:** Ask Made.qml in the preview too, and when the file is gone open its folder or leave the press without effect.
- **Test:** UNIT (desktop kit): a notice with x-kde-urls to a PNG that is deleted before the press; expect no error window, from the notice on the screen and from the list.
- **Seen in:** A run n1.png: a notice with x-kde-urls to shot.png, the file deleted, the picture in the notice pressed. A window came: "Error - KIO Client: The file or folder ~/g/shot.png does not exist." The notice was gone. Code: packaging/look/files/usr/lib64/qt6/qml/org/tgos/notices/Ways.qml shown() and go() (Qt.openUrlExternally); Preview.qml calls card.show() without a look at the file, while Made.qml looks for files of finished jobs.

### NB-61 A memory card in a built-in reader that hangs on USB inside is called USB instead of SD

low, now and then, shown by a run, new since 0.1.10

- **When:** A laptop whose Realtek reader hangs on USB inside (rtsx_usb_sdmmc), with a card in it.
- **What happens:** Some laptops connect their card reader over USB inside. A card in it is listed as '128 GB USB' and not as '128 GB SD'.
- **Smallest repair:** Ask for mmcblk* first and for the path with usb after it. Keep TGOS_DRIVE_EXTERNAL=1 for a card.
- **Test:** UNIT: in tests/test_drive_names.py that path with the type SD must give '128 GB SD'. Real hardware: a laptop whose reader uses rtsx_usb.
- **Seen in:** we ran tgos-drive-names for a card at /sys/devices/pci0000:00/0000:00:14.0/usb1/1-6/1-6:1.0/rtsx_usb_sdmmc.1.auto/mmc_host/mmc0/mmc0:aaaa/block/mmcblk0 with the type SD: {'TGOS_DRIVE': '128 GB USB', 'TGOS_DRIVE_EXTERNAL': '1', 'UDISKS_NAME': '128 GB USB'}. The same card in a PCI reader gives '128 GB SD'. Cause: lines 22-24, /usb[0-9]+/ is asked before mmcblk. The base's kernel has the driver (rtsx_usb_sdmmc.ko). The /sys path is made up after that driver, not taken from a real laptop. Only the word is wrong: the card is in the list, counts as removable, and a card with a name of its own keeps it, with '128 GB USB' as the small text below.

### NB-63 Headphones that answer twice, once as "LE_...", stand twice in the pairing window

low, now and then, not settled, new since 0.1.10

- **When:** Headphones that answer as "WH-1000XM5" and as "LE_WH-1000XM5" stand in the pairing window. Press the second line.
- **What happens:** Both entries are shown if both have a name. The one that BlueZ knows as a headset comes first with its kind, the other one last without a kind unless BlueZ knows its kind too; what sound the LE entry gives is not shown.
- **Smallest repair:** Leave out an entry named "LE_X" while an entry "X" is in the list. Try one real pair before doing more.
- **Test:** Real hardware: one pair of such headphones, with the output of `bluetoothctl info` for both entries. Then UNIT: near() with both entries, with and without an Icon for the LE one.
- **Seen in:** A run of near() with made-up BlueZ entries: when the LE entry has no kind, the list is `WH-1000XM5, Headset` first and `LE_WH-1000XM5` last, without a kind and with the plain Bluetooth sign, so there is a hint and an order (add-bluetooth-device near(), what_it_is()). When BlueZ gives the LE entry a kind too, it can stand first with "Headphones". Which of the two BlueZ gives for a real pair was not settled. One forum post names both entries for a WH-1000XM3 and calls the LE one the one "with terrible sound", not a silent one (forum.manjaro.org/t/164780). Nothing in the repository names the case. add-bluetooth-device is not in v0.1.10; whether KDE's wizard there lists both was not looked at.

### NB-16 When two USB devices arrive within half a second, a press on the notice opens the page of the other one

low, rare, shown by a run, new since 0.1.10

- **When:** (a) Plug in a drive and a headset within seconds and press the drive's card. (b) Plug in a drive, pull it, press its card. (c) Plug in a dock.
- **What happens:** A hub or dock brings several devices at once. KDE shows one card with the name of the first, and a press opens the page for the one that came last.
- **Smallest repair:** Hand the notice's text to tgos-newest-usb and take the newest device whose maker and product are in it. If none fits, print 'other', which opens USB Devices.
- **Test:** UNIT: tests/test_notice_clicks.py with two devices 0.2 s apart and the name of the older one. Real hardware: a hub with a flash drive and a headset already in it.
- **Seen in:** Less than first reported, because the earlier run sent its notices with notify-send and so went around the program that really sends them. We ran KDE's own module of the base (kded6 with devicenotifications.so) with made-up udev events and a program that writes down each notice. (a) Drive, headset 2 s later: '- card 1 taken back by its sender', then '+ card 2 HyperX Headset', and a press opens sound, which is right. The same at 0.7 s. (b) Drive pulled out: '- card 6 taken back by its sender', then '+ card 7 USB Device Removed', and that card opens nothing (Ways.qml:18, deviceRemoved is ""). Notices of low urgency are not kept in the list unless somebody turns that on. What is left: the module sends no second notice within 500 ms (its timer is 0x1f4). Headset 0.2 s after the drive: only '+ card 3 SanDisk Ultra', and tgos-newest-usb answers 'sound'. (c) A dock with five parts gave one card, 'VIA USB2.0-Hub', and 'other', which is USB Devices and fits. Code: packaging/look/files/usr/libexec/tgos/tgos-newest-usb:19-25 and Ways.qml:87.

### NB-18 Pressing a flash drive's USB notice in the moment before the drive's own card comes raises an open Files window on its old folder

low, rare, shown by a run, new since 0.1.10

- **When:** Files is open on any folder. Press "USB Device Detected" before the drive's own card takes that notice away, or where no such card comes: a drive with nothing that KDE can open, the popup for new devices switched off, a phone or a camera.
- **What happens:** Without tgos-drives the answer is "files", and Ways.start() raises the Files window that was used last, on whatever folder it shows. The drive is then only a line in the list at the side; for most drives and phones their own card replaces the notice first.
- **Smallest repair:** Join tgos-drives, which tgos-newest-usb already calls. Until then, open a new Files window for the answer "files" instead of raising the last one.
- **Test:** UNIT: every program that tgos-newest-usb starts is in the image. VM: plug in a USB disk while Files shows another folder and press the notice at once; again with the popup for new devices switched off.
- **Seen in:** A run rfQ7a: `ls: cannot access '/usr/libexec/tgos/tgos-drives'`, `newest: files`, then `org.kde.dolphin|etc — Files|...active=true` (a5.png); with no Files window open a new one opens at `Home — Files`. Limits: devicenotifier main.qml:30-33 takes this notice away as soon as the drive's card comes, and that popup is on by default (config/main.xml:9). A phone has a card too: the base has solid_mtp.desktop, solid_afc.desktop and solid_camera.desktop. The fallback is written down in tgos-newest-usb:2-3. tgos-drives is only in the next part of the drives (D-591, D-592). Not in v0.1.10.

### NB-19 Without an open KDE wallet, a press on an encrypted drive brings the wallet's question first, and Files stands still for up to 25 seconds

low, rare, shown by a run, 0.1.10 has it

- **When:** An account whose KDE wallet is not there or still closed: an account without a password, or automatic sign-in. Press an encrypted stick or disk in Files.
- **What happens:** On an account without a password or with automatic sign-in, KDE asks for its wallet before it asks for the drive's password, and Files does not answer until that is settled or 25 seconds are over. Whoever cancels the wallet window in that time gets the drive's password window at once and can open the drive; an account that signs in with its password is not meant to see this.
- **Smallest repair:** It is a fault of KDE's (Solid waits for kded's answer), so draft an upstream report. In TGOS, a line on the help page is enough: cancel the wallet's question and the drive's own one follows.
- **Test:** UNIT (desktop kit) with a closed encrypted stick and no open wallet: ask Files over the bus every 1.5 seconds whether it answers. Then VM with automatic sign-in and an encrypted USB disk.
- **Seen in:** Kit runs with a made-up encrypted stick. No wallet, a run: 'does not answer' from 1 s to 21 s after the press, 'answers' at 24 s. Wallet there but closed, a run: the same from 2 s to 21 s, answers at 24 s. The unpacked Bazzite base without TGOS's look, a run: the same. A run: the wallet window closed with Escape after 4 s brought the drive's password window at once, and the password opened the drive ('Unlock sdh1 right', 'Mount dm_2d2'). A sign-in with a password hands it to the wallet (base usr/lib/pam.d/plasmalogin, pam_kwallet5).

### NB-21 For up to a minute a second stick with the same name shows the first stick's free space

low, rare, shown by a run, new since 0.1.10

- **When:** Files or a save window is open. Take a stick out and within a minute plug in another one that mounts at the same path (USB, Ventoy, NO NAME).
- **What happens:** The style keeps the free space per folder for 60 seconds and does not drop it when the drive goes, so in the same open window a stick that mounts at the same folder within that time shows the old number and bar until the list is painted again after the minute. Only the text is wrong: the card at the bar shows the right number at the same moment, and copying does not use this value.
- **Smallest repair:** Forget the value of a line whose folder is empty (closed drive), so that the next opening asks anew; or key the store by the device's ID in place of the path.
- **Test:** UNIT (desktop kit with made-up drives): a nearly full tmpfs, open it, pull it, an empty one at the same path within 10 s, open it, and compare the line in Files with df.
- **Seen in:** A run (z.png, e5.png, case.log): the first stick shows '1.6 MB free'; pulled at 03:05:40, an empty 120 MB one put at the same folder, opened by 03:05:46 ('/dev/sdg1 120M 0 120M 0%'), and Files still says '1.6 MB free' with a nearly full bar, while the card says '120.0 MiB free of 120.0 MiB'. Code: packaging/look/build/style/patches/0002-drives.patch:53-54 (_spaces[path], asked again only after 60000 ms and only when painting). It needs two sticks with the same label: one without a label mounts at a folder named after its own ID, and udev gives no label for 'NO NAME', so that example does not fit. Not in v0.1.10.

### NB-24 Whoever hid "tgos_fedora" in Files' list before the update sees no line for the system's drive afterward

low, rare, shown by a run, new since 0.1.10

- **When:** In 0.1.10 the list had both the root and "tgos_fedora". The person hid the doubled one, then updates to this build.
- **What happens:** The new list drops the line of the root and keeps the partition hidden, because the person hid it, so the system's drive has no line. "Show All Entries" in the list's right-click menu brings it back; no text says so.
- **Smallest repair:** When the running system's drive (m_systemFolder set) is marked hidden and the root's line was taken out, show it once and note that in user-places.xbel. A sentence in the notes of the version would do as well.
- **Test:** UNIT (desktop kit with made-up drives): start with IsHidden true on the system's partition; its line must be there once, and stay away after it is hidden again. Script: a run/n24.sh.
- **Seen in:** A run with a user-places.xbel in which partition nvme0n1p6 (uuid r) has IsHidden true: Files lists the other drives, and no line for the system's "2 TB SSD" (panelmenu.png). the picture all-entries.png: right-click in the empty part of the list > "Show All Entries" shows it again, dimmed, with "250 MB free". Code: packaging/look/build/places/patches/0001-drives.patch:212-225 removes the root's line; loadBookmarkList keeps the hidden entry by its uuid.

### NB-25 System Monitor no longer offers the speed of the second of two equal disks, and a saved sensor of a single disk goes empty

low, rare, shown by a run, new since 0.1.10

- **When:** Two equal built-in disks with partition tables. Also any PC where a disk's speed was on a page or a widget of System Monitor before the update.
- **What happens:** The helper names whole disks as well, and System Monitor uses that name as the sensor's id. The second disk of the same size and kind is dropped, and ids change from disk/nvme0n1 to 'disk/2 TB SSD', so a page or widget that somebody made for one disk shows nothing.
- **Smallest repair:** Print no UDISKS_NAME for a whole disk that has a partition table (no file 'partition', and ID_PART_TABLE_TYPE is set). TGOS_DRIVE can stay.
- **Test:** UNIT: ask the helper about nvme0n1 with ID_PART_TABLE_TYPE=gpt and expect no UDISKS_NAME. By hand: `kstatsviewer --list` with two equal made-up disks shows both.
- **Seen in:** we ran the base's real ksystemstats 6.8.4 and kstatsviewer against a made-up udisks with two pairs of equal disks. With the helper's names: 'Tried to add SensorObject with id "2 TB SSD" to container "disk" that already contains an object with that ID, ignoring', the same for "1 TB SSD", and only nvme0n1 and sda were left. Without the names: disk/nvme0n1, disk/nvme1n1, disk/sda, disk/sdb. The rule runs for whole disks too (85-tgos-drives.rules has no test for a partition), and tgos-drive-names:82 prints UDISKS_NAME for them. The severity is overdrawn: KDE's default pages and widgets use only disk/all/... and disk/(?!all).*/used. In A run with a made-up /proc/diskstats, disk/all/read was the same (0) with and without the names while the second disk was read at 20 MB/s, so that sum does not count whole disks. Only somebody who picks the speed of one whole disk by hand is affected.

### NB-26 A partition that is alone on a much larger disk is named with the disk's size

low, rare, shown by a run, new since 0.1.10

- **When:** The only partition does not fill the disk: a 500 GB drive cloned to a 2 TB one, or a card written from an image.
- **What happens:** A 500 GB partition alone on a 2 TB disk is called "2 TB HDD", both as its name and in the line below the name. Nothing in the list says that the partition is smaller than the disk; with a second partition, or a name that a person gave, the state looks different.
- **Smallest repair:** In line 34 take the disk's size only when the partition fills 85 percent of it, but keep the disk's size for a start partition that is alone on a stick. The change without that exception breaks an existing test ('1 GB USB' instead of '32 GB USB'; tried on a copy).
- **Test:** UNIT: tests/test_drive_names.py with pc.disk('sda', 2000398934016, parts={1: 500*GB}) expecting 500 GB, and the existing test of a stick with only a start partition unchanged.
- **Seen in:** Ran image/files/usr/libexec/tgos/tgos-drive-names on made-up disks (tests/test_drive_names.py's PC class): 500 GB alone on 2 TB -> {'TGOS_DRIVE': '2 TB HDD', 'UDISKS_NAME': '2 TB HDD'}; 4 GB alone on a 64 GB card -> '64 GB SD'; the same 500 GB beside Windows' 16 MB partition -> '500 GB HDD'. Line 34 does it on purpose (comment in line 32). It is less likely than first thought: a disk that Windows set up with GPT has the 16 MB partition, and a cloned system disk has several partitions, so both get the partition's size. The words are true of the drive itself, nothing is lost, and Disks shows the free room. v0.1.10 lacks the program.

### NB-27 "Open" for several game shortcuts or scripts opens their text in the editor instead of starting them

low, rare, shown by a run, new since 0.1.10

- **When:** Choose two shortcuts on the desktop, right-click, Open. Or two runnable scripts in Files.
- **What happens:** With two or more starters or scripts selected, "Open" shows them as text in the Code Editor and starts none, while "Open" for a single one starts it. Nothing is changed unless somebody types in the editor and saves.
- **Smallest repair:** For several items on the desktop call FolderModel's run for each row; calling runSelected for the group would not help, since it opens the editor too. In Files start one OpenUrlJob for each item, as open() does for one, or leave KDE's own words for a group of programs.
- **Test:** UNIT in the desktop kit: two starters that each write a line, Ctrl+A, right click, Open; expect two lines and no editor. The same with the Enter key.
- **Seen in:** A run rfQ7b (Log of the run, b2.png, b3.png, b5.png): one starter, Open: `One ran`. Two starters, Open: `org.kde.kate|One.desktop — Code Editor` with a tab for each, and nothing more ran. Two runnable scripts in Files, Open: `Two.sh — Code Editor`. items.cpp:462-463 puts the word "Open" on KDE's entry for the default program. The Enter key with both starters selected did the same without the menu (`Two.desktop — Code Editor`): KDE's own FolderModel does that for a group (libfolderplugin.so uses KFileItemActions::runPreferredApplications). So the behavior is KDE's; new is only the word "Open". items.cpp is not in v0.1.10.

### NB-28 A game's icon that is renamed on the desktop to a name like 'CS 1.6' opens as text

low, rare, shown by a run, 0.1.10 has it

- **State:** stays as KDE has it, on purpose (KI-730)
- **When:** "Create Desktop Shortcut" for a game, then F2 and a name that ends in a dot and a digit or a known ending (CS 1.6, Half-Life 1.5, GTA.V, R.E.P.O).
- **What happens:** KDE's desktop drops ".desktop" at a rename; when the new name ends in something that looks like a known file ending, the starter opens in the text editor instead of starting the game. Other names go on working, another rename repairs it, and the unpacked base does the same with a starter that TGOS did not make. A game's shortcut never had "Open File Location", so that part holds only for shortcuts to files.
- **Smallest repair:** Report it to KDE: the rename should keep ".desktop" and change Name=. Until then a line in KI-730.
- **Test:** UNIT (desktop kit): make a game's shortcut, F2, 'cs 1.6', double click; the game's command must run.
- **Seen in:** A run: a game's starter renamed with F2 to 'cs 1.6' became the file 'cs 1.6', type application/x-troff-man, and a double click opened its text in Code Editor; ran.log has only the start before the rename (g4.png). Unpacked base without TGOS's look, a run and a run: the same with a starter as Steam writes it, opened in Kate (b1.png). A run: the name 'cs 16' stays application/x-desktop and the game runs. targetOf() (shortcut.cpp:55-66) gives nothing for steam:// addresses.

### NB-36 Setup Portal says "Turn FSR 4 Off" on every PC, but on cards other than the RX 9000 it only removes the global setting

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** An RX 7000 or 6000 with Proton-CachyOS, or an RX 7000 with Proton Experimental. Press "Turn FSR 4 Off" in Setup Portal.
- **What happens:** On an RX 6000 or 7000 the entry removes TGOS's and Bazzite's setting and nothing else, so a Proton that turns FSR 4 on by itself goes on doing so. The terminal says truthfully what was removed, but the label and the mark on the page say "off".
- **Smallest repair:** Only the words: keep the base's label, or say "Remove the Setting for All Games", and name in docs/tweaks.md how to turn it off per game. Writing 0 on every card is no full repair: Valve's Proton does not read PROTON_FSR4_UPGRADE (KI-700), so FSR 4 in Proton Experimental would stay on.
- **Test:** UNIT with a made-up RX 7800 XT: after `ujust global-fsr4 disable` the session has the 0, or neither the label nor the menu says "off".
- **Seen in:** A run of the base's ujust recipe after image/build/fsr4-default.py, with made-up cards 0x747e and 0x73bf: before `portal state=disable, session: not set`; `ujust global-fsr4 disable` prints `Global FSR 4 provider and model overrides have been removed. You can still configure FSR separately for individual games.`; after `portal state=disable, session: not set`, no file. The label is changed for all PCs at fsr4-default.py LABEL; the base's was "Remove Global FSR 4 Overrides". Deleting instead of writing 0 there is decided on purpose (D-550, point 2), and docs/tweaks.md:34-36 says that Proton-CachyOS and Proton Experimental turn it on by themselves. That those Protons go on with FSR 4 was read in the project's documents, not run. Not in v0.1.10.

### NB-37 On a Full HD screen at 200 percent the start button's menu is cut at the top

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** A Full HD screen at 200 percent (960x540 points), or about 175 percent. Right-click the start button.
- **What happens:** At 960x540 points the menu is higher than the screen, and its first one or two entries (Store, Power Management) lie above the edge. At 175 percent all entries are there; the missing ones are also in the start menu and in Settings. Handhelds are not supported.
- **Smallest repair:** Pull request 423 repairs it: it is the change, which leaves the first group out on a low screen.
- **Test:** UNIT (desktop kit) with W=960 H=540 SC=1 (SC only enlarges the kit's screen): the menu's upper edge must not be above 0.
- **Seen in:** Kit runs with k2.sh. 960x540 points: the menu's window is at 38,-51 with a height of 539; Store is gone, Power Management is cut in half, and an arrow for scrolling stands at the lower edge. 1097x617 points, which is Full HD at 175 percent (a run): at 38,-9, every entry can be seen and pressed. 1280x720, 150 percent (a run): at 38,94, fits. Code: packaging/look/files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff/contents/ui/main.qml:317-319.

### NB-40 One open drive that does not answer hides the free space of the drives that are asked after it

low, rare, shown by a run, new since 0.1.10

- **When:** A mounted drive hangs while Files or a save window is open.
- **What happens:** One thread asks all drives in turn, so behind a hanging one the others, the system's drive too, have no number and no bar as long as that program runs. Files itself stays usable; only the free space is missing, and nothing says which drive hangs.
- **Smallest repair:** Allow a few threads in the pool (for example 8), so that one hanging drive holds up only itself. A word such as 'does not answer' at a drive that has waited for more than 5 seconds would name it.
- **Test:** UNIT (desktop kit) with a preloaded library that lets statfs sleep for one path: all other open drives show their free space within 5 seconds.
- **Seen in:** A run: files.png shows '250 MB free' and bars for the system's drive, Games and the stick. hang.png, Files started anew with statfs sleeping for one path only (the open stick): the system's drive and Games have no number and no bar after 10 s, only the image file that was asked first has its bar; the window itself answered. Code: packaging/look/build/style/patches/0001-tgos.patch:4957 setMaxThreadCount(1), and 0002-drives.patch asks every drive in that one thread; space.waits stays true for good. Not tried: a drive that begins to hang later; by the code the others then keep their old numbers. No record in docs/known-issues.md. The style is not in v0.1.10.

### NB-41 A shortcut to a Linux program or script whose path has a percent sign never starts it

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** '100% tool.sh' or a program in the folder '100% Orange Juice': "Create Shortcut" or Send To > Desktop, then double-click.
- **What happens:** Create Shortcut is used on a Linux program or script with a % in its name or in a folder above it. The starter is made without a word, but opening it only says that the program can't be found.
- **Smallest repair:** When the path has a %, put it into Exec as an argument in place of the program's name, for example `kioclient exec "file://..."` with the sign encoded.
- **Test:** UNIT: make the starter for `100% tool.sh` with the code of shortcut.cpp and open it with `kioclient exec`; the script must run. It fails on today's code.
- **Seen in:** packaging/look/build/filemenu/shortcut.cpp: quoted() doubles the sign (about lines 99-109), and line 301 writes Exec=quoted(path) for a native program; KIO 6.33 desktopexecparser.cpp:341-360 looks for the program before it turns %% back into %. A run (desktop kit, UNIT): Create Shortcut on `100% tool.sh` wrote `Exec="~/S/100%% tool.sh"`, and `kioclient exec` said `Could not find the program '~/S/100%% tool.sh'`; the program didn't run, while the same kind of starter for plain.sh did. Windows programs get `kde-open "file://..."`, where the sign is part of an argument (read, not run).

### NB-43 The pairing window goes on saying 'Looking for devices…' when its search was refused, or when one of two adapters is pulled out

low, rare, shown by a run, new since 0.1.10

- **When:** (a) The search is refused (InProgress). (b) The adapter disappears and comes back already on: a dongle pulled and put in, or a USB reset after sleep.
- **What happens:** BlueZ refuses the search once, or the adapter in use is pulled out while a second one is on. The window believes that it is searching and starts no new search until it is closed and opened again.
- **Smallest repair:** Give StartDiscovery an answer handler that sets searching back to False on an error and tries again after a second or two, and reset searching in look() whenever the adapter is another one than before.
- **Test:** UNIT with lab/bluetooth-stand-in.py: answer InProgress once and expect a second StartDiscovery; with hci0 and hci1 on, remove hci0 and expect StartDiscovery on hci1.
- **Seen in:** we ran the window with a stand-in for BlueZ (a run, bz.log and pictures). Search refused once with InProgress: one 'hci0 StartDiscovery', none in the 6 s after it, and the spinner goes on (b43.png). Code: add-bluetooth-device:185-188 sets self.searching before the answer and has no 'then'. The trigger with the dongle is mostly handled: BlueZ registers a new adapter first and only then turns it on (its source, adapter_register before the setting changes; read), so it comes back as off, then on. Played that way, look() resets the note and a second 'hci0 StartDiscovery' followed. Only an adapter that comes back already on gave no new search (d43.png), and BlueZ's order does not do that. A real variant remains: with two adapters on, the one in use was pulled out, no StartDiscovery went to hci1, and the window still said 'Looking for devices…' (e43.png). BlueZ answers InProgress when the kernel refuses the search (adapter.c, discovery_complete). Closing the window and opening it again helps.

### NB-44 The wake rule for Gigabyte boards overlooks a person's own script in /usr/local/bin at most starts, because /var is not mounted yet

low, rare, read in the code, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** A Gigabyte B550 or A520 board with a person's own unit that calls /usr/local/bin/no-wake.sh, which writes GPP0 to /proc/acpi/wakeup. Update and restart.
- **What happens:** /usr/local leads into /var. At ordinary starts udev reads its rules about 0.7 s before /var is mounted, so the rule does not find the script and switches the port to 'disabled'; a script that then writes GPP0 to /proc/acpi/wakeup without looking turns it back to 'enabled', and the PC wakes at once again.
- **Smallest repair:** Let the rule also leave the port alone when a unit in /etc/systemd/system starts something from /usr/local, /var, /home or /opt, since those files cannot be read yet. Or do the switch in a small service after local-fs.target that asks the same question.
- **Test:** UNIT: the rule's question with a unit in /etc that calls /usr/local/bin/no-wake.sh while /usr/local/bin is not there. VM: a second start (not the first one after an update) with such a unit, and compare the port's power/wakeup.
- **Seen in:** Ran the rule's own grep with the base's grep and a unit that calls /usr/local/bin/no-wake.sh: status 2 without /var (the rule goes on), status 0 with /var there. The order is read from recorded starts, and the cited journal shows the opposite of what was first reported: 5.32 to 5.35 s is only the trigger; udevd reads its rules at 6.309 s, after /var was mounted at 6.296 s (vm-ki186/run-3/C3-first-start-journal.txt:1234, :1243). So the first start after an update can find the script. The later starts show it: vm-ki186/run-2-older-without-pr195/C3-start2, -start3, -start4 have udevd at 5.250, 5.132, 5.209 s and /var at 5.960, 5.856, 5.899 s. "At every start" is therefore wrong. That a write there turns the switch around is stated in the rule's own comment and was not run. A unit that names /proc/acpi/wakeup itself (the Arch wiki's) and Bazzite's switch lie in /etc and are found; a script that looks at the state first is safe. tests/test_tweaks_on_by_default.py lists "/usr/local/bin/no-wake" as handled, which holds only with /var there. v0.1.10 lacks the rule.

### NB-45 With an RX 9000 beside another Radeon, FSR 4 is asked for in games on the other card too

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** An RX 9000 together with an RX 7000 or a processor with Radeon 780M, and the game runs on the second one (screen at the mainboard, a card kept for a VM, a Thunderbolt case unplugged after the sign-in), with a GE-Proton before 11.
- **What happens:** The variable is set for the session as soon as one RX 9000 is in the PC, so a game that runs on the second Radeon gets it too. With an older GE-Proton on an RX 7000 the picture may have faults; games normally run on the faster card.
- **Smallest repair:** Write the case and its way out (`PROTON_FSR4_UPGRADE=0 %command%`) into docs/tweaks.md. Do not set it only where every Radeon is an RX 9000: that would take the default away from every PC with a Ryzen whose processor has Radeon graphics of its own. At most leave it out beside an RX 7000 card or a processor with RDNA 3 graphics.
- **Test:** UNIT: tests/test_fsr4_default.py with 0x744c or 0x15bf beside 0x7550, whatever is decided, and with 0x164e or 0x13c0 beside it, which must stay on. The picture needs real hardware.
- **Seen in:** A run of 20-tgos-upscaling in the base with made-up cards: 0x7550 with 0x747e, with 0x15bf and with 0x13c0 each gave `PROTON_FSR4_UPGRADE=1`; 0x747e alone gave nothing. The generator ends at the first RX 9000 (lines 15-20) and the variable holds for the whole session. The comment at lines 11-12 says that GE-Proton before 11 has picture faults on RX 7000 without another setting. evidence/fixes/tweaks-on-by-default/README.md states "also beside a second card" as intended; the case of a game on the second card is written nowhere. The picture itself was not tried by anybody. Not in v0.1.10.

### NB-46 A Broadcom Wi-Fi card that nobody uses is switched on beside a USB adapter or a cable that works

low, rare, read in the code, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** A PC with a newer Broadcom card (class 0280) whose owner uses a cable or a USB adapter because the card never worked. Update and restart.
- **What happens:** The rule loads the driver also where another adapter gives the network, so the PC then has two Wi-Fi cards and a saved network may connect on the built-in one. The danger with sleep is known (KI-702), but its reason, that the card's owner has no network otherwise, does not hold here; a cable stays preferred.
- **Smallest repair:** Add this case to KI-702, and the danger with sleep to the Broadcom line in docs/tweaks.md, which already gives the command to switch it off. Don't make the driver depend on other network cards: almost every PC has an Ethernet port.
- **Test:** VM with two mac80211_hwsim radios and one saved network: which one connects after a restart. The refusal to sleep needs a real card.
- **Seen in:** image/files/usr/lib/udev/rules.d/72-tgos-broadcom-wifi.rules:12-19 loads brcmfmac for every Broadcom card of class 0280 and asks only two lists in /etc/modprobe.d, not whether another network works. docs/known-issues.md:114 (KI-702) names the refused sleep and the way back, with the reason 'Without the driver the card has no network at all'. docs/tweaks.md:19 does not mention sleep. NetworkManager's nm-device-wifi.c (main branch, read on the web) does not tie a new Wi-Fi profile to one card. The rule is not in v0.1.10. Nothing was run.

### NB-51 The developer build has the initramfs unit tgos-keep-blacklist although a commit made 51 seconds after the merge meant to leave it out

low, rare, shown by a run, new since 0.1.10

- **State:** stays on purpose; seen on whole virtual PCs (E-928, pull request 416)
- **When:** Install this build and start Protected Gaming Mode.
- **What happens:** The unit runs before udev at each protected start and writes nothing unless a second module_blacklist= stands on the kernel's line; it is only wanted by sysinit.target, so a failure doesn't stop the start. Code, tests and documents of dev agree with each other; only the wish to hold it back for this build got lost.
- **Smallest repair:** Decide once whether it stays. If it does, nothing in the code changes: note that f84644442 is dropped. Before publishing a joined build, check that the tip of each joined branch is in it.
- **Test:** UNIT: `git merge-base --is-ancestor` for the tip of each joined branch before it is squashed. VM: `systemctl status tgos-keep-blacklist.service` after a protected start of the joined build.
- **Seen in:** git: f84644442 (00:55:06, "this build leaves it out: the initramfs is dev's") and c5bfeed72 (00:54:15) both have f30145cbe as a parent; `git merge-base --is-ancestor f84644442 HEAD` says no; `git diff 9bff86c43 598eb3a37` adds tgos-keep-blacklist.service and .sh. Overdrawn: it is not untested. `git diff f30145cbe HEAD` of the dracut module is empty, and that code passed 16 checks on a whole virtual PC and 120 more in four other cases (E-927, evidence/fixes/missing-words/vm/whole-image.txt). dev's documents say that it is there (docs/status.md:249, KI-553, D-472), and so does the message of e35ec45ea. We ran the script with TGOS's word alone: exit 0, no file written.

### NB-53 In Files' selection mode, "More" for a chosen folder shows the menu of the empty space

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** In Files choose a folder, press Space (selection mode), then "More" in the bar below.
- **What happens:** The menu holds Group By, Refresh, Paste, Paste Shortcut, Create New, Open Terminal Here, Open Folder With, Add to Places, Invert Selection, Select All and Properties, but no Send To and no Create Shortcut. With a file chosen the entries are right.
- **Smallest repair:** Take the condition from 785078c52: in Files, arrange() returns unless the menu is a DolphinContextMenu.
- **Test:** UNIT (desktop kit): choose a folder, Space, "More"; no "Refresh" and no "Paste Shortcut" may be there, and Send To or KDE's own list must be.
- **Seen in:** A run: folder chosen, Space, "More": the picture f3.png. The earlier the picture more2.png shows the right menu for a file. Cause: packaging/look/build/filemenu/items.cpp, arrange(): space = !items && known.contains(Kind::New); the menu of "More" lacks Cut and Copy, which stand in the bar, and a folder's has Create New. Copy, Cut and Rename stay in the bar beside it, and a right click on the folder gives the full menu. The selection mode is entered on purpose (Space or the menu), so rare. v0.1.10 lacks the plugin. The repair is on the branch (785078c52: only menus of the kind DolphinContextMenu are put in order), read and not run here.

### NB-55 A slow double click on one notice also opens the notice that moves into its place

low, rare, shown by a run, new since 0.1.10

- **When:** Two notices are on the screen. Press the upper one twice, 0.4 seconds apart.
- **What happens:** With two notices on the screen, a second press at the same place 0.4 seconds or more after the first one lands on the notice that has moved up or down there. That one opens its page too and leaves the list; faster double clicks opened only one.
- **Smallest repair:** In Popup.qml set card.ready to false and restart the timer awake also when `top` changes while the card is on the screen.
- **Test:** UNIT (desktop kit): two notices, two presses 0.4 and 0.45 seconds apart at the same place through one connection; only one window may open.
- **Seen in:** A run (d1.sh, one connection of the pointer for both presses): with 0.20, 0.30 and 0.35 s between the presses 'cards before 2, after 1', only Settings opened; with 0.40 and 0.45 s 'after 0', Settings and TGOS Security both ran. Code: Popup.qml:83-94, the 500 ms in which a press does not count start only when a card appears, not when it glides to a new place (Behavior on top, line 78).

### NB-57 A partition of a USB disk can be named with a size up to 12 percent too large

low, rare, shown by a run, new since 0.1.10

- **When:** A USB disk with several partitions, one of them up to 12 percent below 32, 64, 128, 256 or 512 GB.
- **What happens:** On a USB disk with several partitions, one that is up to 12 percent smaller than 32, 64, 128, 256 or 512 GB gets that size as its name: 230 GB becomes "256 GB USB", 460 GB becomes "512 GB USB". It is only a name, for partitions without a label (with a label it is the second line while the drive is closed); once the drive is open the real free space stands below it.
- **Smallest repair:** Do the generous rounding of line 47 only when sectors equals whole, that is when the partition stands for the whole disk.
- **Test:** UNIT in tests/test_drive_names.py: pc.disk('sdb', 500107862016, 'usb', {1: 230*GB, 2: 270*GB}) gives '230 GB USB' and '270 GB USB', and the sticks of 31 and 246 GB keep '32 GB USB' and '256 GB USB'.
- **Seen in:** Ran the helper through PC of tests/test_drive_names.py: 500 GB disk with 230 and 270 gives '256 GB USB' and '270 GB USB'; 1 TB disk with 460, 115 and 425 gives '512 GB USB', '128 GB USB' and '425 GB USB'; the same 230 and 270 on a built-in disk give '230 GB HDD' and '270 GB HDD'. Two halves of a 1 TB disk give '500 GB USB' twice, which is right. Code: image/files/usr/libexec/tgos/tgos-drive-names:46-47 rounds whatever is external, also when line 34 has kept the partition's own size. That a copy ends with a full drive is overdrawn, because the free space shown is the real one. Not in v0.1.10.

### NB-58 A name that a person gave to the partition, and not to its file system, is replaced by the size and kind

low, rare, shown by a run, new since 0.1.10

- **When:** A partition with a name in the partition table but no label of its file system (for example `mkpart Photos`).
- **What happens:** A partition named 'Photos' in the partition table, without a label of its file system, is '4 TB HDD' in Files, where KDE showed 'Photos'. The drive is there and opens; only its name is lost from the list.
- **Smallest repair:** In tgos-drive-names take ID_PART_ENTRY_NAME as the name when there is no label, except for the names that programs give by themselves ('Basic data partition', 'Microsoft basic data', 'EFI System Partition', 'primary', 'Linux filesystem', 'root' and the like).
- **Test:** UNIT: tests/test_drive_names.py with a partition name of a person, and with each of the names that programs give.
- **Seen in:** Ran image/files/usr/libexec/tgos/tgos-drive-names with the PC class of tests/test_drive_names.py: ID_PART_ENTRY_NAME=Photos and no file system label gives {'TGOS_DRIVE': '4 TB HDD', 'UDISKS_NAME': '4 TB HDD'}; with a label no UDISKS_NAME comes. In the desktop: KDE's words show 'Photos', TGOS's list shows '4 TB HDD' for the same drive. The helper reads only ID_FS_LABEL. The base's automounter does use the partition's name (ublue-os-media-automount.py:43 and :89, PARTLABEL). Not in v0.1.10.

### NB-59 With letters of 16 points and more, the lines of the drives in Files run into each other

low, rare, shown by a run, new since 0.1.10

- **When:** Settings, Fonts: 14 to 16 points. Open Files.
- **What happens:** Somebody sets the system's font to 16 points or more in System Settings. In the list of drives in Files the name, the free space and the bar overlap, by a few pixels at 16 points and so much at about 20 that they are hard to read.
- **Smallest repair:** Compute the height: the larger of 52 and the heights of both fonts plus the bar and a gap.
- **Test:** UNIT in the desktop kit with the fonts 16/14 and 20/18 and two drives: a picture, and a check that the height of a line is at least the sum of its parts.
- **Seen in:** packaging/look/build/style/patches/0002-drives.patch (tgosplaces.cpp): DriveHeight = 52 is fixed, and Places::height() doesn't look at the font. A run, picture the picture fonts.png (desktop kit, UNIT; general font / small font in points): 10/9 and 12/11 are fine; at 14/12 and 14/14 a name touches the bar above it; at 16/14 they overlap by a few pixels and can still be read; at 20/18 the lines run over each other.

### NB-60 A USB stick or external drive named RECOVERY, such as Windows' recovery drive, is not in Files' list

low, rare, shown by a run, 0.1.10 has it

- **When:** Plug in a FAT32 stick named RECOVERY, or an external drive with an NTFS or FAT part named Recovery.
- **What happens:** A rule of udisks hides FAT and NTFS partitions with that name on every drive, and TGOS's new helper lifts it only for a lone start partition. Files and the desktop don't list the stick; programs for partitions still show it.
- **Smallest repair:** In tgos-drive-names print UDISKS_IGNORE=0 for an external partition with a file system whose type is an ordinary data type (0x07, 0x0b, 0x0c, ebd0a0a2-...). Built-in recovery partitions and those with a recovery type stay hidden.
- **Test:** UNIT: ask the helper about an external vfat partition RECOVERY (expect 0), a built-in one, and an external one of type de94bba4-... (nothing). Then a real stick made by Windows. The rule comes from the base and not from this build, so 0.1.10 doesn't list it either (read: v0.1.10 has no helper; its own base was not unpacked here).
- **Seen in:** Ran the base's own `udevadm test` on a vfat image labeled RECOVERY, with the base's rules: `ID_FS_LABEL=RECOVERY ... UDISKS_IGNORE=1` (80-udisks2.rules:163-165). Ran tgos-drive-names for an external vfat partition RECOVERY of type 0x0c and an external ntfs one named Recovery: both print only TGOS_DRIVE=32 GB USB and TGOS_DRIVE_EXTERNAL=1, no UDISKS_IGNORE=0 (tgos-drive-names:67-70 lifts it only for a lone start partition).

### NB-62 Two steps where a password is typed blind do not say so, next to a sentence that promises stars

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** The dashboard's step `sudo mokutil --enable-validation`, and the help page's `passwd NAME` in the rescue shell.
- **What happens:** The help says "If it asks for your password, each character shows as a star", which is true of sudo's question. The new passwords that `passwd NAME` in the rescue shell and `sudo mokutil --enable-validation` ask for show nothing, and neither step says it.
- **Smallest repair:** Add "Nothing shows while you type this one" to BLUE_CHECKS and to step 4 of "My password is not accepted", and say "when sudo asks for your password" in the two sentences about the stars.
- **Test:** UNIT: help_for() with --enable-validation must hold the new sentence; passwd of the base on a pseudo-terminal shows nothing.
- **Seen in:** help_for() for the text with `sudo mokutil --enable-validation` returns the sentence about the stars and then "The command asks for a password of 8 to 16 characters first: pick one and write it down", without a word that nothing shows (src/tgos/dashboard/simple.py:37-43). docs/when-something-goes-wrong.md:19-20 and :410 likewise. Ran the base's passwd on a pseudo-terminal: "shown while typing: nothing". mokutil could not be run ("EFI variables are not supported on this system"); its program holds "input password: " and tcsetattr, so nothing shown is read there. "Every password" is overdrawn: both texts say "your password". In 0.1.10 the help page said "nothing shows while you type", which was true of passwd too. Both steps are needed seldom.

### NB-64 The second desktop shortcut of Screenshot or Disks shows an error instead of starting it

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** "Create Desktop Shortcut" twice for a program that is started over the bus (Screenshot, Disks), then double-click the second icon.
- **What happens:** When "Create Desktop Shortcut" is used twice for a program that starts over the bus, the second file is called "NAME (2).desktop", and KDE takes that name for the program's address and shows an error. The first icon works, and a renamed one does too.
- **Smallest repair:** Pull request 423 repairs it: it is the change, which makes the second shortcut start the program, or make no second shortcut when one is there.
- **Test:** UNIT (desktop kit): two shortcuts for org.kde.spectacle.desktop, open both; Screenshot must start each time.
- **Seen in:** A run: two calls of makeProgramShortcut for org.kde.spectacle.desktop gave the links 'org.kde.spectacle.desktop' and 'org.kde.spectacle (2).desktop'; the second one shows 'Invalid service name: org.kde.spectacle (2)' (s1.png, shell.log), the first one starts Screenshot. Not confirmed: the renamed link. 'cs' (a run/s3.png) and 'Shot.desktop' (a run/x5.png) both started Screenshot. Code: shortcut.cpp:329-332.

### NB-65 A finger held on a game in the start menu opens no menu, and lifting it starts the game

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** On a touch screen, in the start menu's games, hold a finger on a game.
- **What happens:** The tile of a program answers a long press with its menu, the tile of a game does not, so "Create Desktop Shortcut" for a game can't be reached with a finger. When the finger is lifted the game starts.
- **Smallest repair:** Give Game.qml the lines of Entry.qml (finger and onPressAndHold). Pull request 423 has it.
- **Test:** UNIT (desktop kit): touch down on a game's tile, 1.4 s, a picture with the menu, touch up; the launcher's address is not called. A long press with the mouse still starts the game.
- **Seen in:** A run with touch through KWin's fake input. A finger held 1.4 s on the program "Files" opened its menu (t1.png). A finger held 1.4 s on the game "Hades" only darkened its tile (t3.png), and lifting it started the game: 'after lifting: STEAM steam://rungameid/1145360'. A run showed the same with "Portal". Code: Game.qml has no onPressAndHold in its MouseArea, Entry.qml:120 has it.

### NB-66 "Create Shortcut" for a program with a very long name fails and asks for a bug report to KDE

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 423 (E-1115, E-1116), tried without a virtual PC; not in 0.1.10
- **When:** "Create Shortcut" for a program or a web page whose name without its ending is longer than about 230 bytes (230 Latin, 115 Cyrillic or 77 Japanese letters).
- **What happens:** The starter's name is cut to 255 bytes, but KDE first writes NAME.part, which is 5 bytes longer than a file system takes, so no shortcut is made. The person sees "Unknown error code 177 ... .desktop.part. Please send a full bug report at https://bugs.kde.org."
- **Smallest repair:** Set Longest to 250 in freeName(), as the drafted branch does.
- **Test:** UNIT (desktop kit): Create Shortcut on a file of 246 letters and .exe, and on one with 80 Japanese letters: a .desktop file appears beside each and no error window.
- **Seen in:** A run (b5.png): Create Shortcut on a file of 246 letters and .exe shows exactly this window, and case.log has no new file in the folder. Code: packaging/look/build/filemenu/shortcut.cpp:82 (Longest = 255) with KIO::storedPut at :213. Only starters are hit (programs, web pages, scripts, playlists, games); links for folders and documents are not written through a .part file. A repair is drafted in pull request 423 (Longest = 250) and is not in 598eb3a37. Not in v0.1.10.

### NB-67 TGOS Security that a notice opened closes when the desktop program restarts or crashes

low, rare, shown by a run, new since 0.1.10

- **When:** Press a notice that opens TGOS Security. Then Plasma's shell crashes or is restarted.
- **What happens:** The window belongs to plasmashell's unit and goes with it, so the page with the advice closes when the desktop crashes or is restarted. Nothing is lost; it opens again from the bar or the menu.
- **Smallest repair:** In Ways.qml:86 start it as a unit of its own, as open_page() does: 'systemd-run --user --collect --quiet -- /usr/bin/tgos-dashboard --page NAME'. This fits together with the repair of NB-04.
- **Test:** UNIT: the command in Ways.qml begins with systemd-run --user. VM: press such a notice, run systemctl --user restart plasma-plasmashell, and look whether tgos.dashboard still runs.
- **Seen in:** Log of the run: a dashboard opened by a notice has plasmashell as its parent ('2749 98 python3 -m tgos.dashboard', 98 is plasmashell). After TERM to plasmashell no dashboard is left, with 'QProcess: Destroyed while process ("/usr/bin/tgos-dashboard") is still running'. After SEGV the dashboard still ran in the kit, which has no systemd. On a PC it is read, not run: the base's plasma-plasmashell.service has Restart=on-failure and no KillMode=, so systemd ends everything in its control group after a crash too, and the 'executable' engine starts the command in that group (Ways.qml:86). src/tgos/whygame.py open_page() uses systemd-run for this very reason. Not in v0.1.10.

### NB-68 With Home on another drive, the system's drive shows no free space

low, rare, shown by a run, new since 0.1.10

- **When:** /var/home lies on a second disk. Open Files.
- **What happens:** Home was put on a second drive, so the system's drive is asked at `/`, which is read-only on TGOS. Its line in Files then has only its name, without the free space and the bar that every other drive has.
- **Smallest repair:** When the drive's folder is `/`, ask for the free space at `/var` or `/etc`, the writable part of the same drive.
- **Test:** UNIT in the desktop kit with made-up drives, `/` read-only and Home on another file system: the system's drive must show a number and a bar. It fails on today's code.
- **Seen in:** packaging/look/build/places/patches/0001-drives.patch, systemFolderOf() returns `/` when Home is on another drive, and packaging/look/build/style/patches/0002-drives.patch gives a number only when `!info.isReadOnly()`; on an image-based system `/` is read-only. A run, picture homes.png (desktop kit, UNIT, made-up drives, `/` read-only, `/etc` writable with 250 MB free, Home on another drive): the line "2 TB SSD" had "250 MB free" and a bar with Home on the same drive, and has neither with Home on another one.

### NB-69 Drives on RAID or LVM without a label keep KDE's technical names, and an encrypted partition with LVM inside is a line that only gives an error

low, rare, shown by a run, 0.1.10 has it

- **When:** A partition on a RAID (md126p1) or an LVM volume (dm-1) without a label, or LVM inside an encrypted partition.
- **What happens:** Files shows "1.8 TiB Internal Drive" on one line for such a drive, which still opens as before. An opened encrypted partition that holds LVM stands as "1 TB SSD", and each press on it ends in an error.
- **Smallest repair:** Let md* and LVM's dm-* (DM_UUID LVM-*) through to the helper, with the kind "RAID" or none. For the container, set UDISKS_IGNORE=1 on a crypto_LUKS partition only while its open inside is an LVM2_member, or leave that part as it is.
- **Test:** UNIT: md126p1 and dm-1 in the made-up /sys of tests/test_drive_names.py and a check of the rule. Then VM with mdadm and with LVM in LUKS. Script: a run/n69.sh. In 0.1.10 every drive has KDE's names, and the error is KDE's own way with such a container (read, not run there); new is only that these drives look unlike the others.
- **Seen in:** Ran the kit with a made-up md126p1, an LVM volume dm-7 and a LUKS partition with LVM inside, without notes from the rule for md and dm. the picture panelmenu.png: "1.8 TiB Internal Dri..." and "465.7 GiB Internal ..." on one line beside "4 TB HDD". the picture pressed-luks.png: a press on "1 TB SSD" gives "An error occurred while accessing '1 TB SSD' ... No such interface org.freedesktop.UDisks2.Filesystem on object at path .../dm_2d6". Code: 85-tgos-drives.rules:13 lets only sd, nvme, mmcblk and vd through. Asked by hand, the helper would answer for md126p1 and dm-1 too ("1 TB SSD").

### NB-70 Turning FSR 4 off while an external RX 9000 card is unplugged is forgotten when the card is back

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** An RX 9000 in a Thunderbolt case. Unplug it, turn FSR 4 off, plug it in and sign in again.
- **What happens:** Without the card in place, 'Turn FSR 4 Off' deletes the settings file, also one that holds an earlier 'off'. At the next sign-in with the card FSR 4 is on again.
- **Smallest repair:** In disable(), also write 0 when the file already holds a 0, not only when the generator prints a line. An off that is pressed for the first time without the card can stay as it is, or get a sentence that says so.
- **Test:** UNIT: tests/test_fsr4_default.py: card there, disable, card gone, disable, card back; the session must have 0.
- **Seen in:** we ran the image's changed recipe with `just` in a made-up home, with systemd's own program reading what it leaves. Card there, off: file 'PROTON_FSR4_UPGRADE="0"', session 0. Card unplugged, nothing pressed: file kept. Card back: still 0. Card unplugged and off pressed again: 'Global FSR 4 provider and model overrides have been removed', file gone. Card back: session '1', status enable-manifest. Code: image/build/fsr4-default.py:29-36, where disable writes 0 only if the generator prints something now. So an off that was chosen with the card in place lasts through unplugging. It is lost only when somebody presses off while the card is away, and Setup Portal shows 'off' already then. D-550 says that off deletes the file on PCs without the card; it does not name a card that comes and goes.

### NB-71 The three driver rules load a driver although modprobe.blacklist= on the start line blocks it

low, rare, shown by a run, new since 0.1.10

- **State:** repaired in pull request 414, not merged yet
- **When:** rpm-ostree kargs --append=modprobe.blacklist=brcmfmac (or mt76x2u, hid_logitech), then restart.
- **What happens:** The rules ask only /etc/modprobe.d and then load the driver by its name, which modprobe does whatever modprobe.blacklist= says. So that start option has no effect for these devices.
- **Smallest repair:** In each rule ask /proc/cmdline too, with one more grep for modprobe.blacklist= or rd.driver.blacklist= with the driver's name ('-' and '_' counted as the same). Plain -b is no repair, because the base's own list would then stop the driver again.
- **Test:** UNIT: the rules' questions with a made-up /proc/cmdline that names the driver, in tests/test_tweaks_on_by_default.py.
- **Seen in:** Ran the base's modprobe -n -v (kernel 7.3.9-ogc1.1) with /proc/cmdline replaced by "quiet modprobe.blacklist=brcmfmac,mt76x2u,hid_logitech": brcmfmac, mt76x2u and hid-logitech are all still loaded by name; with -b, or by the device's alias as udev does it, nothing is loaded. Rules: 72-tgos-broadcom-wifi.rules:17-19, 72-tgos-mediatek-wifi.rules:21-22, 72-tgos-logitech-wheels.rules:25-28. The documented ways do work: the link to /dev/null in docs/tweaks.md and KI-702, and a line of one's own in /etc/modprobe.d. module_blacklist= holds: the kernel obeys the last one, and for names in an earlier one tgos-keep-blacklist writes "install NAME /usr/bin/false" on protected starts, which stops a load by name too (read, not run). D-472 already says that modprobe.blacklist= is weak, but not that these rules pass it. v0.1.10 lacks the rules.

### NB-72 The PC can fall asleep while a quiet game is open in the other signed-in account

low, rare, shown by a run, 0.1.10 has it

- **When:** Two accounts are signed in. A quiet Steam game is open in the first one, and the person at the second leaves the PC for 15 minutes.
- **What happens:** tgos-stay-awake in the second account does not see the first account's game by its name, only its work. If the game uses less than half a processor core and little network, the PC sleeps after 15 minutes without input and the game loses its connection.
- **Smallest repair:** Look for app-steam-app*.scope below every user@*.service in /sys/fs/cgroup/user.slice, or add one line to the limits in D-475 and its record.
- **Test:** UNIT: tests/test_stay_awake.py with a populated game scope in user-1001.slice while the program runs in user-1000.slice. Then VM: two accounts signed in, Plasma's sleep set to 3 minutes.
- **Seen in:** A run of a_game_is_open() with a made-up cgroup tree: `account 1000 sees a game: True`, `account 1001 sees a game: False`. The program reads only its own user's app.slice and asks only Plasma in its own session, and polkit lets the active session suspend with others signed in (org.freedesktop.login1.suspend-multiple-sessions, allow_active yes). Network, disks and processors are counted for the whole PC, so a game that uses half a processor core or 30 MB in ten minutes holds the sleep off for the other account too. Neither D-475 nor the limits in evidence/fixes/stay-awake/README.md name two accounts. v0.1.10 has no tgos-stay-awake at all and sleeps there in every case (KI-560), so this is a gap in a new protection and nothing that got worse. No real sleep was tried.

### NB-73 "No Bluetooth on this PC" also appears when somebody has switched the Bluetooth service off

low, only on purpose, shown by a run, new since 0.1.10

- **When:** bluetoothd has crashed or is switched off, or the laptop's radio key took the adapter away. Open "Pair Device...".
- **What happens:** A crash of the service is handled: the system's bus starts it again and the list comes back by itself. Only when the service is switched off or can't start does the window say that the PC has no Bluetooth; an adapter that is off or blocked by a key gets the pages "Bluetooth is off" and "Bluetooth didn't turn on", unless the key takes the adapter off the PC.
- **Smallest repair:** When nobody answers as org.bluez but /sys/class/bluetooth has an adapter, say "Bluetooth isn't running" and give the command that switches the service on.
- **Test:** UNIT with lab/bluetooth-stand-in.py on a bus that cannot start it, and a made-up /sys/class/bluetooth. The radio key needs a real laptop.
- **Seen in:** A run (bt2.sh; the bus may start the stand-in, as the base's dbus-org.bluez.service allows for bluetoothd). Service ended while the window was open: the bus started it again, and the list was back within about 3 seconds (t5a.png, t5.png). Window opened after such an end: the normal list (t1.png, t6.png). Only with the service's bus entry taken away, as when it is switched off: 'No Bluetooth on this PC. Plug in a Bluetooth adapter to add a device.' (t7.png). Code: add-bluetooth-device:27, :131 (AUTO_START), :156-158; pages 'off' and 'blocked' in lines 28-29.

## Checked, and nothing to do

- NB-74 The window for a Bluetooth PIN names the device and shows a Bluetooth sign; only its button in the bar has the key picture (handled): a run with KDE's kded6 and a Bluetooth stand-in that called RequestPinCode. First a notice came: "PIN for device 'Old Keyboard' - PIN needed to pair with Old Keyboard" with the button "Introduce PIN" (a run k0.png). Only after a press on it the window opened, 'org.kde.kded6|Introduce PIN', with a Bluetooth sign, the text "In order to pair this computer with Old Keyboard, you have to enter a
