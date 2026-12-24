# Several things at once on a whole PC (E-736, E-740)

Level: **VIRTUAL**. 2026-12-23 and 2026-12-24. A PC in QEMU/KVM with OVMF, Secure Boot, a TPM in software and an emulated Intel VT-d IOMMU, on GitHub's machines
([how](../../../docs/build-and-test.md#the-lab-on-githubs-machines)). The best verdict there is `met_on_virtual_tpm` (exit code 3 of `tgos status`). No real PC, no game and no anti-cheat was used; accounts, passwords, keys and the
verifier were made for the run.

What the unit tests of [the 24 cases](../README.md) show with stand-ins, these cases show with the base's own systemd 262, polkit 127, logind, NetworkManager, rpm-ostree, ostree and kernel 7.3.9. Each file is what its case said: one line for each check, and `RESULT` at the end.

| Case | What happens | File | Checks |
|---|---|---|---|
| 01 | One version is installed twice. The two change places behind the question, then a package is loaded behind it, and each time the yes to the old question comes | [two-installations-of-one-version](two-installations-of-one-version.txt) | 20 of 20 |
| 01 | The same on the build before the repair (E-737): the old yes is accepted, and the case ends early | [two-installations-before-e-737](two-installations-before-e-737.txt) | 5 of the first 12, then it stopped |
| 02, 05 | A check beside a loaded update, one that is broken off, and one that a sleep holds up | [a-check-beside-a-loaded-update-and-a-sleep](a-check-beside-a-loaded-update-and-a-sleep.txt) | 14 of 14 |
| 03, 17, 22 | Two changes of the mode in one window, an administrator who is none any more, and an attestation without a network | [a-yes-is-for-one-change](a-yes-is-for-one-change.txt) | 11 of 11 |
| 04 | From 0.1.9 to the new version, back with `ujust tgos-updates back`, and forward again. At each step two games judge one signed result: one asks for the new release, the other for 0.1.9 | [the-way-back-and-a-game-that-asks-for-more](the-way-back-and-a-game-that-asks-for-more.txt) | 36 of 36 |
| 07 | Two games and a check of the PC ask one TPM in the same moment, three times | [two-games-ask-the-chip-at-once](two-games-ask-the-chip-at-once.txt) | 23 of 23 |
| 10, a part of it | An older version is offered, with and without the question before the download, and then loaded by hand | [an-older-version-does-not-come-by-itself](an-older-version-does-not-come-by-itself.txt) | 18 of 18 |
| 10 | The disk of a PC is put back to a copy from before the update that was withdrawn since, and to one on which that update was loaded and waited; without the internet first, then with it, up to the next version | [a-restored-backup-is-older-than-the-withdrawal](a-restored-backup-is-older-than-the-withdrawal.txt) | 42 of 42 |
| 12 | A version that never starts comes three times, while a package of the person's own waits, is there, or is added in between; then a good version | [a-failed-update-and-packages-of-ones-own](a-failed-update-and-packages-of-ones-own.txt) | 50 of 50 |
| 13 | A dock comes back at a locked PC, with another disk, and the program that holds devices back is killed | [a-dock-comes-back-at-a-locked-pc](a-dock-comes-back-at-a-locked-pc.txt) | 16 of 16 |
| 13 | One device after the other, and the same with a program that fails | [a-usb-device-waits-until-the-pc-is-unlocked](a-usb-device-waits-until-the-pc-is-unlocked.txt), [a-pci-device-waits-until-the-pc-is-unlocked](a-pci-device-waits-until-the-pc-is-unlocked.txt) | 45 of 45, 18 of 18 |
| 14 | A controller at Plasma's own lock, set to one minute: play, a controller that lies there, one that is pulled out with a button held down, one that comes back, and a screen locked in the middle of play; the same presses with TGOS's program stopped | [a-controller-holds-the-lock-off-and-leaves](a-controller-holds-the-lock-off-and-leaves.txt) | 18 of 18 |
| 15 | An open Wi-Fi network has the name of the one at home: the PC does not join it by itself, a program's port is closed to others there (that of `sshd`, which the lab has on, stays open), also after a sleep, and it takes the one at home again | [an-open-network-with-the-name-of-the-one-at-home](an-open-network-with-the-name-of-the-one-at-home.txt) | 23 of 23 |
| 16 | The three restart keys, split over two keyboards, on one that is pulled out, and held for the whole time | [the-three-keys-on-a-second-keyboard](the-three-keys-on-a-second-keyboard.txt) | 16 of 16 |
| 19 | A stand-in for a game runs in two accounts at the same time, and crashes first in the one, and in a second round in the other | [a-game-of-another-account](a-game-of-another-account.txt) | 7 of 7 |
| 23 | An older version whose key was revoked is refused, with the question before the download taken away ([9.8](../../../docs/release-criteria-0.9.md#9-supply-chain-and-releases)) | [the-registry-answers-with-old-or-wrong-data](the-registry-answers-with-old-or-wrong-data.txt) | 19 of 19 |
| 23 | A cloned disk in a second PC ([11.3](../../../docs/release-criteria-0.9.md#11-combinations)) | [two-identical-computers](two-identical-computers.txt) | 25 of 25 |
| 23 | What a program of the desktop may do without a password | [what-root-does-without-a-password](what-root-does-without-a-password.txt) | 24 of 24 |

- **The image:** the developer build `dev-g3b12e72` with the files of `dev` at `b578cfae` over it (`on-this-checkout`), because no build of that commit existed yet. Five cases (01; 02 and 05; 07; 10; 16) ran once more after a second review
  had asked for sharper checks, on the published build `dev-g9207ab8`, which has the repairs E-737 to E-739; their outputs are of that run. Cases 04, 12 and 14 and the restored disk (10) came later (E-740), on the published build `dev-g2f6bb7a`, and case 15 on `dev-g93a2fdd`. The second line of each file names the build. In case 04 it names 0.1.9, with which the PC begins; the new version is the image `2efb60ca01ba` of the first line, which the file of the restored disk names as `dev-g2f6bb7a`. Case 15 ran on `dev-g93a2fdd`, the same image files. None of them is the image that 0.9 will be: that one runs all cases once more.
- **In case 04** a game is `tgos verify-result` with `--require-min-release`. The new version is a developer build, which is no release, so no game would take it as one ([D-131](../../../docs/decisions.md#d-131)). The lab's verifier has its start files under the number 0.1.10 in its list, as the last step of a release writes them. The case shows that a game goes by the
  release in the verifier's list, and not that a developer build counts as a release. 0.1.9 proves no key in the chip (D-365), and the lab's verifier accepts that and says so in the result.
- **Every case has a normal part.** The administrator's password works, the dock works while the screen is open, the newer version is loaded, the new request reaches the verifier. Each refusal is held against the state of the PC, not only against its words: the boot menu, GRUB's memory, the driver of a device,
  whether the kernel made a disk of what was plugged in, the verifier's own list of requests.

## What was not shown

- **A sleep:** the VM's kernel offers the light sleep, not S3. A real PC that sleeps for minutes and wakes without a network is a case for [1.0](../../../docs/release-criteria-1.0.md#cases).
- **Plasma's password window.** The question was answered in a terminal of the administrator's session (`pkttyagent`), by the same polkit and the same rule.
- **A real TPM** has room for a few keys at a time only; the one in software was asked by two programs and a check.
- **A real dock,** above all a Thunderbolt one, and a real sleep with it. QEMU's hub, keyboard, network adapter and disks stand in for its parts.
- **Two people with a desktop at the same time** (KI-419). In case 19 both accounts ran a program at once, and neither was logged in at the screen.
- **The dashboard's window.** The programs behind its buttons were started, and the file that it shows was read.
- **A question that is already open** when another person comes to the PC, or when somebody's rights go (03, 17): UNIT only.
- **A real controller, and a real Wi-Fi card.** The controller of case 14 is made up by the kernel (`uinput`), the radios of case 15 too (`mac80211_hwsim`), with fixed addresses and without Plasma's list of networks.
- **Cases 11, 18 and 21,** and a sleep while the keys are held (16): what they still need of a VM is in the last column of [the table](../README.md).

## What was seen besides

- **After a restored disk and the next update, the way back leads to the withdrawn version (10).** It is then the only other version on the PC. The data of the page Updates offers it without a word about the withdrawal, and so does the question of `ujust tgos-updates back` (read in its source, not run here), because the PC only knows that the project offers something else now ([D-379](../../../docs/decisions.md#d-379), point 3).
  The same holds for every PC that ran the withdrawn version. Nobody goes back by accident: the question names both versions.
- **A package that waits for the restart and is lost with a version that never starts (12)** is named in the journal of the start before, with the command that adds it again, and not in the notice at the login (KI-92). The notice names what was lost with a version that the PC came back from.
- **0.1.9 wrote one line `FILE CORRUPTED!`** into the kernel's log in case 04, without a read error. That is KI-279, a false alarm of Linux up to 7.3.7.
