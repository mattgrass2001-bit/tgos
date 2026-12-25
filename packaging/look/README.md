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
| Icon themes `TGOS`, `TGOS-Dark` | not kept here: `install.sh` runs the program | `draw/icons.py`, and `draw/lines.py` for its outlines |
| Plasma style `tgos` (bar, pop-ups, buttons, fields) | `files/usr/share/plasma/desktoptheme/tgos` | `draw/style.py` |
| Wallpapers | `files/usr/share/wallpapers` | `draw/wallpapers.py` (needs numpy, scipy, Pillow and `cjxl`) |
| The two looks and the loading picture | `files/usr/share/plasma/look-and-feel` | by hand; `previews` are pictures of the running desktop |
| The bar of a new account, which "Add Panel" offers too | `files/usr/share/plasma/layout-templates/org.tgos.bar` | by hand |
| The start menu: games, pinned programs, search, power | `files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff`, `files/usr/libexec/tgos/recent-games` | by hand |
| The status panel: network, sound, Bluetooth, brightness, power, Do Not Disturb, dark mode | `files/usr/share/plasma/plasmoids/org.kde.plasma.volume` | by hand |
| The buttons of the bar, the pictures of open windows above them, their menus | not kept here: KDE's own files, taken out of its program by `resources.py` and changed in a few places by `taskbar.py`; four files of ours are in `taskbar` | by hand |
| What all of them are made of: buttons, lines, switches, sliders, fields, letters, placeholders, motion | `files/usr/lib64/qt6/qml/org/tgos/look` (the QML module `org.tgos.look`) | by hand |
| The name of a button under the pointer | `files/usr/lib64/qt6/qml/org/kde/plasma/core/DefaultToolTip.qml` | by hand |
| The message for volume, brightness and the like | `files/usr/lib64/qt6/qml/org/kde/plasma/workspace/osd/Osd.qml` | by hand |
| Names after what a program does ("Files", "Terminal") | the programs' `.desktop` files | `names.py` |
| Accounts from before the look | `files/usr/libexec/tgos/look-for-this-account`, `files/etc/xdg/plasma-workspace/env/tgos-look.sh` | by hand |
| The style of KDE's programs: buttons, fields, lists, tabs, menus, questions | `build/style`, compiled ([below](#the-style-of-the-programs)) | by hand, from KDE's Breeze and KDE's QML files |
| Colors of code and text in the editors | `files/usr/share/org.kde.syntax-highlighting/themes` | `draw/editor.py` |
| The bar and the main menu of Files | `files/usr/share/kxmlgui5/dolphin/dolphinui.rc` | by hand, from KDE's |
| Terminal profile and colors | `files/usr/share/konsole` | by hand |

Change the drawing program and run it again, never the drawn file: `tests/test_look.py` compares the two. It also checks that every text can be read on
every ground it stands on (at least 4.5 to 1), that every icon name leads to a file, and what happens to the panel of an old account.

**The build stops when the base no longer fits.** `check.py` asks for every module, font, pointer, icon and part of the bar that the look relies on, and for every type,
property and signal of KDE's and Qt's that our QML files name. What a role of a model is called stands in no list, so that is found only by looking. `install.sh`
reads each setting back after it has written it. The lab case `the-look-on-the-desktop` then uses the desktop in a VM and takes the pictures.

## The compiled parts

A style for Qt's widgets and a frame for windows can only be compiled programs. Each is a folder in `build/`:

| Part | What it makes | From |
|---|---|---|
| `build/style` | the widget style `styles/tgos6.so` | KDE's Breeze 6.8.4 (GPL-2.0-or-later and others, `LICENSES/` in its archive) and our `patches/*.patch` |

The base has no C++ compiler and the image build has no network. So the work has three steps ([D-501](../../docs/decisions.md#d-501)):

1. `build/fetch.sh DIR` runs before the image build. It fetches the packages of `build/packages.txt` and the archives of `build/*/sources.txt`, each with a checksum.
   `lab/image-build.sh` and `lab/github/this-checkout.sh` call it.
2. `build/run.sh` runs in the first stage of `image/Containerfile`, on the same base as the image. It installs the packages there, runs each part's `build.sh` and checks
   the results: only the files that the parts' `makes.txt` name, no library or symbol that the base lacks, nothing exported but Qt's two names for a plugin, no name of a
   build folder. Equal inputs give equal bytes.
3. `install.sh` copies the results, and `check.py` asks for each of them by name. The stage is thrown away.

**A new part** is a folder with a `build.sh`, a `makes.txt` (one path in each line, `usr/lib64/qt6/plugins/...`) and, if it needs an archive, a `sources.txt`. `build/lib.sh` says at its head
what a `build.sh` can use. A header that is missing is one more line in `packages.txt`.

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
| `patches/0001-tgos.patch` | our changes to `kstyle` of Breeze. The measures are in `breezemetrics.h`. What a program gets beside its drawing (the order of the save window, the space around pages with tabs, names in titles) is in `tgosadapt.cpp` |
| `qml/base.patch` | our changes to QML files that the base has as files: controls, Kirigami, the pages of Settings |
| `qml/whole/` | changed files that the base has only inside a program: Colors and the first page of Settings, the desktop portal's questions, the question for the administrator's password |

To change something: unpack the archive that `sources.txt` names, apply the patch, change the files, and write the patch again with `diff -ru`. The build says which versions of KDE it was made for, and stops with others.
Then look at every part of it, in light and dark: `lab/edge-cases.py the-look-of-the-programs` takes the pictures and measures how fast programs open.

- **A mistake here shows in every program**, the desktop among them. Nothing in the style may start a program, wait, or write outside of `~/.cache/tgos`.
- **A program can hold several copies of the style.** What an event filter draws is then drawn more than once, so it must not be see-through.
- **QML hands over one palette for the state that a control is in.** Its colors for "active" are those of "disabled" when the control is grayed out; `Helper::usableColor` takes the program's then.
- **Settings and System Monitor get the colors of page and side list exchanged**, through a copy of the person's colors in `~/.cache/tgos`.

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

- **Programs of the system** (32) have a tile of our own. Steam, Lutris and every program of another maker keep their own logos.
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

## The notices and the calendar

Notices come at the top right as cards. The ones that were not seen, and all others that are kept, are in one panel with the calendar, behind the clock; the clock shows a bell while there is something that nobody has seen. A bar without our clock has a bell in the tray with the
same list.

KDE's service receives and keeps the notices, and KDE's program decides when each comes, how long it stays and what waits while a game fills the screen. Only what is seen is ours (D-515):

| Where | What |
|---|---|
| `/usr/lib64/qt6/qml/org/tgos/notices` | one notice (`Card.qml`), its buttons, its picture, the list, and `Store.qml`, which every bell and clock asks, so that they never say two things |
| the package `org.kde.plasma.notifications` | the card on the screen (`Popup.qml`) and the bell |
| the package `org.kde.plasma.digitalclock` | the time in the bar, the panel, the month |

Both packages have KDE's names and stand before KDE's, and a second name for KDE's program (`X-Plasma-RootPath`) makes Plasma take our files and KDE's compiled types together. `bench/noticeperf.py` measures on a running desktop what a flood of notices costs, and fails above its limits.

## What Plasma does and does not do (6.8.4)

- The settings of a look (`contents/defaults`) are copied into an account at its first start with the look, and again only when another look is chosen.
  `tgos-look.sh` makes Plasma copy them again after an update that changed them.
- The panel of an account that already exists never changes by itself. `look-for-this-account` edits it once, before the desktop starts. A Plasma update
  script can't do this job: a part taken out by one left the whole panel invisible until the next start ([evidence](../../evidence/the-look/README.md)).
- `look-for-this-account` changes only a bar in the shape that KDE gives it. A bar that somebody resized, moved, shortened or set to touch the edge stays, and so does
  the desktop of an account that has chosen another global theme or locked its settings. It keeps a copy of each file as `....before-tgos-look`.
- A setting that a version takes out of `contents/defaults` stays in every account that had it. Set it to KDE's own value for a few versions first.
- The clock's letter weight has to be set: the default of 50 dates from an older Qt, and draws the thinnest letters.
- A frame's pieces must not contain strokes. A stroke makes a piece half a point larger than it looks, and Plasma then leaves gaps at the joints.
- When a window is maximized or touches the bar, Plasma moves the bar to the edge and makes it opaque.

## Programs made with GTK 4

They read their colors from the account's own folder and from nowhere else. Bazzite puts a small file for round corners there (`kde_window_geometry.css`), which every
account's `gtk.css` reads. Ours has its name and adds the colors. An account from before the look gets it at its next login if it has Bazzite's file as it came; a file
that somebody has changed stays. The colors for light and dark stand in queries (`@media (prefers-color-scheme: ...)`), so an open window follows the switch between the
two, and a program with an older GTK, which does not know them, keeps its own colors. The accent color is the one from the settings.
