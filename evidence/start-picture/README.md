# The picture of the start and the question for a disk's password (E-1050, 2026-12-24)

What it is: a black screen with TGOS's shield and one thin line from the first moment to the sign-in page, and the field for an encrypted disk's password in the place of the line. The drawing program is
[`packaging/look/draw/boot.py`](../../packaging/look/draw/boot.py). Why it may change the measured start, and what was rejected: [D-525](../../docs/decisions.md#d-525).

**In short:** the picture, the question and the pictures for switching off and for new firmware look as designed with the base's own Plymouth in a small VM (UNIT: nothing of TGOS starts there). A whole start is the lab case
`the-picture-of-the-start`; its result is recorded here when it has run. No real PC has shown it.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| `tests/test_look_boot.py` | the drawing program, the places and contrasts of all parts, the settings that Plymouth's plug-in knows, `install.sh`, `check.py` and dracut's module on a made-up base | UNIT |
| [`vm/run.py`](vm/run.py) | the base's kernel, its initramfs with fewer drivers, its Plymouth 26.134.222; `init.sh` in the place of systemd; no disk, no TPM. Pictures by QEMU, keys by QEMU | UNIT: no system starts |
| The base's dracut on the unpacked base with the look installed | the initramfs has the theme and Adwaita Sans, and no longer the old theme and its font. Fonts and Plymouth's files together are 1.53 MB instead of 1.43 MB, packed. The whole file cannot be compared: OpenSSL's dracut module had to stay out there, because the unpacked base lacks its settings | UNIT |
| The lab case `the-picture-of-the-start` | the whole image, built from the branch: a restart, a start, a second encrypted disk with a wrong password and Caps Lock, switching off, and the start proof | VIRTUAL, not run yet |

## Pictures (1920 by 1080, the small VM)

| | |
|---|---|
| [The start](pictures/1-start.png), [as it was](pictures/before-1-start.png) | [The question, seven letters typed](pictures/2-question.png) |
| [Caps Lock is on](pictures/3-caps-lock.png), [as it was](pictures/before-3-caps-lock.png) | [A message of the system while the question stands](pictures/4-a-message-beside-the-question.png) |
| [Switching off](pictures/6-switching-off.png) | [New firmware](pictures/7-firmware.png) |
| [The question and a message at 800 by 600](pictures/small-800x600.png) | |

## How much work it is

Plymouth reads all pictures of the line before it shows the first one. Clear points cost it most: it works out their color in floating point. The first version of our pictures was 364 points high and clear but for the line. Now they are 204 high
and full black outside the shield's place. One measurement each, one VM at a time, until the picture stands for 3 seconds: the first version 3.4 s of the VM's processor, this one 1.7 s, the base's picture 1.1 s.

Three measurements each with [`run.py ... speed`](vm/run.py), both VMs at the same time ([ours](vm/speed-look.txt), [the base's](vm/speed-base.txt)):

| | Processor time until the picture stands (3 s) | While it stands | Memory |
|---|---|---|---|
| TGOS | 2.18 to 2.36 s | 18 % of one processor | 29 MB |
| The base | 1.35 to 1.44 s | 7 % of one | 24 MB |

The VM has no KVM: QEMU translates every instruction, so these numbers compare the two pictures and say nothing about the time on a PC. `test_the_first_picture_does_not_wait_long_for_the_others` keeps the number of points where it is, and the lab
case fails when `plymouthd` takes 3 seconds of the processor or more in a whole start.

## What Plymouth does (two-step, 26.134.222)

- It places a picture by a share of the screen's height. Two pictures with a fixed distance therefore have to be one picture, or two that both stand in the middle, as here.
- It has one font before the disk is open: the file `/usr/share/fonts/Plymouth.ttf` in the initramfs. The size counts, the name and the weight do not.
- The names of the keyboard's layouts are one long picture, and the place of each name is compiled in. `check.py` compares the base's own picture with the one that ours was drawn from.
- The sign for Caps Lock stands to the right of the layout's name, and nothing moves the name to the left for it.
- A message stands 10 below what it calls the animation. `progress-1.png`, clear and one point wide, ends below the question and holds that place.
- Without `lock.png`, `entry.png` or `bullet.png` it gives the theme up and shows text. The build cannot go on without them.
- From the 20th letter on it draws a cut dot on the field's left edge: more letters than fit.

## The boot menu

It stays GRUB's own text, gray on black, and nothing of it changes ([D-525](../../docs/decisions.md#d-525)): a graphical one is refused by the start proof ([D-124](../../docs/decisions.md#d-124)), and the colors that a text screen has would be a strong blue or none. Black before a black start is what fits.
Pictures of the base's GRUB 2.12-84 on OVMF with made-up entries that carry the real titles (UNIT): [100 by 31](pictures/boot-menu-100x31.png), and [80 by 25](pictures/boot-menu-80x25.png), the text screen that every UEFI firmware has. Every line of a tested
version is whole there; a developer build's line for General mode loses the last two letters.

## Not shown

- A real PC, a real monitor, a graphics card's own driver, two screens. A picture for a scale of 2 is drawn by Plymouth from the same files, so the shield's edges are softer on a 4K screen.
- The question for the security chip's PIN and for a FIDO key: the same field, with systemd's own words.
- The words of the question are systemd's ([KI-660](../../docs/known-issues.md)).
