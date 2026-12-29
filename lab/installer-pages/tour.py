#!/usr/bin/env python3
"""A walk through every page and question of the installer that run.py started: a picture of each, and what can be checked without eyes.

  tour.py NAME OUT_DIR [STEP...]     STEP: only these (the others of the same page are done too, without a picture)

OUT_DIR/texts.json has all that could be read on each, for same_words.py.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from run import Installer

HUB = "print(leave())"
CLOSE, ACCEPT = "print(close())\0", "answer(1)\0"         # a question goes only when the command is over
AGAIN = "print(enter('StorageSpoke')); part('autopartRadioButton').set_active(True); print(pick('nvme0n1')); " + HUB
# name, what to do, how long until it stands, what closes it
STEPS = [
    ("welcome", "", 2.5, "print(press('Continue')); wait_for_hub()"),
    ("main", "", .8, ""),
    ("keyboard", "print(enter('KeyboardSpoke'))", .5, ""),
    ("keyboard-add", "ask(lambda: press('addLayoutButton'))", 1.2, CLOSE),
    ("keyboard-options", "ask(lambda: press('Options'))", .8, CLOSE + HUB),
    ("languages", "print(enter('LangsupportSpoke'))", .5, HUB),
    ("time", "print(enter('DatetimeSpoke'))", .5, ""),
    ("time-servers", "ask(time_servers)", .8, CLOSE + HUB),
    ("disk-none", "print(enter('StorageSpoke'), pick())", .6, ""),
    ("disk", "print(pick('nvme0n1'))", .5, ""),
    ("disk-summary", "ask(lambda: press('summary_button'))", .6, CLOSE),
    ("disk-refresh", "ask(lambda: press('refresh_button'))", .6, CLOSE),
    ("disk-passphrase", "part('encryptionCheckbox').set_active(True); ask(lambda: press('Done'))", 1.2, CLOSE + "part('encryptionCheckbox').set_active(False)"),
    ("disk-too-full", "print(pick('sda')); ask(lambda: press('Done'))", 1.2, CLOSE),
    ("disk-reclaim", "part('reclaimCheckbox').set_active(True); ask(lambda: press('Done'))", 1.2, ""),
    ("disk-reclaim-all", "print(press('Delete All', 'Delete all'))", .5, CLOSE + "part('reclaimCheckbox').set_active(False); pick('nvme0n1'); " + HUB),
    ("disk-add", "print(enter('StorageSpoke')); print(press('addSpecializedButton'))", 1.5, "press('Done'); settle(.6); " + HUB),
    ("custom", "print(enter('StorageSpoke'), pick('nvme0n1')); part('customRadioButton').set_active(True); print(press('Done'))", 2.5, ""),
    ("custom-made", "ask(lambda: press('Click here to create them automatically.'))", 2.5, ""),
    ("custom-add", "ask(lambda: press('addButton'))", .6, CLOSE),
    ("custom-disks", "ask(lambda: press('Modify...'))", .6, CLOSE),
    ("custom-remove", "ask(lambda: press('removeButton'))", .6, CLOSE),
    ("custom-done", "ask(lambda: press('Done'))", 1.5, ACCEPT + AGAIN),
    ("advanced", "print(enter('StorageSpoke'), pick('nvme0n1')); part('blivetguiRadioButton').set_active(True); print(press('Done'))", 3, ""),
    ("advanced-new", "ask(lambda: press('button_add'))", 1, CLOSE),
    ("advanced-done", "ask(lambda: press('Done'))", 1.5, AGAIN),
    ("network", "print(enter('NetworkSpoke'))", .6, ""),
    ("network-add", "ask(lambda: press('add_toolbutton'))", .6, CLOSE),
    ("network-settings", "print(press('Configure...'))", 3, "import os; os.system('pkill nm-connection'); settle(.5); " + HUB),
    ("root", "print(enter('PasswordSpoke'))", .5, ""),
    ("root-on", "part('enable_root_radio').set_active(True)", .7, "part('disable_root_radio').set_active(True); " + HUB),
    ("account", "print(enter('UserSpoke'))", .5, ""),
    ("account-weak", "fill(fullname_entry='Alex Player', password_entry='abc', password_confirmation_entry='abc')", .6, ""),
    ("account-reserved", "fill(username_entry='power', password_entry='Blue-Lantern-42-Road', password_confirmation_entry='Blue-Lantern-42-Road')", .6, ""),
    ("account-good", "fill(username_entry='alex', password_entry='Blue-Lantern-42-Road', password_confirmation_entry='Blue-Lantern-42-Road')", .6, ""),
    ("account-advanced", "ask(lambda: press('advanced_button'))", .6, CLOSE + HUB),
    ("main-ready", "", 1, ""),
    ("quit", "ask(lambda: press('Quit'))", .6, CLOSE),
    ("error", "ask(lambda: main_error('The installation was stopped due to an error which occurred while running in non-interactive cmdline mode. The disk did not answer.'))", .6, CLOSE),
    ("progress", "to_progress(.42, 'Copying TGOS to the disk')", .8, ""),
    ("progress-done", "finished()", .5, ""),
    ("key", "kernel_key()", .8, ""),
    ("key-off", "kernel_key(off=True)", .8, ""),
    ("crash", "GLib.idle_add(lambda: 1 / 0)", 2.5, ""),
]


def main(argv: list[str]) -> int:
    one, out, only = Installer(argv[0]), Path(argv[1]), argv[2:]
    out.mkdir(parents=True, exist_ok=True)
    one.do("", helpers=True)
    texts = {}
    pages = {"welcome", *(name.partition("-")[0] for name in only or [n for n, *_ in STEPS])}
    for name, code, settle, after in STEPS:
        if name.partition("-")[0] not in pages:
            continue
        said = one.do(code) if code else ""
        if not only or name in only:
            one.picture(out / f"{name}.png", settle)
            faults = one.do("print(*check(), sep='\\n')").strip()
            texts[name] = json.loads(one.do("print(texts())"))
            print(f"{name:18} {said.strip()[:60]!r:40} {faults or 'fine'}".replace("\n", "\n" + " " * 20), flush=True)
        else:
            time.sleep(settle)
        first, _, then = after.rpartition("\0")
        for _ in range(5 if first else 0):
            said = one.do(first)
            time.sleep(.5)
            if "closed" not in said:
                break
        said += one.do(then) if then else ""
        if "Traceback" in said or "still" in said:
            print(f"{name}: {said}")
    (out / "texts.json").write_text(json.dumps(texts, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
