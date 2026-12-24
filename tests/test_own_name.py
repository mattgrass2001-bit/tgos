"""TGOS's own name in what people see, and Bazzite's where it is the credit (KI-16, D-420, evidence/own-name): image/build/own-name.py and TGOS's own programs.

The base's files are not in the repository. The tests write small ones with the texts that the program looks for. The build of the image runs it on the real files, and names each text
that is gone or new.
"""

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

from test_player_texts import PROGRAMS, said

REPO = Path(__file__).resolve().parent.parent
PROGRAM = REPO / "image/build/own-name.py"
spec = importlib.util.spec_from_file_location("own_name", PROGRAM)
own = importlib.util.module_from_spec(spec)
spec.loader.exec_module(own)
LANGUAGES = 'en: |\n            Bazzite has it.\n            Two lines.\n\n            Bazzite DX: `brh rebase dx`\n          fr: |\n            Bazzite aussi.\n'


def base(root, without=()):
    """A tree with every text that the program looks for, as often as it wants it."""
    texts = {}
    for name, old, _new, *times in own.EDITS:
        have = texts.get(name, "")
        for _ in range((times or [1])[0] - have.count(old)):
            have += old + "\n"
        texts[name] = have
    for name, times in own.WORDS:
        text = texts.get(name, "") + (LANGUAGES if name == own.SHOP else "")
        after = own.DX.sub("\n", text) if name == own.SHOP else text
        dx = next((old for n, old, *_ in own.EDITS if n == name), "")
        texts[name] = text + "x: Bazzite\n" * (times - len(own.NAME.findall(after.replace(dx, ""))))
    texts["usr/lib/os-release"] = 'NAME="TGOS"\nVERSION_ID="45"\nTGOS_VERSION="0.9.0"\n'
    for name, text in texts.items():
        if name not in without:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((b"\x7fELF" if name == own.SEARCH else b"") + text.encode())
    return root


def test_every_text_gets_the_new_name_and_nothing_is_left(tmp_path):
    made, gone = own.edit(base(tmp_path))
    assert not gone, "\n".join(gone)
    assert made == len(own.EDITS) + len(own.WORDS)
    assert not own.remaining(tmp_path)


def test_no_edit_depends_on_another():
    """Or the result would depend on the order."""
    for i, (name, old, new, *_) in enumerate(own.EDITS):
        for j, (other, looked_for, *_) in enumerate(own.EDITS):
            assert name != other or i == j or (looked_for not in new and looked_for not in old), (i, j, looked_for)


def test_the_page_about_the_system_says_both_numbers(tmp_path):
    own.edit(base(tmp_path))
    assert "Variant=Version 0.9.0, built on Bazzite 45 " in (tmp_path / "etc/xdg/kcm-about-distrorc").read_text()


def test_a_compiled_file_keeps_its_length(tmp_path):
    size = (base(tmp_path) / own.SEARCH).stat().st_size
    own.edit(tmp_path)
    data = (tmp_path / own.SEARCH).read_bytes()
    assert len(data) == size and b"Setup Portal" in data and b"Bazzite" not in data
    assert all(len(old.encode()) == len(new.encode()) for name, old, new, *_ in own.EDITS if name.endswith(".so"))


def test_the_shop_loses_the_offer_of_another_system_and_nothing_else(tmp_path):
    own.edit(base(tmp_path))
    text = (tmp_path / own.SHOP).read_text()
    assert "DX" not in text and "learn-dx" not in text
    assert "TGOS has it.\n            Two lines.\n" in text and "fr: |\n            TGOS aussi." in text


@pytest.mark.parametrize("name", [own.PORTAL, own.SHOP, own.SEARCH, "usr/bin/dnf"])
def test_a_base_without_a_file_or_with_other_words_is_named_and_the_build_goes_on(tmp_path, name):
    base(tmp_path)
    (tmp_path / name).write_text("Welcome to Bazzite, in other words\n")
    run = subprocess.run([sys.executable, "-I", PROGRAM, "--root", tmp_path], capture_output=True, text=True)
    assert run.returncode == 0
    assert f"NOTE: /{name} " in run.stderr and "this text was not changed" in run.stderr
    assert f"Bazzite's name is left in /{name}:1: Welcome to Bazzite, in other words" in run.stderr
    assert (tmp_path / name).read_text() == "Welcome to Bazzite, in other words\n"
    (tmp_path / name).unlink()
    run = subprocess.run([sys.executable, "-I", PROGRAM, "--root", tmp_path], capture_output=True, text=True)
    assert run.returncode == 0 and f"NOTE: /{name} " in run.stderr


def test_only_the_notice_of_the_nvidia_image_may_be_missing_without_a_word(tmp_path):
    made, gone = own.edit(base(tmp_path, without=[own.NVIDIA]))
    assert not gone and made == len(own.EDITS) + len(own.WORDS) - 2


def test_a_link_is_not_written_through(tmp_path):
    base(tmp_path)
    (tmp_path / "elsewhere").write_bytes((tmp_path / own.PORTAL).read_bytes())
    (tmp_path / own.PORTAL).unlink()
    (tmp_path / own.PORTAL).symlink_to(tmp_path / "elsewhere")
    own.edit(tmp_path)
    assert "Bazzite Portal" in (tmp_path / "elsewhere").read_text()


@pytest.mark.parametrize("name,text,left", [
    ("usr/bin/new-tool", 'echo "Thanks for using Bazzite!"\n', True),
    ("usr/bin/new-tool", "# Bazzite's tool\nexec bazzite-tool\n", False),                      # a remark, and a name that programs use
    ("usr/bin/new-tool", 'x = "BazziteThing"\n', False),
    ("usr/share/applications/new.desktop", "[Desktop Entry]\nName[ko]=Bazzite의 도구\n", True),
    ("usr/share/ublue-os/just/99-new.just", "# Turn on something of Bazzite\n[group(\"x\")]\nnew-recipe:\n", True),       # `ujust` lists a recipe with the remark above it
    ("usr/share/ublue-os/just/99-new.just", "# Turn on something of Bazzite\nnew-recipe ACTION='':\n", True),
    ("usr/share/ublue-os/just/99-new.just", "# Copied from Bazzite\n\nnew-recipe:\n", False),
    ("usr/share/ublue-os/motd/tips/20-bazzite.md", "Bazzite is great\n", True),
    ("usr/share/ublue-os/motd/tips/10-ublue.md", "*TGOS is built on Bazzite*, a custom image\n", False),
    ("usr/share/yafti/yafti.yml", "title: Bazzite's new page\n", True),
    ("usr/libexec/new-notice", "notify-send -a Bazzite 'Hello'\n", True),
])
def test_a_new_place_with_the_name_is_named(tmp_path, name, text, left):
    (tmp_path / name).parent.mkdir(parents=True)
    (tmp_path / name).write_text(text)
    assert bool(own.remaining(tmp_path)) is left


def test_every_place_that_keeps_the_name_has_a_reason():
    for name, words, why in own.KEEP:
        assert why.strip(), name
        assert any(name.startswith(place) for place in own.SEEN), f"{name} is not looked at, so it needs no reason"
        assert words is None or words == "" or re.compile(words)


def test_the_credit_stays(tmp_path):
    """What must never go: that TGOS is built on Bazzite, on the pages about the system and where a newcomer looks first, and who made it."""
    own.edit(base(tmp_path))
    for name in ("etc/xdg/kcm-about-distrorc", "usr/share/bazzite-updater/KAboutData_OS.json", own.PORTAL, f"{own.MOTD}/template.md"):
        assert re.search("built on Bazzite|Bazzite, which TGOS is built on", (tmp_path / name).read_text()), name
    assert '"task": "Maintainer of Bazzite"' in (tmp_path / "usr/share/bazzite-updater/KAboutData_OS.json").read_text()


def test_the_start_and_the_names_that_programs_use_are_not_touched():
    """os-release and /usr/lib/fedora-release reach the boot menu, the initramfs and the firmware's list; image-info.json is read by programs (D-420)."""
    for name, *_ in own.EDITS + list(own.WORDS):
        assert "os-release" not in name and "fedora-release" not in name and "system-release" not in name and "image-info" not in name and not name.startswith(("usr/lib/modules", "boot"))
    menu = [new for name, _old, new, *_ in own.EDITS if name == own.MENU]
    assert any(new.startswith("Keywords=bazzite;") for new in menu), "who follows a guide for Bazzite finds the Portal under that word"


def test_the_build_runs_it_after_the_checks_that_read_the_bases_own_files():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.count("image/build/own-name.py") == 1
    here = build.index("image/build/own-name.py")
    for name in ("branding.py", "update-source.py", "rollback-check.py", "homebrew-owner.py", "quiet-start.py", "root-programs.py", "virtual-monitor.py"):
        assert build.index(f"image/build/{name}") < here, name


# --- TGOS's own programs: what they show names Bazzite only where it means Bazzite
OWN = {
    "src/tgos/dashboard/updates.py": r"TGOS \(Bazzite-based\) \(ostree:",                                          # the line in the boot menu, until it changes (KI-480)
    "src/tgos/policy/measured.py": "after a rebase from a newer Bazzite",                                           # a PC that was Bazzite before
    "image/files/usr/share/ublue-os/just/60-custom.just": "Bazzite's own readiness check|Epic's guide for Bazzite",
    "src/tgos/bootentries.py": "Before round 4|for the stock Bazzite deployment|TGOS and its Bazzite base share",    # remarks: `--help` shows the first line only
    "image/files/usr/libexec/tgos/tgos-tweak": "^# .*(Bazzite's page of common issues|Bazzite writes that)",         # whose advice it is, in a settings file that it writes
    "tools/switch-from-bazzite.py": ".",                                                                            # the program that changes Bazzite to TGOS
}


@pytest.mark.parametrize("path", PROGRAMS + [REPO / "image/files/usr/bin/bazzite-rollback-helper"] + sorted((REPO / "image/files/usr/lib/tuned/profiles").glob("*/tuned.conf")),
                         ids=lambda p: str(p.relative_to(REPO)))
def test_a_program_of_tgos_says_tgos(path):
    allowed = OWN.get(str(path.relative_to(REPO)))
    found = [f"line {n}: {line.strip()[:200]}" for n, text in said(path) for line in text.splitlines() if own.NAME.search(line) and not (allowed and re.search(allowed, line))]
    assert not found, "say TGOS, or what the system does (D-420):\n" + "\n".join(found)
