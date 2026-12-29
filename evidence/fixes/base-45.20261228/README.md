# The base of `dev` moves to Bazzite 45.20261228 (E-1105)

2026-12-28. `dev` stood on Bazzite 45.20261221, the base of 0.1.10. Bazzite made 45.20261228 on 2026-12-28 at 04:45 UTC. It has the same kernel and a newer Mesa,
26.3.3, which repairs a fault of the Radeon driver's frame pacing. [D-570](../../../docs/decisions.md#d-570) says why `dev` moves now and
does not wait for a base with Linux 7.3.11. This is the comparison that [Changing the base](../../../docs/build-and-test.md#changing-the-base) asks for.

| | 45.20261221 | 45.20261228 |
|---|---|---|
| Desktop | `ghcr.io/ublue-os/bazzite@sha256:f4657136…` | `ghcr.io/ublue-os/bazzite@sha256:be42c89009e806158c96b377d6d21169c10e8a18fcda2df491ce805ecafc4418` |
| NVIDIA (open modules) | `ghcr.io/ublue-os/bazzite-nvidia-open@sha256:04f56e1b…` | `ghcr.io/ublue-os/bazzite-nvidia-open@sha256:22d8a4bc6d149ea6711afb3ff70bb9cbaf3a6b72c884d729040f15e11d455d27` |
| Kernel | 7.3.9-ogc1.1 | 7.3.9-ogc1.1, the same file |
| Mesa | 26.3.2 | 26.3.3 |

| File | What it holds |
|---|---|
| `new-base.txt` | What `tools/new-base.py 0.9.0` printed. The folder of the kernel project's records is written as `RECORDS` in it |
| `packages.tsv` | Every package of the desktop edition whose version differs: 21 of 2,224. None came and none went |
| `files.txt.xz` | Every file of the desktop edition that differs, came or went: the output of `diff -rq --no-dereference` over the two unpacked bases, 1,915 lines; `base/root` is 45.20261221 and `base-new/root` is 45.20261228 (SHA-256 `ab4b452016da0d6c087cd67fd6de17dca11b65eefce95c92ec9a8de6835f5594`) |
| `changed-settings.diff` | The differences in the seven files that are settings and not programs or generated caches |
| `mesa-26.3.2-to-26.3.3.txt` | The 313 commits between the two Mesa tags, from Mesa's repository |

## How it was compared

Both desktop bases were fetched by their digests and unpacked with `tools/unpack-base.py` on a machine in the cloud. The package lists were read from each base's package database
(`usr/share/rpm/rpmdb.sqlite`), and every file of one tree was compared with the same file of the other. Nothing was started as a PC for this part. The NVIDIA edition was not unpacked;
for it `tools/new-base.py` read the kernel, the initramfs and the modules from the registry, and the lab's comparison (below) reads both editions.

## What is the same

- **The kernel and everything that is started with it.** `vmlinuz` (SHA-256 `6b02d2ff62ca…`), the base's initramfs of the desktop edition (`abbb448fa489…`), the kernel's configuration and every module file
  are the same bytes. `tools/kernelmodules.py` found 0 new module digests in both editions. So the kernel's three tables for K-6 and the list of known flaws stay as they are, and no parameter sweep is needed.
- shim, GRUB (2.12-84), systemd, bootc, ostree, rpm-ostree, bootupd, dracut, podman, polkit and uupd (1.5.10), with their units and rules.
- **The rest of the graphics path:** KWin 6.8.4-3 and Plasma 6.8.4, Qt 6.12.1, Xwayland 26.0.99.903, gamescope 3.17.2, the firmware files of the graphics cards (`linux-firmware` 20261124), the Vulkan layers, MangoHud,
  Steam's starter and the scheduling and power settings. The packages that `packaging/look/build/packages.txt` names for the compiled parts of the look fit the new base unchanged.
- The packages of the everyday programs: `packaging/apps/choose.sh`, run in a container of the new base, chose the same 22 packages with the same checksums. Only the line that names the base changed in `packaging/apps/rpms.txt`.

## What changed, and what it means

| Change | What it means for TGOS |
|---|---|
| **Mesa 26.3.2 to 26.3.3** (six packages, from Terra) | The reason for the move. See the next section |
| SELinux policy 45.33 to 45.34 | Fedora's update. TGOS adds no policy module of its own; the VM runs show whether a start still has no refusals |
| `bazzite-updater` 1.5.1 to 1.5.2 | `/usr/share/bazzite-updater/config.ini` has a new section `[AutomaticUpdates]` with `allowChangingAutoUpdates=false`, and two keys moved into it. The section `[Rebase]` that `image/build/update-source.py` rewrites is unchanged, and so is `systemRollbackCommand=` |
| bootupd's record names GRUB 2.12-84 | `/usr/lib/bootupd/updates/EFI.json` and `BIOS.json` named 2.12-83 in the old base although it carried 2.12-84 ([KI-275](../../../docs/known-issues.md)). The base is right now, so `image/build/bootupd-record.py` has nothing to correct. It stays in the build: it changes only a record that is wrong ([D-230](../../../docs/decisions.md#d-230)) |
| `bpfrag` 0.19.1 to 0.20.0 | Its unit got `PrivateDevices=`, `MemoryDenyWriteExecute=`, `RestrictAddressFamilies=` and a filter of system calls. Stricter than before; TGOS does not change this unit |
| `cardwire` and `cardwire-gui` 0.12.4 to 0.12.5 | The service that hides a second graphics card on request. Its unit and its rules are unchanged |
| `kernel-tools` and `kernel-tools-libs` 7.3.9 to 7.3.11 | Tools such as `cpupower` and `turbostat` from Fedora. **Not the kernel**, which stays 7.3.9-ogc1.1 |
| `cockpit-podman`, `python3-configobj`, `sos`, `stress-ng`, `tesseract` (three packages) | Fedora's updates of programs that TGOS does not start |
| `usr/share/drirc.d/00-anv-defaults.conf` | Part of Mesa: new entries for two games on Intel's Vulkan driver (Crimson Desert, Dune: Awakening) |
| `usr/lib/os-release`, `usr/share/ublue-os/image-info.json`, `etc/dnf/versionlock.toml` | The version's name and date, and Mesa's version in the list of held packages |
| 458 pages of Bazzite's documentation, `usr/share/homebrew.tar.zst`, font caches, `etc/ld.so.cache`, `etc/brlapi.key`, SGML catalogs, Java's certificate store | Made anew at every build of the base. Not read further |

No program with root's rights came or changed its rights: the lists of files with a set-user-ID bit or file capabilities are read by the build itself (`image/build/root-programs.py`), and the builds in the table below passed it.

## What Mesa 26.3.3 brings

Read in Mesa's repository, tags `mesa-26.3.2` and `mesa-26.3.3` (313 commits; 17 name the Radeon Vulkan driver, 32 Intel's). Nothing of it was measured.

| Commit | What it repairs | Who has the fault |
|---|---|---|
| `095f9492aad` "vulkan/frame_pacer: use the time any queue is busy as the frame time" | Anti-Lag of the Radeon Vulkan driver counted its own waiting as frame time. After a sudden change of load the frame rate fell from 60 to about 20 for 20 to 50 seconds with the card mostly idle (Mesa's release notes for 26.3.3) | Radeon cards, only in games that switch Anti-Lag on. The driver has Anti-Lag itself since 26.3.0 |
| `95edc94a06a` "loader/wayland: lock the outstanding presentation feedback list" | Two threads changed one list. The commit names Proton games under gamescope that stopped drawing while sound and input went on | Vulkan programs that draw through Wayland: gamescope, and Proton with its Wayland driver |
| `bdf50a3f513` "radv: clear the EOP fence in ME to fix random GPU hangs" | Hangs of the card | By the commit's text, older Radeon generations; not the RX 7000 and RX 9000 series |
| `e8e295eaee6`, `48ef4254a7e`, `19d2dfb4cbf`, `5d6e5596473` | Wrong pictures with occlusion queries and with one variant of a workaround on the RX 9000 series | Radeon RX 9000 |
| 32 commits for `anv` | Hangs and wrong pictures in single games on Intel graphics (the release notes name Counter-Strike 2, ARC Raiders, Crimson Desert and Dune: Awakening) | Intel graphics |
| `d5f2d52baf1` "drirc: parse files in /etc/drirc.d/*" | Mesa reads settings from `/etc/drirc.d` as well | Nobody today: TGOS ships no such file |

What 26.3.3 does **not** change, by the same reading: the choice of present modes on X11 and Wayland, HDR, the shader cache, and the two faults on a full graphics card
([KI-82](../../../docs/known-issues.md), [KI-222](../../../docs/known-issues.md)). A second fault of Anti-Lag stays: `src/vulkan/runtime/vk_frame_pacer.c` of 26.3.3 limits the frame time to 100 ms but not the
delay it takes from the queue, and GE-Proton's commit `825677ef` reports waits of 9 to 11 seconds after a game's window was hidden for 30 seconds, measured by its author with Mesa 26.3.2.

The packages are built by Terra with the same options and the same three patches of the Open Gaming Collective as 26.3.2 (Terra's commit `e56d916c10`).

## What this base does not bring

- Linux 7.3.10 or 7.3.11. The 549 published flaws that 7.3.11 repairs stay open as on 0.1.10 (`data/reference/kernel-fixes.json`, written again on this day), and so do
  [KI-276](../../../docs/known-issues.md) and [KI-280](../../../docs/known-issues.md). Bazzite's `testing` had 7.3.9-ogc2.1 on this day.
- KWin 6.8.5, which KDE plans for 2027-01-05.
- A repaired Xwayland: both bases carry the release candidate 26.0.99.903 of October 2026, which lacks the repairs of November 2026 for published flaws. Its replacement does not depend on the base.
- Newer firmware for the graphics cards than `linux-firmware` 20261124.

## Builds and virtual PCs

The builds of both editions and the runs on virtual PCs were started with this change. Their results are named here before it goes into `dev`.

## What was not shown

No game was started on either base for this record, and no frame was measured: that Mesa 26.3.3 repairs the pacing fault is Mesa's statement and our reading of its commit, on no PC of ours.
The file comparison covers the desktop edition. The development PC has not started a build on this base.
