# The installer's look: unfinished

State of 2026-12-24. Nothing here is in a build yet, nothing was reviewed, and no installation ran with it. The pictures so far come from the real installer in a container (UNIT), not from a PC or a VM.
The look must stay removable by leaving `packaging/look` out, it must never hide or shorten a warning about erasing a disk, and the plain installer must work when the look fails to load.

## What is there

- `packaging/look/draw/installer.py OUT_DIR [dark|light] [FONT.ttf]` writes the files that go over the installer: style sheet, signs, wallpaper, English words, and `look.py`, which Anaconda loads before its first page. `tgos.plain` among the start words turns it off.
- `lab/installer-pages/`: `run.py` starts the installer of an unpacked ISO with made-up disks, `tour.py NAME OUT_DIR [STEP...]` walks through its pages and questions, takes a picture of each and names words that are cut or outside their window.
- Dark and light: 29 pages and questions were looked at, and the check found nothing cut on them.

## What is left

1. **Manual partitioning** (`custom_storage.glade`): the list of mount points has fixed colors and can't be read in dark, "Update settings" is cut at the lower edge, and `check()` in `helpers.py` doesn't notice either. The advanced page was not looked at yet.
2. **Before the first page** the screen is plain gray for about 15 seconds in the container. `etc/dconf/db/local.d/50-tgos-look` and the drop-in for `anaconda.service` set the wallpaper instead, but it did not show in the container, and neither did a plain color. [UNTESTED] in a VM. Take both files out if it doesn't show there either.
3. Pages not looked at: the kernel key's page (`image/installer/product`, it has its own style sheet), the crash window, the network and time server questions, too little space on a disk (the new messages of pull request 374), a user name that is taken.
4. Small and large screens, right to left, other languages, many disks, only the keyboard.
5. Automatic checks: contrast, every warning of the plain installer still there in full, a limit for the time of a page change, and each part failing on purpose.
6. The build: `lab/iso-interactive-finish.sh` (after pull request 374) and the font through `lab/image-iso.sh`. `tests/test_interactive_iso.py` names the exact files of `product.img`. `lab/install-cases.py` clicks at the old positions in `two-equal-disks`, and `lab/beside-windows-test.sh` looks for "Deployment complete" in the log, which has other words now.
7. `tests/test_look_installer.py`, a README for `lab/installer-pages` and the hook in its `inside.py` cleaned up, the records (E-1075 to E-1079, D-540 to D-544, KI-690 to KI-694).
8. The pictures in dark and light beside the finished screens, then an independent review and an installation in a VM. Only then into `dev`.
