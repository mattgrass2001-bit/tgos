# Every screen, and when the look is done

This is the list of everything a person can see on TGOS, taken from the files of the base (Bazzite 45.20261221, Plasma 6.8.4) on 2026-12-24. The look counts as done when every line says **own**, **fits**, **hidden** or **stays**,
and when the five points at the end hold.

| Word | Meaning |
|---|---|
| **own** | Drawn by TGOS, and seen on a virtual PC in light and dark |
| **fits** | Another maker's program with TGOS's colors, icons, letters, buttons and frames; nothing in it looks older than the rest |
| **colors** | It has TGOS's colors and icons, and still the shape that KDE or GNOME gave it |
| **old** | Nothing of TGOS is in it |
| **hidden** | Not in the menus of a new installation anymore; the program stays |
| **stays** | Another maker's face, on purpose: a store, a launcher, a game, the PC's own firmware |

The numbers in "Part" are the pieces of work that can be done side by side: **1** app style, **2** windows, **3** sign-in and lock, **4** messages and pop-ups, **5** apps not made by KDE, **6** before the desktop, **7** everyday apps and
tidying up. **0** is the start menu, the status panel, the bar and the parts that all others use.

## The desktop

| Screen | Now | What is left | Part |
|---|---|---|---|
| Colors, light and dark | own | nothing | 0 |
| Icons of the system, folders, files, status | own | the icons of the programs that part 7 adds | 0 |
| Wallpapers | own | nothing | 0 |
| The bar | own | nothing | 0 |
| Start menu, search | own | the second list of edge cases | 0 |
| Status panel: network, Bluetooth, sound, power, brightness | own | the second list of edge cases | 0 |
| Message for volume, brightness, keyboard layout | own | nothing | 0 |
| Programs on the bar: buttons, previews, right-click menu | own | the shape of the right-click menu comes from part 1 | 0 |
| Desktop: icons, right-click menu, selection | colors | the menu comes from part 1; a look at the rest | 0 |
| Search bar (Alt+Space) | the look's field, rows and buttons on KDE's layout | nothing | 0 |
| Clock and calendar | own | nothing | 4 |
| Notices and their list | own | "Restart now" asks first | 4 |
| Clipboard, plugged-in devices, media player, the arrow for more signs | own | their run on a virtual PC (KI-477) | 4 |
| Choice of screens (Meta+P) | own | their run on a virtual PC (KI-477) | 4 |
| Add widgets, edit mode, wallpaper settings | colors | part 1 | 1 |
| Emoji choice, candidate list for Chinese, Japanese and Korean, on-screen keyboard | own | their run on a virtual PC (KI-477) | 4 |
| Sounds | own, none at sign-in | their run on a virtual PC (KI-477) | 4 |

## Windows

| Screen | Now | What is left | Part |
|---|---|---|---|
| Window frames and their buttons | colors | round corners, buttons, shadow, a thin edge | 2 |
| Open, close, minimize, maximize | colors | motion that matches the bar's | 2 |
| Switching windows (Alt+Tab) | colors | a switcher of our own | 2 |
| Overview, desktop grid, tiles | colors | they are part of KWin and can't be changed; a look whether they fit | 2 |
| Dragging a window to an edge | colors | the frame of the outline | 2 |
| Mouse pointer | colors | a pointer that fits light and dark, or the reason to keep Breeze's | 2 |
| "Is not responding" and KWin's other questions | fits | nothing | 1 |

## Programs and questions made with KDE's parts

One style draws all of these, so part 1 changes them together. Each one still has to be looked at.

| Screen | Now | What is left | Part |
|---|---|---|---|
| Buttons, fields, switches, lists, tabs, menus, bars, tooltips | own | nothing | 1 |
| Files, with its side bar, properties and copy windows | fits | nothing | 1 |
| Drives: icons on the desktop, and the window that opens, ejects or formats one | own, [seen in a container](../../evidence/clear-drives/README.md) | the window is in English in every language (KI-744) | 1 |
| Settings: about 60 pages, 11 of them in an older layout | fits | the calendar's dark red (KI-610); pages that nobody needs are hidden (part 7) | 1 |
| Terminal, with the greeting and the menus of `ujust` | fits | the greeting | 1 |
| Code Editor, Text Editor, Archives, Disk Usage, Find Files | fits | the first page of Archives names the program Ark (KI-610) | 1 |
| Screenshot | fits | its own bar over the picture | 1 |
| System Monitor, About This PC | fits | nothing | 1 |
| Opening and saving files | fits | the same window for GTK 3 programs | 1 |
| "Open with", colors, fonts, printing, sharing | fits | nothing | 1 |
| Administrator password | own | words that say what is being done | 1 |
| Passwords for disks, shares, keys and the password store | fits | the name "KDE Wallet" (KI-610) | 1 |
| Permission questions: share the screen, take a picture, use the camera | own | nothing | 1 |
| Bluetooth pairing, Wi-Fi sign-in, VPN and printer windows | colors | they have the style; a look at each | 1 |
| Phone connection (KDE Connect), Remote Desktop, Desktop Sharing | fits | nothing | 1 |

## Programs made by others

| Screen | Now | What is left | Part |
|---|---|---|---|
| Security dashboard | own | the last repairs, in work of their own | |
| Store (Bazaar) | colors | the front page, the frame | 5 |
| Setup Portal, and that it opens by itself at the first sign-in | colors | its pages; one welcome in the place of three windows at once | 5 |
| System Updater | colors | part 1 draws it; its texts | 5 |
| Disks, Firewall, Input Remapper, Web Apps, Lutris | old | a GTK 3 look in our colors with our buttons | 5 |
| Message boxes from scripts (Steam's first start, Waydroid, `ujust`) | old | the same box as everywhere else | 5 |
| Graphics card choice (Cardwire) | old | draws itself and takes no look; hidden on a PC with one card | 5 |
| Programs from the Store | colors | the maker's own look, with our colors where GTK 4 or KDE draws them | 5 |
| Steam, Heroic, Epic Games, Discord, browsers, and what runs in Wine | stays | | |

## Before and after the desktop

| Screen | Now | What is left | Part |
|---|---|---|---|
| Sign-in | colors | a page of our own | 3 |
| Lock screen | colors | the same page | 3 |
| Restart, shut down, sign out | colors | the same page | 3 |
| Loading picture after the sign-in | own | nothing | 3 |
| On-screen keyboard at the sign-in | old | colors and keys | 3 |
| Boot menu, "Booting ..." | old | colors, frame, names | 6 |
| Boot picture, and shutting down | old | the shield in the place of Bazzite's name | 6 |
| Disk password, PIN and recovery key | old | the same picture, a question in plain words | 6 |
| "Preparing system", updates written while shutting down | old | the same picture | 6 |
| Installer on the USB stick: menu, pages, the last page about the key | old | colors, letters, picture, frame | 6 |
| The blue page for the key (MokManager) | stays | part of Secure Boot's loader and signed by its maker; the installer explains it | |
| Text at the start when something is broken, the kernel's last page | stays | plain text on purpose: it has to work when nothing else does | |
| The PC maker's logo and settings | stays | | |

## What a new installation lacks or has twice

| What | Now | What is left | Part |
|---|---|---|---|
| Web browser | none | one is there from the first sign-in | 7 |
| Photos, video, music, PDF, calculator | none | one program for each, with our icon and names | 7 |
| Tools for developers (two log viewers, menu editor), a second text editor, Bold Brew, ROM Properties, "Force Restart Waydroid" | in the menu | hidden | 7 |
| Settings pages for digital cameras, audio CDs, activities and a second task switcher | in Settings | hidden | 7 |
| Other makers' looks in Settings (Vapor, Oxygen, old icon sets) | in Settings | hidden | 7 |
| Announcements of Bazzite, KDE's request for donations | notices | off, with the credit in About This PC | 7 |

## When it is done

1. No line above says "colors", "old" or "none".
2. The lab case has a picture of every line that is "own" or "fits", in light and dark, from a complete system built from `dev`, and somebody who did not draw them has looked at all of them side by side.
3. Every button answers its press in the same way, and everything that waits for an answer shows a placeholder.
4. The performance test passes for the bar, the start menu, the status panel, windows and the change between light and dark, and the look costs no more memory, processor time and time at the sign-in than its limits allow.
5. A round of edge cases over the whole look has nothing open that a person would run into.
