# TGOS 0.1.4 tried by hand (2026-12-08, VIRTUAL, DEVELOPMENT.md E-051)

The delivered installer ISO (SHA-256 `a7fd4d2ee03256b3c06811c7b1a0fcb54343bdcaa56a7766bdf1b94a55f0f795`) was installed and used like a person would do it:
only mouse and keyboard, sent to the virtual screen of a lab VM with `lab/vm-display.py`. The input was automated ([what that means](../../../../docs/overview.md#method)), with no human tester.
VM `tgos-try`: empty 64 GB disk, 6 GB memory, 4 CPUs, OVMF with Secure Boot on and only Microsoft's keys, virtual TPM, emulated VT-d, no GPU.
The account and its password exist only in this VM. In the pictures with Steam's sign-in window the QR code is covered.

## What was done

| Picture | Step | Result |
|---|---|---|
| [01](01-iso-boot-menu.png) | Start from the ISO with Secure Boot on | The ISO's boot menu, "Install TGOS 45" |
| [02](02-installer-overview.png)-[04](04-installer-ready.png) | Anaconda: disk, user account, overview | Works. **There is no screen for language, keyboard or time zone** (finding 1) |
| [05](05-installer-progress-stands-still.png), [06](06-installer-finished.png) | Installation | 10 min 25 s. The progress bar stands at about 10 % for 10 minutes (finding 8) |
| [07](07-mokmanager.png) | "Reboot System" | MokManager, with "Continue boot" preselected |
| [08](08-first-start-menu-with-general-entry.png), [09](09-key-missing-bad-shim-signature.png) | VM switched off at the blue screen, started again | MokManager does not come back: it deletes the request as soon as it has read it. GRUB shows the menu, **with the General entry on this very first start**, then refuses the kernel: "bad shim signature" (finding 6) |
| [10](10-firmware-secure-boot-off.png)-[12](12-dashboard-secure-boot-off-not-met.png) | The way out from the guide: Secure Boot off in the firmware (reached through the boot menu's "UEFI Firmware Settings"), start, login, dashboard | Works. The dashboard says NOT MET and names SB-1, SB-2, K-1 and MB-2 |
| [13](13-ujust-enroll-secure-boot-key.png), [14](14-mokmanager-key-enrolled.png) | `ujust enroll-secure-boot-key`, restart, "Enroll MOK", password `universalblue` | Works. The blue screen also comes with Secure Boot off and waits without a time limit |
| [15](15-boot-menu-visible-for-one-second.png), [16](16-dashboard-repaired-met-on-virtual-tpm.png) | `systemctl reboot --firmware-setup`, Secure Boot on, start | **MET ON VIRTUAL TPM**: the whole repair works as documented. The boot menu is on screen for about one second (finding 2) |
| [17](17-dashboard-restart-question.png), [18](18-dashboard-restart-password.png) | Dashboard button "Restart into General (developer) mode" | Asks, then wants the administrator password, then restarts |
| [19](19-general-mode-ujust-tgos-status.png), [20](20-dashboard-general-mode.png) | General mode: `ujust tgos-status`, dashboard | NOT MET with K-3, K-4 and IO-1, as it must be. Findings 3 and 4 |
| [21](21-previous-deployment-chosen-by-hand.png) | Dashboard button "Restart into Protected Gaming Mode"; the previous deployment (`ostree:1`) chosen by hand in the boot menu | Starts, in Protected Gaming Mode |
| [22](22-steam-client-sign-in-window.png) | Steam, in Protected Gaming Mode | Downloads its client (about 480 MB) and shows the sign-in window. No account was used, no game was run |
| [23](23-bazzite-check-anticheat-10-of-10.png) | `ujust check-anticheat`: **Bazzite's own EAC Linux v2 readiness check, not written by this project** | **"All 10 checks passed. This system meets the EAC Linux v2 requirements."** It does not say that the TPM is virtual |
| [24](24-mokmanager-waits-10-seconds.png), [25](25-own-key-enrolled-sb3-fails.png) | A test key enrolled with `mokutil --import`, as for a self-signed driver | TGOS says NOT MET because of SB-3 and names the key. After a plain `mokutil` request MokManager waits only 10 seconds for a key press; the first try was missed and the request was gone (finding 7) |
| [26](26-mokmanager-delete-key.png), [27](27-key-deleted-and-general-mode-chosen-by-hand.png) | `mokutil --export`, `sudo mokutil --delete MOK-0003.der`, restart, "Delete MOK"; General mode chosen by hand in the boot menu | SB-3 passes again. General mode starts, the next start is Protected again |
| [28](28-no-keyboard-language-or-time-zone.png) | Settings of the installed system | Time zone UTC, no keyboard layout, language `C.UTF-8` (finding 1). No failed service |

## Second round: another language, from a USB stick

The fix for finding 1 was tried before it went into a release: an ISO with the two missing installer modules, built once from the same 0.1.4 image (SHA-256
`498eec0be470fa7d102351e977ff4d22cc3f4d3859864c9eb6f3a1e10471c545`, not kept), attached to the VM as a USB stick, and installed in German.

| Picture | Step | Result |
|---|---|---|
| [29](29-usb-stick-media-check.png) | Start from the stick, "Test this media & install TGOS 45" | Checks the whole stick (less than a minute here) and goes on |
| [30](30-second-iso-language-screen.png)-[33](33-german-time-zone.png) | Language screen, overview, German keyboard, Europe/Berlin | Works. Keyboard and time must be opened once, although their values are already right |
| [34](34-usb-stick-is-no-target.png), [35](35-german-installation-finished.png) | Destination, user "Zoe Yilmaz" typed with the German layout, installation | The stick is not offered as a target. 11 min 19 s |
| [36](36-stick-still-plugged-in.png) | "Reboot System" with the stick still plugged in | The blue screen comes from the stick and takes the key; after that the menu of the stick appears until the stick is removed |
| [37](37-german-login-screen.png) | Login | German, right local time, password with the German keyboard layout |
| [38](38-german-system-not-met-pm2.png), [39](39-self-test-read-a-translated-message.png), [41](41-german-dashboard-not-met.png) | `tgos status`, the log of the failed service, dashboard | **NOT MET because of PM-2 on an untouched, honest installation** (finding 10) |
| [40](40-bazzite-check-on-the-german-system.png) | `ujust check-anticheat` on the same system | 10 of 10 |

## Third round: an encrypted disk, an extra package and a lost parameter

The delivered 0.1.4 ISO again, English, with "Encrypt my data".

| Picture | Step | Result |
|---|---|---|
| [42](42-encrypt-my-data.png), [43](43-disk-passphrase.png) | Installer: "Encrypt my data", passphrase | 12 min 19 s |
| [44](44-start-asks-for-the-passphrase.png), [45](45-encrypted-system-met-on-virtual-tpm.png) | First start, passphrase typed after a pause, login, `tgos status` | **MET ON VIRTUAL TPM**, no failed service. The command line has `rd.luks.uuid=…` |
| [46](46-extra-package-installed.png), [47](47-lost-parameter-and-bootc-refusal-old-advice.png) | `rpm-ostree install cowsay`, then `rpm-ostree kargs --delete=intel_iommu=on`, restart | NOT MET because of IO-1, as it must be. The advice of 0.1.4 sends the person to the firmware setup, although VT-d is on (finding 12). `bootc upgrade` refuses because of the package |
| [48](48-parameter-restored-met-again.png) | `rpm-ostree reset`, the command that 0.1.5 ships as `ujust tgos-restore-parameters`, restart | **MET ON VIRTUAL TPM** again. `bootc upgrade` no longer refuses; it fails later because the lab's update source `localhost/tgos` does not exist for this VM |

## What it found

| | Finding | Done |
|---|---|---|
| 1 | bootc-image-builder leaves out Anaconda's modules for language, keyboard and time zone, so nobody can choose them. Our own installer file claimed that Anaconda asks | The ISO enables both modules (`lab/image-iso.sh`) |
| 2 | The boot menu is visible for one second. Many screens need longer to switch on, and the General entry is the way out when a PC does not get along with the protected parameters | TGOS shows it for five seconds. Any other setting stays |
| 3 | Three checks and PM-1 told people to choose a boot menu entry "Protected Gaming Mode". There is none with that name: it is the default entry | Texts changed |
| 4 | `ujust tgos-status` ended with "error: recipe failed with exit code 1" although the command had worked (the exit code is the verdict) | Recipe changed |
| 5 | `tgos mode status` told a normal user the same thing twice. With Secure Boot off, the advice was only "enable Secure Boot", which locks out a system whose key is not enrolled | Texts changed |
| 6 | The guide described the missing key with other words than the screen shows ("bad shim signature"), and did not say that switching off at the blue screen drops the request | Guide |
| 7 | The blue screen uses a US keyboard layout and, after a plain `mokutil` request, waits only 10 seconds | Guide |
| 8 | The installer's progress bar stands still for most of the installation | Guide |
| 10 | **Critical: every system that is not set up in English was judged NOT MET.** `tgos-protected-hardening` proves the IOMMU lock by trying a forbidden write, and recognised the kernel's refusal by the English text "Permission denied". Services get the system's language, so on the German system the answer was "Keine Berechtigung". The lock was active (`"active": true` in the result file), but the service failed, and with it PM-2 and the verdict, locally and remotely. Every earlier lab system was English, because the installer could not produce another one (finding 1) | The script sets its own language. The automatic installation of every release is German from now on, and its judgement requires that |
| 11 | With a kickstart file Anaconda skips its rule "hardware clock in UTC unless Windows is on the PC", so the clock is set to local time, as Windows does it | Guide. Harmless, and right for dual boot |
| 12 | A default entry that has lost a TGOS parameter was told to restart, which can never help, and to enable VT-d, which is on | The advice names the lost parameter and `ujust tgos-restore-parameters`, a new recipe that puts back every missing one |
| 9 | The installer shows Fedora's logo; the start screen, the desktop and its welcome window are Bazzite's, with links to Bazzite's support | Not changed. To be decided before anybody publishes TGOS (names and logos of other projects) |

The changes to the programs and the ISO are in TGOS 0.1.5 (E-052), each with a test in `tests/test_hands_on.py`. A [review of ordinary honest machines](../../../fixes/hands-on/honest-machines.md) followed, because the lab's own machines had been too much alike
to show finding 10; its tests are in `tests/test_honest_machines.py`. 50 of the 58 tests fail on the 0.1.4 code ([proof](../../../fixes/hands-on/counterfactual-0.1.5.txt)).
