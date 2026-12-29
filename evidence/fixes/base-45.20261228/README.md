# The base of `dev` moves to Bazzite 45.20261228 (E-1105)

2026-12-28. `dev` stood on Bazzite 45.20261221, the base of 0.1.10. Bazzite made 45.20261228 on 2026-12-28 at 04:45 UTC. It has the same kernel and a newer Mesa,
26.3.3, which repairs a fault of the Radeon driver's frame pacing. [D-570](../../../docs/decisions.md#d-570) says why `dev` moves now and
does not wait for a base with Linux 7.3.11. This is the comparison that [Changing the base](../../../docs/build-and-test.md#changing-the-base) asks for.

**Level.** The comparison of the two bases is UNIT: files and package lists were read and the unit tests ran, and nothing was started as a PC. What Mesa 26.3.3 repairs is
THEORETICAL: read in Mesa's commits and release notes, tried on no PC. No build and no virtual PC has run on this base for this record yet ([below](#builds-and-virtual-pcs)).

| | 45.20261221 | 45.20261228 |
|---|---|---|
| Desktop | `ghcr.io/ublue-os/bazzite@sha256:f4657136…` | `ghcr.io/ublue-os/bazzite@sha256:be42c89009e806158c96b377d6d21169c10e8a18fcda2df491ce805ecafc4418` |
| NVIDIA (open modules) | `ghcr.io/ublue-os/bazzite-nvidia-open@sha256:04f56e1b…` | `ghcr.io/ublue-os/bazzite-nvidia-open@sha256:22d8a4bc6d149ea6711afb3ff70bb9cbaf3a6b72c884d729040f15e11d455d27` |
| Kernel | 7.3.9-ogc1.1 | 7.3.9-ogc1.1, the same file |
| Mesa | 26.3.2 | 26.3.3 |

| File | What it holds |
|---|---|
| `new-base.txt` | What `tools/new-base.py 0.9.0` printed. Two paths of the machine it ran on are replaced in it: the folder of the kernel project's records is `RECORDS`, and the list of boot files is named by its path in the repository. The two entries that it says it added to that list were taken out again ([below](#the-list-of-boot-files)) |
| `packages.tsv` | Every package of the desktop edition whose version differs, by name and architecture: 27 of 2,460 packages, which are 21 of 2,224 names. None came and none went |
| `files.txt.xz` | Every file of the desktop edition that differs, came or went: the output of `diff -rq --no-dereference` over the two unpacked bases, 1,915 lines; `base/root` is 45.20261221 and `base-new/root` is 45.20261228 (SHA-256 `ab4b452016da0d6c087cd67fd6de17dca11b65eefce95c92ec9a8de6835f5594`) |
| `changed-settings.diff` | The differences in ten files that are settings and not programs or generated caches. `etc/dnf/versionlock.toml` is not in it: it differs in the day of every comment and in Mesa's version, six times |
| `selinux-policy-45.33-to-45.34.txt` | The rules that came or went in the seven SELinux policy modules that differ, and how they were compared |
| `mesa-26.3.2-to-26.3.3.txt` | The 313 commits between the two Mesa tags, from Mesa's repository |
| `choose.txt` | What `packaging/apps/choose.sh` printed in a container of the new base |
| `gate-on-the-base.py` | Runs the two steps of the build's gate for the list of boot files on an unpacked image, without a build: `python3 -I -B gate-on-the-base.py CHECKOUT ROOT IMAGE`. It changes nothing |
| `gate-on-the-base.txt` | What that script printed for the unpacked desktop base with the list of this change ([below](#the-list-of-boot-files)) |

## How it was compared

Both desktop bases were fetched by their digests and unpacked with `tools/unpack-base.py` on a machine in the cloud. The package lists were read from each base's package database
(`usr/share/rpm/rpmdb.sqlite`), and every file of one tree was compared with the same file of the other. Nothing was started as a PC for this part. The NVIDIA edition was not unpacked;
for it `tools/new-base.py` read the kernel, the initramfs and the modules from the registry, and the lab's comparison (below) reads both editions.

The comparison reads contents. Modes, owners and extended attributes of the files were not compared. Two folders have another mode in the two unpacked trees, `etc/grub.d` and
`usr/lib/efi/grub2/1:2.12-84.fc45/EFI/fedora` (0700 in the old tree, 0755 in the new one), while the package database names 0700 for both in both bases; whether that comes from the image or from
unpacking it was not found out. `image/build/tgos-read-settings.sh` compares type, mode and owner of the settings on a started system, and the case `settings-in-the-start-proof-after-an-update` runs it.

## What is the same

- **The kernel and everything that is started with it.** `vmlinuz` (SHA-256 `6b02d2ff62ca…`), the base's initramfs of the desktop edition (`abbb448fa489…`), the kernel's configuration and every module file
  are the same bytes. `tools/kernelmodules.py` found 0 new module digests in both editions. So the kernel's three tables for K-6 and the list of known flaws stay as they are, and no parameter sweep is needed.
- shim, GRUB (2.12-84), systemd, bootc, ostree, rpm-ostree, bootupd, dracut, podman, polkit and uupd (1.5.10), with their units and rules.
- **The rest of the graphics path:** KWin 6.8.4-3 and Plasma 6.8.4, Qt 6.12.1, Xwayland 26.0.99.903, gamescope 3.17.2, the firmware files of the graphics cards (`linux-firmware` 20261124), MangoHud, the Vulkan layers that
  are packages of their own, Steam's starter and the scheduling and power settings. (Mesa's own layer for choosing a card, `libVkLayer_MESA_device_select.so`, is built anew with Mesa; no commit between the two tags touches its source.) The packages that
  `packaging/look/build/packages.txt` names for the compiled parts of the look fit the new base unchanged.
- The packages of the everyday programs: `packaging/apps/choose.sh`, run in a container of the new base, chose the same 22 packages with the same checksums (`choose.txt`). Only the line that names the base changed in `packaging/apps/rpms.txt`.
- **Programs with root's rights.** A second review read rpm's file modes and capabilities in both package databases and found the same 39 entries with a set-user-ID bit, a set-group-ID bit or file capabilities, and the same 24 such
  files in the two unpacked trees. The build reads the files themselves again (`image/build/root-programs.py`) and stops when one came.

## What changed, and what it means

| Change | What it means for TGOS |
|---|---|
| **Mesa 26.3.2 to 26.3.3** (twelve packages from Terra: six for x86_64, and the same six for i686, which 32-bit games use) | The reason for the move. See the next section |
| SELinux policy 45.33 to 45.34 | Fedora's update. Seven modules differ, and 45.34 only adds rules or widens them (`selinux-policy-45.33-to-45.34.txt`): a type for `/dev/vtpmx`, and more access for init, logind, sudo on a kmscon terminal, a DHCP hook, SystemTap's server and libvirt's `virtqemud`. None of it names a service that TGOS narrows, and TGOS adds no policy module of its own. Whether a start has refusals was not looked at |
| `bazzite-updater` 1.5.1 to 1.5.2 | `/usr/share/bazzite-updater/config.ini` has a new section `[AutomaticUpdates]` with `allowChangingAutoUpdates=false`, and two keys moved into it. The section `[Rebase]` that `image/build/update-source.py` rewrites is unchanged, and so is `systemRollbackCommand=` |
| bootupd's record names GRUB 2.12-84 | `/usr/lib/bootupd/updates/EFI.json` and `BIOS.json` named 2.12-83 in the old base although it carried 2.12-84 ([KI-275](../../../docs/known-issues.md)). The base is right now, so `image/build/bootupd-record.py` has nothing to correct. It stays in the build: it changes only a record that is wrong ([D-230](../../../docs/decisions.md#d-230)) |
| `bpfrag` 0.19.1 to 0.20.0 | Its unit got `PrivateDevices=`, `MemoryDenyWriteExecute=`, `RestrictAddressFamilies=` and a filter of system calls. Stricter than before; TGOS does not change this unit. Its settings file `etc/bpfrag/bpfrag.toml` differs in comments only, for the new keys `stream_clients` and `stream_hosts` |
| `cardwire` and `cardwire-gui` 0.12.4 to 0.12.5 | The service that hides a second graphics card on request. Its unit and its rules are unchanged |
| `kernel-tools` and `kernel-tools-libs` 7.3.9 to 7.3.11 | Tools such as `cpupower` and `turbostat` from Fedora. **Not the kernel**, which stays 7.3.9-ogc1.1 |
| `cockpit-podman`, `python3-configobj`, `sos`, `stress-ng`, `tesseract` (three packages) | Fedora's updates of programs that TGOS does not start |
| `usr/share/drirc.d/00-anv-defaults.conf` | Part of Mesa: new entries for two games on Intel's Vulkan driver (Crimson Desert, Dune: Awakening) and two more options for the engine entry of vkd3d-proton |
| `usr/lib/os-release`, `usr/share/ublue-os/image-info.json`, `etc/dnf/versionlock.toml`, `usr/lib/rpm/macros.d/macros.selinux-policy`, SELinux's `file_contexts` | The version's name and date, Mesa's version in the list of held packages, the policy's version, and one line for `/dev/vtpmx` |
| `usr/share/homebrew.tar.zst` | Bazzite pinned a newer `ghcr.io/ublue-os/brew` on 2026-12-27 (its commit `78b4c639`). The archive grew from 169 to 172 MB. `image/build/homebrew-owner.py` unpacks it in the build, and the case `homebrews-folder-is-run-only-for-its-owner` looks at the result on a started system |
| 458 pages of Bazzite's documentation, font caches, `etc/ld.so.cache`, `etc/brlapi.key`, SGML catalogs, Java's certificate store | Made anew at every build of the base. Not read further |

## The list of boot files

`tools/new-base.py` added two entries to `data/reference/boot-files.json`: this kernel with Bazzite's own initramfs, one for each edition, under the name 0.9.0. Both files are the ones of 45.20261221, byte for byte
(`abbb448f...` and `c757ef5b...`; the desktop edition's was hashed in both unpacked bases, the NVIDIA edition's compared through the list's history): the list held them as 0.1.10 from 2026-12-22 until TGOS's own initramfs took
their place on 2026-12-23. They are not in the change.
TGOS has built its own initramfs since 0.1.9 ([D-115](../../../docs/decisions.md#d-115)), so the base's initramfs is no file of TGOS: with such an entry K-10 would take a start of plain Bazzite, 45.20261228 or 45.20261221, for
TGOS 0.9.0, and `tests/test_own_report.py` refuses an entry after 0.1.8 whose initramfs does not record the security state ([D-331](../../../docs/decisions.md#d-331)). A second review found both.
The build does not need the entries: it looks for the kernel, which the list holds since 0.1.10, and names the initramfs that it makes itself. So the tool no longer adds an entry for a kernel that the
list holds, and the unit test for the pinned bases asks for the kernel ([D-571](../../../docs/decisions.md#d-571)). A base with a kernel that is new still gets the tool's entry and still meets that test
([KI-725](../../../docs/known-issues.md)). A third review found two gaps in the step: it said "nothing added" for a kernel that the other edition's entry withdraws, and wrote a fresh entry for one that its own edition's entry
withdraws. In both cases the build's gate gave the kernel no entry and named a problem (its two functions on made-up image roots, UNIT; no build ran). The step now refuses such a kernel and writes nothing, and
tests hold its conditions: the edition, the version, the file, the Authenticode digest, and a withdrawal in either edition's entry, also for a kernel that its own edition does not list.

Shown without a PC: `own_initramfs_entries()` and `check_image_root()`, the two steps of the build's gate (`image/build/build.sh`, section 8b), were run on the unpacked desktop base with the list as it is in the
change ([output](gate-on-the-base.txt), [script](gate-on-the-base.py)). The first names one entry for this kernel, `image build 0.9.0`, and the second then finds no problem. The unpacked tree is the base itself, so the entry
that the first step names is for Bazzite's initramfs, which does not record the security state: the run shows that the build finds the kernel, not that an image of TGOS passes. A build has not run it yet.

## What Mesa 26.3.3 brings

Read in Mesa's repository, tags `mesa-26.3.2` and `mesa-26.3.3` (313 commits; the subjects of 17 begin with `radv:`, the Radeon Vulkan driver, and those of 32 with `anv:`, Intel's). Nothing of it was measured.

| Commit | What it repairs | Who has the fault |
|---|---|---|
| `095f9492aad` "vulkan/frame_pacer: use the time any queue is busy as the frame time" | Anti-Lag of the Radeon Vulkan driver counted its own waiting as frame time. After a sudden change of load the frame rate fell from 60 to about 20 for 20 to 50 seconds with the card mostly idle (Mesa's release notes for 26.3.3) | Radeon cards, only in games that switch Anti-Lag on. The driver has Anti-Lag itself since 26.3.0 |
| `95edc94a06a` "loader/wayland: lock the outstanding presentation feedback list" | Two threads changed one list. The commit names Proton games under gamescope that stopped drawing while sound and input went on | Vulkan programs that draw through Wayland: gamescope, and Proton with its Wayland driver |
| `bdf50a3f513` "radv: clear the EOP fence in ME to fix random GPU hangs" | Hangs of the card that Mesa's developers met in new conformance tests on an RX 6000 card (NAVI21) | By the commit's text the RX 6000 series, older generations "in theory", and not the RX 7000 and RX 9000 series |
| `e8e295eaee6`, `48ef4254a7e` | Occlusion queries that counted too little with MSAA and HiZ, and one variant of the HiZ workaround together with PS epilogs. The first was found with Mesa's conformance tests; the second commit does not say how it was found. Neither names a game | Radeon RX 9000 |
| `19d2dfb4cbf`, `5d6e5596473` | Two faults of the driver's PS epilogs (the null export workaround, and a state that was not set again when a new epilog is bound) | All Radeon cards on which the driver uses PS epilogs |
| 32 commits for `anv` | Hangs and wrong pictures in single games on Intel graphics (the release notes name Counter-Strike 2, ARC Raiders, Crimson Desert and Dune: Awakening) | Intel graphics |
| `d5f2d52baf1` "drirc: parse files in /etc/drirc.d/*" | Mesa reads settings from `/etc/drirc.d` as well | Nobody today: TGOS ships no such file |

What 26.3.3 does **not** change, by the same reading: the choice of present modes on X11 and Wayland, HDR, the shader cache, and the two faults on a full graphics card
([KI-82](../../../docs/known-issues.md), [KI-222](../../../docs/known-issues.md)).

By our reading a second fault of Anti-Lag stays ([KI-722](../../../docs/known-issues.md)): `src/vulkan/runtime/vk_frame_pacer.c` of 26.3.3 limits the frame time to 100 ms but not the delay that it takes from the queue.
GE-Proton's commit `825677ef` reports waits of 9.3 to 11.4 seconds after 30 seconds out of sight. That was measured there with a test program, not a game, on vkd3d-proton and Mesa 26.3.2;
nobody measured 26.3.3, and `095f9492aad` changes the calculation of the frame time that the same commit names.

The packages are built by Terra. Its commit `e56d916c10` changes the version only, and its spec file fetches three patches of the Open Gaming Collective by the version's tag: `limiter.patch`,
`radv-defaults.patch` and `vram-overcommit.patch`. The three files at the tags of 26.3.2 and 26.3.3 are the same bytes (compared on 2026-12-29).

## What this base does not bring

- Linux 7.3.10 or 7.3.11. The 549 published flaws that 7.3.11 repairs stay open as on 0.1.10 (`data/reference/kernel-fixes.json`, written again on this day), and so do
  [KI-276](../../../docs/known-issues.md) and [KI-280](../../../docs/known-issues.md).
- The kernel build 7.3.9-ogc2.1, which Bazzite's `testing` had on 2026-12-23 ([output](../base-news/README.md)) and on 2026-12-29 ([output](../../graphics-stack/kernel/base-news-2026-12-29.txt)). It gives the planes of a Radeon card with
  display hardware from DCN 3.0 on (sold as the RX 6000 series and later) the color pipeline, which the base's build 7.3.9-ogc1.1 gives no card; no earlier build was read ([KI-720](../../../docs/known-issues.md)).
- KWin 6.8.5, which KDE plans for 2027-01-05.
- A repaired Xwayland: both bases carry the release candidate 26.0.99.903 of October 2026, which lacks the repairs of November 2026 for published flaws. Its replacement does not depend on the base.
- Newer firmware for the graphics cards than `linux-firmware` 20261124.

## Builds and virtual PCs

None has finished yet. The first runs on GitHub's machines were canceled on 2026-12-29 before a build was finished, because the machines were needed elsewhere. The runs are asked for in two parts.
Commit `144cf546` asked for the comparison of the bases against 0.1.10 and for 20 cases on a build of the desktop edition on this base (start, services, games, the desktop, an update to it, and the
GRUB update from 0.1.8). The commit after it asks for two more, `kernel-parts-that-no-game-needs` and `a-usb-device-waits-until-the-pc-is-unlocked`, which a third review found missing: with `memory-of-games`
of the first part they are the three that [Changing the base](../../../docs/build-and-test.md#changing-the-base) asks for before a new base is on `dev`. Between the two commits no file under `image/`, `src/`,
`data/` or `packaging/` differs, so both parts build the same image. Their results are named here before the change goes into `dev`.

No requested case starts the NVIDIA edition on this base: the checks of the pull request build it, and it is first started as a developer build of `dev`. A VM draws without a graphics card, so no case
exercises what Mesa changed for Radeon or Intel cards.

## What was not shown

No game was started on either base for this record, and no frame was measured: that Mesa 26.3.3 repairs the pacing fault is Mesa's statement and our reading of its commit, on no PC of ours.
The file comparison covers the desktop edition. The development PC has not started a build on this base.
