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

`lab/installer-pages` starts the installer that came with the 0.1.10 ISO, with this branch's files laid over it as `images/product.img` does. `tour.py` goes through 53 pages and questions, from the choice of the language to the last page, takes a picture of each and reports a word that is cut, a part outside its
window, a window larger than the screen, a letter that no font has, a button in small letters, a step that did not come about, and in a part that scrolls a hidden line of an error, column of a table, check box or chosen disk.
It also compares what the look shows with what the installer knows: which disk is chosen, which entry is missing, which button is the main one and which one deletes.

| Walk | Result |
|---|---|
| Dark and light at 1920x1080, dark at 1366x768 and 1280x720 | nothing reported on 53 pages and questions ([log](logs/walks.txt)) |
| Dark at 800x600, German at 1366x768 | nothing reported on 52, before the last four repairs. Dark at 800x600 had nothing on 53 after them either, but that log was not kept, and the German walk was not repeated |
| 45 languages at 800x600, the 13 widest pages of each | eight had a page that was wider than the screen or a line without room. Repaired, and nothing reported in these eight since |
| German at 800x600, with a disk of a long name; six disks of 4 TB, four of them of one model, at 1366x768 | see [What a review found](#what-a-review-found) |
| Earlier versions of the same branch: 1366x768, 3840x2160, French, Arabic, eleven disks, the keyboard alone | nothing left to report; not repeated with the last version |

## The words

`same_words.py` compares all that could be read on the 53 pages and questions of the plain installer with the same walk in the look: 1,400 texts, none missing, dark and light at 1920x1080 and dark at 1280x720. At 800x600 none of 1,383 was missing on 52 pages, before the last four repairs. A text counts as there when it stands there, or when `words.txt` replaces it and the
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
| "Copying TGOS to the disk. This takes a few minutes." It takes [10 to 14](../M5/0.1.4/by-hand/README.md), with a bar that stands still | "This can take 15 minutes or more, and nothing moves here meanwhile." |
| "Not set up yet" for an account that nobody will make, and "Root password (Off)" in text mode | "No account will be created" and "Root can't sign in", which are right on every page that has them |
| The text installer had lost the reason why a user needs a password | it is back |

Nine more were in the lab case that installs by hand and in the programs around it. It could not have passed: it looked at a button that was darker under its own pointer, and its login never reached the installed system. `tour.py` ended well when the look had fallen off completely. Tests hold what a test without the
installer can hold.

A third review looked at these repairs only, and found eleven faults:

| Found | Now |
|---|---|
| With six or more disks, the keyboard was on the first disk, out of view, when the page was opened again and scrolled to the chosen one. The space bar then chose a disk that nobody saw | the keyboard starts on Done, as in Fedora's look, and what it is on is in view |
| At 800x600 the custom partitioning in German and French and the account in French made the window wider than the screen, and it stayed so on every later page. Fedora's own pages do the same | the list of partitions is narrower there, and the words of a check box go on in a second line |
| "Administrator" was as gray as the line that explains it | only the explanation is gray |
| `tour.py` said "fine" when a press found no button or a question did not open. So nobody had seen the question before a partition is deleted: the step for it removed one that did not exist yet | a step that does not come about is a fault. Three steps are new: partitions that are on the disk, in both ways of dividing it by hand, and the questions before one is deleted |
| `same_words.py` let a text go that is left out on purpose, without a look at whether the page says the same elsewhere | the other text has to be there |
| Two checks of the lab cases could not fail: "no disk is chosen yet", and "the welcome is open", which found its own command | the first looks at the edges of the disks, the second leaves itself out |

The rest was in these pages and in the walk's limits. With the two questions in view, their main button became red, as on the desktop, where a button that deletes is red; and blivet-gui's sentence "Are you sure you want delete device sda2?" now says what is lost and when.

A fourth review read and tried the whole change without knowing the earlier lists. What it found in the look and its words:

| Found | Now |
|---|---|
| An account without the administrator's rights: the sign stood at "System account" alone, and that page said "TGOS works without it". Who left it off could not go on | both entries have the sign, and the page says that TGOS needs one of the two |
| On a screen of 3840x2160 the page with the blue screen's password had letters of 17 pixels, before the look 59. It is read from a chair | the card of that page grows with the screen: 47 pixels there, 23 at 1920x1080 |
| The same page asked the look for its size and had no answer of its own: with a fault there, nobody would have been told the password | it takes the window's size then |
| Two partitions chosen in the custom partitioning: the line that counts them was black on the dark card | in the text's color, also when it is written again |
| The wallpaper before the first page never came: the installer's system has no `timeout`, and gnome-kiosk reads its settings in a place of its own | a small service of its own and that place. In the container it is there half a second after the screen |
| Advanced partitioning: "1 pending action", the only line that says that something is going to be deleted, was pure blue on dark gray, with a contrast of 1.4 to 1 | in the look's color for links |
| With the keyboard alone, the page about the disk began on the first disk, so the first Enter or Space changed the choice | it begins on Done, as in Fedora's look |
| In "Reclaim disk space" long names ended in dots although the screen had room, and the buttons moved after a click | names are cut only when the question is as wide as the screen allows |
| Turkish headings had the wrong i, and Greek ones lost their accents | right in Turkish. Greek keeps its capitals |
| "Dividing the disk" came a second time after the copy, and in text mode a bar was spoken of that is not there | words that are true at each step and in both modes |

It also planted 34 faults, and most passed the tests of then: a disk shown as chosen that is not, "Preserve All" called "Delete All", a style sheet that GTK refuses, a medium with half a look. The tests and the walk were made stricter: 25 faults that the unit tests have to notice and 15 that the walk has to notice were planted again,
one at a time, and all 40 were noticed.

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
| A page opens | 20 to 87 ms (worst 92; the very first visit up to 128) | 17 to 23 ms (worst 26; first visit 36) |
| Back to the main page | 92 to 110 ms (worst 116; first visit 125) | 17 to 19 ms (worst 27; first visit 36) |
| Back from the page about the disk | 213 ms (worst 232) | 19 ms (worst 23) |

The page about the disk asks Anaconda for its plan before it goes, with the look and without it; its limit is 150 ms higher.

## A whole installation

The lab case `installed-by-hand` (`lab/install-cases.py`) goes through the installer with automated input, as a person does: the stick's menu, the language, the disk, the account, the installation, the page about the kernel's key, the
blue screen, the first sign-in and the welcome. It ran once, on 2026-12-29 in a test PC (VIRTUAL, E-1076, [record](vm/installed-by-hand-1.txt)), with the look as it was at `b0fee583`, so before the repairs of the separate attempt to break it. TGOS was installed in 828 s,
the blue screen took the answers from the installer's last page, the password from the installer's page opened the desktop, the welcome was open, two starts were healthy, and no part of the look failed. `tgos.plain` in the start line gave the plain installer.

One of 18 checks failed: the installer's shell did not say that it had labeled the files of the lab's login. The login itself worked later in the same run. Why it was not said is not known; the case now writes down what the shell says. The pictures also showed
plain gray instead of the wallpaper for about three seconds before the first page. `tgos-look.service` and a dconf profile are meant to repair that, and have not been in an installation yet.

## What is not shown

- An installation with the look as it is now, and one on a real PC. A run on a PC with two equal disks was stopped before its end and has no result.
- That a running installer survives the look in every state: a separate attempt to break exactly that was stopped after 90 minutes without a written result. Until then no crash and no hang had been noted.
- That systemd starts `tgos-look.service` before the installer. In the container its command runs by hand.
- A screen reader. The names that Anaconda gives to its parts for one are not changed, but nobody listened.
