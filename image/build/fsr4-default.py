#!/usr/bin/python3
"""FSR 4 is on by default for some graphics cards (usr/lib/systemd/user-environment-generators/20-tgos-upscaling, D-550). This step makes Bazzite's switch for it, `ujust global-fsr4`,
which Setup Portal uses too, know about that default:

  1. Where the default counts, or an "off" is written down already (a card in a case of its own can be unplugged), "off" is written down as PROTON_FSR4_UPGRADE="0". Bazzite's recipe deletes the person's file instead, and then "off" looks like "never chosen" and the default would come back. On every
     other PC it goes on deleting: there "0" would also take away what a version of Proton does by itself.
  2. Where the switch has written nothing, it shows what the next sign-in gives: the default, or a file of the person's own. That is for the answer alone: a change of the model does not write it down.

It stops the build when the base's recipe no longer has the lines that it changes: then an "off" would not stay off. Read the recipe again (D-550)."""
import argparse
from pathlib import Path

RECIPE = "usr/share/ublue-os/just/99-bazzite-fsr4.just"
PORTAL = "usr/share/yafti/yafti.yml"
GENERATORS = "usr/lib/systemd/user-environment-generators"
GENERATOR = f"{GENERATORS}/20-tgos-upscaling"
# (the text as the base has it, what stands there instead). Each must be there exactly once.
EDITS = [
    ("""        upgrade=$(get_upgrade)
        model=$(get_model)
""", f"""        upgrade=$(get_upgrade)
        # Changed by The TGOS Authors on 2026-12-28: this switch has written nothing, so what the next sign-in gives: TGOS's default for this PC's graphics card, or a file of the person's own.
        [[ -n "$upgrade" ]] || upgrade=$({{ /{GENERATOR}; /{GENERATORS}/30-systemd-environment-d-generator 2>/dev/null || :; }} | sed -n 's/^PROTON_FSR4_UPGRADE=//p' | tail -n 1)
        model=$(get_model)
"""),
    ("""        write_settings '' auto
        printf '%s\\n' 'Global FSR 4 provider and model overrides have been removed. You can still configure FSR separately for individual games.'
""", f"""        # Changed by The TGOS Authors on 2026-12-28: where TGOS turns FSR 4 on by itself, "off" is written down, so that it stays off.
        if [[ -n $(/{GENERATOR}) || $(get_upgrade) == 0 ]]; then
            write_settings 0 auto
            printf '%s\\n' 'Global FSR 4 is now off, and it stays off after updates. To use it in a single game, set PROTON_FSR4_UPGRADE=1 %command% as its launch option.'
        else
            write_settings '' auto
            printf '%s\\n' 'Global FSR 4 provider and model overrides have been removed. You can still configure FSR separately for individual games.'
        fi
"""),
    ("""'Remove global FSR 4 overrides' 'Cancel') || return 0""", """'Turn the FSR 4 setting off' 'Cancel') || return 0"""),
    ("""            'Remove global FSR 4 overrides')
                disable
""", """            'Turn the FSR 4 setting off')
                disable
"""),
]
# What Setup Portal calls this choice. "The setting", because some versions of Proton turn FSR 4 on without it (docs/tweaks.md). Only a text: when a later base words it otherwise, the build goes on.
LABEL = ('label: "Remove Global FSR 4 Overrides"', 'label: "Turn the FSR 4 Setting Off"')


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
    # What the recipe says and does about "0", which the edits rely on.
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
