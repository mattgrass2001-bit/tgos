# The installer's pages without a PC

These programs show the graphical installer (Anaconda) of a TGOS ISO in a container, on a screen that exists only in memory, with made-up disks. It is the installer's own code, its own windows and its own
window manager, so a page looks as on a PC. Nothing can be installed in it, and no disk of the machine is visible. Level: UNIT. An installation is tested in a virtual PC with
[lab/install-cases.py](../install-cases.py), case `installed-by-hand`.

It needs root, `gcc`, `xorriso` and `squashfs-tools`, no KVM and no graphics card. A walk through all pages takes about two minutes.

```
run=lab/installer-pages/run.py
python3 $run unpack tgos-installer.iso /var/tmp/installer                      # once, 3 GB
python3 -I packaging/look/draw/installer.py /var/tmp/look dark                 # the look; or light, and a font as the third word
python3 $run start one /var/tmp/installer --over image/installer/product --over /var/tmp/look --size 1366x768
python3 lab/installer-pages/tour.py one /var/tmp/pictures                      # or only some: ... main disk disk-reclaim
python3 $run stop one
```

Without the second `--over` it is the plain installer, and `--lang de_DE.UTF-8` is another language.

| File | What it does |
|---|---|
| `run.py` | starts and stops the installer, runs Python code in its window program, takes pictures of its screen |
| `tour.py` | goes through 53 pages and questions, takes a picture of each, and names what is cut, outside its window or its part that scrolls, larger than the screen, or not what the installer knows (another disk shown as chosen, a sign at the wrong entry). It ends with 1 when it named something in the look, and when a part of the look failed or the look is not there |
| `same_words.py PLAIN LOOK` | compares what could be read on two walks, one without the look: no warning may get lost or shorter. Both walks have to have the same steps. What is left out on purpose is a list in the file |
| `speed.py NAME` | how long a click waits for its first picture, and the longest time between two pictures while a page fades in; it fails above its limits |
| `helpers.py` | what `tour.py` runs in the installer: open a page, press a button, type, check |
| `inside.sh`, `inside.py`, `open.c` | the inside of the container: the services that the installer needs, the made-up disks, the pictures |

The words of a tour's steps are in `tour.py`. A step that is not chosen is still done when a later one needs it.
