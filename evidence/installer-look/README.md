# The installer in TGOS's look (E-1075, 2026-12-29)

What was changed is described in [packaging/look/README.md](../../packaging/look/README.md#the-installer), and why in [D-540](../../docs/decisions.md#d-540) and [D-541](../../docs/decisions.md#d-541). Level of everything on this page: **UNIT**. The installer's own
window program (Anaconda 45.30) ran in a container on a screen in memory, with made-up disks. Nothing was installed.

| Before | After |
|---|---|
| ![The main page as Fedora made it](pictures/main-before.jpg) | ![The main page in the look](pictures/main-dark.jpg) |
| ![The page about the disk as Fedora made it](pictures/disk-before.jpg) | ![The page about the disk in the look](pictures/disk-dark.jpg) |

More pictures: [the question before a disk is emptied](pictures/disk-reclaim-dark.jpg), [while it installs](pictures/progress-dark.jpg), [the last page, about the key](pictures/key-dark.jpg), and in light, which nothing chooses yet, [the main page](pictures/main-light.jpg),
[the disk](pictures/disk-light.jpg) and [the account](pictures/account-light.jpg).

## How it was tried

`lab/installer-pages` starts the installer that came with the 0.1.10 ISO, with this branch's files laid over it as `images/product.img` does. `tour.py` goes through 44 pages and questions, from the choice of the language to the last page, takes a picture of each and reports a word that is cut, a part outside its
window, a window larger than the screen, a letter that no font has, and a button in small letters.

| Walk | Result |
|---|---|
| Dark and light at 1920x1080, dark at 1280x720 and 800x600 | nothing reported on 44 pages and questions ([log](logs/walks.txt)) |
| German at 1366x768 | the name of the keyboard's layout was cut in the question for a passphrase; repaired, and nothing reported since |
| Earlier versions of the same branch: 1366x768, 3840x2160, French, Arabic, eleven disks, the keyboard alone | nothing left to report; not repeated with the last version |

## The words

`same_words.py` compares all that could be read on the 44 pages and questions of the plain installer with the same walk in the look: 1,113 texts, none missing, dark and light at 1920x1080 and dark at 1280x720. A text counts as there when it stands there, or when `words.txt` replaces it and the
replacement stands there. Nine texts are left out on purpose; the program lists each with the place that says the same. The comparison is as good as that list and `words.txt`: whether a replacement says the same as Fedora's text is for a reader to judge.

A disk that is too small was tried with made-up disks of 20 and 35 GB. The page says "TGOS can't be installed this way yet. See why" or "There's a warning about the disk. See what it says", and the question behind it names the partition and the size.

## With faults in it

The look was broken on purpose in one place at a time, and ten of the pages were walked through each time.

| Fault | What happened |
|---|---|
| Style sheet broken, or missing | the installer in Fedora's look, every page there |
| Wallpaper missing, or no picture | the same |
| The shield or the signs missing | the look without them |
| A syntax error, a missing module, a class with another name in `look.py` | Fedora's look with our words. Before the small loader existed, the syntax error ended the installer before its first page |
| An unknown name at the end of `look.py` | the look, which was already there |
| The drawing of chosen rows fails | the look, and a chosen row is filled from edge to edge |
| The name of the keyboard's layout fails | the look, with the short name "us" |

A broken `anaconda.mo` does end the installer: Anaconda reads its words before any add-on. `tests/test_look_installer.py` reads the file with the same library.

## How fast it answers

`speed.py` presses a button and measures until the first new picture, and then the longest time between two pictures while the page fades in; it fails above 200 ms and 100 ms. No graphics card, 1920x1080, three rounds ([all numbers](logs/speed-1920x1080-dark.txt)):

| | Until the first new picture | Longest time between two pictures |
|---|---|---|
| A page opens | 22 to 114 ms (worst 124; the very first visit up to 152) | 19 to 23 ms (worst 34; first visit 46) |
| Back to the main page | 93 to 108 ms (worst 114) | 20 to 33 ms (worst 40) |
| Back from the page about the disk | 236 ms (worst 246; first visit 262) | 31 ms |

The page about the disk asks Anaconda for its plan before it goes, with the look and without it; its limit is 150 ms higher.

## What is not shown

- An installation, on a virtual or a real PC. The lab case `installed-by-hand` (`lab/install-cases.py`) goes from the stick's menu through these pages to the first sign-in. It has not run yet.
- The wallpaper in the seconds before the first page: the two files for it (`etc/dconf/db/local.d/50-tgos-look`, `etc/systemd/system/anaconda.service.d/50-tgos-look.conf`) are read by a start that the container does not have.
- A screen reader. The names that Anaconda gives to its parts for one are not changed, but nobody listened.
