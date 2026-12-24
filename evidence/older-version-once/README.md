# The older version for one start, and the daily update, with 0.1.10 (E-855)

Level: **VIRTUAL**. 2026-12-24. A PC in QEMU/KVM with OVMF, Secure Boot and a TPM in software, on GitHub's machines ([how](../../docs/build-and-test.md)). No real PC was used. The password, the account and the network were made for the run.

The case: a PC has a newer version, which it uses, and the older one in the second line of the boot menu. In the newer one a person changes the password, makes an account and saves a Wi-Fi network for everybody on the PC. Then they pick the
older version for one start, and the daily update runs there. After that the PC is restarted into the newer version.

## What happened ([KI-490](../../docs/known-issues.md))

The update loaded the newest version once more, with the settings of the *older* one, because that one ran. At the restart ostree removed the version that had the changed settings. The old password was back, and the account and the network
were gone. TGOS said nothing about it ([with-0.1.10](with-0.1.10.txt): 10 of 32 checks failed).

It is no fault of ostree, `bootc` or `rpm-ostree`: an update always gets the `/etc` of the running version. Bazzite has the same programs and the same daily update, so we expect the same there; we have not tried it.

## The order that keeps the settings

The daily update runs once a day, at 4 a.m. or when the PC is switched on later, and all versions on the PC share the note of its last run. So it is let run in the newer version first, then the older one is picked, and the PC is restarted before
4 a.m. With 0.1.10 as published the daily update had run by its timer in the newer version, the older one was picked, its timer was due at 4 a.m. and no update ran, and after the restart the password, the account and the network were
there ([the-days-update-first-with-0.1.10](the-days-update-first-with-0.1.10.txt): 12 of 12 checks passed). To have the update come at once, the run set the note of its last run back by two days and took the timer's random delay away in the newer
version. The lab's PC has the timer switched off, so the run switched it on in both versions. The older version was watched for a minute, and its timer named 4 a.m. of the next day. These steps are in [the guide](../../docs/install-and-recovery.md#61-an-older-version-for-one-start).

The two cases are `the-older-version-once-and-the-daily-update` and `the-older-version-once-after-the-days-update` of `lab/edge-cases.py`. They come to this branch with version 0.9.

In the outputs `older`, `good`, `kernel` and `clash` are four versions, from the oldest to the newest. In brackets is what the PC has: the new account's number or `no account`, `network` or `no network`, and the first twelve characters of a checksum of
the password's hash.

## What was not shown

- **A real PC.** The boot menu, the versions and the settings are the real ones of the image; the disk, the firmware and the TPM are QEMU's.
- **A whole evening in the older version.** That its timer does not run before 4 a.m. follows from the next run that systemd named.
- **0.1.9 as the older version,** and automatic updates that were switched off in the newer one. Both were read in the code. 0.1.8 stays the next start once it was picked ([D-135](../../docs/decisions.md#d-135)), so the guide leaves it out.
- **An update of TGOS's own.** The versions are copies of the tested image with another number, signed with a key of the lab.
- **A day on which the first update brings a new version.** The guide's second step is about it, and rests on how the boot menu looks after an update otherwise ([with-0.1.10](with-0.1.10.txt)).
- **Three versions in the boot menu, in a VM.** A pinned older version is the third line. In a model of the starts with the update programs of 0.1.9 and 0.1.10 as published (UNIT) the four steps keep the newer version the next start there too,
  in all 16 variants that were tried. Without the second step the older version, picked at the restart that brought a new one, stayed the version that starts next in 12 of 16. The model comes to this branch with version 0.9.
