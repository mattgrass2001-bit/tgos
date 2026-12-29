# A link on a PC without a web browser (IN-06)

**The repair on this page is not in version 0.9.** Before the release Firefox began to come by itself on a new PC, and until it is there a program of TGOS takes every link ([D-531](../../../docs/decisions.md#d-531), [record](../../everyday-programs/README.md)). So the
question in the dashboard was taken out again. The page stays for what it says about the base.

2026-12-24, for the version after 0.1.10. Level: **UNIT**. The real window was opened too, with the programs of the unpacked base and a stand-in for the updates' program. No VM and no PC.

## What the base does

TGOS's ISO holds the system's image and the installer's packages, and no Flatpak. The image has no web browser. So a PC that was installed from the ISO has none until somebody installs one:

- `usr/share/applications/mimeapps.list` names `org.mozilla.firefox.desktop` for `https`, and KDE's own list names Falkon. Neither is in the image, and Gio passes over a program that is not there: `Gio.AppInfo.get_default_for_uri_scheme("https")`
  gives nothing, and `get_all_for_type()` an empty list. So this one question is enough to know.
- Nothing installs a browser at the first start. `bazzite-flatpak-manager` adds the source Flathub and writes settings for a Firefox that may come later. The folders for Flatpak's `preinstall` are empty. `bazzite-user-setup` installs no app.
- The app store Bazaar is a part of the image, not a Flatpak. `io.github.kolunmi.Bazaar.desktop` is registered for `appstream:` addresses and is the only program for them. KDE's list prefers Discover, which is not in the image.
- Bazzite's own installer brings Firefox, so a PC that came over from Bazzite has it.

GTK gives a link to the desktop's portal when it finds no program. KDE then asks "Choose an application to open" the address, with a long list of programs of which none is a web browser. Its button "Find More in Discover" names a program that is
not in the image. Nothing there says that a browser is missing or how to get one.

![KDE's question after a press on "What's new in this version", with the code before](before-kde.png)

## What was done

`with_links()` and `open_link()` in `src/tgos/dashboard/app.py`. Every link of the dashboard goes through them: the two buttons on the page Updates, and the addresses in the texts of all pages and of the window "The dashboard couldn't open". When a program for the
address is there, GTK opens it as before. When there is none, the window says that this PC has no web browser yet, shows the whole address for a phone, and offers "Get Firefox".

"Get Firefox" opens `appstream://org.mozilla.firefox`: the page of Firefox in Bazaar, with the size of the download, the button Install and the progress. The dashboard downloads and installs nothing. Bazzite's own notice about
Fcitx uses the same form of address, and Bazaar's source takes what follows `appstream://` as the name of the app (`open_appstream_take` in `src/bz-application.c`). When no program opens the address, a second message says where to find the store.

![What "Get Firefox" opens: the upper part of Bazaar's page](store.png)

![The message on the page Updates, at twice the size](updates.png)

## What this does not do

- `flatpak install --user flathub org.mozilla.firefox` with a progress bar of our own was not built: the store does the same, and shows the size before the download.
- The help page is not on the PC. Without a browser and without a phone nobody can read it.
- Links of other programs stay as they are: Bazzite's "Documentation" in the app menu, and the button in its notice about NTFS and exFAT drives. They use `xdg-open`, which opens the text editor Kate with the page's source. In TGOS's own files only the dashboard opens web pages. `tgos-crash-report`,
  `tgos-show-notice` and the notice at the login open none, and `60-custom.just` only downloads files.
- The button Install in Bazaar was not pressed. At its first start Bazaar shows "Refreshing" for half a minute or longer, until it has Flathub's catalog.

## Seen

| What | Level | How |
|---|---|---|
| Without a program for `https`, a press on either button of the page Updates, or on an address in a text, shows the message with the whole address. "Not now" does nothing. "Get Firefox" opens the store's address and runs no command. A store that does not open is said. With a program for `https` nothing changes | UNIT, with stand-ins for GTK | `tests/test_dashboard_window.py`, the last part. Six tests, all fail on the code before |
| The same with the real window: GTK 4.24 and libadwaita 1.10 of the base, pressed with the mouse. Links on the page Updates, in a text and in the subtitle of a row. The code before leads to KDE's question | UNIT (the base's programs in a container, Xvfb, automated input) | [runs.txt](runs.txt), made with [tools/run.sh](tools/run.sh) and [tools/press.py](tools/press.py) |
| "Get Firefox" starts Bazaar with `appstream://org.mozilla.firefox`. With a network it shows Firefox's page, with the button Install and the size (132 MB and 260 MB for the runtime). It stays open when the dashboard is closed | the same | the same, [store.png](store.png) |
| A browser that is installed while a program runs is found by it, so the dashboard need not be opened again | the same, with Gio alone | the end of [runs.txt](runs.txt) |

In a VM: install from the ISO, log in, press "Help page: when something goes wrong", take a picture, press "Get Firefox", then Install in the store, and press the link again **[UNTESTED]**.

## Review

A second review tried to break the first form of this change. What it found, and what was changed:

- **"Without a browser a press does nothing visible" was wrong.** Held. Our container had no system bus, and without it KDE's portal does not answer. With one KDE asks for a program (above). The repair is still needed. This page, the comment in
  `app.py` and a test's description are corrected, and `tools/run.sh` now starts the bus and both portals.
- **The tests did not see it when the links in rows stopped working:** the stand-in row had its label in the first place, the real one has it behind the icon and the title. Held. The stand-in now has the same order, and with `with_links()`
  looking only at the first child the test fails. The real row was pressed too.
- **The store had crashed in our runs, and this page did not say so.** Held: the missing system bus was the reason. With it, Bazaar runs, and with a network it shows Firefox's page.
