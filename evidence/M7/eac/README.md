# Epic EAC Linux v2 service and Epic Games Launcher on TGOS: install-only tests (2026-12-03/04)

VIRTUAL lab (QEMU/KVM, OVMF Secure Boot, swtpm), ISO-installed TGOS 0.1.0 in Protected Gaming Mode. No Epic account,
no sign-in, no game, nothing patched, wrapped or hidden (the VM is reported as a VM). Downloaded from Epic's official
hosts with the user's go-ahead.

## 1. EAC service (`eac-service-tgos-iso.txt`, script `lab/eac-service-test.sh`)

- Installer: `https://modules-cdn.eac-prod.on.epicgames.com/service/linux_x64/easyanticheat_eos_setup`, 3,797,400 bytes,
  last modified 2026-12-02, SHA-256 `f7ca164b189b88197ed8a7041bae54310f51d859ed26853c83703e1be8d4580c`.
- Its own help text: one binary is both installer and service; systemd socket activation starts the service when a
  protected game launches and it stops when the game exits; per-user authorization files under
  `/var/lib/easyanticheat_eos/authorizedusers/`; **on immutable systems (SteamOS, Silverblue, Bazzite) it installs a
  systemd-sysext instead of writing to `/usr`** (needs `systemd-sysext`, `mke2fs`).
- `sudo ./easyanticheat_eos_setup install standalone` on TGOS: exit 0. "Using extensions 'easyanticheat_eos.raw'.
  Merged extensions into '/usr'." Units `easyanticheat_eos.socket` (listening on abstract socket
  `@easyanticheat_eos`) and `easyanticheat_eos.service` (static), binary `/usr/local/bin/easyanticheat_eos`,
  user 1000 authorized. The sysext merge worked with TGOS's `os-release` (`ID=tgos`).
- Service started by hand in Protected Gaming Mode: "Running service, version 0.1.7", running as root in SELinux
  domain `unconfined_service_t`, with every capability except `CAP_SYS_RAWIO` (`CapEff 000001fffffdffff`: TGOS's
  protected-mode bounding-set drop applies to it). No error, no SELinux denial.
- `sudo easyanticheat_eos_setup uninstall standalone`: "Unmerged '/usr'", exit 0, no units left.
- **Not tested:** what the service does while a protected game runs (it loads Epic's eBPF programs then); whether it
  needs `CAP_SYS_RAWIO` at that point; Epic's server-side verdict. Those need a physical machine, a GPU and an Epic
  account.

## 2. Epic Games Launcher AppImage (`epic-launcher-appimage.txt`, `epic-launcher-eac-strings.txt`)

- `EpicGamesLauncher-x86_64.AppImage` 0.127.0+gc5cf008, 193,792,504 bytes, SHA-256
  `b4866f04ecba90b8d46173fb6afc5dd1f5eea0c0a42fe2ce07393789445bdd3f`. Inspected statically only (squashfs payload unpacked
  with `unsquashfs` at the ELF-computed offset; nothing executed): a Tauri (Rust) application built with linuxdeploy,
  bundling `libEOSSDK-Linux-Shipping.so`. It does **not** bundle the EAC service: no service, socket, polkit or
  installer files in the payload.
- Plain-text strings show (names only; no disassembly): its own GE-Proton runtime management (a manifest at
  `launcher-public-service-prod06.ol.epicgames.com/.../linux-manifest.txt`), pkexec/kdialog prompts, and a local
  **"EAC readiness" pre-flight for Fortnite** (`src/compat/eac_readiness.rs`) that reads Secure Boot / SetupMode,
  `/sys/class/tpm` (TPM 2.0, SHA-256 PCR bank), `/proc/cmdline` (`lockdown=integrity`,
  `sysctl.kernel.kexec_load_disabled=1`, `iommu.passthrough=0`), `/sys/kernel/security/{lockdown,lsm}`,
  `/sys/kernel/iommu_groups`, `/sys/kernel/btf/vmlinux`, `/proc/modules`, `/proc/sys/kernel/tainted`, ACPI tables, and
  warns "this machine does not meet Easy Anti-Cheat's requirements" with an "acknowledge and continue" option.
- On TGOS (protected): BTF present (`CONFIG_DEBUG_INFO_BTF=y`, 7.2 MB `/sys/kernel/btf/vmlinux`), SHA-256 PCR bank
  present, `tainted=4096` (flag O: out-of-tree modules - Bazzite's Universal-Blue-signed extra drivers; no E/unsigned
  flag).

## 3. What the launcher's check says when something is missing ([launcher-check](launcher-check/README.md))

On 2026-12-11 the launcher itself was started in lab VMs, version 0.133.0, again without an account: on stock Fedora 45 with one setting
changed at a time, and on TGOS 0.1.7 in both modes (E-068). It names what is missing. It does not look at the enrolled keys, and SHA-1
registers are enough for it.
