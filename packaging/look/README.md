# TGOS's own look

Everything that makes the desktop look like TGOS is in this folder: colors, icons, the floating bar, the glass, the wallpapers, the loading picture and the
pictures of the login and lock screen. The image build runs `install.sh` like every other `packaging/*/install.sh`. **A version without the look is a build
without this folder**, and without the section "The desktop looks different after an update" of [the help page](../../docs/when-something-goes-wrong.md). An account that
has used the look gets KDE's own settings back at its next login in such a version (`files/usr/share/tgos/look-is-gone.sh`). Why it is built this way, and what was
rejected: [D-415 to D-419](../../docs/decisions.md#d-415). What was seen where: [evidence/the-look](../../evidence/the-look/README.md).

| Part | Where | Written by |
|---|---|---|
| Color schemes `TGOSLight`, `TGOSDark` | `files/usr/share/color-schemes` | `draw/colors.py` |
| The same colors for programs made with GTK 4 (the store, the dashboard, many from Flathub) | `files/etc/skel/.config/gtk-4.0/kde_window_geometry.css` | `draw/colors.py` |
| The theme for programs made with GTK 3 (Disks, Firewall, Lutris, boxes of scripts) | not kept here: `install.sh` runs the program | `draw/gtk3.py` |
| Icon themes `TGOS`, `TGOS-Dark` | not kept here: `install.sh` runs the program | `draw/icons.py`, and `draw/lines.py` for its outlines |
| Plasma style `tgos` (bar, pop-ups, buttons, fields) | `files/usr/share/plasma/desktoptheme/tgos` | `draw/style.py` |
| Wallpapers | `files/usr/share/wallpapers` | `draw/wallpapers.py` (needs numpy, scipy, Pillow and `cjxl`) |
| The two looks and the loading picture | `files/usr/share/plasma/look-and-feel` | by hand; `previews` are pictures of the running desktop |
| The bar of a new account, which "Add Panel" offers too | `files/usr/share/plasma/layout-templates/org.tgos.bar` | by hand |
| The start menu: games, pinned programs, search, power | `files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff`, `files/usr/libexec/tgos/recent-games` | by hand |
| The status panel: network, sound, Bluetooth, brightness, power, Do Not Disturb, dark mode | `files/usr/share/plasma/plasmoids/org.kde.plasma.volume` | by hand |
| The buttons of the bar, the pictures of open windows above them, their menus | not kept here: KDE's own files, taken out of its program by `resources.py` and changed in a few places by `taskbar.py`; four files of ours are in `taskbar` | by hand |
| What all of them are made of: buttons, lines, switches, sliders, fields, letters, placeholders, motion | `files/usr/lib64/qt6/qml/org/tgos/look` (the QML module `org.tgos.look`) | by hand |
| Signing in, the lock, restarting: one page for all three | `files/usr/lib64/qt6/qml/org/tgos/signin` (the QML module `org.tgos.signin`) | by hand |
| The frames that put these pages in the place of KDE's, and KDE's in theirs when ours fail | `files/usr/share/tgos/sign-in`, and `LockScreen.qml` and `Logout.qml` in `files/usr/share/plasma/shells`; `install.sh` keeps KDE's beside them as `KDE.qml` | by hand |
| The start of the sign-in program, its way back after an error, and each person's keyboard layout | `files/usr/libexec/tgos/sign-in`, `files/usr/libexec/tgos/letters`, `files/usr/lib/systemd/user` | by hand |
| The name of a button under the pointer | `files/usr/lib64/qt6/qml/org/kde/plasma/core/DefaultToolTip.qml` | by hand |
| Windows: how they come, go, are minimized, grow and snap | `files/usr/share/kwin/effects` (KWin's own scripts for it, replaced under their names) | by hand |
| Alt+Tab, and the place where a dragged window will land | `files/usr/share/kwin/tabbox/thumbnail_grid`, `files/usr/share/kwin/outline` | by hand |
| The message for volume, brightness and the like | `files/usr/lib64/qt6/qml/org/kde/plasma/workspace/osd/Osd.qml` | by hand |
| The store's front page and its picture | `files/usr/share/ublue-os/bazaar/content.yaml`, `files/usr/share/tgos/store` | the list by hand (the selection is Bazzite's work), the picture: `draw/store.py` |
| Setup Portal, in the place of Bazzite's own Portal | `files/usr/libexec/tgos/setup-portal`, and `files/usr/bin/yafti_gtk.py` that leads to it | by hand |
| Adding a Bluetooth device, in the place of KDE's wizard | `files/usr/libexec/tgos/add-bluetooth-device`, and `files/usr/bin/bluedevil-wizard` and `org.kde.bluedevilwizard.desktop` that lead to it | by hand |
| The menus of a right click | `build/filemenu`, `build/menus`, `desktop.py`, and the start menu's files ([below](#the-menus-of-a-right-click)) | by hand, three files from KDE's |
| Names after what a program does ("Files", "Terminal") | the programs' `.desktop` files | `names.py` |
| The welcome at the first sign-in, and Steam's start after it | `files/usr/libexec/tgos/welcome`, `files/etc/xdg/plasma-workspace/env/tgos-first-sign-in.sh`, `files/usr/lib/systemd/user/tgos-install-heroic.service` | by hand; its two pictures: `draw/welcome.py` |
| The menu entry "Graphics Cards" on a PC with more than one | `files/etc/xdg/plasma-workspace/env/tgos-graphics-cards.sh` | by hand; the entry: `install.sh` |
| Accounts from before the look | `files/usr/libexec/tgos/look-for-this-account`, `files/etc/xdg/plasma-workspace/env/tgos-look.sh` | by hand |
| The picture of the start, the field for a disk's password, switching off | not kept here but for two pictures with letters: `install.sh` runs the program | `draw/boot.py`; the settings are in `files/usr/share/plymouth/themes/tgos/tgos.plymouth` |
| The letters of that picture in the initramfs | `files/usr/lib/dracut/modules.d/46tgos-look` | by hand |
| The style of KDE's programs: buttons, fields, lists, tabs, menus, questions | `build/style`, compiled ([below](#the-style-of-the-programs)) | by hand, from KDE's Breeze and KDE's QML files |
| Colors of code and text in the editors | `files/usr/share/org.kde.syntax-highlighting/themes` | `draw/editor.py` |
| The bar and the main menu of Files | `files/usr/share/kxmlgui5/dolphin/dolphinui.rc` | by hand, from KDE's |
| Terminal profile and colors | `files/usr/share/konsole` | by hand |
| Bold letters that aren't thickened twice | `files/usr/lib/environment.d/60-tgos-bold-letters.conf` | by hand |

Change the drawing program and run it again, never the drawn file: `tests/test_look.py` compares the two. It also checks that every text can be read on
every ground it stands on (at least 4.5 to 1), that every icon name leads to a file, and what happens to the panel of an old account.

**The build stops when the base no longer fits.** `check.py` asks for every module, font, pointer, icon and part of the bar that the look relies on, and for every type,
property and signal of KDE's and Qt's that our QML files name. What a role of a model is called stands in no list, so that is found only by looking. `install.sh`
reads each setting back after it has written it. After the build `try-windows.py` opens windows in the image's own KWin, and a frame, a motion or an Alt+Tab that fails there stops it
too. The lab cases `the-look-on-the-desktop` and `the-windows-of-the-look` then use the desktop in a VM and take the pictures.

## The compiled parts

A style for Qt's widgets, a frame for windows, a menu that is put in order and the list of drives in Files can only be compiled programs. Each is a folder in `build/`:

| Part | What it makes | From |
|---|---|---|
| `build/frame` | the frame of windows, `org.kde.kdecoration3/org.tgos.frame.so` | `frame.cpp`, by hand |
| `build/filemenu` | the menus of files, folders and empty space in Files and on the desktop, `kf6/kfileitemaction/org.tgos.filemenu.so` ([below](#the-menus-of-a-right-click)) | by hand |
| `build/menus` | the QML module `org.tgos.menus` for the menus of the desktop, the start button, the start menu and the bar. Shortcuts and words are those of `build/filemenu` | by hand |
| `build/places` | the list of places and drives in Files and in the windows for opening and saving, `libKF6KIOFileWidgets.so.6.33.0`, in the place of the base's file | KDE's KIO 6.33.0 (LGPL-2.0-or-later and others) and our `patches/*.patch` ([D-590](../../docs/decisions.md#d-590)) |
| `../console/settings` | the page "Console Mode" in Settings, `plasma/kcms/systemsettings/kcm_tgos_console.so` ([console mode's files](../console/README.md)) | by hand |
| `build/style` | the widget style `styles/tgos6.so` | KDE's Breeze 6.8.4 (GPL-2.0-or-later and others, `LICENSES/` in its archive) and our `patches/*.patch` |

The base has no C++ compiler and the image build has no network. So the work has three steps ([D-501](../../docs/decisions.md#d-501)):

1. `build/fetch.sh DIR` runs before the image build. It fetches the packages of `packages.txt` and the archives of each part's `sources.txt`, each with a checksum.
   `lab/image-build.sh` and `lab/github/this-checkout.sh` call it.
2. `build/run.sh` runs in the first stage of `image/Containerfile`, on the same base as the image. It installs the packages there, runs each part's `build.sh` and checks
   the results: only the files that the parts' `makes.txt` name, no library or symbol that the base lacks, nothing exported but Qt's two names for a plugin, no name of a
   build folder. A library in the place of one of the base has the base's name inside and gives programs everything that the base's gives. Equal inputs give equal bytes.
3. `install.sh` copies the results, and `check.py` asks for each of them by name. The stage is thrown away.

**A new part** is a folder with a `build.sh`, a `makes.txt` (one path in each line, `usr/lib64/qt6/plugins/...` or `usr/lib64/qt6/qml/org/tgos/...`) and, if it needs an archive, a `sources.txt`. `build/lib.sh` says at its head
what a `build.sh` can use. A header that is missing is one more line in `packages.txt`.
Another folder of `packaging/` can bring a part along, with a `packages.txt` of its own: `packaging/console/settings` is console mode's page in Settings. Such a part is compiled and checked with the others, and is gone with its folder.
`packaging/kwin/library` is KWin's library with a repair ([packaging/kwin](../kwin/README.md)). A part that repairs the base can bring a `needed.sh`, which `run.sh` asks before anything else: 0 is "still needed", 3 is
"this base no longer needs it", and then the part is left out with its packages. Anything else stops the build.
A library in the place of the base's must give programs everything that the base's gives. A `lacks.txt` beside `build.sh` names what this one may leave out, with the reason.

**After a new base** `run.sh` may stop and name the lines of `packages.txt` that no longer fit. For each of them:

1. Put the new version into the address: `https://kojipkgs.fedoraproject.org/packages/SOURCE/VERSION/RELEASE/x86_64/NAME-VERSION-RELEASE.x86_64.rpm`.
2. Fetch that file and the signed one, whose address has `data/signed/KEY/` before `x86_64/`. Fedora 45's KEY is `f577861e`.
3. In the new base, `rpm -Kv SIGNED-FILE` must say `OK` to the signature, and `rpm -qp --nosignature --qf '%{SHA256HEADER}\n'` must say the same for both files.
4. Put the `sha256sum` of the first file into the line.

When the base has a new Plasma, look whether `style/sources.txt` should follow it, and whether the patches still fit: `patch` takes them without any tolerance.

To try it without an image build, the unpacked base (`tools/unpack-base.py`) under an overlay is enough: `run.sh` there, then `COMPILED=OUT packaging/look/install.sh ROOT`.

## The style of the programs

`build/style` makes one plugin, `tgos6.so`, a Qt style with the name `TGOS` ([D-500](../../docs/decisions.md#d-500), [D-502](../../docs/decisions.md#d-502)). Breeze stays in the image. When Qt cannot find or load
ours, every program and the desktop draw with Breeze.

| Part | What it is |
|---|---|
| `patches/0001-tgos.patch` | our changes to `kstyle` of Breeze. The measures are in `breezemetrics.h`. What a program gets beside its drawing (the order of the save window, the space around pages with tabs, names in titles, plain words in the window for the password of a Wi-Fi or a VPN) is in `tgosadapt.cpp` |
| `qml/base.patch` | our changes to QML files that the base has as files: controls, Kirigami, the pages of Settings |
| `qml/whole/` | changed files that the base has only inside a program: Colors and the first page of Settings, the desktop portal's questions, the question for the administrator's password |
| `qml/programs/` | our changes to QML files inside of the everyday programs, one patch for each package: Music (`elisa-player`), Photos (`koko`), Videos (`haruna`), Calculator (`kalk`) and System Updater (`bazzite-updater`) |

To change something: unpack the archive that `sources.txt` names, apply the patch, change the files, and write the patch again with `diff -ru`. The build says which versions of KDE it was made for, and stops with others.
Then look at every part of it, in light and dark: `lab/edge-cases.py the-look-of-the-programs` takes the pictures and measures how fast programs open.

The everyday programs get new versions often, so `qml/programs/` names no version. `qml/originals.py` takes the original file out of the very program that goes into the image, and the patch has to fit it to the
letter. A new version goes on by itself as long as the lines around our changes are the same. Otherwise the build stops and says which file it was: take the new original, put the change in again, and look at the
program in light and dark. A text is replaced only where the English one would be shown, so the translations of a program stay. PDF Viewer has no QML. What it draws by itself, such as the black line
around a page, stays.

- **A mistake here shows in every program**, the desktop among them. Nothing in the style may start a program, wait, or write outside of `~/.cache/tgos`.
- **A program can hold several copies of the style.** What an event filter draws is then drawn more than once, so it must not be see-through.
- **QML hands over one palette for the state that a control is in.** Its colors for "active" are those of "disabled" when the control is grayed out; `Helper::usableColor` takes the program's then.
- **Settings, System Monitor, System Updater and KDE Connect get the colors of page and side list exchanged**, through a copy of the person's colors in `~/.cache/tgos`.
- **On a screen lower than 800 points, a window with pages has 4 between its rows in place of 8**: Full HD at 150 percent has 720. Files' settings then need 611 of the 628 that the bar leaves, and 683 before.
  At 175 percent (617 points) they fit neither with this style nor with KDE's.
- **Cancel stands first in every question, and Qt gives the keyboard to the first button when a program names none.** The style then hands it on to the button that matters, so Enter answers as with KDE's own style.
- **In a question made with Kirigami, the button that matters is blue** when it is the only one beside Cancel. A page with more of them, or whose Cancel has no sign, names it with `readonly property bool matters: true`
  in the action (`qml/base.patch`, `Dialog.qml`). That changes the drawing only: Enter does not press it.

## One set of measures

Whoever draws a screen takes these, so that all of them look like one. `tests/test_look.py` reads every QML file of the look and refuses another corner, time, distance or size of letters.

| What | Value |
|---|---|
| Corners | 16 what floats (bar, menus of the bar, panel), 12 windows and the bar's buttons, 8 what is pressed inside, tooltips and menus, 4 small things |
| Distances | steps of 4: 4, 8, 12, 16, 24, 32, 48, and 6 or 10 inside a button |
| Times | 100 ms for a reaction, 200 ms for a change, 400 ms for a page: KDE's own three, so the setting for the speed of animations counts. One curve, `OutCubic` |
| Letters | the usual size, `Fonts.small` 0.9, `Fonts.page` 1.35, `Fonts.mark` 0.77 for a number in a mark; weights 400 and 600 |
| Pressed | smaller by 8 percent for a small button and by 3 percent for a card, and darker, before anything else happens |

`Fonts.small` and not KDE's `Kirigami.Theme.smallFont`: in the bar and its pop-ups KDE looks for that setting under another name than the one it is written with, and shows letters one point smaller than in every program.
A menu or panel of a fixed width grows with the letters (`Fonts.grow`).

## The icons

- **Programs of the system** (33) have a tile of our own. Steam, Lutris and every program of another maker keep their own logos.
- **Folders and files** are two shapes of our own with a sign on them: 36 kinds of folders and 25 kinds of files.
- **Everything small** is a line drawing in the color of the text: the status beside the clock, menus, toolbars, settings pages, drives, phones and networks. The
  drawings are those of [Lucide](https://lucide.dev) (ISC license, `draw/LICENSE.lucide`), an open set in one hand. `lines.py` says which drawing stands for which of
  KDE's names, turns the strokes into outlines and puts together what Lucide lacks: the strength of a Wi-Fi or mobile network and the charge of a battery.
- **What is not drawn** comes from Breeze. `lines.py` counts those names: 2,335 of Breeze's, most of them for programs that are not in the system. An icon that the start menu or the
  status panel uses must exist in Breeze or `hicolor` too, for people who choose other icons.

`lines.json` is the only result that is kept. To make it again: `python3 draw/lines.py LUCIDE/icons /usr/share/icons/breeze`, with skia-pathops and picosvg.

## The start menu

It is a widget of our own on KDE's lists of programs and KDE's search. It has the name of KDE's own menu and stands in its place, so a panel has a start
button in every version of the system, also in an older one that somebody goes back to, and pinned programs stay pinned.

- `recent-games` reads the three games that were played last from the files of Steam, Heroic and Lutris, with the readers of `tgos games`. It asks no
  launcher, changes none of their files and sends nothing. A game is opened through the address that its launcher has registered (`steam://`, `heroic://`, `lutris:`).
- The place for the games is there or not when the menu opens. A list that comes later never moves what somebody is about to press.
- The search takes no commands: "display", "sleep" and "reboot" are words here, and Enter must not run the program that has that name. KRunner (Alt+Space) still does.
- Every button changes its look while it is pressed, before anything else happens. A launcher can need ten seconds to show itself, so the screen says at once which
  game is starting.
- The words come from KDE's translations. `words.js` has the few that KDE does not have, in 21 languages.

## The menus of a right click

They have the entries of Windows 10, in its order, with the same word for the same thing everywhere ([D-580](../../docs/decisions.md#d-580)). What was seen where: [evidence/right-click-menus](../../evidence/right-click-menus/README.md).

| Where | What stands there besides KDE's own entries | Made by |
|---|---|---|
| A file, a folder, several of them (Files, desktop) | Open, Open File Location, Open With as one list, Pin to Start, Pin to Taskbar (a program's icon), Send To (desktop, zip, Bluetooth, Documents, plugged-in drives), Copy as Path, Create Shortcut | `build/filemenu` |
| A drive (Files, desktop) | Open, Eject, Format… (not on a disk that TGOS runs from) | `build/places`; the icon's file, from `org.tgos.drives.desktop` |
| Empty space in a folder | View, Sort By, Group By, Refresh, Paste Shortcut, Undo | `build/filemenu` |
| Empty desktop | View with "Show Desktop Icons" (for each screen by itself), Sort By, Refresh, Paste Shortcut | `desktop.py`, which changes three files of KDE's by their exact text |
| Start button | Store, Power Management, About This PC, Wi-Fi & Networking, Disks, Terminal, Settings, Files, Search, Run (KRunner), Shut Down or Log Out | `main.qml` of the start menu |
| Bar | Show Desktop, System Monitor, Taskbar Settings | `main.qml` of the start menu |
| A program on the bar | End Task, above Close | `taskbar.py`, `build/menus` (`endtask.cpp`), `files/usr/libexec/tgos/end-task` |
| A program in the start menu | Pin to Start, Pin to Taskbar and back, Create Desktop Shortcut, Uninstall (what came from the Store) | `Actions.qml` |
| A game in the start menu | Create Desktop Shortcut, Open File Location, Don't Show Here, Uninstall (Steam asks first) | `Menu.qml` |

- **An entry that opens a program has the program's name**, in every language: it is read from the program's own entry and is in no list of words. System Monitor is also found as "task manager" and by
  the name that Windows has for that in each language. The search reads only the keywords of its own language, so `names.py` adds the words to each language's line (`SEARCHED`).
- **"End Task" ends the program, and not only its window** ([D-583](../../docs/decisions.md#d-583)). `end-task` finds what belongs to it by the unit that systemd has for each program, and by the tree of its processes where two programs share a unit, as a launcher
  and its game can. Programs that start others are in a list there (`STARTS`): a new launcher belongs into it. It is offered for what a person has started, and for no part of the desktop: `EndTask::can` in `build/menus/endtask.cpp` and `end-task` ask the same question, and a test compares the two.
  What the person may not end goes to KDE's own program for it, with the administrator's password, as in System Monitor ([D-624](../../docs/decisions.md#d-624)). `end-task` says in single words on its output how it goes, and `endtask.cpp` makes the question and the notices of them.
  A window whose program the kernel still holds goes down to its button.
- **An entry that we do not know stays**, between Open and Send To: what a program or KDE Connect adds is not lost. A menu without the entries that every menu of Files and of the desktop has is left as it is.
- **A shortcut is a link** for a folder or a document, and a starter (`.desktop`) for a program, for a file that needs the files beside it, and on a drive that cannot hold links. The starter opens the address as a double click would, and keeps it in `X-TGOS-Target`.
  The copy of a program's own entry has `DBusActivatable=false`, because KDE takes the file's name for the program's address on the bus. Ctrl+Z takes a shortcut back.
- **A starter from outside stays one.** KDE asks before it starts a `.desktop` file that is not marked as a program, such as a downloaded one. A copy of it is asked about, too, also one that is made from the start menu, and it can be pinned
  only once somebody has said yes to that question. Only a program of the start menu's own list gets a copy that starts without it.
- **A tile of the start menu and a button of the bar open their menu when the mouse button is released.** A menu that opens during the press takes the release with it, and Qt then gives the tile or the button no second press. The press itself shows on the picture.
  A finger opens the menu of a program or a game by a long press.
- **What the start menu pins** is a program by the name of its entry (`applications:org.kde.kwrite.desktop`), a starter by its path with the same word before it, everything else as a file. KDE's list changes a bare path of a starter into that form, and nobody finds it again under the old one. `%` and `#` in the path are encoded, as in KDE's own names.
- **What stands on the bar** only KDE's desktop knows: the menu asks it with a few lines of its scripting (`evaluateScript`), also from Files. One file has several names there: the start menu says `applications:/its/path`, a new pin has an address with `%20`, and the bar writes a blank instead after its next start. So `isLauncherOf` compares files and not texts.
  A bar whose buttons nobody has changed has no list in its settings. Then the menu starts from KDE's own list, which it reads from the widget's `main.xml`.
- **The start button's menu has no first group on a low screen** (below 39 lines of text, about 700 points, for example 1920x1080 at 200 %). KDE's menus of the bar don't scroll, and the upper entries would be above the edge.
  The menu of a folder or a file leaves out, one after another and only as far as it has to, Open Terminal Here, Create New, Add to Places, Open in New Tab and in New Window, and Copy as Path.
- **Without the compiled parts** the desktop and the start menu come up with KDE's entries. The module is loaded with `Qt.createQmlObject`, because an `import` of what is missing takes the whole file with it.
- **After a new KDE** `check.py` asks for the names by which `build/filemenu` knows KDE's entries (`MENUS`), for the programs that shortcuts start (`OPENERS`) and for KDE's list of the bar's buttons, and `desktop.py` stops the build when a place that it changes reads otherwise.
- KDE's "Assign Tags" and "Move to New Folder" are off at first. All of it can be chosen in Files' settings, "Context Menu".

## The status panel

It stands in the place of KDE's sound widget, and the parts of KDE's tray for network, Bluetooth, battery and brightness go, so that nothing is there twice. It uses
KDE's own modules for all of them. A bar that somebody arranged without the panel shows it as one sign in its tray, so a PC never lacks the signs for network and sound.

- A page that waits for an answer shows gray shapes in the size of what will come. The panel keeps its size while pages change.
- A switch shows at once what was asked for, and goes back if the system refuses.

## The buttons of the bar

They are KDE's: five thousand lines that know about groups, dragging, sound, downloads and other desktops, and that KDE keeps repairing. A copy of them here would miss the repairs. So `resources.py` reads the QML
files out of KDE's compiled program while the image is built, `taskbar.py` changes a few places in them by their exact text, and the package `org.kde.plasma.icontasks` shows the result. When KDE has changed one
of those places, the build stops and names it. Four files are our own: the picture of a window, its frame with the name and the cross, the number for unread messages, and the line for a download.

The package keeps KDE's name, so every bar keeps its buttons and its pinned programs. `X-Plasma-RootPath` and a second name for KDE's program (`org.tgos.taskbar.so`) make Plasma take our files and KDE's compiled types together.

## The store

The store is Bazaar, a compiled program that nothing here changes. Its page "Curated" is a file: the selection is Bazzite's, sorted into other sections with plain names, without
three programs that the file names. `install.sh` adds two settings to its `main.yaml`, one to open on that page and one to hide its own updates, which `uupd` does every day.

- With `force-adwaita-icons=false` it takes its signs from the icon theme like every other program: window buttons, tabs and the small signs of a program's page.
- Version 0.10.0 opens its first window on "Explore" all the same: it asks for the setting before it has read the file. Only a second window opens on "Curated".
- It can freeze by itself ([KI-652](../../docs/known-issues.md)).

## Setup Portal

It shows the scripts of Bazzite's Portal (`/usr/share/yafti/yafti.yml`) in a window of our own, made with GTK 4 and libadwaita. The list and the scripts stay Bazzite's. The program
replaces `yafti_gtk.py` under the same name, so the entry in the menu, KDE's search and a guide for Bazzite open it. No line of it comes from there.

- Each thing has one control. A switch or "Remove" stands there only when the thing's own status script has said so; without an answer the line leads to a page with both choices.
- Status scripts run for the page that is open, a few at a time, for ten seconds at most. Nothing else runs before somebody presses it.
- A script runs in the terminal, because the base has no terminal for GTK 4 windows (VTE), and it can ask for a password there. The window learns through a pipe when it starts and how
  it ends. It can be closed meanwhile: the script goes on, and a window that is opened again shows it.
- An entry whose `ujust` recipe this edition doesn't have is left out. `check.py` counts them, and names everything in the list that the program doesn't know (`portal-check: NOTE:`).
- What Bazzite's program has and this one doesn't: steering with a controller, the on-screen keyboard of Steam, and the switch that opens it at each login.

`python3 -I files/usr/libexec/tgos/setup-portal FILE` shows another list.

## The first sign-in

A new account got three things at once from the base: Setup Portal, Steam with a box that somebody had to press away before the download began, and notices. Now it gets one
window with three steps: the look, the launchers, and where the rest is. Closing it at any step counts as done.

- **Who gets it.** `tgos-first-sign-in.sh` decides once, before the desktop starts, and writes one word into `~/.local/state/tgos/welcome`: `waiting` or `done`. A new account
  has none of the files that Plasma and KWin write at their first start (`plasma-org.kde.plasma.desktop-appletsrc`, `plasmashellrc`, `kwinoutputconfig.json`), and
  `/etc/skel` has none of them either. An account that has seen a desktop, in whichever version, has them. No other sign is as sure: the age of the home folder says
  nothing after a move to another disk. The name of the script matters: startplasma reads the folder in the order of the names, and `tgos-look.sh` writes the bar's
  settings into a new account, which looks used from then on ([E-1044](../../evidence/the-look/apps/README.md#on-a-whole-pc-e-1044)).
- **When it opens.** On Plasma's desktop only: not in console mode, not in a system that runs from a stick, not for an account of the system. A second start brings the open
  window to the front. Signing out while it is open is no answer, so it comes back; after three sign-ins without an answer it stays away, and Steam starts as usual.
- **Steam.** `install.sh` moves Bazzite's autostart file from `/etc/skel` to `/usr/share/tgos/steam-at-sign-in.desktop`. The end of the welcome copies it into the account,
  if the switch is on, and has systemd start the same unit as every later sign-in (`app-steam@autostart.service`). An account from before keeps its own file. What
  the box said, in ten languages, is a notice now, and Steam downloads meanwhile.
- **Setup Portal** is in the menu and never opens by itself. The autostart file that came with an account goes at its next sign-in. One that somebody switched on in the window
  of Bazzite's own Portal has other words and stays.
- **Heroic** is installed by a unit of the account's own systemd with one fixed command. It goes on when the window is closed, and a notice then says how it went. Its
  logo isn't in the image: until Heroic or the store's list of programs has brought it, a tile of ours stands there.
- **The look** is changed by Plasma's own program and Plasma's own key for the change in the evening (`AutomaticLookAndFeel`), so Settings shows the same.

## A PC with more than one graphics card

Cardwire chooses the card that programs use. On a PC with one card there is nothing to choose, so its own menu entry is hidden, and a visible copy lies in
`/usr/share/tgos/graphics-cards`. `tgos-graphics-cards.sh` counts the display controllers on the PCI bus at each sign-in and adds that folder to `XDG_DATA_DIRS`
when there are two or more.

## The notices and the calendar

Notices come at the top right as cards. The ones that were not seen, and all others that are kept, are in one panel with the calendar, behind the clock; the clock shows a bell while there is something that nobody has seen. A bar without our clock has a bell in the tray with the
same list.

KDE's service receives and keeps the notices, and KDE's program decides when each comes, how long it stays and what waits while a game fills the screen. Only what is seen is ours (D-515):

| Where | What |
|---|---|
| `/usr/lib64/qt6/qml/org/tgos/notices` | one notice (`Card.qml`), its buttons, its picture, the list, `Store.qml`, which every bell and clock asks, so that they never say two things, and `Ways.qml`, the list of what a press opens (D-595) |
| the package `org.kde.plasma.notifications` | the card on the screen (`Popup.qml`) and the bell |
| the package `org.kde.plasma.digitalclock` | the time in the bar, the panel, the month |

Both packages have KDE's names and stand before KDE's, and a second name for KDE's program (`X-Plasma-RootPath`) makes Plasma take our files and KDE's compiled types together. `bench/noticeperf.py` measures on a running desktop what a flood of notices costs, and fails above its limits.

A program of TGOS that sends a notice and ends says in the hint `x-tgos-opens` what a press opens: `overview`, `games`, `updates`, `problems`, `disks`, `files`, `usb`, `store` or `heroic`. An urgent one that can wait for the end of a game says so with the hint `x-tgos-steps-aside` (D-596).
The hint `x-tgos-hold`, with a time in milliseconds, puts a dial in place of the sign that fills up in that time (`Holding.qml`): the center button of a controller, held on the desktop (D-611). That notice goes by itself when console mode has a window.

## The other pop-ups

The tray, the clipboard and the rest are built like the notices (D-516): KDE's programs keep the lists, the disks, the players and the screens, and only what is seen is ours.

| What | Where | How KDE takes it |
|---|---|---|
| Tray and hidden signs, plugged-in devices, media player, screens, list of words | the packages `org.kde.plasma.systemtray`, `.devicenotifier`, `.mediacontroller`, `org.kde.kscreen`, `org.kde.plasma.kimpanel` | a second name for KDE's program (`X-Plasma-RootPath`), as for the notices |
| Clipboard | `/usr/lib64/qt6/qml/org/tgos/clipboard`, shown by the package `org.kde.plasma.clipboard` and at the pointer (Meta+V) | the same, and one file in KDE's module `org.kde.plasma.private.clipboard` |
| Emoji choice (Meta+.) and choice of screens (Meta+P) | `/usr/bin/org/kde/plasma/emoji/app`, `/usr/libexec/org/kde/kscreen/osd` | these programs look beside themselves on the disk before they take the page that is inside them |
| On-screen keyboard | files in the modules `org.kde.plasma.keyboard.lib` and `QtQuick.VirtualKeyboard.Styles.Breeze` | `install.sh` takes the line `prefer` out of each module's `qmldir` |
| Sounds | `draw/sounds.py` writes the sound theme `tgos` at the build | a default in `/etc/xdg/kdeglobals`; a theme that somebody chose stays. A sound that it lacks comes from KDE's Ocean |

`check.py` stops the build when one of these programs or modules no longer has the names that our files use. The question for a password (polkit) is still KDE's page: its program loads it from inside itself and never looks on the disk, so only the colors and the style reach it. The window for the password of a Wi-Fi or a VPN is KDE's too, and the style changes four of its texts ([D-561](../../docs/decisions.md#d-561)).

## What Plasma does and does not do (6.8.4)

- The settings of a look (`contents/defaults`) are copied into an account at its first start with the look, and again only when another look is chosen.
  `tgos-look.sh` makes Plasma copy them again after an update that changed them.
- The panel of an account that already exists never changes by itself. `look-for-this-account` edits it once, before the desktop starts. A Plasma update
  script can't do this job: a part taken out by one left the whole panel invisible until the next start ([evidence](../../evidence/the-look/README.md)).
- `look-for-this-account` changes only a bar in the shape that KDE gives it. A bar that somebody resized, moved, shortened or set to touch the edge stays, and so does
  the desktop of an account that has chosen another global theme or locked its settings. It keeps a copy of each file as `....before-tgos-look`.
- KDE writes the usual colors, icons and styles down as a person's own choice as soon as somebody tries others and comes back. `look-for-this-account` takes the names of Bazzite's look (`Vapor`, `breeze-dark`, `Breeze`) out once,
  or an account would have them beside TGOS's bar. Any other name stays, and so do colors with an accent color of the person's own.
- The mark `~/.config/tgos/look-3` says how many steps an account has had. A new step gets the next number, in the program and in `tgos-look.sh`; the older ones are not repeated, so what somebody took out of the bar stays out.
- What a look names stays in the copied settings when the next look does not name it. TGOS's looks name no window frame, pointer and letters, so `tgos-look.sh` takes those of the look before out of the copies.
- An older version has none of TGOS's icons and styles. `look-is-gone.sh` takes their names out of the account there and keeps them in `~/.config/tgos/names`; `tgos-look.sh` puts each back that nobody has replaced.
- A setting that a version takes out of `contents/defaults` stays in every account that had it. Set it to KDE's own value for a few versions first.
- The clock's letter weight has to be set: the default of 50 dates from an older Qt, and draws the thinnest letters.
- A frame's pieces must not contain strokes. A stroke makes a piece half a point larger than it looks, and Plasma then leaves gaps at the joints.
- When a window is maximized or touches the bar, Plasma moves the bar to the edge and makes it opaque.

## Programs made with GTK 4

The measures (corners, heights, weights, times) and the few words of the store and the dashboard that need a rule of their own are in `draw/gtk4.css`; `draw/colors.py` puts the colors
before them. A window made with GTK 4 draws its frame itself, so its corner, shadow and buttons have the numbers of the frame of every other window.

- **The bar at the top is that of KDE's programs**: the ground of a page, 40 high, a line below it, the buttons 34 apart, and the one that closes the window red with a white sign under the pointer. Our own windows (the dashboard,
  Setup Portal, the welcome, the small windows) also have their title at the left. A style sheet can't move a title, so in other programs it stays in the middle.
- **A list at the side has the ground of the window, and the page beside it the one of a page**, as in Files and Settings. A page beside a list has the class `.content-pane`. When a window is too narrow for both,
  libadwaita takes the class away, and the page has the window's ground.
- libadwaita adds 6 to the height of a bar at the top as soon as it can get a second one, also while there is none (`.collapse-spacing`).
- The boxes that scripts open with `zenity` are made with GTK 4. Their main button, the one for the Enter key, is blue.

They read their colors from the account's own folder and from nowhere else. Bazzite puts a small file for round corners there (`kde_window_geometry.css`), which every
account's `gtk.css` reads. Ours has its name and adds the colors. An account from before the look gets it at its next login if it has Bazzite's file as it came; a file
that somebody has changed stays, and so does a link. If neither file is there, `tgos-look.sh` puts both there: that is an account that was made without `/etc/skel`, or one whose files were deleted. KDE writes a
`gtk.css` with one line for its own colors into such an account. A file with nothing but this line counts as none. The colors for light and dark stand in queries (`@media (prefers-color-scheme: ...)`), so an open window follows the switch between the
two, and a program with an older GTK, which does not know them, keeps its own colors. The accent color is the one from the settings. With a look of KDE's, `tgos-look.sh` gives the account Bazzite's file again, which
`install.sh` keeps in `/usr/share/tgos/bazzite-gtk-4.0.css`.

## The picture of the start

It is a theme for the base's Plymouth, and it is part of what the security chip records ([D-525](../../docs/decisions.md#d-525)). `install.sh` draws it and names it in `plymouthd.defaults`; the image build makes the initramfs after that and writes down its digest. The sizes
are those of the loading picture (`Splash.qml`): change both together, the test compares them. To see it without a whole start: [`evidence/start-picture/vm/run.py`](../../evidence/start-picture/vm/run.py). What Plymouth can and cannot do is written down
[in the record](../../evidence/start-picture/README.md#what-plymouth-does-two-step-26134222).

Two pictures have letters in them and are drawn by hand, because the build has no program for letters: the names of the keyboard's layouts and the sign for Caps Lock. When the build says that the names are no longer as they were, take `ply-keymap-metadata.h` from the
new Plymouth's source, run `draw/boot.py --letters`, and put the new checksum into `check.py`.

## Programs made with GTK 3

Disks, Firewall, Input Remapper, Web Apps, Lutris and the boxes that scripts open with `yad`. `draw/gtk3.py` writes their theme while the image is built, from the rules
of [adw-gtk3](https://github.com/lassekongo83/adw-gtk3) (`draw/adw-gtk3.css`, kept as it came) with the colors, corners, weights and times of the look, and `draw/gtk3.css` behind them.

- **It has the name of KDE's theme, `Breeze`, and stands in its place** ([D-520](../../docs/decisions.md#d-520)). KDE hands its colors to a theme of that name only. The theme names KDE's colors
  and has none of its own, so an open window follows the switch between light and dark and another accent color.
- GTK leaves out a rule that it cannot read and tells nobody. `check.py` therefore lets the image's own GTK 3 and GTK 4 read both sets of rules, and the build stops at the first line that they do not understand.
- The base's KDE writes colors for GTK 3 into the account and no pictures for the buttons of a window: the program that draws them (`plasma-csd-generator`) isn't in the base. The signs are always the theme's.
- `:not(#x)` in a selector is always true. It makes a rule count more than those of adw-gtk3, which name every state; GTK 3 has no `!important`.
- **GTK 3 gives a picture the color of the words only when the name of its file ends in `-symbolic.svg`.** With any other name it stays as it is drawn, and nothing says so. The signs of a window's buttons are
  written by `draw/gtk3.py` in the shapes of `build/frame/frame.cpp`, for the theme and, under the names that GTK 4 asks for, for the icon theme. Change all of them together.
- **GTK 3 blurs a shadow twice as wide as GTK 4 for the same number**, so its numbers for shadows are half of those in `draw/gtk4.css`. Measured beside a window of KDE's, both are the same to 1 or 2 in 100.
- It knows no height for the lines of a table, only the space around the letters (`-GtkTreeView-vertical-separator`), and it draws the ground of a chosen line once for each column. Round corners would cut that
  ground into pieces, so only lists with one column have them, and a rule can't ask for that: they are named by where they stand. The lines are nodes below the table that have its names, too. A rule with
  `>` before `treeview` therefore doesn't reach them.
- Boxes of `yad` get their space at the edge from a setting (`50-tgos-look.gschema.override`), because the program sets it itself, and a rule can't undo that. Its last button is the blue one.
- `@theme_selected_bg_color` is what programs paint under a chosen thing themselves. It is the pale blue of a chosen line in a table and not the accent color: Disks writes on it in the color of its other words.
- A GTK 3 program from Flathub cannot see this theme. Flathub has a copy of KDE's for them: our colors, KDE's shapes (KI-650).
