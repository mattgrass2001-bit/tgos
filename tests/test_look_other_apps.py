"""The look of programs that are not KDE's (packaging/look/draw/gtk3.py, gtk4.css): the store, the dashboard, Disks, Firewall, Input Remapper, boxes of scripts."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

LOOK = Path(__file__).parents[1] / "packaging/look"
GTK4 = LOOK / "files/etc/skel/.config/gtk-4.0/kde_window_geometry.css"
# corners that the look has: 12 windows and menus, 8 buttons and lines, 4 check boxes and tags; 10 and 100% are half the height of a switch, a knob, a mark
CORNERS = {"0", "0px", "4px", "8px", "10px", "12px", "100%", "50%"}


def program(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def theme(tmp_path_factory):
    root = tmp_path_factory.mktemp("gtk3")
    subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/gtk3.py", root], check=True)
    return root / "usr/share/themes/Breeze/gtk-3.0"


def rules(css):
    """Every rule as (selector, {name: value})."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(" ".join(which.split()), dict((n.strip(), v.strip()) for n, _, v in (part.partition(":") for part in body.split(";") if ":" in part)))
            for which, body in re.findall(r"([^{};]+)\{([^{}]*)\}", css)]


def test_every_color_of_the_gtk_3_theme_comes_from_the_settings(theme):
    css = re.sub(r"/\*.*?\*/", "", (theme / "gtk.css").read_text(), flags=re.S)
    defined = {name: value for name, value in re.findall(r"@define-color (\w+) ([^;]+);", css)}
    for name, value in defined.items():
        # KDE writes the names that end in _breeze into the account; everything else is led back to them
        assert name.endswith("_breeze") or re.fullmatch(r"@\w+|(alpha|mix)\(@\w+(, ?@\w+)?, [\d.]+\)", value), f"{name}: {value}"
        while (m := re.search(r"@(\w+)", value)) and not m[1].endswith("_breeze"):
            value = defined[m[1]]
        assert name.endswith("_breeze") or "_breeze" in value, name
    body = css[css.index("\n* {"):]
    assert set(re.findall(r"@(\w+)", body)) <= set(defined) | {"keyframes"}
    # the ground behind the letters of a person without a picture has one of fourteen colors, as in every program of GNOME's
    fixed = {which for which, said in rules(body) for value in said.values() if re.search(r"#[0-9a-fA-F]{3,8}\b", value)}
    assert all(which.startswith("avatar.") for which in fixed), fixed


@pytest.mark.parametrize("which", ["gtk3", "gtk4"])
def test_the_corners_are_the_ones_of_the_look(theme, which):
    """All but one: while the store fetches a program, it draws a line in half height around the button, which has that shape then."""
    css = (theme / "gtk.css").read_text() if which == "gtk3" else GTK4.read_text()
    found = {size for selector, said in rules(css) if "button.pill" not in selector for name, value in said.items() if re.fullmatch(r"border(-\w+-\w+)?-radius", name) for size in re.split(r"[ /]+", value)}
    assert found <= CORNERS, found - CORNERS
    assert {"4px", "8px", "12px"} <= found


@pytest.mark.parametrize("which", ["gtk3", "gtk4"])
def test_two_weights_and_three_sizes_of_letters(theme, which):
    said = [rule for which, rule in rules((theme / "gtk.css").read_text() if which == "gtk3" else GTK4.read_text()) if ".emoji" not in which]
    assert {rule["font-weight"] for rule in said if "font-weight" in rule} <= {"400", "600", "inherit"}
    # 1px takes the I and O off a switch, which GTK 3 draws as letters
    assert {rule["font-size"] for rule in said if "font-size" in rule} <= {"90%", "100%", "135%", "1px", "inherit"}


def test_the_pictures_that_the_gtk_3_theme_names_are_there(theme):
    named = {name for file in theme.glob("*.css") for name in re.findall(r'url\("([^"]+)"\)', file.read_text())}
    assert named and all((theme / name).is_file() for name in named), named


def test_what_is_pressed_answers_at_once(theme):
    """A button gets its pressed look without a transition, and nothing in the themes takes longer than 100 ms to let go."""
    for css in (theme / "gtk.css").read_text(), GTK4.read_text():
        found = {name for selector, said in rules(css) if said.get("transition") == "none" for name in re.split(r", ?", selector)}
        assert "button:active" in found and any("row:active" in name for name in found)
        times = {int(t) for _, said in rules(css) if "transition" in said for t in re.findall(r"\b(\d+)ms", said["transition"])}
        assert times <= {100}, times


def test_both_kinds_of_programs_have_the_same_window(theme):
    """Programs made with GTK 3 and GTK 4 draw their window themselves; a person must not see which is which."""
    old, new = (theme / "gtk.css").read_text(), GTK4.read_text()
    assert "0 8px 36px alpha(black, 0.36)" in old and "0 8px 36px alpha(black, 0.52)" in (theme / "gtk-dark.css").read_text()
    assert re.findall(r"--tgos-shadow: (\d+)%", new) == ["36", "52"] and re.findall(r"--tgos-shadow-behind: (\d+)%", new) == ["20", "28"]
    size = {"min-width": "32px", "min-height": "32px"}
    assert any("titlebutton" in which and size.items() <= said.items() for which, said in rules(old))
    assert any(which == "windowcontrols > button" and size.items() <= said.items() for which, said in rules(new))


def test_dark_comes_with_the_colors_of_the_dark_scheme(theme):
    """A program that has no file from KDE yet, for example one that runs as root, still gets the look."""
    colors = program(LOOK / "draw/colors.py")
    for file, of in ("gtk.css", colors.LIGHT), ("gtk-dark.css", colors.DARK):
        said = dict(re.findall(r"@define-color (\w+_breeze) (#\w+);", (theme / file).read_text()))
        assert said["theme_bg_color_breeze"] == f"#{of['window']}" and said["theme_fg_color_breeze"] == f"#{of['text']}"


def test_a_name_that_nothing_explains_stops_the_build():
    gtk3 = program(LOOK / "draw/gtk3.py")
    with pytest.raises(SystemExit, match="new_name"):
        gtk3.names("x { color: @new_name; }")


def test_system_updater_shows_the_picture_of_tgos(tmp_path):
    about = tmp_path / "usr/share/bazzite-updater/KAboutData_OS.json"
    about.parent.mkdir(parents=True)
    about.write_text('{"componentName": "bazzite", "programLogo": "bazzite-logo"}\n')
    assert subprocess.run(["bash", LOOK / "install.sh", tmp_path], capture_output=True).returncode == 0
    assert about.read_text() == '{"componentName": "bazzite", "programLogo": "org.tgos.Dashboard"}\n'
    about.write_text("{}\n")
    done = subprocess.run(["bash", LOOK / "install.sh", tmp_path], capture_output=True, text=True)
    assert done.returncode and "KAboutData_OS.json" in done.stderr


def test_the_programs_of_the_build_get_a_folder_and_not_an_empty_word():
    """In the image the folder is "/", and install.sh makes an empty word of it, which a program takes for the folder it stands in."""
    calls = re.findall(r'(?m)^.*python3 [^\n]*\.py"[^\n]*\$[^\n]*$', (LOOK / "install.sh").read_text())
    assert len(calls) > 5 and not [x for x in calls if x.endswith(' "$DESTDIR"')]
