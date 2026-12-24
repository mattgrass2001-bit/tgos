# Several things at once on a whole PC (E-736)

Level: **VIRTUAL**. 2026-12-23 and 2026-12-24. A PC in QEMU/KVM with OVMF, Secure Boot, a TPM in software and an emulated Intel VT-d IOMMU, on GitHub's machines
([how](../../../docs/build-and-test.md#the-lab-on-githubs-machines)). The best verdict there is `met_on_virtual_tpm` (exit code 3 of `tgos status`). No real PC, no game and no anti-cheat was used; accounts, passwords, keys and the
verifier were made for the run.

What the unit tests of [the 24 cases](../README.md) show with stand-ins, these cases show with the base's own systemd 262, polkit 127, logind, NetworkManager, rpm-ostree, ostree and kernel 7.3.9. Each file is what its case said: one line for each check, and `RESULT` at the end.

| Case | What happens | File | Checks |
|---|---|---|---|
| 01 | One version is installed twice. The two change places behind the question, then a package is loaded behind it, and each time the yes to the old question comes | [two-installations-of-one-version](two-installations-of-one-version.txt) | 18 of 18 |
| 01 | The same on the build before the repair (E-737): the old yes is accepted, and the case ends early | [two-installations-before-e-737](two-installations-before-e-737.txt) | 5 of the first 12, then it stopped |
| 02, 05 | A check beside a loaded update, one that is broken off, and one that a sleep holds up | [a-check-beside-a-loaded-update-and-a-sleep](a-check-beside-a-loaded-update-and-a-sleep.txt) | 13 of 13 |
| 03, 17, 22 | Two changes of the mode in one window, an administrator who is none any more, and an attestation without a network | [a-yes-is-for-one-change](a-yes-is-for-one-change.txt) | 11 of 11 |
| 07 | Two games and a check of the PC ask one TPM in the same moment, three times | [two-games-ask-the-chip-at-once](two-games-ask-the-chip-at-once.txt) | 20 of 20 |
| 10, a part of it | An older version is offered, with and without the question before the download, and then loaded by hand | [an-older-version-does-not-come-by-itself](an-older-version-does-not-come-by-itself.txt) | 17 of 17 |
| 13 | A dock comes back at a locked PC, with another disk, and the program that holds devices back is killed | [a-dock-comes-back-at-a-locked-pc](a-dock-comes-back-at-a-locked-pc.txt) | 16 of 16 |
| 13 | One device after the other, and the same with a program that fails | [a-usb-device-waits-until-the-pc-is-unlocked](a-usb-device-waits-until-the-pc-is-unlocked.txt), [a-pci-device-waits-until-the-pc-is-unlocked](a-pci-device-waits-until-the-pc-is-unlocked.txt) | 45 of 45, 18 of 18 |
| 16 | The three restart keys, split over two keyboards, on one that is pulled out, and held for the whole time | [the-three-keys-on-a-second-keyboard](the-three-keys-on-a-second-keyboard.txt) | 15 of 15 |
| 19 | A stand-in for a game runs in two accounts at the same time, and crashes first in the one, and in a second round in the other | [a-game-of-another-account](a-game-of-another-account.txt) | 7 of 7 |
| 23 | An older version whose key was revoked is refused, with the question before the download taken away ([9.8](../../../docs/release-criteria-0.9.md#9-supply-chain-and-releases)) | [the-registry-answers-with-old-or-wrong-data](the-registry-answers-with-old-or-wrong-data.txt) | 19 of 19 |
| 23 | A cloned disk in a second PC ([11.3](../../../docs/release-criteria-0.9.md#11-combinations)) | [two-identical-computers](two-identical-computers.txt) | 25 of 25 |
| 23 | What a program of the desktop may do without a password | [what-root-does-without-a-password](what-root-does-without-a-password.txt) | 24 of 24 |

- **The image:** the developer build `dev-g3b12e72` with the files of `dev` at `b578cfae` over it (`on-this-checkout`), because no build of that commit existed yet. Three cases ran later: the two games on the published build `dev-gb578cfa`,
  the two installations on `dev-g8096f33`, the first build with E-737, and the three keys on `dev-g6be84dc` with the repair of E-738 over it. The second line of each file names the build. None of them is the image that 0.9 will be: that one runs all cases once more.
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
- **Cases 04, 11, 12, 14, 15, 18 and 21,** a restored disk (10) and a sleep while the keys are held (16): what they still need of a VM is in the last column of [the table](../README.md).
