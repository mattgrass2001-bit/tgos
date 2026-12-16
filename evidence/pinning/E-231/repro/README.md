# E-231: does a second build of the same commit give the same TGOS initramfs? (lab build, 2 runs, 2026-12-16)

The publish workflow rebuilds a release's image from its tag and requires the digest that was tested. With TGOS's own initramfs
in the image (D-115), a release works only if the rebuild gives the same files. This is the second part of question 1 of the research
note; the first part, whether the base's own dracut command reproduces the base's initramfs, is answered in the
[README](../README.md#step-1-the-build-question-1): no.

[e231-repro.sh](e231-repro.sh), [e231-repro.log](e231-repro.log): in the lab's worktree of the prototype at
d1476ef4278b03dbe4253516673189795fb90612 (clean), with that commit's `lab/image-build.sh` (its `build-initramfs.sh` passes
`--reproducible` to dracut and drops the os-release version lines), two fresh builds one after the other, `--no-cache`, tagged
`localhost/tgos:pin-d1476ef-ra` (84 s) and `-rb` (77 s); their build evidence is in [a/](a/) and [b/](b/). They were compared with
each other and with E-231's first build `localhost/tgos:pin-d1476ef` ([images.txt](images.txt)).

**The initramfs is the same in all three builds:** `sha256sum /usr/lib/modules/7.3.6-ogc4.1.fc45.x86_64/initramfs.img` gives
`4742f54a8fe657e2c789bc71e5184e10a5c3b58928aa1735991396ecebe179f6` in each, and `initramfs-tgos.txt` names the same digest.

**The images are not the same:** three image ids (`f957842770a4...`, `7068b54cdc80...`, `91f3df5fa60a...`), and of the last three
layers the middle one differs in each build (`a4cbb7ecab00...`, `c0268fa74138...`, `173c6ab46e90...`); the other two are the same.
Of all regular files under `/usr` and `/etc`, compared by content, only two differ between `-ra` and `-rb` ([differences.txt](differences.txt),
made by hand after the script: [commands](differences-commands.txt); `/etc/hostname`
and `/etc/hosts` also show there, but podman writes those into each running container, not into the image):

- `/usr/share/tgos/build/initramfs-rebuild-base.log` and `/usr/share/tgos/build/initramfs-tgos.log`, the dracut logs that the
  prototype's build copies into the image. Each differs in one line, dracut's random temporary folder:
  `dracut[E]: FAILED: /usr/lib/dracut/dracut-install -D /var/tmp/dracut.dexeEHD/initramfs -f /root /root` against
  `.../dracut.di2fFs5/...` (and `daUPGyZ` against `dwNWNPr` in the other log).

So, as built at d1476ef, a rebuild from the tag gives another image digest, and publishing would fail. The only content differences
found among regular files under `/usr` and `/etc` are these two logs; whether they are the only cause of the different layer digest was
not shown (modes, owners, times, extended attributes, symlinks and other paths were not compared, and a build without the logs was not
tried). Writing the logs with the temporary folder's name replaced, or leaving them out of the
image, should remove the difference; that was not tried. The line itself, a failed `dracut-install ... -f /root /root`, is in both
logs of every build, the base's rebuild included; why dracut tries to install `/root` was not looked into.

## The NVIDIA variant (lab build, 2 runs)

[e231-repro-nvidia.sh](e231-repro-nvidia.sh), [e231-repro-nvidia.log](e231-repro-nvidia.log): the same checkout, on the nvidia-open base
that 0.1.8 was built on (`ghcr.io/ublue-os/bazzite-nvidia-open@sha256:42a5f8ab10f4...`, `lab/bases.sh`'s `NVIDIA_BASE`, already on the
PC), `--variant nvidia-open`, two fresh builds tagged `localhost/tgos-nvidia:pin-d1476ef-ra` (86 s) and `-rb` (78 s), build evidence in
[nvidia-a/](nvidia-a/) and [nvidia-b/](nvidia-b/) ([images-nvidia.txt](images-nvidia.txt), [differences-nvidia.txt](differences-nvidia.txt)).

- **The initramfs is the same in both builds:** `8a4f3399310a13b4d17e6bebf2e11235c338cc1e7b9fde31538217f8e6c4f866`, also in
  `initramfs-tgos.txt`. It is not the desktop image's (`4742f54a8fe6...`): the release would need a second initramfs entry for it.
- **The images differ the same way as the desktop ones:** two image ids (`b0f9ab889aa1...`, `9e4f5a7599d0...`), the middle of the last
  three layers different, and of all files under `/usr` and `/etc` only the two dracut logs, each in its one line with dracut's random
  temporary folder (`dracut.djT6F8b` against `dracut.dQsqUz3`, and `d6ltNrY` against `dINFsrB`). No other regular file there
  differs in content (the same limits as above).

The two extra NVIDIA tags were removed after the comparison.

Not shown: a rebuild on another machine (GitHub's builders), and whether `dev`'s image without the prototype rebuilds to the same
digest today (not run here). The two extra tags were removed after the comparison; `localhost/tgos:pin-d1476ef` is kept.
