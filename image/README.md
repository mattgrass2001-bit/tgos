# TGOS OS image (milestone M4)

TGOS is a **bootc container image derived from Bazzite** (Universal Blue) that boots **Protected Gaming Mode by
default** and offers a **General (developer) mode** boot entry for everything else (decisions D-002, D-003 in
DEVELOPMENT.md). This directory holds everything that turns the pinned Bazzite image into TGOS, plus the
installer configuration.

> Development build. What has been built and checked is recorded in `evidence/M4/` (build, lint, artifacts) and
> `evidence/M5/` (booting, installing, updating, leaving), per version; DEVELOPMENT.md has the summary. Where everything
> stands, the first physical PC (`evidence/physical/`) and the work after 0.1.7 included, is in [docs/status.md](../docs/status.md). Every lab result is
> obtained on virtual hardware (QEMU/KVM, OVMF, swtpm) and says nothing about trust in a physical platform;
> nothing here is an anti-cheat vendor's decision. The base is Bazzite's desktop image (`bazzite:stable`, KDE); a second
> image, `tgos-nvidia`, is built the same way on `bazzite-nvidia-open` (both bases are pinned in `lab/bases.sh`);
> handheld (`-deck`) variants are not a protected-by-default target yet (D-006: lockdown blocks ryzenadj TDP control).

## Build

All commands run as root in the lab (`sudo lab/host-container.sh run bash`, [README.md](../README.md#quick-start-lab)) or on any Fedora
host with rootful podman, from the repo root.

```sh
lab/image-build.sh [--repro-check]          # -> localhost/tgos:dev, evidence in evidence/M4/
lab/image-iso.sh --all                      # -> /srv/tgos-lab/images/tgos/: LAB qcow2, installer ISO, LAB unattended ISO
lab/image-inspect.sh iso|qcow2 FILE [NAME]  # read-only sanity checks of the artifacts -> evidence/M4/inspect-NAME.txt
lab/image-offline-tests.sh ks|grubenv|mokcheck|bootentries ...   # in-image tests that need no boot (evidence/M4/)
```

`lab/image-build.sh` copies `image/ src/tgos data packaging` into `/srv/tgos-lab/build/ctx` (Linux filesystem),
runs `podman build -f image/Containerfile` with a fixed `SOURCE_DATE_EPOCH` and `--rewrite-timestamp`, then records
the digest, `bootc container lint`, the generated `kargs.d` file, os-release, the installed payload and a
file-level diff against Bazzite in `evidence/M4/`. The image build runs with `--network=none`: the base already
contains every runtime dependency (python3-cryptography, python3-pyyaml, tpm2-tools, mokutil, grub2-tools, ...;
listed with versions in `/usr/share/tgos/build/runtime-deps.txt`). If a future base drops one, `build/build.sh`
tries `dnf install`, which fails without network - deliberately loud; build that base without `--network=none`
after reviewing the change.

After its own steps `build/build.sh` judges the whole image and stops on a fault: the checks of the base in the table below,
and self-checks of the helpers, of greenboot's version and of the units that TGOS's drop-ins extend. On `dev` (unreleased)
it also builds TGOS's initramfs (`build/build-initramfs.sh`) and stops unless the image's kernel and initramfs are named in
its `data/reference/boot-files.json` (for a listed kernel, the new initramfs is added to the image's own copy as
`image build VERSION`; D-106), the kernel's build config holds what K-10 and the measured-parameter checks rely on (D-125,
D-126) and is the config the kernel carries inside (D-132), and the system's init is reached by relative links only (KI-152).

The base itself is taken only with Universal Blue's signature: `lab/bases.sh` holds the digests of both bases (nothing else does), the rule and
the hash of the key `lab/ublue-os.pub`. A foreign or missing signature stops `lab/image-build.sh` before anything is built, also for a base that is
in the storage already; so this one step needs the network. On GitHub `.github/scripts/base-rule.sh` gives the machine's own podman the same rule,
because the workflow's tools run in the Bazzite image, and tries it with a foreign key first.

## What is changed versus Bazzite

| Area | Change | Where |
|---|---|---|
| Kernel parameters | `/usr/lib/bootc/kargs.d/10-tgos-protected.toml` (`kargs = [...]`, `match-architectures = ["x86_64"]`), generated **at build time** from `data/protected-kargs.conf`: `@LSM@` becomes the image kernel's `CONFIG_LSM` (from `/usr/lib/modules/*/config`) with `bpf` guaranteed and `lockdown` named first (the OGC kernel builds lockdown as an *early* LSM and leaves it out of `CONFIG_LSM`; naming it is harmless there and makes the measured `lsm=` equal Fedora's order). The build fails if the kernel lacks `CONFIG_BPF_LSM` or the lockdown LSM, on duplicate or unreplaced parameters, or if the TOML does not round-trip. bootc applies kargs.d on `bootc install`/`switch`/`upgrade`, so the default boot entry is the protected one and keeps the parameters across updates. The base may have files of its own in that folder, whose words reach the boot entry of every PC with the next update: the build judges them with TGOS's own rules and stops if one would spoil the protected mode. Today there is one, `10-bazzite-plymouth.toml` (`quiet rhgb`, since Bazzite 45.20261207). It stays: bootc never writes a word twice, an ISO installation has both words anyway, and without the file a PC that comes from Bazzite would lose them (`evidence/fixes/real-pc/base`). | `build/gen-kargs.py` |
| Boot loader updates where db lacks Microsoft UEFI CA 2023 | `bootloader-update.service` runs `tgos-boot-loader-update` in place of `bootupctl update` (drop-in `30-tgos-update.conf`, before the base's `migrate-static-grub-config.conf`). It passes bootupd's `--skip-ms-2023-cert-check` only when every file of the update except GRUB is on the EFI partition already, byte for byte, bootupd's state tracks no path the update lacks, the GRUB there is the one the state records, and no shim is there that the update does not bring, so that a GRUB with security fixes is not held back with a shim that does not change (KI-260, D-217). Otherwise bootupd decides. The build fails when the base's unit or bootupctl's option changes. **[UNTESTED]** in a VM | `files/usr/libexec/tgos/tgos-boot-loader-update`, `files/usr/lib/systemd/system/bootloader-update.service.d/`, `build/build.sh` |
| tgos package | `src/tgos` + `data/` in `/usr/lib/tgos` (bytecode precompiled with `checked-hash`), CLI `/usr/bin/tgos` (`python3 -I`). Only Fedora RPMs already in the base are used. | `build/build.sh`, `files/usr/bin/tgos` |
| General (developer) mode | `tgos bootentries regenerate\|status\|remove` writes one GRUB `menuentry` per **TGOS** deployment into a TGOS-managed block of `/boot/grub2/custom.cfg` (bootupd's static GRUB configuration sources it after `blscfg` via `configs.d/41_custom.cfg`): same kernel/initrd/options as the deployment's BLS entry (`/boot/loader` -> `loader.N` followed) minus every protected parameter (from that deployment's own kargs.d file, the running image's, or `data/protected-kargs.conf`), plus `tgos.mode=general`. A deployment is a TGOS deployment when its root (found through the BLS entry's `ostree=` bootlink under `/sysroot`) ships `/usr/lib/bootc/kargs.d/10-tgos-protected.toml`; others (e.g. stock Bazzite) get no entry, and while the default deployment is not a TGOS deployment (after `bootc switch` to stock Bazzite, TGOS's shutdown unit finds Bazzite as the next boot) or no deployment is, there is no block at all: only TGOS's own units maintain it, and they do not run on that system. Ids follow the deployment index: `tgos-general-<n>` is deployment n's entry, so `tgos-general-0` is always the default deployment's (`tgos-general-1` the rollback's, when it is TGOS). Each entry is wrapped in `if [ -f <its kernel> ]; then ... fi`, so it disappears from the menu once its kernel is pruned (GRUB's `-f` lists the directory and opens no file: no PCR 9 event; the test itself is measured into PCR 8 as `grub_cmd: [ -f ... ]`, which the policy ignores; the menuentry text, and so its PCR 8 measurement, is unchanged). The block also shows the boot menu for five seconds instead of bootupd's one; only exactly that default is changed, so a hidden menu or another time stays. Its last entry, `tgos-enroll-key`, is the way to shim's key screen (MokManager) for a PC that does not trust the kernel's key yet ("bad shim signature"): GRUB opens it by itself when the automatic start fails (`fallback`), and it is there only under Secure Boot and while MokManager and the key file are on the EFI partition (`evidence/fixes/real-pc/menu`). `tgos bootentries remove` deletes the block and leaves every other byte of `custom.cfg`. Idempotent (rewritten only when the content changes), atomic (temp file + fsync + rename), byte-exact outside the TGOS block (no newline translation), remounts `/boot` read-write only when it is read-only and only in a private mount namespace (like `ostree admin finalize-staged`). | `src/tgos/bootentries.py`, `tests/test_bootentries.py` |
| Keeping the General entries current | `tgos-bootentries.service` (every boot, after `/boot` is mounted) and `tgos-bootentries-finalize.service`, whose `ExecStop=` runs at shutdown **after** `ostree-finalize-staged.service` / `bootc-finalize-staged.service` have written the staged deployment's BLS entry: it is ordered `Before=` them, and systemd stops units in the reverse of their start order, so the General entries always target the deployments the next boot will offer. Both also keep `TGOS-KERNEL-KEY.cer` on the EFI partition equal to the certificate of the next boot's kernel: MokManager's "Enroll key from disk" takes it without a password. A failure there is only a note. | `files/usr/lib/systemd/system/` |
| Mode switching | `tgos mode status [--json] \| protected [--reboot] \| general [--reboot]` (root). General = one-shot next boot of the default deployment's General entry `tgos-general-0` via GRUB `next_entry` (exactly what `grub2-reboot` writes into `/boot/grub2/grubenv`); refused when the default deployment is not a TGOS deployment (its General boot would not return to Protected Gaming Mode); protected = clear any pending selection, so the default (protected) entry boots. bootupd's static `grub.cfg` has no `next_entry` handling, so the TGOS block in `custom.cfg` adds it (and `tgos-bootentries.service` clears a selection GRUB could not clear). After any General boot the machine returns to Protected Gaming Mode. If the restart of `general --reboot` is refused (logind obeys shutdown locks, for example while firmware is written), the selection is undone. Desktop: `pkexec /usr/libexec/tgos/tgos-mode general --reboot` (fixed argument grammar), polkit action `org.tgos.mode.switch` (`auth_admin_keep` for active local sessions, `auth_admin` otherwise). | `src/tgos/mode.py`, `tests/test_mode.py`, `files/usr/libexec/tgos/tgos-mode`, `files/usr/share/polkit-1/actions/org.tgos.mode.policy` |
| `ujust` recipes | `tgos-status`, `tgos-mode protected\|general`, `tgos-updates [status\|back\|hold\|dev\|nvidia\|desktop]` ("Updates" below), `tgos-restore-parameters` (puts back every parameter of `/usr/lib/bootc/kargs.d/10-tgos-protected.toml` that is missing from the default boot entry: nothing else does, because bootc applies only changes between images), `install-epic-games-launcher`, `install-eac-helper`. `check-anticheat` runs Bazzite's own readiness check, but not its options `--unset-kargs` and `--set-kargs`: the first deletes protected parameters from the default entry, so TGOS's recipe of the same name explains General mode instead. `build/rollback-check.py` stops the build if any other recipe, program or TuneD profile of the base may take a protected parameter away. | `files/usr/share/ublue-os/just/60-custom.just`, `tests/test_hands_on.py`, `tests/test_honest_machines.py`, `tests/test_base_checks.py` |
| Input devices | `/dev/uhid` belongs to root. Bazzite 45.20261207 opened it to every user for a racing wheel's force feedback program (`logi-ffb`, not in the image): any program could then have typed and aimed as a keyboard and mouse of any name. TGOS replaces that one rule file and keeps its other rule; without root, `logi-ffb` does not work. `build/udev-check.py` stops the build if any udev rule gives input devices to everybody, gives the device of every keyboard to the programs of the person at the screen, or runs a program as root for a device that a program can make up (`/dev/uinput` stays with the person at the screen: Steam Input). The base also gives the event, hidraw, hiddev and USB nodes of hundreds of keyboards and mice to the person at the screen (OpenRGB's and Solaar's rules), so any program could read keys: On `dev`, unreleased: `72-tgos-input-access.rules` takes the tag `uaccess` from the event nodes of keyboards, mice, touchpads, touchscreens, tablets and pointing sticks (not game controllers), from USB nodes of devices with a boot keyboard or mouse interface (not Valve's), and from hidraw and hiddev nodes whose report descriptor declares keys (`tgos-hid-keyboard` reads it), except a Valve controller's hidraw node that Steam Input reads (D-077, KI-109); interfaces that declare no keys, where most lighting is set, keep it. Logitech's G mice, and Logitech keyboards behind a receiver or over Bluetooth, take lighting and settings on an interface that also declares keys, and OpenRGB and Solaar lose them (KI-83, D-075). It needs systemd 261 or newer: `build/build.sh` refuses an older udev, and `build/udev-check.py` stops the build if a rule undoes it, gives a USB node back, or changes before it a property it reads. | `files/usr/lib/udev/rules.d/71-logi-ffb-uhid.rules`, `files/usr/lib/udev/rules.d/72-tgos-input-access.rules`, `files/usr/libexec/tgos/tgos-hid-keyboard`, `build/udev-check.py` |
| input-remapper's service | On `dev`, unreleased. Runs as root (enabled by Bazzite). Its own bus policy let every user own its name and call it, and it does not check the caller. TGOS's file of the same name lets only root own the name and only root and `wheel` call it; the GUI and the autoload at login run as the person at the screen, who is in `wheel` (KI-84, D-076). The GUI's root reader-service and its pipes under `/tmp` are not changed (KI-110). `build/dbus-check.py` reads the bus's whole configuration and stops the build if anybody else may own or call it. | `files/usr/share/dbus-1/system.d/inputremapper.Control.conf`, `build/dbus-check.py` |
| rpm-ostree without root | On `dev`, unreleased (KI-96, D-071; UNIT, a real polkitd has not run it: **[UNTESTED]**). Bazzite's polkit rule `org.projectatomic.rpmostree1.rules` lets every program of the logged-in administrator run `rpm-ostree rollback`, `cleanup`, `cancel` and `install` without a password: make the previous, older version the next start, drop the update that the daily updater loaded, stop root's update, or add packages. `49-tgos-rpm-ostree.rules`, which polkitd reads first, gives these actions and the others that change what the next start runs (`uninstall`, `override`, `deploy`, `rebase`, `kargs`, `initramfs`, `finalize-deployment`, repository changes) back rpm-ostree's own default: an administrator's password, kept for a few minutes in the active local session. Since the review of the fix the same holds for `upgrade` (also `--check` and `--preview`) and the downloads of `refresh-md`: a program could otherwise load the next update locked (`--lock-finalization`), so that it never applies on a PC with local rpm-ostree changes, or keep rpm-ostree busy so that root's update is refused. Nothing is forbidden, and rpm-ostree asks nothing more of a command that runs as root already (after `sudo` or `pkexec`, the daily update, the updater app's "Start update", TGOS's services). `rpm-ostree status` asks nothing, as before. Not closed: uupd skips the daily update while the load, the memory use or the network is above its limits. `build/polkit-check.py` stops the build if a rule that polkitd reads before TGOS's names rpm-ostree's actions. | `files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules`, `build/polkit-check.py`, `build/build.sh` |
| Kernel modules that no program can ask for | On `dev`, unreleased (KI-261, D-220). `/usr/lib/modprobe.d/tgos-closed-tls.conf` closes `bonding` and `tls` (kernel 7.3.6 has CVE-2026-145930 in `tls`), `tgos-closed-protocols.conf` closes SCTP, RDS, RxRPC with AFS, and PF_KEY. The kernel then no longer loads them because a program asks; root still loads them by name. The cost: a network bond does not start. An empty file of the same name in `/etc/modprobe.d` opens them again. `build/modules-check.py` stops a build in which an alias still brings one of them. |
| Everyday defaults: keyboard pop-up | Plasma Keyboard's pop-up of accented characters when a key is held (Plasma 6.7 and later) is off by default, because in a game it interrupts a held movement key. The person can turn it on in System Settings; the system file does not lock the key. UNIT only: that the setting takes effect on a PC, and that turning it back on writes the person's own file, are [UNTESTED]. See [docs/linux-annoyances.md](../docs/linux-annoyances.md). | `files/etc/xdg/plasmakeyboardrc`, `tests/test_keyboard_popup_default.py` |
| Everyday defaults: `gamemoderun` | `/usr/bin/gamemoderun` starts the program it is given with `exec`: the same process, arguments, environment, signals and exit status, and says on standard error that GameMode is not part of TGOS. Bazzite has no GameMode, so a Steam launch line `gamemoderun %command%` copied from a guide stopped the game from starting. No library is loaded and no setting is changed. `build/build.sh` leaves the file out if a later base ships a `gamemoderun` of its own. If a person layers the real `gamemode` package, the two files may collide ([UNTESTED]). UNIT only. | `files/usr/bin/gamemoderun`, `build/build.sh` (step 3), `tests/test_gamemoderun_shim.py` |
| Everyday defaults: shader caches | `/usr/lib/environment.d/60-tgos-shader-cache.conf` sets `MESA_SHADER_CACHE_MAX_SIZE=10G` and `__GL_SHADER_DISK_CACHE_SIZE=10737418240` (10 GiB each) for the programs of a person's graphical session (systemd's `environment.d`; an ssh login does not get them). Mesa's and NVIDIA's default is about 1 GB, after which cached shaders are dropped and the stutter returns. `__GL_SHADER_DISK_CACHE_SKIP_CLEANUP` is not set, so the cache stays bounded; the people in NVIDIA's own thread set it too, so the NVIDIA line may not be enough. Whether Steam overrides the values for its own games was not checked. UNIT only. | `files/usr/lib/environment.d/60-tgos-shader-cache.conf`, `tests/test_shader_and_wifi_defaults.py` |
| Everyday defaults: Wi-Fi power saving | `/usr/lib/NetworkManager/conf.d/90-tgos-wifi-powersave.conf` sets `wifi.powersave = 2` (off) as the default of every connection that sets nothing itself: power saving shows as ping spikes in online games. A laptop on battery uses a little more power; the file says how to go back. Whether the base ships a setting of its own was not checked. UNIT only. | `files/usr/lib/NetworkManager/conf.d/90-tgos-wifi-powersave.conf`, `tests/test_shader_and_wifi_defaults.py` |
| Everyday defaults: the PC's name | `/usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf` sets `hostname-mode=none`: NetworkManager never sets the transient hostname. With an empty `/etc/hostname` (how an image starts) it had renamed the PC after DHCP or a reverse DNS lookup, once or twice per start, while the session ran. The PC keeps the name of os-release (`DEFAULT_HOSTNAME=tgos`, `build/branding.py`); a name the person chose stays. UNIT only. The renaming itself was seen on the owner's PC (no static hostname, name set from DHCPv4 by NetworkManager: [note](../evidence/physical/hostname-renaming-2026-12-15.md), PHYSICAL, relayed); no image with the fix has run there. | `files/usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf`, `tests/test_hostname_default.py` |
| AMD graphics on desktops with ATPX | When amdgpu takes a display device, `70-tgos-amdgpu-atpx.rules` asks `tgos-gpu-runtime-pm`, which only reads: on a PC that is not portable (no system battery; SMBIOS chassis type, ACPI profile) where amdgpu chose ATPX, a laptop's power switch, for the card (the kernel log; without it two display devices and an ATPX method in the ACPI tables), the rule writes `on` to the card's `power/control`. The card then stays powered until the next start, because a desktop BIOS's ATPX method may switch it off and never on again: the screen stayed dark until a restart on the development PC (KI-80, E-120, D-055). The answer and its reason are in `journalctl -k -t tgos-gpu-runtime-pm`. Laptops, cards that amdgpu powers down another way, and ways forced with `amdgpu.runpm` are left alone; a card that already powered down before the rule ran gets a warning, because only a restart brings it back. | `files/usr/lib/udev/rules.d/70-tgos-amdgpu-atpx.rules`, `files/usr/libexec/tgos/tgos-gpu-runtime-pm`, `tests/test_gpu_runtime_pm.py` |
| SATA disk health in Protected Gaming Mode | The read of 0.1.8 is PHYSICAL on one PC (E-340); the rest is UNIT. Since D-129 (E-264) the initramfs reads it: `tgos-initrd-smart.service` in `99tgos-pin` (protected boots, ordered before `tgos-rawio-lock`, the same command with `-n standby` so that a disk left asleep is not woken (D-130), the same limits and sandbox) writes smartctl's answers to `/run/tgos-initrd-smart`, and `tgos-disk-health.service` in the real root, which has no `CAP_SYS_RAWIO` any more, judges them into the same result file. Before D-129: `tgos-disk-health.service` (protected boots, ordered before `tgos-protected-hardening`, manual start refused) runs `smartctl --json -H -A -l error` once for each whole disk behind the ATA layer (not USB, not SAS), before `CAP_SYS_RAWIO` is dropped, within about 12.5 s; a `smartctl` that does not end is left behind and counts as a holder (PM-2). Its only capability is `CAP_SYS_RAWIO`, `/sys` is read-only for it, no network, only `sd` disks, and only its own directory is writable. Result without serial numbers in `/run/tgos-disk-health/disk-health.json`; a failing or suspect disk is named in the journal, and the user unit `tgos-disk-health-notify.service` shows a desktop notification for it (KI-34, D-056). | `files/usr/libexec/tgos/tgos-disk-health`, `files/usr/lib/systemd/system/tgos-disk-health.service`, `files/usr/lib/systemd/user/tgos-disk-health-notify.service`, `tests/test_disk_health.py` |
| tracefs in Protected Gaming Mode | On `dev`, unreleased; VIRTUAL (E-358). systemd mounts tracefs only while it has `CAP_SYS_RAWIO` itself, which TGOS's initramfs takes away on protected starts (D-129). `sys-kernel-tracing.mount.d/20-tgos-protected.conf` asks for `CAP_SYS_ADMIN` instead, so that `cardwired.service` finds tracefs (KI-228). debugfs and configfs stay out. `build/build.sh` stops when systemd's unit has other conditions than the drop-in was written for. | `files/usr/lib/systemd/system/sys-kernel-tracing.mount.d/20-tgos-protected.conf`, `tests/test_protected_tracefs.py` |
| Everyday defaults: the desktop on a full disk | On `dev`, unreleased; VIRTUAL (E-366) and UNIT (E-360). `tgos-desktop-cache` runs as the person before KDE's compositor starts, for the desktop and the login screen: it sets btrfs's attribute C on `~/.cache` and removes KDE's mapped cache files that do not have it, once. Without it KWin crashed on its own cache file when the disk had no free block, and no desktop opened (KI-229, [D-178](../docs/decisions.md#d-178)). `build/build.sh` stops when KDE's units have other names. | `files/usr/libexec/tgos/tgos-desktop-cache`, `files/usr/lib/systemd/user/plasma-kwin_wayland.service.d/`, `plasma-login-kwin_wayland.service.d/`, `tests/test_desktop_cache.py` |
| The start-up check on a full disk | On `dev`, unreleased; UNIT with the image's real greenboot (E-454). `/usr/lib/tmpfiles.d/tgos-greenboot-motd.conf` makes `/etc/motd.d/boot-status` a link to `/run/motd.d/boot-status`. greenboot writes its line for the login there before it runs its checks and gives up when it cannot, so on a disk without a free block no start passed (KI-252, [D-212](../docs/decisions.md#d-212)). `build/build.sh` stops when greenboot's program does not have that path any more. | `files/usr/lib/tmpfiles.d/tgos-greenboot-motd.conf`, `tests/test_greenboot_motd.py` |
| Room for a new boot loader | On `dev`, unreleased; VIRTUAL (E-368). `bootloader-update.service.d/20-tgos-room.conf` runs `tgos-boot-loader-room` before `bootupctl update`: when bootupd has a new boot loader and the EFI partition has less room than its files and 1 MB, the update is put off, nothing is written, and the journal says how much is missing. bootupd itself does not look and leaves a half copy on the full partition (KI-230, D-179) |
| A copy of the system's disk | On `dev`, unreleased; UNIT. The user unit `tgos-twin-disk.service` (static, in `graphical-session.target.wants`) shows a notification at the login when `/boot`'s UUID is on more than one disk: such disks cannot be told apart, and each start may take parts from either one (KI-231, D-195). It only reads |
| Restart on a kernel panic until the start's health check passes | On `dev`, unreleased (D-130, E-265; UNIT, **[UNTESTED]** in a VM). `tgos-panic-restart.service` in `99tgos-pin` (every start, before `systemd-modules-load` and udev) sets `kernel.panic` to 30 where it is 0 and notes it in `/run/tgos-panic-restart`, so a start that panics restarts and GRUB's count (D-135) goes on. `tgos-panic-restart-end.service` (in `greenboot-success.target.wants`, `Requisite=` that target) sets 0 again after a passed check and applies the system's own sysctl.d value. A `panic=` or `sysctl.kernel.panic=` parameter, or another value set earlier, is left alone. | `files/usr/lib/dracut/modules.d/99tgos-pin/tgos-panic-restart.*`, `files/usr/libexec/tgos/tgos-panic-restart-end`, `files/usr/lib/systemd/system/tgos-panic-restart-end.service`, `tests/test_panic_restart.py` |
| Everyday defaults: the clock, and slow shutdowns | On `dev`, unreleased; UNIT. `chronyd.service.d/20-tgos-sources.conf` runs `tgos-time-sources` before `chronyd`: when `server _gateway` is the only time source in `/etc/chrony.conf`, as Fedora's installer leaves it when the router offers itself, Fedora's own servers are added for this start in `/run/chrony-dhcp` (KI-189, D-164, E-328). `plasma-plasmashell.service.d/20-tgos-stop-limit.conf` (user) and `usbmuxd.service.d/20-tgos-stop-limit.conf` limit the wait for these two at a shutdown to 15 s and 5 s (KI-187, E-326). | `files/usr/libexec/tgos/tgos-time-sources`, `files/usr/lib/tmpfiles.d/tgos-chrony-dhcp.conf`, `tests/test_real_pc_findings.py` |
| Everyday fixes to turn on: `ujust tgos-tweaks` | Three opt-in fixes for annoyances whose cure gives something up, so they are not defaults: a Bluetooth headset that drops to call quality when a program opens a microphone (WirePlumber's `bluetooth.autoswitch-to-headset-profile = false`), sound that pops after a pause (`session.suspend-timeout-seconds = 0` for ALSA nodes), and a cursor that flickers (`KWIN_FORCE_SW_CURSOR=1`). Each is one small file in the person's own settings folder; nothing below `/usr` or `/etc`, no password, no restart (the helper says what to do). `off` removes only a file whose whole text is what the helper writes; a file of the same name that somebody else made or edited, a link (also as a folder above it) and anything that is not a plain file are never touched. The recipe refuses to run as root. UNIT; the base's own WirePlumber read its two files on a made-up device (E-291), KWin has not, and nothing ran on a PC ([UNTESTED]). See [docs/linux-annoyances.md](../docs/linux-annoyances.md). | `files/usr/libexec/tgos/tgos-tweak`, `files/usr/share/ublue-os/just/60-custom.just` (`tgos-tweaks`), `build/build.sh` (step 8), `tests/test_everyday_tweaks.py` |
| Check of the game drives: `ujust check-game-drives` | Reads Steam's list of library folders and the table of mounts and says, for each folder where games are kept, whether it is there, whether its drive is NTFS (Bazzite: unsupported for games), FAT or exFAT, mounted read-only or with `noexec`, on the system's own drive in a place for drives (an unmounted drive), not writable by the person, or short of space, and notes a library under `/var` (one news report: Steam's container may not see it). It only reads and prints: it changes nothing and runs nothing ([D-051](../docs/decisions.md#d-051)). Exit status 1 when it found a problem. UNIT only: made-up lists and tables ([UNTESTED] on a PC). See [docs/linux-annoyances.md](../docs/linux-annoyances.md). | `files/usr/libexec/tgos/tgos-game-drives`, `files/usr/share/ublue-os/just/60-custom.just` (`check-game-drives`), `tests/test_game_drives.py` |
| Core dump limit | `/usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf` sets `ProcessSizeMax=` and `ExternalSizeMax=` to 2 GiB, so that `systemd-coredump` copies at most 2 GiB of a crashed program's memory (systemd's default is 32 GiB); a core that is cut has no stacks. On `dev`, unreleased. UNIT only (D-052, E-112); a file of the same name in `/etc/systemd/coredump.conf.d` replaces it. |
| Everyday defaults: `game-performance` | `/usr/bin/game-performance` stands in for CachyOS's command that guides paste into launch options. It says on standard error that it is not part of TGOS and starts the program it is given with `exec`: the same process, arguments, environment, signals and exit status. It asks no power daemon and sets no profile (the base's daemon is tuned-ppd and `powerprofilesctl` is not in it, E-291). `build/build.sh` leaves it (and `gamemoderun`) out if the base ships a program of that name. On `dev`, unreleased. UNIT only (D-053, E-113). | `files/usr/bin/game-performance`, `tests/test_game_performance_shim.py` |
| Everyday defaults: the sound chip stays awake | On `dev`, unreleased. Bazzite's TuneD profiles for "Balanced" and "Performance" also include `tgos-sound-awake`; `build/sound-profiles.py` adds it to their `include` lines and stops the build if the base's lines differ. Its script writes `on` to the `power/control` of the PC's analog HD-audio chips on mains power (never an HDMI chip, and nothing on battery) and gives them back when the profile ends. The kernel otherwise powers such a chip down after 1 to 10 seconds, which can pop. `/etc` is not changed, and TGOS adds no profile that the desktop could choose, because TuneD would save its name in `/etc` and find no such profile on another image. UNIT, and run with the base's TuneD on a made-up `/sys`; not run on a PC (D-145, E-290). | `files/usr/lib/tuned/profiles/tgos-sound-awake`, `build/sound-profiles.py` |
| Everyday defaults: a PlayStation controller does not take over the sound | On `dev`, unreleased. `/usr/share/wireplumber/wireplumber.conf.d/60-tgos-controller-sound.conf` gives the sound devices of a DualSense, DualSense Edge and DualShock 4 on USB the lowest priority. They can still be chosen, and are used when there is nothing else. UNIT, and run with the base's WirePlumber on made-up devices; not run on a PC or with a controller (D-146, E-290). | `files/usr/share/wireplumber/wireplumber.conf.d/60-tgos-controller-sound.conf` |
| Game controllers count as activity | On `dev`, unreleased. The user unit `tgos-controller-activity.service` (static, in `graphical-session.target.wants`) runs `/usr/libexec/tgos/tgos-controller-activity` in the desktop session. It reads a device only if udev marks it as a game controller (`ID_INPUT_JOYSTICK`) and as nothing that types or points, and the kernel's capabilities show a controller button or main axis and no letter keys or pointer motion; devices bound to the HID drivers `hid-steam` and `wiimote` are left alone (their drivers change them on open). It opens them read-only without grabbing them, and on a button press or a stick movement of at least 5 % of its range calls `org.freedesktop.ScreenSaver.SimulateUserActivity` at most every 5 s (and once at the end of those 5 s), so that Plasma does not lock the screen or sleep during a game played with a controller (D-057, E-127). Off for one person: `systemctl --user mask --now tgos-controller-activity.service`. UNIT; tried on the development PC with a made-up controller (the service from the repository); not yet started by an image |
| The desktop keeps its pictures on a full graphics card | On `dev`, unreleased. The user unit `tgos-desktop-vram.service` (static, in `graphical-session.target.wants`) runs `/usr/libexec/tgos/tgos-desktop-vram start` once per login. It waits up to 60 s for Bazzite's game boost (`dmemcg-booster`), and then writes each graphics card's whole size into `session.slice/dmem.low`, as the boost does for `app.slice`; `stop` writes 0 again. Without it a game that fills the card pushes KWin's and Xwayland's memory off it since Linux 7.3, and the picture stutters or stands still (KI-245, D-206). A value that somebody else has set stays. Off for one person, in this order: `systemctl --user stop tgos-desktop-vram.service`, then `systemctl --user mask tgos-desktop-vram.service` (`mask --now` would leave the value behind). The setting's effect is PHYSICAL (E-444), the service UNIT (E-445); not yet started by an image |
| Protected-mode hardening | `tgos-protected-hardening.service` (`ConditionKernelCommandLine=tgos.mode=protected`, right after the switch to the real root): **IOMMU domain type lock** by removing `CAP_SYS_RAWIO` from the system-wide capability bounding set (below), `dev.tty.ldisc_autoload=0`; self-test in a fresh process (`tgos-protected-selftest.service`); result in the journal and `/run/tgos/protected-hardening.json` (with the `boot_id` of the boot that wrote it and `rawio_holders`, the processes that predate the drop and still had `CAP_SYS_RAWIO`). `tgos status` check PM-2 verifies the lock itself (unit state, this file's `boot_id` and result, PID 1's and the usermode helper's bounding sets, live holders). On `dev` the initramfs takes the capability first (below). General (developer) mode boots are untouched. | `files/usr/libexec/tgos/tgos-protected-hardening`, `files/usr/lib/systemd/system/tgos-protected-*.service` |
| Measured sysctls | `tgos-protected-sysctl.service` (protected boots, after `systemd-sysctl`): re-applies every `sysctl.*` parameter of the measured command line (Bazzite's `10-default-yama-scope.conf` lowers `kernel.yama.ptrace_scope` to 0 otherwise) and writes the values in force to `/run/sysctl.d/99-tgos-protected.conf`, which sorts after every sysctl.d file of the image, so `systemctl restart systemd-sysctl` (`ujust reisub`), `sysctl --system` and tuned re-apply the measured values; `PartOf=systemd-sysctl.service` re-runs the unit when `systemd-sysctl` is restarted. Only targets that resolve to procfs files below `/proc/sys` are touched. Result: `/run/tgos/protected-sysctl.json` (with `boot_id`). | `files/usr/libexec/tgos/tgos-protected-sysctl`, `files/usr/lib/systemd/system/tgos-protected-sysctl.service`, `tests/test_image_runtime.py` |
| TGOS's own initramfs | On `dev`, unreleased (D-115, D-129). `build/build-initramfs.sh` rebuilds the initramfs with the base's dracut procedure plus the module `99tgos-pin`. Besides the SATA disk read and the panic restart (rows above), it has: `tgos-rawio-lock.service` (protected boots: removes `CAP_SYS_RAWIO`, below); `tgos-pin-config.service` (protected boots, before `ostree-prepare-root`: composefs with fs-verity required once the deployment's `.ostree.cfs` has fs-verity and `tgos-verity-migrate`'s mark (next row); otherwise the initramfs's own `enabled = yes` stays, which General mode always uses); `tgos-measure-deployment.service` (protected boots: measures one word into PCR 11, `tgos-deployment:composefs-verity:cfs-sha256:<hex>`, `...:composefs:...` when the files are not checked, or `...:unpinned:<reason>`; before it, once D-129's check has passed, the start's security state, `tgos-posture:v2;lockdown=...;no_group=...;kernel=...;mem_encrypt=...;identity=...`, which K-13 reads, E-377, D-180, E-471, D-216; a failed measurement restarts the PC, and so does a system whose init does not open, after its word, instead of systemd's fallback shell: KI-152, E-372); `tgos-pcr-cap` (before an emergency or rescue shell of the initramfs, PCR 11 gets `tgos-emergency`; on a protected boot with a TPM 2.0 the shell does not start without it); `tgos-pcrphase-initrd.conf` (systemd's `enter-initrd` and `leave-initrd` in PCR 11 on protected boots only, without systemd's measured-OS mode); `tgos-crash-reboot.conf` (every start: the initramfs's systemd restarts instead of freezing, and has no crash shell; KI-151). K-11 reads the word; it is shown, not counted (D-121). UNIT; what a lab VM showed of the pin is in [D-115](../docs/decisions.md#d-115). | `build/build-initramfs.sh`, `files/usr/lib/dracut/modules.d/99tgos-pin/`, `tests/test_pin_initrd_scripts.py` |
| Deployment pin on the running system | On `dev`, unreleased (D-115). `/usr/lib/ostree/prepare-root.conf` says `enabled = verity`, so a deploy writes every file's fs-verity digest into the composefs image. `tgos-verity-migrate.timer` starts `tgos-verity-migrate.service` two minutes into every start: it sets `ex-integrity.fsverity = maybe` in the ostree repository, switches fs-verity on for the repository's objects, syncing its filesystem as it goes (E-269) and resting after each sync (D-238), and runs `ostree admin post-copy`; then it marks each deployment whose files it has all seen with fs-verity (the sticky bit of its `.ostree.cfs`, D-214). It does nothing once every deployment is marked, and waits after a failed greenboot check. `tgos-verity-migrate.path` starts it again when an update is loaded, so that the update's first start is pinned. A protected start requires fs-verity only for a marked deployment. On a filesystem without fs-verity the deployment stays unpinned. The drop-ins `systemd-pcrphase-sysinit.service.d` and `systemd-pcrphase.service.d` (`tgos-protected.conf`) let systemd extend PCR 11 (`sysinit`, `ready`, and at shutdown its last words) on protected boots only, without measured-OS mode. | `files/usr/lib/ostree/prepare-root.conf`, `files/usr/libexec/tgos/tgos-verity-migrate`, `files/usr/lib/systemd/system/tgos-verity-migrate.*`, `files/usr/lib/systemd/system/systemd-pcrphase*.service.d/`, `tests/test_verity_migrate.py` |
| MOK hygiene | `tgos-mok-check.service` (read-only file system and `/sys`, no network, and only `CAP_SYS_ADMIN`, without which the kernel shows an empty MOK table) compares `MokListRT` with `data/wellknown-keys` (SPKI-pinned, counted only if `epic_listed`) and logs a journal warning for every MOK that is not well-known; `/run/tgos/mok-check.json`. Never writes firmware state. | `files/usr/libexec/tgos/tgos-mok-check` |
| Branding | os-release: `NAME=TGOS`, `ID=tgos`, `ID_LIKE="bazzite fedora"`, `PRETTY_NAME`, `IMAGE_ID=tgos`, `IMAGE_VERSION`, `OSTREE_VERSION`, `BUILD_ID`, `RELEASE_TYPE=development`; `VARIANT`/`VARIANT_ID`, `VERSION_ID`, `CPE_NAME`, logo unchanged (TGOS does not change the desktop variant or the Fedora release); Bazzite's home/support/bug URLs are kept only as `TGOS_BASE_*` attribution fields so TGOS problems are not reported to Bazzite. `/usr/share/ublue-os/image-info.json` is left as Bazzite ships it (Bazzite's hardware/user setup scripts read it). OCI labels likewise (`org.opencontainers.image.base.*`, `io.tgos.*`). | `build/branding.py`, `Containerfile` |
| Packaging hooks | every `packaging/*/install.sh` runs with `DESTDIR=/` (argument `/` too), e.g. the security dashboard; a missing `packaging/` is tolerated. | `build/build.sh` |

All TGOS units in `files/usr/lib/systemd/` are **static** (no `[Install]` section). All but two are linked into
`sysinit.target.wants/` or `multi-user.target.wants/` under `/usr/lib/systemd/system` (on `dev` also
`timers.target.wants/`, `paths.target.wants/` and `greenboot-success.target.wants/`), the user units into `graphical-session.target.wants/` under
`/usr/lib/systemd/user`; `tgos-protected-selftest.service` is started by the hardening unit, and on `dev`
`tgos-verity-migrate.service` by its timer and its path unit. They are part of the immutable `/usr` of every
deployment, `systemctl is-enabled` reports `static`, and `systemctl disable` cannot switch the hardening off. A mask
can (`systemctl mask`, a link in `/etc` that no PCR covers, or `systemd.mask=` on the kernel command line); the masked
unit then writes nothing and logs nothing, so it cannot report the mask itself. `tgos status` (PM-2, basis runtime)
detects it from the unit state, the missing result file of this boot and `CAP_SYS_RAWIO` still in PID 1's bounding
set (the last not on `dev`, where the initramfs takes the capability first); `systemd.mask=` on the measured command line also fails K-6 in remote attestation. A remote verifier cannot see
an `/etc` mask (only attester-reported facts, which can add a failure but never prove the lock).

**Not changed:** kernel, kernel modules (Universal Blue-signed), shim and GRUB binaries (Microsoft ->
Fedora chain), firmware update payloads, the SELinux policy. `build/build.sh` hashes `/usr/lib/modules`,
`/usr/lib/efi`, `/usr/lib/bootupd`, `/usr/lib/ostree-boot` and `/boot` before and after the TGOS steps and fails if
anything differs, except the initramfs: on `dev` (unreleased, D-115) it is TGOS's own, built with the base's dracut procedure plus the module `99tgos-pin` (`build/build-initramfs.sh`, section 7c), and K-10 identifies it by its PCR 9 digest. The build then reads the new initramfs back and stops when a file, start link or program of `99tgos-pin` is missing or changed, or when another unit, drop-in or setting would undo it (E-268, `src/tgos/policy/initramfs.py`). `evidence/M4/image-diff-vs-bazzite.txt` lists every file TGOS adds or changes. No new signing
keys exist anywhere in the protected boot path.

## Boot flow

```
GRUB (Fedora-signed, via shim)                  bootupd static grub.cfg
 |- <TGOS ... (ostree:0)>              default  BLS entry: options = ... + kargs.d (lockdown=integrity ... tgos.mode=protected)
 |- <TGOS ... (ostree:1)>                       rollback BLS entry (its own image's kargs.d)
 |- <TGOS ... (ostree:2)>                       only when a version is pinned, by tgos-keep-version (D-157, on `dev`) or by a person
 |- UEFI Firmware Settings
 |- <... (ostree:0) - General (developer) mode> custom.cfg, id tgos-general-0: same kernel, protected parameters removed, tgos.mode=general
 |- <... (ostree:1) - General (developer) mode> custom.cfg, id tgos-general-1
 |                                              (each only for a TGOS deployment, and only while its kernel exists)
 '- TGOS does not start: bad shim signature? ...  custom.cfg, id tgos-enroll-key: shim's key screen, only under Secure Boot
```

GRUB measures the kernel command line into PCR 8, so a verifier sees from the TPM-quoted event log which mode was
booted (`tgos.mode=` marker plus the parameters themselves).

On `dev` (unreleased) the initramfs is TGOS's own ("TGOS's own initramfs" above). On a protected start it takes
`CAP_SYS_RAWIO` away, reads the SATA disks' health, requires fs-verity for the deployment's files once they have it, and
measures the mounted deployment into PCR 11. On every start a crash of the initramfs's systemd restarts the PC, and so does a kernel panic until the start's health check has passed (D-130).

## IOMMU domain type lock: mechanism, proof and limits

Gap (research R1/R6, security suite N-11): root can give an IOMMU group whose devices have no driver bound an
`identity` (passthrough) default domain at runtime by writing `/sys/kernel/iommu_groups/<n>/type`; DMA from that
device then bypasses translation, which undoes the measured `iommu.passthrough=0 iommu.strict=1`. The kernel gates
this write only on `CAP_SYS_ADMIN` **and** `CAP_SYS_RAWIO` (`iommu_group_store_type()`), not on lockdown.

Mechanism: on protected boots `tgos-protected-hardening.service` writes `CapabilityBoundingSet=~CAP_SYS_RAWIO` into
`/run/systemd/system.conf.d/50-tgos-protected-mode.conf` (this boot only) and runs `systemctl daemon-reexec`. The
re-executed PID 1 removes `CAP_SYS_RAWIO` from its own bounding set and from the kernel's usermode-helper set, so
every process created afterwards - udev, D-Bus, logins, `sudo`, `pkexec`, `systemd-run`, the desktop - lacks it. A
capability dropped from a bounding set cannot be regained until reboot, and the check is the kernel's capability
check, so it binds root in every SELinux domain (permissive ones included) and in every user namespace. The unit
runs before `sysinit.target` and before the early daemons that can execute administrator-chosen programs (udev
`RUN+=`, audit dispatcher plugins, LVM `dmeventd`); the script lists any process that predates the drop and still
holds the capability (expected: none, or the initrd's plymouth splash until it quits).
On `dev` (unreleased, D-129; UNIT, **[UNTESTED]** in a VM) the initramfs makes the same drop first:
`tgos-rawio-lock.service` writes `/run/systemd/system.conf.d/40-tgos-initrd-rawio.conf` and re-executes PID 1 before udev,
dracut's hooks and the boot splash, so the splash no longer holds the capability and a mask in the real root's `/etc`
cannot keep it. The real root's unit then finds it gone and writes its result and self-test as before; if the initramfs's
drop failed, this unit makes it.
Self-test: `tgos-protected-selftest.service` (a fresh child of PID 1) writes a DMA group's current type back to a
group whose devices all have a driver bound - `EACCES` proves the lock (with the capability the kernel would answer
`EPERM`; no domain is ever modified).

Proof (virtual hardware, Fedora 45 VM with the same systemd 262 and these exact files;
`evidence/M4/iommu-lock-experiment-fc45.txt`, script `lab/image-hardening-experiment.sh`): without TGOS root switches
the virtio-rng group to `identity`; on a `tgos.mode=protected` boot PID 1's bounding set goes from
`000001ffffffffff` to `000001fffffdffff`, the same write fails with "Permission denied" from a root shell and from
`systemd-run`, deleting the drop-in plus `daemon-reexec` does not bring the capability back, udev starts after the
drop, and a General boot behaves like stock Fedora again. On the TGOS image: security suite test N-11 and `lab/image-runtime-checks.sh`,
run for every release (`lab/release-test.sh`).

Cost in Protected Gaming Mode: under `lockdown=integrity` most `CAP_SYS_RAWIO` uses (`/dev/mem`, `/dev/port`,
`ioperm`/`iopl`, MSR writes, PCI BAR mmap) are refused anyway; what is lost on top is raw SCSI/ATA pass-through for
commands the kernel does not consider safe (SMART for SATA disks in udisks/smartd/plasma-disks, `hdparm`), MSR reads
(`turbostat`) and `FIBMAP`. A program file with a forced (effective) `cap_sys_rawio` file capability cannot be
executed at all in Protected Gaming Mode, not even by root: the capability is outside the bounding set, so `execve()`
fails with `EPERM` (`security/commoncap.c` `bprm_caps_from_vfs_caps()`), e.g. Fedora's `realtime-tests`
`/usr/bin/cyclictest` (`cap_sys_rawio=ep`). No file in either image carries it (`getcap -r /usr` finds only
`cap_sys_nice`, `cap_net_raw`, `cap_setuid`/`cap_setgid`, `cap_perfmon`, `cap_net_admin`/`cap_net_bind_service` and
`cap_dac_read_search`; `evidence/fixes/round4/image/l5_filecaps.txt`), so only tools a user adds are affected; a copy
without file capabilities runs. Games, Steam, gamescope and controllers run unprivileged and never hold this
capability. Use General (developer) mode for disk diagnostics.

Rejected alternative (an earlier draft of this image): an SELinux module labelling `/sys/kernel/iommu_groups` plus
`secure_mode_policyload`. SELinux enforces nothing for *permissive* domains, the Bazzite/Fedora policy has 31 of
them, and `unconfined_t` may transition into any domain, so root could sidestep the lock with `runcon` or
`systemd-run -p SELinuxContext=...`; it also froze all SELinux boolean changes for the boot
(`evidence/M4/selinux-lock-rejected.txt`). TGOS no longer changes the SELinux policy at all.

Residual risks: a kernel exploit, or a process that predates the drop being taken over (recorded in the result file
as `rawio_holders`; `tgos status` PM-2 fails while such a process, or a child of it, is alive); a mask of the unit,
which the unit cannot report (PM-2 detects it locally, K-6 a measured `systemd.mask=`; an `/etc` mask is invisible
to a remote verifier). TGOS check `IO-1` additionally reads every group's type at status/attestation time.

## Installation media

`lab/image-iso.sh` runs bootc-image-builder (`quay.io/centos-bootc/bootc-image-builder`, pinned by digest in the
script) from rootful podman with the image read from `/var/lib/containers/storage`. Outputs (with `.sha256` files
and `SHA256SUMS`) in `/srv/tgos-lab/images/tgos/`; sizes and sums in `evidence/M4/artifacts.txt`:

* `tgos-<version>-x86_64-LAB.qcow2` - **lab only** disk image for fast lab VMs: `bootc install to-filesystem` inside
  osbuild (kargs.d applied by bootc), btrfs root (Bazzite's `root-fs-type`, at least 40 GiB), separate `/boot`,
  ESP with shim/GRUB from the image (bootupd). bootc-image-builder adds `rw console=tty0 console=ttyS0` to the kernel
  arguments. Login for the lab tooling: user `tgos` (wheel, passwordless sudo, lab SSH key; console password in
  `/srv/tgos-lab/images/tgos/lab-console-password`, mode 0600).
* `tgos-<version>-x86_64-installer.iso` - **the deliverable**: Anaconda with the TGOS container embedded as an OCI
  layout (`/container`, offline installation). Interactive: the person installing chooses language, keyboard, time zone, disk and user
  account; nothing is erased without that choice. The first three need two Anaconda modules that `lab/image-iso.sh` switches on. Kickstart fragments: `installer/clock.ks`
  (leaves the PC's clock chip as the new system, and a Windows beside it, will read it; on `dev`
  also after an installation that stops late, KI-51), `shared-efi.ks` (an old GRUB file on a shared EFI partition does not stop the
  installation; on `dev` one with less than 30 MB free does, before a file on it is changed, KI-230, D-179), `protected-kargs.ks`, `update-source.ks` and `interactive.ks` (the kernel's key; the desktop starts by itself, also after an installation in text mode).
  `lab/iso-interactive-finish.sh` also puts the files of `installer/product/` into the running installer: a user needs a password, and if the key is queued, a page says before
  the restart what the blue screen will ask, and the answers. On `dev`, with Secure Boot off, it says instead in which order to turn it on (E-137).
  `installer/protected-kargs.ks` also writes the General entry, so that the boot menu offers it on the very first start, and the one parameter that Bazzite's hardware setup
  would otherwise add on every PC with a restart of its own (`bluetooth.disable_ertm=1`, not a protected parameter).
* `tgos-<version>-x86_64-LAB-unattended.iso` - **lab only**: wipes the VM's `vda` without asking, btrfs, user `tgos`
  (wheel, passwordless sudo) with the lab SSH key and the lab console password, serial console, powers off when
  done. It installs in German on purpose: a program that reads translated messages fails only on a system that is not English. Fragments: `installer/unattended-lab.ks.in` + the same five.

Details that matter:

* **Protected parameters on ISO installs.** bootc-image-builder installs with the kickstart command
  `ostreecontainer`, which Anaconda 45 implements with `ostree container image deploy` - that path does not read
  `/usr/lib/bootc/kargs.d` (`evidence/M4/anaconda-ostreecontainer-kargs.txt`), and bootc later applies only kargs.d
  *changes*. `installer/protected-kargs.ks` therefore applies the deployed image's kargs.d parameters with
  `ostree admin instutil set-kargs --merge` (the command Anaconda itself uses for its own arguments) and fails the
  installation if the boot entry still lacks any of them (logic tested offline: `evidence/M4/ks-protected-kargs-test.txt`;
  installed for real in E-030 and, for each release, with
  `lab/image-install-test.sh`). The same gap exists for `rpm-ostree rebase` from Bazzite; use `bootc switch`, which
  applies kargs.d.
* **Secure Boot.** The installer boots Fedora's shim (Microsoft UEFI CA) -> Fedora GRUB -> Fedora installer kernel.
  The *installed* system boots Bazzite's kernel, signed by the Universal Blue key, which shim trusts only after it
  is enrolled as a MOK. Like Bazzite's installer, the interactive ISO queues that enrollment when Secure Boot is on
  (`mokutil --import /etc/pki/akmods/certs/akmods-ublue.der`); the person at the machine must confirm it in
  MokManager on the next boot ("Enroll MOK", password `universalblue`). `installer/interactive.ks` also writes the key to the EFI
  partition as `TGOS-KERNEL-KEY.cer`, for whoever misses that question (`tgos-enroll-key`, above). Lab VMs get the key into their OVMF variable
  store instead (`virt-fw-vars --add-mok`, VM stopped).
* **Installer runtime packages.** bootc-image-builder builds the Anaconda environment from the RPM repositories of
  the distribution named in the payload's os-release (`ID-VERSION_ID` = `tgos-45`); it has no definition for TGOS,
  does not fall back to `ID_LIKE`, and this version reads no repository files from disk
  (`lab/image-bib-probe.sh`; its output, `evidence/M4/bib-repository-lookup.txt`, is not in the repository: **[UNVERIFIED]**). The ISO builds pass Fedora 45's own repositories with `--force-repo`; as osbuild does
  not GPG-check those, `lab/image-iso.sh` verifies **every** RPM in the osbuild source cache against the Fedora 45
  key alone after each ISO build and fails otherwise (`evidence/M4/installer-rpm-signatures.txt`). The package list of the
  installer's own system comes from bootc-image-builder's Fedora definition `bootc-rpm-installer`, which lacks Fedora's
  graphics firmware (KI-06). Since E-270 (`dev`, unreleased) the ISO builds read bootc-image-builder's definitions from
  [installer/bib-defs](installer/bib-defs/README.md): its own files, byte for byte, with `amd-gpu-firmware`,
  `intel-gpu-firmware` and `nvidia-gpu-firmware` added ([D-114](../docs/decisions.md#d-114)), and since E-272 MediaTek's
  Wi-Fi firmware `mt7xxx-firmware` (KI-118). A build stops when `tools/installer-firmware-check.py` does not find that
  firmware in the ISO. The lab's first build passed it (2026-12-16, [record](../evidence/fixes/installer-firmware/lab/README.md)); a
  real PC is **[UNTESTED]**.
* **Updates.** Since 0.1.6 an installed system follows the project's own address (`data/update-source.json`:
  `ghcr.io/mattgrass2001-bit/tgos:stable`, NVIDIA image `tgos-nvidia`). `build/update-source.py` puts one rule into
  `/etc/containers/policy.json`: every image under `ghcr.io/mattgrass2001-bit` (also names that Bazzite's recipes derive, such as
  `tgos-nvidia-open`) is accepted only with a signature of one of the two keys in `/etc/pki/containers/tgos-updates*.pub` (the second
  one is a spare that belongs offline). It also hides two pages of Bazzite's updater app: the Rebase Helper, which takes TGOS for
  Bazzite, and "Rollback Last Update", which the daily updater would undo. `installer/update-source.ks` replaces the name that
  bootc-image-builder writes (`localhost/tgos:<version>`, known only to the build PC) by that address. `.github/workflows/image.yml`
  builds the images on GitHub, and signs and publishes them only if their digest is the one that passed the release test in the lab
  (`release/tested-images.json`). The ISO contains the same image, with the same digest. `tgos-update-rule.service` puts the rule back at
  every start if an older, changed `policy.json` has survived an update (bootc's "signed" mark in the origin does not check it).
  On `dev` (unreleased, UNIT; KI-100, KI-101, D-072) it also puts back the two keys that the rule names, from the image's own copy in
  `/usr/etc/pki/containers`, if a key file in `/etc` was changed, removed or made a link, so a new key of a new version reaches every PC;
  and it reads a `policy.json` with a byte that is not UTF-8 as the container tools do (U+FFFD) instead of stopping. It reads only
  regular files of a sane size, without blocking, so a FIFO or a huge file at these paths is replaced instead of holding the unit; it
  repairs the rule before it looks at the keys, and the unit has a start timeout of 60 s (the review's RU-2).
  Also on `dev`, `/usr/lib/tmpfiles.d/tgos-uupd-lock.conf` makes uupd's lock file root's alone, so that no other program can hold it and
  silently stop the updates (KI-96; **[UNTESTED]** on a running system).
  When `uupd` refuses to run (a busy network, a low battery, a busy PC), `uupd.service.d/40-tgos-retry.conf` starts
  `tgos-update-retry.timer`, and `tgos-update-retry.service` starts the update again an hour later (KI-188, D-163, E-327, on `dev`; UNIT).
  `ujust tgos-updates hold` keeps a PC on its version: without that the updater installs a version that was taken back again the next
  day. A version that greenboot took back by itself after failed health checks is different: `tgos-failed-updates` notes its digest after the healthy start that
  follows (`/usr/lib/greenboot/green.d/50-tgos-failed-updates`), and drop-ins of `uupd.service` and `uupd-manual.service` remove it
  again when an update loads it (`ExecStartPre=-`/`ExecStopPost=-`), while the PC keeps following its address (D-036, E-087, since 0.1.8). The same step leaves a note in `/run/tgos/update-notice.json` at every healthy start, which `tgos-dashboard --update-notice` (`/etc/xdg/autostart/org.tgos.UpdateNotice.desktop`) shows at the login when greenboot went back, when GRUB started the previous version instead of the loaded update (D-110, E-222, on `dev`), at the first start of a newer version, which `record` tells by `/var/lib/tgos/last-start.json` (D-156, E-311, on `dev`), or when the update that was loaded at the last shutdown did not get into the boot menu, which ostree's `ostree-boot-complete.service` says (D-210, E-450, on `dev`). `tgos-failed-updates status --json` is what the dashboard's page Updates reads; its button runs `back-now` through the polkit action `org.tgos.updates.back` (D-155, E-310, on `dev`). A drop-in of `greenboot-healthcheck.service` (`20-tgos-unfinalized.conf`, D-089, E-178, on `dev`) runs `tgos-failed-updates unfinalized` right before greenboot's check: when greenboot's update trigger names a version that never reached the boot menu (kept out by D-086, for one) and the running version is the default one, it clears the trigger, so that greenboot does not make the boot menu's other entry the next start (KI-116). A drop-in of `greenboot-set-rollback-trigger.service` (`20-tgos-count-starts.conf`, D-112, E-224, on `dev`) runs `tgos-failed-updates arm` after greenboot's trigger at the shutdown that writes an update into the boot menu: it sets greenboot's own `boot_counter` (four starts), `boot_success=0` and `tgos_counted`, so that GRUB counts a first start that never reaches the check too and starts the previous version when the count ends; `record` then lists the version left (KI-10). When greenboot's trigger names no update though one is loaded (layered packages: greenboot cannot ask rpm-ostree during a shutdown), the same step sets the trigger as well, with bootc's name for the update (KI-186, D-162, E-325, on `dev`). `tgos-count-next-starts.service` (D-135, E-273, on `dev`) and `tgos-count-after-check.service` (D-176, E-352, on `dev`) run `tgos-failed-updates arm-next` at every other shutdown, and once greenboot's check has passed and after a hibernation, so that a power cut leaves no start uncounted (KI-208): with nothing loaded it starts the same count for the running version's next starts, with greenboot's trigger naming that version, so that four starts that stop before the check (a Protected Gaming Mode start that cannot check its files, KI-151) end in the previous version, which greenboot then makes the default; the login notice says so, and the version is not listed. It counts nothing on a PC with a single version, where an ended count would start "UEFI Firmware Settings" (KI-209). `unfinalized` settles only a count that TGOS started: a choice of the previous version in the boot menu does not make it the default, and when a count has ended, greenboot's trigger and `tgos_left` name the version left, so that a power cut in between does not bring it back (KI-207, D-176). It also writes a damaged `/boot/grub2/grubenv` anew, to which nothing could be written any more. A drop-in of Fedora's user unit `grub-boot-success.service` (`20-tgos-greenboot.conf`, D-113, E-227, on `dev`) skips it where greenboot is installed: Fedora's timer would write `boot_success=1` two minutes into any login and so stop that count before greenboot's check has decided (KI-117). `ujust tgos-updates back` (D-085, E-170, on `dev`) puts the newer of two versions on the same list when a person leaves it, and makes the older one the next start with `ostree admin set-default` (or keeps it, when it runs); `ujust tgos-updates status` (D-111, E-223, on `dev`) runs `tgos-failed-updates status` as the person: it says in words where updates come from, what is loaded, which versions are skipped and whether `uupd.timer` is on, and changes nothing; `image/build/rollback-check.py` lists the program as TGOS's own. On a PC with local rpm-ostree changes, which these updates reach through `rpm-ostree upgrade`, `tgos-update-kargs` (drop-ins `30-tgos-update-kargs.conf`) then gives the loaded update the kernel parameters that its kargs.d adds or drops, as `bootc upgrade` does (D-060, E-130, since 0.1.8). `tgos-keep-version.service` (D-157, E-314, on `dev`) runs at each shutdown right before ostree writes the loaded version into the boot menu: when that is the running version once more (an extra package, a kernel parameter) or the running version is on the list, it pins the next older version, so that one to go back to stays, and it removes its own pin when the running version is enough, as after every ordinary update. After a healthy start that GRUB fell back to, `tgos-failed-updates record` makes the running version the first entry itself if bootc or rpm-ostree did not (KI-192, D-158, E-315, on `dev`). The restart after `ujust tgos-updates hold` removes every other version that is not pinned: if another version would go, it names it and asks. When
  the running version already follows that address it puts the running entry first with `ostree admin set-default` (a switch would
  change nothing; `bootc rollback` refuses if the other version has local changes). `nvidia` and `desktop` keep a hold. Like every
  change of the address it names local rpm-ostree changes first, also those loaded for the next start, because `bootc switch` drops
  them; a change of the same version that is loaded for the next start (a kernel parameter) has to start first. `/usr/bin/bazzite-rollback-helper` (`brh`, `bruh`, the Bazzite Portal's "Rollback" and "Move to the ...
  update track") is TGOS's own: it explains this way and stops, because Bazzite's rolls back for one day only and rebases to stock
  Bazzite. A build check (`build/rollback-check.py`) stops the build if anything else in the image rolls back, rebases or switches, and
  Bazzite's terminal tips about going back are replaced. Every service that loads system images (Bazzite's updater, rpm-ostree's daemon,
  bootc's own update service) and the helper's switch run with `CONTAINERS_POLICY_JSON=/etc/containers/policy.json`, so a policy in root's
  home is used only for what root runs by hand; `tgos-update-rule` names such a file in the journal. `ujust tgos-updates nvidia` changes
  to the NVIDIA image. **Developer builds:** `ujust tgos-updates dev` follows `tgos-dev:latest` (`tgos-nvidia-dev`), which GitHub builds
  from every change of the developer branch before any test has run (`dev-g<commit>` in os-release's `BUILD_ID`); no word brings the tested
  versions back, and `hold` keeps a developer build by its digest. They carry the same signature key but live in repositories of their
  own, and the rule's `matchRepository` accepts a signature only for the repository it names. An installed 0.1.5 has neither the helper nor the keys: there, run
  `sudo bootc switch --enforce-container-sigpolicy ghcr.io/mattgrass2001-bit/tgos:stable` once (this first download is protected by
  HTTPS only). Never rename or delete the GitHub account: its name is in the origin of every installed system. The lab tests update, rollback and the refusal of unsigned images with its own registry and key (`lab/release-test.sh`).
  Bazzite's `/usr/lib/bootc/install/20-bazzite.toml` (`enforce-container-sigpolicy = true`) is unchanged.
* The ISO's volume label is bootc-image-builder's generic one (it has no distribution definition for TGOS); the
  installer runtime itself is Fedora 45's Anaconda (Fedora-signed kernel, shim and GRUB). `lab/image-iso.sh` keeps
  each artifact's osbuild manifest next to it (`*.osbuild-manifest.json`; condensed in
  `evidence/M4/bib-manifest-summary-*.txt`).

## Reproducibility

* Inputs pinned by digest: the two bases in `lab/bases.sh` (Bazzite 45.20261207; who made them: `evidence/M4/0.1.8/base`), bootc-image-builder
  `@sha256:851523884a476a8131415c07084bd73d8d7d9ed084e3d3faf210feda59b64332`.
  Use digests, never tags: `:stable` and `:latest` move.
* No network during the image build; RPM versions are those of the pinned base.
* `SOURCE_DATE_EPOCH` = the base image's `org.opencontainers.image.created`, plus `--rewrite-timestamp`, so file
  and history timestamps do not depend on the build time; Python bytecode uses `checked-hash` (no mtimes);
  `kargs.d` and os-release are pure functions of the repo content and the base image. `TGOS_BUILD_ID` defaults to
  the build date (pass `--build-id` to pin it; releases use `release`). The build context is normalized before every build: modes
  0755/0644 and every file time = `SOURCE_DATE_EPOCH`, because a git checkout and a working tree differ in both.
  `lab/image-build.sh --repro-check` rebuilds without cache, from a context whose file times were first set a month earlier, and
  compares image ids (`evidence/M4/reproducibility.txt`). GitHub's build must reach the lab's digest exactly (`.github/workflows/image.yml`).
* Not reproducible: the installer ISOs' Anaconda runtime comes from Fedora 45's *current* updates repository at
  build time (the embedded TGOS payload is the pinned image); osbuild also embeds random file-system UUIDs and
  build-time metadata in the disk image and the ISOs.
* Images on GitHub are signed with TGOS's update key, and only if their digest passed the release test; images in the lab registry
  carry the lab key. Nothing in the image or the installer weakens Bazzite's signature policy.

## Files

```
image/Containerfile               two-stage build (context stage bind-mounted read-only; nothing copied implicitly)
image/build/build.sh              all build steps, run inside the base
image/build/build-initramfs.sh    TGOS's initramfs with the dracut module 99tgos-pin (on dev, D-115)
image/build/gen-kargs.py          kargs.d generator (+ JSON report in /usr/share/tgos/build/); judges the base's own kargs.d files
image/build/rollback-check.py     stops a base with another way back, to another image or out of the protected parameters
image/build/udev-check.py         stops a base whose udev rules give input devices away
image/build/dbus-check.py         stops a base whose bus policy lets anybody but root and wheel call input-remapper's service
image/build/polkit-check.py       stops a base whose polkit rules decide on rpm-ostree's actions before TGOS's (KI-96)
image/build/modules-check.py      stops a base whose kernel still loads a closed module when a program asks (KI-261)
image/build/update-source.py      update address, signature rule, the updater's settings, the terminal's tips and greeting ("Updates")
image/build/branding.py           os-release branding (+ /usr/share/tgos/image-info.json)
image/files/...                   installed verbatim (units, helpers, polkit action, /usr/bin/tgos)
image/installer/*.ks*             kickstart fragments for the ISOs (assembled by lab/image-iso.sh)
image/installer/product/...       files for the running installer of the interactive ISO (lab/iso-interactive-finish.sh)
image/installer/bib-defs/...      bootc-image-builder's definitions plus the installer's firmware (on dev; its README)
lab/bases.sh, lab/ublue-os.pub    the digests of both Bazzite images and the check of Universal Blue's signature
lab/image-build.sh                lab build + evidence (--repro-check: second --no-cache build, compare image ids)
lab/image-iso.sh                  LAB qcow2 + ISOs via bootc-image-builder + RPM signature check + evidence
lab/iso-interactive-finish.sh     finishes the installer ISO, so that Anaconda preselects no disk
lab/image-inspect.sh              read-only artifact inspection (ISO, qcow2)
lab/image-offline-tests.sh        in-image tests without booting: kickstart kargs logic, grubenv format, MOK check,
                                  General entries generated from the qcow2's real /boot
lab/image-bib-probe.sh            records why the ISO builds need --force-repo (bootc-image-builder repo lookup)
lab/image-hardening-experiment.sh mechanism proof of the IOMMU domain type lock on a throw-away Fedora 45 VM
lab/image-runtime-checks.sh       Protected Gaming Mode runtime enforcement on a booted TGOS VM: mask, sysctl restart,
                                  systemd.mask= karg, General entries (PASS/FAIL per step)
tests/test_bootentries.py         unit tests: BLS parsing (ostree loader.N), General entries (TGOS deployments only,
                                  kernel guard, remove), custom.cfg handling, gen-kargs.py output, the key entry and
                                  the key file (since 0.1.8); tests/test_mode.py:
                                  grubenv, one-shot selection, CLI; tests/test_image_runtime.py: the protected-mode
                                  scripts and units (result files, sysctl.d drop-in, /proc/sys confinement);
                                  tests/test_base_checks.py: signature of the base, the build checks of the base
```

## Validation

`lab/release-all.sh` repeats the whole validation for a version without a person (VIRTUAL lab; results in `evidence/M4/<version>` and
`evidence/M5/<version>`). It runs, among others:

* `lab/release-build.sh`: unit tests, both images, bit-identical rebuild of the desktop image, unchanged boot files, signed publication in the
  lab registry;
* `lab/release-test.sh VERSION --from SNAPSHOT`: signed update, refusal of unsigned and foreign-signed images, rollback and roll-forward, runtime
  enforcement, the complete security suite, leaving TGOS for stock Bazzite, the NVIDIA-open image.

`lab/image-iso.sh` and `lab/image-install-test.sh` do the same for the installer: installation onto an empty disk with Secure Boot on, the real
MokManager step, then status and remote attestation of the installed system. Not covered: physical hardware, a graphics card, and the interactive
installer's own screens.
