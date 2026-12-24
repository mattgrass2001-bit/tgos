# The older cases with stricter checks, in whole VMs (E-736)

Level: **VIRTUAL**. 2026-12-24, on GitHub's machines with KVM ([how](../../../../docs/build-and-test.md#the-lab-on-githubs-machines)): OVMF, Secure Boot and a TPM in software. The cases ran with the lab's programs of `dev` after
[E-723](../README.md). The PCs ran published developer builds of `dev`: `dev-g8096f33`, `dev-g774cac9` and `dev-g9207ab8`. Four of them began with the released 0.1.9 and took `dev-gd4db2a8` as an update (in their files it is `localhost/tgos:new`, id `7c545df66087…`; the run fetched it as the newest build, `sha256:6b17215b725c…`). The line "the PC runs" names the image; it is the second line,
and a later one in the case of the first week. The first line names the image that the lab's own updates were made from.

**54 of 55 cases passed, with 977 of 978 checks.** Together with the five below, all 46 cases whose own text E-723 changed have run. Fourteen others ran too, among them all that ask the stricter question what SELinux refused. The one that failed is [what-programs-get-of-virtual-machines](what-programs-get-of-virtual-machines.txt):
the instruction on the help page to open the closed sockets again was too short (E-739). After the repair it passed: [20 of 20](../../virtual-machine-devices/vm/the-way-back.txt). The fault was in TGOS's own text, not in the check.

Each file is what its case said: the image, one line for each check, and `RESULT` at the end. The requirement is the number in [release-criteria-0.9.md](../../../../docs/release-criteria-0.9.md) or a [known issue](../../../../docs/known-issues.md).

| Requirement | Case | Checks | Build that the PC ran at the start |
|---|---|---|---|
| 2.1 | [network-goes-at-99-percent](network-goes-at-99-percent.txt) | 6 of 6 | 0.1.10 dev-g774cac9 |
| 2.2, 1.1 | [an-update-while-the-files-get-fs-verity](an-update-while-the-files-get-fs-verity.txt) | 17 of 17 | 0.1.10 dev-g8096f33 |
| 2.2, 5.8 | [full-disk](full-disk.txt) | 23 of 23 | 0.1.10 dev-g9207ab8 |
| 2.6, 1.1 | [an-old-version-loads-one-that-hangs](an-old-version-loads-one-that-hangs.txt) | 10 of 10 | 0.1.9 release |
| 2.8, 5.12 | [a-month-without-the-internet](a-month-without-the-internet.txt) | 10 of 10 | 0.1.10 dev-g8096f33 |
| 3.2 | [a-new-boot-loader-on-a-full-efi-partition](a-new-boot-loader-on-a-full-efi-partition.txt) | 10 of 10 | 0.1.10 dev-g8096f33 |
| 3.9 | [a-disk-with-read-errors](a-disk-with-read-errors.txt) | 5 of 5 | 0.1.10 dev-g8096f33 |
| 5.4 | [another-language](another-language.txt) | 8 of 8 | 0.1.10 dev-g774cac9 |
| 5.6 | [another-person-at-the-screen](another-person-at-the-screen.txt) | 14 of 14 | 0.1.10 dev-g8096f33 |
| 5.8 | [the-desktop-on-a-full-disk](the-desktop-on-a-full-disk.txt) | 17 of 17 | 0.1.10 dev-g8096f33 |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk](the-login-screen-on-a-full-disk.txt) | 31 of 31 | 0.1.10 dev-g8096f33 |
| 5.10 | [the-sound-devices-go](the-sound-devices-go.txt) | 9 of 9 | 0.1.10 dev-g8096f33 |
| 5.12 | [the-first-week-without-the-internet](the-first-week-without-the-internet.txt) | 55 of 55 | 0.1.10 dev-g774cac9 |
| 5.15 | [a-network-folder-that-is-not-there](a-network-folder-that-is-not-there.txt) | 4 of 4 | 0.1.10 dev-g8096f33 |
| 7.1 | [the-dashboard-ends](the-dashboard-ends.txt) | 5 of 5 | 0.1.10 dev-g8096f33 |
| 7.2, 7.4, 7.14 | [services-go-and-come](services-go-and-come.txt) | 6 of 6 | 0.1.10 dev-g8096f33 |
| 7.9 | [general-mode-chosen-and-taken-back](general-mode-chosen-and-taken-back.txt) | 5 of 5 | 0.1.10 dev-g8096f33 |
| 9.4, 9.6 | [no-key-for-tested-versions-on-github](no-key-for-tested-versions-on-github.txt) | 25 of 25 | 0.1.10 dev-g774cac9 |
| 9.6 | [a-key-is-revoked-while-its-update-is-loaded](a-key-is-revoked-while-its-update-is-loaded.txt) | 13 of 13 | 0.1.10 dev-g774cac9 |
| 9.7 | [off-during-two-changes-of-keys](off-during-two-changes-of-keys.txt) | 11 of 11 | 0.1.10 dev-g774cac9 |
| 11.2 | [the-ship-of-theseus](the-ship-of-theseus.txt) | 12 of 12 | 0.1.10 dev-g774cac9 |
| 11.8 | [a-firmware-update-that-loses-the-settings](a-firmware-update-that-loses-the-settings.txt) | 6 of 6 | 0.1.10 dev-g8096f33 |
| 12.1, D-250, D-251 | [a-crash-is-kept-and-told](a-crash-is-kept-and-told.txt) | 43 of 43 | 0.1.10 dev-g8096f33 |
| 12.1, D-250 | [a-crash-on-a-full-disk](a-crash-on-a-full-disk.txt) | 17 of 17 | 0.1.10 dev-g8096f33 |
| 12.1, D-250 | [an-error-that-the-kernel-survives](an-error-that-the-kernel-survives.txt) | 22 of 22 | 0.1.10 dev-g9207ab8 |
| 12.2, D-290, D-291 | [a-dead-screen-and-three-keys](a-dead-screen-and-three-keys.txt) | 25 of 25 | 0.1.10 dev-g8096f33 |
| 12.4, KI-323 | [a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked](a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked.txt) | 25 of 25 | 0.1.10 dev-g774cac9 |
| 12.4, KI-318 | [a-card-waits-until-the-pc-is-unlocked](a-card-waits-until-the-pc-is-unlocked.txt) | 17 of 17 | 0.1.10 dev-g774cac9 |
| 12.4, KI-322 | [a-new-sd-card-waits-until-the-pc-is-unlocked](a-new-sd-card-waits-until-the-pc-is-unlocked.txt) | 17 of 17 | 0.1.10 dev-g774cac9 |
| 12.5, KI-285 | [an-update-is-stopped-while-it-is-loaded](an-update-is-stopped-while-it-is-loaded.txt) | 25 of 25 | 0.1.10 dev-g8096f33 |
| 12.8, KI-261 | [steam-and-a-windows-program-start](steam-and-a-windows-program-start.txt) | 9 of 9 | 0.1.10 dev-g8096f33 |
| 12.8, KI-313, KI-380 | [kernel-parts-that-no-game-needs](kernel-parts-that-no-game-needs.txt) | 28 of 28 | 0.1.10 dev-g8096f33 |
| 12.8, KI-261 | [networks-that-people-use](networks-that-people-use.txt) | 14 of 14 | 0.1.10 dev-g8096f33 |
| KI-110 | [input-remappers-window-and-its-helper-of-root](input-remappers-window-and-its-helper-of-root.txt) | 11 of 11 | 0.1.10 dev-g8096f33 |
| KI-135 | [an-encrypted-disk-and-the-security-chip](an-encrypted-disk-and-the-security-chip.txt) | 13 of 13 | 0.1.10 dev-g8096f33 |
| KI-212 | [a-driver-that-hands-out-the-processor](a-driver-that-hands-out-the-processor.txt) | 12 of 12 | 0.1.10 dev-g8096f33 |
| KI-213 | [programs-that-read-each-other](programs-that-read-each-other.txt) | 14 of 14 | 0.1.10 dev-g8096f33 |
| KI-214 | [what-programs-get-of-virtual-machines](what-programs-get-of-virtual-machines.txt) | 15 of 16 (**failed**) | 0.1.10 dev-g8096f33 |
| KI-233 | [an-old-boot-menu-and-new-kernel-arguments](an-old-boot-menu-and-new-kernel-arguments.txt) | 13 of 13 | 0.1.10 dev-g8096f33 |
| KI-261 | [what-a-program-can-make-the-kernel-load](what-a-program-can-make-the-kernel-load.txt) | 27 of 27 | 0.1.10 dev-g8096f33 |
| KI-263 | [disks-that-a-person-or-a-program-brings](disks-that-a-person-or-a-program-brings.txt) | 28 of 28 | 0.1.10 dev-g8096f33 |
| KI-275 | [a-new-grub-with-the-update](a-new-grub-with-the-update.txt) | 18 of 18 | 0.1.9 release |
| KI-275, KI-260 | [a-new-grub-with-the-update-and-the-2011-certificates](a-new-grub-with-the-update-and-the-2011-certificates.txt) | 18 of 18 | 0.1.9 release |
| KI-30 | [a-report-that-hides-an-iommu-that-is-off](a-report-that-hides-an-iommu-that-is-off.txt) | 21 of 21 | 0.1.10 dev-g8096f33 |
| KI-310 | [a-wifi-network-without-a-password](a-wifi-network-without-a-password.txt) | 15 of 15 | 0.1.10 dev-g8096f33 |
| KI-312 | [sockets-of-root-that-any-program-reaches](sockets-of-root-that-any-program-reaches.txt) | 9 of 9 | 0.1.10 dev-g8096f33 |
| KI-324 | [homebrews-folder-is-run-only-for-its-owner](homebrews-folder-is-run-only-for-its-owner.txt) | 10 of 10 | 0.1.10 dev-g8096f33 |
| KI-345 | [steams-folders-are-made-on-an-sd-card](steams-folders-are-made-on-an-sd-card.txt) | 12 of 12 | 0.1.10 dev-g8096f33 |
| KI-349 | [a-keyboard-at-a-locked-pc-is-named-after-the-unlocking](a-keyboard-at-a-locked-pc-is-named-after-the-unlocking.txt) | 10 of 10 | 0.1.10 dev-g774cac9 |
| KI-352 | [the-networks-services-keep-only-what-they-use](the-networks-services-keep-only-what-they-use.txt) | 32 of 32 | 0.1.10 dev-g8096f33 |
| KI-375 | [settings-in-the-start-proof-after-an-update](settings-in-the-start-proof-after-an-update.txt) | 5 of 5 | 0.1.9 release |
| KI-375, KI-376 | [settings-in-the-start-proof](settings-in-the-start-proof.txt) | 55 of 55 | 0.1.10 dev-g8096f33 |
| KI-385 | [memory-of-games](memory-of-games.txt) | 33 of 33 | 0.1.10 dev-g8096f33 |
| KI-73, KI-260 | [a-firmware-without-the-2023-certificate](a-firmware-without-the-2023-certificate.txt) | 12 of 12 | 0.1.10 dev-g774cac9 |
| of the release criteria | [fifty-starts](fifty-starts.txt) | 50 of 50 | 0.1.10 dev-g774cac9 |

Changed cases that ran with [the new ones](../../../together/vm/README.md): an older version with a revoked key (9.8), two identical computers (11.3), the firewall (KI-266), and USB and PCI devices at a locked PC.

## Counter-checks

Three faults made on purpose in the lab's own copy of a case, to see that the stricter check asks for its reason and does not say "ok" by itself. Each of these runs has to fail, and only where the fault is:

| Case | The fault | What failed | File |
|---|---|---|---|
| the firewall (KI-266) | the service `firewalld` is masked before the program without root asks | "a program does not open a port in the firewall, and root does" and "nor does firewalld run iptables for it, but for root": the refusal was there, but root got none of it either. "root changes the firewall as before" failed too | [21 of 24](counter/what-root-does-without-a-password.txt) |
| an open Wi-Fi network (KI-310) | `setenforce 0` before the question what SELinux refused | "SELinux is on, and what it refuses is written down: Permissive" | [14 of 15](counter/a-wifi-network-without-a-password.txt) |
| an older version with a revoked key (9.8) | the PC's way to the registry is cut (`nft`, port 443) before the update to "two" | "and the journal says that this is why": the update was not loaded, as before, but the reason was `connection refused`, not the signature | [18 of 19](counter/the-registry-answers-with-old-or-wrong-data.txt) |
