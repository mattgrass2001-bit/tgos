# The look of the programs of other makers: what was seen where (E-1040 to E-1043, 2026-12-24)

How it is built: [packaging/look](../../../packaging/look/README.md). Why: [D-520](../../../docs/decisions.md#d-520). The desktop itself: [the record of the look](../README.md).

**In short:** WRITTEN AT THE END

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests | the program that writes the GTK 3 theme, corners, weights, sizes and times of both sets of rules, the build on made-up bases | UNIT |
| A container | the pinned base (Bazzite 45.20261221) unpacked, its own programs on Plasma 6.8.4 and another compositor (sway), without a graphics card: pictures in light and dark, clicks and typing | UNIT: nothing started |

## Programs made with GTK 3 and GTK 4 (E-1040)

Seen in light and dark, each picture looked at: the store, the security dashboard, Disks (with three made-up disks), Firewall (with a running `firewalld`), Input Remapper (with three made-up devices), Web Apps, a page with every part that GTK 3 has, questions of GTK 3
and GTK 4, and boxes of `zenity`, `yad` and `kdialog`.

- **Disks wrote dark words on dark blue.** It paints the chosen partition itself, in the color that a theme calls `theme_selected_bg_color`, and writes on it in the color of its other words. That color is the pale blue of a chosen line now, for every program that paints with it.
- **A question of GTK 3 was black on dark gray.** adw-gtk3 writes the color of light's text as a number (`rgba(0, 0, 6, ...)`) in 13 places. All of them are the color of the text now, and a test finds a number that a change of the settings would not reach.
- **Rules that lost.** adw-gtk3 names every state of a tab or a button, so shorter rules behind it do nothing, and GTK says nothing about it. This was seen only on pictures.
- **The base's own GTK reads the rules in the build.** With a wrong word added on purpose to one file for GTK 3 and the one for GTK 4, `check.py`, which the build runs at its end, failed and named the line.

Not seen here: Lutris, which opens no window in the container, and any window with the frame of KWin.
