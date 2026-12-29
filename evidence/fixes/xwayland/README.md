# A repaired Xwayland in the place of the base's test version (E-1120, E-1121, KI-735, D-585)

2026-12-29. Xwayland is the X server that Steam, every Proton game and all other X11 programs draw through on the desktop. Bazzite 45.20261221 and 45.20261228, the bases of TGOS, ship Terra's package
`terra-xorg-x11-server-Xwayland 26.0.99.903-1.fc45`: a test version that X.Org made on October 7, 2026, before 26.1.0. It lacks the repairs of
[X.Org's advisory of November 10, 2026](https://www.openwall.com/lists/oss-security/2026/11/10/13). The image build now puts Terra's 24.1.15 in its place ([packaging/xwayland](../../../packaging/xwayland/README.md)).

| What | How it was seen | Level |
|---|---|---|
| The base has 26.0.99.903, and `/usr/bin/Xwayland` is the file of Terra's package | the package list and the file of the pinned base ([exchange.txt](exchange.txt), its first lines) | UNIT |
| The exchange in the image build, and the check that refuses the old version | the build's own steps on the pinned base in a container without a network ([exchange.sh](exchange.sh), [output](exchange.txt)) | UNIT |
| Both editions build whole with the exchange, and every check of the build passes | GitHub's image check of this change ([builds.txt](builds.txt)); the images were built, not started | UNIT |
| Two builds give the same files | the same steps in two fresh containers: equal checksums of rpm's list, its index, the libraries' cache, the list of programs, Xwayland and dnf's list | UNIT |
| What a program sees of the screens with both versions, and which pictures are copied | both packages under the base's KWin 6.8.4 with made-up screens, drawn by the processor ([screens.txt](screens.txt), [flips.txt](flips.txt)) | UNIT |
| Keys that a program sends | both packages under KWin and in the base's gamescope 3.17.2 ([keys.txt](keys.txt)) | UNIT |
| How a game's picture gets to the screen on a graphics card | the source of both versions, of KWin 6.8.4, Mesa 26.3.2 and Proton 9 to 11, and the names and code in both programs | THEORETICAL |
| The desktop, X11 programs, OpenGL, Vulkan and Steam on a whole virtual PC | the published developer build dev-g9a53e15 in a VM without a graphics card, 15 of 15 checks ([below](#on-a-whole-virtual-pc-e-1121)) | VIRTUAL |

## The flaws

All of them are reached by a program that may draw on the desktop through X11: a game, a launcher, a program in Wine. Xwayland runs with the rights of the person, not of root, so the worst case is a
crash of all X11 programs at once, or a program that breaks out of the limits of a container into the person's account.

| CVE | Where | In 24.1.15 | In 26.0.99.903 |
|---|---|---|---|
| CVE-2026-109092 | XVideo, a picture in shared memory (`XvShmPutImage`) | repaired | open |
| CVE-2026-109093 | XTEST, input by a program (`XTestFakeInput`) | repaired | open, but by the source out of reach: it needs a device with more axes than Xwayland's have |
| CVE-2026-109095 | XVideo on the graphics card, the size of a picture | repaired | open |
| CVE-2026-109096 | XVideo, a picture with a negative size (`XvPutImage`) | repaired | open |
| CVE-2026-109903 | XVideo, the same in a question about a picture (`XvQueryImageAttributes`) | repaired | open |
| CVE-2026-109904, CVE-2026-109094 | X-Resource, two sums | repaired | open, but only a server for 32-bit processors overflows |
| CVE-2026-109091 | a monitor's description (EDID) | not in Xwayland: X.Org's own drivers | the same |

Both have the repairs of the twelve flaws in the advisory before it, of 2026-10-07.

## Why Bazzite has the older one

Terra's repository for Fedora 45 (`terra45-extras`) offers both versions, 26.0.99.903 of October 8 and 24.1.15 of November 23. Terra's own recipe for Fedora 45 went to 26.0.99.903 on October 8 at 10:55 UTC and back to the
24.1 series three hours later, but the package of those three hours stayed in the repository. Bazzite's build asks for the package without a version, so it gets the higher number, and then locks it
(`build_files/bazzite/05-valve-patches.sh`). So no update of Terra's 24.1 series reaches Bazzite as long as that package is there. The facts for a report: [docs/upstream/terra-xwayland-version.md](../../../docs/upstream/terra-xwayland-version.md).

## What 24.1.15 lacks

26 is the newer series, so going to 24.1 also takes something away. Four readings compared the two versions, by source and by running both; a second reading then tried to refute each point, and what follows is what was left.

**The same in both:** explicit sync, tearing, the pace of frames, which pictures go to the screen without a copy ([flips.txt](flips.txt)), the answers to KWin's and gamescope's start options, all 24 extensions with their versions, VR headsets, the mouse in games, keys for
push-to-talk, input by programs (XTEST) through KWin, and Steam's window under gamescope (Terra's three patches for games are in both). Neither knows HDR or 10 bits per color: where a game shows HDR, its picture goes past Xwayland, with both.

**With one screen, or screens of the same scale, and KDE's own setting, a game gets the same resolutions and refresh rates** (24 scales from 100 to 300 % on four sizes of screen). Only their order differs: 26 sorts them by size, 24.1 by shape. SDL and Proton sort the list themselves.

**What is lost:**

| Situation | With 24.1.15 | What a player can do |
|---|---|---|
| A screen of an unusual size beside one with a larger scale: 3440x1440, 5120x1440, or a laptop's 2880x1800, 2256x1504 | KDE tells X11 programs that every screen is larger than it is, 5160x2160 for 3440x1440 beside a screen at 150 %, with both versions. 26 also offered 3440x1440 in the list; 24.1.15 does not ([screens.txt](screens.txt)). Screens with 1920x1080, 1920x1200, 2560x1440, 2560x1600 or 3840x2160 keep their own resolution in the list | the same scale for all screens, or gamescope |
| "Legacy applications (X11): Scaled by the system" in KDE's settings, which is not the default | a game made for Linux finds nothing above the scaled size, 2560x1440 on a 4K screen at 150 % | KDE's default, "Apply scaling themselves" |
| A screen that stands upright, and a game made for Linux that sets a lower resolution | the picture is stretched, and with a single screen the pointer does not reach its right part. At the screen's own resolution both are right | the screen's own resolution |
| A window with transparency that a picture without it fills | one copy more for each frame. Proton's full-screen games do not have this shape | - |
| Three keyboard options that somebody has to turn on in KDE: Ctrl+Alt+Backspace ends the X server, a layout as long as a key is held, the pointer by the number pad | the first really ends all X11 programs (26 ignores it), the other two do not work in X11 programs | leave them off; TGOS and its base do |
| `setxkbmap` | changes the layout of X11 programs again; 26 refuses it | - |
| The bell of an X11 program | stays silent, by the source; 26 hands it to KDE | - |
| Xwayland as one window with a whole X11 desktop, started by hand | no shared clipboard (`-clipboard`), and `-fullscreen` gives 640x480 | - |

Proton 9 to 11 make resolution changes themselves and do not ask Xwayland (read, not run). They take from Xwayland's list only what is not larger than the current size. So Windows games lose the entry 3440x1440 in the first case and nothing in the second and third.

**What is gained besides the repairs:** in gamescope, 26.0.99.903 loses Shift, Ctrl and Caps Lock when a program sends them through XTEST: Shift and "a" arrive as "a", Ctrl and "c" as "c". 24.1.15 applies them ([keys.txt](keys.txt)). Programs that
type for the player in gamescope are concerned; Steam itself was not tried. On the desktop both versions are right, because KWin sends the state of these keys. By its source 26.1.0 is like 26.0.99.903 here.

**Repairs without a CVE number that only 26 has:** a program that shortens its own shared memory can crash 24.1.15, several extensions do not check the length of very large requests, and some answers can carry a few bytes of the server's memory that nobody has set. Read in the source, not tried. A program on the desktop can close all X11 programs by other means too.

**Found on the way, the same in both:** the wrong refresh rate of [KI-221](../../../docs/known-issues.md) reaches ordinary screens beside one with a larger scale. 3440x1440 at 240 Hz and 100 % beside a screen at 150 % is told as 3.96 Hz, 3840x2160 at 120 Hz beside one at 200 % as 34.68 Hz. That KDE tells the larger sizes at all is [KI-736](../../../docs/known-issues.md).

### Newer repairs that neither has

X.Org has repaired four more faults since 24.1.15 was made, without a CVE number or an advisory. Neither 24.1.15 nor 26.0.99.903 has them, and nobody signs a package for Fedora 45 that does (2026-12-29). Read in X.Org's repository, not tried:

| Repair | What happens without it | Where it is |
|---|---|---|
| `95873a21b`, 2026-12-02 | a program that shows a picture without a copy and then fills rectangles in the same window through RENDER can crash Xwayland (a graphics card is needed) | 26.1.0; the 24.1 branch, so 24.1.16 when it comes |
| `c108b128c`, 2026-12-04 | the same for two more ways to draw | 26.1.0 |
| `839609d5b`, 2026-12-16 | the copy of a keyboard layout with fewer than 128 keys writes zeros behind the end of its memory | the 26.1 branch, after 26.1.0 |
| `b84a3c4b3`, 2026-12-14 | old pictures of the wrong size after a window changes its size, as the shadows of Wine's menus do | X.Org's main branch only |

## On a whole virtual PC (E-1121)

2026-12-29. The case `x11-programs-and-steam-on-the-desktop` (`lab/edge-cases.py`) signs in to the desktop of a VM and uses real programs. The VM has no graphics card, so the processor draws, and Xwayland does not offer DRI3.

| What the case looks at | 24.1.15, the published build dev-g9a53e15 | 26.0.99.903, the build before the exchange, dev-g6a26392 |
|---|---|---|
| The Xwayland that runs is the package's, byte for byte | yes | yes |
| It has the repairs of November 2026 | yes | **no**: the case reports it, as it should |
| An X11 window opens and takes what the keyboard types (automated input) | yes | the window opens; the typing was not shown (see below) |
| OpenGL (`glxgears`) in a window and over the whole screen | seen on the screen | seen on the screen |
| Vulkan (`vkcube`) in a window, with and without waiting for the screen | seen on the screen | seen on the screen |
| Steam starts, asks for an account and still runs a minute later | yes | yes |
| Xwayland is the same process at the end, and neither it nor KWin crashed | yes | yes |
| Result | [15 of 15](vm/third-run-24.1.15.txt), [pictures](vm/third-run.jpg) at half size | [13 of 15](vm/first-run-26.0.99.903.txt) |

Both told the programs the same 18 resolutions with the same refresh rates, in another order.

It took three runs, because the case itself had two mistakes. Neither came from Xwayland, and each is repaired with a test that fails on the old case:

- **First run**, 24.1.15 laid over dev-g6a26392 ([14 of 15](vm/first-run-24.1.15.txt)), and the base's version beside it: the typed word did not arrive. The welcome of a new account had opened over the window and took it, with both versions ([pictures](vm/first-run-the-welcome.jpg), 24.1.15 on the left). The case now marks the welcome as seen.
- **Second run**, the same build ([14 of 15](vm/second-run-24.1.15.txt)): the word arrived, and nothing was seen of Vulkan in a window, which the first run had shown. The case let `vkcube` draw 1,200 frames. Drawn by the processor they last about one second with either version
  ([measured](vm/cube.txt)), and the case looks for the first time after one second. The cube now turns for a fixed time.

The numbers of frames in the outputs compare nothing: each VM ran on another machine.

## What was not shown

- No graphics card was there. That explicit sync, tearing and pictures without a copy work with 24.1.15 on a Radeon or a GeForce follows from the source, which is the same as in 26.0.99.903; no game ran with it **[UNTESTED]** on a PC.
- The NVIDIA edition gets the same package by the same step. It was built, not started.
- No game ran in the VM, and nobody signed in to Steam there.
- No flaw was used in an attack. That 26.0.99.903 has them is read from X.Org's list of repaired versions and from its source.
