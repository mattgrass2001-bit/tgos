# Universal Blue: bootupd's record can name an older GRUB than the image has

**Status: a draft, not filed.** For [ublue-os/main](https://github.com/ublue-os/main), the images below Bazzite, Bluefin and Aurora. The maintainer decides whether and from which account. No rule about texts made with an AI
was found in its `CONTRIBUTING.md` (read on 2026-12-22); read it again before filing, and say that an AI helped.

TGOS record: [KI-275](../known-issues.md), [D-230](../decisions.md#d-230), [E-500](../../evidence/M4/0.1.10/base/reviews.md), [output](../../evidence/M4/0.1.10/base/bootupd-record.txt).

**Look first** whether a current image still has it:

```
podman run --rm ghcr.io/ublue-os/kinoite-main:45 sh -c 'ls /usr/lib/efi/grub2; grep -o "\"version\":\"[^\"]*\"" /usr/lib/bootupd/updates/EFI.json'
```

Both must name the same version. After Fedora's next build of its base they agree again by themselves, until the next GRUB update meets an older base. In Bazzite 45.20261228 they agree again: its record names 2.12-84 (read on 2026-12-28, E-1105).

## Proposed text

> **Title:** bootupd does not see a GRUB update that is installed on top of Fedora's image
>
> `bazzite:stable` 45.20261221 (and `bazzite-nvidia-open` of the same day) has GRUB 2.12-84.fc45, but `/usr/lib/bootupd/updates/EFI.json` still says 2.12-83:
>
> ```
> $ ls /usr/lib/efi/grub2
> 1:2.12-84.fc45
> $ grep -o '"version":"[^"]*"' /usr/lib/bootupd/updates/EFI.json
> "version":"grub2-1:2.12-83.fc45,shim-16.1-7"
> ```
>
> The rpm database shows the order. Fedora's packages, bootupd among them, were installed at 01:18 UTC on 2026-12-21, and the record is of 01:19. At 04:09 the transaction that brings `grub2-tools-extra` (from `packages.json`)
> also brought `grub2-efi-x64`, `grub2-tools` and the others to 2.12-84. Nothing writes the record again after that.
>
> bootupd compares the versions in this record with those in `/boot/bootupd-state.json`, not the files. So `bootupctl update` and `bootloader-update.service` say "At latest version" on a PC with 2.12-83, and the new GRUB
> does not reach the EFI partition. 2.12-84 fixes 16 CVEs.
>
> With the record written again in the image, the same `bootupctl status` says "Available: grub2-1:2.12-84.fc45,shim-16.1-7":
>
> ```
> bootupctl backend generate-update-metadata
> ```
>
> Would a line like this fit at the end of `build_files/post-install.sh`? It writes `EFI.json` and `BIOS.json` and, in this image, changes no other file. With `SOURCE_DATE_EPOCH` set the date in them is fixed.
> It must run in the finished root, because the command accepts no other.
>
> Seen in a container with the image's own bootupd 0.3.2 and a state file that I made up; an update of a real EFI partition was not tried with your image.

## Notes for the sender

- Seen: the times and the versions, `bootupctl status` before and after, and which files the command changed. Inferred: that `grub2-tools-extra` is what pulls the others along (it is on the list, all of them have the same transaction number,
  and nothing else in that transaction needs GRUB).
- Whether the maintainers want this in `main` or in each image above it is theirs to say.
