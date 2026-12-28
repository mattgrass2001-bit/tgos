#!/usr/bin/python3
"""FSR 4 is on by default for some graphics cards (usr/lib/systemd/user-environment-generators/20-tgos-upscaling, D-550). This step makes Bazzite's switch for it, `ujust global-fsr4`,
which Setup Portal uses too, know about that default:

  1. "Off" is written down as PROTON_FSR4_UPGRADE="0". Bazzite's recipe deletes the person's file instead, and then "off" looks like "never chosen" and the default would come back.
  2. Where nothing was chosen, the switch shows what the default does on this PC.

It stops the build when the base's recipe no longer has the lines that it changes: then an "off" would not stay off. Read the recipe again (D-550)."""
import argparse
from pathlib import Path

RECIPE = "usr/share/ublue-os/just/99-bazzite-fsr4.just"
PORTAL = "usr/share/yafti/yafti.yml"
GENERATOR = "usr/lib/systemd/user-environment-generators/20-tgos-upscaling"
# (the text as the base has it, what stands there instead). Each must be there exactly once.
EDITS = [
    ("""                printf 'legacy-rdna3'
                return
            fi
        done
    }
""", f"""                printf 'legacy-rdna3'
                return
            fi
        done

        # Changed by The TGOS Authors on 2026-12-28: nothing chosen, so what TGOS sets for this PC's graphics card (nothing at all for most).
        /{GENERATOR} | sed -n 's/^PROTON_FSR4_UPGRADE=//p'
    }}
"""),
    ("""        write_settings '' auto
        printf '%s\\n' 'Global FSR 4 provider and model overrides have been removed. You can still configure FSR separately for individual games.'
""", """        # Changed by The TGOS Authors on 2026-12-28: "off" is written down, so that it stays off where TGOS turns FSR 4 on by itself.
        write_settings 0 auto
        printf '%s\\n' 'Global FSR 4 is now off, and it stays off after updates. To use it in a single game, set PROTON_FSR4_UPGRADE=1 %command% as its launch option.'
"""),
]
# What Setup Portal calls this choice. Only a text: when a later base words it otherwise, the build goes on.
LABEL = ('label: "Remove Global FSR 4 Overrides"', 'label: "Turn FSR 4 Off"')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    if not (root / GENERATOR).is_file():
        raise SystemExit(f"fsr4-default: {GENERATOR} is not in the image")
    text = (root / RECIPE).read_text(encoding="utf-8") if (root / RECIPE).is_file() else ""
    for old, new in EDITS:
        if text.count(old) != 1:
            raise SystemExit(f"fsr4-default: {RECIPE} of the base does not have these lines once: read it again (D-550)\n{old}")
        text = text.replace(old, new)
    # What the recipe says and does about "0", which the first edit relies on.
    for line in ("""if [[ "$upgrade" == legacy-rdna3 ]]; then""", """printf 'PROTON_FSR4_UPGRADE="%s"\\n' "$upgrade" >> "$temp\"""", """'' | 0) ;;"""):
        if text.count(line) != 1:
            raise SystemExit(f"fsr4-default: {RECIPE} of the base does not have the line `{line}` once: read it again (D-550)")
    (root / RECIPE).write_text(text, encoding="utf-8")
    portal = (root / PORTAL).read_text(encoding="utf-8")
    if portal.count(LABEL[0]) == 1:
        (root / PORTAL).write_text(portal.replace(*LABEL), encoding="utf-8")
    else:
        print(f"fsr4-default: {PORTAL} words the choice \"off\" otherwise: look whether it still fits")
    print("fsr4-default: `ujust global-fsr4` writes an \"off\" down and shows TGOS's default")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
