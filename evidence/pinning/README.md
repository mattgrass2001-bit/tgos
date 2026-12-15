# Pinning the installed deployment: evidence

Experiment E-230 (2026-12-15), for [research/deployment-pinning.md](../../research/deployment-pinning.md) and
[D-115](../../docs/decisions.md#d-115). In a cloud container: nothing was booted, and no VM ran.

| File | What it holds |
|---|---|
| [initrd-0.1.8-tgos.txt](initrd-0.1.8-tgos.txt) | The 0.1.8 `tgos` image's initramfs, streamed from the registry and checked against its layer digest. Its SHA-256 equals the 0.1.8 entry in `data/reference/boot-files.json`, so this is the file that K-10 pins. The file holds the entries that matter for pinning and the full text of `prepare-root.conf`, `systemd-pcrphase-initrd.service`, `ostree-prepare-root.service`, `dracut-emergency.service`, `dracut-emergency`, `etc/cmdline.d`, `rescue.service` (a hard link of `emergency.service`), `emergency.target` and `bootc-root-setup.service`. It also holds the version strings of `ostree-prepare-root` and the user name and password field of the initrd's `etc/passwd` and `etc/shadow`. |
| [upstream-sources.txt](upstream-sources.txt) | The ostree, systemd and util-linux sources and manual pages read, with the branch heads, the digest of each copy, and what each part says, by line. |
| [tools/fetch-image-files.py](tools/fetch-image-files.py) | Streams the labelled layers of a published image (`tools/bootfiles.py`'s registry helpers, anonymous pull) and saves the initramfs, ostree's prepare-root files, dracut's configuration and systemd's PCR units. |
| [tools/list-initramfs.py](tools/list-initramfs.py) | Lists an initramfs (an uncompressed early cpio, then a zstd cpio) and saves chosen files. |
| [review/REPORT.md](review/REPORT.md) | The independent review of the note (PF-1 to PF-14). |

Commands, from the repository's root, with an empty directory `OUT`:

```
python3 -I evidence/pinning/tools/fetch-image-files.py \
  ghcr.io/mattgrass2001-bit/tgos@sha256:f02beaea5abbe18fb79657f3aa23b8f1a8ecaf6edfc7a9f42f4219ee3829ae73 OUT initramfs.img,ostree,systemd,dracut
python3 -I evidence/pinning/tools/list-initramfs.py OUT/usr__lib__modules__7.3.6-ogc4.1.fc45.x86_64__initramfs.img list.txt OUT/initrd prepare-root.conf
```

## Findings

1. The initrd mounts composefs with `enabled = yes`. fs-verity is not required, so the files behind `/usr` are not
   checked. Even with `enabled = verity`, only the files behind the image are checked, not the `.ostree.cfs`
   image itself; only signed mode checks it (review PF-1).
2. The command line can switch composefs off (`ostree.prepare-root.composefs=0`), but cannot switch verity on. Pinning
   needs an initramfs that TGOS builds.
3. `systemd-pcrextend`, `systemd-pcrphase-initrd.service` (PCR 11 barriers, under `measured-os`) and the `tpm2` tools are
   already in the initrd.
4. The initrd's emergency shell needs no password. The initrd's root has an empty password field, and a failed
   `ostree-prepare-root.service` isolates `emergency.target`, whose `emergency.service` runs `dracut-emergency`. This is
   THEORETICAL: read from the files, not tried.

An independent review ([review/REPORT.md](review/REPORT.md)) read the note against these files and the sources. It
confirmed the facts above and found 14 points about the design. All of them are folded into the note, D-115 and this
record.

What was not done: no boot, no VM, and no build of an initramfs. Every claim about option B in the note is THEORETICAL
until the prototype's questions are answered there.
