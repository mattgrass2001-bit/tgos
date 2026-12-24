# The base's real Plasma without a virtual machine

These scripts start KWin and Plasma's shell of the unpacked Bazzite base (45.20261221, Plasma 6.8.4) on virtual screens. They need root, but no VM and no
graphics card. Many cases of [the rounds](../README.md) about notices, windows and several screens were shown this way. The level is UNIT: programs of the
base in a private file system, not a whole PC.

```
python3 -I tools/unpack-base.py --help                      # once: unpack the base, here into /srv/base/root
OUTPUTS=2 evidence/edge-case-rounds/plasma-without-a-vm/enter.sh two-screens.sh
PRE=popups-off.pre evidence/edge-case-rounds/plasma-without-a-vm/enter.sh popups-off.sh
LOUD=1 PRE=popups-off.pre evidence/edge-case-rounds/plasma-without-a-vm/enter.sh popups-off.sh      # the control
```

| File | What it does |
|---|---|
| `enter.sh CASE.sh` | Lays a file system over the base, copies TGOS's Python package, its two notice programs and its desktop entries from `$TREE` into it, and starts the session. Its head lists the settings |
| `session.sh` | Starts KWin and Plasma's shell and gives a case its helpers: `windows` (every window with its layer, the lowest first), `held_back`, `script`, `click`, `picture`, `shell` |
| `shim.c` | Answers for `/dev/udmabuf`, which a container has not. Without it KWin takes no pictures there |
| `win.py`, `fake.py`, `dump.js`, `shot.py`, `facts.py` | A window, also one that fills a screen; pressed buttons and keys; the list of windows; a picture; the stand-ins for the files that root writes |
| `two-screens.sh` | UI-04: a game fills the first screen, the focus is on the second. On `ae80e48f` an ordinary notice has layer 4 under the game's 5, and is noted as told; an urgent one has layer 7 |
| `popups-off.sh` | DB-02: pop-ups are off for the dashboard. On `ae80e48f` no notice appears, the two urgent ones neither, and all are noted as told. The control shows them |

Limits: no login screen, no screen lock, no graphics driver and no real monitor. On a busy machine Plasma needs longer than the pauses allow. Then the first
lines of a case are wrong, for example `held back: b false` for a game that has the focus; run it again.
