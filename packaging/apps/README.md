# The everyday programs

A new TGOS had no program for photos, videos, music, PDF files or sums, and no web browser. This folder brings them, decides which one opens which file, and takes out of
sight what a player has no use for. Why it is built this way and what was rejected: [D-530 to D-534](../../docs/decisions.md#d-530). What was seen where:
[evidence/everyday-programs](../../evidence/everyday-programs/README.md).

| For | Program | Name in the start menu | How it arrives |
|---|---|---|---|
| Photos | [Koko](https://apps.kde.org/koko/) | Photos | in the image, as a package of Fedora |
| Videos | [Haruna](https://apps.kde.org/haruna/) | Videos | the same |
| Music | [Elisa](https://apps.kde.org/elisa/) | Music | the same |
| PDF files | [Okular](https://apps.kde.org/okular/) | PDF Viewer | the same |
| Sums | [Kalk](https://apps.kde.org/kalk/) | Calculator | the same |
| Web | Firefox | Firefox | from Flathub, by itself, as soon as a new PC is online |

| Part | Where |
|---|---|
| The list of packages with their checksums, and what writes, brings and installs it | `rpms.txt`, `choose.sh`, `fetch.sh`, `packages.sh` |
| Which program opens which kind of file | `files/etc/xdg/kde-mimeapps.list` |
| How the programs look the first time | `files/etc/xdg/elisarc`, `kokorc`, `okularrc`, `haruna/haruna.conf`, and for new accounts `files/etc/skel/.config/okularpartrc` |
| The cover of music that has none | `files/usr/share/icons/hicolor/scalable/actions/tgos-no-cover.svg` |
| The signs of PDF Viewer's quick tools, drawn from our line signs | `pdf_tools.py` |
| What else is changed inside of the programs: bars, keys, colors | [`packaging/look/build/style/qml/programs`](../look/README.md#the-style-of-the-programs) |
| Accounts from before: their files keep the programs that opened them | `files/usr/libexec/tgos/apps-for-this-account`, `files/etc/xdg/plasma-workspace/env/tgos-apps.sh` |
| The button in the place of the browser, and the download | `files/usr/libexec/tgos/web-browser`, `files/usr/lib/systemd/user/tgos-browser.*`, `zz.tgos.Browser.desktop` |
| The answer for `.exe`, `.msi`, `.deb`, `.rpm` and office files | `files/usr/libexec/tgos/open-installer`, `zz.tgos.Installer.desktop` |
| The shape of both small windows | `files/usr/libexec/tgos/small-window` |
| Typing in Japanese, Korean and Chinese | `files/etc/xdg/plasma-workspace/env/tgos-typing.sh` |
| What is hidden, and from where | `tidy.py`; KDE's own developer tools are in `packaging/look/names.py`, with all names |

## The packages

They go into a layer of their own, before all other files of TGOS (`image/Containerfile`). Two versions of TGOS on the same Bazzite have the same layer, so an update loads
none of it again. The build has no network: `fetch.sh` brings the 22 packages before it, and a file counts only with the checksum in `rpms.txt`. `packages.sh` then asks
rpm for Fedora's signature on each one, and gives the list of packages the time of the newest package instead of the clock's, so that two builds are the same.

**With every new Bazzite, write the list anew**, and when Fedora has repaired one of the programs:

```sh
. lab/bases.sh; podman run --rm -v "$PWD/packaging/apps:/apps:z" "$DESKTOP_BASE" bash /apps/choose.sh
```

The build stops when the base has another version of one of the packages than the list. `tests/test_look_apps.py` fails when the list was written for another base than the pinned one.

## What a person has chosen stays

- `kde-mimeapps.list` stands behind the account's own `~/.config/mimeapps.list`. A program that somebody chose in a file's properties or in Settings counts first.
- Many people have never chosen: a player from the Store was simply the only one there. At the first sign-in with this version, an account from before gets the program that opened
  each kind of file until now written into its own list. So nothing changes for it.
- Firefox comes by itself only to a PC that has never had an account before. Not to a PC that was updated, not to one with any browser, and never again after somebody canceled
  or removed it. Over a connection that is marked as metered it waits for a press on **Download**.
- Nothing is removed. A hidden program still starts by its command. An account whose settings name one of the hidden looks or
  its colors gets a copy in its own `~/.local/share` at the first sign-in, because KDE applies only what it lists (by day and by night, for example). A page of Settings comes back for an account with
  `kwriteconfig6 --file kdeglobals --group "KDE Control Module Restrictions" --key kcm_activities true`.

## What KDE does and does not do (Plasma 6.8.4, Frameworks 6.33)

- KDE asks the programs for a kind of file in this order: the lists (`mimeapps.list`), then the alphabet by the name of the desktop file, and the exact kind before the wider one. So
  the two stand-ins are called `zz.tgos...`: every real program comes before them.
- Dolphin takes the kind of an `.exe` from its name (`application/x-msdownload`), and other programs take it from the content (`application/vnd.microsoft.portable-executable`). KDE asks "Would you like to launch this file?"
  before it opens one. That question has one switch for all kinds of programs, so it stays.
- A look (`/usr/share/plasma/look-and-feel`) without `metadata.json` is not listed and still loads by its name. A Plasma style is listed unless it has a `metadata.desktop` with `NoDisplay=true`. Icon
  themes, pointers and sounds have `Hidden=true`. A color scheme has nothing of that kind, so its file has another ending, `.hidden`.
- Settings leaves out the pages that `[KDE Control Module Restrictions]` in `kdeglobals` names. The base locks that whole group (`[$i]`); here only its own two lines are locked.
- The file with the switches of KDE's background service is still called `kded5rc`.
- Okular reads `okularpartrc` only from the account's own folder, so a default for all accounts has no effect. A new account gets the file with its home: gray around the page. Without it the gray is mixed from the window's color, and in the
  light look it comes out blue.
- Haruna has no setting for the shape of its seek bar. The thin line is one of our changes inside of the program.
- Okular draws the black line around a page, the yellow frame in the small pages and the signs of its quick tools itself. Only the signs come from files that can be exchanged. Without space between the pages
  (`RowSpacing=0`) the black line goes away, and then nothing shows where a page ends.
- `check.py` stops the build when a program no longer reads one of our first settings.
