"""FSR 4 is on by default for Windows games on a PC with a Radeon RX 9000 card, and what a person chose stays (D-550, docs/tweaks.md). UNIT: the program that sets the variable runs on
made-up lists of devices; Bazzite's own recipe, changed as in the image, runs with `just` in a made-up home; systemd's own program reads what it leaves. No game was started."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
GENERATORS = "usr/lib/systemd/user-environment-generators"
GENERATOR = FILES / GENERATORS / "20-tgos-upscaling"
STEP = REPO / "image" / "build" / "fsr4-default.py"
BASE = REPO / "tests" / "fixtures" / "base-recipes" / "99-bazzite-fsr4.just"
RECIPE = "usr/share/ublue-os/just/99-bazzite-fsr4.just"
PORTAL = "usr/share/yafti/yafti.yml"
SYSTEMD = Path("/usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator")
ON = "PROTON_FSR4_UPGRADE=1\n"
CHOICE = ".config/environment.d/99-proton-fsr4.conf"

RX_9070_XT, RX_9060_XT, R9700 = ("0x1002", "0x030000", "0x7550"), ("0x1002", "0x030000", "0x7590"), ("0x1002", "0x038000", "0x7551")
RX_7900_XTX, RX_7600, RX_6800 = ("0x1002", "0x030000", "0x744c"), ("0x1002", "0x030000", "0x7480"), ("0x1002", "0x030000", "0x73bf")
RADEON_IN_A_PROCESSOR, INTEL_IN_A_PROCESSOR, NVIDIA = ("0x1002", "0x030000", "0x164e"), ("0x8086", "0x030000", "0x7d67"), ("0x10de", "0x030000", "0x2c02")
SOUND_OF_THE_CARD, INSTINCT, INSTINCT_WITH_A_PICTURE = ("0x1002", "0x040300", "0xab40"), ("0x1002", "0x120000", "0x75a0"), ("0x1002", "0x038000", "0x75a0")
SAME_NUMBER_OTHER_MAKER = ("0x10de", "0x030000", "0x7550")
SAME_NUMBER_NO_PICTURE = ("0x1002", "0x040300", "0x7550")


def devices(folder: Path, *cards) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for n, (vendor, kind, number) in enumerate(cards):
        d = folder / f"0000:{n:02x}:00.0"
        d.mkdir()
        for name, value in ("vendor", vendor), ("class", kind), ("device", number):
            (d / name).write_text(value + "\n")
    return folder


def generated(folder: Path) -> str:
    done = subprocess.run(["bash", str(GENERATOR), str(folder)], capture_output=True, text=True, timeout=30)
    assert (done.returncode, done.stderr) == (0, "")
    return done.stdout


# --- which PCs ----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("card", [RX_9070_XT, RX_9060_XT, R9700])
def test_a_card_of_the_rx_9000_series_turns_it_on(tmp_path, card):
    assert generated(devices(tmp_path / "d", card)) == ON


def test_beside_the_graphics_of_a_processor_too_and_only_once(tmp_path):
    assert generated(devices(tmp_path / "d", INTEL_IN_A_PROCESSOR, SOUND_OF_THE_CARD, RX_9070_XT, RX_9070_XT)) == ON


@pytest.mark.parametrize("card", [RX_7900_XTX, RX_7600, RX_6800, RADEON_IN_A_PROCESSOR, INTEL_IN_A_PROCESSOR, NVIDIA, SOUND_OF_THE_CARD, INSTINCT, INSTINCT_WITH_A_PICTURE, SAME_NUMBER_OTHER_MAKER,
                                  SAME_NUMBER_NO_PICTURE])
def test_every_other_device_leaves_it_off(tmp_path, card):
    assert generated(devices(tmp_path / "d", card)) == ""


def test_no_devices_no_folder_and_half_a_device_say_nothing(tmp_path):
    assert generated(tmp_path / "missing") == ""
    assert generated(devices(tmp_path / "empty")) == ""
    half = devices(tmp_path / "half", RX_9070_XT)
    (half / "0000:00:00.0" / "device").unlink()                         # a card that is being pulled out
    assert generated(half) == ""
    devices(half / ".." / "more", RX_9060_XT)
    shutil.copytree(tmp_path / "more" / "0000:00:00.0", half / "0000:01:00.0")
    assert generated(half) == ON                                        # and the next one still counts


def test_it_runs_before_the_program_that_reads_a_persons_settings():
    assert GENERATOR.name < SYSTEMD.name and os.access(GENERATOR, os.X_OK)
    assert GENERATOR.read_text().startswith("#!/usr/bin/bash\n")


# --- the build step -----------------------------------------------------------------------------------------------------------------------

PORTAL_LINE = '          - id: "disable"\n            label: "Remove Global FSR 4 Overrides"\n            script: "ujust global-fsr4 disable"\n'


def an_image(root: Path, recipe: str | None = None, portal: str = PORTAL_LINE) -> Path:
    for name, text in (RECIPE, BASE.read_text() if recipe is None else recipe), (PORTAL, portal), (f"{GENERATORS}/{GENERATOR.name}", GENERATOR.read_text()):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def step(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(STEP), "--root", str(root)], capture_output=True, text=True, timeout=30)


def test_the_step_changes_the_recipe_of_the_base(tmp_path):
    root = an_image(tmp_path)
    done = step(root)
    assert done.returncode == 0, done.stderr
    text = (root / RECIPE).read_text()
    assert "write_settings 0 auto" in text and "Remove global FSR 4 overrides" not in text and text.count("'Turn the FSR 4 setting off'") == 2           # the line in the menu, and what it does
    assert (root / PORTAL).read_text() == PORTAL_LINE.replace("Remove Global FSR 4 Overrides", "Turn the FSR 4 Setting Off")


@pytest.mark.parametrize("old, new", [("write_settings '' auto", "write_settings none auto"), ("        upgrade=$(get_upgrade)\n", "        upgrade=$(get_provider)\n"),
                                      ("'Remove global FSR 4 overrides')", "'Remove overrides')"), ("'Remove global FSR 4 overrides' ", "'Remove overrides' "), ("'' | 0) ;;", "'') ;;"),
                                      ("""printf 'PROTON_FSR4_UPGRADE="%s"\\n'""", """printf 'export PROTON_FSR4_UPGRADE="%s"\\n'""")])
def test_the_step_stops_the_build_when_the_base_changes_its_recipe(tmp_path, old, new):
    text = BASE.read_text()
    assert old in text
    root = an_image(tmp_path, text.replace(old, new))
    before = (root / RECIPE).read_text()
    done = step(root)
    assert done.returncode == 1 and "read it again (D-550)" in done.stderr
    assert (root / RECIPE).read_text() == before


def test_the_step_stops_without_the_program_or_the_recipe_but_not_for_other_words_in_the_portal(tmp_path):
    root = an_image(tmp_path / "a")
    (root / GENERATORS / GENERATOR.name).unlink()
    assert step(root).returncode == 1
    root = an_image(tmp_path / "b")
    (root / RECIPE).unlink()
    assert step(root).returncode == 1
    root = an_image(tmp_path / "c", portal=PORTAL_LINE.replace("Remove", "Drop"))
    done = step(root)
    assert done.returncode == 0 and "words the choice" in done.stdout and (root / PORTAL).read_text() == PORTAL_LINE.replace("Remove", "Drop")


def test_the_build_runs_the_step_before_the_names_are_changed():
    text = (REPO / "image" / "build" / "build.sh").read_text()
    assert text.count("image/build/fsr4-default.py") == 1
    assert text.index("image/build/homebrew-owner.py") < text.index("image/build/fsr4-default.py") < text.index("image/build/own-name.py")


# --- what a person chooses ----------------------------------------------------------------------------------------------------------------

@pytest.fixture
def pc(tmp_path):
    """One account on a PC with TGOS: the recipe as in the image, with the made-up devices in the place of the real ones."""
    if not shutil.which("just"):
        pytest.skip("`just` is not installed")
    return Person(tmp_path)


class Person:
    def __init__(self, folder: Path):
        self.root, self.home, self.devices = an_image(folder / "image"), folder / "home", folder / "devices"
        self.home.mkdir()
        assert step(self.root).returncode == 0
        self.generator = self.root / GENERATORS / GENERATOR.name
        self.generator.write_text(GENERATOR.read_text().replace("/sys/bus/pci/devices}", f"{self.devices}}}"))
        self.generator.chmod(0o755)
        self.changed = (self.root / RECIPE)
        self.changed.write_text(self.changed.read_text().replace(f"/{GENERATORS}/{GENERATOR.name}", str(self.generator)))
        self.base = folder / "base.just"
        shutil.copy(BASE, self.base)

    def env(self, **more) -> dict:
        return {"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(self.home), **more}

    def ujust(self, *args: str, recipe: Path | None = None, typed: str = "") -> str:
        """The recipe without its first test, which refuses root: the tests run as root in the lab."""
        file = recipe or self.changed
        text = file.read_text()
        assert text.count('[[ "$EUID" != 0 ]] || {') == 1
        run = file.with_suffix(".run.just")
        run.write_text(text.replace('[[ "$EUID" != 0 ]] || {', 'true || {'))
        done = subprocess.run(["just", "--justfile", str(run), "--working-directory", str(self.home), *args], capture_output=True, text=True, env=self.env(), input=typed, timeout=60)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def session(self) -> str | None:
        """PROTON_FSR4_UPGRADE after a sign-in: the programs run as systemd runs them, each with what the one before it said."""
        if not SYSTEMD.exists():
            pytest.skip("systemd's own program is not here")
        env: dict = {}
        for program in self.generator, SYSTEMD:
            done = subprocess.run([str(program)], capture_output=True, text=True, env=self.env(**env), timeout=30)
            assert done.returncode == 0, done.stderr
            for line in done.stdout.splitlines():
                name, _, value = line.partition("=")
                env[name] = value.removeprefix("$'").removesuffix("'") if value.startswith("$'") else value
        return env.get("PROTON_FSR4_UPGRADE")

    def choice(self) -> str | None:
        file = self.home / CHOICE
        return file.read_text() if file.exists() else None


def test_nothing_chosen_it_is_on_with_the_card_and_the_switch_says_so(pc):
    devices(pc.devices, RX_9070_XT)
    assert pc.session() == "1" and pc.choice() is None
    assert pc.ujust("global-fsr4", "status", "portal") == "enable-manifest"
    assert pc.ujust("global-fsr4", "status") == "enable"
    assert pc.choice() is None                                          # asking writes nothing


def test_nothing_chosen_it_is_off_without_the_card_and_the_switch_says_so(pc):
    devices(pc.devices, RX_7900_XTX)
    assert pc.session() is None
    assert pc.ujust("global-fsr4", "status", "portal") == "disable"


def test_off_stays_off(pc):
    devices(pc.devices, RX_9070_XT)
    assert "stays off after updates" in pc.ujust("global-fsr4", "disable")
    assert pc.choice() == 'PROTON_FSR4_UPGRADE="0"\n'
    assert pc.session() == "0"
    assert pc.ujust("global-fsr4", "status", "portal") == "disable" and pc.ujust("global-fsr4", "status") == "disable"


def test_an_off_stays_when_it_is_chosen_again_while_the_card_is_unplugged(pc):
    """A card in a case of its own, on Thunderbolt. Without it the default does not count, and an "off" would delete the file that holds the first one."""
    devices(pc.devices, RX_9070_XT)
    pc.ujust("global-fsr4", "disable")
    shutil.rmtree(pc.devices)
    devices(pc.devices, INTEL_IN_A_PROCESSOR)
    assert "stays off after updates" in pc.ujust("global-fsr4", "disable") and pc.choice() == 'PROTON_FSR4_UPGRADE="0"\n'
    devices(pc.devices.parent / "again", RX_9070_XT)
    shutil.rmtree(pc.devices)
    (pc.devices.parent / "again").rename(pc.devices)
    assert pc.session() == "0"


def test_the_recipe_of_the_base_alone_would_lose_an_off(pc):
    """Why the build changes it: the base deletes the file, and the default comes back."""
    devices(pc.devices, RX_9070_XT)
    pc.ujust("global-fsr4", "enable-manifest", recipe=pc.base)
    pc.ujust("global-fsr4", "disable", recipe=pc.base)
    assert pc.choice() is None and pc.session() == "1"


def test_off_and_on_again(pc):
    devices(pc.devices, RX_9070_XT)
    pc.ujust("global-fsr4", "disable")
    pc.ujust("global-fsr4", "enable-manifest")
    assert pc.choice() == 'PROTON_FSR4_UPGRADE="1"\n' and pc.session() == "1"


@pytest.mark.parametrize("lines, what", [
    ('PROTON_FSR4_UPGRADE="/games/amd/fsr/4.1.2/amdxcffx64.dll"\nPROTON_FSR4_MODEL=fp8\n', "/games/amd/fsr/4.1.2/amdxcffx64.dll"),
    ('PROTON_FSR4_UPGRADE="4.0.0"\n', "4.0.0"), ("PROTON_FSR4_UPGRADE=1\n", "1"), ("PROTON_FSR4_UPGRADE=0\n", "0")])
def test_what_somebody_chose_before_the_update_stays(pc, lines, what):
    devices(pc.devices, RX_9070_XT)
    (pc.home / CHOICE).parent.mkdir(parents=True)
    (pc.home / CHOICE).write_text(lines)
    assert pc.session() == what and pc.choice() == lines


def test_a_model_alone_leaves_the_default_on(pc):
    devices(pc.devices, RX_9070_XT)
    pc.ujust("global-fsr4", "set-model", "fp8")
    assert pc.session() == "1" and "PROTON_FSR4_MODEL=fp8" in pc.choice()
    assert pc.ujust("global-fsr4", "status", "portal") == "enable-manifest"


def test_a_choice_in_another_file_of_the_persons_own_counts_and_no_change_of_the_model_overrides_it(pc):
    """The switch looks only into its own files. The recipe of the base writes the model there and nothing else."""
    devices(pc.devices, RX_9070_XT)
    own = pc.home / ".config/environment.d/50-games.conf"
    own.parent.mkdir(parents=True)
    own.write_text("PROTON_FSR4_UPGRADE=0\n")
    assert pc.session() == "0" and pc.ujust("global-fsr4", "status", "portal") == "disable"
    pc.ujust("global-fsr4", "set-model", "fp8")
    assert "UPGRADE" not in pc.choice() and pc.session() == "0" and pc.ujust("global-fsr4", "status", "portal") == "disable"
    own.write_text("PROTON_FSR4_UPGRADE=4.0.0\n")
    assert pc.session() == "4.0.0" and pc.ujust("global-fsr4", "status", "portal") == "enable-manifest"


def test_off_on_a_card_without_the_default_leaves_nothing_behind_as_in_the_base(pc):
    """Proton-CachyOS turns FSR 4 on by itself for these cards, and GE-Proton gives one game its own version. A written "0" would take both away."""
    devices(pc.devices, RX_7900_XTX)
    pc.ujust("global-fsr4", "enable-manifest")
    assert pc.session() == "1"
    assert "have been removed" in pc.ujust("global-fsr4", "disable")
    assert pc.choice() is None and pc.session() is None


def test_the_older_setting_for_rdna_3_still_shows_as_on(pc):
    devices(pc.devices, RX_7900_XTX)
    pc.ujust("global-fsr4-rdna3", "enable")
    assert "PROTON_FSR4_RDNA3_UPGRADE" in pc.choice() and pc.ujust("global-fsr4", "status", "portal") == "enable-manifest"


def test_the_menu_turns_it_off(pc):
    """The menu without a word after the command, with the fifth line chosen by its number."""
    devices(pc.devices, RX_9070_XT)
    assert "stays off after updates" in pc.ujust("global-fsr4", typed="5\n")
    assert pc.session() == "0"


def test_the_old_names_of_the_file_are_taken_over_by_an_off(pc):
    devices(pc.devices, RX_9070_XT)
    old = pc.home / ".config/environment.d/proton-fsr4.conf"
    old.parent.mkdir(parents=True)
    old.write_text("PROTON_FSR4_UPGRADE=1\nMINE=yes\n")
    assert pc.session() == "1"
    pc.ujust("global-fsr4", "disable")
    assert old.read_text() == "MINE=yes\n" and pc.session() == "0"
