# The graphics path, read layer by layer (E-1106)

2026-12-28. Everything between a game and the screen as TGOS ships it was read in eight parts, and each part was read a second time by a reader who had not written it and whose task was to refute it.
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
no source states). "Right in part" means that the second reader found the core true and a detail, a limit or the proposed step wrong; the correction stands under the finding and wins over the finding's own text.
"Found in addition" are points of the second reader that no finding of the first had. They were read once, by one reader.

The findings have the first readers' wording, and the corrections the second readers'. Where two layers met the same thing (Anti-Lag, Steam's shader threads, the program that watches controllers), both files have it, each from its side.

## What was read

- **The base:** both editions' package lists and the unpacked desktop edition of Bazzite 45.20261221, and for the comparison 45.20261228 ([E-1105](../fixes/base-45.20261228/README.md)). The two differ in Mesa only, as far as the graphics path goes.
- **TGOS:** `dev` at `11779820`: `image/`, `packaging/`, `src/tgos` and the documents.
- **Sources, by git:** the kernel of the Open Gaming Collective at `v7.3.9-ogc1` and `v7.3.9-ogc2` with Linux `v7.3.9` to `v7.3.11` and `v7.4`; Mesa at `mesa-26.3.2`, `mesa-26.3.3`, `staging/26.3` and main; KWin at `v6.8.3`, `v6.8.4`, `Plasma/6.8` and master; Plasma's shell;
  xserver at `xwayland-26.0.99.903` to `26.1.0` and the 24.1 series; gamescope of Valve and of the Open Gaming Collective; MangoHud; the low latency layer; DXVK, vkd3d-proton, Proton and GE-Proton at the commits named in the files; scx; tuned; Terra's package sources; Bazzite's own repository.
- **Bug reports** of KDE, Mesa and others, where a file names them. Trackers on gitlab.freedesktop.org were not opened ([why](../../docs/upstream/README.md#what-each-project-says-about-ai)); what is said about them comes from commit messages and release notes.

## What was not done

- No game was started, and no frame time was taken on a graphics card.
- NVIDIA's driver and the NVIDIA edition were read only where a finding names them. Intel graphics were read in Mesa and KWin, not in the kernel's driver.
- Steam's client, its overlay and its shader programs come with Steam and not with the image. Only the parts that a finding names were opened (one function of `steamclient.so`, Fossilize's source).
- The console mode and gamescope as a session were read only as far as the base ships them.
- Whether a newer KWin, kernel or firmware removes what a finding describes was read in their commits and tried nowhere.
