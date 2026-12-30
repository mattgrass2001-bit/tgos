"""TGOS's own name in what people see, and Bazzite's where it is the credit (KI-16, D-420, evidence/own-name): image/build/own-name.py and TGOS's own programs.

The base's files are not in the repository. The tests write small ones with the texts that the program looks for. The build of the image runs it on the real files, and names each text
that is gone or new.
"""

import importlib.util
import json
import os
import re
import shutil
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
    """A tree with every text that the program looks for, and with 23 makers of Bazzite."""
    texts = {}
    for name, old, _new, *times in own.EDITS:
        have = texts.get(name, "")
        for _ in range((23 if times else 1) - have.count(old)):
            have += old + "\n"
        texts[name] = have
    dx = next(old for n, old, *_ in own.EDITS if n == own.SHOP)
    texts[own.SHOP] += LANGUAGES
    texts[own.SHOP] += "x: Bazzite\n" * (own.SHOP_NAMES - len(own.NAME.findall(own.DX.sub("\n", texts[own.SHOP]).replace(dx, ""))))
    texts[own.GONE] = '{"body": "Sunshine will soon be removed from the base Bazzite image"}\n'
    texts["usr/lib/os-release"] = 'NAME="TGOS"\nVERSION_ID="45"\nPRETTY_NAME="TGOS (Bazzite-based)"\nTGOS_VERSION="0.9.0"\n'
    for name, text in texts.items():
        if name not in without:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((b"\x7fELF" if name == own.SEARCH else b"") + text.encode())
    return root


def test_every_text_gets_the_new_name_and_nothing_is_left(tmp_path):
    made, gone = own.edit(base(tmp_path))
    assert not gone, "\n".join(gone)
    assert made == len(own.EDITS) + 1
    assert not own.remaining(tmp_path)


def test_no_edit_depends_on_another():
    """Or the result would depend on the order."""
    for i, (name, old, new, *_) in enumerate(own.EDITS):
        for j, (other, looked_for, *_) in enumerate(own.EDITS):
            assert name != other or i == j or (looked_for not in new and looked_for not in old), (i, j, looked_for)


@pytest.mark.parametrize("build,number", [("release", "0.9.0"), ("dev-g59f3635", "0.9.0 pre-release")])
def test_the_pages_about_the_system_say_its_number_and_a_developer_build_that_it_is_none(tmp_path, build, number):
    """The word comes from the name that branding.py really writes (D-425)."""
    release = tmp_path / "b/os-release"
    release.parent.mkdir()
    release.write_text('NAME="Bazzite"\nID=bazzite\nVERSION_ID="45"\nOSTREE_VERSION="45.20261221"\n')
    subprocess.run([sys.executable, "-I", REPO / "image/build/branding.py", "--os-release", release, "--tgos-version", "0.9.0", "--image-version", "45.20261221-tgos.0.9.0", "--base-image", "x",
                    "--build-id", build, "--info-out", tmp_path / "b/info.json"], check=True, capture_output=True)
    (base(tmp_path) / "usr/lib/os-release").write_text(release.read_text())
    _made, gone = own.edit(tmp_path)
    assert not gone
    assert f"\nVersion={number}\nVariant=Built on Bazzite 45 " in (tmp_path / "etc/xdg/kcm-about-distrorc").read_text()
    assert f'"version": "{number}"' in (tmp_path / own.UPDATER / "KAboutData_OS.json").read_text()
    assert f'"TGOS {number}"' in (tmp_path / "usr/libexec/bazzite-fetch-image").read_text()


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


@pytest.mark.parametrize("name, edits", [(own.NVIDIA, 2), (own.AUTOSTART, 1)], ids=["only the NVIDIA image has it", "the look takes it away"])
def test_two_files_may_be_missing_without_a_word(tmp_path, name, edits):
    made, gone = own.edit(base(tmp_path, without=[name]))
    assert not gone and made == len(own.EDITS) + 1 - edits


@pytest.mark.parametrize("name", [own.PORTAL, own.SHOP])
def test_a_link_is_not_written_through(tmp_path, name):
    base(tmp_path)
    before = (tmp_path / name).read_bytes()
    (tmp_path / "elsewhere").write_bytes(before)
    (tmp_path / name).unlink()
    (tmp_path / name).symlink_to(tmp_path / "elsewhere")
    own.edit(tmp_path)
    assert (tmp_path / "elsewhere").read_bytes() == before


def test_the_looks_own_portal_needs_no_edit_and_another_link_is_named(tmp_path):
    """With the look, the Portal's name leads to a program of TGOS's own (packaging/look). Its page in the list still gets TGOS's words."""
    program, ours = base(tmp_path) / own.PORTAL_PROGRAM, tmp_path / own.LOOKS_PORTAL
    of_it = sum(name == own.PORTAL_PROGRAM for name, *_ in own.EDITS)
    program.unlink()
    program.symlink_to("../libexec/tgos/setup-portal")
    ours.parent.mkdir(parents=True)
    ours.write_text("ours\n")
    made, gone = own.edit(tmp_path)
    assert not gone and made == len(own.EDITS) + 1 - of_it and of_it == 4
    assert ours.read_text() == "ours\n" and program.is_symlink() and "title: Setup Portal" in (tmp_path / own.PORTAL).read_text()
    assert f"/{own.PORTAL_PROGRAM}\n" not in (tmp_path / own.CHANGED).read_text(), "the notice of a change stands only for a file that is there"
    program.unlink()
    program.symlink_to("elsewhere")
    assert len([line for line in own.edit(tmp_path)[1] if line.startswith(f"/{own.PORTAL_PROGRAM} ")]) == of_it


def test_the_image_lists_the_files_that_were_changed(tmp_path):
    """The licenses of these files ask for it (GPL-3.0 section 5, Apache-2.0 section 4)."""
    before = {p: p.read_bytes() for p in base(tmp_path).rglob("*") if p.is_file()}
    own.edit(tmp_path)
    changed = {f"/{p.relative_to(tmp_path)}" for p, data in before.items() if p.exists() and p.read_bytes() != data}
    text = (tmp_path / "usr/share/doc/tgos/changed-files.txt").read_text()
    assert "The TGOS Authors changed" in text and set(re.findall(r"^/.+$", text, re.M)) == changed
    assert (tmp_path / own.PORTAL_PROGRAM).read_text().count("# Changed by The TGOS Authors on 2026-12-24") == 1
    assert "changed-files.txt" in (REPO / "NOTICE").read_text()


def test_no_notice_says_that_tgos_took_out_what_it_never_had(tmp_path):
    own.edit(base(tmp_path))
    assert not (tmp_path / own.GONE).exists()
    text = (tmp_path / own.FCITX).read_text()
    assert "Fcitx5 is not part of TGOS." in text and "removed" not in text


def test_the_notes_of_a_version_come_from_the_list_of_releases(tmp_path):
    """TGOS's versions are marked as pre-releases, and `releases/latest` answers "Not Found" then."""
    own.edit(base(tmp_path))
    text = (tmp_path / own.JUST / "10-update.just").read_text()
    assert "'https://api.github.com/repos/mattgrass2001-bit/tgos/releases?per_page=20' | jq -rn '" in text and "releases/latest" not in text


NO_NOTES = f"GitHub did not send the notes. Try again later, or read them in a browser: {own.PROJECT}/releases\n"


@pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")
@pytest.mark.parametrize("answer,shown", [
    ([{"name": "TGOS 0.9.1", "tag_name": "v0.9.1", "body": "Two repairs."}, {"name": "TGOS 0.9.0", "body": "x"}], "# TGOS 0.9.1\n\nTwo repairs.\n"),
    ([{"name": "TGOS 0.9.1 (Withdrawn)", "body": "x"}, {"name": "TGOS 0.9.0", "tag_name": "v0.9.0", "body": "The new look."}], "# TGOS 0.9.0\n\nThe new look.\n"),
    ([{"name": None, "tag_name": "v0.9.1", "body": None}], "# v0.9.1\n\n\n"),
    ([{"name": "TGOS 0.9.1 (withdrawn)", "body": "x"}], NO_NOTES),
    ([], NO_NOTES),
    ({"message": "API rate limit exceeded", "documentation_url": "https://docs.github.com/"}, NO_NOTES),
    (None, NO_NOTES),
    ("<html>Bad gateway</html>", NO_NOTES),
])
def test_the_notes_name_their_version_and_pass_over_one_that_was_withdrawn(tmp_path, answer, shown):
    """RL-68. The line of the recipe itself, with a `curl` that gives a recorded kind of answer; None: no connection."""
    own.edit(base(tmp_path))
    line = next(x for x in (tmp_path / own.JUST / "10-update.just").read_text().splitlines() if own.NOTES in x)
    assert "{{" not in line, "just would read that as its own"
    (tmp_path / "answer").write_text("" if answer is None else answer if isinstance(answer, str) else json.dumps(answer))
    run = subprocess.run(["bash", "-c", f'curl() {{ cat "$ANSWER"; }}\ncurl -s {line}'], env={"PATH": os.environ["PATH"], "ANSWER": str(tmp_path / "answer")}, capture_output=True, text=True)
    assert run.stdout == shown


def test_the_button_that_only_explains_says_so(tmp_path):
    own.edit(base(tmp_path))
    text = (tmp_path / own.PORTAL).read_text()
    assert 'title: "How to go back to the previous version"' in text and "Shows the command that goes back" in text and "Revert the" not in text
    helper = (REPO / "image/files/usr/bin/bazzite-rollback-helper").read_text()
    assert "nothing was changed" in helper and "would replace TGOS" in helper and "also stays after" not in helper


@pytest.mark.parametrize("name,text,left", [
    ("usr/bin/new-tool", 'echo "Thanks for using Bazzite!"\n', True),
    ("usr/bin/new-tool", "# Bazzite's tool\nexec bazzite-tool\n", False),                      # a remark, and a name that programs use
    ("usr/bin/new-tool", 'x = "BazziteThing"\n', False),
    ("usr/share/applications/new.desktop", "[Desktop Entry]\nName[ko]=Bazzite의 도구\n", True),
    ("usr/share/ublue-os/just/99-new.just", "# Turn on something of Bazzite\n[group(\"x\")]\nnew-recipe:\n", True),       # `ujust` lists a recipe with the remark above it
    ("usr/share/ublue-os/just/99-new.just", "# Turn on something of Bazzite\nnew-recipe ACTION='':\n", True),
    ("usr/share/ublue-os/just/99-new.just", "# Turn on something of Bazzite\n\nnew-recipe:\n", True),                      # `ujust pick` lists it with this remark
    ("usr/share/ublue-os/just/99-new.just", "# Copied from Bazzite\n\nx := 'y'\n", False),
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
        assert re.search("[Bb]uilt on Bazzite|Bazzite, which TGOS is built on", (tmp_path / name).read_text()), name
    makers = (tmp_path / "usr/share/bazzite-updater/KAboutData_OS.json").read_text()
    assert makers.count('"task": "Maintainer of Bazzite"') == 23 and "Bazzite: © 2023-%CurrentYear" in makers


@pytest.mark.parametrize("people", [1, 22, 24])
def test_the_makers_of_bazzite_are_called_that_however_many_they_are(tmp_path, people):
    """RL-51: a new base can name one more. The page about TGOS must not list them as its own."""
    makers = base(tmp_path) / own.UPDATER / "KAboutData_OS.json"
    makers.write_text(makers.read_text().replace('"task": "Maintainer"\n', "") + '"task": "Maintainer"\n' * people)
    assert own.edit(tmp_path)[1] == []
    assert makers.read_text().count('"task": "Maintainer of Bazzite"') == people and '"task": "Maintainer"' not in makers.read_text()


def test_a_text_that_stands_there_twice_is_named_and_left(tmp_path):
    """The second one can belong to something else."""
    name, old, new, *_ = next(e for e in own.EDITS if e[0] == own.PORTAL_PROGRAM)
    path = base(tmp_path) / name
    path.write_text(before := path.read_text() + old)
    assert own.edit(tmp_path)[1] == [f"/{name} has {old.strip()[:80]!r} 2 times, not once"]
    assert old in path.read_text() and path.read_text().count(new) == before.count(new)


STICK, CARD, SSD = "block:scsi:usb:pci", "block:mmc:mmc_host:pci", "block:nvme:pci"


@pytest.mark.parametrize("drives, kind, count", [
    ([("exfat", STICK, "/run/media/anna/PHOTOS")], "exfat", 0),                                    # also one that "Format…" made
    ([("exfat", CARD, "/run/media/anna/PHOTOS")], "exfat", 0),
    ([("exfat", SSD, "/run/media/anna/GAMES"), ("exfat", STICK, "/run/media/anna/PHOTOS")], "exfat", 1),
    ([("exfat", SSD, "")], "exfat", 0),
    ([("ntfs", STICK, "/run/media/anna/OLD"), ("exfat", STICK, "/run/media/anna/PHOTOS"), ("ntfs", SSD, "/run/media/anna/Windows 11")], "ntfs", 2),
    ([("ntfs", SSD, ""), ("", SSD, "/run/media/anna/exfat")], "ntfs", 0)])
def test_unsupported_filesystem_is_not_said_of_a_stick_with_exfat(tmp_path, drives, kind, count):
    """The changed line of the base's script, with a small `lsblk` in the place of the real one (D-593)."""
    line, = (new for name, _old, new, *_ in own.EDITS if name.endswith("ntfs-exfat-monitor-script") and "lsblk" in new)
    (tmp_path / "lsblk").write_text(f"#!/bin/sh\n[ \"$*\" = '-Po FSTYPE,SUBSYSTEMS,MOUNTPOINT' ] || exit 1\ncat <<'END'\n"
                                    + "".join(f'FSTYPE="{fs}" SUBSYSTEMS="{on}" MOUNTPOINT="{at}"\n' for fs, on, at in drives) + "END\n")
    (tmp_path / "lsblk").chmod(0o755)
    said = subprocess.run(["bash", "-c", "query_filesystem() {\n" + line + "}\nquery_filesystem " + kind], env={"PATH": f"{tmp_path}:/usr/bin:/bin"}, capture_output=True, text=True)
    assert (said.stdout, said.stderr) == (f"{count}\n", "")


def test_a_list_of_makers_in_other_words_is_named(tmp_path):
    makers = base(tmp_path) / own.UPDATER / "KAboutData_OS.json"
    makers.write_text(makers.read_text().replace('"task": "Maintainer"', '"task": "Developer"'))
    assert own.edit(tmp_path)[1] == [f"""/{own.UPDATER}/KAboutData_OS.json has '"task": "Maintainer"' 0 times, not at least once"""]


def test_the_start_and_the_names_that_programs_use_are_not_touched():
    """os-release and /usr/lib/fedora-release reach the boot menu, the initramfs and the firmware's list; image-info.json is read by programs (D-420)."""
    for name, *_ in own.EDITS:
        assert "os-release" not in name and "fedora-release" not in name and "system-release" not in name and "image-info" not in name and not name.startswith(("usr/lib/modules", "boot"))
    menu = [new for name, _old, new, *_ in own.EDITS if name == own.MENU]
    assert any(new.startswith("Keywords=bazzite;") for new in menu), "who follows a guide for Bazzite finds the Portal under that word"


def test_the_build_runs_it_after_the_checks_that_read_the_bases_own_files():
    build = (REPO / "image/build/build.sh").read_text()
    line, = re.findall(r'^python3 "\$CTX/image/build/own-name\.py"$', build, re.M)
    here = build.index(line)
    for name in ("branding.py", "update-source.py", "rollback-check.py", "homebrew-owner.py", "quiet-start.py", "root-programs.py", "virtual-monitor.py"):
        assert build.index(f"image/build/{name}") < here, name


@pytest.mark.parametrize("name", ["lab/image-build.sh", ".github/scripts/build-in-container.sh"])
def test_the_notes_can_be_read_after_a_build(name):
    """They stand in the middle of a log that nobody keeps on GitHub, and the build goes on."""
    pattern, = re.findall(r"'(\^\([^']*root-programs[^']*)'", (REPO / name).read_text())
    for line in ("own-name: NOTE: Bazzite's name is left in /usr/bin/x:1", "own-name: 109 texts changed", "quiet-start: NOTE: x", "root-programs: x", "packaging/xwayland: NOTE the base has", "xwayland-check: x"):
        assert re.match(pattern, line), line


# --- TGOS's own programs: what they show names Bazzite only where it means Bazzite
OWN = {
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
