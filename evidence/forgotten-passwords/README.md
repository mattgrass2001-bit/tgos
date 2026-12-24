# A forgotten disk passphrase and a forgotten login password (E-883, E-884, E-886)

Level: **VIRTUAL**. A PC in QEMU/KVM with OVMF, Secure Boot and a TPM in software, on GitHub's machines
([how](../../docs/build-and-test.md#the-lab-on-githubs-machines)), 2026-12-24, with the developer build `dev-gae80e48` (TGOS 0.9.0 pre-release) and with the published 0.1.10. No real PC
was used. Each file in `vm/` is what its case said: the image, one line for each check, and `RESULT` at the end. The pictures that the cases name stayed on
GitHub's machine and are not kept. The cases are in `lab/edge-cases.py`.

| What the [help page](../../docs/when-something-goes-wrong.md) says to do | File | Result |
|---|---|---|
| "The disk still opens, with your PIN or by itself, but you no longer know the passphrase": make a new passphrase while the PIN still opens the disk | [`vm/a-new-passphrase-with-the-pin.txt`](vm/a-new-passphrase-with-the-pin.txt), GitHub's run 51659073047 | passed, 13 of 13 checks |
| The same on the published 0.1.10, with Bazzite's recipe | [`vm/a-new-passphrase-with-the-pin-on-0.1.10.txt`](vm/a-new-passphrase-with-the-pin-on-0.1.10.txt), GitHub's run 51669403384 | passed, 12 of 12 checks |
| "My password is not accepted": set a new login password from rescue mode | [`vm/a-forgotten-login-password.txt`](vm/a-forgotten-login-password.txt), GitHub's run 51661048935 | passed, 12 of 12 checks |
| The same on the published 0.1.10 | [`vm/a-forgotten-login-password-on-0.1.10.txt`](vm/a-forgotten-login-password-on-0.1.10.txt), GitHub's run 51669322057 | passed, 12 of 12 checks |

What was typed by software and differs from the page:

- The passphrase case gave the PIN and the new passphrase in the variables that `systemd-cryptenroll` reads (`PIN`, `NEWPASSWORD`), so its questions were not
  answered at a keyboard. The disk was a second one; the command without a disk name ran with that disk's file system on `/var`, in a mount namespace of its own.
- The login case typed in the boot menu and in rescue mode through the VM's keyboard, on a PC without an encrypted disk. It did not type `ls /var/home`.
  It took the `console=` words off the kernel's line first, which the lab's disk has and an installed PC has not.

Not tried: another keyboard layout than the American one in either case.

An earlier run of the login case (51654265077) stopped after 4 checks with "no boot menu": the case waited for the words "GNU GRUB", which the base's GRUB
does not draw (it draws "GRUB version 2.12"). The case was repaired; the steps of the page did not change.
