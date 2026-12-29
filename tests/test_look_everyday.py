"""The look inside of the everyday programs (packaging/look/build/style/qml/programs): the originals come out of the programs themselves, a program that has changed stops the build, and what we
add keeps to the measures and the words of the look."""
import importlib.util
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

PACKAGING = Path(__file__).resolve().parent.parent / "packaging"
STYLE = PACKAGING / "look/build/style"
ORIGINALS = STYLE / "qml/originals.py"
PATCHES = {p.stem: p.read_text() for p in sorted((STYLE / "qml/programs").glob("*.patch"))}
BASE = {"bazzite-updater"}                         # the programs that come with the base, not with packaging/apps


def added(patch):
    return "\n".join(x[1:] for x in patch.splitlines() if x.startswith("+") and not x.startswith("+++"))


def load(path):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("check_of_" + path.parent.name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def code(text):
    return re.sub(r"(?<!:)//[^\n]*|/\*.*?\*/", "", text, flags=re.S)


# --- the originals ------------------------------------------------------------------------------------------------------------------------
KEY = "import QtQuick\nimport QtQuick.Layouts\n\nItem {\n    width: 4\n    height: 4\n}\n"
PAD = "import QtQuick\nimport QtQuick.Layouts\n\nGridLayout {\n    columns: 4\n}\n" + "// a longer file is packed\n" * 40
PATCH = "--- a/org/kde/sums/{0}.qml\n+++ b/org/kde/sums/{0}.qml\n@@ -4,3 +4,3 @@\n {1} {{\n-{2}\n+    ours: true\n"


def program(path, *files, names=("Key", "Pad")):
    """What a program of KDE's looks like from here: names with two bytes for each letter, and the files, each after its length, the big ones packed."""
    held = b"\x7fELF" + b"".join(f"/qt/qml/org/kde/sums/{x}.qml".encode("utf-16-le") + b"\0\0" for x in names)
    for text in files:
        data = text.encode()
        if len(data) > 500:
            data = subprocess.run(["zstd", "-qc"], input=data, capture_output=True, check=True).stdout
        held += len(data).to_bytes(4, "big") + data
    path.write_bytes(held + b"\0" * 8)
    return path


def originals(tmp_path, patch, *programs):
    (tmp_path / "sums.patch").write_text(patch)
    return subprocess.run([sys.executable, "-I", ORIGINALS, tmp_path / "sums.patch", tmp_path / "out", *programs], capture_output=True, text=True)


needs_zstd = pytest.mark.skipif(not shutil.which("zstd"), reason="no zstd here, the base has it")


@needs_zstd
def test_the_original_is_taken_out_of_the_program(tmp_path):
    ran = originals(tmp_path, PATCH.format("Key", "Item", "    width: 4") + PATCH.format("Pad", "GridLayout", "    columns: 4"), program(tmp_path / "sums", KEY, PAD))
    assert ran.returncode == 0, ran.stderr
    assert (tmp_path / "out/org/kde/sums/Key.qml").read_text() == KEY and (tmp_path / "out/org/kde/sums/Pad.qml").read_text() == PAD


@needs_zstd
@pytest.mark.parametrize("files, names, says", [
    ((KEY.replace("width: 4", "width: 5"), PAD), ("Key", "Pad"), "none of the 2 QML files inside of the program can be org/kde/sums/Key.qml"),
    ((KEY, KEY + "// a second one\n"), ("Key",), "2 of the 2 QML files"),
    ((KEY,), ("Button",), "asks for no org/kde/sums/Key.qml anymore"),
])
def test_a_program_that_has_changed_stops_the_build(tmp_path, files, names, says):
    ran = originals(tmp_path, PATCH.format("Key", "Item", "    width: 4"), program(tmp_path / "sums", *files, names=names))
    assert ran.returncode == 1 and says in ran.stderr and not (tmp_path / "out").exists()


# --- our lines ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("package", PATCHES)
def test_a_patch_is_named_after_a_package_that_the_image_has(package):
    """build.sh looks for the package of that name: beside packaging/apps/rpms.txt, or in the base."""
    listed = re.findall(r"(?m)/([\w.+-]+?)-[^-/\s]+-[^-/\s]+\.x86_64\.rpm", (PACKAGING / "apps/rpms.txt").read_text())
    assert package in {*listed, *BASE}


@pytest.mark.parametrize("package", PATCHES)
def test_what_we_add_keeps_to_the_measures_of_the_look(package):
    lines = code(added(PATCHES[package]))
    assert not re.findall(r'"#[0-9a-fA-F]{3,8}"|\bQt\.(?:rgba\((?!0, 0, 0, )|hsla|hsva)', lines), "a color that is not the scheme's"
    assert set(re.findall(r'(?i)color:[^\n]*?"([a-z]+)"', lines)) <= {"white", "transparent", "black"}
    assert not re.findall(r"font\.bold: true|Font\.(?:Bold|Light|ExtraLight|Medium|Black)\b", lines), "two weights only: Normal and DemiBold"
    assert not re.findall(r"radius: \d*[1-9]", lines), "a corner that is not one of the look's"
    assert not re.findall(r"duration: \d", lines), "a time that a person cannot make shorter in the settings"
    assert not re.search(r"\bShadow|DropShadow", lines), "no shadows inside of a window"


def test_the_keys_of_the_calculator():
    kalk = PATCHES["kalk"]
    lines = added(kalk)
    assert 'readonly property bool matters: text === "="' in lines and "matters ? baseColor" in lines and "Kirigami.Theme.highlightedTextColor" in lines
    assert "radius: Kirigami.Units.cornerRadius" in lines and "visible: button.visualFocus" in lines
    for pad in ("PortraitPad", "LandScapePad", "FunctionPad", "BinaryPad"):
        part = kalk[kalk.index(f"+++ b/org/kde/kalk/{pad}.qml"):].split("\n--- a/")[0]
        assert "+    rowSpacing: Kirigami.Units.largeSpacing\n+    columnSpacing: Kirigami.Units.largeSpacing" in part, pad
    # no dots to swipe between, a button for the functions, and the name once
    assert re.search(r"(?m)^-\s+Controls\.PageIndicator \{", kalk) and "checked: view.currentIndex === 1" in lines and '    title: "" ' in lines


def test_music_has_the_head_and_the_side_list_of_any_other_window():
    elisa, lines = PATCHES["elisa-player"], added(PATCHES["elisa-player"])
    # a plain head in the scheme's colors, and the blurred picture only behind the big player
    assert "pictured: isMaximized && image !== " in lines and "opacity: headerBar.pictured ? 1 : 0" in lines and "palette.midlight" not in lines
    assert re.search(r'(?m)^-\s+readonly property string headerForegroundColor: "#eff0f1"', elisa)
    # none of Breeze's signs with a red cross in it, or filled ones beside line signs
    assert not re.search(r"media-repeat-|no-shuffle|media-random|media-track-show-active|view-media-favorite", lines)
    drawn = " ".join(re.findall(r"(?m)^[\w-]+: (.*)$", (PACKAGING / "look/draw/lines.py").read_text())).split()
    signs = re.search(r"property var signs: \(\{(.*?)\}\)", lines, re.S)[1]
    for name in [*re.findall(r': "([\w-]+)"', signs), *re.findall(r"""icon\.name: ['"]([\w-]+)['"]""", lines), "media-playlist-repeat", "media-playlist-repeat-song", "media-playlist-shuffle"]:
        assert name in drawn, f"{name} is not one of our line signs"
    # the cover of music without one is ours and has the colors of the scheme
    name = re.search(r"defaultAlbumImage: '([\w-]+)'", lines)[1]
    cover = (PACKAGING / f"apps/files/usr/share/icons/hicolor/scalable/actions/{name}.svg").read_text()
    assert 'id="current-color-scheme"' in cover and "ColorScheme-Text" in cover and not re.search(r'(?:fill|stroke)="#', cover)
    # room for the names of the songs from the start
    width, side, songs = (int(re.search(rf"{x}: (?:Kirigami\.Units\.gridUnit \* )(\d+)", lines)[1]) for x in ("    width", "wideWidth", "playListPreferredWidth"))
    assert songs >= 18 and width - side - songs >= 27                 # three covers of 9 each beside each other


def file_of(patch, name):
    return next(x for x in re.split(r"(?m)^(?=--- a/)", patch) if x.startswith("--- a/") and x.splitlines()[0].endswith("/" + name))


def test_the_system_updater_speaks_like_the_rest_of_the_system():
    updater = PATCHES["bazzite-updater"]
    table = re.search(r"words: \(\{\n(.*?)\n\s*\}\)", added(file_of(updater, "QmlUtils.qml")), re.S)[1]
    words = dict(re.findall(r'(?m)^\s*"(.+?)": "(.+?)",?$', table))
    assert len(words) == len(table.splitlines())
    assert not [x for x in words.values() if re.search(r"(?i)reboot|console|system image|succeed|automatic updates are disabled", x.replace("console mode", ""))]
    said = "\n".join(added(x) for x in re.split(r"(?m)^(?=--- a/)", updater) if "QmlUtils.qml" not in x.split("\n")[0])
    assert not [x for x in words if f'"{x}")' not in said], "words for a text that nobody asks for"
    # the module of the gamepads has a QmlUtils too, and Main.qml would get that one
    head = added(file_of(updater, "Main.qml"))
    assert "import io.github.rfrench3.bazzite_updater as Own" in head and not re.search(r"(?<!Own\.)QmlUtils\.plain", head)
    # one name in the window's title, line signs in the side list, dates as the country writes them
    assert 'icon.name: "view-refresh-symbolic"' in head and re.search(r'(?m)^-\s+icon\.name: "system-software-update-symbolic"', updater)
    assert re.search(r"(?m)^-\s+text: root\.title$", updater) and "yyyy" not in said and said.count("QmlUtils.day(date)") == 2


def test_the_system_updater_says_that_updates_are_off_only_while_they_are():
    updater = PATCHES["bazzite-updater"]
    page = added(file_of(updater, "SystemUpdate.qml"))
    assert "visible: UpdateTimer.state === UpdateTimer.Disabled && !AppConfig.disableAutoUpdateNotification" in page and "InlineMessage" in page
    assert re.search(r"(?m)^-\s+root\.showPassiveNotification\(i18n\(\"Automatic Updates are disabled", updater)


def test_a_message_over_a_page_can_be_read():
    """Kirigami's own box is a tenth transparent, so the line below it shines through."""
    box = file_of((STYLE / "qml/base.patch").read_text(), "PassiveNotificationsManager.qml")
    assert re.search(r"(?m)^-\s+opacity: 0\.9$", box) and "opacity" not in added(box)


def test_photos_follows_the_light_and_the_dark_look():
    koko = PATCHES["koko"]
    page = added(file_of(koko, "MediaViewPage.qml"))
    # the strip of small pictures, the ground around the photo and the bar for the size
    assert "Kirigami.Theme.colorSet: Kirigami.Theme.Header" in page and "Complementary" not in page
    rc = (PACKAGING / "apps/files/etc/xdg/kokorc").read_text()
    assert "\n[General]\nImageViewBackgroundColor=Theme\n" in rc and page.count('Window.FullScreen ? "black" : Kirigami.Theme.backgroundColor') == 2
    # the two buttons beside the photo are ours, not a phone's
    assert page.count("radius: Kirigami.Units.cornerRadius\n            focusPolicy: Qt.TabFocus") == 2
    assert "color: Qt.alpha(Kirigami.Theme.highlightColor, 0.22)" in added(file_of(koko, "ThumbnailStrip.qml"))


def test_no_program_shows_a_star_as_a_dashed_circle():
    for package, patch in PATCHES.items():
        assert not re.search(r'"(?:non-starred|rating-unrated)', added(patch)), package
    for name, times in (("MediaViewPage", 1), ("GalleryPage", 1), ("ActionCollection", 1), ("InfoDrawerSidebarBase", 1)):
        assert len(re.findall(r'(?m)^-.*"(?:non-starred-symbolic|rating-unrated)"', file_of(PATCHES["koko"], name + ".qml"))) == times, name


def test_videos_puts_plain_dark_controls_over_the_film():
    haruna = PATCHES["haruna"]
    bar, message, line = (added(file_of(haruna, x + ".qml")) for x in ("Footer", "Osd", "HProgressBar"))
    # over a film the light look has a dark bar too, and nothing shines through it
    assert "root.isFloating ? Kirigami.Theme.Complementary : Kirigami.Theme.Window" in bar and "colorSet: Kirigami.Theme.Complementary" in message
    assert "color: Kirigami.Theme.backgroundColor" in bar and "color: Kirigami.Theme.backgroundColor" in message
    # the line of the film is as thin as any slider, and the one for the volume is the look's own
    assert line.count("height: Kirigami.Units.smallSpacing") == 2 and re.search(r"(?m)^-    handle: Item \{ visible: false \}$", file_of(haruna, "VolumeSlider.qml"))
    # the time is in the one row, the name of the file only where no title bar has it
    assert "id: timeInfo" in bar and "visible: root.Window.visibility === Window.FullScreen" in bar
    assert re.search(r"\[Osd\]\nOsdFontSize=1[0-6]\n", (PACKAGING / "apps/files/etc/xdg/haruna/haruna.conf").read_text())


def test_videos_without_a_film_says_what_to_do():
    page = added(file_of(PATCHES["haruna"], "MpvVideo.qml"))
    assert "action: HarunaApp.actions.openFileAction" in page and "visible: root.playbackState === MpvItem.PlaybackState.Stopped" in page
    assert 'source: "folder-videos-symbolic"' in page and "AnimatedSprite" not in page
    assert "Popup.CloseOnEscape" in added(file_of(PATCHES["haruna"], "HamburgerMenu.qml"))


def test_the_list_of_videos_is_a_list_like_any_other():
    row = added(file_of(PATCHES["haruna"], "PlaylistItemDelegate.qml"))
    assert "Kirigami.Theme.textColor, 0.1)" in row and "Kirigami.Theme.highlightColor, 0.22)" in row and "highlightedTextColor" not in row
    assert added(file_of(PATCHES["haruna"], "Playlist.qml")).count("visible: false") == 2                 # the blurred film behind the names


# --- what a new base has to have -------------------------------------------------------------------------------------------------------------
def test_a_kirigami_without_a_name_that_our_lines_use_stops_the_build(tmp_path):
    check = load(PACKAGING / "look/check.py")
    patches, kirigami = sorted((STYLE / "qml/programs").glob("*.patch")), tmp_path / check.MODULES / "org/kde/kirigami"
    kirigami.mkdir(parents=True)
    (kirigami / "platform.qmltypes").write_text(" ".join(re.findall(r"\w+", "".join(PATCHES.values()))))
    assert check.named(tmp_path, patches) == []
    (kirigami / "platform.qmltypes").write_text((kirigami / "platform.qmltypes").read_text().replace("tickMarkStepSize", "tickMarks"))
    assert check.named(tmp_path, patches) == ['"tickMarkStepSize" of Kirigami, for an everyday program']
    assert "named(root, " in (PACKAGING / "look/check.py").read_text().split("def after(")[1].split("\ndef ")[0]


def test_a_program_that_no_longer_reads_a_setting_stops_the_build(tmp_path):
    check, files = load(PACKAGING / "apps/check.py"), PACKAGING / "apps/files"
    assert {x.name for x in files.glob("etc/xdg/*rc")} - {"okularrc"} <= {Path(x).name for x in check.SETTINGS}        # okularrc has the menu bar only, which is KDE's own setting
    for name, places in check.SETTINGS.items():
        program = tmp_path / places[0]
        program.parent.mkdir(parents=True, exist_ok=True)
        program.write_bytes((files / name).read_text().encode("utf-16le"))
    assert check.unread(tmp_path) == []
    koko = tmp_path / "usr/bin/koko"
    koko.write_bytes(koko.read_bytes().replace("ImageView".encode("utf-16le"), "Photo".encode("utf-16le")))
    assert check.unread(tmp_path) == ["the setting ImageViewBackgroundColor of etc/xdg/kokorc"]


def test_every_sign_in_our_lines_is_one_of_our_line_signs():
    drawn = set(" ".join(re.findall(r"(?m)^[\w-]+: (.*)$", (PACKAGING / "look/draw/lines.py").read_text())).split())
    drawn |= {x.stem for x in (PACKAGING / "apps/files/usr/share/icons").rglob("*.svg")} | set(re.findall(r"\bfolder-[\w-]+", (PACKAGING / "look/draw/icons.py").read_text()))
    for package, patch in PATCHES.items():
        asked = set(re.findall(r"""(?:icon\.name|icon|source): (?:[^"'\n]*\? )?["']([a-z][\w-]+)["']""", added(patch)))
        assert {x for x in asked if x not in drawn and x.removesuffix("-symbolic") not in drawn} == set(), package


# --- PDF Viewer ---------------------------------------------------------------------------------------------------------------------------
TOOLS = "base-okular", "highlighter-okular-colorizable", "ink-okular-colorizable", "note-inline-okular-colorizable", "note-okular-colorizable", "typewriter-okular-colorizable"


def points(path):
    """The points of a picture that boot.png() wrote, as rows of (red, green, blue, alpha)."""
    data, at, packed = path.read_bytes(), 8, b""
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        part = data[at + 8:at + 8 + size]
        if kind == b"IHDR":
            width, height = struct.unpack(">II", part[:8])
        packed += part if kind == b"IDAT" else b""
        at += size + 12
    raw = zlib.decompress(packed)
    return [[tuple(raw[y * (4 * width + 1) + 1 + 4 * x:][:4]) for x in range(width)] for y in range(height)]


def pdf_tools(root, names=TOOLS):
    pictures = root / "usr/share/okular/pics"
    pictures.mkdir(parents=True)
    for name in names:
        for ending in "", "@2x":
            (pictures / f"tool-{name}{ending}.png").write_bytes(b"Okular's own")
    ran = subprocess.run([sys.executable, "-I", "-B", PACKAGING / "apps/pdf_tools.py", root], capture_output=True, text=True)
    return ran, pictures


def test_the_marker_of_the_pdf_viewer_is_a_line_sign(tmp_path):
    ran, pictures = pdf_tools(tmp_path)
    assert ran.returncode == 0, ran.stderr
    for ending, side in ("", 32), ("@2x", 64):
        # no sheet of paper behind the signs
        assert {p[3] for row in points(pictures / f"tool-base-okular{ending}.png") for p in row} == {0}
        for name in "highlighter", "ink":
            marker = points(pictures / f"tool-{name}-okular-colorizable{ending}.png")
            assert (len(marker[0]), len(marker)) == (side, 3 * side)
            colored, plain, again = ({p for row in marker[n * side:(n + 1) * side] for p in row if p[3]} for n in range(3))
            # Okular multiplies the first and the last with the tool's color: white becomes that color
            assert {p[:3] for p in colored} == {(255, 255, 255)} and not again
            gray, = {p[:3] for p in plain}
            assert max(gray) - min(gray) < 24 and all(contrast(gray, ground) >= 3 for ground in ((255, 255, 255), (32, 35, 42))), "a line that can be seen in light and in dark"
        for name in "note", "note-inline", "typewriter":
            sign = points(pictures / f"tool-{name}-okular-colorizable{ending}.png")
            assert (len(sign[0]), len(sign)) == (side, side) and any(p[3] for row in sign for p in row)


def contrast(one, other):
    light = [sum(k * (c / 3294.6 if c <= 10 else ((c / 255 + .055) / 1.055) ** 2.4) for k, c in zip((.2126, .7152, .0722), color)) + .05 for color in (one, other)]
    return max(light) / min(light)


def test_an_okular_with_other_pictures_stops_the_build(tmp_path):
    ran, _ = pdf_tools(tmp_path, TOOLS[:1] + TOOLS[2:])
    assert ran.returncode == 1 and "Okular has no tool-highlighter-okular-colorizable.png anymore" in ran.stderr
    assert re.search(r'(?m)^python3 -I -B "\$HERE/pdf_tools\.py" ', (PACKAGING / "apps/install.sh").read_text())
