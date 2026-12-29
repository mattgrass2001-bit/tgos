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

`lab/installer-pages` starts the installer that came with the 0.1.10 ISO, with this branch's files laid over it as `images/product.img` does. `tour.py` goes through 47 pages and questions, from the choice of the language to the last page, takes a picture of each and reports a word that is cut, a part outside its
window, a window larger than the screen, a letter that no font has, a button in small letters, a step that did not come about, and in a part that scrolls a hidden line of an error, column of a table, check box or chosen disk.

| Walk | Result |
|---|---|
| Dark and light at 1920x1080, dark at 1280x720 and 800x600 | nothing reported on 47 pages and questions ([log](logs/walks.txt)) |
| German at 1366x768 | @@ |
| German at 800x600, with a disk of a long name; six disks of 4 TB, four of them of one model, at 1366x768 | see [What a review found](#what-a-review-found) |
| Earlier versions of the same branch: 1366x768, 3840x2160, French, Arabic, eleven disks, the keyboard alone | nothing left to report; not repeated with the last version |

## The words

`same_words.py` compares all that could be read on the 47 pages and questions of the plain installer with the same walk in the look: 1,237 texts, none missing, dark and light at 1920x1080 and dark at 1280x720. A text counts as there when it stands there, or when `words.txt` replaces it and the
replacement stands there. Nine texts are left out on purpose; the program lists each with the place that says the same. The comparison is as good as that list and `words.txt`: whether a replacement says the same as Fedora's text is for a reader to judge.

A disk that is too small was tried with made-up disks of 20 and 35 GB. The page says "TGOS can't be installed this way yet. See why" or "There's a warning about the disk. See what it says", and the question behind it names the partition and the size.

## What a review found

A second review tried to break the look on 2026-12-29 and found 27 faults, each confirmed by a third look; a 28th was a matter of taste. All are repaired. The ones that count most for somebody who installs:

| Found | Now |
|---|---|
| A question with several errors showed the first lines and nothing that said that more follows. The box was as high as its text only while no line wrapped | the box grows with the lines that wrapped, up to half the screen, and has a scroll bar that stays when it is not enough |
| On the second visit to the page about the disk, and after "Refresh...", the cards were wider, and with four disks the chosen one lay partly outside the view | each new card gets its shape when it appears, and the page scrolls to the first chosen one |
| In "Reclaim disk space" at 800x600, the column that says what happens to a partition lay outside the window when the disk's name was long | the longest name ends in dots, and all columns are in view |
| A disk that only had the keyboard's focus looked like a chosen one | the focus is a white ring inside the card, and blue means chosen |
| At 800x600 in German "Done" lay outside the screen after a question on the page about the disk | the page is no wider than the screen |
| At 1366x768 "Encrypt my data" slid out of view when a message stood on the page | the page is closer together on a low screen, and its scroll bar stays |
| An error in a question about a mount point was gray | red |
| "Copying TGOS to the disk. This takes a few minutes." It takes [10 to 14](../M5/0.1.4/by-hand/README.md), with a bar that stands still | "This can take 15 minutes or more, and the bar stands still meanwhile." |
| "Not set up yet" for an account that nobody will make, and "Root password (Off)" in text mode | "No account will be created" and "Root can't sign in", which are right on every page that has them |
| The text installer had lost the reason why a user needs a password | it is back |

Nine more were in the lab case that installs by hand and in the programs around it. It could not have passed: it looked at a button that was darker under its own pointer, and its login never reached the installed system. `tour.py` ended well when the look had fallen off completely. Tests hold what a test without the
installer can hold.

A third review looked at these repairs only, and found eleven faults:

| Found | Now |
|---|---|
| With six or more disks, the keyboard was on the first disk, out of view, when the page was opened again and scrolled to the chosen one. The space bar then chose a disk that nobody saw | the keyboard is on the chosen disk |
| At 800x600 the custom partitioning in German and French and the account in French made the window wider than the screen, and it stayed so on every later page. Fedora's own pages do the same | the list of partitions is narrower there, and the words of a check box go on in a second line |
| "Administrator" was as gray as the line that explains it | only the explanation is gray |
| `tour.py` said "fine" when a press found no button or a question did not open. So nobody had seen the question before a partition is deleted: the step for it removed one that did not exist yet | a step that does not come about is a fault. Three steps are new: partitions that are on the disk, in both ways of dividing it by hand, and the questions before one is deleted |
| `same_words.py` let a text go that is left out on purpose, without a look at whether the page says the same elsewhere | the other text has to be there |
| Two checks of the lab cases could not fail: "no disk is chosen yet", and "the welcome is open", which found its own command | the first looks at the edges of the disks, the second leaves itself out |

The rest was in these pages and in the walk's limits. With the two questions in view, their main button became red, as on the desktop, where a button that deletes is red; and blivet-gui's sentence "Are you sure you want delete device sda2?" now says what is lost and when.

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
