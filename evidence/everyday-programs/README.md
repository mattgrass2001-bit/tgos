# The everyday programs: what was seen where (E-1060 to E-1068, 2026-12-24)

What it is and how it is built: [packaging/apps](../../packaging/apps/README.md). Why: [D-530 to D-534](../../docs/decisions.md#d-530).

**In short:** a TGOS installed from its ISO had no program for photos, videos, music, PDF files, sums or the web. From version 0.9 on it has the first five in the system, brings Firefox by itself, answers
when somebody opens an installer or an office file, and hides what a player has no use for. Accounts and PCs from before keep what they had.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look_apps.py` | the program that keeps an account's choices, on made-up homes; the names and the answers of both small windows; every button of them and the download's steps, with stand-ins for GTK, NetworkManager and Flatpak; the list of packages; what is hidden, on made-up bases | UNIT |
| A container | the pinned base's own files with the packages in place, Plasma 6.8.4 on another compositor (sway) without a graphics card: pictures, clicks, Dolphin, Settings, the real download of Firefox from Flathub | UNIT: nothing started |
| The lab cases `the-everyday-programs-of-a-new-pc` and `typing-japanese-korean-and-chinese` (`lab/edge-cases.py`) | a VM on one of GitHub's machines: a first sign-in without a network, then with one, by keyboard, with pictures | VIRTUAL: [passed](#on-whole-virtual-pcs-e-1068) |

## What the base has (E-1060)

Read from the `.desktop` files of Bazzite 45.20261221, the pinned base, and tried with KDE's own `kde-open`:

- No program for `image/*`, `video/*`, `audio/*`, `application/pdf` or `x-scheme-handler/http`, and no calculator. Bazzite's installer adds such programs as Flatpaks from a list; TGOS's ISO has no such list.
- `.docx` and `.xlsx` open in Ark, the archive program. `.deb` and `.rpm` too. `.exe` and `.msi` have no program.

Thirteen programs were then started with TGOS's look, light and dark, with the same photo, video, song and PDF file:

| For | Taken | Looked at and not taken |
|---|---|---|
| Photos | Koko | Gwenview (three bars of buttons), Loupe (GTK) |
| Videos | Haruna | Dragon Player (no subtitles from a file, no list), Showtime (GTK, 208 MB, replaces packages of the base) |
| Music | Elisa | Decibels (GTK, needs GNOME's JavaScript) |
| PDF files | Okular | Papers (GTK), Okular's version for touch (too few functions) |
| Sums | Kalk | KCalc (menu bar, a line of states), GNOME's calculator (GTK) |

All five that were taken are KDE projects under the GPL or LGPL, which allow shipping them, and had a release in the last month.

## The packages in the image (E-1061)

- 22 packages: the five and 17 that they need and the base lacks. 84 MB installed. The layer is 75 MB to load: 32 MB for the programs (26 MB as packages), the rest is rpm's list of all packages, one file of 136 MB that every change writes anew.
- Installed twice, in two copies of the base: the same files, byte for byte, with rpm's list and its index (`diff -r` finds nothing). The first comparison had left out the index (`rpmdb.sqlite-shm`), which had a random number in it: a second review found that, and `packages.sh` now takes the number out and looks. A second run on a system that has them installs nothing.
- `rpm -V` finds nothing changed in them. On the NVIDIA base `rpm --upgrade --test` is content, and it has none of the 22 either.
- A package with one changed byte: `packages.sh` stops with "not the packages of rpms.txt", and `fetch.sh` brings it again. When Fedora's mirror no longer has a version, `fetch.sh` puts it together from Fedora's build server: all 22 came out with the checksum of the list, and so did a package whose signed copy is gone there (Okular 26.08.3, by its signature).

## The way to a browser (E-1062)

In the container, with the real Flathub: a link opens the window "Web Browser". The download through it took 25 seconds there and ended with Firefox. The globe in the bar turned into Firefox's button by itself, back into the globe when Firefox
was removed, and into Brave's when only Brave was there. Without a connection the window says "You're offline", over a metered one it asks first, and it shows the page of a Wi-Fi that wants a sign-in.

The first download is up to about 700 MB: Firefox itself has 133 MB, and the parts that all Flatpaks share (system files, graphics, codecs) the rest. With NVIDIA graphics Flatpak brings that driver too, and it is about 1.1 GB. It comes once.

On a whole virtual PC (VIRTUAL, GitHub's run 51682811330, an earlier state of this branch over the day's developer build): the PC was offline at the first sign-in, and a link opened the window that says so. **80 seconds after the connection Firefox was there and had
opened that link.** It did not come back after it was removed, and over a metered connection the window asked first. In the same run the five programs, the text editor and the answers for installers opened in light and dark. Three checks of that run failed because
they asked in the wrong way: for the default browser outside the desktop's own surroundings, for a Wi-Fi's page at an address where NetworkManager's question never arrives, and for names in a list that holds only the rows in sight.

## Which program opens what (E-1063)

KDE's own answer was asked for 36 kinds of files with the new list: each goes to the program that the list names. A made-up account from before, with VLC, Gwenview and Brave from Flathub and one choice of its own, kept 25 kinds of files with
these programs, and its own choice stayed. The second sign-in changed nothing. The program takes 0.07 s.

## Installers and office files (E-1064)

`.deb` and `.exe` were double-clicked in Dolphin, and the window opened. An `.exe` first gets KDE's own question "Would you like to launch this file?". The answers were tried on 30 names of real installers. All pages of both windows were looked at in light and dark.

## Typing in Japanese, Korean and Chinese (E-1065)

Read in the base: IBus with Anthy, Hangul, Libpinyin and others is there, nothing starts it, and KWin starts the program that `InputMethod` in `kwinrc` names. The program that sets it at the first sign-in is tested on made-up accounts. On a whole virtual PC (the same run) a word in Japanese could be typed at the first
sign-in, after one press of the Windows key and the space bar. The same account in Korean could not, and in Chinese it got Japanese letters: IBus writes its list of languages once, at its very first start, and Korean begins with Latin letters until somebody presses a
key that only Korean keyboards have. Both are repaired since then, and all three can be typed ([E-1068](#on-whole-virtual-pcs-e-1068)).

## Out of sight (E-1066)

In the container, before and after: KDE's lists have three looks of Breeze and TGOS's two, four Plasma styles, five color schemes, and no pointers or icons of Oxygen anymore. Settings finds only "Disks & Cameras" for "camera". An account on the hidden style `oxygen` got the same desktop as before. An account
could take the page of activities back, and not the two pages that the base locks. KDE's background service did not load the request for donations.

## On whole virtual PCs (E-1068)

2026-12-29, the candidate of version 0.9.0 (`dev-g9a53e15`, digest `22be61f6c772...`) on three virtual PCs of GitHub's machines ([run 52516174848](https://github.com/mattgrass2001-bit/tgos/actions/runs/52516174848), VIRTUAL). No graphics card: the processor draws.

| Case | Result |
|---|---|
| [`the-everyday-programs-of-a-new-pc`](../M4/0.9.0/cases/the-everyday-programs-of-a-new-pc-evening.txt) | passed, 49 checks |
| [`typing-japanese-korean-and-chinese`](../M4/0.9.0/cases/typing-japanese-korean-and-chinese-words.txt) | passed, 10 checks |
| [`packages-of-ones-own-beside-the-everyday-programs`](../M4/0.9.0/cases/packages-of-ones-own-beside-the-everyday-programs-layers.txt) | passed, 7 checks |

- **Firefox:** a new PC without a network says that it is offline, and gets Firefox when it is online. On a metered connection it asks first, and after "Not Now" nothing was downloaded until the button was pressed. Behind a hotel's page the page opens in the small window, and after the agreement the download begins.
- **The five programs** open their files in dark and in light, and so do the answers for an Epic installer, an office file and a program for another Linux.
- **Typing:** `日本`, `한글` and `你好` arrived in a file at the first sign-in in each language, after one press of the Windows key and the space bar. Korean as a later, third language of one account is in the list too: one press changes between the
  last two, and with the Windows key held a second press of the space bar reaches the third.
- **Packages of one's own:** `mpv` beside the video program, and one of the five left out and brought back.

Earlier runs of these cases failed on steps of their own, not on the image: a download that was over before the case looked, times of files that `rpm -V` counts as changes, and Korean typed while Chinese was chosen.

**Not shown:** a store that is slow or fails, a full disk during the download, two accounts, and another browser in Firefox's place.
