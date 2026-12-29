#!/usr/bin/env python3
"""A walk through every page and question of the installer that run.py started: a picture of each, and what can be checked without eyes.

  tour.py NAME OUT_DIR [STEP...]     STEP: only these (the others of the same page are done too, without a picture)

OUT_DIR/texts.json has all that could be read on each, for same_words.py. Ends with 1 when a page with the look has a fault, when a step did not come about, or when a part of the look failed.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from run import Installer

HUB = "print(leave())"
CLOSE, ACCEPT = "print(close())\0", "answer(1)\0"         # a question goes only when the command is over
AGAIN = "print(enter('StorageSpoke')); part('autopartRadioButton').set_active(True); print(pick('nvme0n1')); " + HUB
DID_NOT = r"Traceback|\b(none|off|still)\b(?! left)"        # what a helper says when there was nothing to press, or the page did not change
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
    ("disk-again", HUB + "; print(enter('StorageSpoke'))", .6, ""),
    ("disk-passphrase", "part('encryptionCheckbox').set_active(True); ask(lambda: press('Done'))", 1.2, CLOSE + "part('encryptionCheckbox').set_active(False)"),
    ("disk-too-full", "print(pick('sda')); ask(lambda: press('Done'))", 1.2, CLOSE),
    ("disk-reclaim", "part('reclaimCheckbox').set_active(True); ask(lambda: press('Done'))", 1.2, ""),
    ("disk-reclaim-all", "print(press('Delete All', 'Delete all'))", .5, CLOSE + "part('reclaimCheckbox').set_active(False); pick('nvme0n1')"),
    ("disk-errors", "ask(disk_errors)", 1, CLOSE + HUB),
    ("disk-add", "print(enter('StorageSpoke')); print(press('addSpecializedButton'))", 1.5, "press('Done'); settle(.6); " + HUB),
    ("custom", "print(enter('StorageSpoke'), pick('nvme0n1')); part('customRadioButton').set_active(True); print(press('Done'))", 2.5, ""),
    ("custom-made", "soon(lambda: press('Click here to create them automatically.'))", 2.5, ""),
    ("custom-add", "ask(lambda: press('addButton'))", .6, ""),
    ("custom-add-used", "next(x for x in walk(question()) if isinstance(x, Gtk.Entry)).set_text('/'); print(press('Add Mount Point', 'Add mount point'))", .5, CLOSE),
    ("custom-disks", "ask(lambda: press('Modify...'))", .6, CLOSE),
    ("custom-done", "ask(lambda: press('Done'))", 1.5, ACCEPT + AGAIN),
    ("custom-there", "print(enter('StorageSpoke'), pick('sda')); part('customRadioButton').set_active(True); print(press('Done')); settle(2); print(pick_partition('sda2'))", .6, ""),
    ("custom-remove", "ask(lambda: press('removeButton'))", .6, CLOSE),
    ("custom-several", "print(pick_partition('sda1'), pick_partition('sda2', too=True))", .6, AGAIN),
    ("advanced", "print(enter('StorageSpoke'), pick('nvme0n1')); part('blivetguiRadioButton').set_active(True); print(press('Done'))", 3, ""),
    ("advanced-new", "ask(lambda: press('button_add'))", 1, CLOSE),
    ("advanced-done", "soon(lambda: press('Done'))", 1.5, AGAIN),
    ("advanced-there", "print(enter('StorageSpoke'), pick('sda')); part('blivetguiRadioButton').set_active(True); print(press('Done')); settle(2); part('treeview_logical').set_cursor(1)", 1, ""),
    ("advanced-delete", "ask(lambda: press('button_delete'))", 1, "answer(Gtk.ResponseType.OK)\0"),
    ("advanced-deleted", "", .8, AGAIN),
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
    ("account-no-administrator", "print(enter('UserSpoke')); part('admin_checkbox').set_active(False); " + HUB, .6, "print(enter('UserSpoke')); part('admin_checkbox').set_active(True); " + HUB),
    ("main-ready", "", 1, ""),
    ("quit", "ask(lambda: press('Quit'))", .6, CLOSE),
    ("error", "ask(lambda: main_error('The following error occurred while installing the payload. This is a fatal error and installation will be aborted.\\n\\nThe command \\'ostree container image deploy --sysroot=/mnt/sysimage --image=/run/install/repo/container --transport=oci\\' exited with the code 1:\\nerror: Importing: Unencapsulating base: Layer sha256:0123456789: failed to write the file system: No space left on device'))", .6, CLOSE),
    ("progress", "to_progress(.42, 'Copying TGOS to the disk')", .8, ""),
    ("progress-done", "finished()", .5, ""),
    ("key", "kernel_key()", .8, ""),
    ("key-off", "kernel_key(off=True)", .8, ""),
    ("crash", "ask(lambda: 1 / 0)", 2.5, ""),
]
# What has to be seen in these steps with the look, whatever the language
STANDS = {
    "custom-add-used": "any(isinstance(x, Gtk.Label) and seen(x) and x.get_style_context().has_class('tgos-bad') for x in walk(question()))",       # the error in red
    "account-no-administrator": "all(seen(spoke(name).selector.tgos_needed) for name in ('UserSpoke', 'PasswordSpoke'))",        # a change on either page is enough
    "progress-done": "json.dumps(INSTALLING.builder.get_object('rebootLabel').get_text().partition('\\n')[0]) in texts()",         # that it is installed
    "key": "KEY.builder and __import__('org_tgos_kernel_key.kernel_key', fromlist=['x']).PASSWORD in texts()",
}
STANDS["key-off"] = STANDS["key"]
STANDS |= dict.fromkeys(("keyboard", "time", "disk-again", "network"), "main().get_focus() is page().tgos_done")       # or the first Enter changes something on the page
STANDS["advanced-deleted"] = "any(c.isdigit() for c in part('summary_label').get_text())"                   # what waits to be done


def main(argv: list[str]) -> int:
    one, out, only = Installer(argv[0]), Path(argv[1]), argv[2:]
    out.mkdir(parents=True, exist_ok=True)
    one.do("", helpers=True)
    texts, wrong = {}, []
    pages = {"welcome", *(name.partition("-")[0] for name in only or [n for n, *_ in STEPS])}
    for name, code, settle, after in STEPS:
        if name.partition("-")[0] not in pages:
            continue
        said = one.do(code) if code else ""
        time.sleep(settle)
        if way := re.search(r"\b(ask|soon)\(", code):
            said += one.do("print(asked())" if way[1] == "ask" else "print(SOON)")
        came = not re.search(DID_NOT, said)
        if not only or name in only:
            one.picture(out / f"{name}.png")
            faults = ("" if came else "DID NOT COME ABOUT\n") + one.do("print(*check(), sep='\\n')").strip()
            if name in STANDS and "True" not in one.do(f"print(not hasattr(main(), 'tgos_look') or bool({STANDS[name]}))"):
                faults += "\nNOT THERE: " + STANDS[name]
            texts[name] = json.loads(one.do("print(texts())"))
            print(f"{name:18} {said.strip()[:60]!r:40} {faults or 'fine'}".replace("\n", "\n" + " " * 20), flush=True)
            wrong += [name] * bool(faults)
        elif not came:
            wrong.append(name)
            print(f"{name}: {said}")
        first, _, then = after.rpartition("\0")
        said = ""
        for _ in range(5 if first else 0):
            said = one.do(first)
            time.sleep(.5)
            if "closed" not in said:
                break
        said += one.do(then) if then else ""
        if re.search(DID_NOT + "|closed", said):
            wrong.append(name)
            print(f"{name}: what closes it did not: {said}")
    (out / "texts.json").write_text(json.dumps(texts, indent=1, ensure_ascii=False))
    # the plain installer has faults of its own, and they are Fedora's
    looked = one.do("print(hasattr(main(), 'tgos_look'), os.path.exists('/usr/share/anaconda/addons/org_tgos_look/look.py') and 'tgos.plain' not in open('/proc/cmdline').read())").split()
    failed = [line for line in one.log("anaconda").splitlines() if re.search("a part of the look failed|goes on without the look|page about the kernel key has a fault", line)]
    print(*failed, sep="\n", end="\n" if failed else "")
    if looked[1:] == ["True"] and looked[0] != "True":
        failed.append("the look is not on")
        print(failed[-1])
    if not texts or failed or looked[:1] == ["True"] and wrong:
        print(f"{len(texts)} pages and questions, with something wrong: {', '.join(dict.fromkeys(wrong)) or 'see above' if texts else 'none was there'}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
