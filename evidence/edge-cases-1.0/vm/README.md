# Edge cases on a whole PC in a VM (E-362 to E-369, E-410 to E-425)

Level: **VIRTUAL**. A PC in QEMU/KVM with OVMF, Secure Boot, a TPM in software and an emulated Intel VT-d IOMMU, on GitHub's machines
([how](../../../docs/build-and-test.md#the-lab-on-githubs-machines)). It was installed with `bootc install` from a published image, except in the cases that
use the installer. The best verdict there is `met_on_virtual_tpm` (exit code 3 of `tgos status`). No real PC was used.

Each file is what its case said: one line for each check, and `RESULT` at the end. "no service is started again and again" and "check passed" stand for a
healthy start: systemd starts no service again and again (KI-228), greenboot's check passed, and the expected version runs and is the next one. A service that
failed once was not looked for in the runs of E-362.

<!-- table -->
| Case of the list | File | Image | Result |
|---|---|---|---|
| 1.3 | [a-single-version-that-fails-its-check-0.1.8](a-single-version-that-fails-its-check-0.1.8.txt) | 0.1.8 | **failed**, 1 of 4 checks |
| 1.3 | [a-single-version-that-fails-its-check](a-single-version-that-fails-its-check.txt) | dev-g0c2a0a4 | passed, 4 of 4 checks |
| 1.9 | [a-start-without-a-monitor](a-start-without-a-monitor.txt) | dev-g8ccbf8d | passed, 13 of 13 checks |
| 2.2, 5.8 | [full-disk](full-disk.txt) | dev-ga990351 | passed, 22 of 22 checks |
| 3.1 | [two-equal-disks](two-equal-disks.txt) | dev-g565a0e2 | passed, 10 of 10 checks |
| 3.2 | [a-nearly-full-efi-partition-0.1.8](a-nearly-full-efi-partition-0.1.8.txt) | 0.1.8 | **failed**, 11 of 13 checks |
| 3.2 | [a-nearly-full-efi-partition-16-mb](a-nearly-full-efi-partition-16-mb.txt) | dev-g0c2a0a4,with-this-check | passed, 10 of 10 checks |
| 3.2 | [a-nearly-full-efi-partition](a-nearly-full-efi-partition.txt) | dev-ga9a7836,with-this-check | passed, 11 of 11 checks |
| 3.2 | [a-new-boot-loader-on-a-full-efi-partition-1](a-new-boot-loader-on-a-full-efi-partition-1.txt) | dev-ga9a7836,first-check | **failed**, 8 of 10 checks |
| 3.2 | [a-new-boot-loader-on-a-full-efi-partition](a-new-boot-loader-on-a-full-efi-partition.txt) | dev-ga9a7836,final-check | passed, 10 of 10 checks |
| 3.3 | [the-stick-is-pulled-out](the-stick-is-pulled-out.txt) | dev-gd6b0eb7 | passed, 10 of 10 checks |
| 3.4 | [the-game-drive-goes](the-game-drive-goes.txt) | dev-g0349400 | passed, 5 of 5 checks |
| 3.5 | [bitlocker-on-the-other-disk](bitlocker-on-the-other-disk.txt) | dev-gd6b0eb7 | passed, 9 of 9 checks |
| 3.6 | [the-cloned-disk-is-connected-too-2](the-cloned-disk-is-connected-too-2.txt) | dev-g8a7ca19 | passed, 7 of 7 checks |
| 3.6 | [the-cloned-disk-is-connected-too](the-cloned-disk-is-connected-too.txt) | dev-g0c2a0a4 | passed, 7 of 7 checks |
| 3.7, 6.3 | [another-tpm](another-tpm.txt) | dev-g0349400 | passed, 3 of 3 checks |
| 3.8, 3.11 | [the-memory-changes](the-memory-changes.txt) | dev-g0c2a0a4 | passed, 9 of 9 checks |
| 3.9 | [a-disk-with-read-errors](a-disk-with-read-errors.txt) | dev-g0349400 | passed, 5 of 5 checks |
| 3.10 | [a-usb-hub-goes](a-usb-hub-goes.txt) | dev-g0349400 | passed, 6 of 6 checks |
| 3.12 | [twelve-more-disks](twelve-more-disks.txt) | dev-g0349400 | passed, 3 of 3 checks |
| 4.10 | [two-protons-at-once](two-protons-at-once.txt) | dev-g8ccbf8d | passed, 6 of 6 checks |
| 5.3 | [a-german-keyboard-and-an-encrypted-disk](a-german-keyboard-and-an-encrypted-disk.txt) | dev-g0c2a0a4,installer | passed, 4 of 4 checks |
| 5.4 | [another-language](another-language.txt) | dev-g0349400 | passed, 8 of 8 checks |
| 5.6 | [another-person-at-the-screen](another-person-at-the-screen.txt) | dev-g8ccbf8d | passed, 14 of 14 checks |
| 5.7 | [sleep-while-a-flatpak-is-installed](sleep-while-a-flatpak-is-installed.txt) | dev-g0349400 | passed, 7 of 7 checks |
| 5.8 | [the-desktop-on-a-full-disk-0.1.8](the-desktop-on-a-full-disk-0.1.8.txt) | 0.1.8 | **failed**, 9 of 11 checks |
| 5.8 | [the-desktop-on-a-full-disk-2](the-desktop-on-a-full-disk-2.txt) | dev-ga990351 | **failed**, 12 of 13 checks |
| 5.8 | [the-desktop-on-a-full-disk-fixed](the-desktop-on-a-full-disk-fixed.txt) | dev-g86bc6df+PR267 | passed, 15 of 15 checks |
| 5.8 | [the-desktop-on-a-full-disk](the-desktop-on-a-full-disk.txt) | dev-g0c2a0a4 | passed, 11 of 11 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-1](the-login-screen-on-a-full-disk-1.txt) | dev-ga990351 | passed, 32 of 32 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-2](the-login-screen-on-a-full-disk-2.txt) | dev-ga990351 | passed, 32 of 32 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-3](the-login-screen-on-a-full-disk-3.txt) | dev-ga990351 | **failed**, 98 of 100 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-4](the-login-screen-on-a-full-disk-4.txt) | dev-ga990351 | **failed**, 98 of 100 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-5](the-login-screen-on-a-full-disk-5.txt) | dev-g36a02f4 | **failed**, 99 of 100 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-fixed-1](the-login-screen-on-a-full-disk-fixed-1.txt) | dev-g86bc6df+PR267 | passed, 241 of 241 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-fixed-2](the-login-screen-on-a-full-disk-fixed-2.txt) | dev-g86bc6df+PR267 | passed, 241 of 241 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk-fixed-3](the-login-screen-on-a-full-disk-fixed-3.txt) | dev-g86bc6df+PR267 | passed, 241 of 241 checks |
| 5.8, KI-229 | [the-login-screen-on-a-full-disk](the-login-screen-on-a-full-disk.txt) | dev-g36a02f4 | **failed**, 96 of 100 checks |
| 5.10 | [the-sound-devices-go](the-sound-devices-go.txt) | dev-g8ccbf8d | passed, 9 of 9 checks |
| 5.11 | [two-controllers-with-the-same-ids](two-controllers-with-the-same-ids.txt) | dev-g0349400 | passed, 5 of 5 checks |
| 5.12 | [the-first-week-without-the-internet](the-first-week-without-the-internet.txt) | dev-gf77c66e | passed, 55 of 55 checks |
| 5.13 | [days-without-a-restart-trial](days-without-a-restart-trial.txt) | dev-ga990351 | a trial of the method, no result |
| 5.13 | [five-hours-without-a-restart](five-hours-without-a-restart.txt) | dev-g8a7ca19 | passed, 9 of 9 checks |
| 5.15 | [a-network-folder-that-is-not-there](a-network-folder-that-is-not-there.txt) | dev-g0349400 | passed, 4 of 4 checks |
| 7.1 | [the-dashboard-ends](the-dashboard-ends.txt) | dev-g0349400 | passed, 5 of 5 checks |
| 7.2, 7.4, 7.14 | [services-go-and-come](services-go-and-come.txt) | dev-g0349400 | passed, 6 of 6 checks |
| 7.3 | [fifty-sleeps](fifty-sleeps.txt) | dev-g6525fdd | passed, 7 of 7 checks |
| 7.7 | [a-device-after-the-check](a-device-after-the-check.txt) | dev-g0349400 | passed, 4 of 4 checks |
| 7.9 | [general-mode-chosen-and-taken-back](general-mode-chosen-and-taken-back.txt) | dev-g0349400 | passed, 5 of 5 checks |
| 7.12 | [a-slow-disk](a-slow-disk.txt) | dev-g0349400 | passed, 3 of 3 checks |
| 7.13 | [checks-under-load](checks-under-load.txt) | dev-g0349400 | passed, 2 of 2 checks |
| 9.4, 9.5 | [the-main-key-is-lost](the-main-key-is-lost.txt) | dev-g0c2a0a4,test-keys | passed, 9 of 9 checks |
| 9.6 | [a-key-is-revoked-while-its-update-is-loaded](a-key-is-revoked-while-its-update-is-loaded.txt) | dev-g0c2a0a4,test-keys | **failed**, 11 of 12 checks |
| 9.7 | [an-old-key-signs-along](an-old-key-signs-along.txt) | dev-g0c2a0a4,test-keys | passed, 9 of 9 checks |
| 9.7 | [off-during-two-changes-of-keys](off-during-two-changes-of-keys.txt) | dev-g0c2a0a4,test-keys | passed, 9 of 9 checks |
| 9.8, 9.1 | [the-registry-answers-with-old-or-wrong-data](the-registry-answers-with-old-or-wrong-data.txt) | dev-g0c2a0a4,test-keys | passed, 16 of 16 checks |
| 9.12 | [an-older-installer](an-older-installer.txt) | 0.1.8,then-dev-gfec1ff4 | passed, 10 of 10 checks |
| 11.2 | [the-ship-of-theseus](the-ship-of-theseus.txt) | dev-g0349400 | passed, 12 of 12 checks |
| 11.4 | [the-worst-possible-tuesday-1](the-worst-possible-tuesday-1.txt) | dev-g0349400 | **failed**, 5 of 7 checks |
| 11.4 | [the-worst-possible-tuesday-2](the-worst-possible-tuesday-2.txt) | dev-g0c2a0a4 | **failed**, 35 of 40 checks |
| 11.4 | [the-worst-possible-tuesday](the-worst-possible-tuesday.txt) | dev-g6525fdd | passed, 45 of 45 checks |
| 11.7 | [hours-at-the-boot-menu](hours-at-the-boot-menu.txt) | dev-gd0781c7 | passed, 8 of 8 checks |
| 11.7 | [hours-at-the-login-screen](hours-at-the-login-screen.txt) | dev-g3806b1b | passed, 10 of 10 checks |
| 11.7 | [hours-at-the-screen-for-the-key](hours-at-the-screen-for-the-key.txt) | dev-g3ee4245 | passed, 9 of 9 checks |
| 11.8 | [a-firmware-update-that-loses-the-settings](a-firmware-update-that-loses-the-settings.txt) | dev-g0349400 | passed, 6 of 6 checks |
| 11.10 | [installed-again-over-itself](installed-again-over-itself.txt) | dev-gd6b0eb7 | passed, 18 of 18 checks |
| KI-73 | [a-firmware-without-the-2023-certificate-before-d-217](a-firmware-without-the-2023-certificate-before-d-217.txt) | dev-ga9a7836 | **failed**, 3 of 4 checks |
| KI-73, KI-260 | [a-firmware-without-the-2023-certificate](a-firmware-without-the-2023-certificate.txt) | dev-g366fb07 | passed, 11 of 11 checks |
| of the release criteria | [fifty-starts](fifty-starts.txt) | dev-g0349400 | passed, 50 of 50 checks |
| KI-232 | [starts-until-one-waits-1](starts-until-one-waits-1.txt) | dev-gfec1ff4 | passed, 2 of 2 checks |
| KI-232 | [starts-until-one-waits-2](starts-until-one-waits-2.txt) | dev-gfec1ff4 | passed, 2 of 2 checks |
| KI-233 | [an-old-boot-menu-and-new-kernel-arguments](an-old-boot-menu-and-new-kernel-arguments.txt) | dev-gd6b0eb7 | passed, 13 of 13 checks |
| KI-233, KI-260 | [an-old-boot-menu-and-a-newer-bootupd](an-old-boot-menu-and-a-newer-bootupd.txt) | dev-ga990351,bootupd-0.4.1 | **failed**, 10 of 11 checks |
| KI-260 | [an-old-boot-menu-and-the-2011-certificates-1](an-old-boot-menu-and-the-2011-certificates-1.txt) | dev-g366fb07 | **failed**, 13 of 17 checks |
| KI-260 | [an-old-boot-menu-and-the-2011-certificates](an-old-boot-menu-and-the-2011-certificates.txt) | dev-g6525fdd | **failed**, 17 of 20 checks |
<!-- end of the table -->

The login screen on a full disk (E-424, KI-235): `the-login-screen-on-a-full-disk.txt` is the machine with three slow starts, with what the black box saw in the first of
them; of the other two the first two looks are left. Of the files 1 to 5, other machines without a black box (1 to 4) or without a slow start (5), only the checks and the times are
kept. In two rounds the lab left 10 MB free by mistake; the login screen opened in both. `the-desktop-on-a-full-disk-2.txt` is one start more.

The files with `fixed` in their name (E-426) are the same cases with the journal in memory (D-198). `dev-g86bc6df+PR267` is that developer build with the files of pull request 267
over it.

The start that waited for a device in `the-worst-possible-tuesday-1.txt` (KI-232) was probably the first start of an update whose files did not all have fs-verity yet; the cause and its
cases are in [fixes/zram-wait](../../fixes/zram-wait/README.md) (E-590). The two files `starts-until-one-waits` hold starts of one version only, so they could not show it.

`days-without-a-restart-trial.txt` (E-425) is a trial of a run in parts, stopped before its end. Its "hours" were five minutes long.

Pictures: the password's prompt of the encrypted disk ([before](pictures/german-keyboard-1-the-prompt.png), [after](pictures/german-keyboard-2-after-the-password.png)). It is
in text there because the lab's kernel parameters send the start's messages to the serial console; a PC shows Plymouth's picture (E-361).
