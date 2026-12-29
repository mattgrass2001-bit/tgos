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
        if name == "close_color":                # red under the button that closes a window: the frame of KDE's windows has it from nowhere else, either
            continue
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


def test_a_sign_of_the_gtk_3_theme_has_the_color_of_the_words(theme):
    """GTK 3 colors a picture anew only when its name ends in "-symbolic.svg". With any other name the buttons of a window stayed #bebebe, 1.7 to 1 on a light title bar, and nothing said so."""
    css = (theme / "gtk.css").read_text()
    colored = set(re.findall(r'-gtk-recolor\(url\("([^"]+)"\)', css))
    assert {f"assets/window-{sign}-symbolic.svg" for sign in ("close", "minimize", "maximize", "restore")} <= colored
    assert all(name.endswith("-symbolic.svg") for name in colored), colored


def test_the_buttons_of_a_window_have_one_drawing(tmp_path):
    """GTK 4 asks the icon theme for them. In ours, their names led to the pictures that the menus use, which are larger."""
    lines = tmp_path / "usr/share/icons/TGOS/lines/22"
    lines.mkdir(parents=True)
    for name in "go-down", "go-up", "go-next", "go-previous", "window-close":
        (lines / f"{name}-symbolic.svg").write_text("menu")
    subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/gtk3.py", tmp_path], check=True)
    for sign in "close", "minimize", "maximize", "restore":
        ours, theirs = ((folder / f"window-{sign}-symbolic.svg").read_text() for folder in (lines, tmp_path / "usr/share/themes/Breeze/gtk-3.0/assets"))
        assert re.search(r' d="([^"]+)"', ours)[1] == re.search(r' d="([^"]+)"', theirs)[1]
    # the arrow of a list and of a choice is an open angle, also in GTK's own words for it
    assert {name: (lines / f"pan-{name}-symbolic.svg").readlink().name for name in ("down", "up", "end", "start")} == {
        "down": "go-down-symbolic.svg", "up": "go-up-symbolic.svg", "end": "go-next-symbolic.svg", "start": "go-previous-symbolic.svg"}


def contrast(a, b):
    light = [sum(k * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for k, v in zip((0.2126, 0.7152, 0.0722), [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)])) for c in (a, b)]
    return (max(light) + 0.05) / (min(light) + 0.05)


def test_the_names_of_columns_can_be_read(theme):
    """They stood in 2.5 to 1 on white, 3.5 to 1 in dark."""
    css, colors = (theme / "gtk.css").read_text(), program(LOOK / "draw/colors.py")
    said = [body["color"] for which, body in rules(css) if which == "treeview.view header button" and "color" in body]
    assert said[-1] == "@muted"
    share = float(re.search(r"@define-color muted mix\(@theme_fg_color_breeze, ?@theme_bg_color_breeze, ([\d.]+)\)", css)[1])
    for c in colors.LIGHT, colors.DARK:
        mixed = "".join(f"{round(int(c['text'][i:i + 2], 16) * (1 - share) + int(c['window'][i:i + 2], 16) * share):02x}" for i in (0, 2, 4))
        assert contrast(mixed, c["view"]) >= 4.5 and contrast(mixed, c["window"]) >= 4.5


def test_the_lines_of_a_gtk_3_table_have_the_height_of_the_look(theme):
    """GTK 3 knows no height for them, only the space that it adds to the letters: 21 with the letters of the look, and 11 make 32 of them."""
    said = {name: value for which, body in rules((theme / "gtk.css").read_text()) if which == "treeview.view" for name, value in body.items()}
    assert (said["-GtkTreeView-vertical-separator"], said["-GtkTreeView-horizontal-separator"]) == ("11", "16")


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
    # GTK 3 blurs a shadow twice as wide as GTK 4 for the same number. With 36 in both, the shadow of a GTK 3 window was 15% dark where that of every other window had 7
    assert "0 8px 36px color-mix" in new and "0 8px 18px alpha(black, 0.36)" in old and "0 8px 18px alpha(black, 0.52)" in (theme / "gtk-dark.css").read_text()
    assert re.findall(r"--tgos-shadow: (\d+)%", new) == ["36", "52"] and re.findall(r"--tgos-shadow-behind: (\d+)%", new) == ["20", "28"]
    # the bar at the top is that of KDE's programs: the ground of a page, and the window's own while another window has the keyboard
    defined = dict(re.findall(r"@define-color (headerbar_\w+) @(\w+);", old))
    assert (defined["headerbar_bg_color"], defined["headerbar_backdrop_color"]) == ("theme_titlebar_background_breeze", "theme_titlebar_background_backdrop_breeze")
    size = {"min-width": "32px", "min-height": "32px"}
    assert any("titlebutton" in which and size.items() <= said.items() for which, said in rules(old))
    assert any("windowcontrols > button" in which.split(", ") and size.items() <= said.items() for which, said in rules(new))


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


def test_the_button_that_closes_a_window_is_the_same_red_everywhere(theme):
    """With a white sign, also in dark: red words are light there, and a dark sign on them looked like another button. Pressed, three quarters of the red are left."""
    colors = program(LOOK / "draw/colors.py")
    assert (colors.LIGHT["close"], colors.DARK["close"]) == ("c8323c", "d53939") and all(contrast(c["close"], "ffffff") >= 4.5 for c in (colors.LIGHT, colors.DARK))
    assert re.findall(r"--tgos-close: #(\w+);", GTK4.read_text()) == [colors.LIGHT["close"], colors.DARK["close"]]
    for file, of in ("gtk.css", colors.LIGHT), ("gtk-dark.css", colors.DARK):
        assert re.findall(r"@define-color close_color #(\w+);", (theme / file).read_text()) == [of["close"]]
    for css, button, red in ((theme / "gtk.css").read_text(), "headerbar button.titlebutton:not(#x)", "@close_color"), (GTK4.read_text(), "windowcontrols > button", "var(--tgos-close)"):
        for state, ground in ("hover", red), ("active", f"alpha({red}, 0.75)"):
            said = [body for which, body in rules(css) if which.startswith(f"{button}.close:{state}")][-1]
            assert ground in said.values() and said["color"] == "white"


def test_a_window_without_the_keyboard_keeps_its_buttons(theme):
    """adw-gtk3 names every state of these buttons, and its rules for a window without the keyboard repeated the sign over the whole button."""
    of_buttons = [part for which, body in rules((LOOK / "draw/gtk3.css").read_text()) if "titlebutton" in which for part in re.split(r", ?", which) if "titlebutton" in part]
    assert len(of_buttons) > 10 and all("titlebutton:not(#x)" in part for part in of_buttons)


def test_a_rule_for_a_line_of_a_gtk_3_table_reaches_it():
    """The lines are nodes below the table with the same classes. A ">" before "treeview" names the table alone, and the chosen line stayed square."""
    for which, _ in rules((LOOK / "draw/gtk3.css").read_text()):
        assert not re.search(r"> ?treeview[^ ]*:(selected|hover)", which), which


def test_a_window_made_with_gtk_4_has_the_grounds_of_files_and_settings():
    """The bar at the top and the page have one ground, the list at the side the one of the window. In Setup Portal the list was darker than the page, in Files the page is."""
    css, colors = GTK4.read_text(), program(LOOK / "draw/colors.py")
    for part, c in zip(css.split("@media (prefers-color-scheme:")[1:], (colors.LIGHT, colors.DARK)):
        said = dict(re.findall(r"@define-color (\w+)_color #(\w+);", part[:part.index(":root")]))
        assert {said[x] for x in ("headerbar_bg", "view_bg")} == {c["view"]}
        assert {said[x] for x in ("window_bg", "sidebar_bg", "secondary_sidebar_bg", "headerbar_backdrop", "sidebar_backdrop")} == {c["window"]}
    found = {}
    for which, body in rules(css):
        found.setdefault(which, {}).update(body)
    assert found[".content-pane"]["background-color"] == "var(--view-bg-color)"
    # 40 high: libadwaita adds 6 to a bar that can get a second one
    assert found["toolbarview > .top-bar .collapse-spacing"] == {"padding-top": "0", "padding-bottom": "0"}
    assert found["toolbarview > .top-bar"]["background-color"] == "var(--headerbar-bg-color)" and "inset 0 -1px" in found["toolbarview > .top-bar"]["box-shadow"]
    # 34 from one button to the next, as in the frame
    said = found["windowcontrols > button, windowcontrols > button.image-button"]
    assert int(said["min-width"].removesuffix("px")) + int(found["windowcontrols"]["border-spacing"].removesuffix("px")) == 34 and said["padding"] == "0"


def test_the_main_button_of_a_box_of_zenity_is_blue():
    said = next(body for which, body in rules(GTK4.read_text()) if which.startswith("window.messagedialog .response-area > button.default"))
    assert said["background-color"] == "@accent_bg_color" and said["color"] == "@accent_fg_color"


def test_the_main_button_of_a_gtk_3_program_can_be_read_with_every_accent(theme):
    """KDE hands over black words for a yellow accent, and the theme wrote white ones: 1.5 to 1."""
    found = [(which, body["color"]) for which, body in rules((theme / "gtk.css").read_text())
             if "color" in body and re.search(r"(^|, )(button\.suggested-action(?!\.flat)|messagedialog\.csd \.dialog-action-area button\.default|window#yad-dialog-window > box > buttonbox > button:last-child)", which)]
    assert len(found) >= 3 and all("white" not in color for _, color in found), found
    assert "white" not in "".join(value for which, body in rules((theme / "gtk.css").read_text()) if which.startswith("button.suggested-action") for value in body.values())


def test_a_long_word_on_a_button_of_a_small_window_goes_on_in_a_second_line():
    """With letters of 16 points "Search the Store for “Acme”" ended before the name."""
    text = (LOOK.parents[1] / "packaging/apps/files/usr/libexec/tgos/small-window").read_text()
    assert "can_shrink" not in text and re.search(r"Gtk\.Button\(child=Gtk\.Label\(label=button\[0\], wrap=True", text) and "Adw.WrapBox(" in text and "Adw.WrapPolicy.NATURAL" in text


def test_our_own_windows_have_their_title_at_the_left():
    """As KDE's programs have it (build/frame/frame.cpp). libadwaita puts it into the middle, and a style sheet can't move it."""
    repo = LOOK.parents[1]
    bars = {}
    for file in sorted({*(repo / "packaging").rglob("libexec/tgos/*"), *(repo / "src/tgos/dashboard").glob("*.py")}):
        if file.is_file() and (text := file.read_bytes()).startswith((b"#!/usr/bin/python3", b"#!/usr/bin/env python3", b'"""')) and b"Adw.HeaderBar(" in text:
            bars[file.name] = re.findall(r"= Adw\.HeaderBar\((show_title=\w+)?[^\n]*(?:\n[^\n]*){0,2}?(\.pack_start\()", text.decode()), text.count(b"Adw.HeaderBar(")
    assert set(bars) == {"setup-portal", "welcome", "small-window", "app.py"}
    for name, (found, all_of_them) in bars.items():
        assert len(found) == all_of_them == 1 and found[0][0] in ("show_title=False", "show_title=middle"), name


def test_a_restart_does_not_wait_for_system_updater():
    """SDL, which reads a game controller for it, takes the system's request to end; systemd waited 15 seconds and then wrote a crash down (KI-654). Seen on the base's own program: 8 s and still there
    before, 0.1 s after. The style says it, however the program was started, and to no other one: what those start would inherit it, games too."""
    patch = (LOOK / "build/style/patches/0001-tgos.patch").read_text()
    created = patch[patch.index("+++ b/kstyle/breezestyleplugin.cpp"):].partition("diff --git")[0]
    assert re.search(r'applicationFilePath\(\)\.endsWith\(QLatin1String\("/bazzite-updater"\)\)\) \{\n\+\s*qputenv\("SDL_NO_SIGNAL_HANDLERS", "1"\);\n\+\s*\}\n\s+return new Style;', created)
    assert patch.count("SDL_NO_SIGNAL_HANDLERS") == 1


@pytest.mark.parametrize("asked,shown", [
    ("run `/usr/bin/gparted' as the super user", "run “/usr/bin/gparted” as administrator"),
    ("run `/usr/bin/sh -c echo 'x' > /etc/y' as the super user", "run “/usr/bin/sh -c echo 'x' > /etc/y” as administrator"),
    ("run `/home/player/as the super user/apt update' as the super user", "run “/home/player/as the super user/apt update” as administrator"),
    ("run `/usr/bin/id' as user mara", "run `/usr/bin/id' as user mara"),
    ("mount Games (/dev/sdb1)", "mount Games (/dev/sdb1)")])
def test_the_question_for_a_password_shows_a_command_letter_by_letter(asked, shown):
    """pkexec's caller picks the command. The first way ended the quote at the first apostrophe and changed the words "as the super user" inside of the command."""
    code = (LOOK / "build/style/qml/whole/qml/QuickAuthDialog.qml").read_text()
    sentence, words = re.search(r"return wish\.replace\(/(.+?)/, \(all, command\) => `(.+)`\);", code).groups()
    words = words.encode().decode("unicode_escape")
    assert re.sub(sentence, lambda found: words.replace("${command}", found[1]), asked) == shown
    assert "+ asked(wish[1]);" in code


def test_bold_letters_are_not_thickened_a_second_time():
    """Qt 6.12 makes the bold letters of a font with every weight in one file bolder again (seen in a container: a third more ink). Every program of the session has to be told, so nothing but this
    one line stands in the file: systemd gives it to the whole session."""
    text = (LOOK / "files/usr/lib/environment.d/60-tgos-bold-letters.conf").read_text()
    assert [line for line in text.splitlines() if line and not line.startswith("#")] == ["QT_NO_SYNTHESIZED_BOLD=1"]
