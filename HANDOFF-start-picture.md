# Hand-off: the picture of the start (pull request 385, D-525)

Paused on 2026-12-24 with the repairs of a review half done. **Do not merge it like this:** it changes the measured start, and no whole start has shown the picture yet. `dev` without it has the base's picture and
is not touched by any of this. Delete this file before the merge.

## Done on this branch
- The theme, the pictures, the dracut module, tests, records, the case `the-picture-of-the-start`.
- From the review: the points outside the line are clear again (a screen with a scale of 2 works through every other point thirty times a second); the line is never empty; `UseEndAnimation=false` in every mode;
  the base's own words for updates, which are translated; the title nearer the bar; tests for the shield's brightness and shape, damaged PNGs, the theme's values, the width of the layouts' names.
- `bench/tests/test_wlframes_pace.py`: up to two late pictures in a run are the machine's. It had failed on a busy machine of GitHub's (one gap of 0.127 s in each of three tries). With one late wake-up planted in each
  run the old test fails and the new one passes, and a pace that is 20 % off still fails.

## Left, the most important first
1. **A short question has no words.** Plymouth 26.134 puts the label at a negative place (`two-step/plugin.c`, `label_width = screen_width * 100 / 80`) and `label-freetype` then counts wrong: a line narrower than an eighth of
   the screen lands 2^25 points away. "Please enter LUKS2 token PIN" is gone from 1600x900 up, "Please enter TPM2 PIN" from 1366x768 up. The base's 12 points show a little more than our 10. Plan: `Font=Adwaita Sans 13`, and a
   lock sign at the left end of the field: `lock.png` stands directly left of `entry.png`, so the two can be drawn as one field.
2. **`46tgos-look` must not delete the base's font.** With one font for everything in fontconfig and an initramfs built on the PC, `Plymouth-monospace.ttf` leads nowhere, `plymouthd` dies, and an encrypted disk is never asked for.
   Leave the file (0.6 MB) and only turn `Plymouth.ttf`.
3. **The build does not read the picture back from the initramfs.** dracut ends with 0 when the module fails. Section 7c of `image/build/build.sh` has to compare the theme's files, `Theme=tgos`, `two-step.so`, `label-freetype.so`
   and the font's link, with a check that lives in `packaging/look`. `check.py` also has to look for the names of the pictures in `two-step.so` and `libply-splash-graphics.so`, for the drawn files, and compare the
   layouts' places with the picture of their names.
4. **The lab case cannot see the picture.** The lab's PC has `console=ttyS0` on the kernel's line, and Plymouth then shows text. Take both `console=` words away first, as `a_forgotten_login_password` does. Then: a test of its
   own for the sign-in page (any picture that is not the shield counts as it today), the check after the right password can never fail, Caps Lock and the empty field after a wrong password are not checked, 0 passes as processor time,
   and the pictures kept have to be the ones that were judged. A planted fault for each in `tests/test_edge_cases_lab.py`.
   Three more points of the edge-case search belong to 3 and 4. We have not tried them again yet:
   - Change only the `Theme` line of `plymouthd.defaults`, never the whole file: with a shorter one `plymouthd` dies on every PC without a serial console, and the lab's VM looks healthy. The build has to stop unless
     `Theme=tgos`, `ShowDelay`, `DeviceTimeout` and `UseSimpledrmNoLuks` are in the image and in the finished initramfs.
   - Never write `UseSimpledrm=1`: dracut then leaves every graphics driver out. The read-back should also ask for `amdgpu`, `i915`, `xe` and `nouveau`, or what the NVIDIA base has.
   - In 0.1.10 too: when `plymouthd` crashes while the passphrase is asked for, nobody asks again and the start waits for ever. A drop-in for `plymouth-start.service` in the initramfs with
     `OnFailure=systemd-ask-password-console.path` should bring the question as text. Take it with this change if it works in the small VM.
5. Words with letters that Adwaita Sans lacks (Japanese, for example) in a disk's name: see what stands there. A keyboard layout without a drawn name shows only its short name and no sign.
6. **Records:** D-525 and E-1050 say more than was seen in some places: Bazzite's logo and the PC maker's logo (not Fedora's) stand there today; INV-17, `image/README.md`, `docs/architecture.md`, `docs/overview.md` and the header of
   `build-initramfs.sh` name `tgos-pin` as the only addition; the bar of an update is in the line's place at 1080 lines only; 1.53 and 1.43 MB are unpacked sizes; the times without a log (3.4, 1.7, 1.1 s) go out, and the speed
   has to be measured again with the clear points, both pictures at once on a quiet machine; the example question is made up; the wrong password was read, not seen; a visible answer to `plymouth ask-question` cannot be
   seen; the 100 by 31 picture of the boot menu shows an old title; the shell check's glob in `docs/build-and-test.md` lacks the new module.
7. Take the pictures in `evidence/start-picture/pictures` again.

## Before the merge
A whole start in the lab with the start proof, an encrypted disk that opens, the update from 0.1.10 and the way back, all on the final commit (`lab/github/request.txt` has the lines; empty it before the merge). The pictures of the
first moment, the disk's question and the change to the sign-in page have to be looked at.
