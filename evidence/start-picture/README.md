# The picture of the start and the question for a disk's password (E-1050, E-1051, 2026-12-24 and 25)

What it is: a black screen with TGOS's shield and one thin line, from the moment Plymouth draws until the sign-in page comes, and the field for an encrypted disk's password in the place of the line. The drawing program is
[`packaging/look/draw/boot.py`](../../packaging/look/draw/boot.py). Why it may change the measured start, and what was rejected: [D-525](../../docs/decisions.md#d-525).

**In short:** the picture, the question, switching off and the screens of an update look as designed with the base's own Plymouth in a small VM (UNIT: nothing of TGOS starts there). When `plymouthd` ends by a fault while the question stands (a SIGSEGV and
a SIGKILL were tried), the question comes back as text, and the password typed there opens the disk (UNIT, the same VM with the base's systemd); with the base alone the screen stays black and nobody asks again. Whole starts are the lab case `the-picture-of-the-start`; its result is recorded here when it has
run. No real PC has shown it.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| `tests/test_look_boot.py` | the drawing program, the places and contrasts of all parts, the settings and the names of pictures that Plymouth's plug-in knows, `install.sh`, `check.py` and dracut's module on a made-up base | UNIT |
| [`vm/run.py`](vm/run.py) `scene`, `words`, `speed` | the base's kernel, its initramfs with fewer drivers, its Plymouth 26.134.222; `init.sh` in the place of systemd; no disk, no TPM. Pictures by QEMU, keys by QEMU. The question's words and the disk's name in them are written by hand | UNIT: no system starts |
| [`vm/run.py`](vm/run.py) `crash`, `killed`, `emergency` | the same with the base's systemd and a disk encrypted for the test; while the question stands `plymouthd` gets a SIGSEGV ([with TGOS's files](vm/crash-look.txt), [with the base's](vm/crash-base.txt)) or a SIGKILL ([TGOS's](vm/killed-look.txt), [the base's](vm/killed-base.txt)), or it crashes when an emergency shell tells it to end ([TGOS's](vm/emergency-look.txt), [the base's](vm/emergency-base.txt)): that shell stays | UNIT: no system starts |
| The base's dracut on the unpacked base with the look installed | the initramfs has the theme, Adwaita Sans and both unit files, and `check.py initramfs`, which the image build runs, finds nothing missing. Fonts and Plymouth's files are 2.61 MB unpacked instead of 1.88. The whole file (about 267 MB) cannot be compared: OpenSSL's dracut module had to stay out there, because the unpacked base lacks its settings | UNIT |
| The lab case `the-picture-of-the-start` | the whole image, built from the branch: a restart, a start, a second encrypted disk with a wrong password and Caps Lock, switching off, and the start proof | VIRTUAL, not run yet |

## Pictures (1920 by 1080, the small VM)

| | |
|---|---|
| [The start](pictures/1-start.png), [as it was](pictures/before-1-start.png) | [The question, seven letters typed](pictures/2-question.png) |
| [Caps Lock is on](pictures/3-caps-lock.png), [as it was](pictures/before-3-caps-lock.png) | [A message of the system while the question stands](pictures/4-a-message-beside-the-question.png) |
| [Switching off](pictures/6-switching-off.png) | [New firmware](pictures/7-firmware.png) (nothing in TGOS shows the screens of an update today) |
| [The question and a message at 800 by 600](pictures/small-800x600.png), [new firmware there](pictures/small-7-firmware-800x600.png) | [A question too short for this screen](pictures/a-short-question-1920x1080.png): its words are missing, the lock says what the field is for (KI-661) |
| [After a crash of Plymouth](pictures/after-a-crash.png) | [The same with the base's files](pictures/before-after-a-crash.png) |

"As it was" is a VM without a logo in its firmware. On a PC whose firmware hands one over, the base shows the maker's logo above its spinner; TGOS shows its shield instead.

## How much work it is

Nine measurements each with [`run.py ... speed`](vm/run.py), both VMs at the same time ([ours](vm/speed-look.txt), [the base's](vm/speed-base.txt)):

| | Processor time of `plymouthd` up to 3 seconds after the command to show | While the picture stands | Memory |
|---|---|---|---|
| TGOS | 2.92 to 3.38 s | 15 to 24 % of one processor | 29 MB |
| The base | 1.33 to 2.22 s | 8 to 15 % of one | 23 to 24 MB |

The VM has no KVM: QEMU translates every instruction, and floating point is far slower there than on a processor, so these numbers compare the two pictures and say nothing about the time on a PC. Plymouth reads all pictures of the line before it shows the first one, and it works a
clear point out in floating point. With full black points around the line instead the first step took 2.2 to 2.4 s here, but then every point of the picture is worked out again thirty times a second on a screen with a scale of 2 (4K), which clear points are not. So they are clear.
A test keeps the number of points where it is, and the lab case fails when `plymouthd` takes 3 seconds of the processor or more in a whole start.

## What Plymouth does (two-step, 26.134.222)

- It places a picture by a share of the screen's height. Two pictures with a fixed distance therefore have to be one picture, or two that both stand in the middle, as here. The bar of an update has only a share: it is in the place of the line at 1080 lines, 45 points higher at 600 and 33 lower at 1440.
- It has one font before the disk is open: the file `/usr/share/fonts/Plymouth.ttf` in the initramfs. The size counts, the name and the weight do not. Letters that Adwaita Sans lacks, or that are not ASCII while the start has no language yet, are boxes, with the base's font too.
- It loses words that are narrower than an eighth of the screen (KI-661). A theme cannot help it: hence the size of 13 points and the lock in the field.
- `lock.png` stands directly left of `entry.png`, and both are centered together. The field is drawn as one and cut in two.
- The names of the keyboard's layouts are one long picture, and the place of each name is compiled in. `check.py` compares the base's own picture with the one that ours was drawn from. A layout without a drawn name shows its short name and no sign.
- The sign for Caps Lock stands to the right of the layout's name, and nothing moves the name to the left for it.
- A message stands 10 below what it calls the animation. `progress-1.png`, clear and one point wide, ends below the question and holds that place.
- Without `lock.png`, `entry.png` or `bullet.png` it gives the theme up and shows text. dracut goes on without a word when a file is missing, so the build reads the finished initramfs back.
- From the 20th letter on it draws a cut dot on the field's left edge: more letters than fit.
- `Title` and `SubTitle` are translated only when they are the base's own sentences. Ours are.
- With `UseEndAnimation` left out, the line is gone for the rest of the way after an update's screen.
- With `console=ttyS0` on the kernel's line it shows text instead of the picture, unless `plymouth.ignore-serial-consoles` is there too. The lab's PCs have that word, so the lab case takes it off first.
- On a PC with an encrypted disk the picture comes only when the graphics card's own driver is there: the base's `UseSimpledrmNoLuks=1` does not count then.
- The text of `plymouth ask-question` (a question with letters that can be read) would be black on black in this theme. Nothing in the base or in TGOS asks that way; a password is drawn as dots.
- At a scale of 2 the last letter of a message that comes while the question stands is cut in half until the next drawing.

## The boot menu

It stays GRUB's own text, gray on black, and nothing of it changes ([D-525](../../docs/decisions.md#d-525)): a graphical one is refused by the start proof ([D-124](../../docs/decisions.md#d-124)), and the colors that a text screen has would be a strong blue or none. Black before a black start is what fits.
Pictures of the base's GRUB 2.12-84 on OVMF ([`vm/menu.sh`](vm/menu.sh)) with made-up entries that carry the titles of a developer build and a tested version (UNIT): [100 by 31](pictures/boot-menu-100x31.png), and [80 by 25](pictures/boot-menu-80x25.png), the text screen that every UEFI firmware has.
Every line of a tested version is whole there; a developer build's line for General mode loses the last three letters.

## Not shown

- A real PC, a real monitor, a graphics card's own driver, two screens. A picture for a scale of 2 is drawn by Plymouth from the same files, so the shield's edges are softer on a 4K screen.
- The question for the security chip's PIN with a real chip, and for a FIDO key: the same field, with systemd's own words. Only the words were tried.
- The words of the question are systemd's ([KI-660](../../docs/known-issues.md)).
