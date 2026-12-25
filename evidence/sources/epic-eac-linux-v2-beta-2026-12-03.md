# Epic primary sources on EAC Linux v2 after the Fortnite beta (retrieved 2026-12-03)

Read 2026-12-03 ~16:30 CST in a real browser (the desktop app's browser pane); non-browser HTTP clients were
redirected to a login page (302) or refused (403), so the pages were read rendered. Facts below are paraphrased;
command lines are reproduced because they are the technical content. Earlier reads of the 2026-10-14 post are in
docs/research-report.md.

## 1. "EAC Linux v2 Brings Fortnite to Linux in Beta" (Epic Online Services news, dated 2026-12-02)

URL: https://onlineservices.epicgames.com/news/eac-linux-v2-brings-fortnite-to-linux-in-beta

- From 2026-12-02 the **Windows build** of Fortnite runs on Linux through **Proton**, installed and launched from the
  **Epic Games Launcher**, on distributions that meet the security requirements of the 2026-10-14 post.
- Epic thanks the Bazzite, CachyOS, Fedora, Nobara, Omarchy and Ubuntu maintainers for feedback, and says it has
  **tested Bazzite, CachyOS, Fedora, Omarchy and Ubuntu** with EAC v2 and Fortnite.
- Compatibility rule stated in the FAQ: any distribution that meets the published requirements, including Secure Boot
  with a key Epic recognizes, should work; the system must also be configured (player guide, section 2).
- **No kernel module.** EAC Linux v2 relies on mainline kernel security features, Epic's own **eBPF** logic, and an
  **anti-cheat system service that runs only while Fortnite runs**.
- **Steam Deck / Steam Machine: not supported** (no usable Secure Boot setup today; Epic says Valve would have to sign
  SteamOS and expose Secure Boot, or provide another solution).
- **Tournaments: not supported on Linux** (special integrity requirements not yet implemented).
- Next: after Fortnite, EAC v2 for Linux will be opened to other developers.
- Distribution maintainers who want Fortnite on their distribution: linux-gaming@epicgames.com.

## 2. Easy Anti-Cheat player guide, "EAC Linux v2 Setup Steps"

URL: https://www.easy.ac/support/articles#linux-setup (collapsed sections, expanded one by one)

- All distributions: Secure Boot, TPM 2.0 and IOMMU enabled in firmware; Secure Boot must use **keys managed by the
  distribution, not self-generated machine keys**.
- **Flatpak / sandboxed launchers:** install the "EAC Helper service" so EAC can configure and reach its system service
  from inside the sandbox: download `easyanticheat_eos_setup` from
  `https://modules-cdn.eac-prod.on.epicgames.com/service/linux_x64/easyanticheat_eos_setup`, then
  `sudo ./easyanticheat_eos_setup install standalone` (revert: `sudo easyanticheat_eos_setup uninstall standalone`).
- **Bazzite** (TGOS's base):
  `sudo rpm-ostree kargs --append-if-missing="lockdown=integrity" --append-if-missing="iommu.passthrough=0" --append-if-missing="intel_iommu=on" --append-if-missing="sysctl.kernel.kexec_load_disabled=1"`, reboot.
- **Fedora:** `sudo grubby --update-kernel=ALL --args="lockdown=integrity iommu.passthrough=0 intel_iommu=on sysctl.kernel.kexec_load_disabled=1"`, reboot.
- **Debian, Ubuntu 26.10+:** the same four parameters through `/etc/default/grub.d/eac.cfg` + `update-grub`.
- **Ubuntu 26.04 and older:** additionally `lsm=landlock,lockdown,yama,integrity,apparmor,bpf` (BPF LSM is not in
  those kernels' default LSM list).
- **CachyOS:** points to the distribution's wiki (https://wiki.cachyos.org/configuration/easy_anti_cheat/); CachyOS ships
  a separate signed `linux-cachyos-eac` kernel with its own boot entry (CachyOS November 2026 release, 2026-11-22).

## 3. Epic Games Launcher (Preview) Linux FAQ

URL: https://launcher.epicgames.com/#faq-linux (store post: https://store.epicgames.com/news/epic-games-launcher-preview, 2026-10-14)

- The new launcher runs natively on Linux; games are mostly Windows builds that need a compatibility layer.
- Supported: Ubuntu 22.04+ and Debian 12+ (**.deb**), Fedora 43+ (**AppImage**); other distributions may work but are
  not tested or supported. 64-bit x86-64, 4 GB RAM, 2 GB storage.
- Download links on the page (official Epic service host):
  - `https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.AppImage`
  - `https://launcher-public-service-prod06.ol.epicgames.com/launcher/api/installer/download/EpicGamesLauncher-x86_64.deb`
- The FAQ states EAC now supports Fortnite on Linux, in beta, and links the player guide above.

## 4. Secondary coverage used only for context (not as evidence)

- Techaeris, 2026-12-02 (Omarchy Secure Boot publishing): https://techaeris.com/2026/12/02/fortnite-on-linux-beta-omarchy-secureboot/
- timesaver.gg guide (first-launch "Action Required" prompt installs the EAC service with an administrator password
  prompt; failed checks show an error instead of matchmaking): https://timesaver.gg/blog/fortnite-linux
- GamingOnLinux, CachyOS November 2026 release (DKMS modules do not work with the EAC kernel; NVIDIA/ZFS/r8125 shipped
  as prebuilt signed packages): https://www.gamingonlinux.com/2026/11/cachyos-november-2026-release-brings-support-for-easy-anti-cheat-linux-v2/

## 5. What this changes for TGOS (analysis, not Epic's words)

1. TGOS Protected Gaming Mode's measured parameters are a **superset** of Epic's Bazzite parameters
   (`lockdown=integrity iommu.passthrough=0 intel_iommu=on sysctl.kernel.kexec_load_disabled=1`, plus
   `module.sig_enforce=1 amd_iommu=force_isolation iommu.strict=1 efi=disable_early_pci_dma lsm=… ptrace_scope=1 …`),
   and TGOS keeps the Universal Blue-signed Bazzite kernel. Epic's guide makes Bazzite's protected configuration a
   manual, global `rpm-ostree kargs` change; TGOS makes it the measured default with a separate General entry
   (the same split Epic's FAQ allows: other entries may differ, extra keys go in db, not MOK).
2. Epic's verifier is **server-side and opaque**: TGOS has not observed Epic's verdict for a TGOS machine. Lab
   results remain "MET_ON_VIRTUAL_TPM" from TGOS's own verifier.
3. The anti-cheat **system service** is new compatibility surface that TGOS has not tested: it is installed by the
   launcher (or `easyanticheat_eos_setup`) as root on first launch. Open questions for TGOS: install location on a
   read-only `/usr` (bootc/ostree), SELinux labels, and whether it needs capabilities that Protected Gaming Mode
   removes (TGOS drops `CAP_SYS_RAWIO` from PID 1's bounding set, E-022) or sysctls TGOS tightens
   (`unprivileged_bpf_disabled=1` should not matter to a root service).
4. On TGOS (Fedora-based, Bazzite) the launcher's supported format is the **AppImage**; Flatpak launchers need Epic's
   helper service.

## 6. Re-read on 2026-12-15 (for the first-hand report, [record](../first-hand-reports/fortnite-2026-12-15.md))

The page in section 1 was fetched again on 2026-12-15 with a fetch tool that summarizes the page, not in a rendered browser, so
this is a weaker read than section 1. It says the same: the **Windows build of Fortnite** is available on Linux in **beta** since
2026-12-02, through **Proton**, installed and launched from the **Epic Games Launcher**, with **Easy Anti-Cheat for Linux v2**;
**Bazzite, CachyOS, Fedora, Omarchy and Ubuntu** were tested; **tournaments** and the **Steam Deck and Steam Machine** are not supported.
Coverage that a web search listed (secondary; the pages were not opened):
<https://phoronix.com/news/Epic-Fortnite-Linux-Beta>, <https://omgubuntu.co.uk/2026/12/fortnite-for-linux-is-now-in-beta>,
<https://gamingonlinux.com/2026/12/fortnite-arrives-on-linux-in-beta-but-not-for-steamos-yet>.
Only the first source of the four that the game matrix lists for Fortnite was read again, so the matrix's `last_reviewed` date stays 2026-12-04.
