# R7: Wine/Proton and anti-cheat (compatibility limits and legitimate extension points)

Project: TGOS (Trusted Gaming OS). Research ID: R7. All sources accessed 2026-12-01.
Anchor: Epic, "Awesome Gaming on Linux Without Cheating" (2026-10-14), https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2

Conventions used here:
- **[primary]** = vendor docs, source code, or the maintainers' own channels. **[secondary]** = news, blogs, community trackers. Unlabelled links are primary.
- **Inference** = my analysis, not a vendor statement. **Unverified** = I could not confirm it against a primary source in this session.
- Categories: `technical_incompatibility`, `platform_security_deficiency`, `publisher_authorization` (definitions as in the project brief).
- Source code was read at fixed revisions: Wine `wine-11.23` (tag dated 2026-11-27), Valve's Proton Wine fork branch `proton_11.0` at commit `957ac7cfa4f5` (2026-11-19), Proton `proton_11.0` at `e78e12322b45` (2026-11-20).

---

## Summary

1. **Under Proton, EAC and BattlEye run without any kernel component. Each game must opt in.** Valve's Steamworks docs say EAC needs the developer to enable support manually for each build. BattlEye needs a per-title setup step done by BattlEye or Valve. Valve says kernel-space anti-cheat solutions are "not currently supported" ([Steamworks: Steam Hardware and Proton](https://partner.steamgames.com/doc/steamhardware/proton?l=english)). Epic's EOS docs say a Windows game run under Wine/Proton uses the **EAC Linux client module**, and the developer must activate that module (EOS SDK ≥ 1.14) ([EOS Anti-Cheat Interfaces](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces)).
2. **How the runtimes are injected:** Valve's Wine fork adds `$PROTON_EAC_RUNTIME/v2/lib32|lib64/` and `$PROTON_BATTLEYE_RUNTIME/v1/lib/wine|lib64/wine/` to Wine's DLL search path. The anti-cheat "runtimes" are therefore vendor-supplied bridge libraries layered into the Wine process ([ValveSoftware/wine loader.c](https://github.com/ValveSoftware/wine/blob/957ac7cfa4f533fe995b3cccdddf9646b25f16f0/dlls/ntdll/unix/loader.c)). Non-Steam launchers copy this mechanism. Heroic sets the same variables and downloads runtime copies hosted by Lutris ([Heroic launcher.ts](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/blob/main/src/backend/launcher.ts), [Lutris runtimes API](https://lutris.net/api/runtimes)).
3. **Windows kernel anti-cheat drivers cannot work in Wine, by design.** Wine's `ntoskrnl.exe` is a user-space DLL. Drivers are loaded into the user-mode `winedevice` service process. Key anti-cheat primitives are no-ops or missing: `ObRegisterCallbacks` returns success with a dummy handle, the process/thread notify routines are success stubs, and `MmCopyVirtualMemory` returns `STATUS_NOT_IMPLEMENTED`. 725 of `ntoskrnl.exe`'s exports are still bare stubs ([ntoskrnl.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntoskrnl.exe/ntoskrnl.c), [ntoskrnl.exe.spec](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntoskrnl.exe/ntoskrnl.exe.spec), [winedevice](https://github.com/wine-mirror/wine/blob/wine-11.23/programs/winedevice/device.c)).
4. **Wine's answers to Windows platform-state queries are a mix of hard-coded values and absences.** In Wine 11.23:
   - `SystemCodeIntegrityInformation` is a FIXME stub that always reports `CODEINTEGRITY_OPTION_ENABLED`.
   - Both kernel-debugger classes always report "no debugger".
   - `SystemSecureBootInformation`, `SystemIsolatedUserModeInformation` and `SystemDmaGuardPolicyInformation` are not implemented.
   - `tbs.dll` reports `TBS_E_TPM_NOT_FOUND`; `Tbsip_Submit_Command` and `Tbsi_Get_TCG_Log` are unimplemented stubs.
   - UEFI variable reads fail with `ERROR_INVALID_FUNCTION`, the code Windows uses for legacy-BIOS systems.
   - WMI has no `MicrosoftTpm` or `DeviceGuard` namespaces.

   Sources: [system.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c), [tbs.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/tbs/tbs.c), [kernel32 process.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/kernel32/process.c), [wbemprox builtin.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/wbemprox/builtin.c).
5. **Policy conclusion (inference).** Reporting truthful *hardware facts* in Windows formats is normal Wine practice. Wine already does this for SMBIOS from `/sys/class/dmi`. Mapping *Linux security state* onto Windows security flags is different: Secure Boot, code integrity, HVCI and TPM presence as reported by Windows carry Windows-kernel guarantees. Doing that would amount to impersonating Windows, and TGOS must not do it. Cryptographic evidence such as a TPM quote plus event log cannot impersonate anything, because it reveals the Linux boot chain. But it only helps if the vendor runs a Linux-aware verifier. The legitimate path is the vendor's own Linux-native component (the EAC Linux v2 model), not Windows-API translation.
6. **Host anti-cheat service ↔ containerised game.**
   - Proton 11 runs games inside **Steam Linux Runtime 4.0** (`steamrt4`, Debian 13, app 4183110). Proton 8–10 use SLR 3.0 "sniper" ([steam-runtime README](https://github.com/ValveSoftware/steam-runtime/blob/master/README.md), [Proton 11 toolmanifest](https://github.com/ValveSoftware/Proton/blob/proton_11.0/toolmanifest_x86_64.vdf)).
   - By default, pressure-vessel shares the host's PID, IPC and network namespaces, and `/dev`, `/proc`, `/sys` and `/tmp`.
   - It keeps `/run` private, except for the D-Bus and Wayland sockets. The D-Bus **system bus** is exposed inside the container ([pressure-vessel docs](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/pressure-vessel.md), [shared-paths](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/shared-paths.md), [wrap.1](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.1.md)).
   - Flatpak Steam is more restrictive: it can talk on the system bus only to UDisks2 and UPower ([Flathub manifest](https://github.com/flathub/com.valvesoftware.Steam/blob/master/com.valvesoftware.Steam.yml)). Canonical's Steam snap is strictly confined ([snapcraft.yaml](https://github.com/canonical/steam-snap/blob/main/snap/snapcraft.yaml)).
   - Epic has not documented the EAC v2 IPC (unknown).
7. **A Wine-specific conflict with EAC v2's eBPF memory protection.** `wineserver` (a separate host process) reads and writes other Wine processes' memory with `process_vm_readv/writev`, falling back to ptrace or `/proc/<pid>/mem`. Every Wine process also calls `prctl(PR_SET_PTRACER, wineserver_pid)` ([server/ptrace.c](https://github.com/wine-mirror/wine/blob/wine-11.23/server/ptrace.c), [ntdll unix/server.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/server.c)). Any anti-cheat policy that blocks other processes from touching the game's memory has to model wineserver explicitly. EA has publicly cited Windows cheats "emulated" on Linux ([secondary, quoting EA](https://www.gamingonlinux.com/2024/10/ea-respawn-now-block-apex-legends-from-running-on-linux-and-steam-deck/)).
8. **Component versions as of 2026-12-01:**
   - Proton 11.0-3 (2026-11-24), rebased on Wine 11.0.
   - Wine 11.0 stable (2026-01-13), headlined by NTSYNC and new WoW64; Wine 11.23 is the current development release.
   - DXVK 3.2 (2026-11-26).
   - VKD3D-Proton 3.1 (2026-10-28): adds SM 6.9, DXR 1.2 when supported, and AgilitySDK 619 features. Feature level 12_2 has been exposed by default on RDNA2+/Turing+ since 2.11.
   - NTSYNC is used by Proton 11 by default when `/dev/ntsync` exists.
   - Wine's Wayland driver is still called "experimental" in Wine 11.0.
   - HDR in Valve's Proton goes through gamescope. GE-Proton auto-detects HDR with Wine-Wayland or gamescope.
9. **Epic Games Launcher.** Epic shipped a **native Linux Epic Games Launcher Preview** on 2026-10-14. It runs Windows games through a downloaded GE-Proton runtime. It officially supports Ubuntu 22.04+, Fedora 43+ and Debian 12+, as a .deb or AppImage (v0.120.0, 2026-11-20). Fortnite for Linux is promised once EAC Linux v2 has broad distro support. These details come from [secondary] reporting quoting Epic's FAQ; Epic's own pages refused automated fetches (HTTP 403).
10. **Vendor cooperation is necessary for every anti-cheat function that has to survive the Windows→Linux translation:**
    - per-title enablement;
    - bridge binaries;
    - any kernel-level protection;
    - acceptance of Linux boot evidence;
    - trust anchors (the key list);
    - the Wine process model;
    - IPC across the container boundary;
    - server-side acceptance.

    The full list is in §8.

Session limitation: the shared web-search budget ran out late in this session. A few details are therefore marked unverified, notably the Steam app IDs of the EAC/BattlEye runtime tools and the exact file contents of those runtimes.

---

## Findings

### 1. How EAC and BattlEye run under Proton today

**1.1 Opt-in per title.**
- Epic says it added Wine/Proton support in 2021 but kept it opt-in per game. Many games stayed out because the Linux implementation was weaker than Windows ([anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- Valve's developer documentation says Proton runs EAC without recompilation, but each build must be enabled manually ([Steamworks: Steam Hardware and Proton](https://partner.steamgames.com/doc/steamhardware/proton?l=english)).
- For the legacy ("Kamu") EAC SDK, Valve lists the steps:
  1. Enable Linux as a client platform in the EAC partner site's SDK configuration.
  2. Activate a Unix client module.
  3. Take the SDK's `libeasyanticheat.so`, rename it `easyanticheat_x64.so`, and ship it in the depot next to `EasyAntiCheat_x64.dll`.
  4. Publish the new build. No game executable change is needed.
- For EOS EAC, Epic's docs require **EOS SDK 1.14 or later** and an **activated Linux client module**. Players under Wine or Proton "will use the Linux client module", so developers must test and activate Linux module updates as well as Windows ones ([EOS Anti-Cheat Interfaces](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces)).
- EOS's troubleshooting docs name "Wine/Proton when no Linux module has been activated" as a cause of client-integrity errors. They also give the Linux log location `.cache/com.epicgames.easyanticheat/<ProductId>/<DeploymentId>/loader.log` ([EOS Using Anti-Cheat](https://dev.epicgames.com/docs/game-services/anti-cheat/using-anti-cheat)).
- BattlEye: Valve says each title needs a manual configuration step and that developers should email their Valve or BattlEye contact ([Steamworks](https://partner.steamgames.com/doc/steamhardware/proton?l=english)). 2021 coverage reported that enabling Proton support "is just an email away" ([secondary: GamingOnLinux 2021](https://www.gamingonlinux.com/2021/11/supporting-linux-proton-and-the-steam-deck-with-battleye-is-just-an-email-away/page=2)).

**1.2 Mechanism: the Proton anti-cheat runtimes.**
- In Valve's Wine fork, `set_dll_path()` reads `PROTON_BATTLEYE_RUNTIME` and `PROTON_EAC_RUNTIME`. It appends `…/v1/lib/wine/` and `…/v1/lib64/wine/` (BattlEye) and `…/v2/lib32/` and `…/v2/lib64/` (EAC) to Wine's DLL search path ([loader.c @957ac7c](https://github.com/ValveSoftware/wine/blob/957ac7cfa4f533fe995b3cccdddf9646b25f16f0/dlls/ntdll/unix/loader.c)).
- The Proton launcher script for 11.0 contains no anti-cheat logic ([proton script](https://github.com/ValveSoftware/Proton/blob/proton_11.0/proton)). So the variables are set by the caller: the Steam client, or a third-party launcher.
- Inference: the runtimes supply Wine-side replacements for the anti-cheat client DLLs. These bridge to the vendor's native Linux module, for example the `easyanticheat_x64.so` Valve tells developers to ship. I did not inspect the runtime binaries (downloading executables was out of scope), so the file list and DLL load-order details are **unverified**.
- Steam installs the runtimes as separate "Proton EasyAntiCheat Runtime" and "Proton BattlEye Runtime" tools ([secondary: GamingOnLinux 2021](https://www.gamingonlinux.com/2021/11/supporting-linux-proton-and-the-steam-deck-with-battleye-is-just-an-email-away/page=2)). Their app IDs could not be verified in this session.
- Valve's Wine also contains small EAC-specific workarounds. For example, it forces an en-US UI locale when the launched binary is `start_protected_game.exe` or `RocketLeague_EAC.exe` ([env.c @957ac7c](https://github.com/ValveSoftware/wine/blob/957ac7cfa4f533fe995b3cccdddf9646b25f16f0/dlls/ntdll/unix/env.c)).

**1.3 Outside Steam.**
- Heroic downloads `eac_runtime` and `battleye_runtime` from the Lutris runtime API, then sets `PROTON_EAC_RUNTIME` and `PROTON_BATTLEYE_RUNTIME` ([launcher.ts](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/blob/main/src/backend/launcher.ts), [runtimes.ts](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/blob/main/src/backend/wine/runtimes/runtimes.ts)).
- The Lutris API currently lists `eac_runtime-20240114.tar.xz` and a BattlEye runtime dated 2024-05-21, both hosted on the `lutris/buildbot` GitHub releases ([lutris.net/api/runtimes](https://lutris.net/api/runtimes)). These are third-party copies that may be stale. Whether redistributing them is authorized is **unknown**.
- umu-launcher reproduces Steam's container runtime outside Steam. It maps sniper to app 1628350, steamrt4 to 4183110 and steamrt4-arm64 to 4185400. It has no anti-cheat runtime handling of its own ([umu README](https://github.com/Open-Wine-Components/umu-launcher/blob/main/README.md), [umu_runtime.py](https://github.com/Open-Wine-Components/umu-launcher/blob/main/umu/umu_runtime.py)).

**1.4 Protection level and what is missing.**
- On Windows, EAC relies "heavily" on a kernel driver that runs only while a game runs ([anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- On Windows, BattlEye uses a kernel driver (`BEDaisy.sys`) and a service (`BEService`). It refuses to run with kernel debugging enabled, in test-signing mode, or on a modified Windows kernel. Its FAQ says BE installs into the system only on Windows ([BattlEye FAQ](https://www.battleye.com/support/faq/)).
- None of these Windows protections exist under Proton today. That is why Epic says Linux protection could not match Windows ([anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- Epic's Windows-side docs show what EAC can already enforce:
  - Secure Boot, TPM and HVCI are mandatory on Windows on Arm, Beta and Insider builds.
  - Enterprise customers can buy server-side verification of Secure Boot, TPM and HVCI.
  - The EAC client does **not** support virtual machines or Linux ARM64.

  Source: [EOS Anti-Cheat Interfaces](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces).

**1.5 Publishers can turn Linux support off at any time.**
- Apex Legends (EAC) blocked Linux and Steam Deck on 2024-10-31. EA's statement called Linux "a path for a variety of impactful exploits and cheats".
- It also said EA had no reliable way to tell a genuine Steam Deck from a cheat claiming to be one.
- It said Windows cheats were being emulated on Linux to evade detection.

The statement is quoted in full by [secondary: GamingOnLinux](https://www.gamingonlinux.com/2024/10/ea-respawn-now-block-apex-legends-from-running-on-linux-and-steam-deck/). The primary EA forum post did not render to a non-JS fetch: [EA forum](https://forums.ea.com/blog/apex-legends-game-info-hub-en/dev-team-update-linux--anti-cheat/9468053). The "can't distinguish genuine from spoofed" argument is exactly the gap that attestation (EAC v2) is meant to close.

**1.6 EAC Linux v2 and Proton (unknown, with inference).**
- Epic says games that already have "existing EAC Linux support" may choose between the old implementation and v2 ([anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- Existing Linux support covers Wine/Proton games, which use the Linux client module (§1.1). This *suggests* v2 will apply to Proton titles too. Epic has not said so explicitly.
- As of 2026-12-01 the EOS developer docs I fetched do not mention EAC Linux v2, a systemd service or eBPF.
- Epic has not said whether Fortnite on Linux will be a native build or run via Proton ([secondary: PC Gamer](https://www.pcgamer.com/games/battle-royale/fortnite-is-coming-to-linux-once-epic-improves-easy-anti-cheat/)). The Linux EGL Preview runs Windows games through GE-Proton (§7).

### 2. Steam Linux Runtime (pressure-vessel) and a host-side anti-cheat service

**2.1 Which container runs what.**
- Proton 11 requires app 4183110 on x86_64 and 4185400 on arm64 ([toolmanifest_x86_64.vdf](https://github.com/ValveSoftware/Proton/blob/proton_11.0/toolmanifest_x86_64.vdf), [toolmanifest_arm64.vdf](https://github.com/ValveSoftware/Proton/blob/proton_11.0/toolmanifest_arm64.vdf)).
- Proton 10 required 1628350 ([Proton 10 toolmanifest](https://github.com/ValveSoftware/Proton/blob/proton_10.0/toolmanifest_runtime.vdf)).
- Valve's docs say:
  - Proton 11 and later use Steam Runtime 4 (`steamrt4`, based on Debian 13 "trixie").
  - Proton 8–10 use Steam Runtime 3 "sniper" (Debian 11).
  - Proton 5.13–7.0 use "soldier".

  Sources: [steam-runtime README](https://github.com/ValveSoftware/steam-runtime/blob/master/README.md), [goals.md](https://github.com/ValveSoftware/steam-runtime/blob/master/doc/goals.md).
- Older docs called a Debian 12-based prototype Steam Runtime 4 "medic". The released runtime is documented as `steamrt4`, with no codename ([secondary: search summaries of older steam-runtime-tools docs and GamingOnLinux comments](https://www.gamingonlinux.com/2025/11/valve-put-up-a-new-steam-linux-runtime-4-0-with-a-move-towards-64-bit/)).

**2.2 What pressure-vessel shares with the host.** Source: steam-runtime-tools docs and source. I read them via the GitHub mirror [aphrody-labs/steam-runtime-tools @e8724b3](https://github.com/aphrody-labs/steam-runtime-tools), which describes itself as an unmodified mirror, because `gitlab.steamos.cloud` blocked automated access. Official paths are given.
- pressure-vessel is described as a simplified Flatpak for Steam games. The container root is a tmpfs, the runtime is mounted on `/usr`, and selected host paths appear under `/run/host` ([pressure-vessel.md](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/pressure-vessel.md)).
- **IPC namespace and `/dev/shm` must be shared**, because the Steam client and games communicate through shared memory and SysV semaphores ([pressure-vessel.md](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/pressure-vessel.md)).
- **PID namespace is shared by default** (`--share-pid`). Unsharing it is documented to break Steam↔game IPC, and the code warns it "is not expected to work" ([wrap.1.md](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.1.md), [wrap.c](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.c)).
- **Network namespace is shared.** pressure-vessel only optionally passes `--unshare-pid` to bubblewrap. bubblewrap creates only a mount namespace unless told otherwise ([wrap.c](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.c), [bwrap.xml](https://github.com/containers/bubblewrap/blob/main/bwrap.xml)). Inference: abstract Unix sockets are therefore reachable from inside the container, and the docs list abstract-socket D-Bus session buses as working.
- **Always shared:** `/dev`, `/dev/shm`, `/proc`, `/sys` (read-only for games) and `/tmp` (read-write, used by Steam and Proton for IPC). The home directory is usually shared. **`/run` is private**, except for specific sockets such as D-Bus and Wayland ([shared-paths.md](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/shared-paths.md)).
- **D-Bus:** pressure-vessel locates the host's session and system buses and makes them available at paths in the container's private `/run`, setting `DBUS_SYSTEM_BUS_ADDRESS` accordingly ([wrap.1.md](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.1.md)).
- **No privilege escalation inside the container.** bubblewrap sets `PR_SET_NO_NEW_PRIVS`, and its setuid mode has been removed, so it needs unprivileged user namespaces ([bubblewrap README](https://github.com/containers/bubblewrap/blob/main/README.md)). Inference: EAC v2's "install the systemd service" prompt cannot come from a setuid helper inside the container. It must come from a host-side process (launcher, polkit agent) or from a host system-bus service called over D-Bus.
- **Debugging/verification hook:** `PRESSURE_VESSEL_SHELL=instead` replaces the game with an interactive shell inside the same container ([wrap.1.md](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.1.md)).

**2.3 Flatpak and Snap Steam differ.**
- Under Flatpak, Flatpak (not pressure-vessel) decides what is shared ([shared-paths.md](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/shared-paths.md)).
- The Flathub Steam manifest shares network and IPC. It allows system-bus access only to `org.freedesktop.UDisks2` and `org.freedesktop.UPower` ([com.valvesoftware.Steam.yml @6e7846f](https://github.com/flathub/com.valvesoftware.Steam/blob/master/com.valvesoftware.Steam.yml)).
- pressure-vessel notes that under a Flatpak sub-sandbox the PID namespace is always shared with the sub-sandbox's parent, which is Flatpak's namespace, not the host's ([wrap.c](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.c)).
- Canonical's Steam snap uses `confinement: strict` with a fixed set of plugs ([snapcraft.yaml @6a2469a](https://github.com/canonical/steam-snap/blob/main/snap/snapcraft.yaml), [Snap Store](https://snapcraft.io/steam)).
- Inference: a new EAC v2 system-bus name or socket would need a Flathub manifest change (`--system-talk-name=…`) or a snapd interface, i.e. cooperation from Flathub and Canonical.

**2.4 Channels a host service could use to reach an in-container game (inference from the facts above; Epic has not published its design).**

| Channel | pressure-vessel (native Steam) | Flatpak Steam | Notes |
|---|---|---|---|
| D-Bus **system bus** service (root-owned name, peer credentials, polkit) | Available | Blocked unless the manifest adds `--system-talk-name` | Cleanest option. With the shared PID namespace, peer credentials give host PIDs directly. Also allows D-Bus activation, so the service can start only while the game runs, matching the anchor's FAQ. |
| Unix socket under `/run/...` | **Not visible** (private `/run`) | Not visible | Would need Valve to change pressure-vessel's sharing. |
| Unix socket under `/tmp` | Visible (shared) | Flatpak has its own `/tmp` | World-writable directory, so there is a squatting risk; peer-credential checks are needed. |
| Abstract Unix socket | Reachable (shared network namespace) | Reachable (`--share=network`) | Anyone can bind the name first; the client must check the server's UID is 0 via `SO_PEERCRED`. AppArmor may mediate under snap. |
| No IPC: service finds the game itself (eBPF on exec, process tree, pidfd) | Works (shared PID namespace) | PIDs are in Flatpak's namespace; needs translation | eBPF LSM hooks are kernel-global and unaffected by mount namespaces. |

**2.5 User-namespace hardening conflicts with Steam's containers.**
- Ubuntu 23.10 and 24.04 LTS restrict unprivileged user namespaces through AppArmor, granting them per profile ([Ubuntu Discourse, Canonical security team](https://discourse.ubuntu.com/t/understanding-apparmor-user-namespace-restriction/58007)).
- Because bubblewrap no longer has a setuid mode, any TGOS hardening that disables unprivileged user namespaces globally would break pressure-vessel and Flatpak.

### 3. Wine's ntoskrnl.exe/winedevice: why kernel-mode anti-cheat cannot work

- **Architecture.** `winedevice` is a Wine Windows-service process whose job is to "load a kernel driver". It calls `ZwLoadDriver`/`ZwUnloadDriver` and runs `wine_ntoskrnl_main_loop` in user space ([device.c](https://github.com/wine-mirror/wine/blob/wine-11.23/programs/winedevice/device.c)). A `.sys` file loaded this way runs as ordinary user-mode code in a Linux process owned by the user. It has no ring-0 privilege, no view of other processes' kernel objects, and no way to intercept other processes.
- **Primitives anti-cheat drivers rely on, as implemented in Wine 11.23** ([ntoskrnl.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntoskrnl.exe/ntoskrnl.c)):
  - `ObRegisterCallbacks` logs a FIXME and returns `STATUS_SUCCESS` with handle `0xdeadbeaf`. No callback is ever invoked. On Windows, this API registers callbacks for process, thread and desktop handle operations, which anti-cheat uses to strip handle rights from other processes ([Microsoft Learn: ObRegisterCallbacks](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-obregistercallbacks)).
  - `PsSetCreateProcessNotifyRoutine`, `PsSetCreateProcessNotifyRoutineEx` and `PsSetCreateThreadNotifyRoutine` return `STATUS_SUCCESS` as stubs.
  - `PsSetLoadImageNotifyRoutineEx` is a semi-stub.
  - `MmCopyVirtualMemory` returns `STATUS_NOT_IMPLEMENTED`.
  - `MmMapIoSpace` is a stub.
  - `KeEnterGuardedRegion` and `KeLeaveGuardedRegion` are FIXME no-ops.
  - The export table still has **725 `@ stub` entries** against 980 implemented exports ([ntoskrnl.exe.spec](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntoskrnl.exe/ntoskrnl.exe.spec)).
- **Implementation is still growing, but stays in user mode.** Wine 11.17–11.23 added `PsGetProcessPeb`, `PsGetContextThread`, `SeLocateProcessImageName`, `MmGetPhysicalMemoryRanges`, MDL mapping functions and others. Wine 11.18's release notes headline "more NTOSKRNL support for kernel drivers". Wine 11.23 fixed a game that crashed on the unimplemented `PsGetProcessImageFileName` ([11.17](https://github.com/wine-mirror/wine/blob/wine-11.17/ANNOUNCE.md), [11.18](https://github.com/wine-mirror/wine/blob/wine-11.18/ANNOUNCE.md), [11.23](https://github.com/wine-mirror/wine/blob/wine-11.23/ANNOUNCE.md)). These additions help copy-protection and helper drivers *load*. They cannot provide kernel-level guarantees.
- **Valve's position:** kernel-space anti-cheat is not currently supported and not recommended; developers are told to use user-space components ([Steamworks](https://partner.steamgames.com/doc/steamhardware/proton?l=english)).
- **Implication (inference).** An anti-cheat driver "running" in winedevice would get wrong answers from security-critical stubs, for example a callback reported as registered that never fires. Making such drivers load more successfully would deceive the anti-cheat, so it is not a legitimate TGOS goal. The Linux-native equivalent of a Windows driver is what EAC v2 describes: a privileged host service plus eBPF LSM programs.

### 4. Windows platform-state APIs anti-cheats query, and what Wine returns

Wine 11.23 behaviour was read from source. Windows semantics are from Microsoft Learn. The "Linux truth source" column is my mapping (inference) of where a *Linux-native* agent would read the real state.

| Windows API / class | Windows meaning | Wine 11.23 behaviour | Linux truth source (for a Linux-native agent) |
|---|---|---|---|
| `NtQuerySystemInformation(SystemCodeIntegrityInformation=103)` | Bitmask of Code Integrity options: kernel-mode CI enforced, test-signing, HVCI (KMCI) enabled, debug mode, etc. ([MS Learn](https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation)) | FIXME stub that **always** returns `CODEINTEGRITY_OPTION_ENABLED` ([system.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c)) | Module-signature enforcement and lockdown (`/sys/kernel/security/lockdown`), taint flags (`/proc/sys/kernel/tainted`, `/sys/module/*/taint`). No mainstream HVCI equivalent (unverified). |
| `SystemKernelDebuggerInformation(35)` / `…Ex(149)` | Kernel debugger present/enabled | Hard-coded: not enabled, not present ([system.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c)) | Kernel command line, lockdown state; kgdb/kdb configuration (other R-topics) |
| `SystemSecureBootInformation(145)`, `SystemSecureBootPolicyInformation(143)` | Windows Secure Boot state/policy | **Not implemented.** Falls to default: FIXME plus `STATUS_INVALID_INFO_CLASS` ([winternl.h](https://github.com/wine-mirror/wine/blob/wine-11.23/include/winternl.h), [system.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c)) | EFI `SecureBoot` variable via efivarfs, `mokutil --sb-state`, `bootctl status` |
| `SystemIsolatedUserModeInformation(165)`, `SystemDmaGuardPolicyInformation(202)`, `SystemHypervisorDetailInformation(159)`, `SystemBootEnvironmentInformation(90)` | VBS/IUM state, Kernel DMA Protection, hypervisor details, boot environment | Not implemented (same default path) | IOMMU state (`/sys/class/iommu`, `iommu.passthrough`). Windows uses the IOMMU for Kernel DMA Protection ([MS Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt)). |
| `SystemModuleInformation(11)` / `…Ex(77)` | Loaded kernel modules | **Fake list**: `ntoskrnl.exe`, `hal.dll`, `mountmgr.sys` at synthetic addresses ([system.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c)) | `/proc/modules`, module signer (`modinfo -F signer`) |
| `SystemFirmwareTableInformation(76)` | ACPI/SMBIOS tables | SMBIOS (`RSMB`) **synthesized from host `/sys/class/dmi/id/*`**; other providers FIXME ([system.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c)) | Already truthful host data |
| `GetFirmwareEnvironmentVariable` (e.g. the `SecureBoot` UEFI variable) / `GetFirmwareType` | Read UEFI variables (needs `SE_SYSTEM_ENVIRONMENT_NAME`). On legacy-BIOS systems Windows fails with `ERROR_INVALID_FUNCTION` ([MS Learn](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfirmwareenvironmentvariablew)) | Stub fails with `ERROR_INVALID_FUNCTION`, i.e. "looks like legacy BIOS". `GetFirmwareType` returns `FirmwareTypeUnknown` ([kernel32 process.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/kernel32/process.c)) | efivarfs (`/sys/firmware/efi/efivars`) |
| TBS: `Tbsi_Context_Create`, `Tbsi_GetDeviceInfo`, `Tbsip_Submit_Command`, `Tbsi_Get_TCG_Log(_Ex)` | TPM command submission; Windows Boot Configuration Log (WBCL) retrieval ([MS Learn: Tbsi_Context_Create](https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_context_create), [Tbsi_Get_TCG_Log](https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log)) | Context-create and device-info return `TBS_E_TPM_NOT_FOUND`. Submit and log functions are bare `@ stub` exports, so calling them raises Wine's unimplemented-function exception ([tbs.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/tbs/tbs.c), [tbs.spec](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/tbs/tbs.spec)) | `/dev/tpmrm0`, `/sys/class/tpm/tpm0/tpm_version_major`, `/sys/kernel/security/tpm0/binary_bios_measurements` |
| WMI `Win32_Tpm` (`root\CIMV2\Security\MicrosoftTpm`), `Win32_DeviceGuard` (`root\Microsoft\Windows\DeviceGuard`) | TPM enable/activation state; VBS/HVCI running state ([MS Learn: Win32_Tpm](https://learn.microsoft.com/en-us/windows/win32/secprov/win32-tpm), [MS Learn: VBS/HVCI](https://learn.microsoft.com/en-us/windows/security/hardware-security/enable-virtualization-based-protection-of-code-integrity)) | Namespaces absent. Wine's WMI provider has only `cimv2`, `Microsoft\Windows\Storage`, `wmi`, and empty `SecurityCenter2`/`StandardCimv2` ([builtin.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/wbemprox/builtin.c)) | As above |
| `IsEnclaveTypeSupported` | VBS enclave availability | Returns FALSE with `ERROR_NOT_SUPPORTED` ([kernelbase process.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/kernelbase/process.c)) | none |
| System Guard / measured-boot attestation | DRTM Secure Launch, SMM protection, and TPM-backed evidence for a verifier ([MS Learn: System Guard overview](https://learn.microsoft.com/en-us/windows/security/hardware-security/how-hardware-based-root-of-trust-helps-protect-windows)) | Not present (no Windows boot chain exists) | Linux measured boot (TPM event log plus quote), as EAC v2 requires |
| Wine identity: `wine_get_version`, `wine_get_build_id`, `wine_get_host_version`; `SystemWineVersionInformation(1000)` | n/a (Wine-only) | Exported by ntdll. Class 1000 returns the Wine version, build, host `sysname` and kernel `release` ([ntdll.spec](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/ntdll.spec), [system.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c)) | Truthful disclosure that lets vendors pick their Linux module |

Also relevant: Wine's default registry (`wine.inf`) creates no `SecureBoot`, `DeviceGuard` or `CodeIntegrity` keys ([wine.inf.in](https://github.com/wine-mirror/wine/blob/wine-11.23/loader/wine.inf.in)). So registry-based Secure Boot checks find nothing.

Who checks this state on Windows today:
- **Activision.** Call of Duty: Modern Warfare 4 and Warzone need TPM 2.0 *and* Secure Boot for any online mode. Black Ops 7 restricts modes (including Ranked) and may separate matchmaking pools when the requirements are not met. The required OS is Windows 10 22H2+ or Windows 11. Activision ships a Windows-only "Secure Attestation Wizard" (v1.3.0, 2026-10-21) ([Activision support](https://support.activision.com/content/atvi/support/web/en_au/articles/trusted-platform-module-and-secure-boot.html)).
- **EA.** EA says Secure Boot is required for Battlefield 6. Its Javelin anti-cheat uses Secure Boot and related features such as TPM against kernel cheats and "Virtual Machines and Emulation" ([EA: Secure Boot information](https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information)).
- **Epic (EAC).** EAC enforces Secure Boot, TPM and HVCI on Windows on Arm, Beta and Insider builds, and offers paid server-side verification of them ([EOS](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces)).
- **BattlEye.** BattlEye blocks kernel debugging, test-signing mode and modified Windows kernels ([BattlEye FAQ](https://www.battleye.com/support/faq/)).

### 5. Truthful exposure versus impersonation: where the line is (analysis)

This section is inference, built from the facts above and the project's non-circumvention rule.

1. **Hardware facts in Windows formats are legitimate compatibility.** Wine already passes through SMBIOS strings, CPU features and GPU information. These are statements about the *machine*, the same whatever the OS, and an app can check them independently.
2. **Windows security flags are claims about the Windows kernel.** For example, `CODEINTEGRITY_OPTION_ENABLED` means "enforcement of kernel mode Code Integrity is enabled", and the HVCI bits mean hypervisor-enforced CI ([MS Learn](https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation)). Linux module-signature enforcement uses different trust roots, distro keys rather than Microsoft's driver-signing chain. Lockdown is also not HVCI. Setting these Windows flags from Linux state would make a Windows-trained verifier believe guarantees that do not exist. **That is impersonation; TGOS must not do it.** The same goes for answering `SystemSecureBootInformation` with "enabled" based on shim's Secure Boot. The firmware state is true, but a Windows consumer reads it as "the Windows boot chain was verified", which is not the case.
3. **Wine's existing hard-coded values are compatibility stubs, not attestation.** These are CI "enabled", "no kernel debugger" and the fake module list. Any user-space process can return anything, so no competent anti-cheat should treat them as evidence. Wine also discloses itself through `wine_get_version` and class 1000. TGOS should neither extend these stubs into security claims nor hide Wine's identity. Hiding Wine to get past a vendor's "not on Linux" decision would be circumvention.
4. **Cryptographic evidence cannot impersonate.** Suppose TGOS let Windows code reach the real TPM through TBS. A quote plus event log would show shim, GRUB or systemd-boot and the Linux kernel, and a Windows-oriented verifier would correctly reject it. So this is *truthful*, but it does not help unless the vendor adds a Linux policy. It also carries risks:
   - Raw TPM access gives arbitrary game code a stable hardware identifier (the EK certificate), which is a privacy and fingerprinting concern.
   - It allows PCR extends that could disturb sealed secrets such as TPM-bound disk unlock.
   - **Recommendation:** do not ship TBS passthrough by default. If it is ever built, use a mediated, read-only broker that is off by default and coordinated upstream.
5. **Never synthesize Windows evidence.** That means no fabricated WBCL, no Windows-like PCR values, no fake `Win32_DeviceGuard` "running" state, and no emulated success from kernel anti-cheat callbacks for the purpose of passing checks.
6. **The legitimate extension point is the vendor's Linux-native component.** For EAC under Proton this is already the Linux client module. With v2 it adds a host service with eBPF and Linux attestation, as Epic describes. TGOS's job is to make the *Linux* evidence correct and verifiable.

### 6. Translation-layer status and remaining limits for AAA multiplayer

**Proton.**
- Release timeline: 11.0-beta1 (2026-04-16); 11.0-1 (2026-07-07, "Rebased on top of Wine 11.0"); 11.0-2 (2026-08-21); 11.0-2e (2026-10-09); 11.0-3 (2026-11-24). Proton Experimental tracks 11.0-3 plus fixes as of 2026-11-27 ([Proton releases](https://github.com/ValveSoftware/Proton/releases), [Proton Changelog wiki](https://github.com/ValveSoftware/Proton/wiki/Changelog)).
- The 11.0-3 changelog lists DXVK/vkd3d-proton from the Proton 11 support branches, vkd3d 2.1, dxvk-nvapi, Wine Mono 11.3.0 and FEX 2610 ([Changelog](https://github.com/ValveSoftware/Proton/wiki/Changelog)).
- Runtime options ([README @proton_11.0](https://github.com/ValveSoftware/Proton/blob/proton_11.0/README.md)):
  - `PROTON_NO_NTSYNC` disables ntsync, so ntsync is used by default when available.
  - `PROTON_NO_FSYNC` disables futex-based sync.
  - esync is "obsoleted in Proton 11.0".
  - There is no documented Wine-Wayland or HDR toggle in Valve's Proton. There are KDE/Wayland windowing hacks.
- Valve's Wine 11 branch carries a futex-based in-process sync backend ([branch head commit](https://github.com/ValveSoftware/wine/commit/957ac7cfa4f533fe995b3cccdddf9646b25f16f0)).

**Wine upstream.**
- Wine 11.0 (2026-01-13) highlights NTSYNC support, used when the module is available (shipped in Linux since 6.14), and the completed new WoW64 mode. The Wayland driver is still described as experimental, though it gained clipboard and input-method support ([Wine 11.0 ANNOUNCE](https://github.com/wine-mirror/wine/blob/wine-11.0/ANNOUNCE.md)).
- Development releases continued through 11.23 (2026-11-27). Changes relevant here:
  - Syscall User Dispatch on Linux (11.5), for games that issue raw syscalls ([11.5](https://github.com/wine-mirror/wine/blob/wine-11.5/ANNOUNCE.md)).
  - VA-API hardware video decoding (11.16).
  - Display-mode emulation (11.17).
  - Address-space randomization (11.22).
  - More ntoskrnl support (11.18).

**NTSYNC (kernel).**
- `/dev/ntsync` is a software-only driver for NT synchronization semantics, intended only as a compatibility tool ([kernel docs](https://docs.kernel.org/userspace-api/ntsync.html)).
- Kconfig: `CONFIG_NTSYNC` is tristate in `drivers/misc` ([Kconfig](https://github.com/torvalds/linux/blob/master/drivers/misc/Kconfig)).
- It is in-tree, so a distro-signed build loads under lockdown with no conflict with EAC v2 requirement 1 (inference).
- Fedora 44 accepted a change that autoloads `ntsync` for users of Wine and RPM Fusion's Steam package, via a `wine-ntsync` modules-load file ([Fedora Changes/NTSYNC-Contained](https://fedoraproject.org/wiki/Changes/NTSYNC-Contained)).
- Bazzite installs an `ntsync-autoload` package ([Bazzite 08-install-steam-lutris.sh](https://github.com/ublue-os/bazzite/blob/main/build_files/bazzite/08-install-steam-lutris.sh)).
- Ubuntu: not verified.

**DXVK (D3D8/9/10/11 → Vulkan).**
- 3.0 (2026-06-25):
  - switched all shader compilation to `dxbc-spirv`;
  - uses `VK_EXT_descriptor_heap` by default where supported (NVIDIA 595.84+);
  - rewrote the D3D9 fixed-function path.
- 3.1 (2026-08-28): DXGI incremental present and D3D11 buffer RTVs.
- 3.2 (2026-11-26):
  - `VK_EXT_present_timing` pacing, which needs gamescope WSI or a Wayland-enabled Proton such as GE on a compositor with `commit-timing-v1`;
  - Reflex rewrite (NVIDIA 620.70.06+ recommended);
  - HDR detection fixes.

  Source: [DXVK releases](https://github.com/doitsujin/dxvk/releases).

**VKD3D-Proton (D3D12 → Vulkan).**
- Baseline: Vulkan 1.3 plus descriptor-indexing requirements; RADV 26.1+ and NVIDIA 595+ recommended ([README](https://github.com/HansKristian-Work/vkd3d-proton/blob/master/README.md)).
- Feature history:
  - mesh shaders via `VK_EXT_mesh_shader` (2.7);
  - DXR 1.1 (2.7, enabled with `dxr` since 2.9);
  - SM 6.6 (2.6), SM 6.7 (2.10), SM 6.8 min-spec (2.13);
  - sampler feedback emulation completing **FL 12_2, exposed by default on RDNA2+/Turing+ (2.11)**.
- 3.0 (2025-11-17):
  - shared DXBC frontend with DXVK;
  - FSR4 via cooperative-matrix/float8 (RDNA4+ in official builds);
  - experimental D3D12 **work graphs** via compute emulation;
  - D3D12SDKVersion 618.
- 3.1 (2026-10-28):
  - `VK_EXT_descriptor_heap` (opt-in);
  - `KHR_opacity_micromap` and **DXR 1.2** when supported;
  - **SM 6.9** (SER, long vectors; NVIDIA only for now);
  - **AgilitySDK 619** features;
  - view instancing on by default;
  - Steam Frame / aarch64 support.

  Source: [VKD3D-Proton releases](https://github.com/HansKristian-Work/vkd3d-proton/releases).

**HDR.**
- Valve's Proton 11.0-3 changelog includes an HDR fix on Steam Deck OLED, which uses the gamescope path ([Changelog](https://github.com/ValveSoftware/Proton/wiki/Changelog)).
- GE-Proton's launcher keeps `PROTON_ENABLE_HDR`/`PROTON_USE_HDR` only as legacy overrides. HDR is now detected from the Wine-Wayland output or gamescope feedback, and `PROTON_ENABLE_WAYLAND` selects Wine-Wayland ([GE-Proton proton script](https://github.com/GloriousEggroll/proton-ge-custom/blob/master/proton)).
- GE-Proton 11-16 (2026-12-01) ships DXVK 3.2-based builds ([GE-Proton releases](https://github.com/GloriousEggroll/proton-ge-custom/releases)).

**Other limits relevant to AAA multiplayer.**
- Titles with kernel anti-cheat (RICOCHET, Javelin, Vanguard, etc.) have no Linux path. Trackers list them as broken, e.g. [secondary: GamingOnLinux anti-cheat list](https://www.gamingonlinux.com/anticheat/) (290 titles tracked).
- The EAC client does not support Linux ARM64 or virtual machines ([EOS](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces)). This matters for ARM devices (Proton 11 has an arm64 build with FEX) and for VM-based "Windows in a box" approaches.
- Kernel lockdown integrity mode, which EAC v2 requires, blocks the following ([include/linux/security.h](https://github.com/torvalds/linux/blob/master/include/linux/security.h), `enum lockdown_reason` up to `LOCKDOWN_INTEGRITY_MAX`):
  - unsigned modules, `/dev/mem`, kexec, **hibernation**, PCI BAR access, **ioperm/iopl**, **MSR writes**, ACPI table overrides, debugfs, `bpf_probe_write_user`, and kernel-writing debuggers.
  - Tools that rely on these (undervolting/MSR tools, some hardware utilities) stop working in the anti-cheat boot entry.
  - Inference: Proton itself does not depend on them as far as found.

### 7. Epic Games Launcher on Linux

- **Official Linux client (Preview).** Launched 2026-10-14 together with the EAC Linux v2 post [secondary: GamingOnLinux](https://www.gamingonlinux.com/2026/10/epic-games-launcher-preview-arrives-native-linux-support-fortnite-for-linux-is-coming-and-upgraded-easy-anti-cheat/); Epic's post is [store.epicgames.com/news/epic-games-launcher-preview](https://store.epicgames.com/news/epic-games-launcher-preview), which returned 403 to automated fetch. Epic's quoted statement: Fortnite comes to Linux via the launcher once EAC v2 works with a "critical mass" of distro maintainers.
- **How Windows games run.** GamingOnLinux observed the launcher downloading a one-time compatibility runtime, **GE-Proton**, into `~/.local/share/com.epicgames.eglv2/compat/runtime/` [secondary]. A community Arch package confirms the launcher keeps its own Proton runtime there and that games are launched through its `proton` script [secondary: egl-arch](https://github.com/Adiker/egl-arch). Whether EGL sets `PROTON_EAC_RUNTIME` or ships the EAC Proton runtime is **unknown**.
- **Supported distros and packaging.**
  - The FAQ (as quoted) says: Ubuntu 22.04 LTS+, Fedora 43+, Debian 12+; .deb for Ubuntu/Debian; AppImage for Fedora. Other distros are untested.
  - v0.120.0 (around 2026-11-20) restored the AppImage after a brief .deb-only period [secondary: GamingOnLinux 2026-11-20](https://www.gamingonlinux.com/2026/11/epic-games-launcher-preview-now-supported-across-fedora-ubuntu-and-debian/).
  - Epic's communications director said Epic aims to support Fedora, SteamOS, CachyOS, Omarchy and more [secondary: GamingOnLinux 2026-11-06](https://www.gamingonlinux.com/2026/11/epic-games-comments-on-planned-linux-distribution-support/).
  - Epic help page (primary, blocked to fetch): [system requirements](https://www.epicgames.com/help/c-32735058/c-36403860/a11320878?lang=en-US).
- **Third-party clients still matter:**
  - Heroic 2.22.4 stable (2026-10-15), 3.0.0-beta.1 (2026-11-24);
  - Legendary 0.21.1 (2026-09-08), active again after a 2023–2026 gap;
  - Lutris 0.5.23 (2026-11-26);
  - umu-launcher 1.4.4 (2026-07-25).

  Sources: GitHub releases for [Heroic](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/releases), [Legendary](https://github.com/derrod/legendary/releases), [Lutris](https://github.com/lutris/lutris/releases), [umu](https://github.com/Open-Wine-Components/umu-launcher/releases).
- **Distro activity around EAC v2 [secondary]:**
  - CachyOS's November 2026 release ships an opt-in `linux-cachyos-eac` kernel with its own boot entry. DKMS modules do not work with it, so NVIDIA, ZFS and r8125 come as prebuilt signed packages ([GamingOnLinux](https://www.gamingonlinux.com/2026/11/cachyos-november-2026-release-brings-support-for-easy-anti-cheat-linux-v2/)).
  - Bazzite added `ujust check-anticheat`, a readiness checker for all eight EAC v2 requirements ([96-bazzite-anticheat.just](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)).
  - Fedora's project leader expects Fedora users to be "some kernel commandline settings away", given in-tree drivers. An RPM Fusion packager declined to provide pre-signed NVIDIA modules ([Fedora Discussion thread](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992)).

### 8. Where anti-cheat vendor cooperation is technically necessary

Each item lists the work that only the vendor or publisher can do, and why OS engineering cannot substitute for it.

1. **Per-title enablement on Linux/Wine.**
   - EAC: activate the Linux client module (EOS ≥ 1.14), or for legacy EAC ship `easyanticheat_x64.so`.
   - BattlEye: per-title configuration.
   - Without it, Proton titles fail anti-cheat checks or can't join protected servers. Bypassing this would be circumvention.
   - `publisher_authorization`. Sources: [Steamworks](https://partner.steamgames.com/doc/steamhardware/proton?l=english), [EOS](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces).
2. **Bridge binaries in the Wine process.**
   - The EAC and BattlEye Proton runtimes and native Linux modules are vendor code loaded through `PROTON_*_RUNTIME`.
   - Keeping them compatible with each Proton/Wine release and allowing them outside Steam needs vendor (and Valve) involvement. Today Heroic relies on third-party Lutris-hosted copies.
   - `technical_incompatibility` + `publisher_authorization`.
3. **Any kernel-level protection.**
   - Windows drivers cannot run in Wine's user-mode `winedevice`, and their callbacks are stubs.
   - Equivalent protection on Linux requires vendor-written privileged components: a systemd service plus eBPF LSM programs (the EAC v2 model).
   - Applies to RICOCHET, Javelin, Vanguard, FACEIT and BattlEye's kernel layer. `technical_incompatibility`.
4. **Accepting Linux boot-integrity evidence.**
   - RICOCHET, Javelin and EAC enterprise checks test *Windows* Secure Boot, TPM and HVCI.
   - Wine reports no TPM and no Secure Boot information, and must not fake them (§5).
   - The vendor must add a Linux-aware verifier: TPM quote, Linux event-log replay, and a key allow-list. `publisher_authorization` (with `technical_incompatibility`).
5. **Trust anchors.** TGOS's Secure Boot `db` key, shim vendor certificate and module-signing key must be on Epic's well-known list, and on any equivalent list from other vendors. Epic maintains the list and plans to open-source it. `publisher_authorization`. Source: [anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2).
6. **The Wine process model.**
   - The vendor's memory-protection policy must treat `wineserver` as part of the protected game, since it needs `process_vm_*`, ptrace or `/proc/pid/mem` access and every Wine process names it as permitted tracer.
   - It must also cover Wine helper processes in the same prefix, while still blocking other Windows programs in that prefix that ask wineserver to read the game.
   - Doing this safely needs vendor + Valve/CodeWeavers co-design. `technical_incompatibility` / `platform_security_deficiency`.
7. **IPC across container boundaries.**
   - The vendor must specify how the in-game module (inside pressure-vessel, Flatpak or Snap) talks to the host service.
   - Valve (pressure-vessel sharing), Flathub (`--system-talk-name`) and Canonical (snap interface) must permit it. `publisher_authorization`.
8. **Launcher and store integration.**
   - Steam: runtime provisioning; Steam Deck/SteamOS support (Epic: Deck "does not support the required features" today).
   - Epic Games Launcher: the EAC v2 service install prompt and the GE-Proton runtime.
   - Other stores. `publisher_authorization`.
9. **Server-side acceptance.**
   - Publishers decide whether Linux clients may join matchmaking, and can revoke this (Apex, 2024).
   - Activision already separates non-compliant PCs into restricted pools in BO7.
   - `publisher_authorization`.
10. **Platform scope.** EAC's client does not support Linux ARM64 or VMs. Only the vendor can port. `technical_incompatibility`.

---

## Requirements discovered

Default status columns: **F** = Fedora (Workstation 43/44), **B** = Bazzite (2026-12-01 main branch), **U** = Ubuntu (24.04 LTS+). "nv" = not verified in this session.

| ID | Requirement | Required by (URL) | Category | Windows mechanism | Linux equivalent | Default status F / B / U | How to verify independently |
|---|---|---|---|---|---|---|---|
| R7-01 | Per-title EAC Wine/Proton enablement: Linux client module activated (EOS SDK ≥1.14) or `easyanticheat_x64.so` shipped next to `EasyAntiCheat_x64.dll` (legacy) | [EOS](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces); [Steamworks](https://partner.steamgames.com/doc/steamhardware/proton?l=english) | publisher_authorization | EAC Windows client module + EAC service/kernel driver | EAC Linux client module loaded in the Wine process via the Proton EAC runtime | Per game; identical on F/B/U | Check the game depot for `easyanticheat_x64.so`; EAC loader log at `~/.cache/com.epicgames.easyanticheat/<ProductId>/<DeploymentId>/loader.log`; `PROTON_LOG=1` output |
| R7-02 | Per-title BattlEye Proton configuration | [Steamworks](https://partner.steamgames.com/doc/steamhardware/proton?l=english) | publisher_authorization | BEService + BEDaisy.sys kernel driver ([BE FAQ](https://www.battleye.com/support/faq/)) | Proton BattlEye Runtime (Wine builtins in `v1/lib{,64}/wine`) | Per game; identical on F/B/U | Launch with and without `PROTON_BATTLEYE_RUNTIME`; per-title status trackers [secondary] |
| R7-03 | Anti-cheat bridge runtime on Wine's DLL path (`PROTON_EAC_RUNTIME`→`v2/lib32,lib64`; `PROTON_BATTLEYE_RUNTIME`→`v1/lib/wine,lib64/wine`) | [ValveSoftware/wine loader.c](https://github.com/ValveSoftware/wine/blob/957ac7cfa4f533fe995b3cccdddf9646b25f16f0/dlls/ntdll/unix/loader.c) | technical_incompatibility (bridged by vendor binary) | n/a (native Windows DLLs + driver) | Vendor runtime directories visible inside the container (Steam library paths are shared) | Steam provisions it on all three [secondary]; Heroic uses Lutris copies; umu: none; EGL: unknown | `tr '\0' '\n' < /proc/<pid>/environ \| grep PROTON_`; list the runtime directories |
| R7-04 | No Windows kernel-mode anti-cheat under Wine; kernel-level protection must be Linux-native (service + eBPF LSM) | [Steamworks](https://partner.steamgames.com/doc/steamhardware/proton?l=english); [Wine ntoskrnl.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntoskrnl.exe/ntoskrnl.c); [anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | technical_incompatibility | Kernel driver using ObRegisterCallbacks, Ps*Notify, MmCopyVirtualMemory | Vendor eBPF LSM programs + privileged systemd service (EAC v2) | Not distro-dependent | Read the Wine source; `WINEDEBUG=+ntoskrnl` shows FIXME stubs when a driver loads |
| R7-05 | Windows-specific boot-integrity evidence (Secure Boot + TPM 2.0 as Windows sees them; HVCI) | [Activision](https://support.activision.com/content/atvi/support/web/en_au/articles/trusted-platform-module-and-secure-boot.html); [EA](https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information); [EOS](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces) | publisher_authorization (+technical_incompatibility) | UEFI SecureBoot variable, TBS/TPM, WBCL, CI/HVCI flags, Win32_Tpm/Win32_DeviceGuard | Shim/systemd-boot Secure Boot, TPM event log + quote, lockdown/module-sig, verified by the *vendor's* Linux agent | Fails under Wine on all three: no TPM via TBS, no Secure Boot information class, firmware variables unsupported | A mingw test program under Wine calling `Tbsi_Context_Create`, `NtQuerySystemInformation(145)`, `GetFirmwareEnvironmentVariableW(L"SecureBoot",…)`; compare with Wine source |
| R7-06 | Channel between the host anti-cheat service and the game inside its container | [anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) (systemd service); [pressure-vessel docs](https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/shared-paths.md) | technical_incompatibility (integration) + publisher_authorization (Valve/Flathub/Canonical) | Service ↔ driver ↔ game on one OS | System D-Bus (exposed in pressure-vessel), shared PID/IPC/network namespaces, `/tmp` or abstract sockets; `/run` private | F: RPM Fusion Steam (native) or Flathub (system bus limited to UDisks2/UPower). B: native Steam RPM ([script](https://github.com/ublue-os/bazzite/blob/main/build_files/bazzite/08-install-steam-lutris.sh)). U: deb or strict snap ([snapcraft.yaml](https://github.com/canonical/steam-snap/blob/main/snap/snapcraft.yaml)) | `PRESSURE_VESSEL_SHELL=instead %command%`, then `busctl --system list` and `readlink /proc/self/ns/{pid,net,ipc}` against the host; `flatpak info --show-permissions com.valvesoftware.Steam`; `snap connections steam` |
| R7-07 | Unprivileged user namespaces available to bubblewrap/pressure-vessel (no setuid fallback) | [bubblewrap README](https://github.com/containers/bubblewrap/blob/main/README.md); [bwrap.xml](https://github.com/containers/bubblewrap/blob/main/bwrap.xml) | technical_incompatibility (hardening conflict) | n/a | `user_namespaces`, plus a per-profile AppArmor allowance on Ubuntu | F: nv (no restriction known). B: nv. U: restricted by AppArmor since 23.10/24.04, profiles required ([Canonical](https://discourse.ubuntu.com/t/understanding-apparmor-user-namespace-restriction/58007)) | `unshare --user --map-root-user true`; `sysctl kernel.apparmor_restrict_unprivileged_userns` |
| R7-08 | Reconcile wineserver's cross-process memory/ptrace access with anti-cheat memory protection | [server/ptrace.c](https://github.com/wine-mirror/wine/blob/wine-11.23/server/ptrace.c); [ntdll unix/server.c](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/server.c); EAC v2 req. 8 ([anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | platform_security_deficiency + publisher_authorization | Handle-right stripping via ObRegisterCallbacks | eBPF LSM hooks (ptrace access, process_vm), Yama `ptrace_scope`; wineserver treated as trusted by the vendor policy | All Wine/Proton builds call `PR_SET_PTRACER(wineserver)`; distro Yama defaults nv | `sysctl kernel.yama.ptrace_scope`; `strace -f -e process_vm_readv,ptrace -p $(pgrep wineserver)` |
| R7-09 | Keep Wine identity truthful and detectable (`wine_get_version`, info class 1000) | [ntdll.spec](https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/ntdll.spec); project no-circumvention rule | publisher_authorization (vendor decides its Linux policy from truthful data) | n/a | Wine exports reveal Wine and host kernel version | Present in every Wine/Proton build | `GetProcAddress(GetModuleHandle("ntdll"),"wine_get_version")` in a test exe |
| R7-10 | No fabricated Windows security state (CI/HVCI/Secure Boot/TPM/DeviceGuard) | MS semantics ([NtQSI](https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation)); project rule | publisher_authorization (only vendor-accepted evidence counts) | CI options, Secure Boot class, TBS, WMI | Report unsupported/absent; provide Linux-native evidence instead | Wine already hard-codes CI "enabled" and "no debugger" (compatibility stubs) on all three | Read `system.c`; audit TGOS Wine/Proton patches for changes to these classes |
| R7-11 | NTSYNC available (NT sync semantics; performance/correctness) | [Wine 11.0](https://github.com/wine-mirror/wine/blob/wine-11.0/ANNOUNCE.md); [Proton README](https://github.com/ValveSoftware/Proton/blob/proton_11.0/README.md) | technical_incompatibility | NT kernel dispatcher objects | `/dev/ntsync` (`CONFIG_NTSYNC`, ≥6.14), in-tree and signed | F44: autoloaded for Wine/RPM Fusion Steam users ([Fedora change](https://fedoraproject.org/wiki/Changes/NTSYNC-Contained)). B: `ntsync-autoload` installed. U: nv | `ls -l /dev/ntsync`; `lsmod \| grep ntsync`; Proton log |
| R7-12 | GPU/Vulkan baseline for current D3D12 titles: Vulkan 1.3 + descriptor indexing; FL 12_2 on RDNA2+/Turing+; RADV 26.1+ and NVIDIA 595+ recommended; NVIDIA 595.84+ for DXVK descriptor heap | [vkd3d-proton README](https://github.com/HansKristian-Work/vkd3d-proton/blob/master/README.md); [DXVK 3.0](https://github.com/doitsujin/dxvk/releases/tag/v3.0) | technical_incompatibility | D3D12 runtime / Agility SDK (619) | VKD3D-Proton 3.1 / DXVK 3.2 on Mesa/NVIDIA Vulkan | F: current Mesa; NVIDIA via RPM Fusion akmods (MOK-signed). B: NVIDIA image variants built from prebuilt `akmods-nvidia-open` RPMs ([Containerfile](https://github.com/ublue-os/bazzite/blob/main/Containerfile), [akmods script](https://github.com/ublue-os/bazzite/blob/main/build_files/bazzite/03-install-kernel-akmods.sh)). U: nv | `vulkaninfo --summary`; `VKD3D_DEBUG`/DXVK HUD `api`; `modinfo -F signer nvidia` |
| R7-13 | Out-of-tree GPU modules signed with a well-known key in the anti-cheat boot entry (where Proton's GPU stack meets EAC v2 req. 1) | [anchor](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2); [Fedora Discussion](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992) | platform_security_deficiency + publisher_authorization | WHQL/Microsoft-signed drivers | Distro-built, distro-key-signed modules (no local MOK) | F: RPM Fusion NVIDIA is MOK-signed locally, and a packager declined to presign. B: prebuilt akmods from `ghcr.io/ublue-os/akmods*` images ([Containerfile](https://github.com/ublue-os/bazzite/blob/main/Containerfile)); a "Universal Blue" key is on Epic's list, but which key signs these modules is nv. U: nv | `modinfo -F signer <mod>`; bit 13 of `/proc/sys/kernel/tainted`; `mokutil --list-enrolled` |
| R7-14 | EAC client platform scope: no Linux ARM64, no VMs | [EOS](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces) | technical_incompatibility / publisher_authorization | n/a | n/a (needs a vendor port) | Not distro-dependent | EOS docs |
| R7-15 | Accept lockdown-integrity side effects in the anti-cheat boot entry (no ioperm/iopl, MSR writes, hibernation, debugfs, `bpf_probe_write_user`, …) | [security.h](https://github.com/torvalds/linux/blob/master/include/linux/security.h); EAC v2 req. 6 | platform_security_deficiency (trade-off) | Kernel CI/HVCI restrictions | Lockdown integrity mode | F: lockdown auto-on with Secure Boot per [Fedora Discussion](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992) [secondary]. B/U: nv (other R-topics) | `cat /sys/kernel/security/lockdown`; try `rdmsr`/hibernate in the anti-cheat entry |
| R7-16 | Authorized distribution of anti-cheat runtimes outside Steam | [Lutris runtimes API](https://lutris.net/api/runtimes); [Heroic runtimes.ts](https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/blob/main/src/backend/wine/runtimes/runtimes.ts) | publisher_authorization | n/a | Vendor-provided runtime packages | n/a | Compare runtime versions against the Steam tool |
| R7-17 | Publisher must keep allowing Linux clients server-side | [secondary: EA statement quoted by GamingOnLinux](https://www.gamingonlinux.com/2024/10/ea-respawn-now-block-apex-legends-from-running-on-linux-and-steam-deck/) | publisher_authorization | n/a | Attestation evidence that distinguishes genuine clients | n/a | Per-title status tracking |
| R7-18 | Store client availability on TGOS (EGL Preview: native client, GE-Proton for Windows games) | [secondary: GamingOnLinux 2026-11-20](https://www.gamingonlinux.com/2026/11/epic-games-launcher-preview-now-supported-across-fedora-ubuntu-and-debian/) | publisher_authorization | Windows EGL + EAC service | EGL Linux client + Proton runtime + (future) EAC v2 service | F 43+: AppImage (supported). B: not on the official list (Fedora-based; AppImage likely works, nv). U 22.04+: .deb/AppImage (supported) | Install the AppImage; inspect `~/.local/share/com.epicgames.eglv2/compat/runtime/` |

---

## Engineering implications for TGOS

1. **Use Linux-native anti-cheat paths only.** Do not patch Wine to report Windows Secure Boot, HVCI, CI or TPM state. Do not emulate kernel-driver callbacks. Do not hide Wine. Treat Wine's existing hard-coded CI/debugger values as compatibility stubs. Audit any TGOS Wine/Proton patches so none touch information classes 103, 143, 145, 149, 165 or 202, or TBS/WMI security namespaces, for anti-cheat purposes. Optionally raise upstream whether those stubs should become "unsupported" in a strict mode. Upstream must decide; it may affect app compatibility.
2. **Make the Linux evidence first-class.** The eight EAC v2 requirements are covered by other R-topics. From the Wine/Proton side:
   - Ensure the anti-cheat boot entry keeps the whole Proton stack working: signed GPU modules, `ntsync`, user namespaces, Vulkan drivers new enough for VKD3D-Proton 3.x.
   - Do not expose `/dev/tpmrm0` to Windows code through TBS.
   - If a TBS broker is ever considered, make it read-only, mediated, off by default and upstream-coordinated, because of the EK identifier and PCR-extend risks.
3. **Ship native Steam in the default image (as Bazzite does), not Flatpak or Snap.** This keeps pressure-vessel's default sharing (host PID/IPC/network namespaces; system D-Bus) intact, so whatever IPC Epic chooses is most likely to work. If a Flatpak option is offered, plan for a Flathub manifest change (`--system-talk-name=<EAC bus name>`) once Epic documents the interface.
4. **Do not globally disable unprivileged user namespaces.** If TGOS adopts Ubuntu-style restrictions, explicitly allow bwrap, pressure-vessel and Flatpak.
5. **Get ahead of the wineserver issue (§8 item 6).** Raise it with Epic and Valve early. TGOS can contribute test cases:
   - a protected game plus a second Windows process in the same prefix calling `ReadProcessMemory`;
   - Steam overlay and MangoHud;
   - OBS Vulkan capture layers.

   This tells Epic what its eBPF policy must allow and deny. Bazzite preinstalls MangoHud, vkBasalt and the OBS vkcapture hook libraries, which inject into game processes ([script](https://github.com/ublue-os/bazzite/blob/main/build_files/bazzite/08-install-steam-lutris.sh)). Whether EAC v2 tolerates them is unknown.
6. **Kernel and module packaging.** Ship `ntsync` autoload (in-tree, signed) as Fedora 44 and Bazzite do. Ship NVIDIA modules prebuilt and signed with the TGOS key in the anti-cheat entry; DKMS and local MOK keys break EAC v2 (cf. CachyOS's approach [secondary]). Get the TGOS key onto Epic's well-known list (vendor cooperation item 5).
7. **Track the Proton and runtime transitions.**
   - Proton 11 means SLR 4.0 (Debian 13), so host Vulkan drivers must satisfy newer runtimes.
   - Keep Mesa ≥ 26.1 and NVIDIA ≥ 595.84 (620.70.06+ for DXVK Reflex pacing).
   - Prefer gamescope for HDR in the supported configuration. Wine-Wayland HDR exists only in GE-Proton, and upstream Wine calls its Wayland driver experimental.
8. **Launcher support.**
   - Support the EGL Preview AppImage on TGOS. Fedora-based distros are told to use the AppImage. Keep Heroic/umu available.
   - Expect the EAC v2 systemd service to be installed by a host-side prompt, since pressure-vessel forbids setuid escalation. On an image-based OS, verify the install target is writable (`/etc/systemd/system`, `/var`).
9. **Gaming tools and lockdown.** Document which tools stop working under lockdown integrity in the anti-cheat entry: MSR/undervolt utilities, `ioperm`-based tools, hibernation, debugfs-based GPU tools. Keep a second, user-controlled boot entry as Epic's FAQ allows.
10. **Verification harness.** Build a Wine-side test executable and a host-side script, combining Bazzite's checker logic with the pressure-vessel namespace checks in R7-06. Run them in CI against each Proton/Wine update to catch regressions in the truthful-reporting policy and container sharing.

## Risks and unknowns

- **EAC v2 for Proton titles is not confirmed.** Epic has published no IPC design, no packaging format for the service, and no Flatpak/Snap support statement. EOS developer docs do not yet mention v2 (checked 2026-12-01).
- **wineserver vs eBPF memory protection.** Unknown how Epic will handle it. A naive policy either breaks Wine or leaves a same-prefix read path open (inference).
- **Runtime contents and IDs unverified.** I did not inspect the EAC/BattlEye Proton runtime file contents or load order (binary download avoided). The Steam app IDs of these runtime tools are unverified because the web-search budget was exhausted.
- **Third-party runtime redistribution** (Lutris-hosted copies from 2024) may be stale or unauthorized. Status unknown.
- **EGL Linux details are secondary.** They come from GamingOnLinux quoting Epic's FAQ; Epic's store and help pages returned HTTP 403 to automated fetches. Unknown whether EGL will install the EAC v2 service or set the EAC Proton runtime for Epic-store Windows games, and whether Fortnite will be native or Proton.
- **Steam Deck / SteamOS.** Epic says the Deck lacks the required features. Bazzite's checker refuses Valve hardware because of Secure Boot firmware limits. The timeline depends on Valve.
- **Kernel-only anti-cheats** (RICOCHET, Javelin, Vanguard) have announced no Linux path. Their Windows-only attestation (e.g. Activision's Windows-only wizard) cannot legitimately be satisfied through Wine.
- **Wine is adding ntoskrnl functionality.** This may lead some driver-based protections to "load" under Wine and report misleading success. TGOS should not ship anything that encourages this for anti-cheat drivers.
- **Fetch provenance.** steam-runtime-tools docs were read via a GitHub mirror because SteamOS GitLab is bot-protected. Spot-check against the official GitLab paths cited.
- **Moving targets.** Proton 11.0-x, Wine 11.x, DXVK 3.x and VKD3D-Proton 3.2 development ("a ton of important changes" planned) all change quickly. Re-verify versions before freezing a TGOS release.

## Sources

All accessed 2026-12-01.

**Epic / EAC**
- https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2: Epic's EAC Linux v2 announcement (anchor; read from the pre-fetched copy).
- https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces: EOS Anti-Cheat docs (Wine/Proton use the Linux module; SDK ≥1.14; Windows Secure Boot/TPM/HVCI requirements; no VMs or Linux ARM64).
- https://dev.epicgames.com/docs/game-services/anti-cheat/using-anti-cheat: EOS client-module setup, Linux log paths, Wine/Proton-without-module error cause.
- https://store.epicgames.com/news/epic-games-launcher-preview: Epic's launcher preview post (primary; HTTP 403 to automated fetch).
- https://www.epicgames.com/help/c-32735058/c-36403860/a11320878?lang=en-US: Epic help, launcher preview requirements (primary; HTTP 403 to automated fetch).

**Valve: Steamworks, Proton, Steam Runtime**
- https://partner.steamgames.com/doc/steamhardware/proton?l=english: Valve's Proton anti-cheat guidance (EAC enablement steps, BattlEye per-title setup, kernel AC unsupported).
- https://github.com/ValveSoftware/wine/blob/957ac7cfa4f533fe995b3cccdddf9646b25f16f0/dlls/ntdll/unix/loader.c: Proton Wine `set_dll_path()` with the EAC/BattlEye runtime paths.
- https://github.com/ValveSoftware/wine/blob/957ac7cfa4f533fe995b3cccdddf9646b25f16f0/dlls/ntdll/unix/env.c: Proton Wine locale hack for EAC launchers.
- https://github.com/ValveSoftware/Proton/blob/proton_11.0/README.md: Proton 11 runtime options (NTSYNC default, esync obsolete).
- https://github.com/ValveSoftware/Proton/blob/proton_11.0/proton: Proton 11 launcher script (no anti-cheat logic).
- https://github.com/ValveSoftware/Proton/blob/proton_11.0/toolmanifest_x86_64.vdf: Proton 11 requires app 4183110.
- https://github.com/ValveSoftware/Proton/blob/proton_11.0/toolmanifest_arm64.vdf: Proton 11 arm64 requires app 4185400.
- https://github.com/ValveSoftware/Proton/blob/proton_10.0/toolmanifest_runtime.vdf: Proton 10 requires 1628350 (sniper).
- https://github.com/ValveSoftware/Proton/releases: Proton release dates (11.0-beta1 through 11.0-3).
- https://github.com/ValveSoftware/Proton/wiki/Changelog: Proton 11 changelog and Experimental notes.
- https://github.com/ValveSoftware/steam-runtime/blob/master/README.md: which Steam Runtime runs which Proton.
- https://github.com/ValveSoftware/steam-runtime/blob/master/doc/goals.md: steamrt4 is Debian 13-based and used for Proton 11+.
- https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/pressure-vessel.md: pressure-vessel design; IPC namespace and `/dev/shm` sharing; D-Bus assumptions (read via mirror https://github.com/aphrody-labs/steam-runtime-tools at e8724b3).
- https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/shared-paths.md: always-shared and never-shared paths; `/run` private except sockets (read via mirror).
- https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.1.md: `--share-pid` default; D-Bus bus exposure; `PRESSURE_VESSEL_SHELL` (read via mirror).
- https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/pressure-vessel/wrap.c: bwrap arguments; only optional `--unshare-pid` (read via mirror).
- https://gitlab.steamos.cloud/steamrt/steam-runtime-tools/-/blob/main/docs/steam-compat-tool-interface.md: `STEAM_COMPAT_*` variables and tool layering (read via mirror).

**Wine source (wine-mirror, tag wine-11.23 unless stated)**
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/system.c: NtQuerySystemInformation handling (CI stub, debugger, fake modules, SMBIOS, class 1000).
- https://github.com/wine-mirror/wine/blob/wine-11.23/include/winternl.h: info-class numbers (143, 145, 165, 202, …).
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/tbs/tbs.c: TBS stubs returning TBS_E_TPM_NOT_FOUND.
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/tbs/tbs.spec: unimplemented TBS exports.
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/kernel32/process.c: firmware-variable stubs, `GetFirmwareType`.
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/kernelbase/process.c: `IsEnclaveTypeSupported` returns FALSE.
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/wbemprox/builtin.c: WMI namespaces and classes implemented by Wine.
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntoskrnl.exe/ntoskrnl.c: ntoskrnl stubs (ObRegisterCallbacks, notify routines, MmCopyVirtualMemory).
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntoskrnl.exe/ntoskrnl.exe.spec: export table (725 stubs).
- https://github.com/wine-mirror/wine/blob/wine-11.23/programs/winedevice/device.c: user-mode driver host service.
- https://github.com/wine-mirror/wine/blob/wine-11.23/server/ptrace.c: wineserver cross-process memory access (`process_vm_*`, ptrace, `/proc/pid/mem`).
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/unix/server.c: `prctl(PR_SET_PTRACER, server_pid)`.
- https://github.com/wine-mirror/wine/blob/wine-11.23/dlls/ntdll/ntdll.spec: `wine_get_version` and related exports.
- https://github.com/wine-mirror/wine/blob/wine-11.23/loader/wine.inf.in: default registry (no SecureBoot/DeviceGuard keys).
- https://github.com/wine-mirror/wine/blob/wine-11.0/ANNOUNCE.md: Wine 11.0 release notes (NTSYNC, WoW64, Wayland).
- https://github.com/wine-mirror/wine/blob/wine-11.5/ANNOUNCE.md, https://github.com/wine-mirror/wine/blob/wine-11.17/ANNOUNCE.md, https://github.com/wine-mirror/wine/blob/wine-11.18/ANNOUNCE.md, https://github.com/wine-mirror/wine/blob/wine-11.23/ANNOUNCE.md: Wine development release notes (Syscall User Dispatch, ntoskrnl additions, 11.23 status).

**Graphics stack**
- https://github.com/doitsujin/dxvk/releases: DXVK 3.0–3.2 release notes.
- https://github.com/doitsujin/dxvk/blob/master/README.md: DXVK API coverage.
- https://github.com/HansKristian-Work/vkd3d-proton/releases: VKD3D-Proton release notes (2.5–3.1 feature history).
- https://github.com/HansKristian-Work/vkd3d-proton/blob/master/README.md: VKD3D-Proton driver requirements.
- https://github.com/GloriousEggroll/proton-ge-custom/blob/master/proton: GE-Proton launcher (Wayland/HDR options).
- https://github.com/GloriousEggroll/proton-ge-custom/releases: GE-Proton 11-14 to 11-16 notes.

**Kernel**
- https://docs.kernel.org/userspace-api/ntsync.html: NTSYNC driver documentation.
- https://github.com/torvalds/linux/blob/master/drivers/misc/Kconfig: `CONFIG_NTSYNC` definition.
- https://github.com/torvalds/linux/blob/master/include/linux/security.h: lockdown reasons, integrity vs confidentiality (master at 693c2e04e3f1).

**Sandboxing and packaging**
- https://github.com/containers/bubblewrap/blob/main/bwrap.xml: bwrap namespace defaults.
- https://github.com/containers/bubblewrap/blob/main/README.md: NO_NEW_PRIVS; setuid mode removed.
- https://github.com/flathub/com.valvesoftware.Steam/blob/master/com.valvesoftware.Steam.yml: Flatpak Steam permissions.
- https://github.com/canonical/steam-snap/blob/main/snap/snapcraft.yaml: Steam snap strict confinement and plugs.
- https://snapcraft.io/steam: Steam snap store page (publisher Canonical).
- https://discourse.ubuntu.com/t/understanding-apparmor-user-namespace-restriction/58007: Canonical on the AppArmor userns restriction.

**Distros**
- https://fedoraproject.org/wiki/Changes/NTSYNC-Contained: Fedora 44 NTSYNC autoload change.
- https://github.com/ublue-os/bazzite/blob/main/build_files/bazzite/08-install-steam-lutris.sh: Bazzite installs native Steam/Lutris, umu, ntsync-autoload, MangoHud/vkBasalt/OBS hooks.
- https://github.com/ublue-os/bazzite/blob/main/build_files/bazzite/03-install-kernel-akmods.sh: Bazzite prebuilt kernel modules.
- https://github.com/ublue-os/bazzite/blob/main/Containerfile: Bazzite image build (kernel flavour, akmods and NVIDIA akmods images; main at 23b7dcc, 2026-12-01).
- https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just: Bazzite EAC v2 readiness checker.
- https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992: Fedora community/maintainer thread on EAC v2 readiness (secondary/maintainers).

**Third-party launchers**
- https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/blob/main/src/backend/launcher.ts: Heroic sets `PROTON_EAC_RUNTIME`/`PROTON_BATTLEYE_RUNTIME`.
- https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/blob/main/src/backend/wine/runtimes/runtimes.ts: Heroic downloads runtimes from the Lutris API.
- https://lutris.net/api/runtimes: Lutris runtime list (`eac_runtime`, `battleye_runtime`, umu, GE-Proton).
- https://github.com/Open-Wine-Components/umu-launcher: umu-launcher (README, `umu_runtime.py` app-ID mapping).
- https://github.com/derrod/legendary/releases, https://github.com/Heroic-Games-Launcher/HeroicGamesLauncher/releases, https://github.com/lutris/lutris/releases, https://github.com/Open-Wine-Components/umu-launcher/releases: launcher release dates.

**Microsoft Learn**
- https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation: CI option semantics.
- https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfirmwareenvironmentvariablew: UEFI variable API; ERROR_INVALID_FUNCTION on legacy BIOS.
- https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_context_create: TBS context API.
- https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log: WBCL / TCG log retrieval.
- https://learn.microsoft.com/en-us/windows/win32/secprov/win32-tpm: Win32_Tpm WMI class (namespace root\CIMV2\Security\MicrosoftTpm).
- https://learn.microsoft.com/en-us/windows/security/hardware-security/enable-virtualization-based-protection-of-code-integrity: Win32_DeviceGuard / HVCI status.
- https://learn.microsoft.com/en-us/windows/security/hardware-security/how-hardware-based-root-of-trust-helps-protect-windows: System Guard overview (Secure Launch, attestation).
- https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-obregistercallbacks: ObRegisterCallbacks semantics.
- https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt: Kernel DMA Protection uses the IOMMU.

**Other anti-cheat vendors and publishers**
- https://www.battleye.com/support/faq/: BattlEye Windows driver/service, kernel debugging and test-signing refusal.
- https://support.activision.com/content/atvi/support/web/en_au/articles/trusted-platform-module-and-secure-boot.html: Call of Duty TPM 2.0 + Secure Boot requirements; Windows-only attestation wizard.
- https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information: Battlefield 6 Secure Boot requirement (Javelin).
- https://forums.ea.com/blog/apex-legends-game-info-hub-en/dev-team-update-linux--anti-cheat/9468053: EA Apex Linux block post (primary; did not render to non-JS fetch).

**Secondary coverage**
- https://www.gamingonlinux.com/2024/10/ea-respawn-now-block-apex-legends-from-running-on-linux-and-steam-deck/: Apex Linux block, quoting EA's full statement.
- https://www.gamingonlinux.com/2026/10/epic-games-launcher-preview-arrives-native-linux-support-fortnite-for-linux-is-coming-and-upgraded-easy-anti-cheat/: EGL Linux preview; GE-Proton runtime observation.
- https://www.gamingonlinux.com/2026/11/epic-games-comments-on-planned-linux-distribution-support/: Epic communications on distro packaging plans.
- https://www.gamingonlinux.com/2026/11/epic-games-launcher-preview-now-supported-across-fedora-ubuntu-and-debian/: EGL v0.120.0 FAQ quote (distros, packaging).
- https://www.gamingonlinux.com/2026/11/cachyos-november-2026-release-brings-support-for-easy-anti-cheat-linux-v2/: CachyOS EAC v2 kernel.
- https://www.gamingonlinux.com/anticheat/: anti-cheat compatibility tracker (290 titles).
- https://www.gamingonlinux.com/2021/11/supporting-linux-proton-and-the-steam-deck-with-battleye-is-just-an-email-away/page=2: BattlEye Proton opt-in (2021).
- https://www.gamingonlinux.com/2025/11/valve-put-up-a-new-steam-linux-runtime-4-0-with-a-move-towards-64-bit/: SLR 4.0 announcement coverage.
- https://www.pcgamer.com/games/battle-royale/fortnite-is-coming-to-linux-once-epic-improves-easy-anti-cheat/: Fortnite Linux plans.
- https://github.com/Adiker/egl-arch: community packaging of EGL describing its Proton runtime handling.
