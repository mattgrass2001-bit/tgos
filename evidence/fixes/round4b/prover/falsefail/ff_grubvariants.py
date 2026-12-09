"""Falsefail review (round 3): TGOS's own GRUB static-config branches (bootupd configs.d in localhost/tgos:dev2).

Run inside tgos-lab:  cd <repo> && PYTHONPATH=src python3 evidence/fixes/round3/review/falsefail/ff_grubvariants.py

The genuine tgos-dev-protected log already holds the greenboot snippet on a healthy boot (#67-#70: boot_counter unset,
boot_success=1). These cases change only what GRUB executes in 08_greenboot.cfg / 14_menu_show_once.cfg, measured the
way GRUB 2.12 measures commands ("grub_cmd: " + expanded command, digest over the command text). Honest platform as in
ff_harness.honest(): PCRs are the replay of the case's log and IMA sealed it.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ff_harness as H  # noqa: E402
from ff_harness import S, tcg  # noqa: E402

VM = "tgos-dev-protected"
RAW = S.raw_log(VM)
LOG = tcg.parse(RAW)


def cmd(text: str) -> bytes:
    return H.ev(8, tcg.EV_IPL, ("grub_cmd: " + text).encode() + b"\x00", text.encode())


def at(text: str) -> int:
    return next(e.index for e in LOG.events if e.pcr == 8 and e.text() == "grub_cmd: " + text)


GB_TEST = at("[ -n  -a 1 = 0 ]")          # 08_greenboot.cfg first test on a healthy boot
GB_NEXT = GB_TEST + 1                      # 'set boot_success=0'
MSO_TEST = at("[  ]")                      # 14_menu_show_once.cfg test (menu_show_once_timeout unset)


def cases():
    yield "V0 control: genuine vector", RAW
    yield ("V1 greenboot counting, first boot after an update (boot_counter=3, boot_success=0)",
           S.rewrite(RAW, replace={GB_TEST: cmd("[ -n 3 -a 0 = 0 ]")},
                     insert_before={GB_NEXT: cmd("[ 3 = 0 -o 3 = -1 ]") + cmd("decrement boot_counter")
                                    + cmd("save_env boot_counter")}))
    yield ("V2 greenboot fallback: counter exhausted, GRUB boots the rollback entry (default=1)",
           S.rewrite(RAW, replace={GB_TEST: cmd("[ -n 0 -a 0 = 0 ]")},
                     insert_before={GB_NEXT: cmd("[ 0 = 0 -o 0 = -1 ]") + cmd("set default=1")
                                    + cmd("set boot_counter=-1") + cmd("save_env boot_counter")}))
    yield ("V3 menu shown once (menu_show_once_timeout=60 in grubenv)",
           S.rewrite(RAW, replace={MSO_TEST: cmd("[ 60 ]")},
                     insert_before={MSO_TEST + 1: cmd("set timeout_style=menu") + cmd("set timeout=60")
                                    + cmd("unset menu_show_once_timeout") + cmd("save_env menu_show_once_timeout")}))


def main():
    print(H.code_label())
    print(f"greenboot test #{GB_TEST}, menu_show_once test #{MSO_TEST}")
    for label, log in cases():
        try:
            H.show(label, H.honest(VM, log))
        except Exception as exc:  # noqa: BLE001
            print(f"--- {label}\n    ERROR {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
