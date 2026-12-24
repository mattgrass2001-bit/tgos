# The app style: where it stopped (2026-12-24)

Unfinished. Nothing here is in `dev`, and no built system has it. Delete this file before the merge.

**What it is.** The buttons, fields, lists, tabs, menus and questions of KDE's programs in the look of TGOS: a Qt style of our own, made from
Breeze 6.8.4 (`packaging/look/build/style/patches/`), with changed copies of KDE's QML files compiled into it (`packaging/look/build/style/qml/`).
Breeze stays beside it. The first stage of the image builds it (`packaging/look/build/run.sh`).

**Seen, light and dark, only in a KWin session in a container (no level: not a record):** Files, Settings (main pages), Terminal, Text Editor, Code Editor,
Archives, System Monitor, opening and saving, properties, each program's settings window, passwords, permission questions, printing, "not responding",
Remote Desktop, colored messages, grayed-out controls.

**Not done**

1. The image was never built with it. The build step ran only on a made-up base, and not with the newest files. Start with `bash packaging/look/build/run.sh`.
2. The unit tests were not run as a whole since the merge of `dev`. No tests of its own yet (planned: `tests/test_look_apps.py`), no lab case, no speed limit in `bench/uiperf.py`.
3. No run on a test PC and no independent review. It must show that a program still starts with Breeze when the style is missing, fails to load or was built for another Qt,
   and that a system without `packaging/look` still builds and starts.
4. No records yet: D-500 (own style instead of Union), D-502 (own QML files asked first, through the private Qt call `prependCachedUnitLookupFunction`), E-1001 onwards, the NOTICE
   entry for the changed KDE files, the look's README, docs/status.md. D-501 and E-1000 are written.
5. Flaws known: 16 pixels too much below the tabs of Terminal and Files (the corner widget's layout takes the usual margin of 8; `PM_LayoutTopMargin` of a corner widget
   should give 4 or 0); the arrows of number fields are a little large; a grayed-out slider shows no accent color; the title "KWin Kill Helper"; "KDE Wallet Service",
   "Plasma Print Queue Manager" and "Bazzite Support" in a few windows; `tgos.themerc` for the page "Application Style" is missing.
6. Not looked at: about 50 pages of Settings one by one, Bluetooth, Wi-Fi and VPN windows, desktop editing and wallpaper settings, scale 2, 14-point letters, German, Arabic.
