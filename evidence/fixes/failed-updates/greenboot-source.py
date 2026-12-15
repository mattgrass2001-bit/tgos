#!/usr/bin/python3 -I
"""Reads greenboot-rs (github.com/fedora-iot/greenboot-rs) at each tag that image/build/build.sh lets through, and prints the facts that
tgos-failed-updates relies on. Usage: greenboot-source.py DIR, where DIR/<tag>/ holds src/main.rs as main.rs, src/lib/greenboot.rs as
greenboot.rs and src/lib/handler.rs as handler.rs of that tag (for example fetched from raw.githubusercontent.com). Output: greenboot-source.txt.
"""
import re
import sys
from pathlib import Path

TAGS = ["v0.16.4", "v0.16.5", "v0.16.6", "v0.16.7"]


def branch(main: str, name: str) -> str:
    """The text of one arm of `match boot_state` in health_check()."""
    m = re.search(r"BootState::" + name + r" => \{(.*?)\n            \}\n", main, re.S)
    return m.group(1) if m else ""


def facts(d: Path) -> dict:
    main, lib, handler = ((d / f).read_text() for f in ("main.rs", "greenboot.rs", "handler.rs"))
    back, grub = branch(main, "PreviousRollback"), branch(main, "GrubFallback")
    check = re.search(r"fn check_previous_rollback\(\).*?\n\}\n", main, re.S).group(0)
    return {
        # greenboot runs the scripts in green.d of these two folders after the checks passed
        "paths": '["/usr/lib/greenboot", "/etc/greenboot"]' in lib,
        "green": 'format!("{path}/green.d/")' in lib,
        # the start after greenboot's own way back reads "Rollback successful" in the previous start's journal of the unit...
        "reads_prev": all(f'.arg("{a}")' in check for a in ("-b", "-1", "-u", "greenboot-healthcheck.service"))
                      and 'contains("Rollback successful")' in check,
        # ...and then logs the words tgos-failed-updates looks for, in this start's journal
        "back_logs": back.count('"FALLBACK BOOT DETECTED! ') == 2,
        # "Rollback successful" is logged in one place only, after handle_rollback(RollbackMode::Normal) (failed health checks)
        "success_once": main.count('log::info!("Rollback successful")') == 1 and "Rollback successful" not in handler
                        and re.search(r"handle_rollback\(RollbackMode::Normal\)[^;]*?;?\s*(\n\s*)?(Ok\(\(\)\) => \{\s*)?"
                                      r'log::info!\("Rollback successful"\)', main) is not None,
        # GRUB's choice (also a choice in the boot menu) is made permanent with a forced rollback that does not log those words
        "grub_forced": "handle_rollback(RollbackMode::Forced)" in grub and "Rollback successful" not in grub
                       and "FALLBACK BOOT DETECTED" not in grub,
        "grub_words": "GRUB kernel fallback detected" in main,
    }


def main(argv: list[str]) -> int:
    root = Path(argv[1])
    print("# greenboot-rs (github.com/fedora-iot/greenboot-rs), read 2026-12-15 by greenboot-source.py: the facts tgos-failed-updates relies on.")
    print("# 1 = holds at that tag. paths/green: green.d of /usr/lib/greenboot and /etc/greenboot is run after the checks passed;")
    print("# reads_prev: a start reads 'Rollback successful' in the previous start's journal of greenboot-healthcheck.service;")
    print("# back_logs: then it logs 'FALLBACK BOOT DETECTED! ...' (BootState::PreviousRollback); success_once: 'Rollback successful' is logged")
    print("# only after handle_rollback(RollbackMode::Normal), the way back after failed health checks; grub_forced: GRUB's other choice")
    print("# (BootState::GrubFallback) is made permanent with RollbackMode::Forced, which logs neither phrase; grub_words: its own line.")
    ok = True
    for t in TAGS:
        f = facts(root / t)
        ok &= all(f.values())
        print(t, " ".join(f"{k}={int(v)}" for k, v in f.items()))
    print("all hold" if ok else "NOT ALL HOLD")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
