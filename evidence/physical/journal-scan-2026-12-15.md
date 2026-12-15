# What the development PC's journal shows besides the screen fault (E-121)

**Seen on:** the development PC, TGOS 0.1.7 in Protected Gaming Mode, kernel `7.3.5-ogc3.1.fc45`. Read on 2026-12-15
with `journalctl` and `coredumpctl` as the user, without root, over the six starts from 2026-12-13 to 2026-12-15
(boots -5 to 0; the times before each start's clock sync are 6 hours early, KI-50). Warnings and errors were counted
by program and message, with numbers taken out. Host names, Bluetooth addresses, disk serial numbers and home folders
are left out. The screen fault itself is E-120 and KI-80.

## Counts per start

| Start (first entry) | SMART read failed (udisks) | `input-remapper-control` failed at coldplug | thermald "THD engine init failed" | "Failed to pin framebuffer" (amdgpu) | host name changed by DHCP |
|---|---|---|---|---|---|
| boot -5 (2026-12-13 11:29) | 1 | 32 | 1 | 0 | 0 |
| boot -4 (2026-12-13 11:37) | 1 | 32 | 1 | 0 | 0 |
| boot -3 (2026-12-13 11:50) | 1 | 32 | 1 | 0 | 0 |
| boot -2 (2026-12-13 12:06) | 37 | 32 | 1 | 0 | 1 |
| boot -1 (2026-12-13 18:11) | 51 | 32 | 1 | 0 | 2 |
| boot 0 (2026-12-14 02:34) | 98 | 32 | 1 | 4 | 2 |

## 1. SMART of the SATA disk cannot be read in Protected Gaming Mode (PHYSICAL)

At every start and then every 10 minutes (600 s apart) udisks logs:

```
Error performing housekeeping for drive /org/freedesktop/UDisks2/drives/<the 1 TB SATA disk>: Error updating SMART data:
Error sending ATA command CHECK POWER MODE: SGIO v3 ioctl failed (v4 not supported): Operation not permitted
```

And at every start (6 of 6) smartd gives up on the disk:

```
Device: /dev/sda, IE (SMART) not enabled, skip device
Monitoring 0 ATA/SATA, 0 SCSI/SAS and 1 NVMe devices
```

Raw ATA commands need `CAP_SYS_RAWIO`, which Protected Gaming Mode takes from every process (protected-gaming-mode.md
section 2). So neither udisks nor smartd watches the SATA disk's health; the NVMe disk is watched and logs no error.
KDE's disk health monitor (plasma-disks) reads SMART with `smartctl` through its own root helper, which needs the same
capability, so it cannot warn about the SATA disk either (THEORETICAL: its helper ran at the login and logged nothing).
This was "expected not to work; not tested" (KI-34). Not tried: SMART in General mode on this PC.

## 2. Once, during Fortnite, amdgpu could not place the screen's picture, and Xwayland, Steam and the game ended (PHYSICAL, seen once)

Fortnite ran from 19:02:52 (`app-Fortnite@….service`, under Proton with `vkd3d`, Easy Anti-Cheat running). At 19:17:48
amdgpu could not pin a new picture for the screen:

```
amdgpu 0000:03:00.0: ... pin failed
[drm:amdgpu_dm_plane_helper_prepare_fb [amdgpu]] *ERROR* Failed to pin framebuffer: -ENOMEM
kwin_wayland: Atomic commit failed: Cannot allocate memory
amdgpu 0000:03:00.0: [drm] *ERROR* Not enough memory for command submission!
```

At 19:17:59 the web browser's GPU process crashed (SIGTRAP); the browser started a new one and kept running. At
19:18:00, twelve seconds after the first error, Xwayland aborted (SIGABRT, `coredumpctl`), Steam ended with exit code 1,
and Easy Anti-Cheat logged that the monitored game exited (19:18:02). That the card's memory was full is an inference
from `-ENOMEM`; how much of its 16 GB the game used is not recorded. No local AI model was loaded then (the local AI
app's model server had stopped at 08:41). It happened once in the six starts. KI-82.

## 3. Noise without an effect that was found

- `input-remapper-control --command autoload` fails for every input device at the coldplug (32 per start): the
  `input-remapper` package's rule `99-input-remapper.rules` runs it before `input-remapper.service` has started
  (9.9 to 10.4 s). At the login, and when the Xbox controller connects, the service answers that `config.json` does not
  exist: this user has no input-remapper presets, so nothing is lost.
- thermald stops at every start with "THD engine init failed" on this Core Ultra 7 270K Plus.
- `systemd-tmpfiles` cannot parse the journal folder's ACLs inside the initramfs (no `adm` group there); the real root
  applies them.
- The kernel's lockdown names `systemd-logind` when it asks about hibernation, which lockdown forbids, and also `lact`
  (debugfs) and `cardwired`. logind reports `CanHibernate` as `na`, so desktops do not offer hibernation; suspend is
  offered (`yes`) and was not used in these starts.
- plasmashell and wireplumber log PipeWire errors during use ("PipeWire remote error", "wp_properties_get: assertion
  failed"), 14 to 98 per start; no effect on sound was found. USB and controller messages come only at start or when a
  device connects.
- Split locks of two games (`aces`, `Floating Point`) are logged but not slowed: Bazzite sets
  `kernel.split_lock_mitigate=0`.
- Not looked into: four crashes of the local AI app (its `llama-server` once in boot -2, the app itself three times in
  boot -1, SIGSEGV).

An independent check of this record against the journal (2026-12-15) corrected the parts about the browser, the game,
KDE's disk monitor, input-remapper and PipeWire.

## Already handled elsewhere

The host name changes come from DHCP while no static name is set; `dev` stops them (E-086,
[record](hostname-renaming-2026-12-15.md)). The Wi-Fi card's `failed to update RXBD info` errors (37 in boot -2) fall
under the Wi-Fi power-saving default on `dev` (E-086).
