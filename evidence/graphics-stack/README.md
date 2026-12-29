# The graphics path, read layer by layer (E-1106)

2026-12-28, with additions of 2026-12-29. Everything between a game and the screen as TGOS ships it was read in eight parts, and each part was read a second time by a reader who had not written it and whose task was to refute it.
[docs/graphics-stack.md](../../docs/graphics-stack.md) is the summary: the path of a frame, the findings by rank, and the measurement each one needs. The files here are the readings themselves.

**Level.** Nearly everything here is THEORETICAL: read in source code, in the files of the base and in other projects' bug reports. Lines that say MEASURED were run in a container in the cloud, which has no graphics card, no monitor and no security chip;
KWin ran there with its virtual output and software drawing. Nothing was measured on a graphics card, and nothing ran on the development PC. No finding here shows the cause of uneven frames on any PC.

| File | Layer | Findings | Confirmed by the second reading | Right in part | Refuted | Found in addition |
|---|---|---|---|---|---|---|
| [kernel.md](kernel.md) | The kernel's graphics driver and its parameters | 15 | 9 | 6 | 0 | 4 |
| [mesa.md](mesa.md) | Mesa: the Vulkan and OpenGL drivers, their settings and the shader cache | 15 | 12 | 3 | 0 | 6 |
| [kwin.md](kwin.md) | KWin: composition, direct scanout, tearing, Adaptive Sync, HDR and color | 12 | 9 | 3 | 0 | 6 |
| [desktop.md](desktop.md) | TGOS's own desktop: the look, its effects, the bar and the notices | 12 | 5 | 7 | 0 | 4 |
| [xwayland.md](xwayland.md) | Xwayland, Proton's graphics parts and Steam's starter | 10 | 5 | 5 | 0 | 4 |
| [layers.md](layers.md) | Vulkan layers, gamescope, MangoHud and the measuring tools | 11 | 6 | 5 | 0 | 5 |
| [scheduling.md](scheduling.md) | Scheduling, power and memory | 14 | 7 | 7 | 0 | 4 |
| [background.md](background.md) | Work in the background: timers, updates, the security chip, logging | 13 | 7 | 6 | 0 | 6 |
| | | **102** | **60** | **42** | **0** | **39** |

## How to read a file

Each file has the first reader's summary, the second reader's summary, and then every finding with its sources. A source line begins with READ (a file or a commit that was opened), MEASURED (a run in the container) or INFERRED (a conclusion that
no source states). A few lines begin with RAN (a script or a dry run that is not a measurement) or NOT SHOWN (something the reader looked for and could not settle). "Right in part" means that the second reader found the core true and a detail, a limit or the proposed step wrong; the correction stands under the finding and wins over the finding's own text.
"Found in addition" are points of the second reader that no finding of the first had. They were read once, by one reader.

The findings have the first readers' wording, and the corrections the second readers'. Where two layers met the same thing (Anti-Lag, Steam's shader threads, the program that watches controllers), both files have it, each from its side.

## What was read

- **The base:** both editions' package lists and the unpacked desktop edition of Bazzite 45.20261221, and for the comparison 45.20261228 ([E-1105](../fixes/base-45.20261228/README.md)). The two differ in Mesa and `cardwire` only, as far as the graphics path goes. Each file says under its first paragraph what that means for its layer.
- **TGOS:** `dev` at `11779820`: `image/`, `packaging/`, `src/tgos` and the documents.
- **Sources, by git:** the kernel of the Open Gaming Collective at `v7.3.9-ogc1` and `v7.3.9-ogc2` with Linux `v7.3.9` to `v7.3.11` and `v7.4`; Mesa at `mesa-26.3.2`, `mesa-26.3.3`, `staging/26.3` and main; KWin at `v6.8.3`, `v6.8.4`, `Plasma/6.8` and master; Plasma's shell;
  xserver at `xwayland-26.0.99.903` to `26.1.0` and the 24.1 series; gamescope of Valve and of the Open Gaming Collective; MangoHud; the low latency layer; DXVK, vkd3d-proton, Proton and GE-Proton at the commits named in the files; scx; tuned; Terra's package sources; Bazzite's own repository.
- **Bug reports** of KDE, Mesa and others, where a file names them. Trackers on gitlab.freedesktop.org were not opened ([why](../../docs/upstream/README.md#what-each-project-says-about-ai)); what is said about them comes from commit messages and release notes.

## What is kept of the runs

A run counts only with its output. These are kept:

| Files | What they are |
|---|---|
| [desktop/](desktop/) | The scripts and logs of the runs of KWin and Plasma in the container with TGOS's look: `session.sh` and `case*.sh` with their `case.log` files (pictures drawn behind a full-screen window, the notices, the first look applied and not applied), `second-reading/` (the second reader's own run with the Busy mark, 601 pictures in 10 s), `controller.txt` and `memory.txt` (what two simulations of TGOS's watchers printed; their scripts were not kept) |
| [xwayland/calc.py](xwayland/calc.py) | The arithmetic for the screen size at scale 1.75 and for the pixel clock at 4K and 240 Hz. Its output was not kept; the script prints it again |
| [kwin/master-not-in-68.txt](kwin/master-not-in-68.txt) | The 417 commits on KWin's main branch that are not on `Plasma/6.8`, as listed on 2026-12-28: id, day and subject |
| [kernel/ogc2.1-build.txt](kernel/ogc2.1-build.txt) | What was read on 2026-12-29 of kernel build 7.3.9-ogc2.1 and of KWin's reason for leaving color pipelines off: both builds' configuration and driver files, the 48 commits between the two tags, KWin's commits and KDE bug 525839 |

Every other run in the eight files is marked "reported, not recorded" or "(not kept)" where it stands: its number was printed in the container and neither the script nor the output was saved. Such a number has no level and counts for nothing by itself; the finding then rests on the source that was read.
During part of the second reading the container could start no new process. What the second readers checked in those minutes they checked by reading files, and a list that one of them could not make again says so in its file ([kwin.md](kwin.md)).

## What was added on 2026-12-29

- **KERNEL-01 and KWIN-04 belong together, and the first summary named the kernel alone.** KWin 6.8 leaves color pipelines off on every card by KDE's decision; the kernel's option only makes KWin's switch useless on a Radeon with 7.3.9-ogc1.1. The kernel's next build has the option off. Both are in [kernel.md](kernel.md) under KERNEL-01, with [the reading](kernel/ogc2.1-build.txt).
- LAYER-03 and XWL-03 disagreed about the priority of Steam's shader workers. XWL-03's correction is right, and [layers.md](layers.md) says so now.
- KDE bug 528903 and a ninth commit between KWin 6.8.3 and 6.8.4 were in the second reader's notes and in no file: [kwin.md](kwin.md).
- A review of the summary page found statements that went further than these files. Where the page and a file differ, the file wins; the page was corrected to match.

## What was not done

- No game was started, and no frame time was taken on a graphics card.
- NVIDIA's driver and the NVIDIA edition were read only where a finding names them. Intel graphics were read in Mesa and KWin, not in the kernel's driver.
- Steam's client, its overlay and its shader programs come with Steam and not with the image. Only the parts that a finding names were opened (one function of `steamclient.so`, Fossilize's source).
- The console mode and gamescope as a session were read only as far as the base ships them.
- Whether a newer KWin, kernel or firmware removes what a finding describes was read in their commits and tried nowhere.
