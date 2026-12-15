#!/usr/bin/python3 -I
"""What greenboot-rs does with GRUB's start counter, read from its source at the tags that image/build/build.sh lets through (E-177, KI-10).
sources/ holds, per tag, src/main.rs, src/lib/grub.rs, grub2/08_greenboot.cfg and the two units, as fetched from
raw.githubusercontent.com/fedora-iot/greenboot-rs/<tag>/ on 2026-12-15 (v0.16.5 has the same counter logic as v0.16.4 and is not kept).
Usage: python3 evidence/fixes/boot-counting/counting-source.py > evidence/fixes/boot-counting/counting-source.txt"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent / "sources"
TAGS = ["v0.16.4", "v0.16.6", "v0.16.7"]


def fn(text: str, name: str) -> str:
    m = re.search(r"\nfn " + name + r"\b.*?\n\}\n", text, re.S)
    return m.group(0) if m else ""


def facts(tag: str) -> dict:
    main, grub, cfg = ((HERE / f"{tag}-{f}").read_text() for f in ("main.rs", "grub.rs", "08_greenboot.cfg"))
    trigger, check = ((HERE / f"{tag}-greenboot-{u}.service").read_text() for u in ("set-rollback-trigger", "healthcheck"))
    health = fn(main, "health_check")
    failed = health[health.index("Err(e) => {"):] if "Err(e) => {" in health else ""
    passed = health[health.index("Ok(_) => {"):health.index("Err(e) => {")] if "Ok(_) => {" in health and "Err(e) => {" in health else ""
    staged = main[main.index("Commands::SetRollbackTrigger =>"):] if "Commands::SetRollbackTrigger =>" in main else ""
    return {
        "GRUB counts only when boot_counter is set and the last start did not report success":
            'if [ -n "${boot_counter}" -a "${boot_success}" = "0" ]; then' in cfg and "decrement boot_counter" in cfg,
        "GRUB starts entry 1 (the previous deployment) once the counter is 0 or -1":
            'if  [ "${boot_counter}" = "0" -o "${boot_counter}" = "-1" ]; then\n    set default=1' in cfg,
        "GRUB clears boot_success at every start": cfg.rstrip().endswith("set boot_success=0\nsave_env boot_success"),
        "the counter is set in one place only: the health check's failure branch, when no counter exists":
            len(re.findall(r"(?<!un)set_boot_counter\(", main)) == 1 and "None => {" in failed and "First health check failure" in failed
            and re.search(r"(?<!un)set_boot_counter\(", failed).start() > failed.index("None => {"),
        "a passing check sets boot_success=1 and clears the counter":
            "set_boot_status(true)" in passed and re.search(r'set_grub_var\("boot_success", 1, grub_path\)\?;\s*unset_boot_counter_at\(grub_path\)\?;', grub) is not None,
        "at an update (a staged deployment) greenboot sets only greenboot_next_deployment_id and fallback=1":
            "set_next_deployment_id(&deployment_id)?;\n                set_fallback()" in staged and not re.search(r"(?<!un)set_boot_counter\(", staged)
            and 'set_grub_var("fallback", 1, grub_path)' in grub,
        "that runs when the trigger unit stops, which is ordered after ostree-finalize-staged (so it stops before it)":
            "ExecStop=/usr/libexec/greenboot/greenboot set-rollback-trigger" in trigger and "After=ostree-finalize-staged.service" in trigger,
        "a start of another deployment than greenboot_next_deployment_id is taken as GRUB's fallback and made permanent":
            "BootState::GrubFallback" in health and "handle_rollback(RollbackMode::Forced)" in health and "booted_id != expected_id" in fn(main, "detect_grub_fallback"),
        "a passing first start clears greenboot_next_deployment_id": "unset_next_deployment_id" in passed,
        "the health check runs only on the way to multi-user.target (not in an emergency or rescue shell)":
            "WantedBy=multi-user.target" in check and "ExecStart=/usr/libexec/greenboot/greenboot health-check" in check,
    }


def main() -> int:
    table = {t: facts(t) for t in TAGS}
    names = list(table[TAGS[0]])
    print("fact | " + " | ".join(TAGS))
    for n in names:
        print(n + " | " + " | ".join("yes" if table[t][n] else "NO" for t in TAGS))
    boot = (HERE / "bootupd-main-grub-static-pre.cfg").read_text()
    print("bootupd's static grub.cfg shows the menu (timeout_style=menu, timeout=1) | "
          + ("yes" if "set timeout_style=menu\nset timeout=1" in boot else "NO"))
    return 0 if all(all(v.values()) for v in table.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
