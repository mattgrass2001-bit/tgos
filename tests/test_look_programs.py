"""The style of the programs (packaging/look/build/style) and what the look sets for them: the editors' colors are drawn and readable, nothing but the color scheme gives a color, the button that
matters stands at the far right, and KDE's own style is there for the day on which ours is not."""
import configparser
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

LOOK = Path(__file__).resolve().parent.parent / "packaging/look"
SHARE = LOOK / "files/usr/share"
LOOKS = SHARE / "plasma/look-and-feel"
NAMES = "org.tgos.dark.desktop", "org.tgos.light.desktop"

STYLE = LOOK / "build/style"
PATCH = (STYLE / "patches/0001-tgos.patch").read_text()
BASE = (STYLE / "qml/base.patch").read_text()
WHOLE = sorted((STYLE / "qml/whole").rglob("*.qml"))
THEMES = SHARE / "org.kde.syntax-highlighting/themes"
sys.path.insert(0, str(LOOK / "draw"))
import colors  # noqa: E402
SCHEMES = {"tgos-light": colors.LIGHT, "tgos-dark": colors.DARK}


def ours(patch):
    """What a patch adds, without the names of its files."""
    return "\n".join(x[1:] for x in patch.splitlines() if x.startswith("+") and not x.startswith("+++"))


def contrast(one, two):
    def light(color):
        parts = [int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        r, g, b = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    high, low = sorted((light(one), light(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_editors_colors_are_what_the_program_draws(tmp_path):
    subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/editor.py", tmp_path], check=True)
    for name in SCHEMES:
        assert (tmp_path / f"usr/share/org.kde.syntax-highlighting/themes/{name}.theme").read_text() == (THEMES / f"{name}.theme").read_text(), f"run packaging/look/draw/editor.py: {name}"


@pytest.mark.parametrize("name", SCHEMES)
def test_every_word_in_an_editor_can_be_read(name):
    theme = json.loads((THEMES / f"{name}.theme").read_text())
    page = theme["editor-colors"]
    for word, style in theme["text-styles"].items():
        for ground in ("BackgroundColor", "CurrentLine", "CodeFolding", "BracketMatching"):
            assert contrast(style["text-color"], page[ground]) >= 4.5, f"{word} on {ground}"
        assert contrast(style["selected-text-color"], page["TextSelection"]) >= 4.5, word
    for number, ground in (("LineNumbers", "IconBorder"), ("CurrentLineNumber", "CurrentLine")):
        assert contrast(page[number], page[ground]) >= 4.5, number


@pytest.mark.parametrize("name", SCHEMES)
def test_an_editor_takes_the_colors_of_light_and_dark_by_itself(name):
    """KSyntaxHighlighting takes the set whose ground and whose selection are the color scheme's."""
    page = json.loads((THEMES / f"{name}.theme").read_text())["editor-colors"]
    scheme = configparser.ConfigParser(strict=False, interpolation=None)
    scheme.read(SHARE / f"color-schemes/{name.replace('tgos-', 'TGOS').replace('light', 'Light').replace('dark', 'Dark')}.colors")
    for key, group in (("BackgroundColor", "Colors:View"), ("TextSelection", "Colors:Selection")):
        assert ",".join(str(int(page[key][i:i + 2], 16)) for i in (1, 3, 5)) == scheme[group]["BackgroundNormal"], key


@pytest.fixture(scope="module")
def settings(tmp_path_factory):
    root = tmp_path_factory.mktemp("root")
    (root / "etc/xdg/gtk-3.0").mkdir(parents=True)
    (root / "etc/xdg/gtk-2.0").mkdir()
    (root / "etc/xdg/kdeglobals").write_text("[General]\nfont=Noto Sans,10\n\n[KDE]\nLookAndFeelPackage[$i]=com.valve.vapor.desktop\n")
    (root / "etc/xdg/gtk-3.0/settings.ini").write_text("[Settings]\ngtk-theme-name=Vapor\ngtk-cursor-theme-name=x\n")
    (root / "etc/xdg/gtk-2.0/gtkrc").write_text('gtk-theme-name="Vapor"\ngtk-font-name="x"\n')
    subprocess.run(["bash", LOOK / "install.sh", root], check=True, capture_output=True)
    return root / "etc/xdg"


@pytest.mark.parametrize("file, group, wanted", [
    ("dolphinrc", "ContextMenu", {"ShowOpenInSplitView": "false", "ShowCopyLocation": "false", "ShowDuplicateHere": "false"}),
    ("dolphinrc", "PlacesPanel", {"IconSize": "16"}),
    ("kservicemenurc", "Show", {"filelight": "false", "kactivitymanagerd_fileitem_linking_plugin": "false", "tagsfileitemaction": "false", "movetonewfolderitemaction": "false"}),
    ("katerc", "General", {"Show Menu Bar": "false"}), ("kwriterc", "General", {"Show Menu Bar": "false"}),
    ("katerc", "MainWindow", {"MenuBar": "Disabled"}), ("kwriterc", "MainWindow", {"MenuBar": "Disabled"}), ("arkrc", "MainWindow", {"MenuBar": "Disabled"}),
    ("kdeglobals", "KDE", {"ShowIconsInMenuItems": "false", "ShowIconsOnPushButtons": "false", "frameContrast": "0.1"}),
])
def test_what_the_look_sets_for_a_program_stands_where_a_person_can_change_it(settings, file, group, wanted):
    """In /etc/xdg: the person's own file wins, and a change of light and dark deletes nothing (a look's own defaults would)."""
    read = configparser.ConfigParser(strict=False, interpolation=None, delimiters="=")
    read.optionxform = str
    read.read(settings / file)
    assert {key: read[group].get(key) for key in wanted} == wanted
    for name in NAMES:
        defaults = (LOOKS / name / "contents/defaults").read_text()
        assert not [key for key in wanted if re.search(rf"(?m)^{re.escape(key)}=", defaults)]


def test_thin_lines_stay_as_thin_when_the_colors_are_chosen_in_the_settings():
    """KDE writes its own 0.2 into the account when a color scheme says nothing of it."""
    wanted = re.search(r'"frameContrast": "([\d.]+)"', (LOOK / "install.sh").read_text())[1]
    for name in "TGOSLight", "TGOSDark":
        assert re.search(r"(?m)^\[KDE\]\n(?:\w+=.*\n)*?frameContrast=(.*)$", (SHARE / f"color-schemes/{name}.colors").read_text())[1] == wanted == str(number("Line")).rstrip("0")


def test_the_red_of_a_button_that_deletes_is_the_one_of_the_colors():
    red = re.search(r"Button_Deletes = 0xff(\w{6});", ours(PATCH))[1]
    assert red == colors.LIGHT["bad"] and contrast(red, "ffffff") >= 4.5


def test_only_the_color_scheme_gives_a_color():
    """A person can choose another one. White and black stand only where they are the light or the shadow on a color. The page of the settings that is about colors shows some."""
    for name, text in [("base.patch", ours(BASE)), *((x.name, x.read_text()) for x in WHOLE if "kcm_colors" not in x.parts)]:
        code = re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)
        assert not re.findall(r'"#[0-9a-fA-F]{3,8}"|\bQt\.(?:rgba\((?!0, 0, 0, )|hsla|hsva)', code), name
        assert set(re.findall(r'(?i)color:[^\n]*?"([a-z]+)"', code)) <= {"white", "transparent", "black"}, name
    code = re.sub(r"//[^\n]*|/\*.*?\*/", "", ours(PATCH), flags=re.S)
    assert [x for x in re.findall(r"\b0xff[0-9a-fA-F]{6}\b|\bqRgba?\(|QStringLiteral\(\"#", code)] == ["0xff" + colors.LIGHT["bad"]]


def test_cancel_is_at_the_left_and_the_button_that_matters_at_the_far_right():
    assert re.search(r"case SH_DialogButtonLayout:\s*(?://[^\n]*\s*)*return QDialogButtonBox::GnomeLayout;", ours(PATCH))
    assert "buttonLayout: T.DialogButtonBox.GnomeLayout" in ours(BASE)


def number(name):
    return float(re.search(rf"\b{name} = ([\d.]+);", ours(PATCH))[1])


def mixed(ground, color, share):
    """COLOR laid over GROUND with this share of it."""
    return "".join(f"{round(int(ground[i:i + 2], 16) * (1 - share) + int(color[i:i + 2], 16) * share):02x}" for i in (0, 2, 4))


@pytest.mark.parametrize("scheme", SCHEMES.values(), ids=SCHEMES)
def test_a_chosen_row_can_be_seen_while_something_else_has_the_keyboard(scheme):
    """The color scheme's own color for that is a pale one, and the style took a share of it again: 1.09 to 1 in light, 1.05 in dark."""
    ground, text, accent = scheme["view"], scheme["text"], scheme["select"]
    with_it, without = mixed(ground, accent, number("Row")), mixed(ground, mixed(accent, text, number("RowGray")), number("RowBehind"))
    assert contrast(without, ground) >= 1.25 and contrast(with_it, without) >= 1.02 and contrast(text, without) >= 7
    assert re.search(r"accent = palette\.color\(enabled \? QPalette::Active : QPalette::Disabled, QPalette::Highlight\)", ours(PATCH))


def test_a_new_name_for_a_file_can_be_read_while_it_is_typed():
    """The words of a chosen row keep the color of all words, because its ground is pale. A field in such a list took that over for its selection, whose ground is strong."""
    assert all(contrast(scheme["select"], scheme["link_sel"]) >= 4.5 for scheme in SCHEMES.values())
    assert min(contrast(scheme["select"], scheme["text"]) for scheme in SCHEMES.values()) < 4.5
    field = re.search(r"void fieldInList\(QWidget \*field\)\n\{.*?\n\}", ours(PATCH), re.S)[0]
    assert '"QAbstractItemView"' in field and '"KItemListContainer"' in field and set(re.findall(r"QPalette::(\w*Text\w*|Highlight)\b", field)) == {"HighlightedText"}
    assert re.search(r"qobject_cast<QLineEdit \*>\(widget\)[^\n]*\{\n\s*Adapt::fieldInList\(widget\);", ours(PATCH))


def test_the_chosen_day_of_a_calendar_can_be_read():
    """Its ground is the pale one of a chosen row, and KDE's grid of days writes in the color for words on a strong one."""
    colors_of = re.search(r"void colors\(\)\n\{.*?\n\}", ours(PATCH), re.S)[0]
    assert re.search(r'name : \{"QAbstractItemView", "KItemListContainer", "KDateTable"\}', colors_of) and "HighlightedText" in colors_of


def test_a_main_button_that_cannot_be_pressed_is_gray():
    """Its word is gray then, and on the pale accent it had 1.4 to 1."""
    assert re.search(r'const bool defaultButton = stateProperties\.value\("defaultButton"\) && !flat && enabled;', ours(PATCH))


def test_the_settings_of_files_fit_on_a_low_screen():
    """1280 by 720 points are Full HD at 150 percent. The bar and the title leave 628 for the first page of Files' settings, which needs 683 with 18 distances of 8."""
    assert 683 - 18 * (number("Layout_DefaultSpacing") - number("Layout_LowScreenSpacing")) <= 628 and 720 < number("Layout_LowScreen") <= 800
    assert re.search(r"case PM_LayoutVerticalSpacing:\n-[^\n]*\n\+ *return Adapt::isLow\(widget\) \? Metrics::Layout_LowScreenSpacing : Metrics::Layout_DefaultSpacing;", PATCH)


def test_a_window_carries_no_name_that_is_not_in_the_start_menu():
    """A browser asks for a file through a helper, whose window was called "Open File — Portal"."""
    assert re.search(r"if \(name != before && listed\) \{", ours(PATCH))


def test_the_gray_choice_of_the_window_for_saving_goes_wherever_it_stands():
    """ "Automatically select filename extension" is of use only for some programs. The window hands the box to its layout, so it is no child of the window itself."""
    assert not re.search(r"findChildren<QCheckBox \*>\(QString\(\), Qt::FindDirectChildrenOnly\)", ours(PATCH))
    assert re.search(r"qobject_cast<QCheckBox \*>\(form->itemAt\(\w\)->widget\(\)\)\) \{\n\s*new GoneWhileUnusable", ours(PATCH))


def test_enter_answers_a_question_as_with_kdes_own_style():
    """Cancel stands first, and Qt gives the keyboard to the first button when the program names none: Enter said No."""
    first = re.search(r"void firstButton\(QDialogButtonBox \*box\)\n\{.*?\n\}", ours(PATCH), re.S)[0]
    assert re.search(r"if \(window->focusWidget\(\)\) \{\n\s*return;", first), "what a program chose by itself stays"
    assert re.search(r"no\(button\) && static_cast<QPushButton \*>\(button\)->isDefault\(\)\) \{\n\s*return;", first), "a program that names No means it"
    assert "no(first) ? mainButton(box) : nullptr" in first and "Adapt::firstButton(dialogButtonBox);" in ours(PATCH)


def test_a_long_list_of_a_choice_shows_that_it_goes_on():
    """Opened with the keyboard it had no mark until it moved."""
    opened = re.search(r"void Marks::opened\(QScrollBar \*bar\)\n\{.*?\n\}", ours(PATCH), re.S)[0]
    assert "Qt::Popup" in opened and "bar->maximum() > bar->minimum()" in opened and "want(bar, true);" in opened and ".wait->start();" in opened


def test_a_drive_is_full_when_nobody_can_write_to_it_any_more():
    """ext4 keeps 5 percent for the administrator. They are not free for anybody who looks at the bar."""
    said = re.search(r"const qreal used = known \? (.*?) : -1\.0;", ours((STYLE / "patches/0002-drives.patch").read_text()))[1]
    said = said.replace("qMax", "max").replace("qreal(", "float(")

    def used(total, free, available):
        return eval(re.sub(r"info\.bytes(\w+)\(\)", r"\1", said), {"max": max, "float": float, "Total": total, "Free": free, "Available": available})  # noqa: S307
    assert used(1000, 50, 0) == 1 and used(1000, 1000, 950) == 0 and used(1000, 400, 400) == pytest.approx(0.6) and 0.9 < used(1000, 100, 50) < 1
    assert used(0, 0, 0) == 1, "nothing is divided by nothing"


def test_a_question_of_a_newer_program_has_the_shape_of_the_others():
    """Kirigami's dialogs, for example the question of System Updater before a restart: 16 around, corners of 12, the shadow of a window, the button that matters blue and at the far right."""
    files = {name: ours(part) for name, part in re.findall(r"(?s)diff --git a/org/kde/kirigami/dialogs/(\w+)\.qml(.*?)(?=\ndiff --git|\Z)", BASE)}
    dialog = files["Dialog"]
    for line in ("T.Popup.Item ? 12 : 0", "size: 48", "yOffset: 8", "padding: !bufferMode ? 16 : 0", "highlighted: modelData === root.__mainAction", "[...actions.filter(action => action !== __mainAction), __mainAction]"):
        assert line in dialog, line
    assert "contentPadding: 16" in files["PromptDialog"] and "horizontalPadding: 16" in files["DialogHeader"]
    updater = ours((STYLE / "qml/programs/bazzite-updater.patch").read_text())
    assert re.findall(r"id: (\w+)\s+readonly property bool matters: true", updater) == ["confirmReboot"] and updater.count("property bool matters: true") == 2
    # Enter must not restart the PC: the button is only drawn as the one that matters
    assert not re.search(r"defaultButton|DialogButtonBox\.buttonRole", dialog)


def test_both_looks_ask_for_the_style_that_is_built():
    """Qt finds it by the name in its key. Breeze's own plugin has another file and another name: it stays what a program takes when this one cannot be loaded."""
    key = re.search(r'\{ "Keys": \[ "(\w+)" \] \}', ours(PATCH))[1]
    for name in NAMES:
        assert re.search(r"(?m)^widgetStyle=(.*)$", (LOOKS / name / "contents/defaults").read_text())[1] == key != "Breeze"
    assert (STYLE / "makes.txt").read_text().split() == ["usr/lib64/qt6/plugins/styles/tgos6.so"]
    assert not re.search(r"\brm\b[^\n]*breeze", (LOOK / "install.sh").read_text() + (STYLE / "build.sh").read_text())


def test_the_one_call_that_qt_does_not_promise_is_looked_for_and_not_linked():
    """With a Qt that has it no more, the plugin still loads, and programs show KDE's files. A name that is linked would stop the plugin: that is right for all others, and -z now makes it so at the start."""
    code = ours(PATCH)
    assert re.search(r"dlsym\(RTLD_DEFAULT, \"_ZN12QQmlMetaType31prependCachedUnitLookupFunction", code) and re.search(r"if \(!prepend\) \{\s*return;", code)
    assert "/private/" not in re.sub(r"#include <private/qquick\w+_p\.h>", "", "\n".join(re.findall(r"(?m)^#include.*", code)))


def test_every_file_that_comes_from_kde_says_whose_it_is():
    for path in WHOLE:
        head = path.read_text()[:900]
        assert re.search(r"SPDX-FileCopyrightText: \d{4}.*\w", head) and re.search(r"SPDX-License-Identifier: .*GPL", head), path
    notice = (LOOK.parent.parent / "NOTICE").read_text()
    for name in ("Breeze", "Kirigami", "qqc2-desktop-style", "Plasma", "xdg-desktop-portal-kde", "polkit-kde-agent", "kirigami-addons",
                 "Elisa", "Koko", "Haruna", "Kalk", "bazzite-updater"):
        assert name in " ".join(notice[notice.index("packaging/look/build/style/"):].split("\n- ")[0].split()), name


def test_a_question_for_the_password_of_a_network_reads_in_plain_words():
    """KDE's window for a Wi-Fi or a VPN takes its words from inside a plug-in. The style changes them there, in English only: what it looks for has to be what KDE writes, and check.py asks each base for it."""
    code = ours(PATCH)
    body = code[code.index("void password(QWidget *window)"):code.index("void window(QWidget *widget)")]
    words = {name: re.compile(pattern.replace('\\"', '"').replace("\\\\", "\\")) for name, pattern in re.findall(r'QRegularExpression (\w+)\(QStringLiteral\("(.*)"\)\);', body)}
    assert set(words) == {"title", "wrong", "ask"} and 'inherits("PasswordDialog")' in body
    check = (LOOK / "check.py").read_text()
    kde = {"title": ["Authenticate %1"], "ask": ['Provide the secrets for the VPN connection "%1":'],
           "wrong": ['Incorrect password for the Wi-Fi network "%1". Please try again.', 'Incorrect password for the connection "%1". Please try again.']}
    for name, texts in kde.items():
        for text in texts:
            assert text in check, text
            for network in ("Harbor Cafe", 'A "quoted" one', "Bücherei (5 GHz)"):
                said = text.replace("%1", network)
                assert [x for x in words if words[x].match(said)] == [name], said
    assert words["title"].match("Authenticate Harbor Cafe")[1] == "Harbor Cafe" and "VPN secrets (%1) dialog" in check and 'startsWith(QLatin1String("VPN secrets ("))' in body
    # what somebody else's text says stays as it is, and so does KDE's in another language
    assert not any(x.match(text) for x in words.values() for text in ("Password:", "Authentifizierung für Harbor Cafe", "Please provide a password", "VPN Host"))
    assert re.findall(r'(?:setText|setWindowTitle)\(QStringLiteral\("(.*?)"\)\)', body) == ["VPN Sign-In", "That password didn't work. Try again.", "Sign in to use this VPN."]


def test_the_window_that_asks_for_a_password_has_a_picture_in_the_bar():
    """It belongs to kded6, which has no entry of its own: the bar showed a sign for an unknown program and "KDED"."""
    entry = (SHARE / "applications/org.kde.kded6.desktop").read_text()
    assert "\nNoDisplay=true\n" in entry + "\n" and "\nName=TGOS\n" in entry and "\nName=KDED" not in entry
    icon = re.search(r"(?m)^Icon=(.+)$", entry)[1]
    assert re.search(rf"\b{icon}\b", (LOOK / "draw/icons.py").read_text())
    assert re.search(r'program == QLatin1String\("kded6"\)', ours(PATCH))
