# Updates and recovery on test PCs in the cloud (E-450 to E-452, D-210, D-211, KI-250, KI-251)

The cases of sections 1, 2 and 11 of [release-criteria-1.0.md](../../docs/release-criteria-1.0.md), tried on 2026-12-22 on a cloud machine without
KVM. The tools are in [lab/cloud](../../lab/cloud/README.md). Two kinds of PC were used:

- **The soft PC (UNIT, with the real programs).** A disk with TGOS installed by the image's own `bootc install`. The real systemd, greenboot,
  bootc, rpm-ostree, ostree, uupd and NetworkManager of the image run on it in namespaces, with this machine's kernel. GRUB is the
  simulation that was compared with the real one in [E-352](../edge-cases-1.0/README.md#the-real-grub). A power cut is a copy of the disk at one moment. There
  is no Secure Boot, TPM, SELinux or desktop; [pc.py](../../lab/cloud/pc.py) lists everything that is not real.
- **The whole PC (VIRTUAL).** QEMU computes every instruction: firmware, Secure Boot, GRUB, TGOS's kernel, the TPM and the desktop.

Nothing here ran on a real PC, and a power cut here loses no write that the disk had confirmed. What a real disk does is not shown.

## What was found and fixed

| Issue | Fault | Found by |
|---|---|---|
| KI-250 | With a full `/boot`, the daily update loaded the same version every day, "successfully", and it never arrived. Nobody was told | case 2.3 |
| KI-251 | A BIOS update that forgets the keys, while a TGOS update was pending: the help for the kernel's key did not open by itself | cases 1.6 and 1.8 together |

## The soft PC's cases (E-450, UNIT)

One pass over all cases with the final code, on 2026-12-22. "Works" means: the PC comes to its login by itself, in a version that can work, greenboot's check has passed,
no other version is counted as running, and the next start is the same. Every case also runs the new code of KI-250.

@@TABLE@@

@@CUTS@@ of the power cuts are copies of the disk taken while the PC restarted: whenever `/boot` had changed, and at least every 1.5 seconds. Each was started, and
started once more.

Not kept as results: faults of the test programs themselves. Three cases ended early for that reason and ran again after the repair (the button's signal was sent
before systemd listens; a mount of one PC lived on in another PC's namespace; a file system that was filled too early). None of them hid a wrong state of a PC.

## A BIOS update that forgets everything, while a TGOS update is pending (E-451, VIRTUAL)

The disk of a soft PC on which an update had been loaded and the shutdown was over became the disk of a whole PC ([vm-disk.sh](../../lab/cloud/vm-disk.sh)). Its firmware
had a factory's variable store: Microsoft's keys, Secure Boot on, no boot entry, and no trace of the TGOS kernel's key. [key-screen.py](../../lab/cloud/key-screen.py) was
the person at the keyboard.

- **The boot entry comes back by itself.** The firmware starts `\EFI\BOOT\BOOTX64.EFI`, "Boot Option Restoration" makes the entry "Fedora" again and restarts the PC (all
  runs).
- **Before the fix** ([text](out/bios-reset-before.txt)): GRUB tried the update, then the version before, both with "bad shim signature", said "Failed to boot both
  default and fallback entries." and [stayed in the menu](pictures/before-the-menu-stays.png) without a word of help.
- **Now** ([text](out/bios-reset.txt)): after both versions [the entry that helps](pictures/now-the-entry-opens.png) opens by itself. The person let the blue screen's ten
  seconds pass, chose "Continue boot", waited again, pressed Esc, looked up the key and said No, and waited once more. After each of the six the PC
  restarted and the help opened again. The seventh time the key was enrolled from the disk, and GRUB started TGOS's kernel.
- greenboot had counted the six starts. From the fifth on GRUB tried the version before first, so that one started once the key was there.
- "View key 0" shows [what the guide says](pictures/view-key-0.png), with the letters as capitals.

The first run of the fix had `fallback="${fallback} tgos-enroll-key"` for every value. The final code does it for greenboot's `1` only (review, F10) and was seen with one
visit ([text](out/bios-reset-final-code.txt)).

Then the version before had [its first start](out/bios-reset-the-start.txt) with this firmware, 52 minutes long under emulation. It was "degraded": services whose own time
limits are shorter than this emulation needs. What the case is about went right:

- greenboot's check passed. It saw that GRUB had gone to the other version and made that one the default.
- The notice says that the update did not start (`count_ended`), the list of skipped versions names it, and the count is over.
- The next restart was an ordinary one: GRUB started its first entry, now the version before.

So a good update is skipped here only because the key was missing for more than four starts. The next update comes as usual (D-211, "Not solved").

## A new installation on a PC that had TGOS before (case 11.10, VIRTUAL)

The disk of a new installation, with new partition ids, and the firmware's variables of the PC above: its boot entry "Fedora" for a partition that no longer exists, and
the enrolled key ([text](out/reinstalled.txt), E-452).

- The firmware drops the old entry and starts `\EFI\BOOT\BOOTX64.EFI`, which writes a new one and restarts the PC.
- GRUB starts TGOS's kernel at once. The key screen does not come, because the key is still enrolled.
- The start was followed to `rpc_pipefs.target`, after all local file systems, and then stopped, to free the machine for the other cases. The login was not awaited.

Not shown: a kept `/home`, which a person has to choose in the installer, and a kept TPM (this VM had a new one; nothing in TGOS is sealed to it).

## The review

An independent review tried to break both fixes before the merge: [review.md](review.md).
